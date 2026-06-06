"""事件溯源模型定义"""

from datetime import datetime
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, field_serializer


class StateEvent(BaseModel):
    """状态变更事件模型
    
    所有对 State 树的修改都必须通过事件记录，确保可追溯和可重放。
    """
    
    model_config = ConfigDict()
    
    event_id: str = Field(default_factory=lambda: str(uuid4()))
    """事件唯一标识符"""
    
    project_id: str
    """项目ID"""
    
    timestamp: datetime = Field(default_factory=datetime.now)
    """事件发生时间"""
    
    actor: str
    """事件发起者：user / agent / system"""
    
    event_type: Literal[
        "node_confirmed",
        "node_skipped", 
        "node_added",
        "node_updated",
        "node_deleted",
        "batch_confirmed",
        "project_created"
    ]
    """事件类型"""
    
    payload: dict
    """事件载荷，包含操作的具体参数"""
    
    @field_serializer('timestamp')
    def serialize_timestamp(self, value: datetime) -> str:
        """序列化时间为ISO格式字符串"""
        return value.isoformat()
    
    def __repr__(self) -> str:
        return f"StateEvent(type={self.event_type}, node={self.payload.get('node_id', 'N/A')})"