"""Compiler Agent

交付物生成器。当所有 L1/L2 节点确认完毕后，Compiler 遍历 State 树，
填充交付物模板，生成《软件功能规格书》或《设计简报》Markdown。

核心流程:
    1. 遍历 State 树，收集 confirmed / pending 节点
    2. 填充模板的数据章节（层级列表、表格）
    3. 调 LLM 润色叙事章节（项目概述、用户故事）
    4. 返回完整 Markdown 文档
"""

from datetime import datetime, timezone
from typing import Optional

from stateforge.providers.base import LLMProvider
from stateforge.state.models import StateNode
from stateforge.state.tree import StateTree

# ========== 用户故事生成 Prompt ==========

_USER_STORY_PROMPT = """你是一个软件需求分析师。为以下功能生成标准用户故事。

## 用户故事格式
作为 [角色]，我希望 [功能]，以便 [价值]。

## 验收标准（Given-When-Then）
- Given [前置条件]
- When [操作]
- Then [预期结果]

## 功能信息
功能名称: {feature_name}
功能描述: {feature_description}
所属模块: {parent_name}
确认层级: {level}

## 要求
1. 生成 1-2 个用户故事
2. 每个故事包含 2-3 条验收标准
3. 使用中文
4. 返回 JSON: {{"stories": [{{"role": "...", "want": "...", "value": "...", "acceptance_criteria": ["Given...", "When...", "Then..."]}}]}}
"""

_PROJECT_OVERVIEW_PROMPT = """你是一个项目概述撰写专家。根据以下信息撰写项目概述（250-350 字）。

项目名称: {project_name}
项目描述: {project_description}
已确认模块: {confirmed_modules}

要求:
1. 1-2 段概述项目背景和目标
2. 列出核心功能模块（3-6 个）
3. 专业、简洁、面向客户
4. 返回 JSON: {{"overview": "...", "core_modules": ["..."]}}
"""


class CompileResult:
    """编译结果

    Attributes:
        markdown: 完整交付物 Markdown 内容
        title: 文档标题
        section_count: 章节数量
        confirmed_count: 已确认节点数
        pending_count: 待确认节点数
        snapshot_id: 快照版本 ID
    """

    def __init__(
        self,
        markdown: str,
        title: str = "",
        section_count: int = 0,
        confirmed_count: int = 0,
        pending_count: int = 0,
        snapshot_id: str = "",
    ):
        self.markdown = markdown
        self.title = title
        self.section_count = section_count
        self.confirmed_count = confirmed_count
        self.pending_count = pending_count
        self.snapshot_id = snapshot_id

    def __repr__(self) -> str:
        return (
            f"CompileResult(title={self.title}, "
            f"confirmed={self.confirmed_count}, "
            f"pending={self.pending_count})"
        )


