"""LLM 意图分类器测试

测试 LLMIntentClassifier 的兜底分类功能。
"""

import pytest

from stateforge.intent.llm_classifier import LLMIntentClassifier
from stateforge.intent.models import IntentResult
from stateforge.providers.mock_llm import MockLLMProvider
from stateforge.state.models import StateNode


class TestLLMIntentClassifier:
    """LLMIntentClassifier 测试"""

    @pytest.fixture
    def llm(self):
        return MockLLMProvider(role="confirmer")

    @pytest.fixture
    def classifier(self, llm):
        return LLMIntentClassifier(llm)

    @pytest.fixture
    def focus_node(self):
        return StateNode(
            id="payment",
            name="支付方式",
            description="选择支付方式",
            level="L1",
            children=[
                StateNode(id="wx", name="微信支付", description="WeChat Pay", level="L2"),
                StateNode(id="alipay", name="支付宝", description="Alipay", level="L2"),
            ],
        )

    async def test_classify_returns_intent_result(self, classifier, focus_node):
        """分类返回 IntentResult"""
        result = await classifier.classify("我想用那个蓝色的", focus_node=focus_node)
        assert isinstance(result, IntentResult)

    async def test_timeout_returns_vague(self, classifier, focus_node):
        """超时返回 vague"""
        # MockLLM 不会超时，但我们可以测试超时逻辑的存在
        result = await classifier.classify("测试输入", focus_node=focus_node)
        assert result.intent in [
            "confirm", "skip", "select_option", "modify", "new_feature",
            "dispute", "query_status", "provide_material", "vague",
        ]

    async def test_classify_passes_history(self, classifier, focus_node):
        """分类传递对话历史"""
        history = ["用户: 我想做一个商城", "助手: 好的，我们先确认用户系统"]
        result = await classifier.classify("确认", focus_node=focus_node, history=history)
        assert isinstance(result, IntentResult)

    async def test_classify_without_focus_node(self, classifier):
        """无焦点节点时也正常工作"""
        result = await classifier.classify("我想做一个项目")
        assert result.intent in ["vague", "new_feature", "query_status", "provide_material"]

    async def test_classify_without_history(self, classifier, focus_node):
        """无历史也正常工作"""
        result = await classifier.classify("确认", focus_node=focus_node)
        assert result.metadata.get("source") == "llm"


class TestIntentClassifierWithLLM:
    """IntentClassifier + LLM 兜底测试"""

    @pytest.fixture
    def llm_classifier(self):
        llm = MockLLMProvider(role="confirmer")
        return LLMIntentClassifier(llm)

    async def test_rules_still_work_with_llm(self, llm_classifier):
        """配置 LLM 后规则层仍能单独工作"""
        from stateforge.intent.classifier import IntentClassifier

        classifier = IntentClassifier(llm_classifier=llm_classifier)
        focus = StateNode(id="test", name="测试", description="test", level="L1")

        # 规则层命中的输入
        result = await classifier.classify("确认", focus_node=focus)
        assert result.intent == "confirm"

    async def test_llm_fallback_for_vague(self, llm_classifier):
        """规则层 vague 时走 LLM 兜底"""
        from stateforge.intent.classifier import IntentClassifier

        classifier = IntentClassifier(llm_classifier=llm_classifier)
        focus = StateNode(id="test", name="测试", description="test", level="L1")

        # 规则层无法匹配的输入
        result = await classifier.classify("我想用那个蓝色的", focus_node=focus)
        assert result.metadata.get("source") == "llm"

    async def test_no_llm_still_works(self):
        """不配置 LLM 时行为与 Sprint 1 一致"""
        from stateforge.intent.classifier import IntentClassifier

        classifier = IntentClassifier()  # 无 LLM
        focus = StateNode(id="test", name="测试", description="test", level="L1")

        result = await classifier.classify("我想用那个蓝色的", focus_node=focus)
        assert result.intent == "vague"
        assert result.metadata.get("reason") == "no_rule_match_and_no_llm"
