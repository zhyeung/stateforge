"""操作指令执行器测试"""

import pytest

from stateforge.events.models import StateEvent
from stateforge.events.store import InMemoryEventStore
from stateforge.instruction.models import Instruction
from stateforge.instruction.executor import InstructionExecutor
from stateforge.state.models import StateNode
from stateforge.state.tree import StateTree


# ========== Fixtures ==========


@pytest.fixture
def state_tree():
    """构建测试用状态树"""
    root = StateNode(
        id="project",
        name="我的项目",
        description="My Project",
        level="L1",
        children=[
            StateNode(id="feat_a", name="功能A", description="Feature A", level="L2"),
            StateNode(
                id="feat_b",
                name="功能B",
                description="Feature B",
                level="L2",
                children=[
                    StateNode(id="sub_b1", name="子功能B1", description="Sub B1", level="L3"),
                ],
            ),
            StateNode(id="feat_c", name="功能C", description="Feature C", level="L2"),
        ],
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


# ========== Instruction 模型测试 ==========


class TestInstructionModel:
    """Instruction Pydantic 模型测试"""

    def test_create_add_child_instruction(self):
        """测试创建 add_child 指令"""
        inst = Instruction(
            action="add_child",
            target_node_id="parent_1",
            params={
                "node": {
                    "id": "child_1",
                    "name": "新节点",
                    "description": "New node",
                    "level": "L2",
                }
            },
        )
        assert inst.action == "add_child"
        assert inst.target_node_id == "parent_1"
        assert inst.params["node"]["id"] == "child_1"

    def test_create_confirm_node_instruction(self):
        """测试创建 confirm_node 指令"""
        inst = Instruction(action="confirm_node", target_node_id="node_1")
        assert inst.action == "confirm_node"
        assert inst.target_node_id == "node_1"
        assert inst.params == {}

    def test_create_batch_confirm_instruction(self):
        """测试创建 batch_confirm 指令"""
        inst = Instruction(
            action="batch_confirm",
            target_node_id="parent",
            params={"node_ids": ["a", "b", "c"]},
        )
        assert inst.action == "batch_confirm"
        assert len(inst.params["node_ids"]) == 3

    def test_default_params_is_empty_dict(self):
        """测试 params 默认为空字典"""
        inst = Instruction(action="confirm_node", target_node_id="x")
        assert inst.params == {}


# ========== add_child 指令测试 ==========


class TestAddChild:
    """add_child 指令测试"""

    async def test_add_child_success(self, executor, state_tree):
        """成功添加子节点"""
        inst = Instruction(
            action="add_child",
            target_node_id="feat_a",
            params={
                "node": {
                    "id": "new_child",
                    "name": "新子节点",
                    "description": "New child",
                    "level": "L3",
                }
            },
        )

        event = await executor.execute(inst, actor="user:test")

        assert event.event_type == "node_added"
        assert event.actor == "user:test"
        assert event.payload["parent_id"] == "feat_a"
        assert event.payload["child"]["id"] == "new_child"

        # 验证节点确实被添加
        node = state_tree.get_node("new_child")
        assert node is not None
        assert node.name == "新子节点"

    async def test_add_child_to_feature_with_existing_children(self, executor, state_tree):
        """向已有子节点的节点添加新子节点"""
        inst = Instruction(
            action="add_child",
            target_node_id="feat_b",  # 已有 sub_b1
            params={
                "node": {
                    "id": "sub_b2",
                    "name": "子功能B2",
                    "description": "Sub B2",
                    "level": "L3",
                }
            },
        )

        event = await executor.execute(inst, actor="agent:explorer")
        assert event.event_type == "node_added"

        feat_b = state_tree.get_node("feat_b")
        assert len(feat_b.children) == 2  # sub_b1 + sub_b2

    async def test_add_child_parent_not_found(self, executor):
        """父节点不存在时抛出 ValueError"""
        inst = Instruction(
            action="add_child",
            target_node_id="nonexistent",
            params={
                "node": {
                    "id": "orphan",
                    "name": "孤儿节点",
                    "description": "Orphan",
                    "level": "L2",
                }
            },
        )

        with pytest.raises(ValueError, match="not found"):
            await executor.execute(inst, actor="user:test")

    async def test_add_child_duplicate_id(self, executor):
        """添加 ID 重复的节点时抛出 ValueError"""
        inst = Instruction(
            action="add_child",
            target_node_id="feat_a",
            params={
                "node": {
                    "id": "feat_b",  # 已存在
                    "name": "重复",
                    "description": "Duplicate",
                    "level": "L2",
                }
            },
        )

        with pytest.raises(ValueError, match="already exists"):
            await executor.execute(inst, actor="user:test")

    async def test_add_child_missing_node_param(self, executor):
        """缺少 node 参数时抛出 ValueError"""
        inst = Instruction(
            action="add_child",
            target_node_id="feat_a",
            params={},  # 没有 node
        )

        with pytest.raises(ValueError, match="requires 'node'"):
            await executor.execute(inst, actor="user:test")


# ========== confirm_node 指令测试 ==========


class TestConfirmNode:
    """confirm_node 指令测试"""

    async def test_confirm_pending_node(self, executor, state_tree):
        """确认 pending 节点"""
        inst = Instruction(action="confirm_node", target_node_id="feat_a")

        event = await executor.execute(inst, actor="user:alice")

        assert event.event_type == "node_confirmed"
        assert event.actor == "user:alice"
        assert event.payload["node_id"] == "feat_a"

        # 验证节点状态变更
        node = state_tree.get_node("feat_a")
        assert node.status == "confirmed"

    async def test_confirm_all_siblings_auto_confirms_parent(self, executor, state_tree):
        """确认所有兄弟节点后自动确认父节点"""
        # 确认 feat_a
        await executor.execute(
            Instruction(action="confirm_node", target_node_id="feat_a"),
            actor="user:test",
        )
        # 确认 feat_b 的子节点 sub_b1（L3）
        await executor.execute(
            Instruction(action="confirm_node", target_node_id="sub_b1"),
            actor="user:test",
        )
        # feat_b 只有一个子节点，确认后 feat_b 应自动确认
        feat_b = state_tree.get_node("feat_b")
        assert feat_b.status == "confirmed"

    async def test_confirm_already_confirmed_node(self, executor):
        """确认已确认的节点抛出 ValueError"""
        await executor.execute(
            Instruction(action="confirm_node", target_node_id="feat_a"),
            actor="user:test",
        )

        with pytest.raises(ValueError, match="already confirmed"):
            await executor.execute(
                Instruction(action="confirm_node", target_node_id="feat_a"),
                actor="user:test",
            )

    async def test_confirm_nonexistent_node(self, executor):
        """确认不存在的节点抛出 ValueError"""
        inst = Instruction(action="confirm_node", target_node_id="ghost")

        with pytest.raises(ValueError, match="not found"):
            await executor.execute(inst, actor="user:test")


# ========== update_node 指令测试 ==========


class TestUpdateNode:
    """update_node 指令测试"""

    async def test_update_node_name(self, executor, state_tree):
        """更新节点名称"""
        inst = Instruction(
            action="update_node",
            target_node_id="feat_a",
            params={"updates": {"name": "功能A-改"}},
        )

        event = await executor.execute(inst, actor="user:test")

        assert event.event_type == "node_updated"
        assert event.payload["node_id"] == "feat_a"
        assert event.payload["updates"]["name"] == "功能A-改"

        node = state_tree.get_node("feat_a")
        assert node.name == "功能A-改"

    async def test_update_node_description(self, executor, state_tree):
        """更新节点描述"""
        inst = Instruction(
            action="update_node",
            target_node_id="feat_c",
            params={"updates": {"description": "Updated description"}},
        )

        event = await executor.execute(inst, actor="agent:explorer")
        assert event.event_type == "node_updated"

        node = state_tree.get_node("feat_c")
        assert node.description == "Updated description"

    async def test_update_multiple_fields(self, executor, state_tree):
        """同时更新多个字段"""
        inst = Instruction(
            action="update_node",
            target_node_id="feat_b",
            params={
                "updates": {
                    "name": "功能B-增强",
                    "description": "Enhanced Feature B",
                }
            },
        )

        await executor.execute(inst, actor="user:test")

        node = state_tree.get_node("feat_b")
        assert node.name == "功能B-增强"
        assert node.description == "Enhanced Feature B"

    async def test_update_nonexistent_node(self, executor):
        """更新不存在的节点抛出 ValueError"""
        inst = Instruction(
            action="update_node",
            target_node_id="ghost",
            params={"updates": {"name": "不会成功"}},
        )

        with pytest.raises(ValueError, match="not found"):
            await executor.execute(inst, actor="user:test")

    async def test_update_missing_updates_param(self, executor):
        """缺少 updates 参数时抛出 ValueError"""
        inst = Instruction(
            action="update_node",
            target_node_id="feat_a",
            params={},
        )

        with pytest.raises(ValueError, match="requires 'updates'"):
            await executor.execute(inst, actor="user:test")

    async def test_update_invalid_attribute(self, executor):
        """更新不存在的属性抛出 AttributeError"""
        inst = Instruction(
            action="update_node",
            target_node_id="feat_a",
            params={"updates": {"nonexistent_field": "value"}},
        )

        with pytest.raises(AttributeError):
            await executor.execute(inst, actor="user:test")


# ========== delete_node 指令测试 ==========


class TestDeleteNode:
    """delete_node 指令测试"""

    async def test_delete_child_node(self, executor, state_tree):
        """删除子节点"""
        inst = Instruction(action="delete_node", target_node_id="feat_c")

        event = await executor.execute(inst, actor="user:admin")

        assert event.event_type == "node_deleted"
        assert event.payload["node_id"] == "feat_c"

        # 验证节点已被删除
        assert state_tree.get_node("feat_c") is None
        # 父节点的 children 中也不应再有 feat_c
        root = state_tree.get_node("project")
        child_ids = [c.id for c in root.children]
        assert "feat_c" not in child_ids

    async def test_delete_nested_child_node(self, executor, state_tree):
        """删除嵌套子节点"""
        inst = Instruction(action="delete_node", target_node_id="sub_b1")

        event = await executor.execute(inst, actor="user:test")
        assert event.event_type == "node_deleted"

        assert state_tree.get_node("sub_b1") is None
        feat_b = state_tree.get_node("feat_b")
        assert len(feat_b.children) == 0

    async def test_delete_root_node_raises(self, executor):
        """删除根节点抛出 ValueError"""
        inst = Instruction(action="delete_node", target_node_id="project")

        with pytest.raises(ValueError, match="Cannot delete root"):
            await executor.execute(inst, actor="user:test")

    async def test_delete_nonexistent_node(self, executor):
        """删除不存在的节点抛出 ValueError"""
        inst = Instruction(action="delete_node", target_node_id="ghost")

        with pytest.raises(ValueError, match="not found"):
            await executor.execute(inst, actor="user:test")


# ========== batch_confirm 指令测试 ==========


class TestBatchConfirm:
    """batch_confirm 指令测试"""

    async def test_batch_confirm_multiple_nodes(self, executor, state_tree):
        """批量确认多个节点"""
        inst = Instruction(
            action="batch_confirm",
            target_node_id="project",
            params={"node_ids": ["feat_a", "feat_c"]},
        )

        event = await executor.execute(inst, actor="agent:explorer")

        assert event.event_type == "batch_confirmed"
        assert event.payload["confirmed_count"] == 2
        assert event.payload["total"] == 2
        assert len(event.payload["failed"]) == 0

        assert state_tree.get_node("feat_a").status == "confirmed"
        assert state_tree.get_node("feat_c").status == "confirmed"

    async def test_batch_confirm_partial_failure(self, executor, state_tree):
        """批量确认部分失败——合法节点应成功"""
        inst = Instruction(
            action="batch_confirm",
            target_node_id="project",
            params={"node_ids": ["feat_a", "ghost_1", "feat_c", "ghost_2"]},
        )

        event = await executor.execute(inst, actor="user:test")

        assert event.payload["confirmed_count"] == 2
        assert event.payload["total"] == 4
        assert len(event.payload["failed"]) == 2

        # 合法的两个应该已确认
        assert state_tree.get_node("feat_a").status == "confirmed"
        assert state_tree.get_node("feat_c").status == "confirmed"

    async def test_batch_confirm_empty_list(self, executor):
        """空节点 ID 列表抛出 ValueError"""
        inst = Instruction(
            action="batch_confirm",
            target_node_id="project",
            params={"node_ids": []},
        )

        with pytest.raises(ValueError, match="requires 'node_ids'"):
            await executor.execute(inst, actor="user:test")

    async def test_batch_confirm_missing_node_ids(self, executor):
        """缺少 node_ids 参数抛出 ValueError"""
        inst = Instruction(
            action="batch_confirm",
            target_node_id="project",
            params={},
        )

        with pytest.raises(ValueError, match="requires 'node_ids'"):
            await executor.execute(inst, actor="user:test")

    async def test_batch_confirm_all_fail(self, executor, state_tree):
        """全部失败时 confirmed_count 为 0"""
        inst = Instruction(
            action="batch_confirm",
            target_node_id="project",
            params={"node_ids": ["ghost_1", "ghost_2"]},
        )

        event = await executor.execute(inst, actor="user:test")

        assert event.payload["confirmed_count"] == 0
        assert len(event.payload["failed"]) == 2


# ========== execute_batch 批量执行测试 ==========


class TestExecuteBatch:
    """execute_batch 批量执行多指令测试"""

    async def test_execute_batch_mixed_instructions(self, executor, state_tree):
        """批量执行多种不同类型的指令"""
        instructions = [
            Instruction(action="confirm_node", target_node_id="feat_a"),
            Instruction(
                action="update_node",
                target_node_id="feat_b",
                params={"updates": {"name": "功能B-批量更新"}},
            ),
            Instruction(
                action="add_child",
                target_node_id="feat_c",
                params={
                    "node": {
                        "id": "batch_child",
                        "name": "批量添加",
                        "description": "Batch child",
                        "level": "L3",
                    }
                },
            ),
        ]

        events = await executor.execute_batch(instructions, actor="user:batch")

        assert len(events) == 3
        assert events[0].event_type == "node_confirmed"
        assert events[1].event_type == "node_updated"
        assert events[2].event_type == "node_added"

        # 验证所有变更生效
        assert state_tree.get_node("feat_a").status == "confirmed"
        assert state_tree.get_node("feat_b").name == "功能B-批量更新"
        assert state_tree.get_node("batch_child") is not None

    async def test_execute_batch_with_error_continues(self, executor, state_tree, event_store):
        """批量执行中单条失败不影响后续执行"""
        instructions = [
            Instruction(action="confirm_node", target_node_id="feat_a"),
            Instruction(action="confirm_node", target_node_id="ghost"),  # 失败
            Instruction(action="confirm_node", target_node_id="feat_c"),
        ]

        events = await executor.execute_batch(instructions, actor="user:test")

        assert len(events) == 3
        assert events[0].event_type == "node_confirmed"
        assert events[2].event_type == "node_confirmed"

        # 中间的错误事件应记录错误信息
        assert events[1].event_type == "node_updated"  # 降级事件
        assert "error" in events[1].payload

        # feat_a 和 feat_c 仍然被确认
        assert state_tree.get_node("feat_a").status == "confirmed"
        assert state_tree.get_node("feat_c").status == "confirmed"

    async def test_execute_batch_all_fail(self, executor, event_store):
        """全部指令失败仍返回事件列表"""
        instructions = [
            Instruction(action="confirm_node", target_node_id="ghost_1"),
            Instruction(action="confirm_node", target_node_id="ghost_2"),
        ]

        events = await executor.execute_batch(instructions, actor="user:test")

        assert len(events) == 2
        # 所有事件都应包含 error
        for event in events:
            assert "error" in event.payload

    async def test_execute_batch_empty_list(self, executor):
        """空指令列表返回空列表"""
        events = await executor.execute_batch([], actor="user:test")
        assert events == []


# ========== 事件写入验证 ==========


class TestEventRecording:
    """验证事件正确写入 EventStore"""

    async def test_events_are_recorded_in_store(self, executor, event_store):
        """事件被记录到 EventStore"""
        await executor.execute(
            Instruction(action="confirm_node", target_node_id="feat_a"),
            actor="user:alice",
        )
        await executor.execute(
            Instruction(action="confirm_node", target_node_id="feat_c"),
            actor="agent:explorer",
        )

        events = await event_store.replay("test-project")
        assert len(events) == 2

    async def test_event_actor_is_preserved(self, executor, event_store):
        """actor 信息正确写入事件"""
        await executor.execute(
            Instruction(action="confirm_node", target_node_id="feat_a"),
            actor="user:张三",
        )

        events = await event_store.replay("test-project")
        assert events[0].actor == "user:张三"

    async def test_event_has_correct_project_id(self, executor, event_store):
        """事件包含正确的 project_id"""
        await executor.execute(
            Instruction(action="confirm_node", target_node_id="feat_a"),
            actor="user:test",
        )

        events = await event_store.replay("test-project")
        assert events[0].project_id == "test-project"


# ========== 未知 action 异常路径 ==========


class TestUnknownAction:
    """未知指令异常测试"""

    async def test_unknown_action_raises(self, executor):
        """未注册的 action 抛出 ValueError"""
        # 构造一个 model_construct 来绕过 Literal 类型检查
        inst = Instruction.model_construct(
            action="invalid_action", target_node_id="x", params={}
        )

        with pytest.raises(ValueError, match="Unknown action"):
            await executor.execute(inst, actor="user:test")
