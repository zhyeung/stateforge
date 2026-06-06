"""RAG 检索模块

提供三层 RAG（检索增强生成）接口：
    L1: 元数据卡片检索（风险/规范/成本提示）
    L2: 生成范式检索（代码模板、架构模式）
    L3: 原始语料引用

MVP 阶段主要实现 L1 关键词触发匹配 + 内存缓存。

使用示例:
    from stateforge.rag import RAGRetriever, build_demo_l1_cards
    retriever = RAGRetriever()
    retriever.load_l1_cards(build_demo_l1_cards())
    cards = await retriever.search_l1("支付", "wechat-miniapp")
"""

from stateforge.rag.l1_cards import build_demo_l1_cards
from stateforge.rag.models import Document, RAGCard
from stateforge.rag.retriever import RAGRetriever
from stateforge.rag.store import InMemoryVectorStore, VectorStore

__all__ = [
    "RAGCard",
    "Document",
    "VectorStore",
    "InMemoryVectorStore",
    "RAGRetriever",
    "build_demo_l1_cards",
]
