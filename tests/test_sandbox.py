"""沙箱 WebSocket 后端测试"""

import pytest

from stateforge.sandbox.protocols import ClientMessage, ServerMessage
from stateforge.sandbox.demo_tree import build_demo_tree
from stateforge.sandbox.session import ProjectSession
from stateforge.state.tree import StateTree


# ========== Fixtures ==========


@pytest.fixture
def session():
    """创建测试会话"""
    return ProjectSession("test-sandbox")


@pytest.fixture
def demo_tree():
    """构建演示树"""
    return StateTree(build_demo_tree())


# ========== 消息协议测试 ==========


class TestProtocols:
    """WebSocket 消息协议模型测试"""

    def test_server_message_card(self):
        """构建 card 消息"""
        msg = ServerMessage.card(
            node_data={"id": "n1", "name": "测试"},
            children=[{"id": "c1", "name": "子节点"}],
            has_next=True,
        )
        assert msg.type == "card"
        assert msg.payload["node"]["id"] == "n1"
        assert len(msg.payload["children"]) == 1
        assert msg.payload["has_next"] is True

    def test_server_message_text(self):
        """构建 text 消息"""
        msg = ServerMessage.text("你好")
        assert msg.type == "message"
        assert msg.payload["text"] == "你好"

    def test_server_message_status(self):
        """构建 status 消息"""
        msg = ServerMessage.status("all_confirmed", "完成了")
        assert msg.type == "status"
        assert msg.payload["status"] == "all_confirmed"

    def test_server_message_error(self):
        """构建 error 消息"""
        msg = ServerMessage.error("出错了")
        assert msg.type == "error"
        assert "出错了" in msg.payload["text"]

    def test_client_message_action(self):
        """解析 action 消息"""
        data = {"type": "action", "payload": {"action": "confirm", "node_id": "x"}}
        msg = ClientMessage(**data)
        assert msg.type == "action"
        assert msg.payload["action"] == "confirm"

    def test_client_message_text(self):
        """解析 text 消息"""
        data = {"type": "message", "payload": {"text": "我选微信支付"}}
        msg = ClientMessage(**data)
        assert msg.type == "message"
        assert msg.payload["text"] == "我选微信支付"


# ========== 演示树测试 ==========


class TestDemoTree:
    """演示 State 树结构测试"""

    def test_root_is_confirmed(self, demo_tree):
        """根节点已确认，不会出现在确认流程中"""
        root = demo_tree.get_node("mall_root")
        assert root.status == "confirmed"

    def test_first_focus_is_user_system(self, demo_tree):
        """第一个聚焦节点是用户系统"""
        focus = demo_tree.find_next_focus()
        assert focus is not None
        assert focus.id == "feat_user"
        assert focus.name == "用户系统"

    def test_l3_nodes_exist_in_tree(self, demo_tree):
        """L3 节点在树中存在（但不应该被 find_next_focus 返回）"""
        category = demo_tree.get_node("category_filter")
        assert category is not None
        assert category.level == "L3"

        button = demo_tree.get_node("button_style")
        assert button is not None
        assert button.level == "L3"

    def test_l3_nodes_not_in_focus_flow(self, demo_tree):
        """遍历整个确认流程，L3 节点永远不会出现"""
        seen_ids = set()
        while True:
            focus = demo_tree.find_next_focus()
            if focus is None:
                break
            seen_ids.add(focus.id)
            # 模拟确认
            demo_tree.confirm_node(focus.id, source="test")

        assert "category_filter" not in seen_ids
        assert "button_style" not in seen_ids

    def test_all_l1_l2_nodes_will_appear(self, demo_tree):
        """所有 L1/L2 pending 节点最终都会出现"""
        expected_ids = {
            "feat_user",
            "login_phone",
            "login_wx",
            "feat_product",
            "product_list",
            "product_detail",
            "feat_payment",
            "payment_wx",
            "refund",
        }
        seen_ids = set()
        while True:
            focus = demo_tree.find_next_focus()
            if focus is None:
                break
            seen_ids.add(focus.id)
            demo_tree.confirm_node(focus.id, source="test")

        assert seen_ids == expected_ids


# ========== 会话初始化测试 ==========


class TestSessionInit:
    """ProjectSession 初始化测试"""

    def test_session_creates_tree(self, session):
        """会话创建后拥有独立的 State 树"""
        assert session.tree is not None
        root = session.tree.get_node("mall_root")
        assert root is not None
        assert root.name == "微信商城"

    def test_session_creates_event_store(self, session):
        """会话创建后拥有独立的事件存储"""
        assert session.event_store is not None

    def test_session_creates_executor(self, session):
        """会话创建后拥有指令执行器"""
        assert session.executor is not None

    def test_session_creates_classifier(self, session):
        """会话创建后拥有意图分类器"""
        assert session.classifier is not None


