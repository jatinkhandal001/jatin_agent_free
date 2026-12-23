import unittest
from omni_agent.extras import MARK, redact, stream_with_retry


class ExtrasTests(unittest.TestCase):
    def test_redacts_secrets_only(self):
        fake = "sk-" + "a" * 30
        text, count = redact(f'key = "{fake}"\npassword = "hunter2hunter2"\nname = "omni"')
        self.assertNotIn(fake, text)
        self.assertNotIn("hunter2", text)
        self.assertIn('name = "omni"', text)
        self.assertIn(MARK, text)
        self.assertGreaterEqual(count, 2)

    def test_retries_temporary_errors_before_output(self):
        calls = []
        def flaky():
            calls.append(1)
            if len(calls) == 1:
                raise RuntimeError("connection reset")
            yield "ok"
        self.assertEqual(list(stream_with_retry(flaky, delays=(0,))), ["ok"])

    def test_no_retry_after_output(self):
        def broken():
            yield "a"
            raise RuntimeError("timeout")
        with self.assertRaises(RuntimeError):
            list(stream_with_retry(broken, delays=(0,)))

class FeatureTests(unittest.TestCase):
    def test_zip_requests(self):
        from omni_agent.features import is_zip_request
        self.assertTrue(is_zip_request("give me updated zip file"))
        self.assertTrue(is_zip_request("at last give me zip upgraded"))
        self.assertFalse(is_zip_request("add zip upload support"))

    def test_reports_run(self):
        import threading
        from omni_agent.features import report
        for kind in ("stats", "largest", "recent", "tree", "todo", "search", "secrets", "python",
                     "json", "duplicates", "empty", "conflicts", "long"):
            self.assertTrue(report(threading.Event(), None, ".", kind, "def"), kind)
