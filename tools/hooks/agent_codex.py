"""Codex。hook 設定在 .codex/hooks.json，要在 /hooks 核准後才會跑。"""
import re

from collab_adapters import BROWSER_TOOLS, Agent, Spawn, sh_command

# apply_patch 的檔案標頭行。官方 hooks 文件只說 tool_input.command 是 patch 文字，沒有列出標頭格式；
# 解析不到任何路徑時，核心改用整段 patch 文字做保守比對，不依賴這個格式。
_PATCH_HEADER = re.compile(r"^\*\*\* (?:Add|Update|Delete) File: (.+?)\s*$|^\*\*\* Move to: (.+?)\s*$", re.M)


class Codex(Agent):
    name = "codex"
    label = "Codex"
    tiers = (("luna", "low"), ("sol", "mid"), ("astra", "high"))
    env = ("CODEX_SANDBOX", "CODEX_THREAD_ID")
    config = ".codex/hooks.json"
    after_install = "hook 要先被信任才會跑：開 /hooks 核准 collab 的 hook（hook 或腳本有變動時要重新核准）"

    def file_targets(self, tool_name, tool_input):
        patch = self.patch_text(tool_name, tool_input)
        return [("edit", a or b) for a, b in _PATCH_HEADER.findall(patch)] if patch else []

    def patch_text(self, tool_name, tool_input):
        patch = tool_input.get("command") if tool_name == "apply_patch" and isinstance(tool_input, dict) else None
        return patch if isinstance(patch, str) else None

    def spawned(self, data, root):
        tool, values = data.get("tool_name"), data.get("tool_input")
        if not isinstance(tool, str) or not re.search(r"(?:^|[._])spawn_agent$", tool):
            return None
        return Spawn([values.get("model") if isinstance(values, dict) else None])

    def hooks(self, allow_push_main):
        # 不能回 ask：回了工具會照樣執行，所以 can_ask 是 False
        run = {"type": "command", "command": sh_command("$(git rev-parse --show-toplevel 2>/dev/null)", self.name, allow_push_main), "timeout": 10}
        # 預設只讓每個 hook 的 additionalContext 佔約 2500 token，STATE.md 可能被截成預覽
        start = dict(run, statusMessage="載入 STATE.md 與待答問題", additionalContextLimit=6000)
        return {
            "SessionStart": [{"matcher": "startup|resume|clear|compact", "hooks": [start]}],
            "UserPromptSubmit": [{"hooks": [run]}],
            "PreToolUse": [{"matcher": "^(?:Bash|PowerShell|apply_patch|(?:.*[._])?spawn_agent|" + BROWSER_TOOLS + ")$",
                            "hooks": [dict(run, statusMessage="檢查 collab 規則")]}],
            "PostToolUse": [{"matcher": "^(?:apply_patch|Bash|PowerShell)$", "hooks": [run]}],
            "Stop": [{"hooks": [dict(run, timeout=30, statusMessage="檢查是否還有沒 commit 的改動")]}],
        }


AGENT = Codex()
