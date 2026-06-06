"""Agent 工作流集成测试

测试 Agent 工作流 + AgentLoop 的完整闭环：
MockLLM → Agent 节点 → LLM 决策 → InstructionExecutor → StateTree + EventStore
"""

import pytest

from stateforge.events.store import InMemoryEventStore
from stateforge.instruction.executor import InstructionExecutor
from stateforge.providers.mock_llm import MockLLMProvider
from stateforge.sandbox.demo_tree import build_demo_tree
from stateforge.state.models import StateNode
from stateforge.state.tree import StateTree
from stateforge.workflow.graph import AgentWorkflow
from stateforge.workflow.loop import AgentLoop, LoopResult
from stateforge.workflow.models import (
    AgentContext,
    AgentDecision,
    AgentStateDict,
    make_initial_state,
)


# ========== Fixtures ==========


@pytest.fixture
def state_tree():
    """创建测试用状态树（根节点已确认）"""
    root = StateNode(
        id="root",
        name="测试项目",
        description="测试项目描述",
        level="L1",
        status="confirmed",
    )
    return StateTree(root)


@pytest.fixture
def event_store():
    """创建内存事件存储"""
    return InMemoryEventStore()


@pytest.fixture
def executor(state_tree, event_store):
    """创建指令执行器"""
    return InstructionExecutor(state_tree, event_store, "test-project")


@pytest.fixture
def mock_llm():
    """创建 Mock LLM 提供者"""
    return MockLLMProvider(role="explorer")


@pytest.fixture
def agent_loop(state_tree, event_store, executor, mock_llm):
    """创建 AgentLoop"""
    return AgentLoop(
        state_tree=state_tree,
        event_store=event_store,
        executor=executor,
        llm=mock_llm,
        project_id="test-project",
    )


# ========== AgentWorkflow 测试 ==========


class TestAgentWorkflow:
    """AgentWorkflow 编排器测试"""

    async def test_workflow_run_explorer(self):
        """运行 explorer 工作流"""
        llm = MockLLMProvider(role="explorer")
        workflow = AgentWorkflow(llm)

        state = make_initial_state(
            project_id="test",
            system_prompt="explorer agent",
            user_input="微信商城项目",
        )

        result = await workflow.run(state)

        assert not result.get("error")
        decision = result.get("decision", {})
        assert "instructions" in decision
        assert len(decision["instructions"]) >= 1

    async def test_workflow_run_confirmer(self):
        """运行 confirmer 工作流"""
        llm = MockLLMProvider(role="confirmer")
        workflow = AgentWorkflow(llm)

        context = AgentContext(
            project_id="test",
            focus_node_id="feat_user",
            focus_node_name="用户系统",
            focus_node_description="用户登录模块",
        )
        state = make_initial_state(
            project_id="test",
            system_prompt="confirmer agent",
            user_input="确认",
            context=context,
        )

        result = await workflow.run(state)

        assert not result.get("error")
        decision = result.get("decision", {})
        assert decision.get("instructions")

    async def test_workflow_run_node_method(self):
        """run_node 指定角色运行"""
        llm = MockLLMProvider(role="explorer")
        workflow = AgentWorkflow(llm)

        state = make_initial_state("test", "explorer agent", "需求拆解")
        result = await workflow.run_node(state, "explorer")

        assert not result.get("error")
        assert len(result["decision"]["instructions"]) >= 1

    async def test_workflow_unknown_role(self):
        """未知角色返回错误"""
        llm = MockLLMProvider()
        workflow = AgentWorkflow(llm)

        state = make_initial_state("test", "unknown", "test")
        result = await workflow.run_node(state, "unknown")

        assert result.get("error")


# ========== AgentLoop 测试 ==========


class TestAgentLoopExplore:
    """AgentLoop explorer 模式测试"""

    async def test_explore_creates_nodes(self, agent_loop, state_tree):
        """explore 创建 State 树节点"""
        result = await agent_loop.explore("微信商城：用户系统+商品管理+支付")

        assert isinstance(result, LoopResult)
        assert len(result.events) >= 1
        assert result.reasoning
        # 节点应该已被添加到树中
        assert state_tree.get_node("feat_user") is not None

    async def test_explore_produces_events(self, agent_loop, event_store):
        """explore 产生事件"""
        await agent_loop.explore("微信商城")

        events = await event_store.replay("test-project")
        assert len(events) >= 1
        assert all(e.event_type == "node_added" for e in events)


