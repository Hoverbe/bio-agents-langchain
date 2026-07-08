"""基于 LangChain 的 Agent 适配实现。"""

from __future__ import annotations

from typing import Iterator, Optional, TYPE_CHECKING, Any

from langchain.agents import create_agent
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage

from backend.src.core.agent import Agent
from backend.src.core.config import Config
from backend.src.core.langchain_adapter import create_chat_model, to_langchain_tools
from backend.src.core.llm import HelloAgentsLLM
from backend.src.core.message import Message

if TYPE_CHECKING:
    from ..tools.registry import ToolRegistry


class SimpleAgent(Agent):
    """LangChain Agent 封装，保留项目原有 Agent 接口。"""

    def __init__(
        self,
        name: str,
        llm: HelloAgentsLLM,
        system_prompt: Optional[str] = None,
        config: Optional[Config] = None,
        tool_registry: Optional['ToolRegistry'] = None,
        enable_tool_calling: bool = True,
    ):
        super().__init__(name, llm, system_prompt, config)
        self.tool_registry = tool_registry
        self.enable_tool_calling = enable_tool_calling
        self._chat_model = create_chat_model(llm)

    def _messages(self, input_text: str) -> list[Any]:
        messages: list[Any] = []
        if self.system_prompt:
            messages.append(SystemMessage(content=self.system_prompt))
        for msg in self._history:
            if msg.role == "assistant":
                messages.append(AIMessage(content=msg.content))
            else:
                messages.append(HumanMessage(content=msg.content))
        messages.append(HumanMessage(content=input_text))
        return messages

    def _tools(self) -> list[Any]:
        if not self.enable_tool_calling or not self.tool_registry:
            return []
        return to_langchain_tools(self.tool_registry.get_all_tools())

    def _agent(self):
        tools = self._tools()
        if not tools:
            return None
        return create_agent(
            model=self._chat_model,
            tools=tools,
            system_prompt=self.system_prompt or "你是一个有用的AI助手。",
        )

    @staticmethod
    def _extract_text(result: Any) -> str:
        if isinstance(result, str):
            return result
        if isinstance(result, dict):
            messages = result.get("messages")
            if messages:
                content = messages[-1].content
                if isinstance(content, str):
                    return content
                if isinstance(content, list):
                    return "".join(
                        block.get("text", "") if isinstance(block, dict) else str(block)
                        for block in content
                    )
            output = result.get("output") or result.get("structured_response")
            if output is not None:
                return str(output)
        content = getattr(result, "content", None)
        if isinstance(content, str):
            return content
        return str(result) if result is not None else ""

    @staticmethod
    def _chunk_text(text: str, chunk_size: int = 5) -> Iterator[str]:
        for i in range(0, len(text), chunk_size):
            yield text[i:i + chunk_size]

    def run(self, input_text: str, **kwargs) -> str:
        messages = self._messages(input_text)
        agent = self._agent()
        if agent:
            result = agent.invoke({"messages": messages}, **kwargs)
            response = self._extract_text(result)
        else:
            result = self._chat_model.invoke(messages, **kwargs)
            response = self._extract_text(result)

        self.add_message(Message(input_text, "user"))
        self.add_message(Message(response, "assistant"))
        return response

    def stream_run(self, input_text: str, **kwargs) -> Iterator[str]:
        messages = self._messages(input_text)
        agent = self._agent()
        full_response = ""

        if agent:
            for chunk in agent.stream({"messages": messages}, stream_mode="messages", **kwargs):
                message_chunk = chunk[0] if isinstance(chunk, tuple) else chunk
                content = getattr(message_chunk, "content", "")
                if isinstance(content, str) and content:
                    full_response += content
                    yield content
                elif isinstance(content, list):
                    for block in content:
                        text = block.get("text", "") if isinstance(block, dict) else str(block)
                        if text:
                            full_response += text
                            yield text
        else:
            for chunk in self._chat_model.stream(messages, **kwargs):
                content = getattr(chunk, "content", "")
                if isinstance(content, str) and content:
                    full_response += content
                    yield content

        if not full_response and agent:
            result = agent.invoke({"messages": messages}, **kwargs)
            full_response = self._extract_text(result)
            yield from self._chunk_text(full_response)

        self.add_message(Message(input_text, "user"))
        self.add_message(Message(full_response, "assistant"))

    def add_tool(self, tool) -> None:
        if not self.tool_registry:
            from ..tools.registry import ToolRegistry
            self.tool_registry = ToolRegistry()

        if hasattr(tool, 'auto_expand') and tool.auto_expand:
            expanded_tools = tool.get_expanded_tools()
            if expanded_tools:
                for expanded_tool in expanded_tools:
                    self.tool_registry.register_tool(expanded_tool)
                print(f"✅ MCP工具 '{tool.name}' 已展开为 {len(expanded_tools)} 个独立工具")
                return

        self.tool_registry.register_tool(tool)

    def remove_tool(self, tool_name: str) -> bool:
        if self.tool_registry:
            return self.tool_registry.unregister(tool_name)
        return False

    def list_tools(self) -> list[str]:
        if self.tool_registry:
            return self.tool_registry.list_tools()
        return []

    def has_tools(self) -> bool:
        return self.enable_tool_calling and self.tool_registry is not None and bool(self.tool_registry.list_tools())
