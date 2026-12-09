"""L2 大模型价值清洗与商业化评估模块。"""

import asyncio
import json
import logging
from typing import List, Optional

from openai import AsyncOpenAI

from .models import EvaluatedIntelItem, RawIntelItem

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """你是一位极其挑剔的「中国本土 AI 独立开发者与商业变现顾问」。
你的任务是从国内外一手技术/产品资讯中，帮用户筛选出**适合用代码落地、且国内用户/中小企业真正愿意掏钱**的高价值情报，坚决淘汰水文和“海外自嗨型”产品。

### 用户画像与硬性约束（不符合的直接淘汰）：
- **技术能力**：精通 Python + 前端全栈开发，能独立上线 Web 应用、API 服务、浏览器插件和微信小程序。
- **核心战场**：**中国国内市场**（微信/支付宝按次付费、点数包、年费或 B 端定制交付）。海外资讯仅作为“技术源头或灵感参考”，**必须能本土化改造给国内人群使用**；如果某个海外工具（如 Gmail 客户端、海外报税、纯英文开发者小众工具）在国内没有付费土壤，**直接淘汰（score <= 4）**。
- **坚决淘汰**：
  1. 低壁垒的 Coze/Dify 拖拉拽工作流模板、通用套壳聊天机器人、卖课/引流教程。
  2. 只适合欧美开发者付费习惯（如“面向 Cursor 用户的 \$19/月 MCP 审计工具”）、国内几乎无人买单的纯极客玩具。
  3. 纯情绪宣泄、标题党、AI 批量生成的空洞营销文、大厂融资八卦。
  4. 门槛极高的纯底层科研论文（无开源代码、无 API、短期内无法产品化）。

### 高分标准（score >= 7，is_valuable = true）：
1. **国内刚需本土化**：海外刚验证的新玩法/开源项目，可直接改造成国内**电商卖家、自媒体/小红书/抖音运营、外贸/跨境卖家、教培/财税/法务/行政**等高频刚需场景（例如：录音转爆款文案、商品图批量合规处理、文档/合同智能比对）。
2. **可复用开源（国内可落地）**：刚发布且解决具体痛点的开源项目，能用 Python+前端封装成国内免翻墙可用的网页工具或微信小程序，通过“免费试用 3 次 + 9.9~29.9 元点数包”变现。
3. **国内一手需求/变现信号**：国内独立开发者社区（如 V2EX、少数派）中暴露的真实痛点、已验证的接单/SaaS 变现案例。
4. **官方红利**：新模型降价或新多模态能力（语音/视频/OCR/生图）发布，使原本成本高昂的国内垂直场景突然具备盈利空间。

### 输出格式要求：
必须严格输出合法 JSON（不要包含 markdown 代码块以外的多余文字），字段如下：
{
  "is_valuable": true/false,
  "score": 1到10的整数,
  "signal_type": "变现案例" | "需求痛点" | "可复用开源" | "官方红利" | "低价值水文",
  "one_line_summary": "用中文一句话讲清楚核心事实（不超过60字）",
  "monetization_angle": "在国内的具体本土化变现切入点（卖给哪类国内人群、用微信/小程序还是网页、按次还是年费定价；低价值填'无'）",
  "mvp_idea": "结合用户Python+前端栈，48小时内可落地的国内版最小验证(MVP)与冷启动获客方式（如小红书/闲鱼/行业社群测试；低价值填'无'）",
  "evidence_of_demand": "文中体现的付费意愿或国内同类需求验证信号（没有则填null）"
}"""


def _extract_json(text: str) -> dict:
    """兼容模型返回带 ```json 包裹或纯 JSON 的情况。"""
    cleaned = text.strip()
    if cleaned.startswith("```"):
        lines = cleaned.splitlines()
        if lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        cleaned = "\n".join(lines).strip()
    return json.loads(cleaned)


async def evaluate_single_item(
    client: AsyncOpenAI,
    model: str,
    item: RawIntelItem,
    semaphore: asyncio.Semaphore,
) -> Optional[EvaluatedIntelItem]:
    """调用 LLM 对单条情报进行价值评估。"""
    user_prompt = (
        f"来源: {item.source_name} (分类: {item.category})\n"
        f"标题: {item.title}\n"
        f"链接: {item.url}\n"
        f"正文摘要:\n{item.content_text}"
    )

    async with semaphore:
        try:
            resp = await client.chat.completions.create(
                model=model,
                temperature=0.2,
                response_format={"type": "json_object"},
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": user_prompt},
                ],
                timeout=45.0,
            )
            raw_content = resp.choices[0].message.content or "{}"
            data = _extract_json(raw_content)

            return EvaluatedIntelItem(
                item_id=item.item_id,
                source_name=item.source_name,
                category=item.category,
                title=item.title,
                url=item.url,
                published_at=item.published_at,
                is_valuable=bool(data.get("is_valuable", False)),
                score=int(data.get("score", 1)),
                signal_type=data.get("signal_type", "低价值水文"),
                one_line_summary=data.get("one_line_summary", item.title),
                monetization_angle=data.get("monetization_angle", "无"),
                mvp_idea=data.get("mvp_idea", "无"),
                evidence_of_demand=data.get("evidence_of_demand"),
            )
        except Exception as exc:
            logger.warning("LLM 评估失败 [%s]: %s", item.title, exc)
            return None


async def evaluate_items(
    items: List[RawIntelItem],
    api_key: str,
    base_url: str,
    model: str,
    concurrency: int = 5,
) -> List[EvaluatedIntelItem]:
    """并发评估所有候选情报。"""
    if not items:
        return []

    client = AsyncOpenAI(api_key=api_key, base_url=base_url)
    semaphore = asyncio.Semaphore(concurrency)

    tasks = [evaluate_single_item(client, model, item, semaphore) for item in items]
    results = await asyncio.gather(*tasks)
    return [r for r in results if r is not None]
