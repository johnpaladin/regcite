"""從登入資訊判斷角色的離線測試：用假的 header，不需要 Azure。"""
import base64
import contextlib
import io
import json
import unittest

from src.identity import NotSignedIn, role_from_headers

LONG_NAME = "http://schemas.microsoft.com/ws/2008/06/identity/claims/role"


def header(*claims):
    body = {"auth_typ": "aad", "claims": [{"typ": t, "val": v} for t, v in claims]}
    return base64.b64encode(json.dumps(body).encode()).decode()


class IdentityTest(unittest.TestCase):
    def test_compliance_role(self):
        for name in ("roles", LONG_NAME):
            self.assertEqual(role_from_headers([header((name, "compliance"))]), "compliance")

    def test_staff_role(self):
        self.assertEqual(role_from_headers([header(("roles", "staff"))]), "staff")

    def test_no_role_is_staff_and_log_has_no_personal_data(self):
        log = io.StringIO()
        with contextlib.redirect_stdout(log):
            self.assertEqual(role_from_headers([header(("name", "Somebody"))]), "staff")
        self.assertNotIn("Somebody", log.getvalue())

    def test_compliance_in_another_claim_does_not_count(self):
        # 例如有人把自己的顯示名稱改成 compliance
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(role_from_headers([header(("name", "compliance"))]), "staff")

    def test_missing_duplicate_or_broken_header_is_refused(self):
        good = header(("roles", "compliance"))
        for values in ([], [good, good], ["not base64 json"], [base64.b64encode(b"[]").decode()]):
            with self.assertRaises(NotSignedIn):
                role_from_headers(values)


if __name__ == "__main__":
    unittest.main()
