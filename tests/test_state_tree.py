"""StateTree 单元测试

测试状态树的核心功能：
- 节点状态流转
- 深度优先遍历
- 自动确认父节点
- 节点增删改查
"""

import pytest

from stateforge.state import StateNode, StateTree


class TestStateNode:
    """StateNode 模型测试"""

    def test_create_node(self):
        """测试创建节点"""
        node = StateNode(
            id="node_001",
            name="测试节点",
            description="这是一个测试节点",
            level="L1"
        )

        assert node.id == "node_001"
        assert node.name == "测试节点"
        assert node.status == "pending"
        assert node.level == "L1"
        assert node.children == []

    def test_create_node_with_children(self):
        """测试创建带子节点的节点"""
        child = StateNode(id="child_001", name="子节点", description="子节点描述", level="L2")
        parent = StateNode(
            id="parent_001",
            name="父节点",
            description="父节点描述",
            level="L1",
            children=[child]
        )

        assert len(parent.children) == 1
        assert parent.children[0].id == "child_001"


class TestStateTreeTraversal:
    """状态树遍历算法测试"""

    @pytest.fixture
    def sample_tree(self):
        """创建一个示例状态树

        root (L1, pending)
        ├── node1 (L1, pending)
        │   ├── node1_1 (L2, pending)
        │   └── node1_2 (L2, pending)
        └── node2 (L1, confirmed)
            └── node2_1 (L2, pending)
        """
        node2_1 = StateNode(id="node2_1", name="节点2-1", description="", level="L2")
        node2 = StateNode(
            id="node2",
            name="节点2",
            description="",
            level="L1",
            status="confirmed",
            children=[node2_1]
        )

        node1_1 = StateNode(id="node1_1", name="节点1-1", description="", level="L2")
        node1_2 = StateNode(id="node1_2", name="节点1-2", description="", level="L2")
        node1 = StateNode(
            id="node1",
            name="节点1",
            description="",
            level="L1",
            children=[node1_1, node1_2]
        )

        root = StateNode(
            id="root",
            name="根节点",
            description="",
            level="L1",
            children=[node1, node2]
        )

        return StateTree(root)

    def test_find_next_focus_returns_first_pending_l1(self, sample_tree):
        """测试查找下一个焦点节点 - 返回第一个 L1 pending 节点"""
        focus = sample_tree.find_next_focus()

        assert focus is not None
        # 根节点是第一个 L1 pending 节点（深度优先搜索）
        assert focus.id == "root"

    def test_find_next_focus_skips_confirmed(self, sample_tree):
        """测试查找焦点时跳过已确认节点"""
        # node2 已经是 confirmed，应该跳过
        focus = sample_tree.find_next_focus()
        assert focus.id != "node2"

    def test_find_next_focus_returns_l2_when_no_l1(self):
        """测试当没有 L1 pending 时返回 L2 节点"""
        # 创建一个只有 L2 pending 的树
        child = StateNode(id="child", name="子节点", description="", level="L2")
        root = StateNode(
            id="root",
            name="根节点",
            description="",
            level="L1",
            status="confirmed",
            children=[child]
        )
        tree = StateTree(root)

        focus = tree.find_next_focus()
        assert focus is not None
        assert focus.id == "child"
        assert focus.level == "L2"

    def test_find_next_focus_returns_none_when_all_confirmed(self):
        """测试所有节点都确认后返回 None"""
        child = StateNode(id="child", name="子节点", description="", level="L2", status="confirmed")
        root = StateNode(
            id="root",
            name="根节点",
            description="",
            level="L1",
            status="confirmed",
            children=[child]
        )
        tree = StateTree(root)

        focus = tree.find_next_focus()
        assert focus is None

    def test_get_node_by_id(self, sample_tree):
        """测试根据 ID 获取节点"""
        node = sample_tree.get_node("node1_1")

        assert node is not None
        assert node.id == "node1_1"
        assert node.name == "节点1-1"

    def test_get_node_returns_none_for_invalid_id(self, sample_tree):
        """测试获取不存在的节点返回 None"""
        node = sample_tree.get_node("non_existent")
        assert node is None


