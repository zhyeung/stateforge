"""StateForge State 模块 - 状态树引擎实现"""

from typing import Optional

from .models import StateNode


class StateTree:
    """状态树引擎

    提供状态树的遍历、修改和状态传播功能。
    所有操作都是确定性的，不涉及任何 AI 推理。

    Attributes:
        root: 状态树的根节点
    """

    def __init__(self, root: StateNode):
        """初始化状态树

        Args:
            root: 状态树的根节点
        """
        self.root = root

    def get_node(self, node_id: str) -> Optional[StateNode]:
        """根据 ID 获取节点

        Args:
            node_id: 节点唯一标识符

        Returns:
            找到的节点，未找到返回 None
        """
        return self._find_node_by_id(self.root, node_id)

    def _find_node_by_id(self, node: StateNode, node_id: str) -> Optional[StateNode]:
        """递归查找节点（深度优先搜索）

        Args:
            node: 当前搜索的节点
            node_id: 目标节点 ID

        Returns:
            找到的节点，未找到返回 None
        """
        if node.id == node_id:
            return node

        for child in node.children:
            result = self._find_node_by_id(child, node_id)
            if result is not None:
                return result

        return None

    def find_next_focus(self) -> Optional[StateNode]:
        """查找下一个需要关注的节点

        使用深度优先搜索，找到第一个 status=pending 且 level=L1/L2 的节点。

        Returns:
            下一个焦点节点，如果没有待处理节点则返回 None
        """
        return self._dfs_find_pending(self.root)

    def _dfs_find_pending(self, node: StateNode) -> Optional[StateNode]:
        """深度优先搜索待处理节点

        Args:
            node: 当前搜索的节点

        Returns:
            找到的第一个 pending 节点，未找到返回 None
        """
        # 检查当前节点是否符合条件
        if node.status == "pending" and node.level in ["L1", "L2"]:
            return node

        # 递归搜索子节点
        for child in node.children:
            result = self._dfs_find_pending(child)
            if result is not None:
                return result

        return None

    def confirm_node(self, node_id: str, source: str = "user") -> None:
        """确认节点

        Args:
            node_id: 要确认的节点 ID
            source: 确认来源 (user/agent/system)

        Raises:
            ValueError: 节点不存在或状态不允许确认
        """
        node = self.get_node(node_id)
        if node is None:
            raise ValueError(f"Node {node_id} not found")

        if node.status in ["confirmed", "skipped"]:
            raise ValueError(f"Node {node_id} is already {node.status}")

        node.status = "confirmed"

        # 尝试自动确认父节点
        self.auto_confirm_parent(node_id)

    def skip_node(self, node_id: str) -> None:
        """跳过节点

        Args:
            node_id: 要跳过的节点 ID

        Raises:
            ValueError: 节点不存在或状态不允许跳过
        """
        node = self.get_node(node_id)
        if node is None:
            raise ValueError(f"Node {node_id} not found")

        if node.status in ["confirmed", "skipped"]:
            raise ValueError(f"Node {node_id} is already {node.status}")

        node.status = "skipped"

        # 尝试自动确认父节点
        self.auto_confirm_parent(node_id)

    def add_child(self, parent_id: str, node: StateNode) -> None:
        """添加子节点

        Args:
            parent_id: 父节点 ID
            node: 要添加的子节点

        Raises:
            ValueError: 父节点不存在
        """
        parent = self.get_node(parent_id)
        if parent is None:
            raise ValueError(f"Parent node {parent_id} not found")

        # 检查 ID 是否重复
        if self.get_node(node.id) is not None:
            raise ValueError(f"Node with id {node.id} already exists")

        parent.children.append(node)

    def update_node(self, node_id: str, **kwargs) -> None:
        """更新节点属性

        Args:
            node_id: 要更新的节点 ID
            **kwargs: 要更新的属性和值

        Raises:
            ValueError: 节点不存在
        """
        node = self.get_node(node_id)
        if node is None:
            raise ValueError(f"Node {node_id} not found")

        for key, value in kwargs.items():
            if hasattr(node, key):
                setattr(node, key, value)
            else:
                raise AttributeError(f"Node has no attribute '{key}'")

    def delete_node(self, node_id: str) -> None:
        """删除节点

        Args:
            node_id: 要删除的节点 ID

        Raises:
            ValueError: 节点不存在或是根节点
        """
        if node_id == self.root.id:
            raise ValueError("Cannot delete root node")

        parent = self._find_parent(self.root, node_id)
        if parent is None:
            raise ValueError(f"Node {node_id} not found")

        # 从父节点的 children 列表中移除
        parent.children = [child for child in parent.children if child.id != node_id]

    def _find_parent(self, node: StateNode, child_id: str) -> Optional[StateNode]:
        """查找节点的父节点

        Args:
            node: 当前搜索的节点
            child_id: 子节点 ID

        Returns:
            父节点，未找到返回 None
        """
        for child in node.children:
            if child.id == child_id:
                return node

            result = self._find_parent(child, child_id)
            if result is not None:
                return result

        return None

    def auto_confirm_parent(self, node_id: str) -> None:
        """自动确认父节点

        当所有子节点都 confirmed 或 skipped 时，自动将父节点标记为 confirmed。

        Args:
            node_id: 触发检查的节点 ID（通常是刚被确认或跳过的节点）
        """
        parent = self._find_parent(self.root, node_id)
        if parent is None:
            return  # 已经是根节点或节点不存在

        # 检查所有子节点是否都已确认或跳过
        all_done = all(
            child.status in ["confirmed", "skipped"]
            for child in parent.children
        )

        if all_done and parent.status == "pending":
            parent.status = "confirmed"
            # 递归向上检查
            self.auto_confirm_parent(parent.id)