class TestAgentLoopChat:
    """AgentLoop chat 方法测试（确认对话流程）"""

    @pytest.fixture
    def populated_loop(self, state_tree, event_store, executor):
        """创建已填充需求树的 AgentLoop"""
        # 先用 explorer 填充树
        root = state_tree.get_node("root")
        root.children = [
            StateNode(
                id="feat_user",
                name="用户系统",
                description="用户登录和认证",
                level="L1",
                children=[
                    StateNode(id="login_phone", name="手机号登录", description="短信验证码登录", level="L2"),
                    StateNode(id="login_wx", name="微信登录", description="微信OAuth登录", level="L2"),
                ],
            ),
            StateNode(
                id="feat_product",
                name="商品管理",
                description="商品CRUD",
                level="L1",
            ),
        ]

        llm = MockLLMProvider(role="confirmer")
        return AgentLoop(
            state_tree=state_tree,
            event_store=event_store,
            executor=executor,
            llm=llm,
            project_id="test-project",
        )

    async def test_chat_confirm_focus_node(self, populated_loop):
        """确认焦点节点"""
        result = await populated_loop.chat("确认")

        assert isinstance(result, LoopResult)
        assert len(result.events) >= 1
        assert result.next_focus is not None
        # feat_user 应该已被确认
        feat_user = populated_loop._tree.get_node("feat_user")
        assert feat_user.status == "confirmed"

    async def test_chat_skip_focus_node(self, populated_loop):
        """跳过焦点节点"""
        result = await populated_loop.chat("跳过")

        # feat_user 应该已被跳过
        feat_user = populated_loop._tree.get_node("feat_user")
        assert feat_user.status == "skipped"

    async def test_chat_select_option(self, populated_loop):
        """选择子节点选项"""
        # 首次确认 feat_user
        await populated_loop.chat("确认")
        # 选择子节点 "微信登录"
        result = await populated_loop.chat("微信登录")

        assert result.next_focus is not None
        login_wx = populated_loop._tree.get_node("login_wx")
        assert login_wx.status == "confirmed"

    async def test_chat_records_events_in_store(self, populated_loop, event_store):
        """chat 操作记录事件到 EventStore"""
        await populated_loop.chat("确认")

        events = await event_store.replay("test-project")
        assert len(events) >= 1
        assert events[0].actor == "agent"

    async def test_chat_all_confirmed_triggers_done(self, populated_loop):
        """全部确认后 done=True"""
        # 确认所有节点
        await populated_loop.chat("确认")  # feat_user
        await populated_loop.chat("确认")  # login_phone
        await populated_loop.chat("确认")  # login_wx
        await populated_loop.chat("确认")  # feat_product

        result = await populated_loop.chat("完成")
        # 所有节点确认完毕
        assert result.done is True


class TestAgentLoopSummarize:
    """AgentLoop summarize 模式测试"""

    async def test_summarize_returns_summary(self, agent_loop):
        """summarize 返回交付物预览"""
        result = await agent_loop.summarize()

        assert result.done is True
        assert result.summary is not None


class TestAgentLoopFullFlow:
    """AgentLoop 完整流程端到端测试"""

    async def test_full_explore_to_confirm_flow(self, state_tree, event_store):
        """从 explore 到逐节点确认的完整流程"""
        # 1. 创建执行器
        executor = InstructionExecutor(state_tree, event_store, "full-test")

        # 2. Explorer 拆解需求
        llm_explore = MockLLMProvider(role="explorer")
        loop = AgentLoop(state_tree, event_store, executor, llm_explore, "full-test")

        # 3. 拆解需求
        result = await loop.explore("微信商城：用户系统+商品管理+支付系统")
        assert len(result.events) >= 2
        assert result.next_focus is not None

        # 4. 切换到 confirmer 继续确认
        llm_confirm = MockLLMProvider(role="confirmer")
        loop2 = AgentLoop(state_tree, event_store, executor, llm_confirm, "full-test")

        # 5. 模拟逐节点确认
        for _ in range(10):
            focus = state_tree.find_next_focus()
            if focus is None:
                break
            await loop2.chat("确认")

        # 6. 验证全部完成
        assert state_tree.find_next_focus() is None

        # 7. 验证事件记录
        events = await event_store.replay("full-test")
        assert len(events) >= 5  # 多个 add + 多个 confirm


