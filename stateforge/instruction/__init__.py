"""Agent 操作指令模块

定义 Agent 与 State 引擎之间的操作协议。Agent 不直接操作 StateTree，
而是输出 Instruction，由 InstructionExecutor 统一执行并记录事件。
"""

from stateforge.instruction.executor import InstructionExecutor
from stateforge.instruction.models import Instruction

__all__ = [
    "Instruction",
    "InstructionExecutor",
]
