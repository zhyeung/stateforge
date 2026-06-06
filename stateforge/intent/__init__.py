"""意图分类模块

提供基于规则的用户输入意图识别，不依赖任何 LLM。
"""

from stateforge.intent.models import IntentResult
from stateforge.intent.classifier import IntentClassifier

__all__ = [
    "IntentResult",
    "IntentClassifier",
]
