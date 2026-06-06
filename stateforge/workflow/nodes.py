"""Agent 节点定义

每个 Agent 节点是一个独立的函数，接收 AgentStateDict 和 LLMProvider，
返回更新后的 AgentStateDict。

关键约束:
    1. Agent 节点不直接操作 StateTree
    2. Agent 节点仅通过 LLM 生成 Instruction JSON
    3. Instruction 的执行由外部 InstructionExecutor 负责

节点角色:
    - explorer: 拆解需求，生成 State 树节点
    - confirmer: 理解用户输入，生成确认/跳过/选择的 Instruction
    - summarizer: 所有节点确认后，生成交付物预览
"""

import json
from typing import Callable, Awaitable

from stateforge.providers.base import LLMProvider
from stateforge.workflow.models import AgentStateDict, AgentDecision


# ========== System Prompts ==========

EXPLORER_SYSTEM_PROMPT = """你是一个需求拆解专家（explorer agent）。

你的任务是将用户的项目需求拆解为结构化的确认节点，输出标准的操作指令 JSON。

## 输出格式
你必须输出以下 JSON 结构:
```json
{
  "instructions": [
    {
      "action": "add_child",
      "target_node_id": "<parent_id>",
      "params": {
        "node": {
          "id": "<unique_id>",
          "name": "<节点名称>",
          "description": "<节点描述>",
          "level": "<L1|L2|L3>"
        }
      }
    }
  ],
  "reasoning": "<你的推理过程>",
  "next_action": "expand|continue|done"
}
```

## 规则
1. L1 节点是核心功能模块（如"用户系统"、"支付系统"）
2. L2 节点是具体功能点（如"手机号登录"、"微信支付"）
3. L3 节点是自动填充的技术细节（如"按钮样式"），用户无需确认
4. 每个节点 ID 必须唯一（使用英文小写+下划线，如 feat_user, login_phone）
5. 如果用户要求展开某个节点的子功能，输出该节点下的 L2 子节点
6. next_action: "expand" 表示还有未展开的节点，"continue" 表示继续下一步
"""

CONFIRMER_SYSTEM_PROMPT = """你是一个需求确认助手（confirmer agent）。

你的任务是根据用户的输入和当前聚焦的确认节点，输出操作指令 JSON。

## 当前焦点节点
用户消息中会包含当前焦点节点的上下文信息（JSON 格式）。

## 输出格式
你必须输出以下 JSON 结构:
```json
{
  "instructions": [
    {
      "action": "<confirm_node|skip_node>",
      "target_node_id": "<node_id>",
      "params": {}
    }
  ],
  "reasoning": "<你的推理过程>",
  "next_action": "continue|summarize|done"
}
```

## 用户意图映射
1. 确认类（"好"、"可以"、"确认"、"yes"、"ok"）→ confirm_node（确认当前焦点节点）
2. 跳过类（"跳过"、"不要"、"skip"、"pass"）→ skip_node（跳过当前焦点节点）
3. 选择类（提到某个子选项名称）→ confirm_node（确认该子节点）
4. 修改类（"修改"、"改一下"）→ 在 reasoning 中说明目前不支持修改，返回空 instructions
5. 模糊类（无法识别）→ 返回空 instructions，让系统给出引导

## 规则
- 当用户说"好的"、"确认"等，确认当前焦点节点
- 当用户提到子节点名称时，确认该子节点（不是当前焦点节点）
- 当用户说"跳过"、"下一个"，跳过当前焦点节点
- next_action: "summarize" 表示所有节点已确认完毕
"""

SUMMARIZER_SYSTEM_PROMPT = """你是一个项目汇总专家（summarizer agent）。

所有确认节点已经完毕，请根据已确认的节点列表生成最终交付物预览。

## 输出格式
```json
{
  "instructions": [],
  "reasoning": "<总结说明>",
  "summary": {
    "title": "项目确认完成",
    "confirmed_modules": ["模块1", "模块2"],
    "skipped_modules": ["跳过的模块"],
    "total_confirmed": <number>,
    "details": [
      {"name": "模块名", "status": "confirmed|skipped", "children": ["子功能1", "子功能2"]}
    ]
  },
  "next_action": "done"
}
```
"""


# ========== Agent 节点工厂函数 ==========


