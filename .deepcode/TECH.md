# StateForge - 技术规格文档

## 1. 技术栈

| 层级 | 技术 | 说明 |
|------|------|------|
| 语言 | Python 3.10+ | 全后端，最低兼容至 3.10 |
| Agent 编排 | LangGraph | 唯一 AI 框架依赖，不用 LangChain |
| LLM 调用 | openai Python SDK | 兼容任何 OpenAI 接口的模型 |
| 向量数据库 | Qdrant (自托管) | 语义缓存 + RAG 检索 |
| 主数据库 | PostgreSQL 15+ | 事件存储 + State 快照 |
| 缓存 | Redis | 静态缓存 + 消息传递 |
| 对象存储 | MinIO (S3 兼容) | 可替换为 OSS/S3 |
| API 框架 | FastAPI | 沙箱 Web 接口 |
| 数据校验 | Pydantic v2 | 所有数据结构定义 |
| 部署 | Docker + docker-compose | 单机一键启动 |

## 2. 架构原则
- **事件驱动**：一切状态变更是事件流重放的结果
- **确定性代码优先**：遍历、状态传播、完整性校验全由代码完成，模型只做不确定推理
- **抽象适配器**：LLM / 向量库 / 存储 / 事件总线 均定义抽象基类，通过依赖注入切换实现
- **模型无关**：支持 BYOK，任何兼容 OpenAI 接口的模型均可接入

## 3. 核心数据结构

### 3.1 StateNode (Pydantic)
```python
class StateNode(BaseModel):
    id: str
    name: str
    description: str
    status: Literal["pending", "in_progress", "confirmed", "skipped", "outdated"]
    level: Literal["L1", "L2", "L3"]
    children: list['StateNode'] = []
    constraints: dict = {}
    metadata: dict = {}
```

### 3.2 StateEvent (Pydantic)
```python
class StateEvent(BaseModel):
    event_id: str
    project_id: str
    timestamp: datetime
    actor: str  # user:<id> | agent:<name> | system
    event_type: str  # node.confirmed | node.added | branch.created 等
    payload: dict
```

### 3.3 UserIntent (Pydantic)
```python
class UserIntent(BaseModel):
    type: str  # text | image | action | link
    content: str
    intent: str  # confirm | skip | modify | new_feature | ...
    confidence: float
    metadata: dict = {}
```

## 4. 抽象接口
### 4.1 LLMProvider
```python
class LLMProvider(ABC):
    async def chat(self, messages: list[Message], **kwargs) -> Response: ...
    async def embed(self, texts: list[str]) -> list[list[float]]: ...
```

### 4.2 VectorStore
```python
class VectorStore(ABC):
    async def search(self, collection: str, query_vector: list[float], top_k: int) -> list[Document]: ...
    async def upsert(self, collection: str, documents: list[Document]) -> None: ...
```

### 4.3 EventBus
```python
class EventBus(ABC):
    async def publish(self, event: StateEvent, topic: str) -> None: ...
    async def subscribe(self, topic: str, handler: Callable) -> None: ...
```

### 4.4 核心接口契约
- contracts.py文件定义了所有模块的公开 API，要以此为基准生成实现代码

## 5. 目录结构
stateforge/
├── stateforge/
│   ├── state/       # State 树引擎
│   ├── workflow/    # Agent 工作流编排
│   ├── intent/      # 意图分类
│   ├── events/      # 事件溯源
│   ├── routing/     # 输入路由与分流
│   ├── rag/         # RAG 接口规范
│   └── sandbox/     # 沙箱核心
├── tests/
├── docker/
└── README.md
