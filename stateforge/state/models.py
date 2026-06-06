"""StateForge State 模块 - 数据模型定义"""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class StateNode(BaseModel):
    """状态树节点模型

    Attributes:
        id: 节点唯一标识符
        name: 节点名称
        description: 节点描述
        status: 节点状态 (pending/in_progress/confirmed/skipped/outdated)
        level: 确认层级 (L1/L2/L3)
        children: 子节点列表
        constraints: 约束条件字典
        metadata: 元数据字典
    """
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "id": "node_001",
                "name": "项目需求确认",
                "description": "确认项目的核心需求和目标",
                "status": "pending",
                "level": "L1",
                "children": [],
                "constraints": {},
                "metadata": {}
            }
        }
    )

    id: str
    name: str
    description: str
    status: Literal["pending", "in_progress", "confirmed", "skipped", "outdated"] = "pending"
    level: Literal["L1", "L2", "L3"]
    children: list['StateNode'] = Field(default_factory=list)
    constraints: dict = Field(default_factory=dict)
    metadata: dict = Field(default_factory=dict)
