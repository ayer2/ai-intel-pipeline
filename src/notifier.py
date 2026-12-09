"""简报生成与多渠道推送模块（支持本地 Markdown 归档 + 飞书 / 钉钉 / Telegram / Bark）。"""

import logging
from datetime import datetime
from pathlib import Path
from typing import List

import httpx

from .config import AppConfig
from .models import EvaluatedIntelItem

logger = logging.getLogger(__name__)


def build_digest_markdown(items: List[EvaluatedIntelItem], total_scanned: int) -> str:
    """将高价值情报渲染为结构化 Markdown 简报。"""
    today = datetime.now().strftime("%Y-%m-%d")
    lines = [
        f"# 🎯 AI 创收高价值情报简报 ({today})",
        "",
        f"> 本次共扫描 **{total_scanned}** 条一手新情报，经去重与 LLM 漏斗清洗，筛选出 **{len(items)}** 条高价值可落地信号。",
        "",
    ]

    if not items:
        lines.append("今日暂无达到阈值的高价值变现信号，建议保持专注，推进手头已有 MVP。")
        return "\n".join(lines)

    for idx, item in enumerate(items, start=1):
        lines.extend(
            [
                f"## {idx}. [{item.signal_type}] {item.title}（评分: {item.score}/10）",
                f"- **来源**: {item.source_name} | [查看原文]({item.url})",
                f"- **核心事实**: {item.one_line_summary}",
                f"- **变现切入点**: {item.monetization_angle}",
                f"- **48h MVP 行动建议**: {item.mvp_idea}",
            ]
        )
        if item.evidence_of_demand:
            lines.append(f"- **需求验证信号**: {item.evidence_of_demand}")
        lines.append("")

    return "\n".join(lines)


def save_digest_to_file(markdown_text: str, output_dir: Path) -> Path:
    """保存简报到本地 output/ 目录。"""
    output_dir.mkdir(parents=True, exist_ok=True)
    filename = f"digest_{datetime.now().strftime('%Y-%m-%d_%H%M')}.md"
    target = output_dir / filename
    target.write_text(markdown_text, encoding="utf-8")
    return target


async def push_notifications(markdown_text: str, config: AppConfig) -> None:
    """按 .env 配置推送到飞书、钉钉、Telegram 或 Bark。"""
    async with httpx.AsyncClient(timeout=15.0) as client:
        if config.feishu_webhook_url:
            try:
                payload = {"msg_type": "text", "content": {"text": markdown_text}}
                resp = await client.post(config.feishu_webhook_url, json=payload)
                resp.raise_for_status()
                logger.info("已推送至飞书 Webhook")
            except Exception as exc:
                logger.warning("飞书推送失败: %s", exc)

        if config.dingtalk_webhook_url:
            try:
                payload = {
                    "msgtype": "markdown",
                    "markdown": {"title": "AI 创收情报简报", "text": markdown_text},
                }
                resp = await client.post(config.dingtalk_webhook_url, json=payload)
                resp.raise_for_status()
                logger.info("已推送至钉钉 Webhook")
            except Exception as exc:
                logger.warning("钉钉推送失败: %s", exc)

        if config.telegram_bot_token and config.telegram_chat_id:
            try:
                url = f"https://api.telegram.org/bot{config.telegram_bot_token}/sendMessage"
                # Telegram 单条消息上限 4096 字符
                payload = {
                    "chat_id": config.telegram_chat_id,
                    "text": markdown_text[:4000],
                    "disable_web_page_preview": True,
                }
                resp = await client.post(url, json=payload)
                resp.raise_for_status()
                logger.info("已推送至 Telegram")
            except Exception as exc:
                logger.warning("Telegram 推送失败: %s", exc)

        if config.bark_url:
            try:
                base = config.bark_url.rstrip("/")
                resp = await client.post(
                    base,
                    json={"title": "AI 创收情报简报", "body": markdown_text[:1500]},
                )
                resp.raise_for_status()
                logger.info("已推送至 Bark")
            except Exception as exc:
                logger.warning("Bark 推送失败: %s", exc)
