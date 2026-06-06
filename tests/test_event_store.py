"""事件溯源引擎测试"""

import pytest
from datetime import datetime, timedelta

from stateforge.events.models import StateEvent
from stateforge.events.store import InMemoryEventStore
from stateforge.events.project import ProjectState
from stateforge.state.models import StateNode
from stateforge.state.tree import StateTree


class TestStateEvent:
    """StateEvent 模型测试"""
    
    def test_create_event(self):
        """测试创建事件"""
        event = StateEvent(
            project_id="test-project",
            actor="user",
            event_type="node_confirmed",
            payload={"node_id": "node1"}
        )
        
        assert event.event_id is not None
        assert event.project_id == "test-project"
        assert event.actor == "user"
        assert event.event_type == "node_confirmed"
        assert event.payload == {"node_id": "node1"}
        assert isinstance(event.timestamp, datetime)
    
    def test_event_repr(self):
        """测试事件的字符串表示"""
        event = StateEvent(
            project_id="test",
            actor="user",
            event_type="node_confirmed",
            payload={"node_id": "node1"}
        )
        
        repr_str = repr(event)
        assert "node_confirmed" in repr_str
        assert "node1" in repr_str


class TestInMemoryEventStore:
    """InMemoryEventStore 测试"""
    
    @pytest.fixture
    def store(self):
        """创建内存事件存储"""
        return InMemoryEventStore()
    
    @pytest.fixture
    def sample_event(self):
        """创建示例事件"""
        return StateEvent(
            project_id="test-project",
            actor="user",
            event_type="node_confirmed",
            payload={"node_id": "node1"}
        )
    
    @pytest.mark.asyncio
    async def test_append_event(self, store, sample_event):
        """测试追加事件"""
        await store.append(sample_event)
        
        events = await store.get_events("test-project")
        assert len(events) == 1
        assert events[0].event_id == sample_event.event_id
    
    @pytest.mark.asyncio
    async def test_append_multiple_events(self, store):
        """测试追加多个事件"""
        events_to_add = [
            StateEvent(
                project_id="test-project",
                actor="user",
                event_type="node_confirmed",
                payload={"node_id": f"node{i}"}
            )
            for i in range(3)
        ]
        
        for event in events_to_add:
            await store.append(event)
        
        events = await store.get_events("test-project")
        assert len(events) == 3
    
    @pytest.mark.asyncio
    async def test_replay_events(self, store):
        """测试重放事件"""
        # 创建不同时间的事件
        base_time = datetime.now()
        events = [
            StateEvent(
                project_id="test-project",
                actor="user",
                event_type="node_confirmed",
                payload={"node_id": f"node{i}"},
                timestamp=base_time + timedelta(minutes=i)
            )
            for i in range(3)
        ]
        
        for event in events:
            await store.append(event)
        
        # 重放所有事件
        replayed = await store.replay("test-project")
        assert len(replayed) == 3
        
        # 验证按时间排序
        for i in range(len(replayed) - 1):
            assert replayed[i].timestamp <= replayed[i + 1].timestamp
    
    @pytest.mark.asyncio
    async def test_replay_until_time(self, store):
        """测试重放到指定时间点"""
        base_time = datetime.now()
        events = [
            StateEvent(
                project_id="test-project",
                actor="user",
                event_type="node_confirmed",
                payload={"node_id": f"node{i}"},
                timestamp=base_time + timedelta(minutes=i)
            )
            for i in range(5)
        ]
        
        for event in events:
            await store.append(event)
        
        # 只重放到第2个事件的时间点
        cutoff_time = base_time + timedelta(minutes=2)
        replayed = await store.replay("test-project", until=cutoff_time)
        
        assert len(replayed) == 3  # 0, 1, 2 分钟的事件
    
    @pytest.mark.asyncio
    async def test_get_events_with_filters(self, store):
        """测试带过滤条件获取事件"""
        # 创建不同类型的事件
        events = [
            StateEvent(
                project_id="test-project",
                actor="user" if i % 2 == 0 else "agent",
                event_type="node_confirmed" if i < 2 else "node_skipped",
                payload={"node_id": f"node{i}"}
            )
            for i in range(4)
        ]
        
        for event in events:
            await store.append(event)
        
        # 按事件类型过滤
        confirmed_events = await store.get_events(
            "test-project",
            filters={"event_type": "node_confirmed"}
        )
        assert len(confirmed_events) == 2
        
        # 按参与者过滤
        user_events = await store.get_events(
            "test-project",
            filters={"actor": "user"}
        )
        assert len(user_events) == 2
    
    @pytest.mark.asyncio
    async def test_separate_projects(self, store):
        """测试不同项目的事件隔离"""
        event1 = StateEvent(
            project_id="project-a",
            actor="user",
            event_type="node_confirmed",
            payload={"node_id": "node1"}
        )
        
        event2 = StateEvent(
            project_id="project-b",
            actor="user",
            event_type="node_confirmed",
            payload={"node_id": "node2"}
        )
        
        await store.append(event1)
        await store.append(event2)
        
        events_a = await store.get_events("project-a")
        events_b = await store.get_events("project-b")
        
        assert len(events_a) == 1
        assert len(events_b) == 1
        assert events_a[0].payload["node_id"] == "node1"
        assert events_b[0].payload["node_id"] == "node2"
    
    @pytest.mark.asyncio
    async def test_clear_store(self, store):
        """测试清除存储"""
        event = StateEvent(
            project_id="test-project",
            actor="user",
            event_type="node_confirmed",
            payload={"node_id": "node1"}
        )
        
        await store.append(event)
        
        store.clear("test-project")
        
        events = await store.get_events("test-project")
        assert len(events) == 0


