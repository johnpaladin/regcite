"""把 data/raw/*_<lang>.md 的法規切成條文塊、產生 embedding，存到 data/chunks_<lang>.jsonl。

用法：
    python src/ingest.py                  # 中文原文（預設），需要先 az login
    python src/ingest.py --lang en        # 英文譯本（只用來比較，見 docs/decisions/0012）
    python src/ingest.py --internal       # data/internal/ 的虛構內部文件，存到 data/chunks_internal_zh.jsonl
    python src/ingest.py --dry-run        # 只切塊、印統計，不呼叫 API

中文 .md 由 src/pdf_to_md.py 從官方 PDF 轉出。
"""
import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))   # 讓 `from src import ...` 找得到

RAW_DIR = Path("data/raw")
INTERNAL_DIR = Path("data/internal")    # 跟公開法規分開存放，索引也分開，不會放進公開的 image
GLOSSARY_FILE = Path("data/glossary.json")
# 超過這個長度的條文，依段落再拆。中文比英文精簡：同一批條文，中文約 2.8 萬字、英文約 12.6 萬字元，
# 所以中文的上限按比例縮小，讓每塊裝的內容量接近，比較中英文時才不會混進「塊的大小不同」這個因素。
MAX_CHARS = {"en": 2000, "zh": 450}
BATCH = 16                # 一次送幾塊去做 embedding


def parse_header(lines):
    """讀檔案開頭的 metadata：第一行是 '# 法規名稱'，下面是 '- PCODE: xxx' 這種列表。"""
    meta = {"title": lines[0].lstrip("# ").strip()}
    for line in lines[1:]:
        if line.startswith("## "):          # 碰到第一條條文就停
            break
        m = re.match(r"- (\w[\w ]*?): (.+)", line)
        if m:
            meta[m.group(1).lower()] = m.group(2).strip()   # 'PCODE' -> 'pcode'
    return meta


def split_articles(text):
    """依 '## Article N' 切開，回傳 [(條號, 條文內容), ...]。"""
    # re.split 用括號把條號「抓」出來，結果長這樣：
    # [開頭的 metadata, '1', '第1條內容', '2', '第2條內容', ...]
    parts = re.split(r"^## Article (\S+)\s*$", text, flags=re.MULTILINE)
    pairs = []
    for i in range(1, len(parts), 2):      # 從 index 1 開始，每次跳 2 格
        article_no = parts[i]
        body = parts[i + 1].strip()
        pairs.append((article_no, body))
    return pairs


def split_long(body, max_chars):
    """條文太長時，依空行（段落）切開，再把相鄰段落湊到不超過 max_chars。

    為什麼不每 2000 字硬切：會把一句話或一款規定切成兩半，
    兩塊都只剩半個意思，檢索時哪一塊都對不上。
    """
    if len(body) <= max_chars:
        return [body]
    paragraphs = [p.strip() for p in body.split("\n\n") if p.strip()]
    pieces, current = [], ""
    for p in paragraphs:
        # 加上這段會超過上限，而且 current 已經有內容 → 先收一塊
        if current and len(current) + len(p) + 2 > max_chars:
            pieces.append(current)
            current = p
        else:
            current = f"{current}\n\n{p}" if current else p
    if current:
        pieces.append(current)
    return pieces


def load_glossary():
    """讀「名詞 → 定義」表。這張表是人工整理、要給法遵人員審過的，不是程式自動猜的。"""
    if not GLOSSARY_FILE.exists():
        return []
    return json.loads(GLOSSARY_FILE.read_text(encoding="utf-8"))


# 各語言的格式：條文標題、定義區塊的標題與每一行
FORMATS = {
    "en": {"heading": "{title}, Article {article}",
           "defs_header": "[Definitions referenced above, from {title}]",
           "def_line": '- "{term}" (Article {article}): {definition}'},
    "zh": {"heading": "{title} 第 {article} 條",
           "defs_header": "[上文用語的定義，出自{title}]",
           "def_line": "- 「{term}」（第 {article} 條）：{definition}"},
}


def glossary_for(lang, glossary):
    """把定義表轉成該語言的欄位：英文用 term/pattern/definition，中文用 zh_ 開頭的欄位。"""
    prefix = "" if lang == "en" else f"{lang}_"
    return [{"pcode": g["pcode"], "defined_in": g["defined_in"], "term": g[prefix + "term"],
             "pattern": g[prefix + "pattern"], "definition": g[prefix + "definition"]} for g in glossary]


