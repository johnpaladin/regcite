"""哪個角色可以看哪份文件。檢索前先過濾，看不到的內容不會進到排名，也不會進到 prompt。

權限以「文件」為單位，寫在這裡而不是索引檔裡：改權限不用重做 embedding。
"""
ROLES = ("staff", "compliance")     # 一般行員、法遵人員
DEFAULT_ROLE = "staff"              # 沒有指定角色時，用權限最小的

DOCUMENT_ROLES = {
    # 公開法規：所有人
    "G0380131": {"staff", "compliance"},
    "G0380252": {"staff", "compliance"},
    "G0380262": {"staff", "compliance"},
    "I0030047": {"staff", "compliance"},
    # 虛構的內部文件：只有法遵
    "INT-COMP-01": {"compliance"},
}


def check_documents(chunks):
    """索引裡有文件沒設定權限就不啟動：漏設定時要報錯，不能默默變成公開。"""
    missing = sorted({c["pcode"] for c in chunks} - DOCUMENT_ROLES.keys())
    if missing:
        raise RuntimeError(f"這些文件沒有在 src/rag/access.py 設定權限：{', '.join(missing)}")


def visible_to(role, chunks):
    """只留下這個角色可以看的段落。"""
    if role not in ROLES:
        raise ValueError(f"unknown role: {role!r}")
    return [c for c in chunks if role in DOCUMENT_ROLES[c["pcode"]]]
