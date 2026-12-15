FROM python:3.12-slim

# 讓 print() 立刻輸出，不被緩衝 → /ask 失敗時的錯誤才會即時出現在 Container Apps 的 log
ENV PYTHONUNBUFFERED=1

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# 兩種語言都放進去，執行時用環境變數 CHUNKS_FILE 選（線上版用中文，見 infra/main.bicep）
COPY data/chunks.jsonl data/chunks_zh.jsonl ./data/
COPY src/ ./src/

# 程式用相對路徑讀 data/chunks.jsonl、用 from src import search，
# 所以一定要在 /app 底下啟動
CMD ["sh", "-c", "exec uvicorn src.api:app --host 0.0.0.0 --port ${PORT:-8080}"]