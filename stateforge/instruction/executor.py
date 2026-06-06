"""操作指令执行器

Agent 不直接操作 StateTree，而是通过 InstructionExecutor 统一执行指令。
每条指令执行后自动生成 StateEvent 并写入 EventStore，确保事件溯源不可绕过。
"""

from typing import Optional

from stateforge.events.models import StateEvent
from stateforge.events.store import EventStore
from stateforge.instruction.models import Instruction
from stateforge.state.models import StateNode
from stateforge.state.tree import StateTree


# 指令 action -> StateEvent event_type 映射
_ACTION_EVENT_MAP: dict[str, str] = {
    "add_child": "node_added",
    "confirm_node": "node_confirmed",
    "skip_node": "node_skipped",
    "update_node": "node_updated",
    "delete_node": "node_deleted",
    "batch_confirm": "batch_confirmed",
}


class InstructionExecutor:
    """操作指令执行器

    连接 State 树引擎和 Agent 的协议层。负责：
    1. 解析 Instruction，调用 StateTree 对应方法
    2. 自动生成 StateEvent 并写入 EventStore
    3. 校验指令合法性，抛出明确异常

    使用示例:
        executor = InstructionExecutor(state_tree, event_store, "project-1")
        event = await executor.execute(
            Instruction(action="confirm_node", target_node_id="node_1"),
            actor="user:alice"
        )
    """

    def __init__(
        self, state_tree: StateTree, event_store: EventStore, project_id: str
    ):
        """初始化指令执行器

        Args:
            state_tree: 状态树实例
            event_store: 事件存储实例
            project_id: 项目 ID
        """
        self._state_tree = state_tree
        self._event_store = event_store
        self._project_id = project_id

    # ========== 公开接口 ==========

    async def execute(self, instruction: Instruction, actor: str) -> StateEvent:
        """执行单条指令

        Args:
            instruction: 操作指令
            actor: 操作来源标识（如 user:xxx / agent:explorer / system）

        Returns:
            生成的 StateEvent

        Raises:
            ValueError: 指令不合法或目标节点不存在
        """
        action = instruction.action
        target_node_id = instruction.target_node_id

        if action not in _ACTION_EVENT_MAP:
            raise ValueError(f"Unknown action: {action}")

        # 分发到对应的处理方法
        handler = self._get_handler(action)
        payload = handler(target_node_id, instruction.params)

        # 生成事件
        event = StateEvent(
            project_id=self._project_id,
            actor=actor,
            event_type=_ACTION_EVENT_MAP[action],  # type: ignore[arg-type]
            payload=payload,
        )

        # 写入事件存储
        await self._event_store.append(event)

        return event

    async def execute_batch(
        self, instructions: list[Instruction], actor: str
    ) -> list[StateEvent]:
        """批量执行多条指令

        依次执行每条指令，部分失败不影响已成功执行的指令。
        异常在单条指令级别被捕获，记录在事件的 payload.error 中。

        Args:
            instructions: 指令列表
            actor: 操作来源标识

        Returns:
            生成的事件列表
        """
        events: list[StateEvent] = []

        for instruction in instructions:
            try:
                event = await self.execute(instruction, actor)
                events.append(event)
            except ValueError as exc:
                # 生成错误事件，记录失败原因
                error_event = StateEvent(
                    project_id=self._project_id,
                    actor=actor,
                    event_type="node_updated",  # 降级为 update 记录错误
                    payload={
                        "node_id": instruction.target_node_id,
                        "action": instruction.action,
                        "error": str(exc),
                    },
                )
                await self._event_store.append(error_event)
                events.append(error_event)

        return events

    # ========== 指令处理方法 ==========

    def _get_handler(self, action: str):
        """根据 action 获取对应的处理方法"""
        handlers = {
            "add_child": self._handle_add_child,
            "confirm_node": self._handle_confirm_node,
            "skip_node": self._handle_skip_node,
            "update_node": self._handle_update_node,
            "delete_node": self._handle_delete_node,
            "batch_confirm": self._handle_batch_confirm,
        }
        return handlers[action]

    def _handle_add_child(self, target_node_id: str, params: dict) -> dict:
        """处理添加子节点指令

        params.node: 子节点的属性字典，必须包含 id, name, level
        """
        node_data = params.get("node")
        if not node_data:
            raise ValueError("add_child requires 'node' in params")

        child_node = StateNode(**node_data)
        self._state_tree.add_child(target_node_id, child_node)

        return {
            "parent_id": target_node_id,
            "child": node_data,
            "node_id": child_node.id,
        }

    def _handle_confirm_node(self, target_node_id: str, params: dict) -> dict:
        """处理确认节点指令"""
        self._state_tree.confirm_node(target_node_id, source="user")
        return {"node_id": target_node_id}

    def _handle_skip_node(self, target_node_id: str, params: dict) -> dict:
        """处理跳过节点指令"""
        self._state_tree.skip_node(target_node_id)
        return {"node_id": target_node_id}

    def _handle_update_node(self, target_node_id: str, params: dict) -> dict:
        """处理更新节点指令

        params.updates: 要更新的属性字典
        """
        updates = params.get("updates", {})
        if not updates:
            raise ValueError("update_node requires 'updates' in params")

        self._state_tree.update_node(target_node_id, **updates)
        return {"node_id": target_node_id, "updates": updates}

    def _handle_delete_node(self, target_node_id: str, params: dict) -> dict:
        """处理删除节点指令"""
        self._state_tree.delete_node(target_node_id)
        return {"node_id": target_node_id}

    def _handle_batch_confirm(self, target_node_id: str, params: dict) -> dict:
        """处理批量确认指令

        params.node_ids: 要确认的节点 ID 列表
        """
        node_ids: list[str] = params.get("node_ids", [])
        if not node_ids:
            raise ValueError("batch_confirm requires 'node_ids' in params")

        confirmed: list[str] = []
        failed: list[dict] = []

        for nid in node_ids:
            try:
                self._state_tree.confirm_node(nid, source="user")
                confirmed.append(nid)
            except ValueError as exc:
                failed.append({"node_id": nid, "error": str(exc)})

        return {
            "node_ids": confirmed,
            "node_id": target_node_id,
            "failed": failed,
            "total": len(node_ids),
            "confirmed_count": len(confirmed),
        }
