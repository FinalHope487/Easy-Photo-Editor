"""Claude Code。hook 設定在 .claude/settings.json。"""
import os
import re

from collab_adapters import BROWSER_TOOLS, UNKNOWN_MODEL, Agent, Spawn, sh_command


# 桌面 app 與 CLI 裡會開 session 或傳訊給別的 session 的工具；start_session、SendMessage 另看參數
_SESSION_ACTIONS = {
    "mcp__ccd_session__start_session": "開新 session",
    "mcp__ccd_session__hand_off_to_session": "交接到新 session",
    "mcp__ccd_session__move_to_cloud": "把工作移到雲端 session",
    "mcp__ccd_session_mgmt__send_message": "傳訊給別的 session",
    "SendMessage": "傳訊給別的 session",
}
# SendMessage 也用來續傳本 session 的子代理：只認得出這幾種開頭是別的 session，用名稱叫的認不出來
_OTHER_SESSION = ("local_", "session_", "bridge:", "uds:")


class Claude(Agent):
    name = "claude"
    label = "Claude Code"
    loads_state = True  # CLAUDE.md 有 @STATE.md
    can_ask = True
    tiers = (("haiku", "low"), ("sonnet", "mid"), ("opus", "high"), ("fable", "high"))
    env = ("CLAUDECODE",)
    config = ".claude/settings.json"
    after_install = "開啟這個專案時接受專案信任對話框；改過設定檔後用 /hooks 確認載入。設定檔原本沒有 attribution 時會補上，提交與 PR 不再加 AI 署名"

    # 提交、PR 不加署名與 session 連結。不寫成 false：舊版會因此整份設定檔不讀
    settings = {"attribution": {"commit": "", "pr": "", "sessionUrl": False}}
    switches = ("ultracode",)
    entry_files = ("CLAUDE.md",)

    def check_docs(self, files, tracked, state_path, staged_text):
        # 查要提交的版本（index），不是工作目錄：工作目錄改好卻沒 add 的匯入不會進 commit
        if not ({"CLAUDE.md", "AGENTS.md"} & set(files)) or "CLAUDE.md" not in tracked:
            return []
        found = imports(staged_text("CLAUDE.md"))
        return ["CLAUDE.md 沒有整行 @%s 匯入" % need for need in ("AGENTS.md", state_path) if need not in found]

    def file_targets(self, tool_name, tool_input):
        if not isinstance(tool_input, dict):
            return []
        action = {"Edit": "edit", "Write": "edit", "MultiEdit": "edit", "NotebookEdit": "edit", "Read": "read"}.get(tool_name)
        path = tool_input.get("notebook_path" if tool_name == "NotebookEdit" else "file_path")
        return [(action, path)] if action and isinstance(path, str) else []

    def spawned(self, data, root):
        tool, values = data.get("tool_name"), data.get("tool_input")
        values = values if isinstance(values, dict) else {}
        if tool in ("Agent", "Task"):
            if values.get("subagent_type") == "fork":  # fork 沿用主對話的模型，填了 model 也沒用
                return Spawn([UNKNOWN_MODEL], "fork")
            return Spawn([values.get("model")])
        if tool != "Workflow":
            return None
        script = workflow_script(values, data.get("cwd") or root) or ""
        models = workflow_models(script) or [UNKNOWN_MODEL]
        repeats = workflow_repeats(script, "sonnet")
        seen = "腳本裡看到的模型：%s（看不出來的要自己向 user 說明）。%s" % ("、".join(
            "%s %d 處" % ("看不出來" if m == UNKNOWN_MODEL else m, models.count(m)) for m in sorted({m or "沒寫" for m in models})),
            "有 sonnet 寫在迴圈或函式裡（含 map、pipeline 的），數不出會開幾個；確定不多就逐個寫出來，例如 parallel([() => agent(...), () => agent(...)])。" if repeats else "")
        return Spawn(models, "workflow", repeats, seen)

    def session_action(self, data):
        tool, values = data.get("tool_name"), data.get("tool_input")
        values = values if isinstance(values, dict) else {}
        action = _SESSION_ACTIONS.get(tool)
        if tool == "mcp__ccd_session__start_session":
            # 這兩種只放一張卡片，user 點了才開；帶 proposal_id 是直接啟動舊提案
            if values.get("initiation") in ("offer", "own_initiative") and "proposal_id" not in values:
                return None
        if tool == "SendMessage" and not str(values.get("to") or "").startswith(_OTHER_SESSION):
            return None
        return action

    def answers(self, data):
        if data.get("tool_name") != "AskUserQuestion":
            return None
        response = data.get("tool_response")
        answers = response.get("answers") if isinstance(response, dict) else None
        return [str(v) for v in answers.values()] if isinstance(answers, dict) else []

    def hooks(self, allow_push_main):
        cmd = sh_command("${CLAUDE_PROJECT_DIR:-$(git rev-parse --show-toplevel)}", self.name, allow_push_main)
        run = {"type": "command", "command": cmd, "timeout": 10}
        return {
            "SessionStart": [{"matcher": "startup|resume|clear|compact", "hooks": [dict(run, statusMessage="載入待答問題")]}],
            "UserPromptSubmit": [{"hooks": [run]}],
            "PreToolUse": [{"matcher": "^(?:Bash|PowerShell|Agent|Task|Workflow|Edit|Write|MultiEdit|Read|"
                            + "|".join(_SESSION_ACTIONS) + "|" + BROWSER_TOOLS + ")$",
                            "hooks": [dict(run, statusMessage="檢查 collab 規則")]}],
            "PostToolUse": [{"matcher": "^(?:Edit|Write|MultiEdit|NotebookEdit|Bash|PowerShell|AskUserQuestion)$", "hooks": [run]}],
            "Stop": [{"hooks": [dict(run, timeout=30, statusMessage="檢查是否還有沒 commit 的改動")]}],
        }


