"""角色過濾的離線測試：用假向量，不呼叫模型、不花錢。

執行（在 repo 根目錄）：python -m unittest discover tests
"""
import unittest

import numpy as np

from src.rag.access import check_documents
from src.rag.retrieve import top_k

PUBLIC = {"id": "public", "pcode": "G0380131", "embedding": [0.0, 1.0]}
SECRET = {"id": "secret", "pcode": "INT-COMP-01", "embedding": [1.0, 0.0]}
CHUNKS = [PUBLIC, SECRET]
QUERY = np.array([1.0, 0.0])        # 跟 SECRET 完全相同：不過濾的話一定排第一


def ids(**kwargs):
    return [c["id"] for _, c in top_k(QUERY, CHUNKS, **kwargs)]


class AccessTest(unittest.TestCase):
    def test_compliance_sees_the_internal_document(self):
        self.assertEqual(ids(role="compliance"), ["secret", "public"])

    def test_staff_never_sees_it(self):
        self.assertEqual(ids(role="staff"), ["public"])

    def test_filter_runs_before_ranking(self):
        # 先排名再過濾的話，k=1 會只剩被濾掉的 secret，結果是空的
        self.assertEqual(ids(role="staff", k=1), ["public"])

    def test_no_role_means_least_access(self):
        self.assertEqual(ids(), ["public"])

    def test_unknown_role_is_an_error(self):
        with self.assertRaises(ValueError):
            ids(role="admin")

    def test_document_without_access_setting_is_an_error(self):
        with self.assertRaises(RuntimeError):
            check_documents([{"pcode": "NEW-DOC"}])


if __name__ == "__main__":
    unittest.main()
