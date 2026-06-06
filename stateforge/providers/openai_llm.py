"""OpenAI LLM Provider

通过 OpenAI API 调用 GPT 模型生成回复。
API Key 从环境变量 OPENAI_API_KEY 读取，禁止硬编码。

使用示例:
    llm = OpenAIProvider(model="gpt-4")
    response = await llm.chat_json([
        {"role": "system", "content": "你是 explorer agent..."},
        {"role": "user", "content": "项目包含用户系统和支付功能"},
    ])
"""

import asyncio
import json
import os
from typing import Optional

from stateforge.providers.base import LLMProvider, LLMResponse


class OpenAIProvider(LLMProvider):
    """OpenAI LLM 提供者实现

    封装 OpenAI API 调用，提供 chat 和 chat_json 接口。
    支持自动重试和超时控制。

    Attributes:
        model: 模型名（默认 "gpt-4o-mini"）
        api_key: OpenAI API Key（默认从环境变量读取）
        base_url: API 基础 URL（可选，用于代理或兼容 API）
        max_retries: 失败重试次数
        timeout: 请求超时时间（秒）
    """

    def __init__(
        self,
        model: Optional[str] = None,
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
        max_retries: int = 3,
        timeout: int = 30,
    ):
        """初始化 OpenAI Provider

        Args:
            model: 模型名，默认从环境变量 OPENAI_MODEL 读取，回退到 gpt-4o-mini
            api_key: API Key，默认从环境变量 OPENAI_API_KEY 读取
            base_url: API 基础 URL（可选）
            max_retries: 失败重试次数
            timeout: 请求超时时间
        """
        self.model = model or os.getenv("OPENAI_MODEL", "gpt-4o-mini")
        self.api_key = api_key or os.getenv("OPENAI_API_KEY", "")
        self.base_url = base_url or os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1")
        self.max_retries = max_retries
        self.timeout = timeout

        if not self.api_key:
            raise ValueError(
                "OPENAI_API_KEY not set. "
                "Set it via environment variable or pass api_key parameter."
            )

    async def chat(
        self,
        messages: list[dict[str, str]],
        temperature: float = 0.7,
        max_tokens: int = 2048,
    ) -> LLMResponse:
        """发送对话消息，返回文本响应"""
        return await self._call_api(messages, temperature, max_tokens, json_mode=False)

    async def chat_json(
        self,
        messages: list[dict[str, str]],
        temperature: float = 0.3,
        max_tokens: int = 2048,
    ) -> dict:
        """发送对话消息，返回结构化 JSON 响应"""
        response = await self._call_api(messages, temperature, max_tokens, json_mode=True)

        # 尝试解析 JSON
        try:
            return json.loads(response.content)
        except json.JSONDecodeError:
            # 尝试从 Markdown 代码块中提取 JSON
            content = response.content
            if "```json" in content:
                start = content.index("```json") + 7
                end = content.index("```", start)
                return json.loads(content[start:end].strip())
            elif "```" in content:
                start = content.index("```") + 3
                end = content.index("```", start)
                return json.loads(content[start:end].strip())
            raise ValueError(f"Failed to parse JSON from LLM response: {content[:200]}")

    async def _call_api(
        self,
        messages: list[dict[str, str]],
        temperature: float,
        max_tokens: int,
        json_mode: bool,
    ) -> LLMResponse:
        """调用 OpenAI API（带重试）

        使用 HTTP 请求直接调用，避免强依赖 openai 包。
        如果 openai 包可用，优先使用官方 SDK。

        Args:
            messages: 消息列表
            temperature: 温度
            max_tokens: 最大 token 数
            json_mode: 是否启用 JSON 模式

        Returns:
            LLMResponse
        """
        for attempt in range(self.max_retries):
            try:
                return await self._do_call(messages, temperature, max_tokens, json_mode)
            except Exception as exc:
                if attempt == self.max_retries - 1:
                    raise RuntimeError(
                        f"OpenAI API call failed after {self.max_retries} attempts: {exc}"
                    ) from exc
                await asyncio.sleep(2**attempt)  # 指数退避

        # 不可达，但类型检查器需要
        raise RuntimeError("OpenAI API call failed")

    async def _do_call(
        self,
        messages: list[dict[str, str]],
        temperature: float,
        max_tokens: int,
        json_mode: bool,
    ) -> LLMResponse:
        """执行单次 API 调用

        优先使用 openai SDK，回退到直接 HTTP 请求。
        """
        # 尝试使用 openai SDK
        try:
            import openai  # type: ignore

            client = openai.AsyncOpenAI(
                api_key=self.api_key,
                base_url=self.base_url,
                timeout=float(self.timeout),
            )

            kwargs: dict = {
                "model": self.model,
                "messages": messages,
                "temperature": temperature,
                "max_tokens": max_tokens,
            }

            if json_mode:
                kwargs["response_format"] = {"type": "json_object"}

            completion = await client.chat.completions.create(**kwargs)  # type: ignore

            choice = completion.choices[0]
            return LLMResponse(
                content=choice.message.content or "",
                usage={
                    "prompt_tokens": completion.usage.prompt_tokens if completion.usage else 0,
                    "completion_tokens": (
                        completion.usage.completion_tokens if completion.usage else 0
                    ),
                },
                finish_reason=choice.finish_reason or "stop",
            )

        except ImportError:
            # openai 包未安装，使用 httpx 直接请求
            return await self._http_call(messages, temperature, max_tokens, json_mode)

    async def _http_call(
        self,
        messages: list[dict[str, str]],
        temperature: float,
        max_tokens: int,
        json_mode: bool,
    ) -> LLMResponse:
        """使用 httpx 直接请求 OpenAI API"""

        import httpx  # type: ignore

        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

        body: dict = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }

        if json_mode:
            body["response_format"] = {"type": "json_object"}

        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.post(
                f"{self.base_url}/chat/completions",
                headers=headers,
                json=body,
            )
            response.raise_for_status()
            data = response.json()

        choice = data["choices"][0]
        usage = data.get("usage", {})

        return LLMResponse(
            content=choice["message"]["content"] or "",
            usage={
                "prompt_tokens": usage.get("prompt_tokens", 0),
                "completion_tokens": usage.get("completion_tokens", 0),
            },
            finish_reason=choice.get("finish_reason", "stop"),
        )