AGENT = Claude()


def imports(text):
    """整行只有 @<路徑> 的匯入；略過 code fence（``` 與 ~~~，同字元且不短於開頭才算關閉）與 HTML 註解。"""
    found, fence, in_comment = [], None, False
    if text.startswith("﻿"):
        text = text[1:]
    for raw in text.replace("\r", "").split("\n"):
        if fence:
            m = re.match(r"^[ \t]*(`{3,}|~{3,})[ \t]*$", raw)
            if m and m.group(1)[0] == fence[0] and len(m.group(1)) >= fence[1]:
                fence = None
            continue
        line, out = raw, ""
        while True:
            if in_comment:
                i = line.find("-->")
                if i < 0:
                    line = ""
                    break
                line, in_comment = line[i + 3:], False
            else:
                i = line.find("<!--")
                if i < 0:
                    break
                out += line[:i]
                rest = line[i + 4:]
                j = rest.find("-->")
                if j < 0:
                    line, in_comment = "", True
                    break
                line = rest[j + 3:]
        line = out + line
        m = re.match(r"^[ \t]*(`{3,}|~{3,})", line)
        if m:
            fence = (m.group(1)[0], len(m.group(1)))
            continue
        if re.fullmatch(r"@\S+\s*", line):
            name = line.strip()[1:]
            while name.startswith("./"):
                name = name[2:]
            found.append(name)
    return found


def workflow_script(values, cwd):
    """Workflow 要跑的腳本內容；用名稱叫已存的 workflow，或檔案讀不到時回 None。"""
    path = values.get("scriptPath")
    if isinstance(path, str) and path:
        try:
            with open(os.path.join(cwd, path), encoding="utf-8") as handle:
                return handle.read()
        except (OSError, ValueError):
            return None
    script = values.get("script")
    return script if isinstance(script, str) else None


# ---- workflow 腳本：每個 agent() 用哪個模型 ----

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


_LEVEL_MAX = 5000  # 一個敘述超過這麼長就不細看，當成可能跑很多次，免得大腳本拖慢 hook


def _runs_once(levels):
    """呼叫外面每一層（由外到內）都沒有迴圈或函式本體才回 True。只是當別人的參數（Promise.all([...])、JSON.stringify(...)）只會跑一次。"""
    if len(levels) > 50 or any(len(level) > _LEVEL_MAX for level in levels):
        return False
    levels = ["".join(level) for level in levels]
    for k, text in enumerate(levels):
        if re.search(r"\b(?:for|while|do|function)\b", text):
            return False
        if "=>" in text and not (  # 函式本體只認 parallel([() => agent(...)])
            k >= 2 and re.match(r"\s*(?:async\s*)?\(\)\s*=>", text) and text.count("=>") == 1
            and levels[k - 1].strip() == "[" and re.search(r"(?<![\w$.])parallel\s*\($", levels[k - 2])
        ):
            return False
        if re.search(r"\)\s*\{$", text) and not re.search(r"\b(?:if|catch|switch)\s*\(\)\s*\{$", text):
            return False  # 物件或類別裡的方法
    return True