# ========== push_next_focus 测试 ==========


class TestPushNextFocus:
    """推送聚焦节点测试"""

    async def test_first_focus_is_feat_user_card(self, session):
        """连接后第一条消息是 feat_user 的 card"""
        messages = await session.push_next_focus()
        assert len(messages) == 1
        msg = messages[0]
        assert msg.type == "card"
        assert msg.payload["node"]["id"] == "feat_user"
        assert msg.payload["node"]["name"] == "用户系统"
        assert msg.payload["has_next"] is True

    async def test_card_includes_children(self, session):
        """card 消息包含子节点列表"""
        messages = await session.push_next_focus()
        children = messages[0].payload["children"]
        assert len(children) == 2
        child_ids = {c["id"] for c in children}
        assert child_ids == {"login_phone", "login_wx"}

    async def test_card_has_status_pending(self, session):
        """card 中的节点状态为 pending 或 in_progress"""
        messages = await session.push_next_focus()
        node_status = messages[0].payload["node"]["status"]
        assert node_status == "pending"

    async def test_all_confirmed_when_done(self, session):
        """所有节点确认后返回 all_confirmed"""
        # 确认所有 L1/L2 节点
        while True:
            focus = session.tree.find_next_focus()
            if focus is None:
                break
            session.tree.confirm_node(focus.id, source="test")

        messages = await session.push_next_focus()
        assert len(messages) == 1
        assert messages[0].type == "status"
        assert messages[0].payload["status"] == "all_confirmed"


# ========== process_message - action 类型测试 ==========


class TestProcessActionConfirm:
    """process_message 处理 confirm action"""

    async def test_confirm_first_node(self, session):
        """确认第一个节点后推进到下一个"""
        msg = ClientMessage(
            type="action", payload={"action": "confirm", "node_id": "feat_user"}
        )
        responses = await session.process_message(msg)

        assert len(responses) >= 1
        # 自动推进到下一个聚焦节点：login_phone（L2，feat_user 的子节点）
        card_msg = responses[0]
        assert card_msg.type == "card"
        # feat_user 确认后，DFS 会先进入其 L2 子节点
        assert card_msg.payload["node"]["id"] in ["login_phone", "login_wx"]

    async def test_confirm_child_triggers_auto_confirm_parent(self, session):
        """确认所有子节点后自动确认父节点"""
        # 先确认手机号登录
        await session.process_message(
            ClientMessage(
                type="action", payload={"action": "confirm", "node_id": "feat_user"}
            )
        )
        # 确认 login_phone
        await session.process_message(
            ClientMessage(
                type="action", payload={"action": "confirm", "node_id": "login_phone"}
            )
        )
        # 确认 login_wx — 此时 feat_user 应已被自动确认
        await session.process_message(
            ClientMessage(
                type="action", payload={"action": "confirm", "node_id": "login_wx"}
            )
        )

        # feat_user 应已通过 auto_confirm_parent 标记为 confirmed
        feat_user = session.tree.get_node("feat_user")
        assert feat_user.status == "confirmed"

    async def test_confirm_missing_node_id(self, session):
        """缺少 node_id 返回错误"""
        msg = ClientMessage(type="action", payload={"action": "confirm"})
        responses = await session.process_message(msg)
        assert responses[0].type == "error"

    async def test_confirm_unknown_action(self, session):
        """不支持的操作返回错误"""
        msg = ClientMessage(
            type="action", payload={"action": "delete", "node_id": "x"}
        )
        responses = await session.process_message(msg)
        assert responses[0].type == "error"

    async def test_confirm_nonexistent_node(self, session):
        """确认不存在的节点返回错误"""
        msg = ClientMessage(
            type="action", payload={"action": "confirm", "node_id": "ghost"}
        )
        responses = await session.process_message(msg)
        assert responses[0].type == "error"


