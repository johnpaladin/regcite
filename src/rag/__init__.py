"""RAG 核心：client（連 Foundry）、retrieve（找法條）、answer（組 prompt、產生回答）。

api.py 和 eval/run_eval.py 都從這裡 import，確保線上和評估走同一條路。
"""
