# contracts.py - StateForge 核心接口契约
# 本文件定义所有模块的公开 API，DeepCode 以此为基准生成实现代码

from abc import ABC, abstractmethod
from typing import Literal, Optional, Callable
from datetime import datetime
from pydantic import BaseModel

# ========== State 引擎 ==========

class StateNode(BaseModel):
    id: str
    name: str
    description: str
    status: Literal["pending", "in_progress", "confirmed", "skipped", "outdated"] = "pending"
    level: Literal["L1", "L2", "L3"]
    children: list['StateNode'] = []
    constraints: dict = {}
    metadata: dict = {}

class StateTree:
    def __init__(self, root: StateNode): ...
    def find_next_focus(self) -> Optional[StateNode]: ...
    def confirm_node(self, node_id: str, source: str = "user") -> None: ...
    def skip_node(self, node_id: str) -> None: ...
    def add_child(self, parent_id: str, node: StateNode) -> None: ...
    def update_node(self, node_id: str, **kwargs) -> None: ...
    def delete_node(self, node_id: str) -> None: ...
    def auto_confirm_parent(self, node_id: str) -> None: ...
    def get_node(self, node_id: str) -> Optional[StateNode]: ...

# ========== 事件溯源 ==========

class StateEvent(BaseModel):
    event_id: str
    project_id: str
    timestamp: datetime
    actor: str
    event_type: str
    payload: dict

class EventStore(ABC):
    @abstractmethod
    async def append(self, event: StateEvent) -> None: ...
    @abstractmethod
    async def replay(self, project_id: str, until: Optional[datetime] = None) -> list[StateEvent]: ...
    @abstractmethod
    async def get_events(self, project_id: str, filters: dict) -> list[StateEvent]: ...

class ProjectState:
    def __init__(self, project_id: str, event_store: EventStore): ...
    async def current_tree(self) -> StateTree: ...
    async def apply_event(self, event: StateEvent) -> None: ...

# ========== 意图分类 ==========

class IntentResult(BaseModel):
    intent: Literal["confirm", "skip", "select_option", "modify", "new_feature", 
                    "dispute", "query_status", "provide_material", "vague"]
    confidence: float
    metadata: dict = {}

class IntentClassifier:
    def classify(self, text: str, focus_node: Optional[StateNode], 
                 history: list[str] = []) -> IntentResult: ...
    def classify_by_rules(self, text: str, focus_node: Optional[StateNode]) -> Optional[IntentResult]: ...

# ========== Agent 操作指令 ==========

class Instruction(BaseModel):
    action: Literal["add_child", "confirm_node", "update_node", "delete_node", "batch_confirm"]
    target_node_id: str
    params: dict = {}

class InstructionExecutor:
    def __init__(self, state_tree: StateTree, event_store: EventStore): ...
    async def execute(self, instruction: Instruction, actor: str) -> StateEvent: ...
    async def execute_batch(self, instructions: list[Instruction], actor: str) -> list[StateEvent]: ...

# ========== LLM 抽象 ==========

class Message(BaseModel):
    role: Literal["system", "user", "assistant"]
    content: str

class Response(BaseModel):
    content: str
    usage: dict

class LLMProvider(ABC):
    @abstractmethod
    async def chat(self, messages: list[Message], **kwargs) -> Response: ...
    @abstractmethod
    async def embed(self, texts: list[str]) -> list[list[float]]: ...

# ========== RAG 接口 ==========

class Document(BaseModel):
    id: str
    content: str
    metadata: dict
    score: float = 0.0

class VectorStore(ABC):
    @abstractmethod
    async def search(self, collection: str, query_vector: list[float], top_k: int) -> list[Document]: ...
    @abstractmethod
    async def upsert(self, collection: str, documents: list[Document]) -> None: ...