class TestProcessActionSkip:
    """process_message 处理 skip action"""

    async def test_skip_node(self, session):
        """跳过节点后推进"""
        msg = ClientMessage(
            type="action", payload={"action": "skip", "node_id": "feat_user"}
        )
        responses = await session.process_message(msg)

        # 跳过 feat_user 后，下一个聚焦节点是什么？
        # feat_user 被跳过后，auto_confirm_parent 检查 root，root 还有 other pending children
        # DFS 会找到下一个 pending L1/L2 节点
        # feat_user 的 children (L2) 仍然是 pending，但 feat_user 被 skipped
        # 等等... feat_user 被 skip 后，其子节点 login_phone/login_wx 仍然 pending
        # DFS 从 root 开始：root confirmed → children: feat_user(skipped), feat_product(pending)
        # feat_user skipped 不是 pending，所以继续 → login_phone(pending, L2) → found!
        assert len(responses) >= 1
        assert responses[0].type == "card"

    async def test_skip_last_node_triggers_all_confirmed(self, session):
        """跳过最后一个节点触发全部完成"""
        # 确认所有 L1/L2 节点，除了最后一个
        all_ids = [
            "feat_user", "login_phone", "login_wx",
            "feat_product", "product_list", "product_detail",
            "feat_payment", "payment_wx", "refund",
        ]
        for nid in all_ids[:-1]:
            await session.process_message(
                ClientMessage(
                    type="action", payload={"action": "confirm", "node_id": nid}
                )
            )
        # 跳过最后一个
        responses = await session.process_message(
            ClientMessage(
                type="action", payload={"action": "skip", "node_id": all_ids[-1]}
            )
        )
        # 应该返回 all_confirmed
        last_msg = responses[-1]
        assert last_msg.type == "status"
        assert last_msg.payload["status"] == "all_confirmed"


# ========== process_message - message 类型测试 ==========


class TestProcessMessageText:
    """process_message 处理文本消息"""

    async def test_vague_text_returns_guidance(self, session):
        """无法识别的文本返回引导消息"""
        msg = ClientMessage(type="message", payload={"text": "今天天气不错"})
        responses = await session.process_message(msg)
        assert len(responses) == 1
        assert responses[0].type == "message"
        assert "不太确定" in responses[0].payload["text"]

    async def test_confirm_text_triggers_confirm(self, session):
        """输入确认类文本等同于点击确认"""
        msg = ClientMessage(type="message", payload={"text": "好的，确认"})
        responses = await session.process_message(msg)

        # 应该推进到下一个节点
        assert responses[0].type == "card"
        # feat_user 应该已被确认
        feat_user = session.tree.get_node("feat_user")
        assert feat_user.status == "confirmed"

    async def test_skip_text_triggers_skip(self, session):
        """输入跳过类文本等同于点击跳过"""
        msg = ClientMessage(type="message", payload={"text": "跳过"})
        responses = await session.process_message(msg)

        # feat_user 应该已被跳过
        feat_user = session.tree.get_node("feat_user")
        assert feat_user.status == "skipped"

    async def test_select_option_text_selects_child(self, session):
        """输入选项名称会选中对应子节点

        初始聚焦节点是 feat_user（有 login_phone 和 login_wx 两个子节点），
        输入子节点名称应自动匹配并确认。
        """
        # 初始 focus 是 feat_user，直接输入子节点名称
        msg = ClientMessage(type="message", payload={"text": "微信授权登录"})
        responses = await session.process_message(msg)

        assert responses[0].type == "card"
        # login_wx 应该已被确认
        login_wx = session.tree.get_node("login_wx")
        assert login_wx.status == "confirmed"

    async def test_modify_text_returns_info(self, session):
        """修改意图返回提示信息"""
        msg = ClientMessage(type="message", payload={"text": "修改一下"})
        responses = await session.process_message(msg)
        assert responses[0].type == "message"
        assert "修改" in responses[0].payload["text"]

    async def test_new_feature_text_returns_info(self, session):
        """新增功能意图返回提示"""
        msg = ClientMessage(type="message", payload={"text": "新增一个功能"})
        responses = await session.process_message(msg)
        assert "新增" in responses[0].payload["text"] or "添加" in responses[0].payload["text"]

    async def test_dispute_text_returns_info(self, session):
        """争议意图返回提示"""
        msg = ClientMessage(type="message", payload={"text": "为什么"})
        responses = await session.process_message(msg)
        assert "疑问" in responses[0].payload["text"] or "调整" in responses[0].payload["text"]

    async def test_query_status_text(self, session):
        """查询状态意图"""
        msg = ClientMessage(type="message", payload={"text": "确认了多少"})
        responses = await session.process_message(msg)
        assert responses[0].type == "message"

    async def test_empty_text(self, session):
        """空文本返回提示"""
        msg = ClientMessage(type="message", payload={"text": ""})
        responses = await session.process_message(msg)
        assert len(responses) == 1
        assert "请输入" in responses[0].payload["text"]


# ========== 完整流程测试 ==========


