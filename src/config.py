"""配置加载模块：读取 .env 环境变量与 feeds.yaml 信源列表。"""

import os
from pathlib import Path
from typing import List, Tuple
import yaml
from dotenv import load_dotenv
from pydantic import BaseModel

from .models import FeedSource

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


class AppConfig(BaseModel):
    llm_api_key: str = os.getenv("LLM_API_KEY", "")
    llm_base_url: str = os.getenv("LLM_BASE_URL", "https://api.deepseek.com/v1")
    llm_model: str = os.getenv("LLM_MODEL", "deepseek-chat")
    rsshub_base_url: str = os.getenv("RSSHUB_BASE_URL", "https://rsshub.app").rstrip("/")
    lookback_hours: int = int(os.getenv("LOOKBACK_HOURS", "48"))
    min_value_score: int = int(os.getenv("MIN_VALUE_SCORE", "7"))
    max_items_per_run: int = int(os.getenv("MAX_ITEMS_PER_RUN", "30"))

    feishu_webhook_url: str = os.getenv("FEISHU_WEBHOOK_URL", "")
    dingtalk_webhook_url: str = os.getenv("DINGTALK_WEBHOOK_URL", "")
    telegram_bot_token: str = os.getenv("TELEGRAM_BOT_TOKEN", "")
    telegram_chat_id: str = os.getenv("TELEGRAM_CHAT_ID", "")
    bark_url: str = os.getenv("BARK_URL", "")

    db_path: Path = BASE_DIR / "data" / "intel.db"
    output_dir: Path = BASE_DIR / "output"


def load_feeds(feeds_path: Path = BASE_DIR / "feeds.yaml") -> Tuple[List[FeedSource], List[str]]:
    """加载信源列表和 L1 黑名单关键词。"""
    with open(feeds_path, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}

    sources = [FeedSource(**item) for item in data.get("sources", [])]
    blacklist = [kw.lower() for kw in data.get("blacklist_keywords", [])]
    return sources, blacklist
