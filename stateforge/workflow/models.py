"""Agent 工作流状态模型

定义 LangGraph 工作流的 AgentState（共享状态），
确保 Agent 节点间传递的数据结构类型安全。

Agent 不直接操作 StateTree，只输出 Instruction 列表。
InstructionExecutor 负责执行指令并记录事件。
"""

from typing import Annotated, Optional, TypedDict

from pydantic import BaseModel, Field


class AgentContext(BaseModel):
    """Agent 执行上下文

    包含当前工作流所需的全部上下文信息。

    Attributes:
        project_id: 项目 ID
        focus_node_id: 当前的焦点节点 ID（None 表示无焦点节点）
        focus_node_name: 焦点节点名称
        focus_node_description: 焦点节点描述
        children_options: 焦点节点的子节点选项列表
        confirmed_count: 已确认节点数
        total_count: 可确认节点总数
        conversation_history: 对话历史摘要
    """

    project_id: str
    focus_node_id: Optional[str] = None
    focus_node_name: Optional[str] = None
    focus_node_description: Optional[str] = None
    children_options: list[dict] = Field(default_factory=list)
    confirmed_count: int = 0
    total_count: int = 0
    conversation_history: list[str] = Field(default_factory=list)


class AgentDecision(BaseModel):
    """Agent 决策结果

    每个 Agent 节点执行后的输出，包含：
    1. instructions: 要执行的操作指令列表
    2. reasoning: Agent 的推理过程（可解释性）
    3. next_action: 建议的下一个动作
    """

    instructions: list[dict] = Field(default_factory=list)
    """操作指令列表 [{\"action\": \"confirm_node\", \"target_node_id\": \"...\", \"params\": {}}]"""

    reasoning: str = ""
    """Agent 的推理过程描述"""

    next_action: str = ""
    """建议的下一个工作流步骤（如 \"continue\", \"expand\", \"summarize\", \"done\"）"""


# ========== LangGraph TypedDict State ==========

# 注意：LangGraph State 使用 TypedDict 而不是 Pydantic，
# 以确保与 LangGraph 的 StateGraph API 兼容。


class AgentStateDict(TypedDict, total=False):
    """Agent 工作流共享状态（LangGraph TypedDict）

    Attributes:
        messages: 对话消息历史 [{\"role\": \"...\", \"content\": \"...\"}]
        context: 当前执行上下文
        decision: 最新的 Agent 决策
        error: 错误信息（如果有）
        done: 工作流是否已完成
    """

    messages: list[dict[str, str]]
    context: dict
    decision: dict
    error: str
    done: bool


def make_initial_state(
    project_id: str,
    system_prompt: str,
    user_input: str,
    context: Optional[AgentContext] = None,
) -> AgentStateDict:
    """创建 Agent 工作流的初始状态

    Args:
        project_id: 项目 ID
        system_prompt: System prompt（定义 Agent 角色）
        user_input: 用户输入文本
        context: 可选的 Agent 上下文

    Returns:
        AgentStateDict: 初始状态
    """
    ctx = context or AgentContext(project_id=project_id)

    return AgentStateDict(
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_input},
        ],
        context=ctx.model_dump(),
        decision={},
        error="",
        done=False,
    )
