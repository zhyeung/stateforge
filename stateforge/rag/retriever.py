"""RAG 检索器

实现三层 RAG 检索：
    - L1: 关键词触发器匹配 + 向量语义搜索
    - L2: 生成范式检索（Sprint 3 实现）
    - L3: 原始语料引用（Sprint 3 实现）

MVP 阶段：
    - 基于触发关键词的精确匹配（零延迟）
    - 基于向量相似度的语义搜索（需要 embedding 模型）
    - 内存缓存层
"""

from typing import Optional

from stateforge.providers.base import LLMProvider
from stateforge.rag.models import RAGCard, Document
from stateforge.rag.store import VectorStore, InMemoryVectorStore


# 空文本的简单 embedding（全零向量，用于关键词匹配模式）
# 生产环境应使用 OpenAI embeddings.create() 或本地模型
_ZERO_VECTOR_1536 = [0.0] * 1536


class RAGRetriever:
    """RAG 检索器

    负责管理 L1 卡片索引，提供多模式检索能力。

    检索策略（按优先级）:
        1. 关键词触发器精确匹配（最可靠）
        2. 向量相似度语义搜索（需要 embedding 模型）
        3. 缓存命中

    使用示例:
        retriever = RAGRetriever(InMemoryVectorStore())
        retriever.load_l1_cards(build_demo_l1_cards())
        cards = await retriever.search_l1("支付", "wechat-miniapp")
    """

    # L1 卡片的集合名称
    L1_COLLECTION = "l1_metadata"

    def __init__(
        self,
        vector_store: Optional[VectorStore] = None,
        llm_provider: Optional[LLMProvider] = None,
    ):
        """初始化 RAG 检索器

        Args:
            vector_store: 向量存储实例（默认使用 InMemoryVectorStore）
            llm_provider: 可选的 LLM Provider，用于生成 query embedding
        """
        self._store = vector_store or InMemoryVectorStore()
        self._llm = llm_provider
        self._cards: dict[str, RAGCard] = {}  # 卡片 ID → 卡片
        self._trigger_index: dict[str, list[str]] = {}  # 关键词 → 卡片 ID 列表
        self._cache: dict[str, list[RAGCard]] = {}  # 查询缓存

    def load_l1_cards(self, cards: list[RAGCard]) -> None:
        """加载 L1 元数据卡片

        构建触发关键词索引。

        Args:
            cards: RAGCard 列表
        """
        for card in cards:
            self._cards[card.id] = card

            # 构建触发关键词索引（小写化）
            for trigger in card.trigger:
                key = trigger.lower()
                if key not in self._trigger_index:
                    self._trigger_index[key] = []
                self._trigger_index[key].append(card.id)

    async def search_l1(
        self,
        query: str,
        domain: str = "",
        top_k: int = 5,
    ) -> list[RAGCard]:
        """检索 L1 元数据卡片

        策略:
            1. 关键词触发器匹配
            2. 如果配置了 LLM，尝试语义搜索
            3. 返回按相关性排序的卡片

        Args:
            query: 查询文本
            domain: 领域过滤（空则不限制）
            top_k: 最大返回数量

        Returns:
            list[RAGCard]: 匹配的卡片列表
        """
        # 1. 关键词触发器匹配
        keyword_cards = self._match_by_trigger(query, domain)

        # 2. 向量语义搜索（如果配置了 LLM Provider）
        vector_cards = await self._search_by_vector(query, domain)

        # 3. 合并结果（去重，关键词匹配优先）
        seen_ids: set[str] = set()
        results: list[RAGCard] = []

        for card in keyword_cards:
            if card.id not in seen_ids:
                seen_ids.add(card.id)
                results.append(card)

        for card in vector_cards:
            if card.id not in seen_ids:
                seen_ids.add(card.id)
                results.append(card)

        return results[:top_k]

    async def search_l2(
        self, query: str, domain: str = "", top_k: int = 3
    ) -> list[Document]:
        """检索 L2 生成范式（Sprint 3 实现）

        Args:
            query: 查询文本
            domain: 领域过滤
            top_k: 最大返回数量

        Returns:
            list[Document]: 空列表（待实现）
        """
        return []

    def get_cached_risks(
        self, keywords: list[str], domain: str = ""
    ) -> list[RAGCard]:
        """静态缓存命中

        基于关键词和领域的精确查询。

        Args:
            keywords: 关键词列表
            domain: 领域过滤

        Returns:
            list[RAGCard]: 缓存命中的卡片
        """
        cache_key = f"{domain}:{','.join(sorted(keywords))}"
        if cache_key in self._cache:
            return self._cache[cache_key]

        results = []
        seen_ids: set[str] = set()

        for kw in keywords:
            kw_lower = kw.lower()
            card_ids = self._trigger_index.get(kw_lower, [])
            for cid in card_ids:
                if cid not in seen_ids:
                    card = self._cards.get(cid)
                    if card:
                        if not domain or card.domain == domain:
                            seen_ids.add(cid)
                            results.append(card)

        self._cache[cache_key] = results
        return results

    # ========== 内部方法 ==========

    def _match_by_trigger(self, query: str, domain: str = "") -> list[RAGCard]:
        """基于触发关键词匹配卡片

        对 query 中的每个词汇，检查是否命中任何触发关键词。
        """
        matched_ids: set[str] = set()
        query_lower = query.lower()

        for trigger, card_ids in self._trigger_index.items():
            if trigger in query_lower:
                for cid in card_ids:
                    card = self._cards.get(cid)
                    if card:
                        if not domain or card.domain == domain:
                            matched_ids.add(cid)

        return [self._cards[cid] for cid in matched_ids if cid in self._cards]

    async def _search_by_vector(
        self, query: str, domain: str = ""
    ) -> list[RAGCard]:
        """基于向量相似度搜索（需要 LLM Provider 生成 embedding）

        Args:
            query: 查询文本
            domain: 领域过滤

        Returns:
            list[RAGCard]: 匹配卡片列表
        """
        if self._llm is None:
            return []

        try:
            # 使用 LLM 生成 query embedding
            # 注意: 这需要 OpenAI 的 embeddings.create()，目前用简单关键词 fallback
            # Sprint 3 将实现完整的 embedding pipeline
            return []

        except Exception:
            return []
