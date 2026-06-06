"""WebSocket 消息协议模型

定义前后端通信的 Pydantic 数据模型，确保消息格式的类型安全。
"""

from typing import Literal

from pydantic import BaseModel, Field


class ServerMessage(BaseModel):
    """后端 → 前端 消息

    支持 4 种消息类型：
    - card:    推送当前聚焦节点的确认卡片
    - message: 纯文本消息
    - status:  通知型消息（如全部完成）
    - error:   错误消息
    """

    type: Literal["card", "message", "status", "error"]
    """消息类型"""

    payload: dict = Field(default_factory=dict)
    """消息负载，不同 type 对应不同字段"""

    @classmethod
    def card(cls, node_data: dict, children: list[dict], has_next: bool) -> "ServerMessage":
        """构建确认卡片消息"""
        return cls(
            type="card",
            payload={
                "node": node_data,
                "children": children,
                "has_next": has_next,
            },
        )

    @classmethod
    def text(cls, text: str) -> "ServerMessage":
        """构建纯文本消息"""
        return cls(type="message", payload={"text": text})

    @classmethod
    def status(cls, status: str, text: str = "") -> "ServerMessage":
        """构建状态通知消息"""
        return cls(type="status", payload={"status": status, "text": text})

    @classmethod
    def error(cls, text: str) -> "ServerMessage":
        """构建错误消息"""
        return cls(type="error", payload={"text": text})


class ClientMessage(BaseModel):
    """前端 → 后端 消息

    支持 2 种消息类型：
    - action:  用户点击按钮（confirm / skip）
    - message: 用户输入文本
    """

    type: Literal["action", "message"]
    """消息类型"""

    payload: dict = Field(default_factory=dict)
    """消息负载

    action 型:
        {"action": "confirm", "node_id": "feat_user"}
        {"action": "skip", "node_id": "feat_user"}

    message 型:
        {"text": "我选微信授权登录"}
    """
