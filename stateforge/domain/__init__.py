"""多领域扩展配置模块

支持平台从单一领域扩展到多领域（软件、设计、海报、装修）。
提供领域骨架生成器和预置领域定义。

使用示例:
    from stateforge.domain import DomainBuilder, BUILTIN_DOMAINS
    domain = BUILTIN_DOMAINS["software/wechat-miniapp"]
"""

from stateforge.domain.builder import DomainBuilder
from stateforge.domain.schemas import BUILTIN_DOMAINS, DomainDefinition

__all__ = [
    "DomainDefinition",
    "BUILTIN_DOMAINS",
    "DomainBuilder",
]
