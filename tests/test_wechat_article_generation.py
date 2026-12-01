import json
import unittest
from datetime import datetime, timedelta, timezone
from plugins.wechat_article_generation import register
from plugins.wechat_article_generation.tools import evidence_check, browser_status

def row(i, reads):
    start = datetime(2026, 11, 25, tzinfo=timezone.utc) - timedelta(days=i)
    return dict(article_id=f"a{i}", account="fixture", source_ref=f"fixture:{i}",
                published_at=start.isoformat(), observed_at=(start+timedelta(days=7)).isoformat(),
                window_hours=168, read_metric="read_users", reads=reads, exact=True,
                article_type="research", position="head")

class PackageTests(unittest.TestCase):
    def setUp(self):
        article = row(0, 3000)
        self.args = {"article": article, "baseline": [row(i, 1000) for i in range(1,11)],
                     "completion": dict(rate=0.65, source_ref="fixture:completion",
                                        definition="finished/readers", observed_at=article["observed_at"],
                                        window_hours=168, measurement="platform_observed")}

    def check(self):
        return json.loads(evidence_check(self.args))

    def test_registration(self):
        tools, skills = {}, {}
        class Context:
            def register_tool(self, **kw): tools[kw["name"]] = kw
            def register_skill(self, **kw): skills[kw["name"]] = kw
        register(Context())
        self.assertEqual(set(tools), {"wechat_article_browser_status", "wechat_article_evidence_check"})
        self.assertTrue(skills["wechat_article_generation"]["path"].is_file())

    def test_complete_is_not_verified(self):
        result = self.check()
        self.assertEqual(result["status"], "FORMAT_EVIDENCE_STRUCTURALLY_COMPLETE")
        self.assertEqual(result["relative_popularity"], 3)
        self.assertFalse(result["source_authenticity_verified"])
        self.assertFalse(result["format_effectiveness_verified"])

    def test_missing_completion(self):
        del self.args["completion"]
        self.assertEqual(self.check()["status"], "FORMAT_EVIDENCE_INSUFFICIENT")

    def test_proxy_completion_rejected(self):
        self.args["completion"]["measurement"] = "dwell_time"
        self.assertIn("COMPLETION_INVALID_OR_INCOMPARABLE", self.check()["errors"])

    def test_incomparable_baseline(self):
        self.args["baseline"][0]["read_metric"] = "read_views"
        self.assertIn("BASELINE_INCOMPARABLE", self.check()["errors"])

    def test_duplicate_baseline(self):
        self.args["baseline"][0] = self.args["baseline"][1]
        self.assertIn("BASELINE_INCOMPARABLE", self.check()["errors"])

    def test_truncated_reads(self):
        self.args["article"]["exact"] = False
        self.assertIn("READS_MISSING_OR_INVALID", self.check()["errors"])

    def test_no_browser_claim(self):
        result = json.loads(browser_status({}))
        self.assertFalse(result["embedded_tab_verified"])
