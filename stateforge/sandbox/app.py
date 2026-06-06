"""沙箱 WebSocket 后端

FastAPI 应用，提供 WebSocket 端点和健康检查。
每个 WebSocket 连接拥有独立的 ProjectSession，互不干扰。
"""

from fastapi import FastAPI, WebSocket, WebSocketDisconnect

from stateforge.sandbox.session import ProjectSession
from stateforge.sandbox.protocols import ClientMessage, ServerMessage

app = FastAPI(
    title="StateForge Sandbox",
    description="StateForge 沙箱后端 — 通过 WebSocket 进行 State 树确认交互",
    version="0.1.0",
)


@app.get("/health")
async def health():
    """健康检查端点"""
    return {"status": "ok", "service": "stateforge-sandbox"}


@app.websocket("/ws/{project_id}")
async def websocket_endpoint(websocket: WebSocket, project_id: str):
    """WebSocket 端点

    连接建立后立即推送第一条确认卡片，
    然后循环接收客户端消息并响应。
    """
    await websocket.accept()

    session = ProjectSession(project_id)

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
            except Exception as exc:
                error_msg = ServerMessage.error(f"消息格式错误: {exc}")
                await websocket.send_json(error_msg.model_dump())
                continue

            # 3. 处理消息
            responses = await session.process_message(client_msg)

            # 4. 逐条返回
            for resp in responses:
                await websocket.send_json(resp.model_dump())

    except WebSocketDisconnect:
        # 客户端断开连接，静默清理
        pass
    except Exception:
        # 其他异常记录并尝试通知客户端
        try:
            error_msg = ServerMessage.error("服务器内部错误")
            await websocket.send_json(error_msg.model_dump())
        except Exception:
            pass
