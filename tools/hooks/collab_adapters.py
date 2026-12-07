"""兩個 agent 的 hook 輸入差異，全部集中在這裡。

核心（collab_hook.py）只呼叫這個模組，不直接判斷是哪個 agent。
共用的部分（兩邊格式相同）：
  - Bash 工具：tool_input.command 是指令（字串；有些版本是陣列，shell_command 會接成字串）
需要各自處理的部分：
  - 改檔工具：Claude 的 Edit／Write 給 tool_input.file_path，NotebookEdit 給 tool_input.notebook_path；
    Codex 的 apply_patch 給 tool_input.command，內容是整段 patch 文字
  - 讀檔工具：Claude 有 Read 工具；Codex 讀檔走 Bash，沒有 Read
"""
import re
import shlex

SHELL_TOOLS = ("Bash", "PowerShell")

# apply_patch 的檔案標頭行。格式依 Codex 的 apply_patch 工具慣例撰寫，
# 官方 hooks 文件只說明 tool_input.command 是 patch 文字，沒有列出標頭格式。
# 解析不到任何路徑時，核心改用整段 patch 文字做保守比對，不依賴這個格式。
_PATCH_HEADER = re.compile(
    r"^\*\*\* (?:Add|Update|Delete) File: (.+?)\s*$|^\*\*\* Move to: (.+?)\s*$",
    re.M,
)


def shell_command(agent, tool_name, tool_input):
    """回傳要檢查的 shell 指令字串；不是 shell 工具就回傳 None。

    官方文件只說 Bash 的 tool_input.command 是指令，沒有說型別。shell 工具有些版本把指令
    寫成陣列（例如 ["bash", "-lc", "git push origin main"]），陣列就逐項加引號接成一個字串，
    交給核心用同一套規則檢查，不能因為型別不是字串就整個放行。
    """
    if tool_name in SHELL_TOOLS and isinstance(tool_input, dict):
        command = tool_input.get("command")
        if isinstance(command, str):
            return command
        if isinstance(command, list) and command and all(isinstance(x, str) for x in command):
            return " ".join(shlex.quote(x) for x in command)
    return None


def exit_code(agent, tool_response):
    """shell 工具的結束碼；拿不到就回傳 None（呼叫端不記候選）。

    兩個平台的 PostToolUse 是否帶結束碼、欄位叫什麼，官方文件都沒寫清楚，也還沒實機驗證，
    所以只接受明確是整數的常見欄位，猜不到就當成不知道。
    """
    if not isinstance(tool_response, dict):
        return None
    for holder in (tool_response, tool_response.get("metadata")):
        if not isinstance(holder, dict):
            continue
        for key in ("exit_code", "exitCode", "returncode", "return_code"):
            value = holder.get(key)
            if isinstance(value, int) and not isinstance(value, bool):
                return value
    return None


def file_targets(agent, tool_name, tool_input):
    """回傳 [(動作, 路徑)]。動作是 "edit" 或 "read"，路徑可能是相對路徑。"""
    if not isinstance(tool_input, dict):
        return []
    if agent == "claude":
        if tool_name == "NotebookEdit":
            path = tool_input.get("notebook_path")
            return [("edit", path)] if isinstance(path, str) else []
        path = tool_input.get("file_path")
        if not isinstance(path, str):
            return []
        if tool_name in ("Edit", "Write", "MultiEdit"):
            return [("edit", path)]
        if tool_name == "Read":
            return [("read", path)]
        return []
    if agent == "codex":
        if tool_name == "apply_patch":
            patch = tool_input.get("command")
            if isinstance(patch, str):
                found = [a or b for a, b in _PATCH_HEADER.findall(patch)]
                return [("edit", p) for p in found]
        return []
    return []


def patch_text(agent, tool_name, tool_input):
    """Codex 的 apply_patch 原文；其他情況回傳 None。供保守比對使用。"""
    if agent == "codex" and tool_name == "apply_patch" and isinstance(tool_input, dict):
        patch = tool_input.get("command")
        if isinstance(patch, str):
            return patch
    return None
