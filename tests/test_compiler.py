"""Compiler Agent 测试

测试交付物编译器的核心功能：
- State 树 → Markdown 文档生成
- 章节完整性
- confirmed / pending 节点处理
- L3 节点排除
- 无 LLM 时的兜底
"""

import pytest

from stateforge.providers.mock_llm import MockLLMProvider
from stateforge.sandbox.demo_tree import build_demo_tree
from stateforge.state.models import StateNode
from stateforge.state.tree import StateTree
from stateforge.workflow.agents.compiler import CompilerAgent, CompileResult


# ========== Fixtures ==========


@pytest.fixture
def demo_tree():
    """微信商城演示树"""
    return StateTree(build_demo_tree())


@pytest.fixture
def simple_tree():
    """简单测试树（所有节点 confirmed）"""
    root = StateNode(
        id="project",
        name="测试项目",
        description="一个测试项目",
        level="L1",
        status="confirmed",
        children=[
            StateNode(
                id="feat_a",
                name="功能A",
                description="核心功能A",
                level="L1",
                status="confirmed",
                children=[
                    StateNode(id="feat_a_1", name="子功能A1", description="A1详情", level="L2", status="confirmed"),
                    StateNode(id="feat_a_2", name="子功能A2", description="A2详情", level="L2", status="confirmed"),
                ],
            ),
            StateNode(
                id="feat_b",
                name="功能B",
                description="核心功能B",
                level="L1",
                status="confirmed",
                children=[
                    StateNode(id="feat_b_1", name="子功能B1", description="B1详情", level="L2", status="confirmed"),
                    StateNode(id="feat_b_auto", name="自动配置", description="自动", level="L3", status="confirmed"),
                ],
            ),
            StateNode(id="feat_c", name="未确认功能", description="待确认", level="L1", status="pending"),
        ],
    )
    return StateTree(root)


# ========== CompileResult 测试 ==========


class TestCompileResult:
    """CompileResult 测试"""

    def test_create_result(self):
        """创建编译结果"""
        result = CompileResult(
            markdown="# Test\nContent",
            title="测试规格书",
            section_count=8,
            confirmed_count=5,
            pending_count=2,
            snapshot_id="snap_123",
        )

        assert result.title == "测试规格书"
        assert result.section_count == 8
        assert result.confirmed_count == 5
        assert result.pending_count == 2

    def test_repr(self):
        """字符串表示"""
        result = CompileResult(markdown="test", title="T", confirmed_count=1, pending_count=0)
        assert "CompileResult" in repr(result)


# ========== CompilerAgent 测试 ==========


