"""用黃金測試集跑一次完整評估：檢索 → 生成 → 評分，跟 /ask 走同一條路。

用法（在 repo 根目錄，先 az login 並設好 AZURE_OPENAI_ENDPOINT）：
    python eval/run_eval.py                      # 全部 60 題
    python eval/run_eval.py --limit 3            # 先跑 3 題試試
    python eval/run_eval.py --ids q001,q002      # 只跑指定題目
    python eval/run_eval.py --no-judge           # 只算檢索與拒答，不呼叫 judge（省錢）
    python eval/run_eval.py --model chat-luna    # 換一個部署來回答，judge 不變
    python eval/run_eval.py --ids-file eval/ci_ids.txt --ci    # CI 用：20 題，沒過門檻就回傳失敗
    python eval/run_eval.py --rejudge eval/results/20261208-162433.jsonl
                                                 # 不重新回答，只用現在的 judge 重評舊答案（GCP 版的成績）

輸出：
    eval/results/<時間>.jsonl         每題的明細（答案、檢索到哪些條、judge 怎麼判）
    eval/results/<時間>-summary.json  各指標與目標值
"""
import argparse
import hashlib
import json
import os
import re
import sys
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))   # 讓 `from src import ...` 找得到

from src.rag import retrieve as search                               # noqa: E402
from src.rag.answer import (GEN_EFFORT, GEN_LOCATION, GEN_MODEL, REFUSALS,  # noqa: E402
                            build_prompt, fix_refusal_language, generate, usage_of)
from src.rag.client import make_client                              # noqa: E402

JUDGE_MODEL = os.environ.get("JUDGE_DEPLOYMENT", "chat-terra")
GOLDEN_FILE = "eval/golden.jsonl"
RESULTS_DIR = Path("eval/results")


# docs/requirements.md 的暫定目標
TARGETS = {
    "retrieval_hit_rate": 0.90,
    "answer_accuracy": 0.85,
    "citation_accuracy": 0.95,
    "correct_refusal_rate": 0.95,
    "latency_p95_seconds": 5.0,
}

# CI 的門檻：只有 20 題，錯 1 題就差 5 個百分點，所以比 TARGETS 寬，留一題的空間。
# 基準（2026-12-08，3.5 Flash minimal）：這 20 題答對率 0.889、引用 1.0、拒答 1.0、誤拒 0。
# 延遲不當門檻：GitHub 的機器在美國，網路延遲跟正式環境不同，只記錄不擋。
CI_GATES = {
    "answer_accuracy": (">=", 0.80),       # 18 題可答題最多再錯 1 題
    "citation_accuracy": (">=", 0.95),
    "correct_refusal_rate": (">=", 1.0),   # 拒答題一定要拒答
    "false_refusal_rate": ("<=", 0.12),    # 最多誤拒 2 題
}

JUDGE_PROMPT = """You are grading a compliance Q&A assistant for a Taiwanese bank.

Question:
{question}

Reference answer:
{reference}

Key facts the answer must contain:
{facts}

Bonus facts (nice to have, NOT required for "correct"):
{bonus}

Regulation excerpts the assistant was given (labels match its citations):
{excerpts}

Assistant's answer:
{answer}

Grade strictly:
- For each key fact and each bonus fact, decide whether the answer states it correctly.
  Wording may differ; numbers, deadlines and agency names must match. The answer may be
  in Chinese or English.
- "correct" is true only if every key fact is present and the answer says nothing that
  contradicts the reference answer or the excerpts. Missing bonus facts do not make it wrong.
- "citations_supported" is true only if every bracketed citation like [1] points to an
  excerpt that actually supports the sentence it is attached to, and the answer has at
  least one citation.

Compliance rules (the reference answer follows the authoritative Chinese text):
- Thresholds: "NT$X or more" / "X 以上" includes X; "above X" / "超過 X" excludes it.
  Getting this wrong for a key fact makes the answer incorrect.
- Legal effect: changing whether a penalty or measure is mandatory or optional
  (e.g. "may also be fined" vs "shall also be fined"), or changing who it applies to,
  makes the answer incorrect.
- Legal terms: naming a legal measure with a different legal term (e.g. 糾正 instead of
  告誡) makes the answer incorrect, even if the meaning seems close.
- Paraphrase that changes the scope or type of a transaction or obligation is incorrect.
- A citation is supported when the excerpt contains the information the sentence relies
  on. It does not need to repeat the sentence word for word, and a sentence may combine
  an excerpt with a definition attached to that excerpt.
"""

