"""從 Easy Auth 帶進來的登入資訊，判斷使用者的角色。

角色在 Entra 的 app registration 建立（App roles，Value 要跟 src/rag/access.py 的名稱一樣），
在 Enterprise app 指派給人。使用者登入後，角色會出現在 X-MS-CLIENT-PRINCIPAL 這個 header 裡。

只有前面真的有 Easy Auth 時才能相信這個 header，所以要用 EASY_AUTH=true 明確打開（infra/main.bicep 有設）。
"""
import base64
import json

from src.rag.access import DEFAULT_ROLE

HEADER = "x-ms-client-principal"
# Easy Auth 可能把 token 裡的 "roles" 換成這個長名稱，兩種都接受
ROLE_CLAIMS = {"roles", "http://schemas.microsoft.com/ws/2008/06/identity/claims/role"}


class NotSignedIn(Exception):
    """沒有登入資訊，或格式不對。"""


def role_from_headers(values):
    """values：這個 header 的所有值。正常只有一個；沒有或超過一個都拒絕。"""
    if len(values) != 1:
        raise NotSignedIn(f"expected one {HEADER} header, got {len(values)}")
    try:
        claims = json.loads(base64.b64decode(values[0]))["claims"]
        roles = {c["val"] for c in claims if c["typ"] in ROLE_CLAIMS}
        types = sorted({c["typ"] for c in claims})
    except (ValueError, KeyError, TypeError) as e:
        raise NotSignedIn(f"unreadable {HEADER} header") from e
    if "compliance" in roles:
        return "compliance"
    if not roles:
        # 只記欄位名稱、不記內容（內容有姓名和 email）。角色沒傳進來時，靠這行找原因
        print(f"no role claim, using {DEFAULT_ROLE}; claim types: {types}")
    return DEFAULT_ROLE
