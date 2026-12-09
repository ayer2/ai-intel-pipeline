"""核心流程离线单元测试（不依赖外部网络和 LLM API Key）。"""

import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from src.fetcher import clean_html, is_blacklisted, make_item_id, resolve_feed_url
from src.llm_filter import _extract_json
from src.models import EvaluatedIntelItem
from src.notifier import build_digest_markdown
from src.storage import IntelStorage


class TestPipeline(unittest.TestCase):
    def test_resolve_rsshub_url(self):
        self.assertEqual(
            resolve_feed_url("rsshub://twitter/user/levelsio", "https://rsshub.app"),
            "https://rsshub.app/twitter/user/levelsio",
        )
        self.assertEqual(
            resolve_feed_url("https://openai.com/news/rss.xml", "https://rsshub.app"),
            "https://openai.com/news/rss.xml",
        )

    def test_l1_blacklist_and_clean_html(self):
        text = clean_html("<p>Hello <b>World</b>!</p><script>alert(1)</script>")
        self.assertIn("Hello World !", text)
        self.assertTrue(is_blacklisted("震惊！普通人月入十万教程", text, ["震惊", "月入十万"]))
        self.assertFalse(is_blacklisted("Show HN: AI invoice parser for freelancers", text, ["震惊"]))

    def test_sqlite_dedup(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = Path(tmpdir) / "test.db"
            storage = IntelStorage(db_path)
            item_id = make_item_id("https://example.com/1", "Test Title")
            self.assertNotIn(item_id, storage.get_processed_ids())

            item = EvaluatedIntelItem(
                item_id=item_id,
                source_name="Hacker News",
                category="indie",
                title="AI Invoice Parser",
                url="https://example.com/1",
                published_at=datetime.now(timezone.utc),
                is_valuable=True,
                score=8,
                signal_type="变现案例",
                one_line_summary="独立开发者靠发票解析 SaaS 月入 $3k",
                monetization_angle="面向自由职业者按月订阅收费",
                mvp_idea="用现有 OCR+LLM 做一个单页上传解析工具",
                evidence_of_demand="已有 120 个付费用户",
            )
            storage.save_evaluated(item)
            self.assertIn(item_id, storage.get_processed_ids())

            md = build_digest_markdown([item], total_scanned=10)
            self.assertIn("AI Invoice Parser", md)
            self.assertIn("评分: 8/10", md)

    def test_extract_json(self):
        raw = '```json\n{"is_valuable": true, "score": 9}\n```'
        parsed = _extract_json(raw)
        self.assertTrue(parsed["is_valuable"])
        self.assertEqual(parsed["score"], 9)


if __name__ == "__main__":
    unittest.main()
