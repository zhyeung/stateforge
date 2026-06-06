"""向量存储实现

提供 VectorStore 抽象和 InMemoryVectorStore 实现。

MVP 阶段使用内存向量库，纯 Python 实现余弦相似度搜索，
不依赖任何外部服务（如 Qdrant、Pinecone）。

嵌入维度默认为 1536（OpenAI text-embedding-ada-002 维度）。
"""

import math
from abc import ABC, abstractmethod
from typing import Optional

from stateforge.rag.models import Document


class VectorStore(ABC):
    """向量数据库抽象

    支持语义搜索和文档管理。
    """

    @abstractmethod
    async def search(
        self, collection: str, query_vector: list[float], top_k: int = 5
    ) -> list[Document]:
        """在指定集合中搜索最相似的文档

        Args:
            collection: 集合名称
            query_vector: 查询向量
            top_k: 返回结果数量

        Returns:
            list[Document]: 按相似度降序排列的文档列表
        """
        ...

    @abstractmethod
    async def upsert(
        self, collection: str, documents: list[Document], vectors: list[list[float]]
    ) -> None:
        """插入或更新文档及向量

        Args:
            collection: 集合名称
            documents: 文档列表
            vectors: 对应的向量列表
        """
        ...

    @abstractmethod
    async def delete(self, collection: str, ids: list[str]) -> None:
        """从集合中删除指定文档

        Args:
            collection: 集合名称
            ids: 文档 ID 列表
        """
        ...


class InMemoryVectorStore(VectorStore):
    """内存向量库实现

    纯 Python 实现，零外部依赖，适用于 MVP 和测试。

    使用示例:
        store = InMemoryVectorStore()
        await store.upsert("risks", [doc], [embedding])
        results = await store.search("risks", query_vec, top_k=5)
    """

    def __init__(self, embedding_dim: int = 1536):
        """初始化内存向量库

        Args:
            embedding_dim: 嵌入向量的维度
        """
        self._embedding_dim = embedding_dim
        self._collections: dict[str, dict] = {}

    async def search(
        self,
        collection: str,
        query_vector: list[float],
        top_k: int = 5,
    ) -> list[Document]:
        """余弦相似度搜索

        对集合中每个文档计算余弦相似度，返回 top_k 结果。
        时间复杂度 O(n*d)，n 为文档数，d 为向量维度。
        """
        if collection not in self._collections:
            return []

        col = self._collections[collection]
        documents: list[Document] = col["documents"]
        vectors: list[list[float]] = col["vectors"]

        if not documents:
            return []

        # 计算所有文档的余弦相似度
        scores = []
        for i, vec in enumerate(vectors):
            score = self._cosine_similarity(query_vector, vec)
            if score > 0:  # 只保留正相关的
                scores.append((i, score))

        # 按相似度降序排序
        scores.sort(key=lambda x: x[1], reverse=True)

        # 取 top_k
        results = []
        for idx, score in scores[:top_k]:
            doc = documents[idx]
            results.append(Document(
                id=doc.id,
                content=doc.content,
                metadata=doc.metadata,
                score=score,
            ))

        return results

    async def upsert(
        self,
        collection: str,
        documents: list[Document],
        vectors: list[list[float]],
    ) -> None:
        """插入文档和向量

        Args:
            collection: 集合名称
            documents: 文档列表
            vectors: 嵌入向量列表（与 documents 一一对应）
        """
        if len(documents) != len(vectors):
            raise ValueError(
                f"documents and vectors must have same length, "
                f"got {len(documents)} and {len(vectors)}"
            )

        if collection not in self._collections:
            self._collections[collection] = {
                "documents": [],
                "vectors": [],
                "id_to_idx": {},
            }

        col = self._collections[collection]
        for doc, vec in zip(documents, vectors):
            # 检查是否已存在，存在则更新
            if doc.id in col["id_to_idx"]:
                idx = col["id_to_idx"][doc.id]
                col["documents"][idx] = doc
                col["vectors"][idx] = vec
            else:
                col["id_to_idx"][doc.id] = len(col["documents"])
                col["documents"].append(doc)
                col["vectors"].append(vec)

    async def delete(self, collection: str, ids: list[str]) -> None:
        """删除文档"""
        if collection not in self._collections:
            return

        col = self._collections[collection]
        for doc_id in ids:
            if doc_id in col["id_to_idx"]:
                idx = col["id_to_idx"][doc_id]
                # 标记为删除（不实际移除以保持索引稳定性）
                col["documents"][idx] = Document(id=doc_id, content="[deleted]")
                col["vectors"][idx] = [0.0] * self._embedding_dim
                del col["id_to_idx"][doc_id]

    def _cosine_similarity(self, a: list[float], b: list[float]) -> float:
        """计算两个向量的余弦相似度

        Args:
            a: 向量 A
            b: 向量 B

        Returns:
            float: 余弦相似度 ([-1.0, 1.0])
        """
        if len(a) != len(b):
            return 0.0

        dot_product = sum(x * y for x, y in zip(a, b))
        norm_a = math.sqrt(sum(x * x for x in a))
        norm_b = math.sqrt(sum(y * y for y in b))

        if norm_a == 0.0 or norm_b == 0.0:
            return 0.0

        return dot_product / (norm_a * norm_b)
