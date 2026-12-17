"""問題 → 向量 → 從 data/chunks.jsonl 找出最相關的幾段法條。

用法（在 repo 根目錄）：
    python -m src.rag.retrieve "What must a bank do when it suspects money laundering?"
"""
import json
import os
import sys

import numpy as np

from src.rag.access import DEFAULT_ROLE, check_documents, visible_to
from src.rag.client import make_client

# 預設英文版；中文原文版設成 data/chunks_zh.jsonl（見 docs/decisions/0012）。可以用逗號接多個索引檔
CHUNKS_FILE = os.environ.get("CHUNKS_FILE", "data/chunks.jsonl")
# Azure 呼叫的是「部署名稱」，不是模型名稱：embed-large 背後是 text-embedding-3-large
EMBED_DEPLOYMENT = os.environ.get("EMBED_DEPLOYMENT", "embed-large")
EMBED_DIM = 768        # ingest.py 也用這個值；建索引和查詢的維度、模型要一樣，向量才能比較
# 2026-12-10 eval（20 題）：取 3 段有 2 題沒抓到條文而誤拒，取 5 段後誤拒為 0，每題回答成本約多 37%
TOP_K = 5


def load_chunks():
    chunks = []
    for path in CHUNKS_FILE.split(","):
        with open(path.strip(), encoding="utf-8") as f:
            chunks += [json.loads(line) for line in f]
    # 不同模型的向量就算維度一樣也不能比：不會報錯，只會找到錯的法條，所以啟動時就擋下來
    if any(c.get("embed_deployment") != EMBED_DEPLOYMENT for c in chunks):
        raise RuntimeError(f"{CHUNKS_FILE} 不是用 {EMBED_DEPLOYMENT} 建的，請先執行 python src/ingest.py")
    check_documents(chunks)
    return chunks


def embed_texts(texts, client):
    """把多段文字一次轉成向量，回傳順序跟輸入一樣。"""
    resp = client.embeddings.create(model=EMBED_DEPLOYMENT, input=texts, dimensions=EMBED_DIM)
    return [d.embedding for d in sorted(resp.data, key=lambda d: d.index)]


def embed_query(question, client=None):
    """client 可以從外面傳進來（API 會重複用同一個），沒傳就自己建。"""
    return np.array(embed_texts([question], client or make_client())[0])


def top_k(query_vec, chunks, k=TOP_K, role=DEFAULT_ROLE):
    """先濾掉這個角色不能看的段落，再排名。cosine 相似度 = 兩個向量的夾角有多小，1 最像、0 無關。"""
    chunks = visible_to(role, chunks)
    if not chunks:
        return []
    matrix = np.array([c["embedding"] for c in chunks])      # 形狀：(塊數, 768)
    # 先把每個向量除以自己的長度（正規化），之後內積就等於 cosine
    matrix = matrix / np.linalg.norm(matrix, axis=1, keepdims=True)
    q = query_vec / np.linalg.norm(query_vec)
    scores = matrix @ q                                      # 一次算出所有塊的分數
    best = np.argsort(scores)[::-1][:k]                      # 分數由大到小，取前 k 個
    return [(float(scores[i]), chunks[i]) for i in best]


def main():
    if len(sys.argv) < 2:
        print('用法：python -m src.rag.retrieve "你的問題"')
        return
    question = sys.argv[1]
    chunks = load_chunks()
    for score, c in top_k(embed_query(question), chunks):
        print(f"\n[{score:.3f}] {c['title']} 第 {c['article']} 條  ({c['id']})")
        print(f"  {c['source']}")
        print("  " + c["text"].split("\n\n", 1)[1][:300].replace("\n", " ") + " ...")


if __name__ == "__main__":
    main()
