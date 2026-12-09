"""RSS 抓取与 L1 规则预过滤模块。"""

import asyncio
import hashlib
import logging
from calendar import timegm
from datetime import datetime, timedelta, timezone
from typing import List, Set

import feedparser
import httpx
from bs4 import BeautifulSoup

from .models import FeedSource, RawIntelItem

logger = logging.getLogger(__name__)


def resolve_feed_url(raw_url: str, rsshub_base_url: str) -> str:
    """将 rsshub:// 协议头替换为实际的 RSSHub 实例地址。"""
    if raw_url.startswith("rsshub://"):
        route = raw_url.removeprefix("rsshub://").lstrip("/")
        return f"{rsshub_base_url}/{route}"
    return raw_url


def make_item_id(url: str, title: str) -> str:
    """生成稳定的去重指纹（优先基于规范化 URL + 标题）。"""
    normalized = f"{url.strip().lower()}|{title.strip().lower()}"
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()[:24]


def clean_html(raw_html: str, max_chars: int = 2500) -> str:
    """剥离 HTML 标签并压缩空白字符，控制送入 LLM 的上下文长度。"""
    if not raw_html:
        return ""
    soup = BeautifulSoup(raw_html, "html.parser")
    text = soup.get_text(separator=" ", strip=True)
    text = " ".join(text.split())
    return text[:max_chars]


def parse_entry_time(entry: dict) -> datetime:
    """尽可能解析条目发布时间，缺失时回退为当前 UTC 时间。"""
    time_struct = entry.get("published_parsed") or entry.get("updated_parsed")
    if time_struct:
        return datetime.fromtimestamp(timegm(time_struct), tz=timezone.utc)
    return datetime.now(timezone.utc)


def is_blacklisted(title: str, content: str, blacklist_keywords: List[str]) -> bool:
    """L1 规则过滤：命中水文/营销号关键词则直接丢弃。"""
    combined = f"{title} {content[:300]}".lower()
    return any(kw in combined for kw in blacklist_keywords)


async def _fetch_single_feed(
    client: httpx.AsyncClient,
    source: FeedSource,
    rsshub_base_url: str,
    cutoff_time: datetime,
    processed_ids: Set[str],
    blacklist_keywords: List[str],
) -> List[RawIntelItem]:
    if not source.enabled:
        return []

    target_url = resolve_feed_url(source.url, rsshub_base_url)
    try:
        resp = await client.get(target_url, timeout=15.0, follow_redirects=True)
        resp.raise_for_status()
    except Exception as exc:
        logger.warning("抓取信源失败 [%s] (%s): %s", source.name, target_url, exc)
        return []

    parsed = feedparser.parse(resp.text)
    items: List[RawIntelItem] = []

    for entry in parsed.entries:
        title = (entry.get("title") or "").strip()
        link = (entry.get("link") or "").strip()
        if not title or not link:
            continue

        published_at = parse_entry_time(entry)
        if published_at < cutoff_time:
            continue

        item_id = make_item_id(link, title)
        if item_id in processed_ids:
            continue

        raw_body = ""
        if entry.get("content"):
            raw_body = entry["content"][0].get("value", "")
        elif entry.get("summary"):
            raw_body = entry["summary"]
        elif entry.get("description"):
            raw_body = entry["description"]

        content_text = clean_html(raw_body)
        if is_blacklisted(title, content_text, blacklist_keywords):
            logger.debug("L1 黑名单过滤: %s", title)
            continue

        items.append(
            RawIntelItem(
                item_id=item_id,
                source_name=source.name,
                category=source.category,
                title=title,
                url=link,
                published_at=published_at,
                content_text=content_text or title,
            )
        )

    logger.info("信源 [%s] 获取 %d 条新候选情报", source.name, len(items))
    return items


async def fetch_all_feeds(
    sources: List[FeedSource],
    rsshub_base_url: str,
    lookback_hours: int,
    processed_ids: Set[str],
    blacklist_keywords: List[str],
) -> List[RawIntelItem]:
    """并发抓取所有启用的信源并按时间倒序去重返回。"""
    cutoff_time = datetime.now(timezone.utc) - timedelta(hours=lookback_hours)
    headers = {"User-Agent": "AI-Intel-Pipeline/1.0 (+https://github.com)"}

    async with httpx.AsyncClient(headers=headers) as client:
        tasks = [
            _fetch_single_feed(
                client=client,
                source=src,
                rsshub_base_url=rsshub_base_url,
                cutoff_time=cutoff_time,
                processed_ids=processed_ids,
                blacklist_keywords=blacklist_keywords,
            )
            for src in sources
        ]
        results = await asyncio.gather(*tasks)

    seen_ids: Set[str] = set()
    merged: List[RawIntelItem] = []
    for batch in results:
        for item in batch:
            if item.item_id not in seen_ids:
                seen_ids.add(item.item_id)
                merged.append(item)

    merged.sort(key=lambda x: x.published_at, reverse=True)
    return merged
