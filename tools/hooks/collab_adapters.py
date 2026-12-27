"""各家 agent 工具的共同介面。

每一家一個檔 `agent_<名稱>.py`，裡面有 `AGENT = <Agent 的子類別>()`；核心（collab_hook.py）只透過這個介面做事，
不寫任何一家的名字。要多支援一家，就在同一個目錄加一個 agent_<名稱>.py，並在 docs/agents/ 加同名的說明檔。

這裡的預設值代表「沒有特別能力的工具」：不會自動載入 STATE.md、不能跳出同意視窗、看不到開代理的動作。
"""
import importlib
import json
import os
import re
import shlex
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
UNKNOWN_MODEL = "?"
SCRIPT = "tools/hooks/collab_hook.py"

# 瀏覽器類 MCP 工具：collab_hook.py 用同一組字樣擋 file:// 開頁
BROWSER_TOOLS = "mcp__.*(?:browser|playwright|devtools|cua_repl).*"


class Spawn:
    """一次「開代理」。models 是每個代理的模型名稱：None＝沒填，UNKNOWN_MODEL＝看不出來。
    repeats＝中階模型寫在會跑很多次的地方，數不出幾個。seen＝要一起告訴 agent 的補充。"""

    def __init__(self, models, kind="model", repeats=False, seen=""):
        self.models, self.kind, self.repeats, self.seen = models, kind, repeats, seen