def _single_calls(code):
    """確定只會跑一次的 agent( 的括號位置。每一層只留目前這個敘述或項目，裡面已結束的括號縮成一對。"""
    levels, blocks, found = [[]], [True], set()
    for i, c in enumerate(code):
        level = levels[-1]
        if c in "([{":
            level.append(c)
            if c == "(" and re.search(r"(?<![\w$.])agent\s*$", code[max(0, i - 40):i]) and _runs_once(levels[:52]):
                found.add(i)
            blocks.append(c == "{" and re.search(r"(?:^|\)|=>|\b(?:else|try|finally|do))\s*\{$", "".join(level[-40:])) is not None)
            levels.append([])
        elif c in ")]}" and len(levels) > 1:
            was_block = blocks.pop()
            levels.pop()
            levels[-1].append(c)
            if was_block and not re.search(r"=>\s*\{\}$", "".join(levels[-1][-40:])) and not re.match(r"\s*(?:else|catch|finally|while)\b", code[i + 1:i + 40]):
                levels[-1] = []
        elif c == ";" or c == "," and not blocks[-1] or c == "\n" and blocks[-1] and _ends_statement(level, code[i:i + 80]):
            levels[-1] = []
        else:
            level.append(c)
    return found


def _ends_statement(level, rest):
    """沒寫分號時，這個換行是不是一句的結尾：前面是完整的運算式，後面接一個新的字。"""
    before = "".join(level[-60:]).rstrip()
    after = re.match(r"\s*([\w$]+)", rest)
    if not after or after.group(1) in ("else", "catch", "finally", "while", "in", "of", "instanceof"):
        return False
    if re.search(r"\b(?:for|while|if)(?:\s+await)?\s*\(\)$|\b(?:else|do|await|async|return|new|typeof|const|let|var|of|in)$", before):
        return False
    return re.search(r"[\w$)\]}]$", before) is not None


def workflow_repeats(script, family):
    """用到這個模型的 agent() 有沒有可能跑很多次（在迴圈、函式、map 或 pipeline 裡），那樣就數不出會開幾個。"""
    code, literals = _mask_js(script)
    calls, single = _calls(code), _single_calls(code)
    for name in re.finditer(r"(?<![\w$.])agent\s*\(", code):
        close, commas = calls.get(name.end() - 1, (None, []))
        if close is None or not commas or name.end() - 1 in single:
            continue
        if family in (_options_model(code, literals, commas[0] + 1, commas[1] if len(commas) > 1 else close) or "").lower():
            return True
    return False


def workflow_models(script):
    """腳本裡每個 agent() 的模型。只認寫死在呼叫裡的；用變數、展開或別的 workflow 帶入時是 UNKNOWN_MODEL。
    不是安全邊界：刻意把名稱拆開組出來的呼叫看不到。"""
    code, literals = _mask_js(script)
    models = [UNKNOWN_MODEL] * len(re.findall(r"(?<![\w$.])workflow\s*\(", code))
    models += [UNKNOWN_MODEL] * sum(literals.get(m.end()) == "fork" for m in re.finditer(r"\bagentType\s*:\s*", code))  # fork 沿用主對話的模型
    calls = _calls(code)
    for name in re.finditer(r"(?<![\w$.])agent\b(\s*\()?", code):
        if not name.group(1):
            if not re.match(r"\s*:", code[name.end():name.end() + 20]) or not re.search(r"[{,]\s*$", code[max(0, name.start() - 80):name.start()]):
                models.append(UNKNOWN_MODEL)  # 把 agent 存成別的名字；{agent: ...} 只是欄位名稱
            continue
        close, commas = calls.get(name.end() - 1, (None, []))
        if close is None:
            models.append(None)
        elif commas:
            models.append(_options_model(code, literals, commas[0] + 1, commas[1] if len(commas) > 1 else close))
        else:
            models.append(UNKNOWN_MODEL if "..." in code[name.end():close] else None)
    return models
