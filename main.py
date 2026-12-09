"""AI 创收情报自动化抓取与清洗工作流 - 主入口。"""

import argparse
import asyncio
import logging
import sys

from src.config import AppConfig, load_feeds
from src.fetcher import fetch_all_feeds
from src.llm_filter import evaluate_items
from src.notifier import build_digest_markdown, push_notifications, save_digest_to_file
from src.storage import IntelStorage

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("main")


async def run_pipeline(dry_run: bool = False) -> None:
    config = AppConfig()
    sources, blacklist = load_feeds()
    storage = IntelStorage(config.db_path)

    processed_ids = storage.get_processed_ids()
    logger.info("已加载 %d 个信源，历史已去重 %d 条记录", len(sources), len(processed_ids))

    raw_items = await fetch_all_feeds(
        sources=sources,
        rsshub_base_url=config.rsshub_base_url,
        lookback_hours=config.lookback_hours,
        processed_ids=processed_ids,
        blacklist_keywords=blacklist,
    )

    if not raw_items:
        logger.info("本次没有新的候选情报，流程结束。")
        return

    candidates = raw_items[: config.max_items_per_run]
    logger.info("抓取到 %d 条新候选情报，本次处理前 %d 条", len(raw_items), len(candidates))

    if dry_run:
        logger.info("=== DRY RUN 模式（不调用 LLM，不写入数据库）===")
        for idx, item in enumerate(candidates, start=1):
            print(f"{idx}. [{item.source_name}] {item.title}\n   {item.url}")
        return

    if not config.llm_api_key or config.llm_api_key == "your_api_key_here":
        logger.error("未配置有效的 LLM_API_KEY，请先复制 .env.example 为 .env 并填入 API Key。")
        sys.exit(1)

    evaluated = await evaluate_items(
        items=candidates,
        api_key=config.llm_api_key,
        base_url=config.llm_base_url,
        model=config.llm_model,
    )

    for item in evaluated:
        storage.save_evaluated(item)

    high_value = [
        item for item in evaluated if item.is_valuable and item.score >= config.min_value_score
    ]
    high_value.sort(key=lambda x: x.score, reverse=True)

    markdown_digest = build_digest_markdown(high_value, total_scanned=len(candidates))
    saved_path = save_digest_to_file(markdown_digest, config.output_dir)
    logger.info("简报已保存至: %s", saved_path)

    await push_notifications(markdown_digest, config)
    print("\n" + markdown_digest)


def main() -> None:
    parser = argparse.ArgumentParser(description="AI 创收情报自动化抓取与清洗工作流")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="仅抓取并展示候选列表，不调用 LLM 也不写入去重数据库",
    )
    args = parser.parse_args()
    asyncio.run(run_pipeline(dry_run=args.dry_run))


if __name__ == "__main__":
    main()