class Agent:
    name = ""  # --agent 的值，也是 docs/agents/ 的檔名
    label = ""  # 給人看的名稱
    loads_state = False  # 開工時已自動載入 STATE.md，不用再注入
    can_ask = False  # hook 能不能跳出同意視窗
    warns_after_tool = True  # 工具跑完後能不能把文字放進上下文
    tiers = ()  # ((模型名稱裡的字, "low"｜"mid"｜"high"), ...)，由上往下比對
    env = ()  # 這個工具執行指令時會設的環境變數：git hook 用來認出不是人在終端機
    config = ""  # hook 設定檔的專案相對路徑
    after_install = ""  # 裝完之後 user 還要做的事
    switches = ()  # user 打出來只是打開某個模式的關鍵字，不算同意
    settings = {}  # hook 之外要寫進設定檔的鍵；專案已經有這個鍵就不動
    entry_files = ()  # 這家專用的入口檔，文件檢查會看它引用的路徑

    def check_docs(self, files, tracked, state_path, staged_text):
        """commit 前檢查這家的入口檔，回傳問題清單。files 是這次暫存的檔，staged_text(路徑) 是要提交的內容。"""
        return []

    # ---- 讀進來的資料 ----
    def normalize(self, data):
        """把這家的 hook 輸入換成共同格式：hook_event_name、session_id、cwd、prompt、tool_name、tool_input、tool_response。"""
        return data

    def shell_command(self, tool_name, tool_input):
        """要檢查的 shell 指令字串；不是 shell 工具就回傳 None。有些版本把指令寫成陣列，逐項加引號接起來一樣檢查。"""
        if tool_name in ("Bash", "PowerShell") and isinstance(tool_input, dict):
            command = tool_input.get("command")
            if isinstance(command, str):
                return command
            if isinstance(command, list) and command and all(isinstance(x, str) for x in command):
                return " ".join(shlex.quote(x) for x in command)
        return None

    def file_targets(self, tool_name, tool_input):
        """[(動作, 路徑)]。動作是 "edit" 或 "read"，路徑可能是相對路徑。"""
        return []

    def patch_text(self, tool_name, tool_input):
        """改檔工具給的是整段 patch 時回傳原文，供解析不到路徑時保守比對。"""
        return None

    def spawned(self, data, root):
        """這次呼叫是在開代理就回傳 Spawn，不是就回傳 None。"""
        return None

    def session_action(self, data):
        """這次呼叫不經 user 點選就會開新 session 或傳訊給別的 session 時，回傳動作說明；不是就回傳 None。"""
        return None

    def answers(self, data):
        """這次是問答工具時，回傳 user 選的或填的內容（字串清單）；不是就回傳 None。"""
        return None

    # ---- 印出去的回覆 ----
    def context(self, event, text):
        """把文字放進 agent 的上下文。"""
        if event == "PostToolUse":
            return json.dumps({"hookSpecificOutput": {"hookEventName": event, "additionalContext": text}}, ensure_ascii=False)
        return text

    def decision(self, reason, ask=False):
        return json.dumps({"hookSpecificOutput": {
            "hookEventName": "PreToolUse", "permissionDecision": "ask" if ask else "deny", "permissionDecisionReason": reason,
        }}, ensure_ascii=False)

    def stop(self, reason):
        """reason 有內容就擋一次結束，沒有就放行。"""
        return json.dumps({"decision": "block", "reason": reason} if reason else {}, ensure_ascii=False)

    # ---- hook 設定檔 ----
    def hooks(self, allow_push_main):
        """{事件: [{"matcher": ..., "hooks": [...]}]}。"""
        return {}

    def merge(self, existing, allow_push_main, remove=False):
        """回傳合併後的設定；只動自己的項目。existing 不是這家的格式就丟 ValueError。"""
        if existing is None:
            existing = {}
        if not isinstance(existing, dict):
            raise ValueError("最上層不是 JSON 物件")
        hooks = existing.get("hooks", {})
        if not isinstance(hooks, dict):
            raise ValueError("hooks 不是物件")
        ours, result, new_hooks = self.hooks(allow_push_main), dict(existing), {}
        for event, groups in hooks.items():
            if not isinstance(groups, list):
                raise ValueError("hooks.%s 不是陣列" % event)
            if event not in ours:
                new_hooks[event] = groups
                continue
            kept, removed = [], False
            for group in groups:
                if isinstance(group, dict) and isinstance(group.get("hooks"), list):
                    handlers = [h for h in group["hooks"] if not (isinstance(h, dict) and SCRIPT in str(h.get("command", "")))]
                    if len(handlers) != len(group["hooks"]):
                        removed = True
                        if not handlers:
                            continue
                        group = dict(group, hooks=handlers)
                kept.append(group)
            if kept or not removed:
                new_hooks[event] = kept
        for event, groups in ({} if remove else ours).items():
            new_hooks.setdefault(event, []).extend(groups)
        result["hooks"] = new_hooks
        for key, value in ({} if remove else self.settings).items():
            result.setdefault(key, value)
        return result

    def tier(self, model):
        """low、mid、high；沒填回傳 None，認不得回傳 other。"""
        if not isinstance(model, str) or not model.strip():
            return None
        return next((tier for word, tier in self.tiers if word in model.lower()), "other")


def sh_command(base, agent, allow_push_main):
    """用 sh 啟動共用腳本。腳本缺檔時以結束碼 1 收場（非阻擋錯誤）；結束碼 2 代表「阻擋」，不能出現在這裡。"""
    return "sh -c 'f=\"%s/%s\"; [ -f \"$f\" ] || { echo \"collab hook: 找不到 $f\" >&2; exit 1; }; exec python3 \"$f\" --agent %s%s'" % (
        base, SCRIPT, agent, " --allow-push-main" if allow_push_main else "")


def names():
    """有哪幾家：看同目錄的 agent_<名稱>.py。"""
    return tuple(sorted(n[len("agent_"):-3] for n in os.listdir(HERE) if re.match(r"agent_[a-z0-9]+\.py$", n)))


def load(name):
    if name not in names():
        raise ValueError("--agent 必須是 %s" % " 或 ".join(names()))
    if HERE not in sys.path:
        sys.path.insert(0, HERE)
    return importlib.import_module("agent_" + name).AGENT


def exit_code(tool_response):
    """shell 工具的結束碼；拿不到就回傳 None（呼叫端不記候選）。
    各家的 PostToolUse 是否帶結束碼、欄位叫什麼，官方文件都沒寫清楚，所以只接受明確是整數的常見欄位。"""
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
