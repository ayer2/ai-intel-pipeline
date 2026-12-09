"""核心数据模型定义。"""

from datetime import datetime
from typing import Literal, Optional
from pydantic import BaseModel, Field


class FeedSource(BaseModel):
    """单个 RSS 信源配置。"""

    name: str
    category: Literal["official", "opensource", "indie", "other"] = "other"
    url: str
    enabled: bool = True


class RawIntelItem(BaseModel):
    """抓取并清洗后的原始情报条目。"""

    item_id: str
    source_name: str
    category: str
    title: str
    url: str
    published_at: datetime
    content_text: str


class EvaluatedIntelItem(BaseModel):
    """经过 LLM 价值评估后的结构化情报。"""

    item_id: str
    source_name: str
    category: str
    title: str
    url: str
    published_at: datetime

    is_valuable: bool = Field(description="是否具备实际参考或变现价值")
    score: int = Field(ge=1, le=10, description="价值评分 1-10")
    signal_type: Literal["变现案例", "需求痛点", "可复用开源", "官方红利", "低价值水文"]
    one_line_summary: str = Field(description="一句话提炼核心事实")
    monetization_angle: str = Field(description="变现切入点或商业逻辑")
    mvp_idea: str = Field(description="48小时内可验证的最小MVP行动建议")
    evidence_of_demand: Optional[str] = Field(
        default=None, description="已观察到的付费意愿或需求验证信号"
    )