# ========== AgentDecision 测试 ==========


class TestAgentDecision:
    """AgentDecision 模型测试"""

    def test_create_decision(self):
        """创建决策"""
        decision = AgentDecision(
            instructions=[
                {"action": "confirm_node", "target_node_id": "feat_user", "params": {}}
            ],
            reasoning="用户确认当前节点",
            next_action="continue",
        )

        assert len(decision.instructions) == 1
        assert decision.reasoning
        assert decision.next_action == "continue"

    def test_empty_instructions(self):
        """空指令列表"""
        decision = AgentDecision(
            instructions=[],
            reasoning="无法识别意图",
            next_action="continue",
        )

        assert decision.instructions == []


# ========== AgentContext 测试 ==========


class TestAgentContext:
    """AgentContext 模型测试"""

    def test_create_context(self):
        """创建上下文"""
        ctx = AgentContext(project_id="test")
        assert ctx.project_id == "test"
        assert ctx.focus_node_id is None
        assert ctx.children_options == []

    def test_create_context_with_focus(self):
        """创建带焦点节点的上下文"""
        ctx = AgentContext(
            project_id="test",
            focus_node_id="feat_user",
            focus_node_name="用户系统",
            focus_node_description="用户登录模块",
            children_options=[
                {"id": "c1", "name": "选项1", "description": "..."}
            ],
        )

        assert ctx.focus_node_id == "feat_user"
        assert len(ctx.children_options) == 1


# ========== LoopResult 测试 ==========


class TestLoopResult:
    """LoopResult 测试"""

    def test_create_result(self):
        """创建结果"""
        result = LoopResult(
            messages=["确认完成"],
            next_focus={"id": "n1", "name": "测试"},
            reasoning="用户确认",
            done=False,
        )

        assert result.done is False
        assert len(result.messages) == 1

    def test_done_result_with_summary(self):
        """完成结果包含 summary"""
        result = LoopResult(
            messages=["全部完成"],
            done=True,
            summary={"title": "项目完成"},
        )

        assert result.done is True
        assert result.summary["title"] == "项目完成"

    def test_repr(self):
        """字符串表示"""
        result = LoopResult(messages=["test"], done=False)
        assert "LoopResult" in repr(result)


# ========== State -> Agent 分离验证 ==========


class TestStateAgentSeparation:
    """验证 State 引擎与 AI Agent 的分离约束"""

    def test_state_module_does_not_import_llm(self):
        """state/ 模块不能导入 langgraph 或 openai"""
        import stateforge.state.models
        import stateforge.state.tree

        # 验证 state/ 模块不包含 langgraph 或 openai 导入
        mods = [stateforge.state.models, stateforge.state.tree]
        for mod in mods:
            source = mod.__file__
            if source:
                with open(source, encoding="utf-8") as f:
                    content = f.read()
                assert "import langgraph" not in content
                assert "import openai" not in content
                assert "from langgraph" not in content
                assert "from openai" not in content

    def test_agent_does_not_directly_mutate_state(self):
        """Agent 节点不直接修改 StateTree"""
        import inspect
        from stateforge.workflow.nodes import explorer_node, confirmer_node, summarizer_node

        # Agent 节点只返回 dict，不操作 StateTree
        for node_func in [explorer_node, confirmer_node, summarizer_node]:
            source = inspect.getsource(node_func)
            # 确保不直接调用 StateTree 的修改方法
            assert ".confirm_node(" not in source
            assert ".skip_node(" not in source
            assert ".add_child(" not in source
            assert ".update_node(" not in source
            assert ".delete_node(" not in source
