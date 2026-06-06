"""事件存储引擎"""

from abc import ABC, abstractmethod
from datetime import datetime
from typing import Optional

from stateforge.events.models import StateEvent


class EventStore(ABC):
    """事件存储抽象基类
    
    所有状态变更必须通过 EventStore 追加事件，禁止直接修改 StateTree。
    支持事件重放以重建任意时刻的状态。
    """
    
    @abstractmethod
    async def append(self, event: StateEvent) -> None:
        """追加事件到存储
        
        Args:
            event: 要追加的事件
            
        Raises:
            ValueError: 如果事件格式无效
        """
        ...
    
    @abstractmethod
    async def replay(self, project_id: str, until: Optional[datetime] = None) -> list[StateEvent]:
        """重放项目的所有事件
        
        Args:
            project_id: 项目ID
            until: 可选的时间截止点，只重放到该时间点之前的事件
            
        Returns:
            按时间顺序排列的事件列表
        """
        ...
    
    @abstractmethod
    async def get_events(
        self, 
        project_id: str, 
        filters: Optional[dict] = None
    ) -> list[StateEvent]:
        """获取项目的事件（支持过滤）
        
        Args:
            project_id: 项目ID
            filters: 可选的过滤条件，如 {"event_type": "node_confirmed", "actor": "user"}
            
        Returns:
            符合条件的事件列表
        """
        ...


class InMemoryEventStore(EventStore):
    """内存事件存储实现
    
    用于开发和测试，生产环境应使用持久化存储（如 PostgreSQL、MongoDB）。
    """
    
    def __init__(self):
        # {project_id: [event1, event2, ...]}
        self._events: dict[str, list[StateEvent]] = {}
    
    async def append(self, event: StateEvent) -> None:
        """追加事件到内存存储"""
        if event.project_id not in self._events:
            self._events[event.project_id] = []
        
        self._events[event.project_id].append(event)
    
    async def replay(self, project_id: str, until: Optional[datetime] = None) -> list[StateEvent]:
        """重放项目的所有事件"""
        events = self._events.get(project_id, [])
        
        if until is not None:
            # 过滤出指定时间点之前的事件
            events = [e for e in events if e.timestamp <= until]
        
        # 按时间排序
        return sorted(events, key=lambda e: e.timestamp)
    
    async def get_events(
        self, 
        project_id: str, 
        filters: Optional[dict] = None
    ) -> list[StateEvent]:
        """获取项目的事件（支持过滤）"""
        events = self._events.get(project_id, [])
        
        if filters:
            filtered_events = []
            for event in events:
                match = True
                for key, value in filters.items():
                    if hasattr(event, key):
                        if getattr(event, key) != value:
                            match = False
                            break
                    elif key in event.payload:
                        if event.payload[key] != value:
                            match = False
                            break
                    else:
                        match = False
                        break
                
                if match:
                    filtered_events.append(event)
            
            return filtered_events
        
        return events
    
    def clear(self, project_id: Optional[str] = None) -> None:
        """清除事件（仅用于测试）
        
        Args:
            project_id: 如果提供，只清除该项目的数据；否则清除所有数据
        """
        if project_id:
            self._events.pop(project_id, None)
        else:
            self._events.clear()
