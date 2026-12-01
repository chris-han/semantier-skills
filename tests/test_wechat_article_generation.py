import json
import unittest
from datetime import datetime, timedelta, timezone
from plugins.wechat_article_generation import register
from plugins.wechat_article_generation.tools import evidence_check, browser_status

def row(i, reads):
    start = datetime(2026, 11, 25, tzinfo=timezone.utc) - timedelta(days=i)
    end = start + timedelta(days=7)
    return dict(article_id=f"a{i}", account="fixture",
                source={"provider": "fixture", "series": "reads", "ref": f"fixture:{i}"},
                published_at=start.isoformat(), measurement_start=start.isoformat(),
                measurement_end=end.isoformat(), collected_at=(end + timedelta(days=2)).isoformat(),
                window_basis="publication_elapsed", read_metric="read_users",
                metric_definition="unique all-channel readers", reads=reads, exact=True,
                article_type="research", position="head")


class PackageTests(unittest.TestCase):
    def setUp(self):
        article = row(0, 3000)
        completion = dict(rate=0.65, article_id=article["article_id"],
                          source={"provider": "fixture", "series": "finishes", "ref": "fixture:completion"},
                          definition="finished/readers", denominator_metric="read_users",
                          measurement="platform_observed",
                          measurement_start=article["measurement_start"],
                          measurement_end=article["measurement_end"],
                          collected_at=(datetime.fromisoformat(article["collected_at"]) + timedelta(days=1)).isoformat())
        self.args = {"article": article, "baseline": [row(i, 1000) for i in range(1, 11)],
                     "completion": completion}

    def check(self):
        return json.loads(evidence_check(self.args))

    def test_registration(self):
        tools, skills = {}, {}
        class Context:
            def register_tool(self, **kw): tools[kw["name"]] = kw
            def register_skill(self, **kw): skills[kw["name"]] = kw
        register(Context())
        self.assertEqual(set(tools), {"wechat_article_browser_status", "wechat_article_evidence_check"})
        skill_path = skills["wechat_article_generation"]["path"]
        self.assertTrue(skill_path.is_file())
        frontmatter = skill_path.read_text(encoding="utf-8").split("---", 2)[1]
        manifest = skill_path.with_name("plugin.yaml").read_text(encoding="utf-8")
        self.assertIn("\nversion: 0.6.0\n", frontmatter)
        self.assertIn("\nversion: 0.6.0\n", manifest)
        self.assertIn("### 外部文章发现", skill_path.read_text(encoding="utf-8"))
        self.assertIn("### 授权账号分析", skill_path.read_text(encoding="utf-8"))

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

    def test_early_collection_rejected(self):
        self.args["article"]["collected_at"] = self.args["article"]["measurement_start"]
        self.assertIn("READS_MISSING_OR_INVALID", self.check()["errors"])

    def test_shifted_equal_duration_baseline_rejected(self):
        baseline = self.args["baseline"][0]
        for key in ("measurement_start", "measurement_end"):
            baseline[key] = (datetime.fromisoformat(baseline[key]) + timedelta(days=1)).isoformat()
        self.assertIn("BASELINE_INCOMPARABLE", self.check()["errors"])

    def test_calendar_range_cannot_certify_post_publication_evidence(self):
        self.args["article"]["window_basis"] = "calendar_range"
        self.assertIn("READS_MISSING_OR_INVALID", self.check()["errors"])

    def test_completion_article_and_denominator_required(self):
        for field, value in (("article_id", "different"), ("denominator_count", 0)):
            with self.subTest(field=field):
                completion = self.args["completion"].copy()
                self.args["completion"][field] = value
                self.assertIn("COMPLETION_INVALID_OR_INCOMPARABLE", self.check()["errors"])
                self.args["completion"] = completion

    def test_different_read_definition_and_source_series_rejected(self):
        baseline = self.args["baseline"][0]
        for field in ("metric_definition", "source"):
            with self.subTest(field=field):
                previous = baseline[field]
                baseline[field] = "other readers" if field == "metric_definition" else {**previous, "series": "other"}
                self.assertIn("BASELINE_INCOMPARABLE", self.check()["errors"])
                baseline[field] = previous

    def test_no_browser_claim(self):
        result = json.loads(browser_status({}))
        self.assertFalse(result["embedded_tab_verified"])
