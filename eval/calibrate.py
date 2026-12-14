"""比較評審（LLM judge）的判斷和標註檔，算一致率。

用法（在 repo 根目錄）：
    python eval/calibrate.py eval/results/<時間>.jsonl
    python eval/calibrate.py eval/results/<時間>.jsonl --labels eval/calibration/labels-20261214.jsonl

明細檔必須是在標註檔所標的那批答案上評分的結果
（用 run_eval.py --rejudge <labels 的 answers_from> 產生），否則比的不是同一份答案。
"""
import argparse
import json
from pathlib import Path

DEFAULT_LABELS = "eval/calibration/labels-20261214.jsonl"


def load(path):
    with open(path, encoding="utf-8") as f:
        return {r["id"]: r for r in map(json.loads, f)}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("run", help="run_eval.py 產生的明細檔 (.jsonl)")
    parser.add_argument("--labels", default=DEFAULT_LABELS)
    args = parser.parse_args()

    labels = load(args.labels)
    run = load(args.run)
    summary_path = Path(args.run.replace(".jsonl", "-summary.json"))
    if summary_path.exists():
        # 答案來源：重評的話是 rejudged_from，原始執行的話就是明細檔本身
        source = json.loads(summary_path.read_text(encoding="utf-8")).get("rejudged_from") or Path(args.run).name
        expected = {l["answers_from"] for l in labels.values()}
        if source not in expected:
            print(f"警告：這次評分的答案來自 {source}，標註的答案來自 {expected}，比的可能不是同一份答案。\n")

    ids = [i for i in labels if i in run]
    missing = sorted(set(labels) - set(run))
    if missing:
        print(f"明細檔裡沒有這些題目，略過：{missing}\n")

    agree = {"correct": 0, "citations_supported": 0}
    # 混淆表：評審說對/錯 × 標註說對/錯；看評審是偏寬鬆（高估）還是偏嚴格（低估）
    confusion = {"too_lenient": [], "too_strict": []}
    print(f"{'id':6}{'label':>8}{'judge':>8}   note / judge reason")
    for i in ids:
        lab, got = labels[i], run[i]
        for field in agree:
            agree[field] += lab[field] == got.get(field)
        if lab["correct"] != got.get("correct"):
            kind = "too_lenient" if got.get("correct") else "too_strict"
            confusion[kind].append(i)
        if (lab["correct"], lab["citations_supported"]) != (got.get("correct"), got.get("citations_supported")):
            fmt = lambda c, s: ("ok" if c else "WRONG") + ("" if s else "/cite")
            print(f"{i:6}{fmt(lab['correct'], lab['citations_supported']):>8}"
                  f"{fmt(got.get('correct'), got.get('citations_supported')):>8}   "
                  f"label: {lab['note'] or '-'}\n{'':25}judge: {got.get('judge_reason', '')[:200]}")

    n = len(ids)
    print(f"\nAgreement on {n} questions")
    print(f"  correct             {agree['correct']}/{n} = {agree['correct'] / n:.2f}")
    print(f"  citations_supported {agree['citations_supported']}/{n} = {agree['citations_supported'] / n:.2f}")
    print(f"  judge too lenient (said correct, label wrong): {confusion['too_lenient']}")
    print(f"  judge too strict  (said wrong, label correct): {confusion['too_strict']}")
    print(f"  accuracy by label {sum(labels[i]['correct'] for i in ids) / n:.3f}"
          f"  by judge {sum(bool(run[i].get('correct')) for i in ids) / n:.3f}")


if __name__ == "__main__":
    main()
