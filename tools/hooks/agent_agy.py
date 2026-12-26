"""Antigravity（agy）。hook 設定在 .agents/hooks.json。

照官方規格（https://antigravity.google/docs/hooks?tab=cli）寫成，還沒在 agy 上實測。和共同格式不同的地方：
  - 輸入是駝峰式欄位，工具在 toolCall.name／args。沒有「收到 user 訊息」的事件，用每輪第一次的 PreInvocation 代替
  - 回覆：注入文字用 injectSteps；擋下用 decision=deny；要 user 同意用 force_ask；不讓結束用 decision=continue
  - 指令的工作目錄是 hooks.json 所在的 .agents/，Windows 上經 cmd.exe 執行，所以不能用 sh 的寫法
  - 任何錯誤、逾時都會放行
"""
import json
import os

from collab_adapters import SCRIPT, Agent, Spawn

_EDIT = {"write_file": "edit", "edit_file": "edit", "read_file": "read"}
KEY = "collab-kit"  # hooks.json 最上層是 hook 名稱，這一個整個歸 kit


class Agy(Agent):
    name = "agy"
    label = "Antigravity（agy）"
    can_ask = True
    warns_after_tool = False  # 改在下一次 PreInvocation 說
    tiers = (("flash-lite", "low"), ("hydrogen", "mid"), ("neon", "high"), ("carbon", "high"))
    config = ".agents/hooks.json"
    after_install = "還沒在 agy 上實測：開一次 session 後用 --health 確認有觸發，沒有就照 docs/agents/generic.md 做"

    def normalize(self, data):
        event = data.get("hookEventName")
        call = data.get("toolCall") if isinstance(data.get("toolCall"), dict) else {}
        out = {"hook_event_name": event, "session_id": data.get("conversationId"), "cwd": data.get("cwd"),
               "transcript_path": data.get("transcriptPath"), "model": data.get("modelName"),
               "tool_name": call.get("name"), "tool_input": call.get("args"), "tool_response": data.get("result")}
        if event == "PreInvocation":
            out["hook_event_name"] = "UserPromptSubmit" if data.get("invocationNum") == 0 else "Continue"
            out["prompt"] = data.get("lastUserInput")
        if event == "Stop":
            out["stop_hook_active"] = bool(data.get("continuationActive"))
            out["background_tasks"] = data.get("fullyIdle") is False
        return out

    def shell_command(self, tool_name, tool_input):
        command = tool_input.get("CommandLine") if tool_name == "run_command" and isinstance(tool_input, dict) else None
        return command if isinstance(command, str) else None

    def file_targets(self, tool_name, tool_input):
        path = tool_input.get("Path") if tool_name in _EDIT and isinstance(tool_input, dict) else None
        return [(_EDIT[tool_name], path)] if isinstance(path, str) else []

    def spawned(self, data, root):
        if data.get("tool_name") != "invoke_subagent":
            return None
        values = data.get("tool_input")
        wanted = values.get("Subagents") if isinstance(values, dict) else None
        # 不能指定模型，子代理沿用主對話的模型
        return Spawn([data.get("model") or "?"] * max(1, len(wanted) if isinstance(wanted, list) else 1))

    def context(self, event, text):
        return json.dumps({"injectSteps": [{"systemMessage": {"systemMessage": text}}]}, ensure_ascii=False)

    def decision(self, reason, ask=False):
        return json.dumps({"decision": "force_ask" if ask else "deny", "reason": reason}, ensure_ascii=False)

    def stop(self, reason):
        return json.dumps({"decision": "continue", "reason": reason} if reason else {}, ensure_ascii=False)

    def hooks(self, allow_push_main):
        # Windows 的 python3 可能是商店的空殼；其他系統常常只有 python3
        cmd = "%s ../%s --agent %s%s" % ("python" if os.name == "nt" else "python3", SCRIPT, self.name, " --allow-push-main" if allow_push_main else "")
        run = {"type": "command", "command": cmd, "timeout": 10}
        tools = "^(?:run_command|write_file|edit_file|%s|mcp_.*(?:browser|playwright|devtools).*)$"
        return {
            "SessionStart": [run],
            "PreInvocation": [run],
            "PreToolUse": [{"matcher": tools % "read_file|invoke_subagent", "hooks": [run]}],
            "PostToolUse": [{"matcher": tools % "ask_question", "hooks": [run]}],
            "Stop": [dict(run, timeout=30)],
        }

    def merge(self, existing, allow_push_main, remove=False):
        if existing is None:
            existing = {}
        if not isinstance(existing, dict):
            raise ValueError("最上層不是 JSON 物件")
        result = {k: v for k, v in existing.items() if k != KEY}
        if not remove:
            result[KEY] = self.hooks(allow_push_main)
        return result


AGENT = Agy()