class TestStateTreeModification:
    """状态树修改操作测试"""

    @pytest.fixture
    def simple_tree(self):
        """创建一个简单的状态树用于测试"""
        child = StateNode(id="child", name="子节点", description="", level="L2")
        root = StateNode(
            id="root",
            name="根节点",
            description="",
            level="L1",
            children=[child]
        )
        return StateTree(root)

    def test_confirm_node(self, simple_tree):
        """测试确认节点"""
        simple_tree.confirm_node("child")

        child = simple_tree.get_node("child")
        assert child.status == "confirmed"

    def test_confirm_nonexistent_node_raises_error(self, simple_tree):
        """测试确认不存在的节点抛出异常"""
        with pytest.raises(ValueError, match="not found"):
            simple_tree.confirm_node("non_existent")

    def test_confirm_already_confirmed_node_raises_error(self, simple_tree):
        """测试重复确认节点抛出异常"""
        simple_tree.confirm_node("child")

        with pytest.raises(ValueError, match="already confirmed"):
            simple_tree.confirm_node("child")

    def test_skip_node(self, simple_tree):
        """测试跳过节点"""
        simple_tree.skip_node("child")

        child = simple_tree.get_node("child")
        assert child.status == "skipped"

    def test_add_child(self, simple_tree):
        """测试添加子节点"""
        new_child = StateNode(id="new_child", name="新子节点", description="", level="L2")
        simple_tree.add_child("root", new_child)

        root = simple_tree.get_node("root")
        assert len(root.children) == 2
        assert any(c.id == "new_child" for c in root.children)

    def test_add_child_to_nonexistent_parent_raises_error(self, simple_tree):
        """测试向不存在的父节点添加子节点抛出异常"""
        new_child = StateNode(id="new_child", name="新子节点", description="", level="L2")

        with pytest.raises(ValueError, match="not found"):
            simple_tree.add_child("non_existent", new_child)

    def test_update_node(self, simple_tree):
        """测试更新节点"""
        simple_tree.update_node("child", name="更新后的名称", description="新描述")

        child = simple_tree.get_node("child")
        assert child.name == "更新后的名称"
        assert child.description == "新描述"

    def test_delete_node(self, simple_tree):
        """测试删除节点"""
        simple_tree.delete_node("child")

        root = simple_tree.get_node("root")
        assert len(root.children) == 0
        assert simple_tree.get_node("child") is None

    def test_delete_root_node_raises_error(self, simple_tree):
        """测试删除根节点抛出异常"""
        with pytest.raises(ValueError, match="Cannot delete root"):
            simple_tree.delete_node("root")


class TestAutoConfirmParent:
    """自动确认父节点功能测试"""

    def test_auto_confirm_when_all_children_confirmed(self):
        """测试所有子节点确认后自动确认父节点"""
        child1 = StateNode(id="child1", name="子节点1", description="", level="L2")
        child2 = StateNode(id="child2", name="子节点2", description="", level="L2")
        parent = StateNode(
            id="parent",
            name="父节点",
            description="",
            level="L1",
            children=[child1, child2]
        )
        tree = StateTree(parent)

        # 确认所有子节点
        tree.confirm_node("child1")
        tree.confirm_node("child2")

        # 父节点应该自动确认
        parent_node = tree.get_node("parent")
        assert parent_node.status == "confirmed"

    def test_auto_confirm_when_all_children_skipped(self):
        """测试所有子节点跳过后自动确认父节点"""
        child1 = StateNode(id="child1", name="子节点1", description="", level="L2")
        child2 = StateNode(id="child2", name="子节点2", description="", level="L2")
        parent = StateNode(
            id="parent",
            name="父节点",
            description="",
            level="L1",
            children=[child1, child2]
        )
        tree = StateTree(parent)

        # 跳过所有子节点
        tree.skip_node("child1")
        tree.skip_node("child2")

        # 父节点应该自动确认
        parent_node = tree.get_node("parent")
        assert parent_node.status == "confirmed"

    def test_no_auto_confirm_when_some_children_pending(self):
        """测试部分子节点待处理时不自动确认父节点"""
        child1 = StateNode(id="child1", name="子节点1", description="", level="L2")
        child2 = StateNode(id="child2", name="子节点2", description="", level="L2")
        parent = StateNode(
            id="parent",
            name="父节点",
            description="",
            level="L1",
            children=[child1, child2]
        )
        tree = StateTree(parent)

        # 只确认一个子节点
        tree.confirm_node("child1")

        # 父节点不应该自动确认
        parent_node = tree.get_node("parent")
        assert parent_node.status == "pending"

    def test_recursive_auto_confirm(self):
        """测试递归自动确认（多层级）"""
        grandchild = StateNode(id="grandchild", name="孙节点", description="", level="L3")
        child = StateNode(
            id="child",
            name="子节点",
            description="",
            level="L2",
            children=[grandchild]
        )
        parent = StateNode(
            id="parent",
            name="父节点",
            description="",
            level="L1",
            children=[child]
        )
        tree = StateTree(parent)

        # 确认孙节点
        tree.confirm_node("grandchild")

        # 子节点和父节点都应该自动确认
        child_node = tree.get_node("child")
        parent_node = tree.get_node("parent")
        assert child_node.status == "confirmed"
        assert parent_node.status == "confirmed"
