"""SQLite 持久化存储：负责 URL/内容去重与历史评估结果存档。"""

from contextlib import closing
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Set

from .models import EvaluatedIntelItem


class IntelStorage:
    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self.db_path)

    def _init_db(self) -> None:
        with closing(self._connect()) as conn, conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS processed_items (
                    item_id TEXT PRIMARY KEY,
                    url TEXT NOT NULL,
                    title TEXT NOT NULL,
                    source_name TEXT NOT NULL,
                    score INTEGER,
                    signal_type TEXT,
                    is_valuable INTEGER,
                    one_line_summary TEXT,
                    monetization_angle TEXT,
                    mvp_idea TEXT,
                    created_at TEXT NOT NULL
                )
                """
            )

    def get_processed_ids(self) -> Set[str]:
        """返回所有已处理过的 item_id，用于抓取阶段快速去重。"""
        with closing(self._connect()) as conn:
            rows = conn.execute("SELECT item_id FROM processed_items").fetchall()
        return {row[0] for row in rows}

    def save_evaluated(self, item: EvaluatedIntelItem) -> None:
        """保存 LLM 评估结果。"""
        with closing(self._connect()) as conn, conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO processed_items (
                    item_id, url, title, source_name, score, signal_type,
                    is_valuable, one_line_summary, monetization_angle, mvp_idea, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    item.item_id,
                    item.url,
                    item.title,
                    item.source_name,
                    item.score,
                    item.signal_type,
                    1 if item.is_valuable else 0,
                    item.one_line_summary,
                    item.monetization_angle,
                    item.mvp_idea,
                    datetime.now(timezone.utc).isoformat(),
                ),
            )
