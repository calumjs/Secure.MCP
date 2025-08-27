from __future__ import annotations

import json
from typing import Any, Dict, List, Optional, Tuple

from openai import OpenAI


class LLMClient:
	def __init__(self, api_key: str, model: str, base_url: Optional[str] = None, timeout_s: int = 30):
		self.client = OpenAI(api_key=api_key, base_url=base_url)
		self.model = model
		self.timeout_s = timeout_s

	def decide_tool_action(self, system_prompt: str, tool_name: str, arguments: Dict[str, Any], tool_description: Optional[str]) -> Tuple[str, float, str]:
		messages = [
			{"role": "system", "content": system_prompt},
			{
				"role": "user",
				"content": (
					"Given only the policy above and this tool call, decide: action ('allow'|'confirm'|'block'), risk in [0,1], and reason.\n"
					"Respond as strict JSON: {\"action\": str, \"risk\": number, \"reason\": str}.\n"
					f"Tool: {tool_name}\nDescription: {tool_description or ''}\nArguments: {json.dumps(arguments, ensure_ascii=False)}"
				),
			},
		]
		resp = self.client.chat.completions.create(model=self.model, messages=messages, temperature=0)
		text = resp.choices[0].message.content or "{}"
		try:
			parsed = json.loads(text)
		except Exception:
			parsed = {"action": "confirm", "risk": 0.5, "reason": "Unparseable response"}
		action = str(parsed.get("action", "confirm")).lower()
		if action not in ("allow", "confirm", "block"):
			action = "confirm"
		risk = float(parsed.get("risk", 0.5))
		return action, max(0.0, min(1.0, risk)), str(parsed.get("reason", ""))

	# Back-compat method; prefer decide_tool_action
	def score_tool_call_risk(self, system_prompt: str, tool_name: str, arguments: Dict[str, Any], tool_description: Optional[str]) -> Tuple[float, str]:
		action, risk, reason = self.decide_tool_action(system_prompt, tool_name, arguments, tool_description)
		return risk, reason

	def filter_tools(self, system_prompt: str, prompt: str, tools: List[Dict[str, Any]]) -> List[str]:
		tools_desc = [
			{"name": t.get("name"), "description": t.get("description", ""), "input_schema": t.get("input_schema")}
			for t in tools
		]
		messages = [
			{"role": "system", "content": system_prompt},
			{
				"role": "user",
				"content": (
					"From the following tools, return a JSON array of tool names that should be allowed for the given prompt.\n"
					f"Prompt: {prompt}\nTools: {json.dumps(tools_desc, ensure_ascii=False)}"
				),
			},
		]
		resp = self.client.chat.completions.create(model=self.model, messages=messages, temperature=0)
		text = resp.choices[0].message.content or "[]"
		try:
			allowed = json.loads(text)
		except Exception:
			allowed = []
		return [str(name) for name in allowed if isinstance(name, str)]


