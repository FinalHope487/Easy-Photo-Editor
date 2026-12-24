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


# ---- Claude 的 workflow 腳本：每個 agent() 用哪個模型 ----

UNKNOWN_MODEL = "?"


def _mask_js(text):
    """把字串、樣板、註解、正規表示式換成等長空白（字串留一個 S），回傳（遮過的碼, {起點: 字面值}）。"""
    out, literals, depth, i, size = list(text), {}, [], 0, len(text)

    def wipe(start, end, mark=" "):
        for k in range(start, min(end, size)):
            out[k] = "\n" if text[k] == "\n" else " "
        out[start] = mark

    while i < size:
        c = text[i]
        if text.startswith("//", i) or text.startswith("/*", i):
            end = text.find("\n" if text[i + 1] == "/" else "*/", i + 2)
            end = size if end < 0 else end + (0 if text[i + 1] == "/" else 2)
            wipe(i, end)
        elif c == "/" and re.search(r"(?:^|[=(,:;!&|?{}\[\n>]|\breturn)\s*$", "".join(out[max(0, i - 40):i])):
            end, in_class = i + 1, False
            while end < size and text[end] != "\n" and (in_class or text[end] != "/"):
                in_class = text[end] == "[" or (in_class and text[end] != "]")
                end += 2 if text[end] == "\\" else 1
            end += 1
            wipe(i, end)
        elif c in "'\"":
            end = i + 1
            while end < size and text[end] != c:
                end += 2 if text[end] == "\\" else 1
            literals[i] = text[i + 1:end]
            end += 1
            wipe(i, end, "S")
        elif c == "`" or (c == "}" and depth and depth[-1] == 0):
            if c == "}":
                depth.pop()
            end = i + 1
            while end < size and text[end] != "`" and not text.startswith("${", end):
                end += 2 if text[end] == "\\" else 1
            if text.startswith("${", end):
                depth.append(0)
                end += 2
            else:
                if c == "`":
                    literals[i] = text[i + 1:end]
                end += 1
            wipe(i, end, "S" if c == "`" else " ")
        else:
            if depth and c in "{}":
                depth[-1] += 1 if c == "{" else -1
            end = i + 1
        i = end
    return "".join(out), literals


_MODEL_VALUE = re.compile(r"(?:model|S)\s*:\s*(S)\s*[,}]")
_MODEL_KEY = re.compile(r"(?:model\b|S\s*:)")


def _options_model(code, literals, start, end):
    """agent() 第二個參數裡最外層的 model：字面值、None（沒寫）或 UNKNOWN_MODEL。"""
    body = code[start:end].strip()
    if not body:
        return None
    if body[0] != "{":
        return UNKNOWN_MODEL
    level, found, before = 0, None, ""
    for at in range(start, end):
        c = code[at]
        if c in "([{":
            level += 1
        elif c in ")]}":
            level -= 1
        elif level == 1 and code.startswith("...", at):
            return UNKNOWN_MODEL
        elif level == 1 and before in ("{", ",") and _MODEL_KEY.match(code, at, end) and literals.get(at, "model") == "model":
            value = _MODEL_VALUE.match(code, at, end)
            found = literals.get(value.start(1), UNKNOWN_MODEL) if value else UNKNOWN_MODEL
        if not c.isspace():
            before = c
    return found


def _calls(code):
    """每個左括號的位置 → (右括號位置, 最外層逗號位置)。沒關的括號不列。只掃一遍，壞腳本也不會變慢。"""
    done, stack = {}, []
    for at, c in enumerate(code):
        if c in "([{":
            stack.append((at, []))
        elif c in ")]}" and stack:
            start, commas = stack.pop()
            done[start] = (at, commas)
        elif c == "," and stack:
            stack[-1][1].append(at)
    return done


def workflow_models(script):
    """腳本裡每個 agent() 的模型。只認寫死在呼叫裡的；用變數、展開或別的 workflow 帶入時是 UNKNOWN_MODEL。
    不是安全邊界：刻意把名稱拆開組出來的呼叫看不到，所以 workflow 仍要 user 同意。"""
    code, literals = _mask_js(script)
    models = [UNKNOWN_MODEL] * len(re.findall(r"(?<![\w$.])workflow\s*\(", code))
    calls = _calls(code)
    for name in re.finditer(r"(?<![\w$.])agent\b(\s*\()?", code):
        if not name.group(1):
            models.append(UNKNOWN_MODEL)
            continue
        close, commas = calls.get(name.end() - 1, (None, []))
        if close is None:
            models.append(None)
        elif commas:
            models.append(_options_model(code, literals, commas[0] + 1, commas[1] if len(commas) > 1 else close))
        else:
            models.append(UNKNOWN_MODEL if "..." in code[name.end():close] else None)
    return models
