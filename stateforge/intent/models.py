"""意图分类结果模型"""

from typing import Literal

from pydantic import BaseModel, ConfigDict


class IntentResult(BaseModel):
    """意图分类结果
    
    表示对用户输入的意图识别结果，包含意图类型、置信度和元数据。
    """
    
    model_config = ConfigDict()
    
    intent: Literal[
        "confirm",
        "skip",
        "select_option",
        "modify",
        "new_feature",
        "dispute",
        "query_status",
        "provide_material",
        "vague"
    ]
    """意图类型"""
    
    confidence: float
    """置信度 (0.0 - 1.0)"""
    
    metadata: dict = {}
    """额外元数据，如匹配的关键词、选项名称等"""
    
    def __repr__(self) -> str:
        return f"IntentResult(intent={self.intent}, confidence={self.confidence:.2f})"
