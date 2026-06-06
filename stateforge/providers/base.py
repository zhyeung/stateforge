"""抽象基类定义

定义所有外部依赖的抽象接口，确保：
1. 业务逻辑与外部实现解耦
2. 测试时可注入 Mock 实现
3. 可无痛切换底层实现（如 OpenAI → Claude）
"""

from abc import ABC, abstractmethod
from typing import Optional

from pydantic import BaseModel


class LLMResponse(BaseModel):
    """LLM 响应模型

    Attributes:
        content: LLM 输出的文本内容
        usage: Token 使用统计（可选）
        finish_reason: 完成原因（如 "stop", "length"）
    """

    content: str
    usage: dict = {}
    finish_reason: str = "stop"


class LLMProvider(ABC):
    """LLM 提供者抽象基类

    所有 LLM 调用必须通过此抽象接口，禁止在业务代码中直接调用 openai 等 SDK。
    每个 Agent 节点独立注入 LLMProvider，便于单独测试。

    使用示例:
        llm = OpenAIProvider(api_key="...", model="gpt-4")
        response = await llm.chat(messages=[
            {"role": "system", "content": "You are a helpful assistant."},
            {"role": "user", "content": "Hello!"},
        ])
    """

    @abstractmethod
    async def chat(
        self,
        messages: list[dict[str, str]],
        temperature: float = 0.7,
        max_tokens: int = 2048,
    ) -> LLMResponse:
        """发送对话消息，返回 LLM 响应

        Args:
            messages: OpenAI 格式的消息列表 [{"role": "...", "content": "..."}]
            temperature: 采样温度 (0.0~2.0)
            max_tokens: 最大输出 token 数

        Returns:
            LLMResponse: LLM 的响应内容
        """
        ...

    @abstractmethod
    async def chat_json(
        self,
        messages: list[dict[str, str]],
        temperature: float = 0.3,
        max_tokens: int = 2048,
    ) -> dict:
        """发送对话消息，返回结构化 JSON 响应

        Args:
            messages: OpenAI 格式的消息列表
            temperature: 采样温度（通常较低以确保结构化输出）
            max_tokens: 最大输出 token 数

        Returns:
            dict: LLM 返回的 JSON 结构
        """
        ...


class VectorStore(ABC):
    """向量存储抽象基类

    用于知识库检索（solomate-kb），支持语义搜索和相似度匹配。

    使用示例:
        store = QdrantVectorStore(url="http://localhost:6333")
        results = await store.search("用户认证方案", top_k=5)
    """

    @abstractmethod
    async def search(
        self, query: str, top_k: int = 5, filters: Optional[dict] = None
    ) -> list[dict]:
        """语义搜索

        Args:
            query: 搜索查询文本
            top_k: 返回的最相似结果数量
            filters: 可选的元数据过滤条件

        Returns:
            list[dict]: 搜索结果列表 [{"id": ..., "score": ..., "metadata": ...}, ...]
        """
        ...

    @abstractmethod
    async def upsert(
        self, documents: list[dict], embeddings: Optional[list[list[float]]] = None
    ) -> None:
        """插入或更新文档

        Args:
            documents: 文档列表 [{"id": ..., "text": ..., "metadata": ...}, ...]
            embeddings: 可选的预计算向量列表
        """
        ...


class StorageBackend(ABC):
    """存储后端抽象基类

    用于持久化事件存储、ProjectState 快照和文件存储。

    使用示例:
        storage = RedisStorageBackend(redis_url="redis://localhost:6379/0")
        await storage.set("key", "value")
        value = await storage.get("key")
    """

    @abstractmethod
    async def get(self, key: str) -> Optional[str]:
        """获取键值"""
        ...

    @abstractmethod
    async def set(self, key: str, value: str, ttl: Optional[int] = None) -> None:
        """设置键值（可选 TTL）"""
        ...

    @abstractmethod
    async def delete(self, key: str) -> None:
        """删除键值"""
        ...

    @abstractmethod
    async def exists(self, key: str) -> bool:
        """检查键是否存在"""
        ...


class EventBus(ABC):
    """消息总线抽象基类

    用于跨 Agent 通信、系统事件通知和 WebSocket 实时推送。

    使用示例:
        bus = RedisEventBus(redis_url="redis://localhost:6379/0")
        await bus.publish("state.changed", {"node_id": "feat_user", "status": "confirmed"})
    """

    @abstractmethod
    async def publish(self, channel: str, message: dict) -> None:
        """发布消息到频道

        Args:
            channel: 频道名称
            message: 消息内容
        """
        ...

    @abstractmethod
    async def subscribe(self, channel: str, handler) -> None:
        """订阅频道

        Args:
            channel: 频道名称
            handler: 异步回调函数 async def handler(message: dict)
        """
        ...
