"""意图分类器测试"""

import pytest

from stateforge.intent.classifier import IntentClassifier
from stateforge.intent.models import IntentResult
from stateforge.state.models import StateNode


class TestIntentResult:
    """IntentResult 模型测试"""
    
    async def test_create_intent_result(self):
        """测试创建意图结果"""
        result = IntentResult(
            intent="confirm",
            confidence=0.9,
            metadata={"keyword": "确认"}
        )
        
        assert result.intent == "confirm"
        assert result.confidence == 0.9
        assert result.metadata == {"keyword": "确认"}
    
    async def test_intent_result_repr(self):
        """测试意图结果的字符串表示"""
        result = IntentResult(intent="skip", confidence=0.85)
        repr_str = repr(result)
        
        assert "skip" in repr_str
        assert "0.85" in repr_str


class TestIntentClassifierBasic:
    """IntentClassifier 基础功能测试"""
    
    @pytest.fixture
    def classifier(self):
        """创建意图分类器实例"""
        return IntentClassifier()
    
    async def test_empty_input_returns_vague(self, classifier):
        """测试空输入返回 vague"""
        result = await classifier.classify("")
        
        assert result.intent == "vague"
        assert result.confidence == 0.0
    
    async def test_whitespace_only_returns_vague(self, classifier):
        """测试纯空白输入返回 vague"""
        result = await classifier.classify("   ")
        
        assert result.intent == "vague"
        assert result.confidence == 0.0
    
    async def test_no_focus_node_confirm_keywords_return_vague(self, classifier):
        """测试无焦点节点时，确认类关键词返回 vague"""
        # 没有焦点节点时，"好的"应该返回 vague
        result = await classifier.classify("好的", focus_node=None)
        
        assert result.intent == "vague"
        assert result.confidence == 0.0
    
    async def test_with_focus_node_confirm_keywords_return_confirm(self, classifier):
        """测试有焦点节点时，确认类关键词返回 confirm"""
        focus_node = StateNode(
            id="node1",
            name="Test Node",
            description="A test node",
            level="L1"
        )
        
        result = await classifier.classify("好的", focus_node=focus_node)
        
        assert result.intent == "confirm"
        assert result.confidence >= 0.7


class TestConfirmIntent:
    """确认类意图测试"""
    
    @pytest.fixture
    def classifier(self):
        return IntentClassifier()
    
    @pytest.fixture
    def focus_node(self):
        return StateNode(
            id="payment",
            name="支付方式",
            description="选择支付方式",
            level="L1"
        )
    
    async def test_chinese_confirm_keywords(self, classifier, focus_node):
        """测试中文确认关键词"""
        confirm_words = ["确认", "确定", "好的", "可以", "同意", "没错", "对", "是的"]
        
        for word in confirm_words:
            result = await classifier.classify(word, focus_node=focus_node)
            assert result.intent == "confirm", f"Failed for '{word}'"
            assert result.confidence >= 0.7, f"Low confidence for '{word}'"
    
    async def test_english_confirm_keywords(self, classifier, focus_node):
        """测试英文确认关键词"""
        confirm_words = ["yes", "ok", "okay", "confirm", "agree"]
        
        for word in confirm_words:
            result = await classifier.classify(word, focus_node=focus_node)
            assert result.intent == "confirm", f"Failed for '{word}'"
            assert result.confidence >= 0.7, f"Low confidence for '{word}'"
    
    async def test_conditional_confirm_returns_modify(self, classifier, focus_node):
        """测试有条件确认返回 modify（如'好的，但是...'）"""
        conditional_inputs = [
            "好的，但是需要调整一下",
            "可以，不过有个问题",
            "确认，但要修改细节",
            "yes, but need changes"
        ]
        
        for text in conditional_inputs:
            result = await classifier.classify(text, focus_node=focus_node)
            assert result.intent == "modify", f"Failed for '{text}'"


