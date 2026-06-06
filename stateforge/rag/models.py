"""RAG 数据模型

定义三层 RAG 的知识卡片和检索结果模型。

L1: 元数据卡片（结构化的风险/规范/成本信息）
L2: 生成范式（代码模板、架构模式片段）
L3: 原始语料引用

MVP 阶段主要使用 L1 元数据卡片。
"""

from typing import Literal

from pydantic import BaseModel, Field


class RAGCard(BaseModel):
    """L1 元数据卡片

    结构化的领域知识单元，用于在需求确认过程中提示风险、规范要求和成本估算。

    Attributes:
        id: 卡片唯一 ID
        domain: 领域标签（software/wechat-miniapp/design 等）
        type: 卡片类型（risk/compliance/cost/reference）
        level: 卡片层级
        trigger: 触发关键词列表
        condition: 触发条件描述
        summary: 摘要信息
        question_to_ask: 建议的引导问题
        risk_level: 风险等级
        source: 信息来源
        region: 适用地区
        related_risks: 关联风险卡片 ID
    """

    id: str
    domain: str = "software"
    type: str = "risk"
    level: Literal["L1", "L2", "L3"] = "L1"
    trigger: list[str] = Field(default_factory=list)
    condition: str = ""
    summary: str = ""
    question_to_ask: str = ""
    risk_level: str = "medium"
    source: str = ""
    region: list[str] = Field(default_factory=lambda: ["cn"])
    related_risks: list[str] = Field(default_factory=list)


class Document(BaseModel):
    """检索结果文档

    Attributes:
        id: 文档唯一标识
        content: 文本内容
        metadata: 附加元数据
        score: 相似度分数 (0.0~1.0)
    """

    id: str
    content: str
    metadata: dict = Field(default_factory=dict)
    score: float = 0.0
