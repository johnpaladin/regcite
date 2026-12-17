"""regcite HTTP API：只負責接請求、回應格式和錯誤處理；RAG 邏輯在 src/rag/。

本機啟動（在 repo 根目錄，先 az login）：
    $env:AZURE_OPENAI_ENDPOINT = "https://<資源名稱>.cognitiveservices.azure.com"
    uvicorn src.api:app --reload

測試：打開 http://localhost:8000/docs 用網頁介面試
"""
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from pydantic import BaseModel, Field

from src import identity
from src.rag import answer, retrieve
from src.rag.access import DEFAULT_ROLE, ROLES
from src.rag.client import make_client

# 線上（EASY_AUTH=true）：角色來自 Entra ID 的登入資訊，每個請求各自判斷。
# 本機沒有 Easy Auth：用 USER_ROLE 模擬，沒設就是權限最小的 staff。
# 角色不能放在 /ask 的請求內容裡，否則任何人都能自稱法遵
EASY_AUTH = os.environ.get("EASY_AUTH") == "true"
USER_ROLE = os.environ.get("USER_ROLE", DEFAULT_ROLE)
if USER_ROLE not in ROLES:
    raise RuntimeError(f"USER_ROLE must be one of {ROLES}, got {USER_ROLE!r}")
if EASY_AUTH and "USER_ROLE" in os.environ:
    raise RuntimeError("USER_ROLE is for local use only; unset it when EASY_AUTH=true")


def current_role(request):
    if not EASY_AUTH:
        return USER_ROLE
    try:
        return identity.role_from_headers(request.headers.getlist(identity.HEADER))
    except identity.NotSignedIn as e:
        print(f"/ask refused: {e}")
        raise HTTPException(status_code=401, detail="Sign-in required")


# ---- 請求與回應的格式 ----
# 用 pydantic 定義：FastAPI 會自動檢查輸入、產生 /docs 文件。
class AskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=1000)
    top_k: int = Field(default=retrieve.TOP_K, ge=1, le=10)


class Source(BaseModel):
    label: int            # 回答裡的 [1]、[2] 對應到這裡
    id: str
    title: str
    article: str
    score: float
    url: str
    definitions_from: list[str] = []   # 這段有注入哪幾條的定義，例如 ["G0380252-2"]


class AskResponse(BaseModel):
    answer: str
    sources: list[Source]
    role: str             # 這次用哪個角色過濾，方便確認權限有沒有設對
    model: str
    model_location: str


# ---- 啟動時只做一次的事 ----
# 法條和模型 client 在啟動時載入一次，放在 state 裡；
# 不要每個請求都重讀 105 塊向量、重建連線。
state = {}


@asynccontextmanager
async def lifespan(app: FastAPI):
    state["chunks"] = retrieve.load_chunks()
    state["client"] = make_client()       # embedding 和生成共用同一個 Foundry 資源
    yield
    state.clear()


app = FastAPI(title="regcite", lifespan=lifespan)


@app.get("/health")
def health():
    """Container Apps 用來確認服務活著。"""
    return {"status": "ok", "chunks": len(state.get("chunks", []))}


@app.post("/ask", response_model=AskResponse)
def ask(req: AskRequest, request: Request):
    role = current_role(request)      # 放在最前面：沒有登入資訊就不呼叫模型
    client = state["client"]
    try:
        query_vec = retrieve.embed_query(req.question, client=client)
        hits = retrieve.top_k(query_vec, state["chunks"], k=req.top_k, role=role)
        text, _ = answer.generate(client, answer.build_prompt(req.question, hits))
        text = answer.fix_refusal_language(req.question, text)
    except Exception as e:
        # 不把內部錯誤細節直接丟給使用者，只回一般訊息；細節看伺服器 log
        print(f"/ask failed: {e!r}")
        if getattr(e, "status_code", None) == 429:
            # 重試幾次後還是 429：告訴使用者稍後再試，而不是「壞掉了」
            raise HTTPException(status_code=503, detail="Model is busy, please retry in a minute")
        raise HTTPException(status_code=502, detail="Upstream model call failed")

    sources = [
        Source(label=label, id=c["id"], title=c["title"], article=c["article"],
               score=round(score, 3), url=c["source"],
               definitions_from=c.get("injected_from", []))
        for label, (score, c) in enumerate(hits, start=1)
    ]
    return AskResponse(answer=text, sources=sources, role=role,
                       model=answer.GEN_MODEL, model_location=answer.GEN_LOCATION)