class TestSkipIntent:
    """跳过类意图测试"""
    
    @pytest.fixture
    def classifier(self):
        return IntentClassifier()
    
    @pytest.fixture
    def focus_node(self):
        return StateNode(
            id="feature",
            name="可选功能",
            description="Optional feature",
            level="L2"
        )
    
    async def test_chinese_skip_keywords(self, classifier, focus_node):
        """测试中文跳过关键词"""
        skip_words = ["跳过", "忽略", "不要", "不需要", "取消", "略过", "下一个"]
        
        for word in skip_words:
            result = await classifier.classify(word, focus_node=focus_node)
            assert result.intent == "skip", f"Failed for '{word}'"
            assert result.confidence >= 0.7, f"Low confidence for '{word}'"
    
    async def test_english_skip_keywords(self, classifier, focus_node):
        """测试英文跳过关键词"""
        skip_words = ["skip", "ignore", "pass", "next", "no need"]
        
        for word in skip_words:
            result = await classifier.classify(word, focus_node=focus_node)
            assert result.intent == "skip", f"Failed for '{word}'"
            assert result.confidence >= 0.7, f"Low confidence for '{word}'"


class TestSelectOptionIntent:
    """选项选择类意图测试"""
    
    @pytest.fixture
    def classifier(self):
        return IntentClassifier()
    
    @pytest.fixture
    def parent_node(self):
        """创建带子节点的父节点"""
        children = [
            StateNode(id="wechat", name="微信支付", description="WeChat Pay", level="L2"),
            StateNode(id="alipay", name="支付宝", description="Alipay", level="L2"),
            StateNode(id="card", name="银行卡", description="Bank Card", level="L2")
        ]
        
        return StateNode(
            id="payment",
            name="支付方式",
            description="Payment methods",
            level="L1",
            children=children
        )
    
    async def test_exact_option_match(self, classifier, parent_node):
        """测试精确匹配选项名称"""
        result = await classifier.classify("微信支付", focus_node=parent_node)
        
        assert result.intent == "select_option"
        assert result.confidence >= 0.8
        assert result.metadata.get("matched_option") == "微信支付"
    
    async def test_partial_option_match(self, classifier, parent_node):
        """测试部分匹配选项名称"""
        result = await classifier.classify("我想用微信支付", focus_node=parent_node)
        
        assert result.intent == "select_option"
        assert result.confidence >= 0.7
        assert result.metadata.get("matched_option") == "微信支付"
    
    async def test_english_option_match(self, classifier, parent_node):
        """测试英文选项匹配"""
        result = await classifier.classify("I want Alipay", focus_node=parent_node)
        
        assert result.intent == "select_option"
        assert result.metadata.get("matched_option") == "支付宝"
    
    async def test_no_option_match_returns_none_from_rules(self, classifier, parent_node):
        """测试无选项匹配时规则返回 None"""
        result = classifier.classify_by_rules("随便选一个", focus_node=parent_node)
        
        # 如果没有匹配到任何规则，应该返回 None
        # （最终 classify 会将其转为 vague）
        if result is not None:
            assert result.intent != "select_option"


class TestModifyIntent:
    """修改类意图测试"""
    
    @pytest.fixture
    def classifier(self):
        return IntentClassifier()
    
    async def test_chinese_modify_keywords(self, classifier):
        """测试中文修改关键词"""
        modify_words = ["修改", "改一下", "调整", "变更", "更新", "优化", "改进", "替换"]
        
        for word in modify_words:
            result = await classifier.classify(word)
            assert result.intent == "modify", f"Failed for '{word}'"
            assert result.confidence >= 0.7, f"Low confidence for '{word}'"
    
    async def test_english_modify_keywords(self, classifier):
        """测试英文修改关键词"""
        modify_words = ["modify", "change", "update", "adjust", "edit", "fix"]
        
        for word in modify_words:
            result = await classifier.classify(word)
            assert result.intent == "modify", f"Failed for '{word}'"
            assert result.confidence >= 0.7, f"Low confidence for '{word}'"


