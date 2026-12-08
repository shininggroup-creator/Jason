import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout

import _helpers  # noqa: F401
from tools.jib import learning_queue as lq


class TestNormalize(unittest.TestCase):
    def test_rules(self):
        n = lq.normalize_url
        self.assertEqual(n("http://Example.COM/a/b/?utm_source=x&id=3&utm_medium=y#frag"),
                         "https://example.com/a/b?id=3")
        self.assertEqual(n("https://example.com/"), "https://example.com")
        self.assertEqual(n("https://example.com:443/x"), "https://example.com/x")
        self.assertEqual(n("example.com/x?fbclid=1"), "https://example.com/x")
        self.assertEqual(n("https://example.com:8080/x/"), "https://example.com:8080/x")
        self.assertEqual(n("https://example.com/Path"), "https://example.com/Path")  # path case kept

    def test_classify(self):
        self.assertEqual(lq.classify_error("502 Bad Gateway"), "retryable")
        self.assertEqual(lq.classify_error("rate limit exceeded"), "retryable")
        self.assertEqual(lq.classify_error("404 页面未找到"), "non_retryable")
        self.assertEqual(lq.classify_error("安全验证页"), "non_retryable")
        self.assertEqual(lq.classify_error("weird"), "unknown")
        self.assertEqual(lq.classify_error(""), "unknown")

    def test_status_alias(self):
        self.assertEqual(lq.canon_status("verified"), "已验证")
        self.assertEqual(lq.canon_status("待审核"), "待审核")
        with self.assertRaises(ValueError):
            lq.canon_status("done")


class TestQueue(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.tmp.name, "q.json")

    def tearDown(self):
        self.tmp.cleanup()

    def test_add_dedupe_and_persist(self):
        q = lq.LearningQueue(self.path)
        a, new = q.add("http://example.com/a/?utm_source=t", "A")
        self.assertTrue(new)
        b, new2 = q.add("https://EXAMPLE.com/a")
        self.assertFalse(new2)
        self.assertEqual(a["id"], b["id"])
        q.save()
        q2 = lq.LearningQueue(self.path)
        self.assertEqual(len(q2.items), 1)
        self.assertEqual([f for f in os.listdir(self.tmp.name) if f.endswith(".tmp")], [])

    def test_flow_and_retry(self):
        q = lq.LearningQueue(self.path, max_retries=2)
        it, _ = q.add("https://example.com/1")
        q.add("https://example.com/2")
        got = q.next()
        self.assertEqual(got["id"], it["id"])
        self.assertEqual(got["status"], "进行中")
        q.update(it["id"], "已提交", task_id="t-1")
        q.update(it["id"], "failed", error="502 Bad Gateway")
        r = q.retry(it["id"])
        self.assertEqual((r["status"], r["attempts"], r["task_id"]), ("待办", 1, None))
        q.update(it["id"], "失败", error="timeout")
        q.retry(it["id"])
        q.update(it["id"], "失败", error="timeout")
        r = q.retry(it["id"])
        self.assertEqual(r["status"], "阻塞")
        self.assertIn("max retries", r["history"][-1]["note"])

    def test_non_retryable_blocks(self):
        q = lq.LearningQueue(self.path)
        it, _ = q.add("https://example.com/x")
        q.update(it["id"], "失败", error="404 Not Found")
        self.assertEqual(q.retry(it["id"])["status"], "阻塞")
        with self.assertRaises(ValueError):
            it2, _ = q.add("https://example.com/y")
            q.retry(it2["id"])

    def test_resume(self):
        q = lq.LearningQueue(self.path)
        a, _ = q.add("https://example.com/a")
        b, _ = q.add("https://example.com/b")
        c, _ = q.add("https://example.com/c")
        q.next()                        # a claimed, crashed before submit
        q.update(b["id"], "已提交", task_id="t-b")
        res = q.resume()
        self.assertEqual([i["id"] for i in res["safe_to_redo"]], [a["id"]])
        self.assertEqual([i["id"] for i in res["check_status_first"]], [b["id"]])
        self.assertEqual([i["id"] for i in res["todo"]], [c["id"]])
        self.assertEqual(q.next()["id"], a["id"])  # resumes the claimed item first

    def test_stats(self):
        q = lq.LearningQueue(self.path)
        q.add("https://example.com/a")
        it, _ = q.add("https://example.com/b")
        q.update(it["id"], "已验证")
        st = q.stats()
        self.assertEqual(st["total"], 2)
        self.assertEqual(st["by_status"]["待办"], 1)
        self.assertEqual(st["by_status"]["已验证"], 1)

    def _cli(self, *args):
        buf = io.StringIO()
        with redirect_stdout(buf):
            lq.main(["--queue", self.path] + list(args))
        return json.loads(buf.getvalue())

    def test_cli(self):
        src = os.path.join(self.tmp.name, "urls.md")
        with open(src, "w", encoding="utf-8") as fh:
            fh.write("- https://example.com/a?utm_campaign=z\n- [b](https://example.com/b/)\n- http://example.com/a\n")
        self.assertEqual(self._cli("add-file", src), {"found": 3, "added": 2, "skipped_duplicates": 1})
        self.assertFalse(self._cli("add", "https://example.com/b")["added"])
        nxt = self._cli("next")
        self.assertEqual(nxt["status"], "进行中")
        self._cli("update", nxt["id"], "--status", "已提交", "--task-id", "T1")
        self.assertEqual(self._cli("stats")["by_status"]["已提交"], 1)
        self.assertEqual(len(self._cli("resume")["check_status_first"]), 1)
        self.assertEqual(len(self._cli("list", "--status", "待办")), 1)


if __name__ == "__main__":
    unittest.main()
