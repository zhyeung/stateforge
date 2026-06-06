"""操作指令模型定义"""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class Instruction(BaseModel):
    """Agent 操作指令

    Agent 输出的标准操作指令，由 InstructionExecutor 执行。
    支持 5 种原子操作和批量确认。

    Attributes:
        action: 操作类型
        target_node_id: 目标节点 ID
        params: 操作参数
    """

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "action": "add_child",
                "target_node_id": "parent_001",
                "params": {
                    "node": {
                        "id": "child_001",
                        "name": "微信支付",
                        "description": "WeChat Pay",
                        "level": "L2",
                    }
                },
            }
        }
    )

    action: Literal[
        "add_child",
        "confirm_node",
        "skip_node",
        "update_node",
        "delete_node",
        "batch_confirm",
    ]
    """操作类型"""

    target_node_id: str
    """目标节点 ID"""

    params: dict = Field(default_factory=dict)
    """操作参数：

    - add_child:       {"node": {id, name, description, level, ...}}
    - confirm_node:    {}（无需额外参数）
    - skip_node:       {}（无需额外参数）
    - update_node:     {"updates": {name, description, ...}}
    - delete_node:     {}（无需额外参数）
    - batch_confirm:   {"node_ids": ["id1", "id2", ...]}
    """
