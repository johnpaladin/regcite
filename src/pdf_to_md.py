"""把全國法規資料庫下載的中文 PDF 轉成 data/raw/<PCODE>_zh.md，格式跟英文版一樣（## Article N）。

用法（在 repo 根目錄，需要 requirements-dev.txt 的 pypdf）：
    python src/pdf_to_md.py

為什麼要轉成 Markdown 再切塊、而不是直接切 PDF：
轉出來的 .md 會 commit 進 repo，誰都能直接讀、能 diff。
法規修正後重新下載 PDF，看 diff 就知道哪幾條變了。
"""
import re
from pathlib import Path

from pypdf import PdfReader

RAW_DIR = Path("data/raw")
SOURCE_URL = "https://law.moj.gov.tw/LawClass/LawAll.aspx?pcode={pcode}"
RETRIEVED = "2026-11-18"          # PDF 下載日，跟 data/SOURCES.md 一致

# 真正的條號是「第 1 條」「第 5-1 條」：阿拉伯數字、前後有空格、單獨一行。
# 內文提到「第三百五十八條」時用國字、沒有空格，不會被誤判成新的一條。
ARTICLE_RE = re.compile(r"^第 (\d+(?:-\d+)?) 條\s*$")
# 新段落的開頭：項次（「2   前項…」）、款（「一、」）、目（「（一）」）、細目（「1.」）
NEW_PARA_RE = re.compile(r"^(\d+\s{2,}|[一二三四五六七八九十]+、|（[一二三四五六七八九十]+）|\d+\.)")
# 一行以這些標點結尾，代表一句話講完了；PDF 在固定寬度斷行時，行尾通常不是這些標點
SENTENCE_END = ("。", "：", "；")


def roc_to_iso(roc):
    """民國 113 年 07 月 31 日 → 2024-07-31"""
    y, m, d = map(int, re.findall(r"\d+", roc))
    return f"{y + 1911}-{m:02d}-{d:02d}"


def join_lines(lines):
    """把 PDF 斷開的行接回句子，段落之間空一行（ingest.py 依空行切長條文）。"""
    paras = []
    for line in (l.strip() for l in lines):
        if not line:
            continue
        starts_new = not paras or paras[-1].endswith(SENTENCE_END) or NEW_PARA_RE.match(line)
        if starts_new:
            paras.append(line)
        else:
            paras[-1] += line          # 中文不用空格，直接接上
    return "\n\n".join(paras)


def convert(pdf_path):
    lines = [l for page in PdfReader(pdf_path).pages for l in page.extract_text().split("\n")]
    pcode = pdf_path.stem.split("_")[0]

    # 開頭：「法規名稱：」可能換行，一直到「修正日期：」或「公布日期：」為止
    title_parts, i = [], 0
    while not re.match(r"(修正|公布)日期：", lines[i]):
        title_parts.append(lines[i].removeprefix("法規名稱：").strip())
        i += 1
    title = "".join(title_parts)
    date_label, roc_date = lines[i].split("：", 1)

    # 條文：從第一個「第 N 條」開始
    articles, current = [], None
    for line in lines[i + 1:]:
        m = ARTICLE_RE.match(line.strip())
        if m:
            current = [m.group(1), []]
            articles.append(current)
        elif current:
            current[1].append(line)

    out = [f"# {title}", "",
           f"- PCODE: {pcode}",
           f"- {date_label}: {roc_date.strip()} ({roc_to_iso(roc_date)})",
           f"- Source: {SOURCE_URL.format(pcode=pcode)}",
           f"- Retrieved: {RETRIEVED}",
           "- Note: Converted from the official PDF by src/pdf_to_md.py. This Chinese text is authoritative.",
           ""]
    for number, body in articles:
        out += [f"## Article {number}", "", join_lines(body), ""]
    return pcode, title, len(articles), "\n".join(out)


def main():
    for pdf in sorted(RAW_DIR.glob("*_zh.pdf")):
        pcode, title, n, md = convert(pdf)
        target = RAW_DIR / f"{pcode}_zh.md"
        target.write_text(md, encoding="utf-8", newline="\n")
        print(f"{target}  {n} 條  {title}")


if __name__ == "__main__":
    main()
