"""项目状态管理"""

from datetime import datetime
from typing import Optional

from stateforge.events.models import StateEvent
from stateforge.events.store import EventStore
from stateforge.state.models import StateNode
from stateforge.state.tree import StateTree


class ProjectState:
    """项目状态管理器
    
    项目的当前状态是所有历史事件重放的结果。
    通过事件溯源确保状态变更的可追溯性和一致性。
    
    使用示例:
        event_store = InMemoryEventStore()
        project = ProjectState("my-project", event_store)
        
        # 获取当前状态树
        tree = await project.current_tree()
        
        # 应用新事件
        event = StateEvent(...)
        await project.apply_event(event)
    """
    
    def __init__(self, project_id: str, event_store: EventStore):
        self.project_id = project_id
        self._event_store = event_store
        self._tree: Optional[StateTree] = None
    
    async def current_tree(self) -> Optional[StateTree]:
        """获取当前的状态树
        
        通过重放所有事件来重建当前状态树。
        如果还没有任何事件，返回 None。
        
        Returns:
            当前的状态树，如果没有事件则返回 None
        """
        # 重放所有事件
        events = await self._event_store.replay(self.project_id)
        
        if not events:
            return None
        
        # 从第一个事件中提取初始树（project_created 事件）
        initial_tree = None
        for event in events:
            if event.event_type == "project_created":
                root_data = event.payload.get("root")
                if root_data:
                    root_node = StateNode(**root_data)
                    initial_tree = StateTree(root_node)
                break
        
        if initial_tree is None:
            return None
        
        # 按顺序应用所有事件
        for event in events:
            await self._apply_event_to_tree(initial_tree, event)
        
        self._tree = initial_tree
        return self._tree
    
    async def apply_event(self, event: StateEvent) -> None:
        """应用事件到当前状态
        
        Args:
            event: 要应用的事件
            
        Raises:
            ValueError: 如果事件的项目ID不匹配
        """
        if event.project_id != self.project_id:
            raise ValueError(
                f"事件项目ID {event.project_id} 与当前项目 {self.project_id} 不匹配"
            )
        
        # 追加事件到存储
        await self._event_store.append(event)
        
        # 如果已有缓存的树，直接应用事件
        if self._tree is not None:
            await self._apply_event_to_tree(self._tree, event)
        else:
            # 否则需要重新构建整个树
            self._tree = await self.current_tree()
    
    async def _apply_event_to_tree(self, tree: StateTree, event: StateEvent) -> None:
        """将事件应用到状态树
        
        Args:
            tree: 要应用事件的状态树
            event: 事件对象
        """
        node_id = event.payload.get("node_id")
        
        if event.event_type == "node_confirmed":
            if node_id:
                tree.confirm_node(node_id, source=event.actor)
        
        elif event.event_type == "node_skipped":
            if node_id:
                tree.skip_node(node_id)
        
        elif event.event_type == "node_added":
            parent_id = event.payload.get("parent_id")
            child_data = event.payload.get("child")
            if parent_id and child_data:
                child_node = StateNode(**child_data)
                tree.add_child(parent_id, child_node)
        
        elif event.event_type == "node_updated":
            if node_id:
                updates = event.payload.get("updates", {})
                tree.update_node(node_id, **updates)
        
        elif event.event_type == "node_deleted":
            if node_id:
                tree.delete_node(node_id)
        
        elif event.event_type == "batch_confirmed":
            node_ids = event.payload.get("node_ids", [])
            for nid in node_ids:
                try:
                    tree.confirm_node(nid, source=event.actor)
                except Exception:
                    # 批量确认时忽略单个节点的错误
                    pass
    
    async def get_events(self, filters: Optional[dict] = None) -> list[StateEvent]:
        """获取项目的事件历史
        
        Args:
            filters: 可选的过滤条件
            
        Returns:
            事件列表
        """
        return await self._event_store.get_events(self.project_id, filters)
    
    async def get_state_at(self, timestamp: datetime) -> Optional[StateTree]:
        """获取指定时间点的状态快照
        
        Args:
            timestamp: 时间点
            
        Returns:
            该时间点的状态树
        """
        events = await self._event_store.replay(self.project_id, until=timestamp)
        
        if not events:
            return None
        
        # 重建该时间点的状态树
        initial_tree = None
        for event in events:
            if event.event_type == "project_created":
                root_data = event.payload.get("root")
                if root_data:
                    root_node = StateNode(**root_data)
                    initial_tree = StateTree(root_node)
                break
        
        if initial_tree is None:
            return None
        
        for event in events:
            await self._apply_event_to_tree(initial_tree, event)
        
        return initial_tree