class TestFullFlow:
    """端到端完整确认流程测试"""

    async def test_full_confirm_flow(self, session):
        """从第一个节点确认到全部完成"""

        async def confirm_current():
            focus = session.tree.find_next_focus()
            if focus is None:
                return
            msg = ClientMessage(
                type="action",
                payload={"action": "confirm", "node_id": focus.id},
            )
            await session.process_message(msg)

        # 确认所有可见节点
        for _ in range(20):  # 最多 20 轮，防止死循环
            focus = session.tree.find_next_focus()
            if focus is None:
                break
            await confirm_current()

        # 最终应该是 all_confirmed
        messages = await session.push_next_focus()
        assert messages[0].type == "status"
        assert messages[0].payload["status"] == "all_confirmed"

    async def test_mixed_confirm_and_skip_flow(self, session):
        """混合确认和跳过的流程"""
        # 确认 feat_user
        await session.process_message(
            ClientMessage(
                type="action", payload={"action": "confirm", "node_id": "feat_user"}
            )
        )
        # 确认 login_phone
        await session.process_message(
            ClientMessage(
                type="action", payload={"action": "confirm", "node_id": "login_phone"}
            )
        )
        # 跳过 login_wx
        await session.process_message(
            ClientMessage(
                type="action", payload={"action": "skip", "node_id": "login_wx"}
            )
        )
        # 此时 feat_user 应被自动确认
        feat_user = session.tree.get_node("feat_user")
        assert feat_user.status == "confirmed"

        # 继续确认其余
        remaining = [
            "feat_product", "product_list", "product_detail",
            "feat_payment", "payment_wx", "refund",
        ]
        for nid in remaining:
            await session.process_message(
                ClientMessage(
                    type="action", payload={"action": "confirm", "node_id": nid}
                )
            )

        messages = await session.push_next_focus()
        assert messages[0].type == "status"
        assert messages[0].payload["status"] == "all_confirmed"

    async def test_text_based_select_option_flow(self, session):
        """通过文本输入选择选项的流程

        初始聚焦 feat_user（有 login_phone / login_wx 两个 L2 子节点），
        输入 "微信授权登录" 匹配到 login_wx 并确认。
        feat_user 仍有 login_phone 未处理，卡片再次显示 feat_user。
        确认 login_phone 后 feat_user 自动确认，进入下一个 L1 节点。
        """
        # 用户输入 "微信授权登录" 匹配到 login_wx 子节点
        responses = await session.process_message(
            ClientMessage(type="message", payload={"text": "微信授权登录"})
        )
        assert responses[0].type == "card"

        # login_wx 应该已被确认
        login_wx = session.tree.get_node("login_wx")
        assert login_wx.status == "confirmed"

        # feat_user 仍有 login_phone 未处理，卡片再次显示 feat_user
        assert responses[0].payload["node"]["id"] == "feat_user"

        # 确认 login_phone 后 feat_user 自动确认
        await session.process_message(
            ClientMessage(
                type="action", payload={"action": "confirm", "node_id": "login_phone"}
            )
        )
        feat_user = session.tree.get_node("feat_user")
        assert feat_user.status == "confirmed"


# ========== L3 节点不可见测试 ==========


class TestL3NodesInvisible:
    """验证 L3 节点在整个会话中不会出现"""

    async def _collect_all_card_node_ids(self, session):
        """收集流程中所有 card 消息的节点 ID"""
        ids = set()

        # 先收集初始 card
        messages = await session.push_next_focus()
        for m in messages:
            if m.type == "card":
                ids.add(m.payload["node"]["id"])

        # 确认所有节点，同时收集 card
        for _ in range(20):
            focus = session.tree.find_next_focus()
            if focus is None:
                break
            responses = await session.process_message(
                ClientMessage(
                    type="action",
                    payload={"action": "confirm", "node_id": focus.id},
                )
            )
            for m in responses:
                if m.type == "card":
                    ids.add(m.payload["node"]["id"])

        return ids

    async def test_l3_nodes_never_in_card(self, session):
        """L3 节点永远不会出现在 card 消息中"""
        card_ids = await self._collect_all_card_node_ids(session)
        assert "category_filter" not in card_ids
        assert "button_style" not in card_ids

    async def test_only_l1_l2_nodes_in_cards(self, session):
        """card 消息中的节点全部是 L1 或 L2"""
        messages = await session.push_next_focus()
        for m in messages:
            if m.type == "card":
                level = m.payload["node"]["level"]
                assert level in ("L1", "L2"), f"Unexpected level: {level}"


# ========== 会话隔离测试 ==========