class TestNewFeatureIntent:
    """新功能类意图测试"""
    
    @pytest.fixture
    def classifier(self):
        return IntentClassifier()
    
    async def test_chinese_new_feature_keywords(self, classifier):
        """测试中文新功能关键词"""
        new_feature_words = ["新增", "添加", "增加", "新加", "补充", "再加一个", "还要"]
        
        for word in new_feature_words:
            result = await classifier.classify(word)
            assert result.intent == "new_feature", f"Failed for '{word}'"
            assert result.confidence >= 0.7, f"Low confidence for '{word}'"
    
    async def test_english_new_feature_keywords(self, classifier):
        """测试英文新功能关键词"""
        new_feature_words = ["add", "new feature", "create", "also need"]
        
        for word in new_feature_words:
            result = await classifier.classify(word)
            assert result.intent == "new_feature", f"Failed for '{word}'"
            assert result.confidence >= 0.7, f"Low confidence for '{word}'"


class TestDisputeIntent:
    """争议类意图测试"""
    
    @pytest.fixture
    def classifier(self):
        return IntentClassifier()
    
    async def test_chinese_dispute_keywords(self, classifier):
        """测试中文争议关键词"""
        dispute_words = ["不对", "错误", "有问题", "质疑", "不同意", "反对", "不合理", "为什么"]
        
        for word in dispute_words:
            result = await classifier.classify(word)
            assert result.intent == "dispute", f"Failed for '{word}'"
            assert result.confidence >= 0.7, f"Low confidence for '{word}'"
    
    async def test_english_dispute_keywords(self, classifier):
        """测试英文争议关键词"""
        dispute_words = ["wrong", "disagree", "question", "why", "incorrect"]
        
        for word in dispute_words:
            result = await classifier.classify(word)
            assert result.intent == "dispute", f"Failed for '{word}'"
            assert result.confidence >= 0.7, f"Low confidence for '{word}'"


class TestQueryStatusIntent:
    """查询状态类意图测试"""
    
    @pytest.fixture
    def classifier(self):
        return IntentClassifier()
    
    async def test_chinese_query_status_keywords(self, classifier):
        """测试中文查询状态关键词"""
        query_words = ["状态", "进度", "完成", "还剩", "还有多少", "确认了多少", "目前"]
        
        for word in query_words:
            result = await classifier.classify(word)
            assert result.intent == "query_status", f"Failed for '{word}'"
            assert result.confidence >= 0.6, f"Low confidence for '{word}'"
    
    async def test_english_query_status_keywords(self, classifier):
        """测试英文查询状态关键词"""
        query_words = ["status", "progress", "how many", "remaining", "current"]
        
        for word in query_words:
            result = await classifier.classify(word)
            assert result.intent == "query_status", f"Failed for '{word}'"
            assert result.confidence >= 0.6, f"Low confidence for '{word}'"


class TestProvideMaterialIntent:
    """提供材料类意图测试"""
    
    @pytest.fixture
    def classifier(self):
        return IntentClassifier()
    
    async def test_chinese_provide_material_keywords(self, classifier):
        """测试中文提供材料关键词"""
        provide_words = ["提供", "上传", "提交", "给你", "这是", "附件", "文档", "资料"]
        
        for word in provide_words:
            result = await classifier.classify(word)
            assert result.intent == "provide_material", f"Failed for '{word}'"
            assert result.confidence >= 0.7, f"Low confidence for '{word}'"
    
    async def test_english_provide_material_keywords(self, classifier):
        """测试英文提供材料关键词"""
        provide_words = ["provide", "upload", "submit", "here is", "attachment"]
        
        for word in provide_words:
            result = await classifier.classify(word)
            assert result.intent == "provide_material", f"Failed for '{word}'"
            assert result.confidence >= 0.7, f"Low confidence for '{word}'"


