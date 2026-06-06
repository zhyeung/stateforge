"""RAG 模块测试

测试 RAGCard 模型、InMemoryVectorStore、RAGRetriever 和 L1 卡片数据。
"""

import pytest

from stateforge.rag.models import RAGCard, Document
from stateforge.rag.store import InMemoryVectorStore
from stateforge.rag.retriever import RAGRetriever
from stateforge.rag.l1_cards import build_demo_l1_cards


# ========== RAGCard 模型测试 ==========


class TestRAGCard:
    """RAGCard 模型测试"""

    def test_create_card(self):
        """创建卡片"""
        card = RAGCard(
            id="test_001",
            summary="测试摘要",
            trigger=["支付", "收款"],
            risk_level="high",
        )

        assert card.id == "test_001"
        assert card.domain == "software"  # 默认值
        assert "支付" in card.trigger

    def test_card_defaults(self):
        """默认值检查"""
        card = RAGCard(id="test")

        assert card.type == "risk"
        assert card.level == "L1"
        assert card.risk_level == "medium"
        assert card.region == ["cn"]


# ========== InMemoryVectorStore 测试 ==========


class TestInMemoryVectorStore:
    """InMemoryVectorStore 测试"""

    @pytest.fixture
    def store(self):
        return InMemoryVectorStore()

    async def test_search_empty_store(self, store):
        """搜索空存储返回空列表"""
        results = await store.search("test", [1.0, 0.0, 0.0])
        assert results == []

    async def test_upsert_and_search(self, store):
        """插入文档后可搜索"""
        doc = Document(id="doc1", content="测试文档", metadata={"type": "risk"})
        vec = [1.0, 0.0, 0.0]
        await store.upsert("risks", [doc], [vec])

        results = await store.search("risks", [1.0, 0.0, 0.0])
        assert len(results) == 1
        assert results[0].id == "doc1"
        assert results[0].score > 0.9  # 完全相同

    async def test_search_returns_top_k(self, store):
        """搜索返回 top_k 结果"""
        docs = [
            Document(id=f"doc{i}", content=f"Doc {i}")
            for i in range(5)
        ]
        vecs = [[float(i), 0.0, 0.0] for i in range(5)]
        await store.upsert("test", docs, vecs)

        # 查询最接近 [2.0, 0.0, 0.0] 的
        results = await store.search("test", [2.0, 0.0, 0.0], top_k=3)
        assert len(results) == 3

    async def test_upsert_updates_existing(self, store):
        """更新已存在的文档"""
        doc = Document(id="doc1", content="旧内容")
        await store.upsert("test", [doc], [[1.0, 0.0, 0.0]])

        # 更新
        new_doc = Document(id="doc1", content="新内容")
        await store.upsert("test", [new_doc], [[0.5, 0.5, 0.0]])

        results = await store.search("test", [0.5, 0.5, 0.0])
        assert results[0].content == "新内容"

    async def test_delete_document(self, store):
        """删除文档"""
        doc = Document(id="doc1", content="测试")
        await store.upsert("test", [doc], [[1.0, 0.0, 0.0]])

        await store.delete("test", ["doc1"])

        results = await store.search("test", [1.0, 0.0, 0.0])
        assert len(results) == 0 or results[0].content == "[deleted]"

    async def test_collection_isolation(self, store):
        """不同集合之间隔离"""
        doc_a = Document(id="a", content="A")
        doc_b = Document(id="b", content="B")

        await store.upsert("col_a", [doc_a], [[1.0, 0.0]])
        await store.upsert("col_b", [doc_b], [[0.0, 1.0]])

        results_a = await store.search("col_a", [1.0, 0.0])
        assert len(results_a) == 1
        assert results_a[0].id == "a"


# ========== RAGRetriever 测试 ==========


class TestRAGRetriever:
    """RAGRetriever 测试"""

    @pytest.fixture
    def retriever(self):
        r = RAGRetriever()
        r.load_l1_cards(build_demo_l1_cards())
        return r

    async def test_search_l1_trigger_match(self, retriever):
        """触发关键词匹配"""
        cards = await retriever.search_l1("支付功能怎么实现")
        assert len(cards) >= 1
        assert any(c.id == "risk_wx_pay_license" for c in cards)

    async def test_search_l1_privacy_match(self, retriever):
        """隐私相关触发"""
        cards = await retriever.search_l1("需要收集用户手机号")
        assert len(cards) >= 1
        assert any(c.id == "risk_privacy" for c in cards)

    async def test_search_l1_domain_filter(self, retriever):
        """领域过滤"""
        cards = await retriever.search_l1("字体选择", domain="design")
        assert len(cards) >= 1
        assert any(c.id == "risk_font_copyright" for c in cards)

    async def test_search_l1_no_match(self, retriever):
        """无匹配时返回空列表"""
        cards = await retriever.search_l1("完全不相关的内容xyz")
        assert cards == []

    async def test_get_cached_risks(self, retriever):
        """静态缓存命中"""
        cards = retriever.get_cached_risks(["支付", "收款"])
        assert len(cards) >= 1
        assert any(c.id == "risk_wx_pay_license" for c in cards)

    async def test_get_cached_risks_no_match(self, retriever):
        """缓存未命中返回空"""
        cards = retriever.get_cached_risks(["xyz"])
        assert cards == []

    async def test_search_l2_returns_empty(self, retriever):
        """L2 检索返回空（Sprint 3 实现）"""
        docs = await retriever.search_l2("query")
        assert docs == []


# ========== L1 卡片数据测试 ==========


class TestDemoL1Cards:
    """演示 L1 卡片数据完整性测试"""

    def test_all_cards_have_required_fields(self):
        """所有卡片包含必要字段"""
        cards = build_demo_l1_cards()
        assert len(cards) >= 5

        for card in cards:
            assert card.id, f"Card missing id: {card}"
            assert card.summary, f"Card {card.id} missing summary"
            assert card.trigger, f"Card {card.id} missing trigger"
            assert card.risk_level in ("critical", "high", "medium", "low")

    def test_cards_have_unique_ids(self):
        """卡片 ID 唯一"""
        cards = build_demo_l1_cards()
        ids = [c.id for c in cards]
        assert len(ids) == len(set(ids))
