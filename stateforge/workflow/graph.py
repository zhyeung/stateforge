"""Agent 工作流编排器

使用 LangGraph 构建 Agent 状态图，编排 Explorer → Confirmer → Summarizer 的工作流。

架构:
    用户输入 → [路由] → explorer / confirmer / summarizer
    Agent 节点输出 Instruction → 外部 Execution Loop 执行指令

图结构:
    START → router → {
        explorer   → confirmer_node → END
        confirmer  → END
        summarizer → END
    }

注意:
    LangGraph StateGraph 构建在 stateforge/workflow/ 模块中，
    此模块可以 import langgraph（属于 AI 代码层）。
    state/ 目录仍然禁止 import langgraph。
"""

from typing import Optional

from stateforge.providers.base import LLMProvider
from stateforge.workflow.models import AgentStateDict, make_initial_state
from stateforge.workflow.nodes import (
    explorer_node,
    confirmer_node,
    summarizer_node,
)


class AgentWorkflow:
    """Agent 工作流编排器

    管理 LangGraph 状态图的生命周期，为外部调用提供简洁接口。

    使用示例:
        from stateforge.providers import MockLLMProvider
        from stateforge.workflow import AgentWorkflow

        llm = MockLLMProvider(role="explorer")
        workflow = AgentWorkflow(llm)

        state = make_initial_state("project-1", "explorer", "用户系统+支付")
        result = await workflow.run(state)
        print(result["decision"])
    """

    def __init__(self, llm: LLMProvider):
        """初始化工作流编排器

        Args:
            llm: LLM 提供者（由外部注入）
        """
        self._llm = llm
        self._graph = self._build_graph()

    def _build_graph(self):
        """构建 LangGraph 状态图

        创建 explorer / confirmer / summarizer 三个节点的图，
        并配置路由逻辑。

        Returns:
            编译后的 LangGraph StateGraph，如果 langgraph 不可用则返回 None
        """
        try:
            from langgraph.graph import StateGraph, END  # type: ignore

            workflow = StateGraph(AgentStateDict)

            # 注册节点
            workflow.add_node("explorer", self._explorer_wrapper)
            workflow.add_node("confirmer", self._confirmer_wrapper)
            workflow.add_node("summarizer", self._summarizer_wrapper)

            # 路由：根据状态中的 role 决定使用哪个 Agent
            workflow.set_conditional_entry_point(
                self._route,
                {
                    "explorer": "explorer",
                    "confirmer": "confirmer",
                    "summarizer": "summarizer",
                },
            )

            # 节点间连接
            workflow.add_edge("explorer", END)
            workflow.add_edge("confirmer", END)
            workflow.add_edge("summarizer", END)

            return workflow.compile()

        except ImportError:
            # LangGraph 未安装，返回 None（回退到简单的顺序调用）
            return None

    async def run(self, state: AgentStateDict) -> AgentStateDict:
        """运行工作流

        优先使用 LangGraph，不可用时回退到简单的顺序调用。

        Args:
            state: 初始状态

        Returns:
            最终状态（包含 AgentDecision）
        """
        if self._graph is not None:
            return await self._run_langgraph(state)
        else:
            return await self._run_fallback(state)

    async def run_node(
        self, state: AgentStateDict, role: str
    ) -> AgentStateDict:
        """运行单个 Agent 节点

        Args:
            state: 当前状态
            role: Agent 角色（explorer / confirmer / summarizer）

        Returns:
            更新后的状态
        """
        if role == "explorer":
            return await explorer_node(state, self._llm)
        elif role == "confirmer":
            return await confirmer_node(state, self._llm)
        elif role == "summarizer":
            return await summarizer_node(state, self._llm)
        else:
            return {
                **state,
                "error": f"Unknown agent role: {role}",
                "done": True,
            }

    async def _run_langgraph(self, state: AgentStateDict) -> AgentStateDict:
        """通过 LangGraph 运行工作流"""
        result = await self._graph.ainvoke(state)  # type: ignore
        return result

    async def _run_fallback(self, state: AgentStateDict) -> AgentStateDict:
        """回退方案：顺序运行 Agent 节点

        根据状态中的 system prompt 判断 Agent 角色。
        """
        messages = state.get("messages", [])
        system_prompt = messages[0]["content"] if messages else ""

        if "explorer" in system_prompt.lower():
            return await explorer_node(state, self._llm)
        elif "summarizer" in system_prompt.lower():
            return await summarizer_node(state, self._llm)
        else:
            return await confirmer_node(state, self._llm)

    # ========== 路由逻辑 ==========

    def _route(self, state: AgentStateDict) -> str:
        """决定使用哪个 Agent 节点

        Args:
            state: 当前状态

        Returns:
            Agent 角色名称
        """
        messages = state.get("messages", [])
        system_prompt = messages[0]["content"] if messages else ""

        if "explorer" in system_prompt.lower():
            return "explorer"
        elif "summarizer" in system_prompt.lower():
            return "summarizer"
        else:
            return "confirmer"

    # ========== 节点包装器（供 LangGraph 使用）==========

    async def _explorer_wrapper(self, state: AgentStateDict) -> AgentStateDict:
        """LangGraph 兼容的 explorer 包装器"""
        return await explorer_node(state, self._llm)

    async def _confirmer_wrapper(self, state: AgentStateDict) -> AgentStateDict:
        """LangGraph 兼容的 confirmer 包装器"""
        return await confirmer_node(state, self._llm)

    async def _summarizer_wrapper(self, state: AgentStateDict) -> AgentStateDict:
        """LangGraph 兼容的 summarizer 包装器"""
        return await summarizer_node(state, self._llm)