# judge 一定要回固定格式的 JSON，程式才算得了分
JUDGE_SCHEMA = {
    "type": "object",
    "properties": {
        "key_facts": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"fact": {"type": "string"}, "present": {"type": "boolean"}},
                "required": ["fact", "present"],
            },
        },
        "bonus_facts": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"fact": {"type": "string"}, "present": {"type": "boolean"}},
                "required": ["fact", "present"],
            },
        },
        "correct": {"type": "boolean"},
        "citations_supported": {"type": "boolean"},
        "reason": {"type": "string"},
    },
    "required": ["key_facts", "correct", "citations_supported", "reason"],
}


def article_key(chunk):
    """chunk → 條文層級的 key，例如 G0380252-13（不管被切成 -p1 還是 -p2）。"""
    return f"{chunk['pcode']}-{chunk['article']}"


def articles_in(chunk):
    """這塊實際帶給模型的條文：本身那條 + 注入定義的來源條文。"""
    return [article_key(chunk)] + chunk.get("injected_from", [])


def is_refusal(answer, lang):
    """拒答就是回固定那一句；用「包含」而不是「等於」，容忍前後多了空白或句號。"""
    return REFUSALS[lang].rstrip("。.") in answer


def cited_labels(answer):
    """抓出答案裡的 [1]、[2][3] → {1, 2, 3}。"""
    return {int(n) for n in re.findall(r"\[(\d+)\]", answer)}


def strict_schema(schema):
    """轉成 structured outputs 的嚴格格式：每個欄位都必填，而且不准多出其他欄位。"""
    if schema.get("type") == "object":
        props = {k: strict_schema(v) for k, v in schema["properties"].items()}
        return {"type": "object", "properties": props, "required": list(props), "additionalProperties": False}
    if schema.get("type") == "array":
        return {"type": "array", "items": strict_schema(schema["items"])}
    return schema


def judge(client, item, hits, answer, model, effort):
    # judge 要看到跟模型一樣的內容（含注入的定義），才判得出引用對不對
    excerpts = "\n\n".join(f"[{i}] {c.get('context_text', c['text'])}" for i, (_, c) in enumerate(hits, start=1))
    prompt = JUDGE_PROMPT.format(
        question=item["question"],
        reference=item["reference_answer"],
        facts="\n".join(f"- {f}" for f in item["key_facts"]),
        bonus="\n".join(f"- {f}" for f in item.get("bonus_facts", [])) or "(none)",
        excerpts=excerpts,
        answer=answer,
    )
    options = {"reasoning_effort": effort} if effort else {}
    resp = client.chat.completions.create(
        model=model,
        messages=[{"role": "user", "content": prompt}],
        response_format={"type": "json_schema",
                         "json_schema": {"name": "verdict", "strict": True, "schema": strict_schema(JUDGE_SCHEMA)}},
        **options,
    )
    return json.loads(resp.choices[0].message.content), usage_of(resp)


class StageError(Exception):
    """記下是哪一步失敗（embedding／生成／judge），429 時才知道是哪個區域、哪個模型的額度不夠。"""


