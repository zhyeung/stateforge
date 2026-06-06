"""沙箱 WebSocket 后端模块

提供最小可交互的 WebSocket 后端，用于验证 State 引擎 + 事件溯源 + 意图分类的完整闭环。
"""

from stateforge.sandbox.app import app
from stateforge.sandbox.protocols import ClientMessage, ServerMessage
from stateforge.sandbox.session import ProjectSession
from stateforge.sandbox.demo_tree import build_demo_tree

__all__ = [
    "app",
    "ClientMessage",
    "ServerMessage",
    "ProjectSession",
    "build_demo_tree",
]
