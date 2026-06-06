# StateForge - Sprint 1 任务规格

## Sprint 1 目标
实现 State 引擎核心 + 事件溯源 + 意图分类规则层，用硬编码数据跑通最小闭环。

## 任务列表

### S1-1: State 树核心数据结构
- [ ] 实现 `StateNode` Pydantic 模型
- [ ] 实现 `StateTree` 类：遍历算法(find_next_focus)、状态传播(auto_confirm_parent)
- [ ] 单元测试：确认节点状态流转、子节点全确认后父节点自动确认

### S1-2: 事件溯源引擎
- [ ] 实现 `StateEvent` Pydantic 模型
- [ ] 实现 `EventStore` 类：append(追加事件)、replay(重放重建状态)
- [ ] 实现 `ProjectState` 类：当前状态是事件流重放的结果
- [ ] 单元测试：追加事件后重放验证状态正确

### S1-3: 意图分类规则层
- [ ] 实现关键词匹配规则集(confirm/skip/query_status)
- [ ] 实现选项匹配(匹配当前节点子节点名称)
- [ ] 实现 `IntentClassifier` 类：classify(text, focus_node) → IntentResult
- [ ] 单元测试：覆盖确认/跳过/选择/询问/模糊 5 类场景

### S1-4: 操作指令集
- [ ] 定义指令枚举：add_child / confirm_node / update_node / delete_node / batch_confirm
- [ ] 实现 `InstructionExecutor`：接收指令，调用 StateTree 方法，记录事件
- [ ] 单元测试：每个指令执行后 State 和 Event 都正确

### S1-5: 沙箱骨架
- [ ] FastAPI 应用骨架 + WebSocket 端点
- [ ] 硬编码示例 State 树(微信商城)
- [ ] 前端对话窗口 + 确认卡片组件(uni-app)
- [ ] 端到端测试：手动对话验证完整确认流

## Sprint 1 完成标准
- 用硬编码 State 树跑通：创建项目 → 逐节点确认 → 最终交付物预览
- 所有事件可回放，可回溯任意时刻状态
- 意图分类规则层准确率 > 85%（在预定义测试集上）
