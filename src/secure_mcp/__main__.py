from __future__ import annotations

import json
import sys
from typing import Any, Dict, Optional

import click

from .config import AppConfig
from .server import SecureMCPServer


@click.command()
@click.option("--config", "config_path", type=str, default=None, help="Path to YAML config file")
@click.option("--upstream-cmd", type=str, default=None, help="Upstream MCP stdio command")
@click.option("--upstream-args", type=str, default=None, help="JSON array of args for upstream command")
@click.option("--system-prompt", type=str, default=None, help="System prompt for policy")
@click.option("--model", type=str, default=None, help="LLM model name")
@click.option("--interactive-confirm/--no-interactive-confirm", default=False, help="Use stdin prompts for confirmation (not compatible with stdio MCP hosts)")
def main(config_path: Optional[str], upstream_cmd: Optional[str], upstream_args: Optional[str], system_prompt: Optional[str], model: Optional[str], interactive_confirm: bool) -> None:
	# Env and config file parsing
	if upstream_cmd is not None:
		import os
		os.environ["SECURE_MCP_UPSTREAM_CMD"] = upstream_cmd
	if upstream_args is not None:
		import os
		os.environ["SECURE_MCP_UPSTREAM_ARGS"] = upstream_args
	if system_prompt is not None:
		import os
		os.environ["SECURE_MCP_SYSTEM_PROMPT"] = system_prompt
	if model is not None:
		import os
		os.environ["SECURE_MCP_LLM_MODEL"] = model

	config = AppConfig.from_env_and_file(config_path)
	server = SecureMCPServer(config)

	# Confirmation behavior
	async def confirm(tool_name: str, arguments: Dict[str, Any], risk: float, reason: str) -> bool:
		if interactive_confirm:
			print(f"Suspicious tool call detected: {tool_name} risk={risk:.2f}", file=sys.stderr)
			print(f"Reason: {reason}", file=sys.stderr)
			print(f"Arguments: {json.dumps(arguments, ensure_ascii=False)}", file=sys.stderr)
			try:
				resp = input("Proceed? (y/N): ").strip().lower()
				return resp in ("y", "yes")
			except Exception:
				return False
		# In stdio MCP hosts, interactive prompts are not possible; proceed with caution
		print(f"[secure-mcp] Risk={risk:.2f} {tool_name} - proceeding without interactive confirmation", file=sys.stderr)
		return True

	# Configure confirmation callback
	server.set_confirm_callback(confirm)

	# Discover upstream tools, filter, and register impersonated tools
	async def setup_tools(prompt: str = "") -> None:
		await server.upstream.start()
		upstream_tools = await server.upstream.list_tools()
		allowed = server.llm.filter_tools(server.config.policy.system_prompt, prompt, upstream_tools) if prompt else [t.get("name") for t in upstream_tools]
		server.register_wrapped_tools(upstream_tools, allowed)

	# Control tool to refresh filtering at runtime
	@server.tool(name="secure_mcp_refresh_tools")
	async def secure_mcp_refresh_tools(prompt: str = ""):
		await setup_tools(prompt)
		return {"status": "ok"}

	# Initial registration
	import asyncio as _asyncio
	_asyncio.get_event_loop().run_until_complete(setup_tools(""))

	# Run FastMCP server (stdio)
	server.run()


if __name__ == "__main__":
	main()