class TestProjectState:
    """ProjectState 测试"""
    
    @pytest.fixture
    def event_store(self):
        """创建事件存储"""
        return InMemoryEventStore()
    
    @pytest.fixture
    def root_node(self):
        """创建根节点"""
        return StateNode(
            id="root",
            name="Root",
            description="Root node",
            level="L1"
        )
    
    @pytest.mark.asyncio
    async def test_initial_state_is_none(self, event_store):
        """测试初始状态为None"""
        project = ProjectState("test-project", event_store)
        tree = await project.current_tree()
        assert tree is None
    
    @pytest.mark.asyncio
    async def test_create_project_from_event(self, event_store, root_node):
        """测试从事件创建项目"""
        # 创建项目初始化事件
        create_event = StateEvent(
            project_id="test-project",
            actor="system",
            event_type="project_created",
            payload={
                "root": {
                    "id": root_node.id,
                    "name": root_node.name,
                    "description": root_node.description,
                    "level": root_node.level
                }
            }
        )
        
        await event_store.append(create_event)
        
        project = ProjectState("test-project", event_store)
        tree = await project.current_tree()
        
        assert tree is not None
        root = tree.get_node("root")
        assert root is not None
        assert root.name == "Root"
    
    @pytest.mark.asyncio
    async def test_apply_confirm_event(self, event_store, root_node):
        """测试应用确认事件"""
        # 创建子节点
        child_node = StateNode(
            id="child1",
            name="Child 1",
            description="First child",
            level="L2"
        )
        root_node.children.append(child_node)
        
        # 创建项目
        create_event = StateEvent(
            project_id="test-project",
            actor="system",
            event_type="project_created",
            payload={
                "root": {
                    "id": root_node.id,
                    "name": root_node.name,
                    "description": root_node.description,
                    "level": root_node.level,
                    "children": [
                        {
                            "id": child_node.id,
                            "name": child_node.name,
                            "description": child_node.description,
                            "level": child_node.level
                        }
                    ]
                }
            }
        )
        
        await event_store.append(create_event)
        
        project = ProjectState("test-project", event_store)
        
        # 确认子节点
        confirm_event = StateEvent(
            project_id="test-project",
            actor="user",
            event_type="node_confirmed",
            payload={"node_id": "child1"}
        )
        
        await project.apply_event(confirm_event)
        
        # 验证状态
        tree = await project.current_tree()
        child = tree.get_node("child1")
        assert child.status == "confirmed"
    
    @pytest.mark.asyncio
    async def test_apply_skip_event(self, event_store, root_node):
        """测试应用跳过事件"""
        child_node = StateNode(
            id="child1",
            name="Child 1",
            description="First child",
            level="L2"
        )
        root_node.children.append(child_node)
        
        create_event = StateEvent(
            project_id="test-project",
            actor="system",
            event_type="project_created",
            payload={
                "root": {
                    "id": root_node.id,
                    "name": root_node.name,
                    "description": root_node.description,
                    "level": root_node.level,
                    "children": [
                        {
                            "id": child_node.id,
                            "name": child_node.name,
                            "description": child_node.description,
                            "level": child_node.level
                        }
                    ]
                }
            }
        )
        
        await event_store.append(create_event)
        
        project = ProjectState("test-project", event_store)
        
        # 跳过子节点
        skip_event = StateEvent(
            project_id="test-project",
            actor="user",
            event_type="node_skipped",
            payload={"node_id": "child1"}
        )
        
        await project.apply_event(skip_event)
        
        # 验证状态
        tree = await project.current_tree()
        child = tree.get_node("child1")
        assert child.status == "skipped"
    
    @pytest.mark.asyncio
    async def test_apply_add_child_event(self, event_store, root_node):
        """测试应用添加子节点事件"""
        create_event = StateEvent(
            project_id="test-project",
            actor="system",
            event_type="project_created",
            payload={
                "root": {
                    "id": root_node.id,
                    "name": root_node.name,
                    "description": root_node.description,
                    "level": root_node.level
                }
            }
        )
        
        await event_store.append(create_event)
        
        project = ProjectState("test-project", event_store)
        
        # 添加子节点
        new_child = StateNode(
            id="new-child",
            name="New Child",
            description="Added dynamically",
            level="L2"
        )
        
        add_event = StateEvent(
            project_id="test-project",
            actor="user",
            event_type="node_added",
            payload={
                "parent_id": "root",
                "child": {
                    "id": new_child.id,
                    "name": new_child.name,
                    "description": new_child.description,
                    "level": new_child.level
                }
            }
        )
        
        await project.apply_event(add_event)
        
        # 验证子节点已添加
        tree = await project.current_tree()
        child = tree.get_node("new-child")
        assert child is not None
        assert child.name == "New Child"
    
    @pytest.mark.asyncio
    async def test_event_project_id_mismatch(self, event_store, root_node):
        """测试事件项目ID不匹配时抛出异常"""
        create_event = StateEvent(
            project_id="test-project",
            actor="system",
            event_type="project_created",
            payload={
                "root": {
                    "id": root_node.id,
                    "name": root_node.name,
                    "description": root_node.description,
                    "level": root_node.level
                }
            }
        )
        
        await event_store.append(create_event)
        
        project = ProjectState("test-project", event_store)
        
        # 尝试应用错误项目ID的事件
        wrong_event = StateEvent(
            project_id="wrong-project",
            actor="user",
            event_type="node_confirmed",
            payload={"node_id": "node1"}
        )
        
        with pytest.raises(ValueError, match="不匹配"):
            await project.apply_event(wrong_event)
    
    @pytest.mark.asyncio
    async def test_get_events_history(self, event_store, root_node):
        """测试获取事件历史"""
        # 创建带子节点的项目
        child_nodes = [
            StateNode(id=f"node{i}", name=f"Node {i}", description=f"Node {i}", level="L2")
            for i in range(3)
        ]
        
        create_event = StateEvent(
            project_id="test-project",
            actor="system",
            event_type="project_created",
            payload={
                "root": {
                    "id": root_node.id,
                    "name": root_node.name,
                    "description": root_node.description,
                    "level": root_node.level,
                    "children": [
                        {
                            "id": child.id,
                            "name": child.name,
                            "description": child.description,
                            "level": child.level
                        }
                        for child in child_nodes
                    ]
                }
            }
        )
        
        await event_store.append(create_event)
        
        project = ProjectState("test-project", event_store)
        
        # 确认所有子节点
        for i in range(3):
            confirm_event = StateEvent(
                project_id="test-project",
                actor="user",
                event_type="node_confirmed",
                payload={"node_id": f"node{i}"}
            )
            await project.apply_event(confirm_event)
        
        # 获取事件历史
        events = await project.get_events()
        assert len(events) == 4  # 1个创建事件 + 3个确认事件
    
    @pytest.mark.asyncio
    async def test_get_state_at_timestamp(self, event_store, root_node):
        """测试获取指定时间点的状态快照"""
        base_time = datetime.now()
        
        # 创建项目
        create_event = StateEvent(
            project_id="test-project",
            actor="system",
            event_type="project_created",
            payload={
                "root": {
                    "id": root_node.id,
                    "name": root_node.name,
                    "description": root_node.description,
                    "level": root_node.level,
                    "status": "pending"
                }
            },
            timestamp=base_time
        )
        
        await event_store.append(create_event)
        
        # 在稍后时间确认节点
        confirm_event = StateEvent(
            project_id="test-project",
            actor="user",
            event_type="node_confirmed",
            payload={"node_id": "root"},
            timestamp=base_time + timedelta(minutes=5)
        )
        
        await event_store.append(confirm_event)
        
        project = ProjectState("test-project", event_store)
        
        # 获取确认前的状态
        past_tree = await project.get_state_at(base_time + timedelta(minutes=1))
        assert past_tree is not None
        root_before = past_tree.get_node("root")
        assert root_before.status == "pending"
        
        # 获取确认后的状态
        current_tree = await project.get_state_at(base_time + timedelta(minutes=10))
        assert current_tree is not None
        root_after = current_tree.get_node("root")
        assert root_after.status == "confirmed"


