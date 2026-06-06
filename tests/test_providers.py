"""Providers 模块测试

测试抽象基类和 LLM Provider 实现。
"""

import pytest

from stateforge.providers.base import LLMResponse
from stateforge.providers.mock_llm import MockLLMProvider


# ========== MockLLMProvider 测试 ==========


class TestMockLLMProviderChat:
    """MockLLMProvider chat 方法测试"""

    @pytest.fixture
    def llm(self):
        return MockLLMProvider(role="confirmer")

    async def test_chat_returns_llm_response(self, llm):
        """chat 返回 LLMResponse 对象"""
        response = await llm.chat([
            {"role": "system", "content": "confirmer agent"},
            {"role": "user", "content": "确认"},
        ])
        assert isinstance(response, LLMResponse)
        assert response.content
        assert response.finish_reason == "stop"

    async def test_chat_records_spy_messages(self, llm):
        """chat 记录 spy messages"""
        messages = [
            {"role": "system", "content": "confirmer agent"},
            {"role": "user", "content": "确认"},
        ]
        await llm.chat(messages)
        assert len(llm.spy_messages) == 1
        assert llm.spy_messages[0] == messages

    async def test_chat_explorer_role(self):
        """explorer 角色返回展开提示"""
        llm = MockLLMProvider(role="explorer")
        response = await llm.chat([
            {"role": "system", "content": "explorer agent"},
            {"role": "user", "content": "项目描述"},
        ])
        assert "模块" in response.content

    async def test_chat_summarizer_role(self):
        """summarizer 角色返回完成提示"""
        llm = MockLLMProvider(role="summarizer")
        response = await llm.chat([
            {"role": "system", "content": "summarizer agent"},
            {"role": "user", "content": "总结"},
        ])
        assert "确认" in response.content


class TestMockLLMProviderChatJson:
    """MockLLMProvider chat_json 方法测试"""

    @pytest.fixture
    def llm(self):
        return MockLLMProvider(role="confirmer")

    async def test_explorer_returns_structure(self):
        """explorer 返回 add_child 指令"""
        llm = MockLLMProvider(role="explorer")
        response = await llm.chat_json([
            {"role": "system", "content": "explorer agent"},
            {"role": "user", "content": "微信商城：用户系统+商品管理+支付"},
        ])

        assert "instructions" in response
        assert len(response["instructions"]) >= 2
        assert response["instructions"][0]["action"] == "add_child"
        assert "reasoning" in response

    async def test_explorer_expand_returns_l2_nodes(self):
        """explorer expand 返回 L2 子节点"""
        llm = MockLLMProvider(role="explorer")
        response = await llm.chat_json([
            {"role": "system", "content": "explorer agent"},
            {"role": "user", "content": "展开用户系统的详情"},
        ])

        assert "instructions" in response
        # 展开应该包含 L2 子节点
        actions = [i["action"] for i in response["instructions"]]
        assert all(a == "add_child" for a in actions)

    async def test_confirmer_confirm_returns_confirm_node(self):
        """confirmer confirm 返回 confirm_node 指令"""
        response = await MockLLMProvider(role="confirmer").chat_json([
            {"role": "system", "content": "confirmer agent"},
            {"role": "user", "content": "确认"},
        ])

        assert "instructions" in response
        assert response["instructions"][0]["action"] == "confirm_node"

    async def test_confirmer_select_option(self):
        """confirmer 选择选项返回对应 confirm_node"""
        response = await MockLLMProvider(role="confirmer").chat_json([
            {"role": "system", "content": "confirmer agent"},
            {"role": "user", "content": "我选微信支付"},
        ])

        assert "instructions" in response
        assert response["instructions"][0]["action"] == "confirm_node"

    async def test_summarizer_returns_summary(self):
        """summarizer 返回汇总信息"""
        llm = MockLLMProvider(role="summarizer")
        response = await llm.chat_json([
            {"role": "system", "content": "summarizer agent"},
            {"role": "user", "content": "请总结"},
        ])

        assert "summary" in response
        assert "instructions" in response


class TestMockLLMProviderContextInjection:
    """MockLLMProvider 上下文注入测试"""

    async def test_injects_focus_node_id(self):
        """将 focus_node_id 注入响应中"""
        llm = MockLLMProvider()
        response = await llm.chat_json([
            {"role": "system", "content": "confirmer agent"},
            {
                "role": "user",
                "content": '{"context": {"focus_node_id": "feat_user"}}\n\n用户输入: 好的',
            },
        ])

        # confirm_node 的 target_node_id 应该是注入的 focus_node_id
        instructions = response.get("instructions", [])
        if instructions:
            assert instructions[0].get("target_node_id") == "feat_user"


class TestMockLLMProviderSpy:
    """spy_messages 记录测试"""

    async def test_spy_records_all_calls(self):
        """spy 记录所有调用"""
        llm = MockLLMProvider()
        await llm.chat([{"role": "user", "content": "hello"}])
        await llm.chat_json([{"role": "user", "content": "world"}])

        assert len(llm.spy_messages) == 2

    async def test_spy_isolated_per_instance(self):
        """不同实例的 spy 互不干扰"""
        llm1 = MockLLMProvider()
        llm2 = MockLLMProvider()

        await llm1.chat([{"role": "user", "content": "a"}])

        assert len(llm1.spy_messages) == 1
        assert len(llm2.spy_messages) == 0


# ========== LLMResponse 测试 ==========


class TestLLMResponse:
    """LLMResponse 模型测试"""

    def test_create_minimal_response(self):
        """创建最小响应"""
        resp = LLMResponse(content="OK")
        assert resp.content == "OK"
        assert resp.usage == {}
        assert resp.finish_reason == "stop"

    def test_create_full_response(self):
        """创建完整响应"""
        resp = LLMResponse(
            content="Hello",
            usage={"prompt_tokens": 10, "completion_tokens": 5},
            finish_reason="stop",
        )
        assert resp.usage["prompt_tokens"] == 10
