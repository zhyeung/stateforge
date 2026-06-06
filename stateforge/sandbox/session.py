"""会话管理器

每个 WebSocket 连接对应一个 ProjectSession 实例。
管理 State 树、EventStore、Executor 和 IntentClassifier 的生命周期。
"""

from stateforge.events.store import InMemoryEventStore
from stateforge.instruction.models import Instruction
from stateforge.instruction.executor import InstructionExecutor
from stateforge.intent.classifier import IntentClassifier
from stateforge.sandbox.demo_tree import build_demo_tree
from stateforge.sandbox.protocols import ClientMessage, ServerMessage
from stateforge.state.tree import StateTree


# 客户端 action -> Instruction action 映射
_CLIENT_ACTION_MAP = {
    "confirm": "confirm_node",
    "skip": "skip_node",
}


def _node_to_dict(node) -> dict:
    """将 StateNode 转为前端可消费的字典"""
    return {
        "id": node.id,
        "name": node.name,
        "description": node.description,
        "level": node.level,
        "status": node.status,
    }


class ProjectSession:
    """单个 WebSocket 连接的会话

    持有独立的 State 树、事件存储、指令执行器和意图分类器实例。
    不同连接之间完全隔离。
    """

    def __init__(self, project_id: str):
        self.project_id = project_id
        self.tree = StateTree(build_demo_tree())
        self.event_store = InMemoryEventStore()
        self.executor = InstructionExecutor(self.tree, self.event_store, project_id)
        self.classifier = IntentClassifier()

    async def process_message(self, msg: ClientMessage) -> list[ServerMessage]:
        """处理一条客户端消息，返回多条服务器消息

        Args:
            msg: 客户端消息

        Returns:
            服务器响应消息列表
        """
        if msg.type == "action":
            return await self._handle_action(msg)
        elif msg.type == "message":
            return await self._handle_text(msg)
        else:
            return [ServerMessage.error(f"未知消息类型: {msg.type}")]

    async def push_next_focus(self) -> list[ServerMessage]:
        """查找并推送下一个聚焦节点

        Returns:
            如果找到 pending 节点则返回 card，否则返回 all_confirmed status
        """
        focus = self.tree.find_next_focus()
        if focus is None:
            return [self._build_all_confirmed()]

        # 构建子节点列表（用于前端展示选项）
        children_data = [_node_to_dict(c) for c in focus.children]

        # 检查是否还有后续节点
        next_after = self._peek_after(focus.id)
        has_next = next_after is not None

        return [
            ServerMessage.card(
                node_data=_node_to_dict(focus),
                children=children_data,
                has_next=has_next,
            )
        ]

    # ========== 内部方法 ==========

    async def _handle_action(self, msg: ClientMessage) -> list[ServerMessage]:
        """处理 action 类型消息"""
        action = msg.payload.get("action", "")
        node_id = msg.payload.get("node_id", "")

        if not node_id:
            return [ServerMessage.error("缺少 node_id 参数")]

        inst_action = _CLIENT_ACTION_MAP.get(action)
        if inst_action is None:
            return [ServerMessage.error(f"不支持的操作: {action}")]

        try:
            instruction = Instruction(action=inst_action, target_node_id=node_id)
            await self.executor.execute(instruction, actor="user")
        except ValueError as exc:
            return [ServerMessage.error(f"操作失败: {exc}")]

        # 操作成功后推进到下一个聚焦节点
        return await self.push_next_focus()

    async def _handle_text(self, msg: ClientMessage) -> list[ServerMessage]:
        """处理 message 类型消息（文本输入）"""
        text = msg.payload.get("text", "").strip()
        if not text:
            return [ServerMessage.text("请输入内容。")]

        # 获取当前聚焦节点
        focus_node = self.tree.find_next_focus()

        # 意图分类
        intent_result = self.classifier.classify(text, focus_node=focus_node)

        intent = intent_result.intent
        confidence = intent_result.confidence
        metadata = intent_result.metadata

        if intent == "vague":
            return [ServerMessage.text("不太确定您的意思，请点击「确认」或「跳过」按钮。")]

        if intent == "confirm":
            if focus_node is None:
                return [ServerMessage.text("当前没有需要确认的节点。")]
            instruction = Instruction(
                action="confirm_node", target_node_id=focus_node.id
            )
            await self.executor.execute(instruction, actor="user")
            return await self.push_next_focus()

        if intent == "skip":
            if focus_node is None:
                return [ServerMessage.text("当前没有需要跳过的节点。")]
            instruction = Instruction(
                action="skip_node", target_node_id=focus_node.id
            )
            await self.executor.execute(instruction, actor="user")
            return await self.push_next_focus()

        if intent == "select_option":
            matched_option = metadata.get("matched_option")
            if matched_option and focus_node:
                # 通过名称匹配找到子节点 ID
                child_id = self._find_child_id_by_name(focus_node, matched_option)
                if child_id:
                    instruction = Instruction(
                        action="confirm_node", target_node_id=child_id
                    )
                    await self.executor.execute(instruction, actor="user")
                    return await self.push_next_focus()
            return [ServerMessage.text(f"匹配到选项「{matched_option}」，但未找到对应节点。")]

        if intent == "modify":
            return [
                ServerMessage.text("收到修改需求。当前版本暂不支持修改操作，请先确认或跳过当前节点。")
            ]

        if intent == "new_feature":
            return [
                ServerMessage.text("收到新增功能需求。当前版本暂不支持添加节点，请先完成现有节点的确认。")
            ]

        if intent == "dispute":
            return [
                ServerMessage.text("明白了，您对当前节点有疑问。请具体说明需要调整的内容。")
            ]

        if intent == "query_status":
            return [ServerMessage.text(f"意图识别为查询状态（置信度 {confidence:.0%}）。")]

        if intent == "provide_material":
            return [
                ServerMessage.text("收到材料信息。当前版本暂不支持材料处理，请先确认节点。")
            ]

        # 兜底
        return [ServerMessage.text(f"收到（意图: {intent}）。")]

    def _peek_after(self, node_id: str):
        """探测确认/跳过某个节点后是否还有下一个聚焦节点

        通过临时模拟操作来判断，避免副作用污染真实状态。
        """
        # 复制一份临时树来探测（避免副作用）
        import copy
        temp_tree = copy.deepcopy(self.tree)

        # 在临时树上模拟确认
        try:
            temp_tree.confirm_node(node_id, source="temp")
        except ValueError:
            try:
                temp_tree.skip_node(node_id)
            except ValueError:
                return None

        return temp_tree.find_next_focus()

    def _find_child_id_by_name(self, parent, name: str):
        """根据子节点名称查找子节点 ID"""
        for child in parent.children:
            if child.name == name:
                return child.id
        return None

    def _build_all_confirmed(self) -> ServerMessage:
        """构建全部确认完毕的消息"""
        return ServerMessage.status(
            status="all_confirmed",
            text="🎉 所有项目确认完毕！",
        )
