"""StateForge Providers 模块 - 抽象基类与实现

所有外部依赖（LLM、向量库、存储后端、消息总线）通过抽象基类注入，
确保业务逻辑与外部依赖解耦，便于测试和替换。

使用方式:
    from stateforge.providers import LLMProvider, MockLLMProvider
    llm = MockLLMProvider()
"""

from stateforge.providers.base import (
    EventBus,
    LLMProvider,
    LLMResponse,
    StorageBackend,
    VectorStore,
)
from stateforge.providers.mock_llm import MockLLMProvider
from stateforge.providers.openai_llm import OpenAIProvider

__all__ = [
    "LLMProvider",
    "LLMResponse",
    "VectorStore",
    "StorageBackend",
    "EventBus",
    "MockLLMProvider",
    "OpenAIProvider",
]