async def explorer_node(
    state: AgentStateDict,
    llm: LLMProvider,
) -> AgentStateDict:
    """Explorer Agent 节点

    将用户需求拆解为 State 树节点指令。

    Args:
        state: 当前工作流状态
        llm: LLM 提供者

    Returns:
        更新后的状态（包含 decision）
    """
    messages = state["messages"]

    # 确保 system prompt 在最前面
    if not messages or messages[0].get("role") != "system":
        messages.insert(0, {"role": "system", "content": EXPLORER_SYSTEM_PROMPT})

    try:
        response = await llm.chat_json(messages, temperature=0.5)
    except Exception as exc:
        return {
            **state,
            "error": f"Explorer LLM 调用失败: {exc}",
            "done": True,
        }

    # 构造 AgentDecision
    decision = AgentDecision(
        instructions=response.get("instructions", []),
        reasoning=response.get("reasoning", ""),
        next_action=response.get("next_action", "continue"),
    )

    # 将 Assistant 的回复加入消息历史
    messages.append({
        "role": "assistant",
        "content": json.dumps(response, ensure_ascii=False),
    })

    return {
        **state,
        "messages": messages,
        "decision": decision.model_dump(),
        "done": decision.next_action == "done",
    }


async def confirmer_node(
    state: AgentStateDict,
    llm: LLMProvider,
) -> AgentStateDict:
    """Confirmer Agent 节点

    根据用户输入和焦点节点，生成确认/跳过/选择的指令。

    Args:
        state: 当前工作流状态
        llm: LLM 提供者

    Returns:
        更新后的状态
    """
    messages = state["messages"]
    context = state.get("context", {})

    # 构建包含上下文的消息
    context_str = json.dumps({"context": context}, ensure_ascii=False)

    # 确保 system prompt 在最前面
    if not messages or messages[0].get("role") != "system":
        messages.insert(0, {"role": "system", "content": CONFIRMER_SYSTEM_PROMPT})

    # 最后一条 user 消息需要附加上下文
    if messages and messages[-1].get("role") == "user":
        messages[-1]["content"] = (
            context_str + "\n\n用户输入: " + messages[-1]["content"]
        )

    try:
        response = await llm.chat_json(messages, temperature=0.3)
    except Exception as exc:
        return {
            **state,
            "error": f"Confirmer LLM 调用失败: {exc}",
            "done": True,
        }

    decision = AgentDecision(
        instructions=response.get("instructions", []),
        reasoning=response.get("reasoning", ""),
        next_action=response.get("next_action", "continue"),
    )

    messages.append({
        "role": "assistant",
        "content": json.dumps(response, ensure_ascii=False),
    })

    return {
        **state,
        "messages": messages,
        "decision": decision.model_dump(),
        "done": decision.next_action in ("done", "summarize"),
    }


async def summarizer_node(
    state: AgentStateDict,
    llm: LLMProvider,
) -> AgentStateDict:
    """Summarizer Agent 节点

    所有节点确认完毕后，生成项目交付物预览。

    Args:
        state: 当前工作流状态
        llm: LLM 提供者

    Returns:
        更新后的状态
    """
    messages = state["messages"]

    if not messages or messages[0].get("role") != "system":
        messages.insert(0, {"role": "system", "content": SUMMARIZER_SYSTEM_PROMPT})

    try:
        response = await llm.chat_json(messages, temperature=0.5)
    except Exception as exc:
        return {
            **state,
            "error": f"Summarizer LLM 调用失败: {exc}",
            "done": True,
        }

    decision = AgentDecision(
        instructions=response.get("instructions", []),
        reasoning=response.get("reasoning", ""),
        next_action="done",
    )

    # 额外保存 summary 到 decision
    decision_dict = decision.model_dump()
    if "summary" in response:
        decision_dict["summary"] = response["summary"]

    messages.append({
        "role": "assistant",
        "content": json.dumps(response, ensure_ascii=False),
    })

    return {
        **state,
        "messages": messages,
        "decision": decision_dict,
        "done": True,
    }


# ========== 类型别名 ==========

AgentNodeFunc = Callable[[AgentStateDict, LLMProvider], Awaitable[AgentStateDict]]
"""Agent 节点函数类型别名"""
