"""领域骨架生成器

使用大模型为新领域生成 State 树骨架和 L1 风险卡片。
生成结果需经人工审核后方可发布到平台。
"""

import json
from typing import Optional

from stateforge.providers.base import LLMProvider
from stateforge.domain.schemas import DomainDefinition

# ========== 骨架生成 Prompt ==========

_SKELETON_PROMPT = """你是一个领域建模专家。为以下领域生成项目确认树骨架和风险卡片。

## 领域信息
领域名称: {domain_name}
领域描述: {description}
参考项目: {references}

## 输出格式
返回以下 JSON:
{{
  "domain_id": "{domain_id}",
  "name": "{domain_name}",
  "description": "领域简要描述",
  "state_tree_skeleton": {{
    "root": {{
      "name": "项目名称",
      "level": "L1",
      "children": [
        {{
          "name": "模块名称",
          "level": "L1",
          "description": "模块描述",
          "children": [
            {{"name": "具体功能", "level": "L2", "description": "功能描述"}}
          ]
        }}
      ]
    }}
  }},
  "l1_cards": [
    {{
      "id": "risk_xxx",
      "trigger": ["关键词1", "关键词2"],
      "condition": "触发条件",
      "summary": "风险描述",
      "question_to_ask": "引导问题",
      "risk_level": "critical|high|medium|low",
      "type": "risk|compliance|cost"
    }}
  ],
  "required_certifications": ["资质1", "资质2"]
}}

## 设计规则
1. L1 节点 = 核心流程步骤（3-5 个）
2. L2 节点 = 具体选项（每个 L1 下 2-4 个）
3. L3 节点 = 自动填充项（每个 L1 下 0-2 个）
4. 风险卡片数量 ≥ 5 张
5. 使用中文"""


class DomainBuilder:
    """领域骨架生成器

    用大模型为新领域生成 State 树骨架、风险卡片和资质要求。

    使用示例:
        llm = OpenAIProvider()
        builder = DomainBuilder(llm)
        skeleton = await builder.generate_skeleton(
            domain_name="餐饮海报设计",
            domain_id="design/poster/food",
            references=[{"name": "火锅店海报", "summary": "需要突出食材和价格"}],
        )
    """

    def __init__(self, llm_provider: LLMProvider):
        """初始化领域构建器

        Args:
            llm_provider: LLM 提供者（推荐 GPT-4 或同级别模型）
        """
        self._llm = llm_provider

    async def generate_skeleton(
        self,
        domain_name: str,
        domain_id: str,
        description: str = "",
        references: Optional[list[dict]] = None,
    ) -> DomainDefinition:
        """为新领域生成 State 树骨架

        Args:
            domain_name: 领域名称（如 "餐饮海报设计"）
            domain_id: 领域 ID（如 "design/poster/food"）
            description: 领域描述
            references: 参考项目列表 [{"name": "...", "summary": "..."}]

        Returns:
            DomainDefinition: 领域定义（需人工审核后方可发布）

        Raises:
            ValueError: LLM 返回无效数据
        """
        if references is None:
            references = []

        # 构建参考项目摘要
        ref_text = "无"
        if references:
            ref_items = [
                f"- {r.get('name', 'N/A')}: {r.get('summary', '')}"
                for r in references[:5]
            ]
            ref_text = "\n".join(ref_items)

        prompt = _SKELETON_PROMPT.format(
            domain_name=domain_name,
            domain_id=domain_id,
            description=description or f"{domain_name}领域的典型项目",
            references=ref_text,
        )

        response = await self._llm.chat_json(
            [{"role": "user", "content": prompt}],
            temperature=0.7,
            max_tokens=4096,
        )

        return DomainDefinition(
            domain_id=response.get("domain_id", domain_id),
            name=response.get("name", domain_name),
            description=response.get("description", description),
            state_tree_skeleton=response.get("state_tree_skeleton", {}),
            l1_cards=response.get("l1_cards", []),
            l2_paradigms=response.get("l2_paradigms", []),
            required_certifications=response.get("required_certifications", []),
        )

    def validate_skeleton(self, definition: DomainDefinition) -> list[str]:
        """验证领域骨架的完整性

        Args:
            definition: 领域定义

        Returns:
            list[str]: 验证问题列表（空列表 = 通过验证）
        """
        issues: list[str] = []

        if not definition.domain_id:
            issues.append("缺少 domain_id")

        if not definition.name:
            issues.append("缺少 name")

        skeleton = definition.state_tree_skeleton
        if not skeleton or "root" not in skeleton:
            issues.append("缺少 state_tree_skeleton.root")
        else:
            root = skeleton["root"]
            if "name" not in root:
                issues.append("root 缺少 name")
            children = root.get("children", [])
            if len(children) < 2:
                issues.append("L1 节点数过少（建议 >= 2）")

        if len(definition.l1_cards) < 1:
            issues.append(f"风险卡片不足（当前 {len(definition.l1_cards)}，建议 >= 3）")

        return issues