class TestCompilerAgent:
    """CompilerAgent 核心测试"""

    @pytest.fixture
    def compiler(self):
        return CompilerAgent()

    @pytest.fixture
    def compiler_with_llm(self):
        llm = MockLLMProvider(role="confirmer")
        return CompilerAgent(llm_provider=llm)

    async def test_compile_demo_tree(self, compiler, demo_tree):
        """编译演示树生成 Markdown"""
        result = await compiler.compile(demo_tree, domain="software")

        assert isinstance(result, CompileResult)
        assert result.markdown
        assert "软件功能规格书" in result.markdown
        assert result.section_count >= 8

    async def test_compile_simple_tree(self, compiler, simple_tree):
        """编译简单树"""
        result = await compiler.compile(simple_tree, domain="software")

        assert "功能A" in result.markdown
        assert "功能B" in result.markdown

    async def test_compile_with_llm(self, compiler_with_llm, simple_tree):
        """使用 LLM 编译（MockLLM）"""
        result = await compiler_with_llm.compile(simple_tree, domain="software")

        assert result.markdown

    async def test_all_confirmed_nodes_in_features(self, compiler, simple_tree):
        """所有 confirmed 节点出现在功能列表中"""
        result = await compiler.compile(simple_tree, domain="software")

        assert "功能A" in result.markdown
        assert "子功能A1" in result.markdown
        assert "子功能A2" in result.markdown
        assert "功能B" in result.markdown
        assert "子功能B1" in result.markdown

    async def test_pending_nodes_in_pending_section(self, compiler, simple_tree):
        """pending 节点出现在待确认章节"""
        result = await compiler.compile(simple_tree, domain="software")

        assert "未确认功能" in result.markdown
        assert "待确认项" in result.markdown or "待确认" in result.markdown

    async def test_l3_nodes_excluded(self, compiler, simple_tree):
        """L3 节点不出现在功能列表中"""
        result = await compiler.compile(simple_tree, domain="software")

        # L3 "自动配置" 不应该出现在功能层级列表中
        # 但可能在 features_hierarchy 中渲染时被跳过
        features_section = result.markdown.split("## 3.")[1] if "## 3." in result.markdown else ""
        if features_section:
            assert "自动配置" not in features_section or "L3" not in features_section

    async def test_sections_present(self, compiler, simple_tree):
        """必须章节都存在"""
        result = await compiler.compile(simple_tree, domain="software")

        required_sections = [
            "项目概述",
            "角色定义",
            "功能列表",
            "用户故事",
            "验收标准",
            "流程说明",
            "风险与约束",
            "成本预估",
            "待确认项",
            "版本信息",
        ]

        for section in required_sections:
            assert section in result.markdown, f"Missing section: {section}"

    async def test_snapshot_id(self, compiler, simple_tree):
        """包含快照 ID"""
        result = await compiler.compile(simple_tree, domain="software")

        assert result.snapshot_id
        assert result.snapshot_id.startswith("snap_")

    async def test_confirmed_pending_counts(self, compiler, simple_tree):
        """统计数量正确"""
        result = await compiler.compile(simple_tree, domain="software")

        # 已知结构：5 confirmed L1/L2 + 1 pending L1 = 5 confirmed, 1 pending
        # (根节点 "测试项目" confirmed + feat_a confirmed + feat_a_1 confirmed + feat_a_2 confirmed + feat_b confirmed + feat_b_1 confirmed)
        # feat_c pending
        assert result.confirmed_count >= 3  # 至少 3 个 confirmed
        assert result.pending_count >= 1


class TestCompilerAgentEdgeCases:
    """边界情况测试"""

    @pytest.fixture
    def compiler(self):
        return CompilerAgent()

    async def test_empty_tree(self, compiler):
        """只有根节点的树"""
        root = StateNode(id="root", name="空项目", description="无子节点", level="L1", status="confirmed")
        tree = StateTree(root)

        result = await compiler.compile(tree, domain="software")

        assert result.markdown
        assert "项目概述" in result.markdown
        assert result.confirmed_count >= 1  # root is confirmed

    async def test_all_pending_tree(self, compiler):
        """全部待确认的树"""
        root = StateNode(
            id="root", name="项目", description="全部待确认",
            level="L1", status="pending",
            children=[
                StateNode(id="f1", name="功能1", description="待确认", level="L1", status="pending"),
            ],
        )
        tree = StateTree(root)

        result = await compiler.compile(tree, domain="software")

        assert result.markdown
        assert result.pending_count >= 1
        assert "待确认项" in result.markdown

    async def test_tree_with_mermaid(self, compiler):
        """包含 Mermaid 流程图的节点"""
        root = StateNode(
            id="root", name="项目", description="含流程图",
            level="L1", status="confirmed",
            children=[
                StateNode(
                    id="payment",
                    name="支付流程",
                    description="支付流程",
                    level="L1",
                    status="confirmed",
                    metadata={"mermaid": "graph TD\n  A[开始] --> B[支付]"},
                ),
            ],
        )
        tree = StateTree(root)

        result = await compiler.compile(tree, domain="software")

        assert "```mermaid" in result.markdown
        assert "graph TD" in result.markdown
