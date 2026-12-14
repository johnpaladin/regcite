"""把檢索到的法條組成 prompt，請模型只根據這些法條回答，並附上引用。"""
import os

# 回答用的部署名稱：chat-terra（gpt-6.1-terra）或 chat-luna（gpt-6-luna）
GEN_MODEL = os.environ.get("CHAT_DEPLOYMENT", "chat-terra")
# 顯示在回應裡，讓使用者知道資料在哪裡處理。
# 目前兩個 chat 部署都是 GlobalStandard：請求可能在任何 Azure 區域處理，不保證留在亞太。
GEN_LOCATION = os.environ.get("MODEL_LOCATION", "Global (resource: japaneast)")
# 推理強度，例如 none / low / medium / high；不設就用模型預設。推理 tokens 也要付費，而且會拉長回應時間。
GEN_EFFORT = os.environ.get("REASONING_EFFORT") or None

# 系統指示：把「只能根據提供的法條」「每句都要引用」寫死在這裡，
# 這是法遵情境的底線，不讓使用者的問題改掉。
SYSTEM_PROMPT = """You are a compliance Q&A assistant for a Taiwanese bank.
Answer ONLY from the regulation excerpts provided. Rules:
1. Cite every claim with the excerpt label in square brackets, e.g. [1] or [2][3].
2. If the excerpts do not contain the answer, reply with one sentence saying so,
   in the same language as the question, and nothing else:
   - English: "The provided regulations do not answer this question."
   - Chinese: "提供的法規沒有回答這個問題。"
3. Do not use outside knowledge. Do not guess numbers, amounts, or agency names.
4. Always answer in the same language as the question, including refusals."""

# 拒答固定句，要跟 SYSTEM_PROMPT 裡寫的一致
REFUSALS = {
    "en": "The provided regulations do not answer this question.",
    "zh": "提供的法規沒有回答這個問題。",
}


def build_prompt(question, hits):
    """把檢索到的法條編號成 [1] [2] [3]，接在問題前面。"""
    blocks = []
    for label, (_, c) in enumerate(hits, start=1):
        # context_text = 原文 + 注入的定義（例如「一定金額」= NT$500,000）；舊的 chunks 沒有這欄就用原文
        blocks.append(f"[{label}] {c.get('context_text', c['text'])}")
    excerpts = "\n\n---\n\n".join(blocks)
    return f"Regulation excerpts:\n\n{excerpts}\n\nQuestion: {question}"


def question_lang(question):
    """問題裡有中文字就當中文題，否則當英文題。"""
    return "zh" if any("一" <= ch <= "鿿" for ch in question) else "en"


def fix_refusal_language(question, answer):
    """模型拒答時，換成題目語言的那一句固定拒答句。

    2026-12-08 eval：思考設 minimal 時，模型常在英文題回中文拒答句。
    拒答句是固定的，語言可以由程式保證，不必靠模型遵守指示。
    """
    if any(r.rstrip("。.") in answer for r in REFUSALS.values()):
        return REFUSALS[question_lang(question)]
    return answer


def usage_of(resp):
    """把這次呼叫用了多少 tokens 記下來，eval 用來算每題成本。thoughts 是推理用掉的 tokens。"""
    u = resp.usage
    details = u.completion_tokens_details
    thoughts = (details.reasoning_tokens or 0) if details else 0
    # completion_tokens 已經包含推理 tokens，扣掉後 output 才是使用者看到的答案長度
    return {"input": u.prompt_tokens, "output": u.completion_tokens - thoughts, "thoughts": thoughts}


def generate(client, prompt, model=None, effort=None):
    """產生回答，回傳 (答案, tokens 用量)。model、effort 沒給就用環境變數的設定。"""
    effort = effort or GEN_EFFORT
    options = {"reasoning_effort": effort} if effort else {}
    resp = client.chat.completions.create(
        model=model or GEN_MODEL,
        messages=[{"role": "system", "content": SYSTEM_PROMPT},
                  {"role": "user", "content": prompt}],
        **options,
    )
    answer = resp.choices[0].message.content
    if not answer:
        # 例如被內容過濾擋下：當成錯誤處理，不要回空白答案給使用者
        raise RuntimeError(f"empty answer, finish_reason={resp.choices[0].finish_reason}")
    return answer, usage_of(resp)
