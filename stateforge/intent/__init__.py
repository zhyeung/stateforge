"""意图分类模块

提供基于规则 + 可选 LLM 兜底的用户输入意图识别。

三层分类:
    第一层: 规则匹配（关键词 + 选项匹配 + 上下文感知）
    第二层: LLM 兜底（规则层返回 vague 时调用轻量模型）
"""

from stateforge.intent.classifier import IntentClassifier
from stateforge.intent.llm_classifier import LLMIntentClassifier
from stateforge.intent.models import IntentResult

__all__ = [
    "IntentResult",
    "IntentClassifier",
    "LLMIntentClassifier",
]
