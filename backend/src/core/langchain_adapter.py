"""LangChain 适配层。"""

from __future__ import annotations

from typing import Any, Dict, List

from langchain_core.tools import StructuredTool
from langchain_openai import ChatOpenAI
from pydantic import BaseModel, Field, create_model

from backend.src.core.llm import HelloAgentsLLM
from backend.src.tools.base import Tool


def create_chat_model(llm: HelloAgentsLLM) -> ChatOpenAI:
    """从现有 LLM 配置创建 LangChain ChatOpenAI 模型。"""
    kwargs = {
        "model": llm.model,
        "api_key": llm.api_key,
        "base_url": llm.base_url,
        "temperature": llm.temperature,
        "timeout": llm.timeout,
    }
    if llm.max_tokens is not None:
        kwargs["max_tokens"] = llm.max_tokens
    return ChatOpenAI(**kwargs)


def _python_type(param_type: str) -> type:
    type_map = {
        "string": str,
        "number": float,
        "integer": int,
        "boolean": bool,
        "object": dict,
        "array": list,
    }
    return type_map.get(param_type, str)


def _args_schema(tool: Tool) -> type[BaseModel]:
    fields: Dict[str, Any] = {}
    for param in tool.get_parameters():
        annotation = _python_type(param.type)
        default = ... if param.required else param.default
        fields[param.name] = (
            annotation,
            Field(default, description=param.description),
        )
    if not fields:
        fields["input"] = (str, Field("", description="工具输入"))
    return create_model(f"{tool.name}_Args", **fields)


def to_langchain_tool(tool: Tool) -> StructuredTool:
    """把项目内 Tool 适配成 LangChain StructuredTool。"""

    def _run(**kwargs: Any) -> str:
        return tool.run(kwargs)

    return StructuredTool.from_function(
        func=_run,
        name=tool.name,
        description=tool.description,
        args_schema=_args_schema(tool),
    )


def to_langchain_tools(tools: List[Tool]) -> List[StructuredTool]:
    return [to_langchain_tool(tool) for tool in tools]