class TestVagueIntent:
    """模糊意图测试"""
    
    @pytest.fixture
    def classifier(self):
        return IntentClassifier()
    
    async def test_unrecognized_input_returns_vague(self, classifier):
        """测试无法识别的输入返回 vague"""
        random_inputs = [
            "asdfghjkl",
            "今天天气不错",
            "我喜欢吃苹果",
            "random text here"
        ]
        
        for text in random_inputs:
            result = await classifier.classify(text)
            assert result.intent == "vague", f"Failed for '{text}'"
            assert result.confidence == 0.0, f"Non-zero confidence for vague input '{text}'"
    
    async def test_no_focus_node_with_confirm_keywords(self, classifier):
        """测试无焦点节点时的确认关键词返回 vague"""
        result = await classifier.classify("好的", focus_node=None)
        
        assert result.intent == "vague"
        assert result.confidence == 0.0
        assert result.metadata.get("reason") == "no_focus_node_for_confirm"


class TestContextAwareness:
    """上下文感知测试"""
    
    @pytest.fixture
    def classifier(self):
        return IntentClassifier()
    
    async def test_same_word_different_context(self, classifier):
        """测试同一词汇在不同上下文中的不同意图
        
        "好的"在有焦点节点时是 confirm，无焦点节点时是 vague
        """
        # 无焦点节点
        result_without_context = await classifier.classify("好的", focus_node=None)
        assert result_without_context.intent == "vague"
        
        # 有焦点节点
        focus_node = StateNode(
            id="test",
            name="Test",
            description="Test node",
            level="L1"
        )
        result_with_context = await classifier.classify("好的", focus_node=focus_node)
        assert result_with_context.intent == "confirm"
    
    async def test_boundary_case_conditional_confirm(self, classifier):
        """测试边界情况：'好的，但是...'"""
        focus_node = StateNode(
            id="test",
            name="Test",
            description="Test node",
            level="L1"
        )
        
        # 有条件确认应该返回 modify
        result = await classifier.classify("好的，但是需要调整", focus_node=focus_node)
        assert result.intent == "modify"


class TestMetadata:
    """元数据测试"""
    
    @pytest.fixture
    def classifier(self):
        return IntentClassifier()
    
    @pytest.fixture
    def focus_node(self):
        children = [
            StateNode(id="opt1", name="选项一", description="Option 1", level="L2"),
            StateNode(id="opt2", name="选项二", description="Option 2", level="L2")
        ]
        
        return StateNode(
            id="parent",
            name="Parent",
            description="Parent node",
            level="L1",
            children=children
        )
    
    async def test_confirm_intent_has_matched_keywords(self, classifier, focus_node):
        """测试确认意图包含匹配的关键词"""
        result = await classifier.classify("确认", focus_node=focus_node)
        
        assert "matched_keywords" in result.metadata
        assert "确认" in result.metadata["matched_keywords"]
    
    async def test_select_option_intent_has_option_info(self, classifier, focus_node):
        """测试选项选择意图包含选项信息"""
        result = await classifier.classify("选项一", focus_node=focus_node)
        
        assert "matched_option" in result.metadata
        assert result.metadata["matched_option"] == "选项一"
        assert "option_id" in result.metadata


class TestConfidence:
    """置信度测试"""
    
    @pytest.fixture
    def classifier(self):
        return IntentClassifier()
    
    @pytest.fixture
    def focus_node(self):
        return StateNode(
            id="test",
            name="Test",
            description="Test node",
            level="L1"
        )
    
    async def test_vague_intent_has_zero_confidence(self, classifier):
        """测试 vague 意图的置信度为 0"""
        result = await classifier.classify("随机文本")
        
        assert result.confidence == 0.0
    
    async def test_explicit_keywords_have_high_confidence(self, classifier, focus_node):
        """测试明确关键词有高置信度"""
        explicit_words = ["确认", "跳过", "修改"]
        
        for word in explicit_words:
            result = await classifier.classify(word, focus_node=focus_node)
            assert result.confidence >= 0.7, f"Low confidence for explicit keyword '{word}'"
    
    async def test_option_match_has_good_confidence(self, classifier):
        """测试选项匹配有良好置信度"""
        child = StateNode(id="child1", name="特定选项", description="Specific option", level="L2")
        parent = StateNode(
            id="parent",
            name="Parent",
            description="Parent",
            level="L1",
            children=[child]
        )
        
        result = await classifier.classify("特定选项", focus_node=parent)
        
        assert result.confidence >= 0.7
