# StateForge - 产品需求文档 (PRD)

## 1. 产品定位
StateForge 是一个**基于确定性状态机的 Agent 工作流框架**。它用 State 树约束 AI 行为，算法优先，Agent 服务于流程而非主导流程。

## 2. 核心功能

### 2.1 State 树引擎
- **树形数据结构**：每个节点包含 id、name、description、status、level(L1/L2/L3)、children、constraints、metadata
- **状态枚举**：pending / in_progress / confirmed / skipped / outdated
- **遍历算法**：深度优先查找第一个 status=pending 且 level=L1/L2 的节点
- **状态传播**：所有子节点 confirmed → 自动确认父节点
- **冲突检测**：修改已确认节点时标记子树为 outdated
- **事件溯源**：所有状态变更记录为不可变事件流，当前状态是事件重放的结果
- **GitFlow 分支管理**：支持 main/feature/fix/tag，分支即指针，合并即事件重放

### 2.2 Agent 工作流编排
- **四角色 Agent**：Explorer(提问)、Architect(合规/可行性/成本)、Visualizer(流程图)、Compiler(交付物生成)
- **操作指令集**：Agent 不直接修改 State，只能通过 add_child / confirm_node / update_node / delete_node / batch_confirm 等指令操作
- **LangGraph 图定义**：START → Explorer → Architect → [Visualizer] → Compiler → END，高风险时回退循环
- **分层模型路由**：不同节点可绑定不同模型（便宜模型做确认，强模型做推理）

### 2.3 意图分类引擎
- **三级分类**：规则匹配(60-70%) → 轻量模型(20-25%) → 强模型兜底+澄清(5-10%)
- **意图类型**：confirm / skip / select_option / modify / new_feature / dispute / query_status / provide_material / vague
- **State 上下文感知**：同一文本在不同焦点节点下意图不同

### 2.4 输入路由层
- **多模态归一化**：文字/按钮/截图/链接/外部聊天记录 → 统一 UserIntent 对象
- **分流决策**：缓存/硬编码路径(60-80%) vs RAG+Agent 路径
- **三级缓存**：请求级(内存) → 语义缓存(向量库) → 静态缓存(Redis)

### 2.5 RAG 接口规范
- **三层 RAG**：L1 元数据(风险/法规)、L2 生成范式(蓝图/模板)、L0 原始语料(溯源)
- **检索接口**：search(collection, query, top_k) → List[Document]
- **确认层级映射**：RAG 卡片的 level 字段直接映射到 State 节点的确认层级

### 2.6 沙箱核心
- **State 树编辑器**：可视化拖拽节点、导入导出 JSON
- **对话模拟器**：手动模式 + 脚本模式，模拟客户交互
- **事件回放器**：播放/暂停/逐事件步进/跳转/差异对比
