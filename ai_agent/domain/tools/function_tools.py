from collections.abc import Callable, Iterable
from typing import Any

from agents import function_tool


class FunctionToolSet:
    """ドメインに属する SDK Function Tool を生成する。"""

    @staticmethod
    def _function_tools(handlers: Iterable[Callable[..., Any]], domain: str) -> list:
        tools = [function_tool(handler) for handler in handlers]
        for tool in tools:
            tool.agent_domain = domain
        return tools
