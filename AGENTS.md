# StateForge - AI 开发规范

## 1. 代码风格
- Python 3.11+，所有函数强制类型注解
- 使用 Pydantic v2 定义所有数据结构
- 异步编程(async/await)，数据库操作用 async 驱动
- 遵循 PEP8，行宽 100 字符

## 2. 架构约束
- **确定性代码与 AI 代码严格分离**：state/ 目录禁止 import langgraph 或 openai
- **事件溯源不可绕过**：任何 State 变更必须通过 EventStore.append()，禁止直接修改 StateNode
- **Agent 不直接操作 State**：Agent 只输出操作指令，由 InstructionExecutor 执行
- **所有外部依赖通过抽象基类注入**：LLMProvider / VectorStore / StorageBackend / EventBus

## 3. 开发流程
- 分支策略：main 保持稳定，feature/xxx 做功能开发
- 提交规范：`feat:` / `fix:` / `docs:` / `refactor:` / `test:` / `chore:`
- 每个 PR 必须包含对应单元测试

## 4. 测试要求
- State 引擎、事件溯源：100% 单元测试覆盖
- 意图分类规则层：覆盖所有意图类型的测试用例
- Agent 工作流：每个 Agent 节点独立可测，注入 Mock LLMProvider

## 5. 禁止事项
- 禁止在 state/ 包内调用任何 LLM 或向量库
- 禁止硬编码 API Key 或数据库密码（必须走环境变量）
- 禁止绕过 EventStore 直接修改 ProjectState
- 禁止在 Agent Prompt 中硬编码具体模型名

## 6. 依赖管理
- 核心依赖：langgraph, openai, qdrant-client, fastapi, pydantic, asyncpg, redis
- 开发依赖：pytest, pytest-asyncio, pytest-cov, ruff, mypy
- 禁止依赖：langchain（已决定不用）
