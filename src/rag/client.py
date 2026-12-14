"""建立 Microsoft Foundry（Azure OpenAI 相容）的 client，不用 API key。"""
import os


def make_client():
    """DefaultAzureCredential 會自己找身分：本機用 `az login` 的帳號，
    在 Container Apps 上用 managed identity，程式不用改。
    """
    from azure.identity import DefaultAzureCredential, get_bearer_token_provider
    from openai import OpenAI

    token_provider = get_bearer_token_provider(
        DefaultAzureCredential(), "https://ai.azure.com/.default")
    return OpenAI(
        base_url=os.environ["AZURE_OPENAI_ENDPOINT"].rstrip("/") + "/openai/v1/",
        api_key=token_provider,      # 傳函式進去：token 快過期時會自動換新的
        max_retries=4,               # 429 和 5xx 自動重試，等待時間逐次加長（指數退避）
        timeout=60,
    )
