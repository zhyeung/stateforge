"""LLM 意图分类器

当规则层（IntentClassifier.classify_by_rules）返回 vague 时，
调用便宜的 LLM 做二次分类。实现三级分类的第二层。

Prompt 极简（< 200 Token），超时 5s，失败返回 vague。
不记录长对话历史到 LLM。
"""

import asyncio
import json
from typing import Optional

from stateforge.intent.models import IntentResult
from stateforge.providers.base import LLMProvider
from stateforge.state.models import StateNode

# 极简 Prompt 模板（< 200 Token）
_INTENT_CLASSIFIER_PROMPT = """你是意图分类器。判断用户意图，只返回 JSON。

意图选项: confirm, skip, select_option, modify, new_feature, dispute, query_status, provide_material, vague

当前焦点: {focus_name}
子选项: {children_names}
最近对话: {history}
用户输入: {text}

返回格式: {{"intent": "confirm", "confidence": 0.95}}"""


class LLMIntentClassifier:
    """LLM 意图分类器

    当规则层未命中时，调用轻量模型做意图分类。

    使用示例:
        llm = OpenAIProvider(model="gpt-4o-mini")
        classifier = LLMIntentClassifier(llm)
        result = await classifier.classify("我想用那个蓝色的", focus_node)
    """

    INTENT_OPTIONS = [
        "confirm",
        "skip",
        "select_option",
        "modify",
        "new_feature",
        "dispute",
        "query_status",
        "provide_material",
        "vague",
    ]

    def __init__(
        self,
        llm_provider: LLMProvider,
        timeout: float = 5.0,
    ):
        """初始化 LLM 意图分类器

        Args:
            llm_provider: LLM 提供者（如 OpenAIProvider）
            timeout: 超时时间（秒），默认 5 秒
        """
        self._llm = llm_provider
        self._timeout = timeout

    async def classify(
        self,
        text: str,
        focus_node: Optional[StateNode] = None,
        history: Optional[list[str]] = None,
    ) -> IntentResult:
        """调用 LLM 做意图分类

        Args:
            text: 用户输入文本
            focus_node: 当前焦点节点（可选）
            history: 对话历史（最近 3 轮），列表中的每个元素为一轮摘要

        Returns:
            IntentResult: 意图分类结果。LLM 调用失败时返回 vague。
        """
        if history is None:
            history = []

        # 构建子选项名称列表
        children_names = ""
        if focus_node and focus_node.children:
            children_names = ", ".join(c.name for c in focus_node.children)

        # 构建历史摘要（最多 3 轮）
        history_text = "; ".join(history[-3:]) if history else "无"

        # 构建 Prompt
        prompt = _INTENT_CLASSIFIER_PROMPT.format(
            focus_name=f"{focus_node.name} - {focus_node.description}" if focus_node else "无",
            children_names=children_names or "无",
            history=history_text,
            text=text,
        )

        messages = [
            {"role": "system", "content": "你只返回 JSON，不要解释。"},
            {"role": "user", "content": prompt},
        ]

        try:
            # 超时控制
            response = await asyncio.wait_for(
                self._llm.chat_json(messages, temperature=0.1, max_tokens=128),
                timeout=self._timeout,
            )
            
            intent = response.get("intent", "vague")
            confidence = response.get("confidence", 0.0)

            # 校验 intent 有效性
            if intent not in self.INTENT_OPTIONS:
                intent = "vague"
                confidence = 0.0

            # 确保置信度在有效范围
            confidence = max(0.0, min(1.0, float(confidence)))

            return IntentResult(
                intent=intent,  # type: ignore[arg-type]
                confidence=confidence,
                metadata={
                    "source": "llm",
                    "raw_response": response,
                },
            )

        except asyncio.TimeoutError:
            return IntentResult(
                intent="vague",
                confidence=0.0,
                metadata={"source": "llm", "reason": "timeout"},
            )
        except Exception as exc:
            return IntentResult(
                intent="vague",
                confidence=0.0,
                metadata={"source": "llm", "reason": f"error: {exc}"},
            )

    async def classify_sync(
        self,
        text: str,
        focus_node: Optional[StateNode] = None,
        history: Optional[list[str]] = None,
    ) -> IntentResult:
        """同步风格的意图分类（内部调用 async 版本）

        用于不方便使用 async 的场景。
        """
        return await self.classify(text, focus_node, history)
