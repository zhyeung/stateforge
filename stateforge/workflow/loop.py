"""Agent 执行循环

连接 Agent 工作流（LLM → Instruction）和 State 引擎（InstructionExecutor → EventStore）。

运转流程:
    1. 收到用户输入
    2. Agent 节点生成 Instruction
    3. InstructionExecutor 执行指令（修改 StateTree + 记录事件）
    4. 返回下一个聚焦节点给用户

这是 StateForge 的核心闭环：用户 ↔ Agent ↔ State 引擎
"""

from typing import Optional

from stateforge.events.models import StateEvent
from stateforge.events.store import EventStore
from stateforge.instruction.executor import InstructionExecutor
from stateforge.instruction.models import Instruction
from stateforge.providers.base import LLMProvider
from stateforge.state.tree import StateTree
from stateforge.workflow.agents.compiler import CompileResult
from stateforge.workflow.graph import AgentWorkflow
from stateforge.workflow.models import (
    AgentContext,
    AgentDecision,
    make_initial_state,
)
from stateforge.workflow.nodes import (
    CONFIRMER_SYSTEM_PROMPT,
    EXPLORER_SYSTEM_PROMPT,
    SUMMARIZER_SYSTEM_PROMPT,
)


class AgentLoop:
    """Agent 执行循环

    将 LLM 驱动的 Agent 工作流与确定性 State 引擎连接起来。

    使用示例:
        loop = AgentLoop(
            state_tree=tree,
            event_store=store,
            executor=executor,
            llm=mock_llm,
            project_id="project-1",
        )

        result = await loop.chat("请帮我确认用户系统功能")
        print(result.next_focus)  # 下一个需要确认的节点
    """

    def __init__(
        self,
        state_tree: StateTree,
        event_store: EventStore,
        executor: InstructionExecutor,
        llm: LLMProvider,
        project_id: str,
    ):
        """初始化执行循环

        Args:
            state_tree: 状态树
            event_store: 事件存储
            executor: 指令执行器
            llm: LLM 提供者
            project_id: 项目 ID
        """
        self._tree = state_tree
        self._event_store = event_store
        self._executor = executor
        self._llm = llm
        self._project_id = project_id
        self._workflow = AgentWorkflow(llm)
        self._conversation_history: list[dict[str, str]] = []

    # ========== 公开接口 ==========

    async def chat(self, user_input: str) -> "LoopResult":
        """处理用户输入，执行完整的 Agent → Instruction → State 闭环

        Args:
            user_input: 用户输入文本

        Returns:
            LoopResult: 包含执行结果和下个焦点节点
        """
        # 1. 获取当前焦点节点
        focus = self._tree.find_next_focus()

        # 2. 构建 Agent 上下文
        context = self._build_context(focus)

        # 3. 决定 Agent 角色
        if focus is None:
            # 所有节点已确认，进入 summarizer
            role = "summarizer"
            system_prompt = SUMMARIZER_SYSTEM_PROMPT
        elif self._conversation_history:
            # 有对话历史 → confirmer
            role = "confirmer"
            system_prompt = CONFIRMER_SYSTEM_PROMPT
        else:
            # 首次对话 → explorer（理解项目并拆解需求）
            role = "confirmer"
            system_prompt = CONFIRMER_SYSTEM_PROMPT

        # 4. 构建 Agent 工作流状态
        state = make_initial_state(
            project_id=self._project_id,
            system_prompt=system_prompt,
            user_input=user_input,
            context=context,
        )

        # 5. 运行 Agent 节点
        state = await self._workflow.run_node(state, role)

        # 6. 提取 AgentDecision
        if state.get("error"):
            return LoopResult(
                messages=[f"Agent 错误: {state['error']}"],
                next_focus=self._build_focus_dict(self._tree.find_next_focus()),
                events=[],
            )

        decision = AgentDecision(**state.get("decision", {}))

        # 7. 执行 Instruction
        events = await self._execute_instructions(decision.instructions)

        # 8. 更新对话历史
        self._conversation_history.append(
            {"role": "user", "content": user_input}
        )
        self._conversation_history.append(
            {"role": "assistant", "content": decision.reasoning}
        )

        # 9. 获取下一个焦点节点
        next_focus = self._tree.find_next_focus()

        # 10. 构建响应消息
        messages = self._build_response_messages(decision, next_focus)

        return LoopResult(
            messages=messages,
            next_focus=self._build_focus_dict(next_focus),
            reasoning=decision.reasoning,
            events=events,
            done=next_focus is None,
            summary=state.get("decision", {}).get("summary"),
        )

    async def explore(self, project_description: str) -> "LoopResult":
        """Explorer 模式：拆解项目需求为 State 树节点

        Args:
            project_description: 项目描述

        Returns:
            LoopResult
        """
        context = AgentContext(project_id=self._project_id)

        state = make_initial_state(
            project_id=self._project_id,
            system_prompt=EXPLORER_SYSTEM_PROMPT,
            user_input=project_description,
            context=context,
        )

        state = await self._workflow.run_node(state, "explorer")

        if state.get("error"):
            return LoopResult(
                messages=[f"Explorer 错误: {state['error']}"],
                next_focus=None,
                events=[],
            )

        decision = AgentDecision(**state.get("decision", {}))
        events = await self._execute_instructions(decision.instructions)

        next_focus = self._tree.find_next_focus()

        return LoopResult(
            messages=[decision.reasoning],
            next_focus=self._build_focus_dict(next_focus),
            reasoning=decision.reasoning,
            events=events,
        )

    async def summarize(self) -> "LoopResult":
        """Summarizer 模式：生成交付物预览

        Returns:
            LoopResult
        """
        context = self._build_context(None)

        state = make_initial_state(
            project_id=self._project_id,
            system_prompt=SUMMARIZER_SYSTEM_PROMPT,
            user_input="请生成项目交付物预览",
            context=context,
        )

        state = await self._workflow.run_node(state, "summarizer")

        if state.get("error"):
            return LoopResult(
                messages=[f"Summarizer 错误: {state['error']}"],
                next_focus=None,
                events=[],
            )

        decision_dict = state.get("decision", {})
        summary = decision_dict.get("summary")

        return LoopResult(
            messages=["所有节点已确认完毕。"],
            reasoning=decision_dict.get("reasoning", ""),
            events=[],
            done=True,
            summary=summary,
        )

    async def compile(self, domain: str = "software") -> CompileResult:
        """Compiler 模式：从 State 树生成交付物文档

        当所有 L1/L2 节点确认完毕后，生成《软件功能规格书》Markdown。

        Args:
            domain: 领域（software / design / poster）

        Returns:
            CompileResult: 包含完整 Markdown 的编译结果
        """
        from stateforge.workflow.agents.compiler import CompilerAgent
        compiler = CompilerAgent(llm_provider=self._llm)
        result = await compiler.compile(self._tree, domain=domain)

        return result

    # ========== 内部方法 ==========

    def _build_context(self, focus) -> AgentContext:
        """根据当前焦点节点构建 Agent 上下文

        Args:
            focus: 焦点节点（可以是 StateNode 或 None）

        Returns:
            AgentContext
        """
        if focus is None:
            return AgentContext(project_id=self._project_id)

        children = [
            {"id": c.id, "name": c.name, "description": c.description}
            for c in focus.children
        ]

        return AgentContext(
            project_id=self._project_id,
            focus_node_id=focus.id,
            focus_node_name=focus.name,
            focus_node_description=focus.description,
            children_options=children,
            conversation_history=[m["content"] for m in self._conversation_history],
        )

    async def _execute_instructions(
        self, instructions: list[dict]
    ) -> list[StateEvent]:
        """执行指令列表

        将 LLM 输出的 JSON 指令转换为 Instruction 对象，
        通过 InstructionExecutor 执行并记录事件。

        Args:
            instructions: [{"action": "...", "target_node_id": "...", "params": {}}]

        Returns:
            list[StateEvent]: 生成的事件列表
        """
        events: list[StateEvent] = []

        for inst_dict in instructions:
            try:
                instruction = Instruction(
                    action=inst_dict["action"],
                    target_node_id=inst_dict.get("target_node_id", ""),
                    params=inst_dict.get("params", {}),
                )
                event = await self._executor.execute(instruction, actor="agent")
                events.append(event)
            except Exception as exc:
                # 指令执行失败时记录错误事件
                error_event = StateEvent(
                    project_id=self._project_id,
                    actor="agent",
                    event_type="node_updated",
                    payload={
                        "node_id": inst_dict.get("target_node_id", ""),
                        "action": inst_dict.get("action", ""),
                        "error": str(exc),
                    },
                )
                await self._event_store.append(error_event)
                events.append(error_event)

        return events

    def _build_focus_dict(self, focus) -> Optional[dict]:
        """将焦点节点转为字典"""
        if focus is None:
            return None

        return {
            "id": focus.id,
            "name": focus.name,
            "description": focus.description,
            "level": focus.level,
            "status": focus.status,
            "children": [
                {"id": c.id, "name": c.name, "description": c.description}
                for c in focus.children
            ],
        }

    def _build_response_messages(
        self, decision: AgentDecision, next_focus
    ) -> list[str]:
        """构建面向用户的响应消息"""
        messages = []

        if decision.reasoning:
            messages.append(decision.reasoning)

        if next_focus:
            messages.append(
                f"下一个确认项：「{next_focus.name}」- {next_focus.description}"
            )

        return messages


# ========== 结果模型 ==========


class LoopResult:
    """AgentLoop 执行结果

    Attributes:
        messages: 面向用户的响应消息列表
        next_focus: 下一个聚焦节点（字典）
        reasoning: Agent 推理过程
        events: 产生的事件列表
        done: 所有节点是否已确认完毕
        summary: 最终交付物预览（done=True 时）
    """

    def __init__(
        self,
        messages: list[str],
        next_focus: Optional[dict] = None,
        reasoning: str = "",
        events: Optional[list[StateEvent]] = None,
        done: bool = False,
        summary: Optional[dict] = None,
    ):
        self.messages = messages
        self.next_focus = next_focus
        self.reasoning = reasoning
        self.events = events or []
        self.done = done
        self.summary = summary

    def __repr__(self) -> str:
        return (
            f"LoopResult(done={self.done}, messages={len(self.messages)}, "
            f"events={len(self.events)})"
        )