def stage(name, fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except Exception as e:
        raise StageError(f"{name}: {e!r}"[:300]) from e


def evaluate_one(item, chunks, client, k, use_judge, cfg):
    t0 = time.perf_counter()
    qvec = stage("embed", search.embed_query, item["question"], client=client)
    hits = search.top_k(qvec, chunks, k=k)
    prompt = build_prompt(item["question"], hits)
    answer, gen_usage = stage("generate", generate, client, prompt, cfg["model"], cfg["effort"])
    answer = fix_refusal_language(item["question"], answer)   # 跟 /ask 一樣的後處理
    latency = time.perf_counter() - t0          # judge 不算在回應時間裡
    return grade(item, hits, answer, latency, gen_usage, client, use_judge, cfg)


def regrade_one(item, old, chunks_by_id, client, cfg):
    """重評舊答案：答案、檢索結果、延遲都沿用舊紀錄，只有評分是新的。"""
    hits = [(h["score"], chunks_by_id[h["id"]]) for h in old["retrieved"]]
    return grade(item, hits, old["answer"], old["latency_s"], old.get("gen_usage"), client, True, cfg)


def grade(item, hits, answer, latency, gen_usage, client, use_judge, cfg):
    retrieved = [a for _, c in hits for a in articles_in(c)]
    expected = set(item["expected_articles"])
    refused = is_refusal(answer, item["lang"])

    row = {
        "id": item["id"],
        "lang": item["lang"],
        "category": item["category"],
        "question": item["question"],
        "should_answer": item["should_answer"],
        "answer": answer,
        "refused": refused,
        "latency_s": round(latency, 2),
        "retrieved": [{"id": c["id"], "score": round(s, 3), "injected_from": c.get("injected_from", [])}
                      for s, c in hits],
        "expected_articles": item["expected_articles"],
    }
    if gen_usage:
        row["gen_usage"] = gen_usage

    if item["should_answer"]:
        found = expected & set(retrieved)
        row["retrieval_recall"] = len(found) / len(expected)     # 應引用的條文抓到幾成
        row["missed_articles"] = sorted(expected - found)
        if refused:
            # 該回答卻拒答：答案算錯；沒有引用，所以不列入引用正確率（記成 None）
            row.update(correct=False, citations_supported=None, judge_reason="refused")
        elif use_judge:
            verdict, row["judge_usage"] = stage("judge", judge, client, item, hits, answer,
                                                cfg["judge_model"], cfg["judge_effort"])
            row.update(correct=verdict["correct"],
                       citations_supported=verdict["citations_supported"],
                       key_facts=verdict["key_facts"],
                       bonus_facts=verdict["bonus_facts"],
                       judge_reason=verdict["reason"])
        # 程式檢查：引用的編號必須真的存在（例如只給 3 段卻引用 [4]）
        bad = [n for n in cited_labels(answer) if not 1 <= n <= len(hits)]
        if bad:
            row["citations_supported"] = False
            row["invalid_citations"] = bad
    else:
        # 拒答題：要拒答，而且要用問題的語言
        row["correct_refusal"] = refused
    return row


def rate(values):
    values = [v for v in values if v is not None]
    return round(sum(values) / len(values), 3) if values else None


def token_totals(rows, key):
    """加總 tokens；思考 tokens 跟 output 一樣按輸出價計費，所以另外列出來看占多少。"""
    total = {"input": 0, "output": 0, "thoughts": 0}
    n = 0
    for r in rows:
        if key in r:
            n += 1
            for f in total:
                total[f] += r[key][f]
    per_q = {f: round(v / n) for f, v in total.items()} if n else None
    return {"calls": n, "total": total, "per_question": per_q}


def summarize(rows, k, use_judge, cfg):
    answerable = [r for r in rows if r["should_answer"]]
    refusal = [r for r in rows if not r["should_answer"]]
    latencies = sorted(r["latency_s"] for r in rows)
    p95 = latencies[min(len(latencies) - 1, int(0.95 * len(latencies)))] if latencies else None

    metrics = {
        # 每題的 recall 取平均；另外看「應引用條文全部抓到」的題目比例
        "retrieval_hit_rate": rate([r["retrieval_recall"] for r in answerable]),
        "retrieval_all_found_rate": rate([r["retrieval_recall"] == 1 for r in answerable]),
        "answer_accuracy": rate([r.get("correct") for r in answerable]) if use_judge else None,
        # 引用正確率只看「有回答」的題目；拒答沒有引用，算進來會讓這個指標跟誤拒混在一起
        "citation_accuracy": rate([r.get("citations_supported") for r in answerable if not r["refused"]]) if use_judge else None,
        "correct_refusal_rate": rate([r["correct_refusal"] for r in refusal]),
        "false_refusal_rate": rate([r["refused"] for r in answerable]),
        "latency_p95_seconds": p95,
    }

    by_category = {}
    for cat in sorted({r["category"] for r in answerable}):
        rs = [r for r in answerable if r["category"] == cat]
        by_category[cat] = {
            "n": len(rs),
            "retrieval_hit_rate": rate([r["retrieval_recall"] for r in rs]),
            "answer_accuracy": rate([r.get("correct") for r in rs]) if use_judge else None,
        }

    # 中英文題分開看，整體分數會蓋掉其中一種語言的退步（docs/decisions/0012：中文題是主指標）
    by_language = {}
    for lang in ("zh", "en"):
        rs = [r for r in answerable if r["lang"] == lang]
        if not rs:
            continue
        by_language[lang] = {
            "n": len(rs),
            "retrieval_hit_rate": rate([r["retrieval_recall"] for r in rs]),
            "answer_accuracy": rate([r.get("correct") for r in rs]) if use_judge else None,
            "citation_accuracy": rate([r.get("citations_supported") for r in rs if not r["refused"]]) if use_judge else None,
            "false_refusal_rate": rate([r["refused"] for r in rs]),
        }

    passed = {}
    for name, target in TARGETS.items():
        value = metrics.get(name)
        if value is None:
            continue
        passed[name] = value <= target if name == "latency_p95_seconds" else value >= target

    return {
        "run_at": datetime.now().isoformat(timespec="seconds"),
        "questions": len(rows),
        "top_k": k,
        "chunks_file": search.CHUNKS_FILE,
        "model": cfg["model"],
        "effort": cfg["effort"] or "default",
        "model_location": cfg["location"],
        "judge": cfg["judge_model"] if use_judge else None,
        "judge_effort": (cfg["judge_effort"] or "default") if use_judge else None,
        "rejudged_from": cfg["rejudged_from"],
        "tokens": {"generate": token_totals(rows, "gen_usage"), "judge": token_totals(rows, "judge_usage")},
        "metrics": metrics,
        "targets": TARGETS,
        "passed": passed,
        "by_language": by_language,
        "by_category": by_category,
    }


def check_gates(summary):
    """回傳 [(指標, 數值, 門檻, 是否通過)]；有題目跑失敗（例如 429）也算不通過，不能少算題目就過關。"""
    results = []
    for name, (op, limit) in CI_GATES.items():
        value = summary["metrics"].get(name)
        ok = value is not None and (value >= limit if op == ">=" else value <= limit)
        results.append((name, value, f"{op} {limit}", ok))
    results.append(("failed_questions", summary["failed"], "== 0", summary["failed"] == 0))
    return results


def write_step_summary(summary, gates, detail_rows):
    """在 GitHub Actions 的執行頁面顯示結果表（環境變數 GITHUB_STEP_SUMMARY 是 GitHub 提供的檔案路徑）。"""
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    if not path:
        return
    lines = [f"## Eval: {summary['questions']} 題，{summary['model']}（effort {summary['effort']}）", "",
             "| 指標 | 數值 | 門檻 | 結果 |", "| --- | --- | --- | --- |"]
    for name, value, limit, ok in gates:
        lines.append(f"| {name} | {value} | {limit} | {'✅' if ok else '❌'} |")
    lines.append(f"| latency_p95_seconds | {summary['metrics']['latency_p95_seconds']} | 只記錄 | |")
    wrong = [r for r in detail_rows if r.get("correct") is False or r.get("correct_refusal") is False]
    if wrong:
        lines += ["", "### 答錯的題目", ""]
        lines += [f"- {r['id']}（{r['category']}）：{r.get('judge_reason', '')[:150]}" for r in wrong]
    lines.append(f"\ngolden_sha `{summary['golden_sha']}`")
    with open(path, "a", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


def file_sha(path):
    """記下這次用的是哪一版測試集：測試集改過，分數就不能直接跟舊的比。"""
    data = Path(path).read_bytes().replace(b"\r\n", b"\n")     # Windows 和 Linux 的換行不同，先統一再算
    return hashlib.sha256(data).hexdigest()[:12]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--k", type=int, default=search.TOP_K)
    parser.add_argument("--limit", type=int)
    parser.add_argument("--ids", help="逗號分隔，例如 q001,q002")
    parser.add_argument("--ids-file", help="一行一個題號的檔案，# 後面是註解，例如 eval/ci_ids.txt")
    parser.add_argument("--ci", action="store_true", help="依 CI_GATES 判斷，沒過就回傳失敗（exit code 1）")
    parser.add_argument("--no-judge", action="store_true")
    parser.add_argument("--model", default=GEN_MODEL, help="回答用的部署名稱，例如 chat-terra 或 chat-luna")
    parser.add_argument("--effort", default=GEN_EFFORT, help="回答的推理強度，例如 low / medium / high（預設同 /ask）")
    parser.add_argument("--judge-model", default=JUDGE_MODEL,
                        help="評分用的部署名稱。比較不同回答模型時，judge 要固定，分數才能比")
    parser.add_argument("--judge-effort", default=None)
    parser.add_argument("--rejudge", help="舊的明細檔：不重新回答，只用現在的 judge 重評")
    parser.add_argument("--sleep", type=float, default=2.0,
                        help="每題之間等幾秒，避免連續請求撞到 429（預設 2 秒）")
    args = parser.parse_args()

    with open(GOLDEN_FILE, encoding="utf-8") as f:
        items = [json.loads(line) for line in f if line.strip()]
    wanted = set(args.ids.split(",")) if args.ids else set()
    if args.ids_file:
        with open(args.ids_file, encoding="utf-8") as f:
            wanted |= {line.split("#")[0].strip() for line in f} - {""}
    if wanted:
        missing = wanted - {i["id"] for i in items}
        if missing:
            sys.exit(f"測試集裡找不到這些題號：{sorted(missing)}")
        items = [i for i in items if i["id"] in wanted]
    if args.limit:
        items = items[: args.limit]

    cfg = {"model": args.model, "effort": args.effort, "location": GEN_LOCATION,
           "judge_model": args.judge_model, "judge_effort": args.judge_effort, "rejudged_from": None}

    chunks = search.load_chunks()
    chunks_by_id = {c["id"]: c for c in chunks}
    old_rows = {}
    if args.rejudge:
        if args.no_judge:
            sys.exit("--rejudge 就是要重新評分，不能跟 --no-judge 一起用")
        with open(args.rejudge, encoding="utf-8") as f:
            old_rows = {r["id"]: r for r in map(json.loads, f)}
        items = [i for i in items if i["id"] in old_rows]
        # 回答的模型、位置以舊紀錄為準，報表才不會寫成是現在的模型回答的
        old = json.loads(Path(args.rejudge.replace(".jsonl", "-summary.json")).read_text(encoding="utf-8"))
        args.k = old["top_k"]
        cfg.update(model=old["model"], effort=old.get("effort") or old.get("thinking"),
                   location=old["model_location"], rejudged_from=Path(args.rejudge).name)
    client = make_client()

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    detail_path = RESULTS_DIR / f"{stamp}.jsonl"

    rows, failed_ids = [], []
    with open(detail_path, "w", encoding="utf-8") as out:
        for n, item in enumerate(items, start=1):
            # 先印出正在跑哪一題：一題可能要十幾秒，沒有輸出會以為程式卡住
            print(f"[{n}/{len(items)}] {item['id']} running...", end="\r", flush=True)
            try:
                if old_rows:
                    row = regrade_one(item, old_rows[item["id"]], chunks_by_id, client, cfg)
                else:
                    row = evaluate_one(item, chunks, client, args.k, not args.no_judge, cfg)
            except Exception as e:
                # 單題失敗（例如重試後還是 429）就記下來跳過，不讓整批白跑
                print(f"[{n}/{len(items)}] {item['id']} ERROR {e}")
                failed_ids.append(item["id"])
                if len(failed_ids) >= 3 and not rows:
                    # 一開始就連續失敗，通常是額度用完或設定錯，後面也會一直失敗，不如先停
                    print("前 3 題都失敗，先停下來。等幾分鐘再跑，或檢查 AZURE_OPENAI_ENDPOINT、az login 和角色權限。")
                    break
                time.sleep(args.sleep)
                continue
            rows.append(row)
            out.write(json.dumps(row, ensure_ascii=False) + "\n")
            mark = ("OK " if row.get("correct", row.get("correct_refusal")) else "X  ") \
                if ("correct" in row or "correct_refusal" in row) else "-  "
            recall = row.get("retrieval_recall")
            recall_txt = f"recall {recall:.2f}" if recall is not None else "refusal q"
            print(f"[{n}/{len(items)}] {mark}{item['id']} {item['category']:<13} {recall_txt}  {row['latency_s']}s")
            time.sleep(args.sleep)

    summary = summarize(rows, args.k, not args.no_judge, cfg)
    summary["failed"] = len(items) - len(rows)
    summary["failed_ids"] = failed_ids
    summary["golden_sha"] = file_sha(GOLDEN_FILE)
    summary_path = RESULTS_DIR / f"{stamp}-summary.json"
    summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    print("\n== Summary ==")
    for name, value in summary["metrics"].items():
        status = {True: "PASS", False: "FAIL"}.get(summary["passed"].get(name), "")
        target = TARGETS.get(name)
        print(f"{name:<26} {value!s:<8} {('target ' + str(target)) if target else '':<14} {status}")
    print("\nBy question language (answerable questions; zh is the primary metric):")
    m = summary["metrics"]
    overall = {"n": sum(v["n"] for v in summary["by_language"].values()), **m}
    for lang, v in [*summary["by_language"].items(), ("all", overall)]:
        print(f"  {lang:<4} n={v['n']:<3} accuracy {v['answer_accuracy']}  retrieval {v['retrieval_hit_rate']}"
              f"  citations {v['citation_accuracy']}  false refusals {v['false_refusal_rate']}")
    print("\nBy category:")
    for cat, m in summary["by_category"].items():
        print(f"  {cat:<14} n={m['n']:<3} retrieval {m['retrieval_hit_rate']}  accuracy {m['answer_accuracy']}")
    print(f"\nModel: {summary['model']} (effort {summary['effort']})  judge: {summary['judge']}")
    for step, t in summary["tokens"].items():
        if t["per_question"]:
            pq = t["per_question"]
            print(f"  {step:<9} tokens/question  input {pq['input']}  output {pq['output']}  thoughts {pq['thoughts']}")
    print(f"\nDetails: {detail_path}\nSummary: {summary_path}")
    if failed_ids:
        print(f"\n{len(failed_ids)} 題失敗，沒有算進分數。補跑：python eval/run_eval.py --ids {','.join(failed_ids)}")

    if args.ci:
        gates = check_gates(summary)
        write_step_summary(summary, gates, rows)
        print("\n== CI gates ==")
        for name, value, limit, ok in gates:
            print(f"{name:<22} {value!s:<8} {limit:<8} {'PASS' if ok else 'FAIL'}")
        if not all(ok for *_, ok in gates):
            sys.exit(1)      # 讓 GitHub Actions 這一步失敗，後面的部署就不會跑


if __name__ == "__main__":
    main()