class TestSessionIsolation:
    """不同会话之间互不干扰"""

    async def test_two_sessions_are_independent(self):
        """两个会话完全独立"""
        s1 = ProjectSession("project-1")
        s2 = ProjectSession("project-2")

        # s1 确认一个节点
        await s1.process_message(
            ClientMessage(
                type="action", payload={"action": "confirm", "node_id": "feat_user"}
            )
        )

        # s2 的 feat_user 应该仍然是 pending
        s2_feat = s2.tree.get_node("feat_user")
        assert s2_feat.status == "pending"

        # s1 的 feat_user 应该是 confirmed
        s1_feat = s1.tree.get_node("feat_user")
        assert s1_feat.status == "confirmed"

    async def test_two_sessions_have_different_event_stores(self):
        """两个会话的事件存储互不干扰"""
        s1 = ProjectSession("p1")
        s2 = ProjectSession("p2")

        await s1.process_message(
            ClientMessage(
                type="action", payload={"action": "confirm", "node_id": "feat_user"}
            )
        )

        s1_events = await s1.event_store.replay("p1")
        s2_events = await s2.event_store.replay("p2")

        assert len(s1_events) > 0
        assert len(s2_events) == 0


# ========== 事件记录测试 ==========


class TestEventRecordingInSession:
    """验证会话中的事件正确记录"""

    async def test_confirm_records_event(self, session):
        """确认操作产生事件"""
        await session.process_message(
            ClientMessage(
                type="action", payload={"action": "confirm", "node_id": "feat_user"}
            )
        )
        events = await session.event_store.replay("test-sandbox")
        assert len(events) >= 1
        assert events[0].event_type == "node_confirmed"

    async def test_skip_records_event(self, session):
        """跳过操作产生事件"""
        await session.process_message(
            ClientMessage(
                type="action", payload={"action": "skip", "node_id": "feat_user"}
            )
        )
        events = await session.event_store.replay("test-sandbox")
        assert len(events) >= 1
        assert events[0].event_type == "node_skipped"

    async def test_event_actor_is_user(self, session):
        """事件中 actor 字段为 'user'"""
        await session.process_message(
            ClientMessage(
                type="action", payload={"action": "confirm", "node_id": "feat_user"}
            )
        )
        events = await session.event_store.replay("test-sandbox")
        assert events[0].actor == "user"


# ========== 未知消息类型测试 ==========


class TestUnknownMessageType:
    """未知消息类型处理"""

    async def test_unknown_type_returns_error(self, session):
        """未知消息类型返回 error"""
        msg = ClientMessage.model_construct(
            type="unknown_type", payload={}
        )
        responses = await session.process_message(msg)
        assert responses[0].type == "error"

class TestSandboxWithAI:
    """测试 AI 链路的沙箱行为"""
    
    @pytest.fixture
    def ai_session(self):
        from stateforge.providers.mock_llm import MockLLMProvider
        from stateforge.rag.store import InMemoryVectorStore
        from stateforge.rag.retriever import RAGRetriever
        from stateforge.rag.l1_cards import build_demo_l1_cards
        
        llm = MockLLMProvider()
        vector_store = InMemoryVectorStore()
        rag = RAGRetriever(vector_store, llm)
        rag.load_l1_cards(build_demo_l1_cards())

        return ProjectSession(project_id="test-ai-project",
                              llm_provider=llm,
                              rag_retriever=rag)
    
    @pytest.mark.asyncio
    async def test_natural_language_gets_ai_reply(self, ai_session):
        """自然语言输入触发 AI 回复"""
        msg = ClientMessage(type="message", payload={"text": "我想加上分销功能"})
        responses = await ai_session.process_message(msg)
        
        # 应该至少有一个 message 类型的回复
        message_responses = [r for r in responses if r.type == "message"]
        assert len(message_responses) > 0
    
    @pytest.mark.asyncio
    async def test_keyword_still_works_with_ai(self, ai_session):
        """配置了 AI 后，关键词仍然走确定性路径"""
        focus = ai_session.tree.find_next_focus()
        msg = ClientMessage(type="message", payload={"text": "好的"})
        responses = await ai_session.process_message(msg)
        
        # 应该推进到了下一个节点（card 消息）
        card_responses = [r for r in responses if r.type == "card"]
        assert len(card_responses) > 0
    
    @pytest.mark.asyncio
    async def test_no_api_key_falls_back_to_rules(self):
        """未配置 AI 时，行为和 Sprint 1 一致"""
        session = ProjectSession("test-no-ai")
        msg = ClientMessage(type="message", payload={"text": "随便说点啥"})
        responses = await session.process_message(msg)
        
        # 应该返回 vague 提示
        message_responses = [r for r in responses if r.type == "message"]
        assert any("不太确定" in r.payload.get("text", "") for r in message_responses)