def inject_definitions(chunk, glossary, fmt):
    """定義注入：條文只寫「一定金額」，數字寫在第 2 條 → 把定義接在這塊後面。

    - chunk["text"] 保持原文：引用、顯示給使用者看的都是原文。
    - chunk["context_text"] = 原文 + 用到的定義：拿來做 embedding、給模型讀。
    - chunk["injected_from"] 記下定義來自哪一條，eval 和回應都看得到，不會變成黑箱。
    """
    used = [g for g in glossary
            if g["pcode"] == chunk["pcode"]
            and g["defined_in"] != chunk["article"]           # 定義條文本身不用再注入
            and re.search(g["pattern"], chunk["text"], flags=re.IGNORECASE)]
    chunk["context_text"] = chunk["text"]
    chunk["injected_from"] = []
    if not used:
        return
    lines = []
    for g in used:
        lines.append(fmt["def_line"].format(term=g["term"], article=g["defined_in"], definition=g["definition"]))
        key = f'{g["pcode"]}-{g["defined_in"]}'
        if key not in chunk["injected_from"]:
            chunk["injected_from"].append(key)
    chunk["context_text"] += "\n\n" + fmt["defs_header"].format(title=chunk["title"]) + "\n" + "\n".join(lines)


def build_chunks(lang="zh", source_dir=RAW_DIR):
    fmt = FORMATS[lang]
    chunks = []
    for path in sorted(source_dir.glob(f"*_{lang}.md")):
        text = path.read_text(encoding="utf-8")
        meta = parse_header(text.splitlines())
        for article_no, body in split_articles(text):
            pieces = split_long(body, MAX_CHARS[lang])
            for n, piece in enumerate(pieces, start=1):
                chunk_id = f"{meta['pcode']}-art-{article_no}"
                if len(pieces) > 1:
                    chunk_id += f"-p{n}"
                chunks.append({
                    "id": chunk_id,
                    "pcode": meta["pcode"],
                    "title": meta["title"],
                    "article": article_no,
                    "part": n,
                    "source": meta.get("source", ""),
                    "lang": lang,
                    # 前面加「法規名稱 + 條號」，embedding 才知道這段屬於哪部法
                    "text": fmt["heading"].format(title=meta["title"], article=article_no) + f"\n\n{piece}",
                })
    glossary = glossary_for(lang, load_glossary())
    for c in chunks:
        inject_definitions(c, glossary, fmt)
    return chunks


def embed_all(chunks):
    """分批呼叫 embedding，把向量放進 chunk['embedding']。"""
    from src.rag import retrieve                # 放在這裡 import：--dry-run 不用裝套件
    from src.rag.client import make_client

    client = make_client()
    for start in range(0, len(chunks), BATCH):
        batch = chunks[start:start + BATCH]
        # 用注入定義後的文字做 embedding：問「門檻多少錢」時，帶有 NT$500,000 的那塊才對得上
        vectors = retrieve.embed_texts([c["context_text"] for c in batch], client)
        for chunk, vector in zip(batch, vectors):
            chunk["embedding"] = vector
            chunk["embed_deployment"] = retrieve.EMBED_DEPLOYMENT    # 記下用哪個模型建的，載入時會檢查
        print(f"[{start + len(batch)}/{len(chunks)}]")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--lang", choices=["zh", "en"], default="zh", help="zh：中文原文（具法律效力）；en：英文譯本")
    parser.add_argument("--internal", action="store_true", help="處理虛構的內部文件（只有中文）")
    parser.add_argument("--dry-run", action="store_true", help="只切塊，不呼叫 API")
    args = parser.parse_args()
    if args.internal and args.lang != "zh":
        parser.error("--internal 只有中文")
    out_file = Path(f"data/chunks_{'internal_' if args.internal else ''}{args.lang}.jsonl")

    chunks = build_chunks(args.lang, INTERNAL_DIR if args.internal else RAW_DIR)
    lengths = [len(c["text"]) for c in chunks]
    print(f"{len(chunks)} 塊，平均 {sum(lengths) // len(lengths)} 字元，最長 {max(lengths)} 字元")
    injected = [c for c in chunks if c["injected_from"]]
    print(f"注入定義：{len(injected)} 塊")
    for c in injected:
        print(f"  {c['id']:<22} ← {', '.join(c['injected_from'])}")

    if args.dry_run:
        if injected:
            print("-" * 40, "範例：", injected[0]["id"])
            print(injected[0]["context_text"][-400:])
        return

    embed_all(chunks)
    with out_file.open("w", encoding="utf-8") as f:
        for c in chunks:
            f.write(json.dumps(c, ensure_ascii=False) + "\n")   # JSONL：一行一塊
    print(f"已寫入 {out_file}")


if __name__ == "__main__":
    main()
