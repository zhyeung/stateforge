"""Mock LLM Provider - 规则驱动的测试用 LLM

基于规则匹配生成预定义的 Instruction JSON 输出，不调用任何外部 API。
用于 Agent 工作流的单元测试和集成测试。

规则策略:
    1. 检测 system prompt 中的 Agent 角色（explorer / confirmer / summarizer）
    2. 根据用户消息内容匹配对应的预定义响应
    3. 无法匹配时返回保守的默认响应
"""

import json
import re

from stateforge.providers.base import LLMProvider, LLMResponse


class MockLLMProvider(LLMProvider):
    """规则驱动的 Mock LLM 实现

    通过 system prompt 中的角色标识和用户消息的关键词匹配，
    生成预定义的 Instruction JSON 输出。

    使用示例:
        llm = MockLLMProvider()
        response = await llm.chat_json([
            {"role": "system", "content": "你是一个 explorer agent..."},
            {"role": "user", "content": "项目包含用户系统、商品管理和支付功能"},
        ])
        # response = {"instructions": [{"action": "add_child", ...}]}
    """

    # ========== 预定义响应模板 ==========

    # explorer agent: 接收到项目描述时，生成 State 树结构
    EXPLORER_RESPONSE = {
        "instructions": [
            {
                "action": "add_child",
                "target_node_id": "root",
                "params": {
                    "node": {
                        "id": "feat_user",
                        "name": "用户系统",
                        "description": "用户注册、登录和身份验证功能模块",
                        "level": "L1",
                    }
                },
            },
            {
                "action": "add_child",
                "target_node_id": "root",
                "params": {
                    "node": {
                        "id": "feat_product",
                        "name": "商品管理",
                        "description": "商品展示、搜索和分类浏览功能",
                        "level": "L1",
                    }
                },
            },
            {
                "action": "add_child",
                "target_node_id": "root",
                "params": {
                    "node": {
                        "id": "feat_payment",
                        "name": "支付系统",
                        "description": "在线支付和退款处理功能模块",
                        "level": "L1",
                    }
                },
            },
        ],
        "reasoning": "识别到核心业务模块：用户系统、商品管理、支付系统，已创建对应的确认节点。",
    }

    # explorer agent: 展开子功能
    EXPLORER_EXPAND_RESPONSE = {
        "instructions": [
            {
                "action": "add_child",
                "target_node_id": "feat_user",
                "params": {
                    "node": {
                        "id": "login_phone",
                        "name": "手机号+验证码登录",
                        "description": "用户通过手机号获取短信验证码完成登录",
                        "level": "L2",
                    }
                },
            },
            {
                "action": "add_child",
                "target_node_id": "feat_user",
                "params": {
                    "node": {
                        "id": "login_wx",
                        "name": "微信授权登录",
                        "description": "用户通过微信 OAuth 一键授权登录",
                        "level": "L2",
                    }
                },
            },
            {
                "action": "add_child",
                "target_node_id": "feat_product",
                "params": {
                    "node": {
                        "id": "product_list",
                        "name": "商品列表页",
                        "description": "以卡片瀑布流展示商品，支持上拉加载",
                        "level": "L2",
                    }
                },
            },
            {
                "action": "add_child",
                "target_node_id": "feat_product",
                "params": {
                    "node": {
                        "id": "product_detail",
                        "name": "商品详情页",
                        "description": "展示商品大图、价格、规格和评价",
                        "level": "L2",
                    }
                },
            },
            {
                "action": "add_child",
                "target_node_id": "feat_payment",
                "params": {
                    "node": {
                        "id": "payment_wx",
                        "name": "微信支付",
                        "description": "集成微信 JSAPI 支付，支持小程序和 H5",
                        "level": "L2",
                    }
                },
            },
            {
                "action": "add_child",
                "target_node_id": "feat_payment",
                "params": {
                    "node": {
                        "id": "refund",
                        "name": "退款逻辑",
                        "description": "退款申请审核、原路退回和通知流程",
                        "level": "L2",
                    }
                },
            },
        ],
        "reasoning": "为各模块展开子功能：用户系统支持两种登录方式，商品管理包含列表和详情，支付系统包含支付和退款。",
    }

    # confirmer agent: 用户确认节点的响应
    CONFIRMER_CONFIRM_RESPONSE = {
        "instructions": [
            {
                "action": "confirm_node",
                "target_node_id": "{{focus_node_id}}",
                "params": {},
            }
        ],
        "reasoning": "用户明确表示确认，将当前节点标记为已确认。",
    }

    # confirmer agent: 用户选择选项的响应
    CONFIRMER_SELECT_RESPONSE = {
        "instructions": [
            {
                "action": "confirm_node",
                "target_node_id": "{{selected_node_id}}",
                "params": {},
            }
        ],
        "reasoning": "用户选择了「{{option_name}}」，确认该选项。",
    }

    # summarizer agent: 生成交付物预览
    SUMMARIZER_RESPONSE = {
        "instructions": [],
        "reasoning": "所有节点已确认完毕，生成最终交付物预览。",
        "summary": {
            "title": "项目确认完毕",
            "confirmed_count": "{{confirmed_count}}",
            "total_count": "{{total_count}}",
            "details": [
                {
                    "name": "用户系统",
                    "status": "confirmed",
                    "children": [
                        {"name": "手机号+验证码登录", "status": "confirmed"},
                        {"name": "微信授权登录", "status": "confirmed"},
                    ],
                },
                {
                    "name": "商品管理",
                    "status": "confirmed",
                    "children": [
                        {"name": "商品列表页", "status": "confirmed"},
                        {"name": "商品详情页", "status": "confirmed"},
                    ],
                },
                {
                    "name": "支付系统",
                    "status": "confirmed",
                    "children": [
                        {"name": "微信支付", "status": "confirmed"},
                        {"name": "退款逻辑", "status": "confirmed"},
                    ],
                },
            ],
        },
    }

    # 默认保守响应
    DEFAULT_RESPONSE = {
        "instructions": [
            {
                "action": "confirm_node",
                "target_node_id": "{{focus_node_id}}",
                "params": {},
            }
        ],
        "reasoning": "无法精确判断用户意图，默认执行保守操作：确认当前节点。",
    }

    def __init__(self, role: str = "confirmer"):
        """初始化 Mock LLM Provider

        Args:
            role: 模拟的 Agent 角色（explorer/confirmer/summarizer）
        """
        self.role = role
        self._spy_messages: list[list[dict[str, str]]] = []
        """记录所有收到的消息，用于测试验证"""

    async def chat(
        self,
        messages: list[dict[str, str]],
        temperature: float = 0.7,
        max_tokens: int = 2048,
    ) -> LLMResponse:
        """Mock 对话：返回预定义的文本回复"""
        self._spy_messages.append(messages)
        return LLMResponse(
            content=self._generate_text_response(messages),
            usage={"prompt_tokens": 0, "completion_tokens": 0},
            finish_reason="stop",
        )

    async def chat_json(
        self,
        messages: list[dict[str, str]],
        temperature: float = 0.3,
        max_tokens: int = 2048,
    ) -> dict:
        """Mock 结构化输出：返回预定义的 Instruction JSON"""
        self._spy_messages.append(messages)
        return self._generate_json_response(messages)

    def _generate_text_response(self, messages: list[dict[str, str]]) -> str:
        """生成文本响应"""
        user_content = self._extract_user_content(messages)
        system_content = self._extract_system_content(messages)

        if "explorer" in system_content.lower():
            return "已识别核心模块，请确认是否继续展开子功能。"
        elif "summarizer" in system_content.lower():
            return "所有节点已确认完毕。下面是最终交付物预览。"
        else:
            return f"收到您的输入「{user_content}」，已执行相应操作。"

    def _generate_json_response(self, messages: list[dict[str, str]]) -> dict:
        """基于规则生成结构化 JSON 响应

        策略:
            1. 检测 Agent 角色
            2. 根据用户消息匹配预定义模板
            3. 注入上下文变量（如 focus_node_id）
        """
        self._extract_user_content(messages)
        system_content = self._extract_system_content(messages)

        # 尝试从消息中提取上下文变量（从 JSON 中）
        context = self._extract_context(messages)

        # 提取纯用户输入（去除上下文 JSON 部分）
        pure_input = self._extract_pure_user_input(messages)

        # explorer agent
        if "explorer" in system_content.lower():
            if self._has_keywords(pure_input, ["展开", "expand", "详情", "detail"]):
                response = json.loads(json.dumps(self.EXPLORER_EXPAND_RESPONSE))
            else:
                response = json.loads(json.dumps(self.EXPLORER_RESPONSE))
            return response

        # summarizer agent
        if "summarizer" in system_content.lower():
            response = json.loads(json.dumps(self.SUMMARIZER_RESPONSE))
            response["summary"]["confirmed_count"] = context.get("confirmed_count", "N/A")
            response["summary"]["total_count"] = context.get("total_count", "N/A")
            return response

        # confirmer agent (default)
        # 优先检查跳过类关键词
        if self._has_keywords(pure_input, ["跳过", "忽略", "不要", "不需要", "取消", "略过",
                                                "下一个", "skip", "ignore", "pass", "next"]):
            if context.get("focus_node_id"):
                skip_resp = {
                    "instructions": [
                        {
                            "action": "skip_node",
                            "target_node_id": context["focus_node_id"],
                            "params": {},
                        }
                    ],
                    "reasoning": "用户选择跳过当前确认项。",
                    "next_action": "continue",
                }
                return skip_resp

        # 检查是否有选项选择意图
        if self._has_keywords(pure_input, ["选择", "选", "微信支付", "微信登录", "微信授权",
                                                "手机号", "商品列表", "商品详情",
                                                "退款", "select"]):
            return self._build_select_response(pure_input, context)
        else:
            return self._inject_context(
                json.loads(json.dumps(self.CONFIRMER_CONFIRM_RESPONSE)), context
            )

    def _build_select_response(self, user_content: str, context: dict) -> dict:
        """构建选项选择响应"""
        # 关键词 → 节点 ID 映射
        keyword_map = {
            "手机号": "login_phone",
            "手机号登录": "login_phone",
            "微信授权登录": "login_wx",
            "微信授权": "login_wx",
            "微信登录": "login_wx",
            "微信支付": "payment_wx",
            "商品列表": "product_list",
            "商品列表页": "product_list",
            "商品详情": "product_detail",
            "商品详情页": "product_detail",
            "退款": "refund",
            "退款逻辑": "refund",
        }

        for keyword, node_id in keyword_map.items():
            if keyword in user_content:
                response = self.CONFIRMER_SELECT_RESPONSE.copy()
                response["instructions"][0]["target_node_id"] = node_id
                response["reasoning"] = response["reasoning"].replace(
                    "{{option_name}}", keyword
                )
                return response

        # 如果没匹配到关键词，尝试从 children_options 中匹配
        children = context.get("children_options", [])
        for child in children:
            child_name = child.get("name", "")
            if child_name and child_name in user_content:
                response = self.CONFIRMER_SELECT_RESPONSE.copy()
                response["instructions"][0]["target_node_id"] = child["id"]
                response["reasoning"] = response["reasoning"].replace(
                    "{{option_name}}", child_name
                )
                return response

        # 完全没匹配到，使用上下文中的 focus_node_id
        response = self.CONFIRMER_SELECT_RESPONSE.copy()
        response["instructions"][0]["target_node_id"] = context.get(
            "focus_node_id", "unknown"
        )
        return response

    # ========== 辅助方法 ==========

    def _extract_user_content(self, messages: list[dict[str, str]]) -> str:
        """从消息列表中提取用户消息内容"""
        for msg in reversed(messages):
            if msg.get("role") == "user":
                return msg.get("content", "")
        return ""

    def _extract_system_content(self, messages: list[dict[str, str]]) -> str:
        """从消息列表中提取 system prompt 内容"""
        for msg in messages:
            if msg.get("role") == "system":
                return msg.get("content", "")
        return ""

    def _extract_pure_user_input(self, messages: list[dict[str, str]]) -> str:
        """提取纯用户输入（去除上下文 JSON 前缀）

        用户消息格式为: {"context": {...}}\\n\\n用户输入: <actual input>
        此方法只返回 <actual input> 部分。
        """
        raw = self._extract_user_content(messages)
        # 查找 "用户输入: " 分隔符
        marker = "用户输入: "
        idx = raw.find(marker)
        if idx >= 0:
            return raw[idx + len(marker):].strip()
        # 如果没有找到分隔符，检查是否以 JSON 开头
        stripped = raw.strip()
        if stripped.startswith("{") and '"context"' in stripped:
            # 整个消息是上下文 JSON，没有用户输入
            return ""
        return stripped

    def _extract_context(self, messages: list[dict[str, str]]) -> dict:
        """从消息中提取上下文变量（支持嵌套 JSON）

        使用大括号计数法解析嵌套 JSON 对象。
        """
        context: dict = {}
        for msg in messages:
            if msg.get("role") == "user":
                content = msg.get("content", "")

                # 方法1: 大括号计数法解析嵌套 JSON
                start = content.find('{"context"')
                if start >= 0:
                    brace_count = 0
                    end = -1
                    for i in range(start, len(content)):
                        if content[i] == "{":
                            brace_count += 1
                        elif content[i] == "}":
                            brace_count -= 1
                            if brace_count == 0:
                                end = i + 1
                                break
                    if end > start:
                        try:
                            data = json.loads(content[start:end])
                            ctx = data.get("context", {})
                            if isinstance(ctx, dict):
                                context.update(ctx)
                        except json.JSONDecodeError:
                            pass

                # 方法2: 正则回退（提取单个字段）
                if not context.get("focus_node_id"):
                    id_match = re.search(r'"focus_node_id"\s*:\s*"([^"]+)"', content)
                    if id_match:
                        context["focus_node_id"] = id_match.group(1)

                if not context.get("selected_node_id"):
                    sel_match = re.search(r'"selected_node_id"\s*:\s*"([^"]+)"', content)
                    if sel_match:
                        context["selected_node_id"] = sel_match.group(1)

        return context

    def _inject_context(self, response: dict, context: dict) -> dict:
        """将上下文变量注入响应模板"""
        response_str = json.dumps(response)
        for key, value in context.items():
            response_str = response_str.replace("{{" + key + "}}", str(value))
        return json.loads(response_str)

    def _has_keywords(self, text: str, keywords: list[str]) -> bool:
        """检查文本是否包含任一关键词"""
        text_lower = text.lower()
        return any(kw.lower() in text_lower for kw in keywords)

    @property
    def spy_messages(self) -> list[list[dict[str, str]]]:
        """返回所有被记录的调用消息（用于测试验证）"""
        return self._spy_messages
