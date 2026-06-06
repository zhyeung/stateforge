"""沙箱 WebSocket 后端

FastAPI 应用，提供 WebSocket 端点和健康检查。
每个 WebSocket 连接拥有独立的 ProjectSession，互不干扰。

Sprint 2 升级：支持可选的 LLM + RAG + Explorer Agent 接入。
未配置 OPENAI_API_KEY 时完全回退到 Sprint 1 纯规则模式。
"""
from dotenv import load_dotenv

load_dotenv()

import os  # noqa: E402

from fastapi import FastAPI, WebSocket, WebSocketDisconnect  # noqa: E402

from stateforge.sandbox.protocols import ClientMessage, ServerMessage  # noqa: E402
from stateforge.sandbox.session import ProjectSession  # noqa: E402

app = FastAPI(
    title="StateForge Sandbox",
    description="StateForge 沙箱后端 — 通过 WebSocket 进行 State 树确认交互",
    version="0.2.0",
)

# ===== AI 组件初始化（可选）=====
_llm = None
_rag_retriever = None
if os.getenv("MOCK_LLM") == "true":
    from stateforge.providers.mock_llm import MockLLMProvider
    from stateforge.rag.l1_cards import build_demo_l1_cards
    from stateforge.rag.retriever import RAGRetriever
    from stateforge.rag.store import InMemoryVectorStore
    llm = MockLLMProvider()
    vector_store = InMemoryVectorStore()
    rag = RAGRetriever(vector_store, llm)
    rag.load_l1_cards(build_demo_l1_cards())
    # explorer = build_explorer_graph(llm, rag)
    print("✅ AI 已启用 (Mock 模式)")
elif os.getenv("OPENAI_API_KEY"):
    from stateforge.providers.openai_llm import OpenAIProvider
    from stateforge.rag.l1_cards import build_demo_l1_cards
    from stateforge.rag.retriever import RAGRetriever
    from stateforge.rag.store import InMemoryVectorStore

    _llm = OpenAIProvider(
        api_key=os.getenv("OPENAI_API_KEY"),
        base_url=os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1"),
        model=os.getenv("LLM_MODEL", "gpt-4o-mini"),
    )
    _rag_retriever = RAGRetriever(InMemoryVectorStore(), _llm)
    _rag_retriever.load_l1_cards(build_demo_l1_cards())
    print("[AI] LLM + RAG enabled")
else:
    print("[AI] No OPENAI_API_KEY set, using rule-only mode")


@app.get("/health")
async def health():
    """健康检查端点"""
    return {
        "status": "ok",
        "service": "stateforge-sandbox",
        "version": "0.2.0",
        "ai_enabled": _llm is not None,
    }


@app.websocket("/ws/{project_id}")
async def websocket_endpoint(websocket: WebSocket, project_id: str):
    """WebSocket 端点

    连接建立后立即推送第一条确认卡片，
    然后循环接收客户端消息并响应。
    """
    await websocket.accept()

    session = ProjectSession(
        project_id=project_id,
        llm_provider=_llm,
        rag_retriever=_rag_retriever,
    )

    try:
        # 1. 连接后立即推送第一条确认卡片
        initial_messages = await session.push_next_focus()
        for msg in initial_messages:
            await websocket.send_json(msg.model_dump())

        # 2. 循环接收客户端消息
        while True:
            data = await websocket.receive_json()
            try:
                client_msg = ClientMessage(**data)
                print(f"Processing message: {client_msg.model_dump()}")
            except Exception as exc:
                error_msg = ServerMessage.error(f"消息格式错误: {exc}")
                await websocket.send_json(error_msg.model_dump())
                continue

            # 3. 处理消息
            responses = await session.process_message(client_msg)
            print(f"Responses: {responses[0].model_dump()}")

            # 4. 逐条返回
            for resp in responses:
                await websocket.send_json(resp.model_dump())

    except WebSocketDisconnect:
        pass
    except Exception:
        try:
            error_msg = ServerMessage.error("服务器内部错误")
            await websocket.send_json(error_msg.model_dump())
        except Exception:
            pass
