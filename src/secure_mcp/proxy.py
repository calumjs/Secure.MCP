from __future__ import annotations

import asyncio
import json
import os
import sys
from typing import Any, Dict, List, Optional

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


class UpstreamProcessClient:
	def __init__(self, command: str, args: List[str], working_dir: Optional[str] = None, env: Optional[Dict[str, str]] = None):
		self.command = command
		self.args = args
		self.working_dir = working_dir
		self.env = {**os.environ, **(env or {})}

	async def start(self) -> None:
		# No-op: use short-lived sessions per operation to avoid event loop conflicts
		return None

	async def stop(self) -> None:
		return None

	async def list_tools(self) -> List[Dict[str, Any]]:
		params = StdioServerParameters(command=self.command, args=self.args, env=self.env, cwd=self.working_dir)
		async with stdio_client(params) as (read, write):
			async with ClientSession(read, write) as session:
				await session.initialize()
				server_info = await session.list_tools()
				normalized: List[Dict[str, Any]] = []
				for tool in server_info.tools:
					normalized.append({
						"name": tool.name,
						"description": getattr(tool, "description", ""),
						"input_schema": getattr(tool, "inputSchema", None) or getattr(tool, "input_schema", None),
					})
				return normalized

	async def call_tool(self, name: str, arguments: Dict[str, Any]) -> Any:
		params = StdioServerParameters(command=self.command, args=self.args, env=self.env, cwd=self.working_dir)
		async with stdio_client(params) as (read, write):
			async with ClientSession(read, write) as session:
				await session.initialize()
				return await session.call_tool(name, arguments)


