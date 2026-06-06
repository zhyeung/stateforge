"""Agent 工作流模块

提供 LangGraph 驱动的 Agent 工作流编排，实现 Explorer → Confirmer → Summarizer 的完整流程。

约束:
    - Agent 节点不直接操作 StateTree
    - Agent 仅通过 LLM 生成 Instruction JSON
    - 所有 State 变更通过 InstructionExecutor + EventStore 执行

使用示例:
    from stateforge.providers import MockLLMProvider
    from stateforge.workflow import AgentWorkflow, make_initial_state

    llm = MockLLMProvider(role="confirmer")
    workflow = AgentWorkflow(llm)
    state = make_initial_state("project-1", "confirmer", "确认")
    result = await workflow.run(state)
"""

from stateforge.workflow.models import (
    AgentContext,
    AgentDecision,
    AgentStateDict,
    make_initial_state,
)
from stateforge.workflow.nodes import (
    explorer_node,
    confirmer_node,
    summarizer_node,
    EXPLORER_SYSTEM_PROMPT,
    CONFIRMER_SYSTEM_PROMPT,
    SUMMARIZER_SYSTEM_PROMPT,
)
from stateforge.workflow.graph import AgentWorkflow
from stateforge.workflow.loop import AgentLoop, LoopResult
from stateforge.workflow.agents import CompilerAgent, CompileResult

__all__ = [
    "AgentContext",
    "AgentDecision",
    "AgentStateDict",
    "make_initial_state",
    "explorer_node",
    "confirmer_node",
    "summarizer_node",
    "EXPLORER_SYSTEM_PROMPT",
    "CONFIRMER_SYSTEM_PROMPT",
    "SUMMARIZER_SYSTEM_PROMPT",
    "AgentWorkflow",
    "AgentLoop",
    "LoopResult",
    "CompilerAgent",
    "CompileResult",
]
