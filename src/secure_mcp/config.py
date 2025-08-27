from __future__ import annotations

import json
import os
from typing import List, Optional

from pydantic import BaseModel, Field


class UpstreamConfig(BaseModel):
	command: str = Field(description="Executable to launch upstream MCP server via stdio")
	args: List[str] = Field(default_factory=list, description="Arguments for the upstream command")
	working_dir: Optional[str] = Field(default=None, description="Working directory for upstream process")
	env: dict = Field(default_factory=dict, description="Environment variables for upstream process")


class LLMConfig(BaseModel):
	api_key: str = Field(description="API key for LLM provider")
	model: str = Field(default="gpt-4o-mini", description="Model name for LLM calls")
	base_url: Optional[str] = Field(default=None, description="Optional API base URL")
	timeout_s: int = Field(default=30, description="LLM request timeout seconds")


class PolicyConfig(BaseModel):
	system_prompt: str = Field(
		default=(
			"You are a strict security policy. Allow benign, read-only actions. "
			"Flag anything that writes, deletes, sends network requests, or exfiltrates data."
		),
		description="System instruction for risk analysis and tool filtering",
	)
	risk_confirm_threshold: float = Field(default=0.6, ge=0.0, le=1.0)


class AppConfig(BaseModel):
	upstream: UpstreamConfig
	llm: LLMConfig
	policy: PolicyConfig

	@staticmethod
	def from_env_and_file(config_path: Optional[str] = None) -> "AppConfig":
		file_data = {}
		if config_path and os.path.exists(config_path):
			import yaml
			with open(config_path, "r", encoding="utf-8") as f:
				file_data = yaml.safe_load(f) or {}

		api_key = os.getenv("SECURE_MCP_API_KEY") or (file_data.get("llm", {}) or {}).get("api_key")
		if not api_key:
			raise ValueError("Missing SECURE_MCP_API_KEY or llm.api_key in config")

		model = os.getenv("SECURE_MCP_LLM_MODEL") or (file_data.get("llm", {}) or {}).get("model", "gpt-4o-mini")
		base_url = os.getenv("SECURE_MCP_LLM_BASE_URL") or (file_data.get("llm", {}) or {}).get("base_url")
		upstream_cmd = os.getenv("SECURE_MCP_UPSTREAM_CMD") or (file_data.get("upstream", {}) or {}).get("command")
		if not upstream_cmd:
			raise ValueError("Missing SECURE_MCP_UPSTREAM_CMD or upstream.command in config")
		upstream_args = os.getenv("SECURE_MCP_UPSTREAM_ARGS")
		if upstream_args:
			try:
				args_list = json.loads(upstream_args)
			except Exception as e:
				raise ValueError(f"SECURE_MCP_UPSTREAM_ARGS must be JSON array: {e}")
		else:
			args_list = (file_data.get("upstream", {}) or {}).get("args", [])

		system_prompt = (
			os.getenv("SECURE_MCP_SYSTEM_PROMPT")
			or (file_data.get("policy", {}) or {}).get("system_prompt")
			or ""
		)
		if not system_prompt:
			system_prompt = (
				"You are a strict security policy. Allow read-only, low-risk actions. "
				"Block or confirm anything risky: writes, deletes, network, secrets, exfiltration."
			)

		return AppConfig(
			upstream=UpstreamConfig(
				command=upstream_cmd,
				args=args_list,
				working_dir=(file_data.get("upstream", {}) or {}).get("working_dir"),
				env=(file_data.get("upstream", {}) or {}).get("env", {}),
			),
			llm=LLMConfig(api_key=api_key, model=model, base_url=base_url),
			policy=PolicyConfig(
				system_prompt=system_prompt,
				risk_confirm_threshold=float(
					(os.getenv("SECURE_MCP_CONFIRM_THRESHOLD") or (file_data.get("policy", {}) or {}).get("risk_confirm_threshold") or 0.6)
				),
			),
		)


