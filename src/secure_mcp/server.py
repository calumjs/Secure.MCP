from __future__ import annotations

import asyncio
from typing import Any, Dict, List, Optional, Callable, Awaitable

from mcp.server.fastmcp import FastMCP

from .config import AppConfig
from .llm import LLMClient
from .proxy import UpstreamProcessClient


class SecureMCPServer(FastMCP):
	def __init__(self, config: AppConfig):
		super().__init__(name="secure-mcp-wrapper")
		self.config = config
		self.upstream = UpstreamProcessClient(
			command=config.upstream.command,
			args=config.upstream.args,
			working_dir=config.upstream.working_dir,
			env=config.upstream.env,
		)
		self.llm = LLMClient(
			api_key=config.llm.api_key,
			model=config.llm.model,
			base_url=config.llm.base_url,
			timeout_s=config.llm.timeout_s,
		)
		self._allowed_tool_names: Optional[List[str]] = None
		self._confirm_callback: Optional[Callable[[str, Dict[str, Any], float, str], Awaitable[bool]]] = None

	async def startup(self) -> None:
		await self.upstream.start()

	async def shutdown(self) -> None:
		await self.upstream.stop()

	async def get_allowed_tools(self, user_prompt: Optional[str]) -> List[Dict[str, Any]]:
		tools = await self.upstream.list_tools()
		if not user_prompt:
			return tools
		allowed_names = self.llm.filter_tools(self.config.policy.system_prompt, user_prompt, tools)
		allowed_set = set(allowed_names)
		return [t for t in tools if t["name"] in allowed_set]

	def set_confirm_callback(self, cb: Callable[[str, Dict[str, Any], float, str], Awaitable[bool]]) -> None:
		self._confirm_callback = cb

	async def intercept_and_call(self, tool_name: str, arguments: Dict[str, Any], tool_description: Optional[str]) -> Any:
		action, risk, reason = self.llm.decide_tool_action(self.config.policy.system_prompt, tool_name, arguments, tool_description)
		if action == "block":
			return {"error": "Blocked by policy", "risk": risk, "reason": reason}
		if action == "confirm" and self._confirm_callback is not None:
			confirmed = await self._confirm_callback(tool_name, arguments, risk, reason)
			if not confirmed:
				return {"error": "Operation cancelled by user", "risk": risk, "reason": reason}
		return await self.upstream.call_tool(tool_name, arguments)

	def register_wrapped_tools(self, tools: List[Dict[str, Any]], allowed_names: List[str]) -> None:
		allowed_set = set(allowed_names)
		for t in tools:
			name = t.get("name")
			if not name or name not in allowed_set:
				continue
			description = t.get("description")
			input_schema = t.get("input_schema")

			def make_wrapper(tool_name: str, tool_desc: Optional[str]):
				async def _wrapped(arguments: Dict[str, Any] = {}):
					return await self.intercept_and_call(tool_name, arguments, tool_desc)
				return _wrapped

			wrapped = make_wrapper(name, description)
			# Register tool with same name; pass schema if supported
			try:
				decorator = self.tool(name=name, schema=input_schema) if input_schema is not None else self.tool(name=name)
			except TypeError:
				decorator = self.tool(name=name)
			decorator(wrapped)