class TestEventReplayConsistency:
    """事件重放一致性测试"""
    
    @pytest.mark.asyncio
    async def test_replay_produces_same_state(self):
        """测试多次重放产生相同的状态"""
        from stateforge.events.store import InMemoryEventStore
        from stateforge.events.project import ProjectState
        
        store = InMemoryEventStore()
        
        # 创建根节点
        root = StateNode(id="root", name="Root", description="Root", level="L1")
        
        # 创建项目
        create_event = StateEvent(
            project_id="test",
            actor="system",
            event_type="project_created",
            payload={
                "root": {
                    "id": root.id,
                    "name": root.name,
                    "description": root.description,
                    "level": root.level,
                    "children": []
                }
            }
        )
        await store.append(create_event)
        
        # 添加子节点并确认
        for i in range(3):
            add_event = StateEvent(
                project_id="test",
                actor="user",
                event_type="node_added",
                payload={
                    "parent_id": "root",
                    "child": {
                        "id": f"child{i}",
                        "name": f"Child {i}",
                        "description": f"Child {i}",
                        "level": "L2"
                    }
                }
            )
            await store.append(add_event)
            
            confirm_event = StateEvent(
                project_id="test",
                actor="user",
                event_type="node_confirmed",
                payload={"node_id": f"child{i}"}
            )
            await store.append(confirm_event)
        
        # 第一次重放
        project1 = ProjectState("test", store)
        tree1 = await project1.current_tree()
        
        # 第二次重放（新实例）
        project2 = ProjectState("test", store)
        tree2 = await project2.current_tree()
        
        # 验证两次重放结果一致
        assert tree1 is not None
        assert tree2 is not None
        
        root1 = tree1.get_node("root")
        root2 = tree2.get_node("root")
        
        assert root1.status == root2.status
        
        for i in range(3):
            child1 = tree1.get_node(f"child{i}")
            child2 = tree2.get_node(f"child{i}")
            assert child1.status == child2.status == "confirmed"