class CompilerAgent:
    """Compiler Agent — 交付物生成器

    从 State 树编译交付物文档。

    使用示例:
        compiler = CompilerAgent(llm)
        result = await compiler.compile(state_tree, domain="software")
        print(result.markdown)  # 完整的规格书 Markdown
    """

    # 软件功能规格书模板（以 JSON 结构组织，最后渲染为 Markdown）
    TEMPLATE_SECTIONS = [
        "project_overview",      # LLM 润色
        "roles_table",           # 直接提取
        "features_hierarchy",    # 直接提取（树→层级列表）
        "user_stories",          # LLM 生成
        "acceptance_criteria",   # 混合：confirmed 节点 + 模板
        "flow_diagrams",         # 直接提取 Mermaid
        "risks_and_constraints", # RAG 卡片
        "cost_estimation",       # 直接提取
        "pending_items",         # 直接提取（非 confirmed 节点）
        "version_info",          # 元数据
    ]

    def __init__(
        self,
        llm_provider: Optional[LLMProvider] = None,
    ):
        """初始化 Compiler Agent

        Args:
            llm_provider: 可选的 LLM Provider（LLM 章节为空时用兜底文本）
        """
        self._llm = llm_provider

    async def compile(
        self,
        state_tree: StateTree,
        domain: str = "software",
        project_name: str = "",
    ) -> CompileResult:
        """从 State 树编译交付物文档

        Args:
            state_tree: 状态树
            domain: 领域（software / design / poster / renovation）
            project_name: 项目名称（默认从根节点获取）

        Returns:
            CompileResult: 编译结果（含完整 Markdown）
        """
        root = state_tree.root

        # 0. 收集节点数据
        confirmed_nodes = self._collect_nodes(root, statuses={"confirmed"})
        pending_nodes = self._collect_nodes(root, statuses={"pending", "in_progress", "skipped"})
        all_l1_l2_confirmed = self._collect_nodes(
            root, statuses={"confirmed"}, level_filter={"L1", "L2"}
        )

        project_name = project_name or root.name
        project_desc = root.description

        # 1. 构建各章节
        sections: dict[str, str] = {}

        # 1.1 项目概述（LLM 润色）
        sections["project_overview"] = await self._build_project_overview(
            project_name, project_desc, [n.name for n in all_l1_l2_confirmed]
        )

        # 1.2 角色定义
        sections["roles_table"] = self._build_roles_table(confirmed_nodes)

        # 1.3 功能层级列表
        sections["features_hierarchy"] = self._build_features_hierarchy(root)

        # 1.4 用户故事（LLM 生成）
        sections["user_stories"] = await self._build_user_stories(confirmed_nodes)

        # 1.5 验收标准
        sections["acceptance_criteria"] = self._build_acceptance_criteria(confirmed_nodes)

        # 1.6 流程图
        sections["flow_diagrams"] = self._build_flow_diagrams(confirmed_nodes)

        # 1.7 风险与约束
        sections["risks_and_constraints"] = self._build_risks_section(confirmed_nodes)

        # 1.8 成本预估
        sections["cost_estimation"] = self._build_cost_section(confirmed_nodes)

        # 1.9 待确认项
        sections["pending_items"] = self._build_pending_section(pending_nodes)

        # 1.10 版本信息
        now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        snapshot_id = f"snap_{int(datetime.now(timezone.utc).timestamp())}"
        sections["version_info"] = f"""| 项目 | 值 |
|------|------|
| 生成时间 | {now} |
| 快照版本 | {snapshot_id} |
| 项目名称 | {project_name} |
| 领域 | {domain} |
| 已确认节点 | {len(confirmed_nodes)} |
| 待确认节点 | {len(pending_nodes)} |"""

        # 2. 渲染 Markdown
        markdown = self._render_markdown(
            title=f"{project_name} - 软件功能规格书",
            sections=sections,
        )

        return CompileResult(
            markdown=markdown,
            title=f"{project_name} - 软件功能规格书",
            section_count=len(sections),
            confirmed_count=len(confirmed_nodes),
            pending_count=len(pending_nodes),
            snapshot_id=snapshot_id,
        )

    # ========== 节点收集 ==========

    def _collect_nodes(
        self,
        node: StateNode,
        statuses: set[str],
        level_filter: Optional[set[str]] = None,
    ) -> list[StateNode]:
        """递归收集符合条件的节点

        Args:
            node: 起始节点
            statuses: 状态过滤集合
            level_filter: 层级过滤集合（可选，None 表示不过滤层级）

        Returns:
            list[StateNode]: 符合条件的节点列表
        """
        result: list[StateNode] = []

        # L3 节点统一跳过（不在交付物中出现）
        if node.level == "L3":
            return result

        if node.status in statuses:
            if level_filter is None or node.level in level_filter:
                result.append(node)

        for child in node.children:
            result.extend(self._collect_nodes(child, statuses, level_filter))

        return result

    # ========== 章节构建 ==========

    async def _build_project_overview(
        self, name: str, description: str, modules: list[str]
    ) -> str:
        """构建项目概述章节"""
        if self._llm:
            try:
                prompt = _PROJECT_OVERVIEW_PROMPT.format(
                    project_name=name,
                    project_description=description,
                    confirmed_modules=", ".join(modules) if modules else "无",
                )
                response = await self._llm.chat_json(
                    [{"role": "user", "content": prompt}],
                    temperature=0.5,
                )
                overview = response.get("overview", "")
                if overview:
                    return f"## 1. 项目概述\n\n{overview}\n"
            except Exception:
                pass

        # LLM 不可用时的兜底
        modules_text = "\n".join(f"- {m}" for m in modules) if modules else "- 暂无"
        return f"""## 1. 项目概述

{description}

### 核心功能模块
{modules_text}
"""

    async def _build_user_stories(self, nodes: list[StateNode]) -> str:
        """为用户故事章节生成 LLM 内容"""
        stories_md = "## 4. 用户故事\n\n"

        # 只对 L2 节点生成用户故事（L1 是模块太宏观）
        l2_nodes = [n for n in nodes if n.level == "L2"]

        if not l2_nodes:
            stories_md += "_暂无已确认的 L2 功能节点。_\n"
            return stories_md

        if self._llm:
            for node in l2_nodes:
                parent_name = "根模块"
                # 获取父节点名（通过遍历根节点查找）
                parent_name = self._find_parent_name(node.id) or parent_name

                try:
                    prompt = _USER_STORY_PROMPT.format(
                        feature_name=node.name,
                        feature_description=node.description,
                        parent_name=parent_name,
                        level=node.level,
                    )
                    response = await self._llm.chat_json(
                        [{"role": "user", "content": prompt}],
                        temperature=0.5,
                    )
                    story_data = response.get("stories", [])
                    if story_data:
                        stories_md += f"### {node.name}\n\n"
                        for i, story in enumerate(story_data, 1):
                            stories_md += (
                                f"**US-{node.id}-{i}**："
                                f"作为 {story.get('role', '用户')}，"
                                f"我希望 {story.get('want', '实现该功能')}，"
                                f"以便 {story.get('value', '提升体验')}。\n\n"
                            )
                            ac = story.get("acceptance_criteria", [])
                            if ac:
                                for item in ac:
                                    stories_md += f"- {item}\n"
                                stories_md += "\n"
                except Exception:
                    stories_md += self._fallback_story(node)

            return stories_md

        # 无 LLM：兜底用户故事
        for node in l2_nodes:
            stories_md += self._fallback_story(node)

        return stories_md

    def _fallback_story(self, node: StateNode) -> str:
        """无 LLM 时的兜底用户故事模板"""
        return (
            f"### {node.name}\n\n"
            f"**US-{node.id}-1**：作为用户，我希望使用「{node.name}」功能，"
            f"以便完成 {node.description}。\n\n"
            f"- Given 用户已登录系统\n"
            f"- When 用户使用「{node.name}」功能\n"
            f"- Then 功能正常运行并满足需求\n\n"
        )

    def _build_roles_table(self, nodes: list[StateNode]) -> str:
        """构建角色定义章节（从 type: role 的子树提取）"""
        md = "## 2. 角色定义\n\n"
        md += "| 角色 | 说明 |\n|------|------|\n"

        # 从节点元数据中查找角色定义
        roles_found = False
        for node in nodes:
            role = node.metadata.get("role")
            if role:
                md += f"| {role} | {node.description[:100]} |\n"
                roles_found = True

        if not roles_found:
            md += "| 普通用户 | 使用系统核心功能的终端用户 |\n"
            md += "| 管理员 | 管理系统配置和用户数据的管理员 |\n"

        return md + "\n"

    def _build_features_hierarchy(self, root: StateNode) -> str:
        """构建功能层级列表（树 → Markdown 缩进列表）"""
        md = "## 3. 功能列表\n\n"
        md += self._render_node_hierarchy(root, indent=0)
        return md + "\n"

    def _render_node_hierarchy(self, node: StateNode, indent: int) -> str:
        """递归渲染节点层级（跳过 L3 节点）"""
        if node.level == "L3":
            return ""

        prefix = "  " * indent + "- "
        status_mark = {
            "confirmed": "✅",
            "pending": "⏳",
            "in_progress": "🔄",
            "skipped": "⏭️",
            "outdated": "❌",
        }.get(node.status, "")

        result = f"{prefix}{status_mark} **{node.name}** ({node.level})"
        if node.description:
            result += f" — {node.description[:80]}"
        result += "\n"

        for child in node.children:
            result += self._render_node_hierarchy(child, indent + 1)

        return result

    def _build_acceptance_criteria(self, nodes: list[StateNode]) -> str:
        """构建验收标准章节"""
        md = "## 5. 验收标准\n\n"

        l2_nodes = [n for n in nodes if n.level == "L2"]
        if not l2_nodes:
            md += "_暂无已确认的验收标准项。_\n"
            return md

        md += "| 功能 | 验收标准 | 来源 |\n|------|----------|------|\n"
        for node in l2_nodes:
            ac = node.metadata.get("acceptance_criteria", "")
            source = "用户确认" if node.status == "confirmed" else "待确认"
            if ac:
                md += f"| {node.name} | {ac[:100]} | {source} |\n"
            else:
                md += f"| {node.name} | 功能正常可用，满足 {node.description[:50]} | {source} |\n"

        return md + "\n"

    def _build_flow_diagrams(self, nodes: list[StateNode]) -> str:
        """构建流程图章节（提取 Mermaid 代码）"""
        md = "## 6. 流程说明\n\n"

        diagrams_found = False
        for node in nodes:
            mermaid = node.metadata.get("mermaid", "")
            if mermaid:
                md += f"### {node.name}\n\n```mermaid\n{mermaid}\n```\n\n"
                diagrams_found = True

        if not diagrams_found:
            md += "_暂无流程图。可在节点 metadata.mermaid 中添加 Mermaid 流程图代码。_\n"

        return md

    def _build_risks_section(self, nodes: list[StateNode]) -> str:
        """构建风险与约束章节"""
        md = "## 7. 风险与约束\n\n"

        risks: list[dict] = []
        for node in nodes:
            node_risks = node.metadata.get("risks", [])
            if isinstance(node_risks, list):
                risks.extend(node_risks)

        if not risks:
            md += "| 风险 | 等级 | 说明 |\n|------|------|------|\n"
            md += "| 待评估 | - | 暂无已识别的风险项 |\n"
            return md + "\n"

        md += "| 风险 | 等级 | 说明 | 关联功能 |\n|------|------|------|----------|\n"
        for risk in risks:
            if isinstance(risk, dict):
                md += (
                    f"| {risk.get('name', 'N/A')} "
                    f"| {risk.get('level', 'medium')} "
                    f"| {risk.get('description', '')} "
                    f"| {risk.get('related', '')} |\n"
                )

        return md + "\n"

    def _build_cost_section(self, nodes: list[StateNode]) -> str:
        """构建成本预估章节"""
        md = "## 8. 成本预估\n\n"

        costs: list[dict] = []
        for node in nodes:
            node_costs = node.metadata.get("costs", [])
            if isinstance(node_costs, list):
                costs.extend(node_costs)

        if not costs:
            md += "| 类别 | 预估成本 |\n|------|----------|\n"
            md += "| 待评估 | - |\n"
            return md + "\n"

        md += "| 类别 | 预估成本 | 说明 |\n|------|----------|------|\n"
        for cost in costs:
            if isinstance(cost, dict):
                md += (
                    f"| {cost.get('category', 'N/A')} "
                    f"| {cost.get('amount', 'N/A')} "
                    f"| {cost.get('note', '')} |\n"
                )

        return md + "\n"

    def _build_pending_section(self, nodes: list[StateNode]) -> str:
        """构建待确认项章节"""
        md = "## 9. 待确认项\n\n"

        if not nodes:
            md += "✅ 所有节点已确认完毕。\n"
            return md

        md += "| 节点 | 层级 | 状态 | 说明 |\n|------|------|------|------|\n"
        for node in nodes:
            status_cn = {
                "pending": "待确认",
                "in_progress": "进行中",
                "skipped": "已跳过",
            }.get(node.status, node.status)
            md += (
                f"| {node.name} | {node.level} | {status_cn} "
                f"| {node.description[:60]} |\n"
            )

        return md + "\n"

    # ========== 渲染 ==========

    def _render_markdown(self, title: str, sections: dict[str, str]) -> str:
        """渲染完整 Markdown 文档

        按模板顺序拼接各章节。
        """
        lines = [
            f"# {title}",
            "",
            "---",
            "",
        ]

        # 按模板定义顺序输出章节
        section_titles = {
            "project_overview": "",       # 自带标题
            "roles_table": "",            # 自带标题
            "features_hierarchy": "",     # 自带标题
            "user_stories": "",           # 自带标题
            "acceptance_criteria": "",    # 自带标题
            "flow_diagrams": "",          # 自带标题
            "risks_and_constraints": "",  # 自带标题
            "cost_estimation": "",        # 自带标题
            "pending_items": "",          # 自带标题
            "version_info": "## 10. 版本信息\n\n",
        }

        for sec_key in self.TEMPLATE_SECTIONS:
            title_prefix = section_titles.get(sec_key, "")
            content = sections.get(sec_key, "")
            if title_prefix and content:
                lines.append(title_prefix)
            if content:
                lines.append(content)

        lines.append("")
        lines.append("---")
        lines.append(f"*本文档由 StateForge Compiler Agent 自动生成。*")

        return "\n".join(lines)

    def _find_parent_name(self, node_id: str) -> Optional[str]:
        """查找节点的父节点名称（通过全局搜索）

        注意：这是简化实现。生产环境应使用带 parent 指针的树结构。
        """
        # 由于 StateTree 不存储 parent 指针，这里返回 None
        # 后续 Sprint 可优化
        return None
