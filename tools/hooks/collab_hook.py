#!/usr/bin/env python3
"""collab-kit-init 的 agent hook 共用核心。各家工具的差異在 agent_<名稱>.py，這裡不寫任何一家的名字。

用法（由 hook 設定呼叫，從 stdin 讀 JSON）：
    collab_hook.py --agent <名稱> [--allow-push-main]
手動跑（人或 agent，不讀 stdin）：
    collab_hook.py --start                 沒有 hook 的工具開工時跑：印出未答題、別的 session 沒做完的事，並給開工代碼
    collab_hook.py --finish <開工代碼>      沒有 hook 的工具回報前跑：列出開工後變成未提交的檔、待做與未答題
    collab_hook.py --health [--project DIR]
    collab_hook.py --skip-update <commit> [--project DIR]
    collab_hook.py --note <清單代碼> add rule|todo|wait "內容" | done <編號> "原因" [確認碼] | list
    --health 印出每個 agent 最後一次實際觸發 hook 的時間與事件；從沒觸發過印「未觸發」。
    每次 hook 執行都會把時間寫進 git 目錄的 `collab-heartbeat/<agent>`（寫不進去不影響護欄）

事件：
  專案文件（STATE.md、QUESTIONS.md、ROADMAP.md、ROADMAP/、DESIGN.md）的位置：.collab-kit-manifest 的
  `# option:` 行有 layout=docs 時在 docs/ 底下，否則在專案根目錄。
  SessionStart  開工注入：
                - QUESTIONS.md 有未答題（`## Q<編號>` 標題）時，要求開始本輪任務前先用內建問答工具全部問完，
                  與本輪無關的題也問，答案排進之後的工作。source＝compact（同一輪的上下文壓縮）時不注入
                - STATE.md 全文；工具已自動載入的（loads_state）不注入。
                  STATE.md 超過 6 KiB，或〈目標〉〈下一步〉缺少、重複、空白時，注入內容後附上警告
                - 開工基線：HEAD 與當下未提交的檔記進 git 目錄（`collab-baseline`），同一 session 只記第一次，給 Stop 比對
                - session 清單（git 目錄的 `collab-session/<代碼>.jsonl`，由 agent 用 --note 記）：本 session 還有效的項目，
                  劃掉分兩步：第一次只問問題並給確認碼，帶著確認碼再執行才劃掉。含上下文壓縮（compact）之後；非 compact 時另列別的 session 沒做完的待做與等候，要 agent 問 user 怎麼處理
  UserPromptSubmit  每則 user 訊息帶出 session 清單，並要 agent 先把這則訊息裡要記的記下（要求／待做／等候）
  PostToolUse   檔案工具改過的路徑
                記進 git 目錄（`git rev-parse --git-path collab-close-round`），不寫工作樹。
                shell 工具（Bash／PowerShell）：同一 session 同一程式先失敗、後用不同指令成功時，記一筆
                「成功方法」候選到 git 目錄的 `collab-recipes/`（只記指令、平台與時間，不存輸出），
                等專項整理時判斷要不要寫進 docs/troubleshooting.md。拿不到結束碼的平台不記（欄位未實機驗證）
  Stop          本 session 用檔案工具改過、還沒 commit 的檔還在，就擋一次結束回合，提醒照
                docs/procedures/close-round.md 收尾；同一批編輯只提醒一次，再改過才再提醒。
                開工後才變成未提交的其他檔（shell 或別的 session 改的），以及開工後 ROADMAP.md、ROADMAP/ 新增的行，
                只在本來就要擋時順便列出，不單獨擋：它們多半不是本輪的事，為此續跑一次只是浪費額度。QUESTIONS.md 有本 session 開工注入或先前提醒都沒列過的未答題時，
                也擋一次，要 agent 在結束前用內建問答工具問完（每題同一 session 只提醒一次）。只提醒，不 commit、不 push。
                session 清單還有「待做」時也擋一次，每則 user 訊息之後最多一次；「等候」不擋。
                stop_hook_active（已續跑過一次）或 background_tasks（只是暫停等背景工作）時不擋
  PreToolUse    - Bash／PowerShell：
                  · git push 到 main / master／預設分支（--allow-push-main 或長期授權放行時略過）與 force push：需要 user 同意；
                    user 這一輪就叫 agent 推 main 時，用 --note allow push 登記原話後放行（force push 不適用）
                  · 用 file:// 開本機頁面：擋下
                  · 跑全套測試（docs/testing.md 的 `<!-- collab:full-suite: 指令 -->` 清單，加上不帶範圍的
                    pytest、npm test 等通用指令）：同一 session 同一指令第 1 次擋下要 agent 確認需要全套，再執行一次放行
                  · Windows 上含反斜線的 sed -i／perl -i：同一 session 同一指令第 1 次擋下，建議改用腳本檔或編輯工具
                - 開代理：低階與每則 user 訊息 3 個以內的中階模型放行，寫在 workflow 裡也一樣；沒填 model 擋下要求明填；
                  高階、fork、更多或數不出幾個的中階、看不出模型的擋下，user 同意後用 --note <清單代碼> allow 登記才放行
                - 開新 session、傳訊給別的 session：不經 user 點選就會發生的需要 user 同意（start_session 的
                  offer／own_initiative 只放卡片，不攔）；目前只有 Claude Code 認得出來
                - 檔案工具：碰 .env 與金鑰、憑證類檔案需要 user 同意
                - 受保護檔分兩步，同一 session、同一組檔各自計數：kit 擁有的規則檔（AGENTS.md、docs/procedures/*.md、docs/agents/*.md），
                  以及公開契約與介面規範（docs/spec.md、DESIGN.md）。第 1 次 deny：規則檔要 agent 想想該不該放別處
                  （docs/project-rules.md、STATE.md、DECISIONS.md，或寫進 QUESTIONS.md 等 user 決定回提 kit），
                  契約檔要 agent 確認 user 已明確批准；第 2 次起，能跳出同意視窗的工具（can_ask）由 user 當場決定；
                  不能的第 2 次 deny 並要 agent 用問答工具問 user，第 3 次起放行（user 已同意）。
                  deny 的理由都附「還沒問過 user 時」的做法：不重試、不停下來等，在 QUESTIONS.md 開一題
                  （契約檔另寫 <檔名>.proposed.md），先做不依賴它的工作，做完和其他題一起問；user 同意後再改。
                  沒答的題下次開工由 SessionStart 要求再問。
                  次數記在 git 目錄（`git rev-parse --git-path collab-rules-edit`）；讀寫失敗或紀錄壞掉一律退回 deny。
                  Bash 改受保護檔不偵測（不猜 Bash）

刻意不做的事：不用正規表示式去猜 Bash 指令會不會改檔或讀密鑰檔。那種偵測又誤擋又漏擋，
而且 hook 本來就不是強制邊界；受保護的檔案只看檔案工具的路徑。

需要 user 同意的動作（push main、force push、密鑰檔、受保護檔第 2 次起）：can_ask 的工具跳出同意視窗，由 user 按允許後
由 agent 執行；其他的一律 deny，理由裡寫明「請用內建問答工具問 user」；push 與密鑰檔另寫「user 同意後由 user 自己執行」。
放行推送時會在 git 目錄留一次性的記號，讓 git 的 pre-push（git_guard.py）知道這次已經問過。

hook 只是護欄，不是強制邊界：各家的文件都說明 hook 逾時或出錯時工具會照常執行。
本腳本出錯一律以結束碼 1 加 stderr 說明收場（視為非阻擋錯誤、會顯示出來），
絕不使用結束碼 2：它代表「阻擋」，腳本缺檔或壞掉不能變成整個工作被擋死。
"""
import contextlib
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

if os.name == "nt":
    import msvcrt
else:
    import fcntl

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import collab_adapters as adapters  # noqa: E402
import grants  # noqa: E402

STATE_MAX_CHARS = 9000  # 注入內容的上限有的工具是 10,000 字元，留一點餘裕
STATE_MAX_BYTES = 6144  # 規則檔〈撰寫文件〉的 STATE.md 上限；doc_check.py 在 commit 時同樣檢查
STATE_SECTIONS = ("目標", "下一步")
STORE = "collab-close-round"  # 收尾提醒的紀錄放在 git 目錄下，不進工作樹
NO_FILE = "0" * 40  # git log --raw 表示「檔案已刪除」的 blob
SHOWN = 20
REMINDER = (
    "這些檔案你改過但還沒 commit：{files}。照 docs/procedures/close-round.md 收尾。"
    "如果是驗證沒過、工作未完成、user 明確要求不 commit 或含密鑰檔而不能 commit，在回報寫明原因。"
)

class AskUser(str):
    """需要 user 當下同意的動作。能跳出同意視窗的工具交給 user 按；不能的擋下並附 no_ask_tail。"""

    def __new__(cls, text, no_ask_tail):
        obj = str.__new__(cls, text)
        obj.no_ask_tail = no_ask_tail
        return obj


class DenyOnce(str):
    """同一 session、同一個 key 只擋第 1 次的提醒（內容是理由）。紀錄壞掉時放行：這是提醒，不是保護。"""

    def __new__(cls, text, store, key):
        obj = str.__new__(cls, text)
        obj.store, obj.key = store, key
        return obj


ASK_TAIL = "user 在權限提示按允許，agent 就照這條執行；拒絕就不做。"
NO_ASK_TAIL = "請用內建問答工具向 user 確認；user 同意後，由 user 自己執行這條指令。"
REASON_PUSH_MAIN = AskUser("需 user 同意：push 到 main / master 或預設分支（規則檔〈必須先問 user〉）。", NO_ASK_TAIL)
REASON_FORCE = AskUser("需 user 同意：force push（規則檔〈必須先問 user〉）。", NO_ASK_TAIL)
REASON_DELETE_MAIN = AskUser("需 user 同意：刪除遠端的 main / master 或預設分支（救不回來時等同遺失資料）。", NO_ASK_TAIL)
REASON_GRANT = AskUser(
    "需 user 同意：這會新增或改動 user 的長期授權，之後所有專案都不再問。", "請 user 自己在終端機執行這行指令。"
)
REASON_SECRET = AskUser(
    "需 user 同意：讀取、寫入或提交 .env、金鑰、憑證類檔案（規則檔〈必須先問 user〉）。",
    "請用內建問答工具向 user 確認；user 同意後，由 user 自己處理。",
)
REASON_SESSION = AskUser(
    "需 user 同意：{action}（規則檔〈必須先問 user〉）。同意一次只做一次。", "請由 user 自己操作。"
)
DEFER = (
    "還沒問過 user 就先別重試，也不要為這件事停下來等 user：把預計改什麼、改哪個檔、為什麼寫成 QUESTIONS.md 的一題"
    "{proposal}，先做本輪不依賴它的工作，做完再和其他題一起用內建問答工具問 user。"
    "user 同意後再改一次；不同意或沒答就不改，題留在檔案，下次開工會再問。"
)
PROPOSAL_CONTRACT = "（{path} 另把修改後的完整內容寫進同目錄的 <檔名>.proposed.md，例如 docs/spec.proposed.md）"
REASON_RULES_FIRST = (
    "{path} 由 kit 擁有，每次重裝整份覆寫。先想想這段內容有沒有更適合的地方："
    "本專案專屬的規則、授權、指令寫進 docs/project-rules.md；現況約束寫進 STATE.md；"
    "決定寫進 DECISIONS.md；若認為是各專案都適用的改進，寫進 QUESTIONS.md 等 user 決定是否回提 kit。"
    "確認非改 {path} 不可、而且 user 已同意，再改一次會交給 user 確認。"
)
REASON_CONTRACT_FIRST = (
    "{path} 是公開契約或介面規範，要 user 明確批准這次修改才能改（agent 自己判斷該改不算）。"
    "user 已同意，再改一次會交給 user 確認。"
)
REASON_RULES_WHY = "{path} 由 kit 擁有，重裝會被覆寫；agent 已被提醒改放 docs/project-rules.md 等處，仍要改"
REASON_CONTRACT_WHY = "{path} 是公開契約或介面規範，要 user 明確批准"
GATE_TAIL = "按允許就改這一次；拒絕就不改。"
REASON_GATE_NO_ASK = "這個工具不能跳出同意視窗：user 已在內建問答工具裡同意這次修改，再改一次即放行。"
REASON_GATE_BROKEN = "{path} 受保護，但編輯次數紀錄無法使用，照舊擋下。"
REASON_PATCH_UNPARSED = (
    "這個 patch 解析不到檔案標頭，但內容提到受保護的 {path}。改用 `*** Update File: <路徑>` 標頭重送，"
    "hook 才能照流程交給 user 決定。"
)
RULES_STORE = "collab-rules-edit"  # 受保護檔編輯嘗試次數，放在 git 目錄下
CONTRACT_FILES = ("docs/spec.md", "DESIGN.md", "docs/DESIGN.md")  # DESIGN.md 依 layout 在根目錄或 docs/


class GatedEdit(tuple):
    """check_files 回傳這個型別，表示這次要改受保護檔（內容是相對路徑，已排序）。"""


REASON_FULL_SUITE = (
    "這條指令會跑全套測試（{command}）。commit 本身不是跑全套的理由：只跑涵蓋本次改動的測試，"
    "可在既有入口加路徑、-k 等聚焦參數（範圍照 docs/procedures/verification.md 與 docs/testing.md）。"
    "確認本輪真的需要全套（改到共用介面或資料格式、全域設定、無法界定影響範圍），再執行一次會放行，並在回報寫出理由。"
)
REASON_WINDOWS_SED = (
    "Windows 上 shell 內含反斜線的 sed -i／perl -i 常被多層跳脫（Git Bash、PowerShell、引號）改壞檔案內容。"
    "改用編輯工具，或把替換寫成 Python 腳本檔再執行。確定這條沒問題，再執行一次會放行。"
)
FULL_SUITE_STORE = "collab-full-suite"
SED_STORE = "collab-windows-sed"

# 檔名（basename）符合就視為密鑰或憑證類檔案。.env.example 之類的範本不算。
SECRET_NAME = [
    re.compile(p, re.I)
    for p in (
        r"^\.env$",
        r"^\.env\.(?!example$|sample$|template$|dist$).+$",
        r"\.pem$",
        r"\.key$",
        r"\.(p12|pfx|jks|keystore)$",
        r"^id_(rsa|dsa|ecdsa|ed25519)$",
        r"^credentials(\.json)?$",
        r"^\.(netrc|pypirc|npmrc)$",
        r"^service[-_]?account.*\.json$",
        r"^secrets?\.(json|ya?ml|toml)$",
    )
]

_WORD = re.compile(r"[^\s'\"`<>|;&()=]+")
_PUSH = re.compile(
    r"\bgit\b((?:\s+(?:-C\s+\S+|-c\s+\S+|--[A-Za-z][\w-]*(?:=\S+)?|-[pP]))*)\s+push\b([^;&|\n]*)"
)
# 帶值的 git push 選項：值不是 refspec，要跳過
_PUSH_OPTS_WITH_VALUE = ("-o", "--push-option", "--repo", "--receive-pack", "--exec")
_REDIRECT = re.compile(r"\d*[<>]+&?\d*")
_FILE_URL = re.compile(r"(?<![\w:/])file:[/\\]", re.I)
_BROWSER_TOOL = re.compile(r"^mcp_.*(?:browser|playwright|devtools|cua_repl)", re.I)
_OPEN_COMMAND = re.compile(
    r"""(?:^|[;&|\n])\s*(?:&\s*)?(?:"[^"\n]*[/\\]|'[^'\n]*[/\\]|[^\s'";&|]*[/\\])?"""
    r"""(?:open|xdg-open|start|start-process|invoke-item|explorer|chrome|chromium|msedge|firefox)"""
    r"""(?:\.exe)?['"]?\s+[^;&|\n]*?(?<![\w:/])file:[/\\]""",
    re.I,
)
_REASON_FILE_PREVIEW = (
    "已阻擋直接用 file:// 開啟頁面。手動預覽請使用環境允許的 HTTP(S) 預覽入口；"
    "需要本機預覽時，只對 127.0.0.1 提供核准的網頁產物。"
    "自動驗收請使用專案文件指定的瀏覽器稽核指令。"
)


def fail(message):
    sys.stderr.write("collab_hook: " + message + "\n")
    return 1


def emit(text):
    sys.stdout.buffer.write(text.encode("utf-8"))
    sys.stdout.buffer.flush()


def deny(agent, reason, ask=False):
    emit(agent.decision(reason, ask))
    return 0


def git(args, cwd):
    """跑 git，回傳去尾的 stdout；失敗回傳 None（不吞錯誤：呼叫端依 None 走保守路徑）。"""
    try:
        done = subprocess.run(
            ["git"] + args, cwd=cwd, capture_output=True, text=True, timeout=5,
            encoding="utf-8", errors="replace",  # 不靠系統碼頁：Windows 上中文路徑會解碼失敗
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if done.returncode != 0:
        return None
    return done.stdout.strip()


def project_root(cwd):
    return git(["rev-parse", "--show-toplevel"], cwd) or cwd


def rels_to_root(path, cwd, root):
    """路徑換成相對專案根目錄的正斜線形式清單（在專案外的不列入）。

    兩邊都解析 symlink：git 回傳的是實體路徑，cwd 或檔案路徑若經過 symlink 就會對不上。
    清單含兩種：「只解析父目錄」（保留最後一段檔名，抓得到直接改受保護檔）與「完整解析」
    （抓得到受保護檔本身是 symlink 的情況）。
    """
    full = path if os.path.isabs(path) else os.path.join(cwd, path)
    full = os.path.normpath(full)
    candidates = {
        os.path.join(os.path.realpath(os.path.dirname(full)), os.path.basename(full)),
        os.path.realpath(full),
    }
    rels = []
    for candidate in candidates:
        rel = rel_in_root(candidate, root)
        if rel is not None:
            rels.append(rel)
    return rels


def _plain(path):
    r"""去掉 Windows 的延伸長度前綴（\\?\C:\x → C:\x，\\?\UNC\srv\x → \\srv\x）。realpath 偶爾回傳帶前綴的形式，
    和不帶前綴的專案根目錄比較時會被當成不同磁碟。"""
    if path.startswith("\\\\?\\UNC\\"):
        return "\\\\" + path[8:]
    if path.startswith("\\\\?\\"):
        return path[4:]
    return path


def rel_in_root(resolved, root):
    """已解析的絕對路徑換成相對專案根目錄的正斜線形式；在專案外（含不同磁碟）回傳 None。"""
    try:
        rel = os.path.relpath(_plain(resolved), _plain(os.path.realpath(root))).replace(os.sep, "/")
    except ValueError:  # Windows：不同磁碟
        return None
    if rel == ".." or rel.startswith("../") or os.path.isabs(rel):
        return None
    return rel


def is_secret_name(path):
    base = path.replace("\\", "/").rsplit("/", 1)[-1]
    return any(p.search(base) for p in SECRET_NAME)


def is_rules_file(rel):
    return rel == "AGENTS.md" or (rel.startswith(("docs/procedures/", "docs/agents/")) and rel.endswith(".md"))


def protected_reason(rel):
    if is_rules_file(rel) or rel in CONTRACT_FILES:
        return GatedEdit((rel,))
    return None


def protected_branches(cwd):
    names = {"main", "master"}
    head = git(["symbolic-ref", "--short", "refs/remotes/origin/HEAD"], cwd)
    if head:
        names.add(head.split("/", 1)[-1])
    return names


# 會讓推送的地方和 hook 看到的不同：這種指令不套用長期授權，照原本的規定
_ODD_PUSH = re.compile(
    r"(?:^|[\s;&|({\"'])(?:cd|chdir|pushd|popd|sl|set-location|push-location|alias|eval|export|source)\s|--(?:repo|git-dir|work-tree)\b"
    r"|\benv\s+(?:-C|--chdir)|\bsubmodule\s+foreach\b|\bGIT_\w+|\bgit\s+(?:-|config\b|remote\s+(?:add|set|rename|rm|remove)\b)|\$\(|`", re.I)
_LEADING_CD = re.compile(r"\s*(?:cd\s+(?P<cd>\"[^\"$`]+\"|'[^']+'|[^\s\"'$`;&|~*?\\-][^\s\"'$`;&|*?\\]*)\s*&&\s*)?(?P<rest>.*)", re.S)
_GIT_DIR_OPTION = re.compile(r"\bgit\s+-C\s+(\"[^\"$`]+\"|'[^']+'|[^\s\"'$`;&|~*?\\-][^\s\"'$`;&|*?\\]*)(?=\s+push\b)")


def push_place(command, cwd):
    """推送是在哪個資料夾執行的。只認最常見的兩種寫法：開頭 `cd 路徑 &&`、`git -C 路徑 push`；看不準回傳 None。"""
    match = _LEADING_CD.fullmatch(command)
    moved = [match.group("cd")] if match.group("cd") else []
    inside = _GIT_DIR_OPTION.findall(match.group("rest"))
    rest = _GIT_DIR_OPTION.sub("git", match.group("rest"))
    if _ODD_PUSH.search(rest) or len(set(inside)) > 1 or inside and len(_PUSH.findall(rest)) != len(inside):
        return None
    for path in moved + inside[:1]:
        path = path.strip("\"'")
        if os.name == "nt":
            path = re.sub(r"^/([A-Za-z])(?=/|$)", r"\1:", path)
        cwd = os.path.join(cwd, path)
    return cwd if os.path.isdir(cwd) else None


def push_urls(remote, cwd):
    """這次會推到的所有網址。沒寫 remote 時照 git 的順序找。"""
    if remote and re.search(r"[:/\\]", remote):
        return [remote, git(["ls-remote", "--get-url", remote], cwd) or ""]  # 後者套用 insteadOf
    if not remote:
        branch = git(["symbolic-ref", "--short", "-q", "HEAD"], cwd) or ""
        remote = next((r for r in (git(["config", key], cwd) for key in (
            "branch.%s.pushRemote" % branch, "remote.pushDefault", "branch.%s.remote" % branch)) if r), "origin")
    return (git(["remote", "get-url", "--push", "--all", remote], cwd) or "").splitlines()


def may_push_main(urls, allowed):
    """長期授權優先於專案清單的 allow-push-main；授權檔讀不出來就照專案清單，不當成放行。"""
    try:
        decision = grants.decide("push-main", urls)
    except (OSError, ValueError) as exc:
        sys.stderr.write("collab_hook: 長期授權讀不出來（%s）\n" % exc)
        decision = None
    return allowed if decision is None else decision == "allow"


def check_push(command, cwd, allow_push_main):
    for match in _PUSH.finditer(command):
        raw = [t.strip("'\")") for t in match.group(2).split()]
        args, skip = [], False
        for t in raw:
            if skip:
                skip = False
                continue
            if not t:
                continue
            if _REDIRECT.fullmatch(t):  # `>`、`2>`、`>>` 後面跟的是目標檔
                skip = not re.search(r"&\d*$", t)
                continue
            if re.match(r"\d*[<>]", t):  # `2>/dev/null` 這類目標黏在一起
                continue
            if t in _PUSH_OPTS_WITH_VALUE:
                skip = True
                continue
            args.append(t)
        force = False
        for t in args:
            # git 接受長選項的縮寫：--force-w、--mirr
            if t == "-f" or t.startswith("--force") or len(t) > 2 and "--mirror".startswith(t):
                force = True
            elif re.fullmatch(r"-[A-Za-z]*f[A-Za-z]*", t):
                force = True
            elif t.startswith("+"):
                force = True
        if force:
            return REASON_FORCE
        delete = any(re.fullmatch(r"-[A-Za-z]*d[A-Za-z]*|--de(?:l(?:e(?:te?)?)?)?", t) for t in args)
        gone = {re.sub(r"^:?(?:(?:refs/)?heads/)?", "", t) for t in args[1:] if delete or t.startswith(":")}
        if gone & set(protected_branches(cwd)):
            return REASON_DELETE_MAIN
        positional = [t for t in args if not t.startswith("-")]
        place = push_place(command, cwd)
        if may_push_main(push_urls(positional[0] if positional else "", place) if place else [], allow_push_main):
            continue
        refspecs = positional[1:]
        current = git(["symbolic-ref", "--short", "-q", "HEAD"], cwd)
        protected = protected_branches(cwd)
        if "--all" in args:
            return REASON_PUSH_MAIN
        if not refspecs:
            if current is None or current in protected:
                return REASON_PUSH_MAIN
            continue
        for spec in refspecs:
            dst = spec.split(":", 1)[-1] if ":" in spec else spec
            dst = re.sub(r"^(?:refs/)?heads/", "", dst)
            if dst == "HEAD":
                dst = current or "main"
            if dst in protected:
                return REASON_PUSH_MAIN
    return None


def _shell_segments(text):
    """依「沒加引號」的 ; & | ( ) 與換行把指令切成簡單指令，回傳 [[token, ...], ...]，token 已去掉引號。
    引號沒配成對時回傳 None。不處理 $(...)、反引號、heredoc、變數展開，跳脫字元只認雙引號裡的 \\"。"""
    segments, tokens, cur, in_token, quote, i = [], [], [], False, None, 0
    while i < len(text):
        c = text[i]
        if quote:
            if c == quote:
                quote = None
            elif c == "\\" and quote == '"' and text[i + 1:i + 2] == '"':
                cur.append('"')
                i += 1
            else:
                cur.append(c)
        elif c in "'\"":
            quote, in_token = c, True
        elif c in ";&|()\n":
            if in_token:
                tokens.append("".join(cur))
                cur, in_token = [], False
            if tokens:
                segments.append(tokens)
                tokens = []
        elif c.isspace():
            if in_token:
                tokens.append("".join(cur))
                cur, in_token = [], False
        else:
            cur.append(c)
            in_token = True
        i += 1
    if quote:
        return None
    if in_token:
        tokens.append("".join(cur))
    if tokens:
        segments.append(tokens)
    return segments


_OPEN_PROGRAMS = {
    "open", "xdg-open", "start", "start-process", "invoke-item", "explorer",
    "chrome", "google-chrome", "chromium", "msedge", "firefox",
}
_WRAPPERS = {"sudo", "env", "command", "nohup", "exec", "time", "call", "builtin", "nice"}
_SHELLS = {"sh", "bash", "zsh", "dash", "ksh", "cmd", "powershell", "pwsh"}
_SHELL_PAYLOAD_FLAGS = {"-c", "-lc", "-ic", "-command", "/c", "/k"}


def _program_name(token):
    name = re.split(r"[/\\]", token)[-1].lower()
    return re.sub(r"\.(exe|com|cmd|bat)$", "", name)


def _opens_file_url(command, depth=0):
    """True＝指令把 file:// 交給開啟程式（open、start、chrome 等）。只看實際的指令與參數，
    引號裡的文字（rg 'file://'、git commit -m "..."、echo ...）不算；sh -c、cmd /c、powershell -Command 的內容會再解一層。"""
    segments = _shell_segments(command)
    if segments is None:  # 引號不成對：無法判斷，退回保守的字面比對
        return bool(_OPEN_COMMAND.search(command))
    for tokens in segments:
        i = 0
        while i < len(tokens) and (re.match(r"\w+=", tokens[i]) or _program_name(tokens[i]) in _WRAPPERS):
            i += 1
        if i >= len(tokens):
            continue
        program, args = _program_name(tokens[i]), tokens[i + 1:]
        if program in _OPEN_PROGRAMS and any(_FILE_URL.search(a) for a in args):
            return True
        if program in _SHELLS and depth < 2:
            for j, a in enumerate(args):
                if a.lower() in _SHELL_PAYLOAD_FLAGS:
                    if _opens_file_url(" ".join(args[j + 1:]), depth + 1):
                        return True
                    break
    return False


def _strip_prefix(tokens):
    """去掉開頭的環境變數設定與 sudo、env 等前綴，回傳從程式名稱開始的 token。"""
    i = 0
    while i < len(tokens) and (re.match(r"\w+=", tokens[i]) or _program_name(tokens[i]) in _WRAPPERS):
        i += 1
    return tokens[i:]


def _simple_commands(command, depth=0):
    """回傳指令裡每個簡單指令的 token（已去前綴）；sh -c、cmd /c、powershell -Command 的內容另外展開。
    引號不成對回傳 None（呼叫端當成判斷不了，不擋）。"""
    segments = _shell_segments(command)
    if segments is None:
        return None
    out = []
    for tokens in segments:
        tokens = _strip_prefix(tokens)
        if not tokens:
            continue
        out.append(tokens)
        if _program_name(tokens[0]) in _SHELLS and depth < 2:
            args = tokens[1:]
            for j, a in enumerate(args):
                if a.lower() in _SHELL_PAYLOAD_FLAGS:
                    out.extend(_simple_commands(" ".join(args[j + 1:]), depth + 1) or [])
                    break
    return out


def _prog(token):
    name = _program_name(token)
    return "python" if re.fullmatch(r"python[\d.]*|py", name) else name


def _positional(args):
    return [a for a in args if not a.startswith("-")]


# pytest 這些旗標表示已經縮小範圍
_PYTEST_FOCUS = ("-k", "-m", "--lf", "--last-failed", "--ff", "--failed-first", "--deselect", "--sw", "--stepwise")
_FULL_SUITE_LINE = re.compile(r"<!--[ \t]*collab:full-suite:[ \t]*(.+?)[ \t]*-->")


def _generic_full_suite(tokens):
    """不帶範圍的常見全套測試入口。帶路徑、-k、-- 之後的參數等都算已聚焦，不擋。"""
    prog, args = _prog(tokens[0]), tokens[1:]
    if prog == "python":
        if args[:2] != ["-m", "pytest"]:
            return False
        prog, args = "pytest", args[2:]
    if prog in ("pytest", "py.test"):
        return not _positional(args) and not any(a.startswith(_PYTEST_FOCUS) for a in args)
    if prog in ("npm", "pnpm", "yarn", "bun"):
        return "--" not in args and _positional(args) in (["test"], ["t"], ["run", "test"])
    if prog == "cargo":
        return "--" not in args and _positional(args) == ["test"]
    if prog == "go":
        return _positional(args) == ["test", "./..."]
    if prog in ("make", "just"):
        return args == ["test"]
    return False


def listed_full_suites(root):
    """docs/testing.md 裡 `<!-- collab:full-suite: 指令 -->` 列出的全套指令（每行一個）。"""
    try:
        with open(os.path.join(root, "docs", "testing.md"), "rb") as handle:
            text = handle.read().decode("utf-8", "replace")
    except OSError:
        return []
    listed = []
    for match in _FULL_SUITE_LINE.finditer(text):
        segments = _shell_segments(match.group(1))
        tokens = _strip_prefix(segments[0]) if segments else []
        if tokens:
            listed.append(tokens)
    return listed


def full_suite_command(commands, root):
    """回傳第一個會跑全套測試的簡單指令（字串），沒有就回傳 None。清單上的指令：程式相同、非旗標參數完全相同才算。"""
    listed = None
    for tokens in commands:
        if listed is None:
            listed = listed_full_suites(root)
        for want in listed:
            if _prog(tokens[0]) == _prog(want[0]) and _positional(tokens[1:]) == _positional(want[1:]):
                return " ".join(tokens)
        if _generic_full_suite(tokens):
            return " ".join(tokens)
    return None


def _windows_sed(commands):
    if os.name != "nt":
        return False
    for tokens in commands:
        prog, args = _prog(tokens[0]), tokens[1:]
        if prog not in ("sed", "perl") or not any("\\" in a for a in args):
            continue
        flags = [a for a in args if a.startswith("-") and not a.startswith("--")]
        if any(re.match(r"-[A-Za-z]*i", a) for a in flags) or (prog == "sed" and any(a.startswith("--in-place") for a in args)):
            return True
    return False


# 只認這一種寫法，不解析：單引號裡沒有引號與反斜線時，bash 和 PowerShell（彎引號也算引號）都當成純文字
_NOTE_COMMAND = re.compile(
    r"\s*(?:python3?|py) tools/hooks/collab_hook\.py --note [0-9a-f]{8}(?: (?:[\w-]+|'[^'\u2018-\u201b\\\r\n]*'))+\s*")


def loosens_grants(commands):
    """grants.py 加入授權，或撤銷「照樣要問」的例外。撤銷授權是收緊，不用問。"""
    for tokens in commands or []:
        at = next((i for i, t in enumerate(tokens) if _program_name(t) in ("grants.py", "grants")), None)
        if at is None:
            continue
        args = tokens[at + 1:]
        if args[:2] == ["add", "allow"]:
            return True
        if args[:1] == ["remove"] and args[1:2]:
            try:
                if grants.load()[int(args[1]) - 1]["decision"] == "ask":
                    return True
            except (OSError, ValueError, IndexError):
                return True
    return False


def check_shell(command, cwd, root, allow_push_main):
    if _NOTE_COMMAND.fullmatch(command):  # 引用的 user 原話裡有 git push，不算推送
        return None
    if _opens_file_url(command):
        return _REASON_FILE_PREVIEW
    commands = _simple_commands(command)
    granting = loosens_grants(commands)
    reason = check_push(command, cwd, allow_push_main)
    if reason:  # 兩件事分開問，不讓一次同意帶過另一件
        return "改長期授權和推送要分成兩條指令執行，各自取得 user 同意。" if granting else reason
    if granting:
        return REASON_GRANT
    if not commands:
        return None
    suite = full_suite_command(commands, root)
    if suite:
        return DenyOnce(REASON_FULL_SUITE.format(command=suite), FULL_SUITE_STORE, suite)
    if _windows_sed(commands):
        return DenyOnce(REASON_WINDOWS_SED, SED_STORE, command)
    return None


# 頁面上要輸入的文字，不是導覽目標：欄位名稱符合就不檢查（browser_type 的 text、表單的 value、按鍵 key 等）
_TEXT_INPUT_KEYS = {"text", "value", "values", "key", "keys"}


def contains_file_url(value):
    if isinstance(value, str):
        return bool(_FILE_URL.search(value))
    if isinstance(value, dict):
        return any(contains_file_url(item) for key, item in value.items() if str(key).lower() not in _TEXT_INPUT_KEYS)
    if isinstance(value, list):
        return any(contains_file_url(item) for item in value)
    return False


def check_files(agent, tool_name, tool_input, cwd, root):
    targets = agent.file_targets(tool_name, tool_input)
    gated = set()
    for action, path in targets:
        if action == "edit" and re.search(r"(?:^|/)\.collab-kit/+grants\.json$", path.replace("\\", "/")):
            return REASON_GRANT
        if is_secret_name(path):
            return REASON_SECRET  # 先看完其他檔：密鑰檔優先於受保護檔
        if action == "edit":
            for rel in rels_to_root(path, cwd, root):
                if protected_reason(rel):
                    gated.add(rel)
    if gated:
        return GatedEdit(sorted(gated))
    patch = agent.patch_text(tool_name, tool_input)
    if patch is not None and not targets:
        # 解析不到檔案標頭：不依賴 patch 格式，改用整段文字保守比對，一律擋下。
        if any(is_secret_name(w) for w in _WORD.findall(patch)):
            return REASON_SECRET
        named = [p for p in ("AGENTS.md", "docs/procedures/", "docs/agents/") + CONTRACT_FILES if p in patch]
        if named:
            return REASON_PATCH_UNPARSED.format(path="、".join(named))
    return None


def state_problems(raw, text):
    """STATE.md 不符模板的地方（續做方向會因此讀錯）。回傳說明清單，沒問題就是空清單。"""
    problems = []
    if len(raw) > STATE_MAX_BYTES:
        problems.append("STATE.md 有 %d bytes，超過 6 KiB 上限：把非現行的內容移走" % len(raw))
    parts = re.split(r"^## (.+?)[ \t]*$", text.replace("\r\n", "\n"), flags=re.M)
    headings = parts[1::2]
    for name in STATE_SECTIONS:
        count = headings.count(name)
        if count != 1:
            problems.append("STATE.md 需要剛好一個〈%s〉，現在有 %d 個" % (name, count))
        elif not parts[2 + 2 * headings.index(name)].strip():
            problems.append("STATE.md〈%s〉是空的" % name)
    return problems


def doc_rel(root, name):
    """專案文件（STATE.md、QUESTIONS.md、ROADMAP.md 等）的相對路徑：.collab-kit-manifest 記 layout=docs 時在 docs/ 底下。"""
    return "docs/" + name if manifest_option(root, "layout") == "docs" else name


def manifest_option(root, key):
    """.collab-kit-manifest 的 `# option:` 行記的安裝選項；沒有就回傳空字串。"""
    try:
        with open(os.path.join(root, ".collab-kit-manifest"), encoding="utf-8", errors="replace") as handle:
            for line in handle:
                if line.startswith("# option:"):
                    for token in line.split():
                        if token.startswith(key + "="):
                            return token[len(key) + 1:]
    except OSError:
        pass
    return ""


def state_text(root):
    path = os.path.join(root, doc_rel(root, "STATE.md"))
    if not os.path.isfile(path):
        return ""
    with open(path, "rb") as handle:
        raw = handle.read()
    text = raw.decode("utf-8-sig", "replace")
    problems = state_problems(raw, text)
    note = ""
    if len(text) > STATE_MAX_CHARS:
        text = text[:STATE_MAX_CHARS]
        note = "\n\n（STATE.md 超過 %d 字元，上面只注入前段；請自行讀取完整檔案）" % STATE_MAX_CHARS
    if problems:
        note += "\n\n【STATE.md 需要修】" + "；".join(problems) + "。續做方向可能不準，先向 user 回報，不要猜下一步。"
    return "【STATE.md：開工自動注入。當輪 user 明確要求優先；〈下一步〉是續做參考，不授權自動開工】\n" + text + note + "\n"


QUESTION_HEADING = re.compile(r"^##[ \t]+(Q\d+\b.*?)[ \t]*$", re.M)
_FENCE_BLOCK = re.compile(r"^[ \t]*(`{3,}|~{3,}).*?^[ \t]*\1[ \t]*$", re.M | re.S)
QUESTIONS_SHOWN = 30
QUESTIONS_NOTE = (
    "開始本輪任務前，先用內建問答工具（一次問不完就分批）把上面每一題都問完，"
    "與本輪任務無關的題也要問。問之前讀 QUESTIONS.md 的原題與相關檔案，照 docs/procedures/questions.md〈要問 user 時〉"
    "寫出選項、影響與推薦。user 答了：照該程序搬走答案並刪題；與本輪任務無關的答案排進之後的工作"
    "（ROADMAP.md 或 DECISIONS.md），不在本輪做。user 沒答的題留在檔案，下次開工再問。\n"
)


def unanswered_titles(root):
    """QUESTIONS.md 的未答題標題（`## Q<編號>` 開頭，略過 code fence 裡的範例）。"""
    path = os.path.join(root, doc_rel(root, "QUESTIONS.md"))
    if not os.path.isfile(path):
        return []
    with open(path, "rb") as handle:
        text = handle.read().decode("utf-8-sig", "replace").replace("\r\n", "\n")
    return QUESTION_HEADING.findall(_FENCE_BLOCK.sub("", text))


def questions_text(root, titles):
    """開工注入的未答題清單與提問要求；沒有題就回傳空字串。"""
    if not titles:
        return ""
    shown = "".join("- %s\n" % t for t in titles[:QUESTIONS_SHOWN])
    if len(titles) > QUESTIONS_SHOWN:
        shown += "- ……其餘 %d 題見 QUESTIONS.md\n" % (len(titles) - QUESTIONS_SHOWN)
    return "【QUESTIONS.md 有 %d 題未答：開工自動注入】\n%s%s" % (len(titles), shown, QUESTIONS_NOTE)


# ---- kit 新版偵測（SessionStart 問上游；「略過此版本」記在 git 目錄）----
UPDATE_SKIP_STORE = "collab-kit-skip"
KIT_SOURCE_STORE = "collab-kit-source"  # install.sh 寫的本機 kit 路徑
UPSTREAM_TIMEOUT = 4  # 秒；SessionStart 整支 hook 的上限是 10 秒
REMINDER_UPDATE = (
    "collab kit 上游有新版本（{url}）：目前裝的是 {installed}，上游是 {latest}。"
    "處理本輪第一個要求前，先用內建問答工具問 user 要不要安裝，三個選項：「安裝」「稍後」「略過此版本」；"
    "沒有問答工具或沒有人能回答就略過，不要自己安裝。\n"
    "- 安裝：{source}，執行 `git -C <kit> pull --ff-only`，再照 <kit>/skills/collab-kit-init/SKILL.md 的重裝步驟"
    "（先跑 plan.py）安裝到這個專案；pull 失敗就停下回報。\n"
    "- 稍後：什麼都不做，下個 session 會再問。\n"
    "- 略過此版本：執行 `python3 tools/hooks/collab_hook.py --skip-update {commit}`。"
)


def installed_kit(root):
    """安裝清單記的（commit, 上游網址）；沒記回傳 None。"""
    path = os.path.join(root, ".collab-kit-manifest")
    if not os.path.isfile(path):
        return None
    with open(path, encoding="utf-8", errors="replace") as handle:
        for line in handle:
            match = re.match(r"# kit: ([0-9a-f]{40}) (\S.*)$", line.rstrip("\r\n"))
            if match:
                return match.group(1), match.group(2)
    return None


def upstream_head(url):
    """上游預設分支的 commit；連不上、逾時或要輸入帳密都回傳 None。"""
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0", GCM_INTERACTIVE="never")
    env.setdefault("GIT_SSH_COMMAND", "ssh -oBatchMode=yes")
    # 輸出寫暫存檔：逾時只砍得掉 git 本身，用 pipe 會被還沒結束的子程序卡住
    with tempfile.TemporaryFile() as out:
        try:
            done = subprocess.run(
                ["git", "ls-remote", "--", url, "HEAD"], env=env, stdin=subprocess.DEVNULL,
                stdout=out, stderr=subprocess.DEVNULL, timeout=UPSTREAM_TIMEOUT,
            )
        except (OSError, subprocess.SubprocessError):
            return None
        out.seek(0)
        words = out.read().decode("ascii", "replace").split()
    return words[0] if done.returncode == 0 and words else None


def stored_line(root, store):
    if git(["rev-parse", "--git-dir"], root) is None:
        return ""
    path = git_dir_path(root, store)
    if not os.path.isfile(path):
        return ""
    with open(path, encoding="utf-8") as handle:
        return handle.readline().strip()


def update_text(root):
    kit = installed_kit(root)
    if kit is None:
        return ""
    installed, url = kit
    latest = upstream_head(url)
    if latest is None or latest == installed or latest == stored_line(root, UPDATE_SKIP_STORE):
        return ""
    source = stored_line(root, KIT_SOURCE_STORE)
    if source and os.path.isdir(source):
        # 本機 kit 有兩個 commit 時才判得出來：上游較舊（本機還沒 push），或差異沒動到會安裝的內容
        if git(["merge-base", "--is-ancestor", latest, installed], source) is not None:
            return ""
        if git(["diff", "--quiet", installed, latest, "--", "skills"], source) is not None:
            return ""
        where = "本機 kit 在 %s（下面的 <kit>）" % source
    else:
        where = "先找到本機的 collab-kit-init（下面的 <kit>；沒有就問 user 要 clone 到哪裡）"
    return REMINDER_UPDATE.format(url=url, installed=installed[:7], latest=latest[:7], commit=latest, source=where)


def skip_update(argv):
    if not argv or not re.match(r"[0-9a-f]{40}$", argv[0]) or argv[1:] and (argv[1] != "--project" or len(argv) != 3):
        return fail("用法：--skip-update <40 碼 commit> [--project DIR]")
    root = project_root(argv[2] if argv[1:] else os.getcwd())
    write_atomic(git_dir_path(root, UPDATE_SKIP_STORE), argv[0] + "\n")
    emit("已略過 kit 版本 %s；上游再有更新的版本才會再問。\n" % argv[0][:7])
    return 0


def session_start(agent, data, root):
    parts = []
    if not agent.loads_state:
        parts.append(state_text(root))
    if data.get("source") != "compact":  # 壓縮上下文是同一輪的延續，不重新要求提問
        titles = unanswered_titles(root)
        parts.append(questions_text(root, titles))
        try:
            mark_questions_shown(data, root, titles[:QUESTIONS_SHOWN])  # 只有列出名稱的題算已列給 user
        except (OSError, RuntimeError, subprocess.SubprocessError, ValueError) as exc:
            sys.stderr.write("collab_hook: 已注入的題沒有記下（%s），Stop 可能再提醒一次同樣的題\n" % exc)
        try:
            parts.append(update_text(root))
        except (OSError, RuntimeError, subprocess.SubprocessError, ValueError) as exc:
            sys.stderr.write("collab_hook: 沒有檢查 kit 新版本（%s）\n" % exc)
    try:
        parts.append(grants.session_text())
    except (OSError, ValueError) as exc:
        sys.stderr.write("collab_hook: 長期授權讀不出來（%s）\n" % exc)
    try:
        parts.append(session_start_text(data, root))
    except (OSError, RuntimeError, subprocess.SubprocessError, ValueError) as exc:
        sys.stderr.write("collab_hook: session 清單讀不出來（%s）\n" % exc)
    text = "\n".join(p for p in parts if p)
    if text:
        emit(agent.context("SessionStart", text))
    try:
        save_baseline(data, root)
    except (OSError, RuntimeError, subprocess.SubprocessError) as exc:
        sys.stderr.write("collab_hook: 開工基線沒有記下（%s），Stop 不會比對 shell 改的檔與 ROADMAP\n" % exc)
    return 0


# ---- session 清單（agent 用 --note 記；開工、壓縮後、每則 user 訊息帶出，Stop 檢查待做）----
SESSION_STORE = "collab-session"
KINDS = {"rule": "要求", "todo": "待做", "wait": "等候"}
NOTE_MAX = 300  # 每項字數上限：清單每則訊息都會帶出
NOTE_HELP = (
    "記清單的指令（和 user 說的事無關；user 提到 add、list、done 這類字，指的是專案自己的功能）：在專案根目錄執行 python3 tools/hooks/collab_hook.py --note {key} add rule|todo|wait '內容'；"
    "劃掉用 --note {key} done <編號> '原因'，會先要你再想一次。用單引號：雙引號裡的 $ 與反引號會被 shell 展開。"
)
NOTE_PROMPT = (
    "先分清這則訊息要什麼。要專案的功能、輸出或文件改變：直接去做，不用記。user 說「以後都這樣」「記成規則」：寫進 docs/project-rules.md，不是記成下面的 rule。"
    "user 說之後還會再做（例如每個月一次）：清單只活在這個 session，要照 docs/procedures/workflow.md 把做法留成檔案，並在 STATE.md〈檔案地圖〉加一列入口。"
    "user 說定以後都適用的取捨（用什麼、不做什麼）：在 DECISIONS.md 加一行。"
    "會寫入或刪除資料的指令，複製到暫存資料夾再試跑，不碰真實資料。改完、驗證過就自己 commit 到本機，不必等 user 開口；user 說先不要才不做。"
    "其餘要記的先記再動手：rule＝user 要你在這個 session 怎麼工作（做法、分工、限制、更正、否決），照原話記，只管這一則的（「這次只改 X」）照做但不記；"
    "todo＝做不完、被岔開、附帶交代或你答應之後做的事；wait＝在等誰、等到後做什麼。"
    "清單上的待做也是這一輪的工作：先做這則訊息，接著做完現在做得了的待做，才回報；user 說這次只做某件事才留到下次。"
    "沒提到舊事項不等於取消；跟舊要求衝突時照新的，並劃掉舊的。"
)
NOTE_CONFIRM = (
    "還沒劃掉。[{id}] {label}（{at} 記）：{text}\n你的理由：{why}\n先想清楚：{question}\n"
    "答案站得住才執行 --note {key} done {id} '原因' {code}；有一點不確定就留著。"
)
NOTE_QUESTIONS = {
    "rule": "user 哪一句話取消或取代了它？找不到原話就不是過時：很久沒提到、眼前這件事用不到、自己覺得不需要，都不算。"
            "只有一部分過時，就先記下還有效的部分再劃掉。劃掉後在回報告訴 user。",
    "todo": "做完的，結果真的驗過、user 用得到了嗎？沒做完的，是 user 說不做，還是你想略過？"
            "只做了一部分、改成在等人、換了做法，就先記新的項目再劃掉。沒做完就劃掉的，在回報告訴 user。",
    "wait": "等的事真的發生了嗎，有沒有查過現況？等到之後該接著做的事，做了或記成 todo 了嗎？",
}
NOTE_COMPACT = "上下文剛壓縮過。對照摘要裡 user 說過的話與沒做完的事，清單漏掉的現在補記，再接著做。"
REMINDER_TODO = (
    "session 清單還有沒做完的事：\n{items}\n現在做得了的接著做完再結束。要等 user、別的 session 或背景工作的，"
    "先記成 wait 再劃掉；user 取消的直接劃掉；user 說這次不做的留在清單，不要做。留下的在回報逐項列給 user。"
)


def session_key(session_id):
    return hashlib.sha1(session_id.encode("utf-8")).hexdigest()[:8]


def session_path(root, key):
    return os.path.join(git_dir_path(root, SESSION_STORE), key + ".jsonl")


LOCK_TIMEOUT = 3  # 秒；要明顯小於 hook 的 timeout（10 秒）


@contextlib.contextmanager
def session_lock(path):
    """跨行程鎖住一個清單檔的寫入。行程結束時系統自動放鎖；等超過 LOCK_TIMEOUT 丟 OSError。"""
    with open(path + ".lock", "ab") as handle:
        deadline = time.time() + LOCK_TIMEOUT
        while True:
            try:
                if os.name == "nt":
                    handle.seek(0)
                    msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError as exc:
                if time.time() >= deadline:
                    raise OSError("清單忙碌超過 %d 秒（%s）" % (LOCK_TIMEOUT, exc))
                time.sleep(0.01)
        try:
            yield
        finally:
            if os.name == "nt":
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)


def session_log(root, key, **event):
    """只附加、不改寫，並上鎖：Windows 的附加模式不是原子操作，平行的 --note 會互相蓋掉。"""
    path = session_path(root, key)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    line = json.dumps(dict(event, at=time.strftime("%Y-%m-%d %H:%M")), ensure_ascii=False) + "\n"
    with session_lock(path), open(path, "ab") as handle:
        handle.write(line.encode("utf-8"))


def session_mark(root, key, op):
    """hook 自己的狀態行：寫不進去就說明並繼續，不擋住清單的注入與提醒。"""
    try:
        session_log(root, key, op=op)
    except OSError as exc:
        sys.stderr.write("collab_hook: %s 沒有記下（%s）\n" % (op, exc))


def session_items(path):
    """（未劃掉的項目，上次提醒待做後有沒有新訊息或新的待做，最後活動時間）。壞掉的行略過並說明。"""
    items, due, last = {}, True, ""
    if not os.path.isfile(path):
        return [], due, last
    with open(path, encoding="utf-8") as handle:
        for number, line in enumerate(handle, 1):
            try:
                event = json.loads(line)
                op, last = event["op"], event["at"]
                if op == "add":
                    items[event["id"]] = {k: event[k] for k in ("id", "kind", "text", "at")}
                    due = due or event["kind"] == "todo"
                elif op == "done":
                    items.pop(event["id"], None)
                elif op == "ask" and event["id"] in items:
                    items[event["id"]]["code"] = event["code"]
                elif op == "prompt":
                    due = True
                elif op == "reminded":
                    due = False
            except (ValueError, KeyError, TypeError) as exc:
                sys.stderr.write("collab_hook: %s 第 %d 行壞掉（%r），略過\n" % (path, number, exc))
    return list(items.values()), due, last


def item_lines(items):
    return "\n".join("- [%s] %s：%s" % (i["id"], KINDS[k], i["text"]) for k in KINDS for i in items if i["kind"] == k)


def session_files(root):
    base = git_dir_path(root, SESSION_STORE)
    return [os.path.join(base, n) for n in sorted(os.listdir(base)) if n.endswith(".jsonl")] if os.path.isdir(base) else []


def session_id_of(data, root):
    session_id = data.get("session_id")
    if not isinstance(session_id, str) or not session_id or git(["rev-parse", "--git-dir"], root) is None:
        return None
    return session_id


def session_start_text(data, root):
    session_id = session_id_of(data, root)
    if session_id is None:
        return ""
    key, compact = session_key(session_id), data.get("source") == "compact"
    own = session_items(session_path(root, key))[0]
    parts = [NOTE_COMPACT] if compact else []
    if own:
        parts.append("本 session 清單（仍有效）：\n" + item_lines(own))
    if not compact:
        others = []
        for path in session_files(root):
            items, _, last = session_items(path)
            left = [i for i in items if i["kind"] != "rule"]  # 要求只在原本的 session 有效
            if left and os.path.basename(path) != key + ".jsonl":
                others.append("別的 session（最後活動 %s）沒做完的事：\n%s" % (last, item_lines(left)))
        if others:
            parts += others
            parts.append(
                "別的 session 可能還開著，不要直接接手。開始本輪任務前列給 user，用內建問答工具問要接著做、留著還是不做："
                "要做的記進本 session 再劃掉原項目，不做的劃掉。"
            )
    return "\n".join(parts + [NOTE_HELP.format(key=key)]) if parts else ""


def user_prompt(agent, data, root):
    session_id = session_id_of(data, root)
    if session_id is None:
        return 0
    key = session_key(session_id)
    prompt = data.get("prompt")
    session_mark(root, key, "prompt")
    save_said(root, key, prompt if isinstance(prompt, str) else "")
    try:
        snapshot_data(root, key)
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        sys.stderr.write("collab_hook: 真實資料沒有備份（%s）；這一輪改到時不會提醒\n" % exc)
    items = session_items(session_path(root, key))[0]
    listed = "session 清單：\n" + item_lines(items) if items else "session 清單目前是空的。"
    emit(agent.context("UserPromptSubmit", "\n".join([listed, NOTE_PROMPT, NOTE_HELP.format(key=key)])))
    return 0


def todo_reminder(root, session_id):
    """本 session 還有待做時，每則 user 訊息之後最多提醒一次；「等候」不提醒。"""
    key = session_key(session_id)
    items, due, _ = session_items(session_path(root, key))
    todo = [i for i in items if i["kind"] == "todo"]
    if not todo or not due:
        return []
    session_mark(root, key, "reminded")
    return [REMINDER_TODO.format(items=item_lines(todo)) + NOTE_HELP.format(key=key)]


def note(argv):
    try:
        return note_command(argv)
    except OSError as exc:
        return fail("這次沒有記下：%s。重跑同一行指令" % exc)


def note_command(argv):
    usage = ('用法：--note <清單代碼> add rule|todo|wait "內容" ｜ done <編號> "原因" [確認碼] ｜ list ｜ '
             'allow %s <個數> "user 同意的原話"' % "|".join(CONSENTS))
    if len(argv) < 2 or not re.match(r"[0-9a-f]{8}$", argv[0]):
        return fail(usage)
    root = project_root(os.getcwd())
    if git(["rev-parse", "--git-dir"], root) is None:
        return fail("%s 不是 git 專案" % root)
    key, op, rest = argv[0], argv[1], argv[2:]
    if op == "add" and len(rest) == 2 and rest[0] in KINDS and rest[1].strip():
        text = " ".join(rest[1].split())
        if len(text) > NOTE_MAX:
            return fail("內容 %d 字，上限 %d；拆成幾項，或把細節寫進檔案再記路徑" % (len(text), NOTE_MAX))
        session_log(root, key, op="add", id=os.urandom(3).hex(), kind=rest[0], text=text)
    elif op == "done" and len(rest) in (2, 3) and rest[1].strip():
        found = [(p, i) for p in session_files(root) for i in session_items(p)[0] if i["id"] == rest[0]]
        if not found:
            return fail("編號 %s 不在清單上" % rest[0])
        owner, item = os.path.basename(found[0][0])[:-6], found[0][1]
        if rest[2:] != [item.get("code")]:
            code = os.urandom(2).hex()
            session_log(root, owner, op="ask", id=item["id"], code=code, why=rest[1])
            return fail(NOTE_CONFIRM.format(key=key, label=KINDS[item["kind"]], why=rest[1], code=code,
                                            question=NOTE_QUESTIONS[item["kind"]], **{k: item[k] for k in ("id", "at", "text")}))
        session_log(root, owner, op="done", id=item["id"], why=rest[1])
    elif op == "allow" and len(rest) == 3 and rest[0] in CONSENTS and re.match(r"[1-9]\d?$", rest[1]):
        quote = " ".join(rest[2].split())
        if not quoted_by_user(quote, load_said(root, key)):
            return fail("沒有放行：要引用 user 最新訊息或回答裡的完整詞句，工具的模式開關不算同意。還沒同意就先問 user")
        if any(what == rest[0] for what, _ in agent_state(session_path(root, key))["quotes"]):
            return fail("沒有放行：user 這則訊息的同意已經登記過一次，不能重複用。還要更多就再問 user")
        session_log(root, key, op="allow", what=rest[0], count=int(rest[1]), quote=quote)
        emit("已放行 %s %s 個\n" % (rest[0], rest[1]))
        return 0
    elif op != "list" or rest:
        return fail(usage)
    emit((item_lines(session_items(session_path(root, key))[0]) or "清單是空的") + "\n")
    return 0


# ---- 開代理前的額度把關 ----
GATED_AGENTS = ("high", "mid", "fork", "workflow", "other")
CONSENTS = GATED_AGENTS + ("push",)
PUSH_KINDS = (("main", REASON_PUSH_MAIN), ("force", REASON_FORCE), ("delete", REASON_DELETE_MAIN))
PUSH_PASS_STORE = "collab-push-pass"  # 這次推送已經問過 user；git_guard.py 用掉後刪除
PUSH_QUOTE_TAIL = (
    "user 這一輪已經叫你推到這個分支的話，先執行 python3 tools/hooks/collab_hook.py --note {key} allow push 1 'user 叫你推的原話'"
    "，再推一次就會放行，不必再問。"
)
MID_MAX = 3  # 每則 user 訊息之後可以直接開的個數；等於 docs/cold-review.md 的送審上限
MODEL_HINT = "哪個模型算哪一階看 docs/agents/{agent}.md。"
REASON_AGENT_MODEL = (
    "開代理要明填 model，不然會沿用主對話的模型。照 AGENTS.md〈用最省的做法〉：先看能不能自己做完；"
    "要派就選做得到的最低階模型，測試與小事用低階，審查用中階。填好再開一次。" + MODEL_HINT
)
REASON_WORKFLOW_MODEL = (
    "這裡有 {missing} 個代理沒寫 model，會沿用主對話的模型。每個都直接寫上 model，"
    "照 AGENTS.md〈用最省的做法〉選做得到的最低階；補好再送。" + MODEL_HINT
)
REASON_AGENT_GATE = (
    "這個（{what}）要 user 先同意才能開。照 AGENTS.md〈用最省的做法〉，先看能不能自己做完，"
    "或改用低階、每則 user 訊息 %d 個以內的中階模型，那些不必問（" % MID_MAX + MODEL_HINT + "）。真的需要才問 user："
    "開幾個、什麼模型、大約多少花費、不開會少掉什麼。"
    "user 不在就先做不需要它的部分。user 同意後在專案根目錄執行 "
    "python3 tools/hooks/collab_hook.py --note {key} allow {what} <個數> 'user 同意的原話'，再開那一批。"
    "不要改用別的工具、別的 session 或拆小來繞過。"
)


def said_path(root, key):
    return session_path(root, key)[: -len(".jsonl")] + ".said"


def save_said(root, key, text, answer=False):
    """只留 user 最新一則訊息（與之後的問答回答），覆寫不累積；只用來核對同意的原話。"""
    path = said_path(root, key)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    said = load_said(root, key) + "\n" if answer else ""
    try:
        write_atomic(path, (said + text)[-SAID_MAX:])
    except OSError as exc:
        sys.stderr.write("collab_hook: user 的話沒有記下（%s）；要同意才能做的事會先擋下\n" % exc)


def load_said(root, key):
    path = said_path(root, key)
    if not os.path.isfile(path):
        return ""
    with open(path, encoding="utf-8") as handle:
        return handle.read()


def quoted_by_user(quote, said):
    """引文要是 user 說過的完整詞句：前後是標點、空白或頭尾，不能只切半個字；工具的模式開關（各家的 switches）不是同意，不算。"""
    for word in {w for name in adapters.names() for w in adapters.load(name).switches}:
        said = re.sub(re.escape(word), "\n", said, flags=re.I)
    pattern = r"\s+".join(re.escape(part) for part in quote.split())
    return re.search(r"\w", quote) is not None and re.search(r"(?:^|[\W_])" + pattern + r"(?:$|[\W_])", said) is not None


def agent_state(path):
    """這則 user 訊息之後：還沒用掉的同意、已登記過的引文、開過幾個中階代理。"""
    state = {"left": {}, "quotes": [], "mids": 0}
    if not os.path.isfile(path):
        return state
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            try:
                event = json.loads(line)
                op = event["op"]
                if op == "prompt":  # 同意只算到 user 下一句話為止
                    state.update(left={}, quotes=[], mids=0)
                elif op == "answer":  # user 又回答了一次，可以再登記；沒用完的同意照舊
                    state["quotes"] = []
                elif op == "allow":
                    state["left"][event["what"]] = state["left"].get(event["what"], 0) + event["count"]
                    state["quotes"].append((event["what"], event["quote"]))
                elif op == "agent":
                    if event["used"]:
                        state["left"][event["what"]] -= 1
                    state["mids"] += event["mids"]
            except (ValueError, KeyError, TypeError):
                continue  # 壞掉的行由 session_items 說明
    return state


def use_consent(root, key, what, mids=None):
    """有同意額度，或 mids（這次會開幾個中階代理；None＝不能免問）加上去不超過上限，就記一筆並回 True。讀次數與記次數在同一把鎖裡，平行也不會多放。"""
    path = session_path(root, key)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with session_lock(path):
        state = agent_state(path)
        free = mids is not None and state["mids"] + mids <= MID_MAX
        used = state["left"].get(what, 0) > 0 and not (free and what == "workflow")  # 免問的 workflow 不吃掉別的 workflow 的同意
        if not used and not free:
            return False
        line = json.dumps({"op": "agent", "what": what, "used": used, "mids": mids or 0, "at": time.strftime("%Y-%m-%d %H:%M")})
        with open(path, "ab") as handle:
            handle.write((line + "\n").encode("utf-8"))
    return True


def check_agent(agent, spawn, data, root):
    if None in spawn.models:
        return (REASON_WORKFLOW_MODEL if spawn.kind == "workflow" else REASON_AGENT_MODEL).format(
            missing=spawn.models.count(None), agent=agent.name)
    tiers = [agent.tier(m) for m in spawn.models]
    if spawn.kind != "fork" and set(tiers) == {"low"}:
        return None
    mids = tiers.count("mid") if spawn.kind != "fork" and set(tiers) <= {"low", "mid"} and not spawn.repeats else None
    what = next(t for t in ("high", "other", "mid", "low") if t in tiers) if spawn.kind == "model" else spawn.kind
    session_id = session_id_of(data, root)
    if session_id is None:
        return spawn.seen + REASON_AGENT_GATE.format(what=what, key="<清單代碼>", agent=agent.name)
    key = session_key(session_id)
    try:
        ok = use_consent(root, key, what, mids)
    except OSError as exc:
        return "無法核對代理用量（%s），先擋下；重試一次" % exc
    return None if ok else spawn.seen + REASON_AGENT_GATE.format(what=what, key=key, agent=agent.name)


def push_allowed(data, root):
    """user 這一輪已叫 agent 推到 main，並用 --note allow push 登記過原話。回（放行嗎, 登記方式的說明）。"""
    session_id = session_id_of(data, root)
    if session_id is None:
        return False, ""
    key = session_key(session_id)
    try:
        if use_consent(root, key, "push"):
            return True, ""
    except OSError as exc:
        sys.stderr.write("collab_hook: 無法核對推送的同意（%s），照舊詢問\n" % exc)
    return False, PUSH_QUOTE_TAIL.format(key=key)


def record_answers(answers, data, root):
    """問答工具的回答也算 user 說的話；只取 user 選的或填的，不取選項文字。"""
    session_id = session_id_of(data, root)
    if session_id is None or not answers:
        return
    key = session_key(session_id)
    # 已登記過同意，就只留新的回答，免得舊的原話再被引用一次
    used = agent_state(session_path(root, key))["quotes"]
    save_said(root, key, "\n".join(answers), answer=not used)
    session_mark(root, key, "answer")


SAID_MAX = 20000  # 字


# ---- 結束前提問（SessionStart 記下已列過的題、Stop 列出本 session 新出現的題）----
QUESTIONS_STORE = "collab-questions"
REMINDER_QUESTIONS = (
    "QUESTIONS.md 有本 session 還沒列給 user 的未答題：{titles}。結束這一輪前，用內建問答工具把它們一次問完"
    "（與本輪無關的也問）；本輪已經用問答工具問過就不必重問，直接結束。user 答了：照 docs/procedures/questions.md"
    " 搬走答案並刪題；能在本輪做的（例如 user 同意改受保護檔）本輪做完，與本輪無關的排進之後的工作。"
)


def load_shown(path):
    if not os.path.isfile(path):
        return []
    with open(path, encoding="utf-8") as handle:
        shown = json.load(handle)
    if not isinstance(shown, list):
        raise ValueError("已列過的題紀錄不是清單")
    return shown


def mark_questions_shown(data, root, titles):
    session_id = data.get("session_id")
    if not titles or not isinstance(session_id, str) or not session_id or git(["rev-parse", "--git-dir"], root) is None:
        return
    path = store_path(root, QUESTIONS_STORE, session_id)
    shown = load_shown(path)
    write_atomic(path, json.dumps(sorted(set(shown) | set(titles)), ensure_ascii=False))


def questions_reminder(root, session_id):
    """本 session 開工注入或上次提醒都沒列過的未答題；每題同一 session 只提醒一次。"""
    titles = unanswered_titles(root)
    if not titles:
        return []
    path = store_path(root, QUESTIONS_STORE, session_id)
    shown = set(load_shown(path))
    new = [t for t in titles if t not in shown]
    if not new:
        return []
    write_atomic(path, json.dumps(sorted(shown | set(new)), ensure_ascii=False))
    return [REMINDER_QUESTIONS.format(titles=shown_list(new))]


# ---- 開工基線（SessionStart 記、Stop 比對）----
BASELINE_STORE = "collab-baseline"
REMINDER_OTHERS = (
    "開工後這些檔變成未提交（可能是 shell 指令改的，也可能是別的 session 改的）：{files}。"
    "是本輪改的就一起照 docs/procedures/close-round.md 收尾；不是本輪改的不要動。"
)
REMINDER_ROADMAP = (
    "本 session 開工後 ROADMAP 新增了：{lines}。逐條確認：不做會讓本輪交付不正確或不完整、"
    "或與本輪直接相關且做得到的，本輪做完；留下的在回報寫出為什麼本輪不做。"
)


def store_path(root, store, key):
    return os.path.join(git_dir_path(root, store), hashlib.sha1(key.encode("utf-8")).hexdigest())


def write_atomic(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = "%s.%d.tmp" % (path, os.getpid())
    with open(tmp, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)
    os.replace(tmp, path)


def dirty_paths(root):
    # --no-optional-locks：其他 session 共用這份工作樹，一般的 status 可能搶 index 鎖
    status = git_out(["--no-optional-locks", "status", "--porcelain", "-z", "--no-renames", "--untracked-files=all"], root)
    return sorted({item[3:] for item in status.split("\0") if item})


def save_baseline(data, root):
    """同一 session 只記第一次：之後的 resume、clear、compact 都沿用開工時的基線。"""
    session_id = data.get("session_id")
    if not isinstance(session_id, str) or not session_id or git(["rev-parse", "--git-dir"], root) is None:
        return
    path = store_path(root, BASELINE_STORE, session_id)
    if os.path.exists(path):
        return
    head = git(["rev-parse", "-q", "--verify", "HEAD"], root) or ""
    write_atomic(path, json.dumps({"head": head, "dirty": dirty_paths(root)}, ensure_ascii=False))


def baseline_reminders(root, session_id, left, repeat=False):
    """開工後才變成未提交、又不在檔案工具紀錄裡的檔，以及開工後 ROADMAP 新增的行。同樣內容只提醒一次。"""
    path = store_path(root, BASELINE_STORE, session_id)
    if not os.path.isfile(path):
        return []
    try:
        with open(path, encoding="utf-8") as handle:
            base = json.load(handle)
        before, head = set(map(os.path.normcase, base["dirty"])), base["head"]
    except (ValueError, KeyError, TypeError) as exc:
        sys.stderr.write("collab_hook: 開工基線壞掉（%s），略過比對\n" % exc)
        return []
    known = before | set(map(os.path.normcase, left))
    others = [p for p in dirty_paths(root) if os.path.normcase(p) not in known]
    added = []
    if head:
        diff = git_out(["diff", "--no-color", "--no-ext-diff", "-U0", head, "--",
                        doc_rel(root, "ROADMAP.md"), doc_rel(root, "ROADMAP")], root)
        added = [l[1:].strip() for l in diff.splitlines() if l.startswith("+") and not l.startswith("+++") and l[1:].strip()]
    if not others and not added:
        return []
    signature = hashlib.sha1(json.dumps([others, added], ensure_ascii=False).encode("utf-8")).hexdigest()
    seen = path + ".notified"
    if os.path.isfile(seen) and not repeat:
        with open(seen, encoding="utf-8") as handle:
            if handle.read().strip() == signature:
                return []
    write_atomic(seen, signature)
    notes = []
    if others:
        notes.append(REMINDER_OTHERS.format(files=shown_list(others)))
    if added:
        lines = ["「%s」" % (l if len(l) <= 80 else l[:80] + "…") for l in added]
        notes.append(REMINDER_ROADMAP.format(lines=shown_list(lines, sep="")))
    return notes


def shown_list(items, sep="、"):
    return sep.join(items[:SHOWN]) + ("等共 %d 個" % len(items) if len(items) > SHOWN else "")


# ---- 成功方法候選（PostToolUse 記、專項整理時判斷）----
RECIPE_STORE = "collab-recipes"
FAILURE_STORE = "collab-last-failure"
_TRIVIAL_PROGRAMS = {"cd", "pushd", "popd", "echo", "printf", "export", "set", "true", "false", ":", "source", ".", "sleep"}


def main_program(command):
    """指令裡第一個有意義的程式名稱（略過 cd、echo 等與外層 shell）；判斷不了回傳 None。"""
    for tokens in _simple_commands(command) or []:
        prog = _prog(tokens[0])
        if prog and prog not in _TRIVIAL_PROGRAMS and prog not in _SHELLS:
            return prog
    return None


def git_dir_path(root, store):
    base = git_out(["rev-parse", "--git-path", store], root).strip()
    return base if os.path.isabs(base) else os.path.join(root, base)


def record_recipe(agent, data, root):
    session_id = data.get("session_id")
    if not isinstance(session_id, str) or not session_id:
        return 0
    command = agent.shell_command(data.get("tool_name") or "", data.get("tool_input"))
    code = adapters.exit_code(data.get("tool_response"))
    if command is None or code is None:
        return 0
    prog = main_program(command)
    if prog is None:
        return 0
    failure = store_path(root, FAILURE_STORE, session_id + "\n" + prog)
    if code != 0:
        write_atomic(failure, json.dumps({"command": command, "exit_code": code}, ensure_ascii=False))
        return 0
    if not os.path.isfile(failure):
        return 0
    with open(failure, encoding="utf-8") as handle:
        failed = json.load(handle)
    os.remove(failure)
    if not isinstance(failed, dict) or failed.get("command") == command:  # 原指令重跑成功：沒有學到新方法
        return 0
    record = {"time": time.strftime("%Y-%m-%d %H:%M:%S %z"), "agent": agent.name, "platform": sys.platform, "program": prog,
              "failed": failed.get("command"), "failed_exit_code": failed.get("exit_code"), "succeeded": command}
    text = json.dumps(record, ensure_ascii=False, indent=1)
    name = hashlib.sha1((session_id + "\n" + text).encode("utf-8")).hexdigest()[:16] + ".json"
    write_atomic(os.path.join(git_dir_path(root, RECIPE_STORE), name), text)
    return 0


def warn_changed_data(agent, data, root, event):
    try:
        changed = changed_data(root, data)
        if changed:
            emit(agent.context(event, DATA_CHANGED.format(files="\n".join(changed))))
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        sys.stderr.write("collab_hook: 真實資料比對失敗（%s），這次沒有檢查\n" % exc)


def post_tool_use(agent, data, root):
    answers = agent.answers(data)
    if answers is not None:
        record_answers(answers, data, root)
        return 0
    if agent.warns_after_tool and agent.shell_command(data.get("tool_name") or "", data.get("tool_input")):
        warn_changed_data(agent, data, root, "PostToolUse")
    record_edits(agent, data, root)
    try:
        record_recipe(agent, data, root)
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        sys.stderr.write("collab_hook: 成功方法候選沒有記下（%s）\n" % exc)
    return 0


# ---- 真實資料保護（UserPromptSubmit 備份、PostToolUse 比對）----
# 指令跑之前看不出會寫哪些檔：每則 user 訊息先備份，指令跑完發現變了就告訴 agent；執行前的提醒見下面〈試跑專案程式前先擋一次〉。

DATA_STORE = "collab-data"
DATA_KEEP = 5  # 每個檔留幾份不同內容
DATA_MAX_FILES = 50  # 超過就是資料集，不是使用者存檔
DATA_MAX_BYTES = 5 * 1024 * 1024
_DATA_SUFFIXES = (".db", ".sqlite", ".sqlite3")
# 路徑裡有這些字的是產物、相依或測試資料，不是使用者存檔
_NOT_DATA = re.compile(r"(?:^|[/._-])(?:node_modules|venv|env|site-packages|__pycache__|dist|build|out|target|cache|tmp|temp|logs?|coverage"
                       r"|vendor|worktrees?|tests?|e2e|demo\d*|probe|fixtures?|samples?|mocks?|backups?)(?=$|[/._-])", re.I)
DATA_CHANGED = (
    "這一輪開始後，這些不在 git 裡的真實資料變了（不一定是剛才的指令）：\n{files}\n"
    "先比對兩份備份差在哪。確定全是你自己試跑或測試寫進去的，才用開始時的備份還原，之後改用暫存目錄裡的複本試，並在回報寫出這件事。"
    "是 user 要你改的、user 自己或別的程式寫的，或看不出來：不要還原，在回報寫明檔名。"
)
# 金鑰憑證不多留一份
_PRIVATE_DATA = re.compile(r"credential|secret|token|passw|auth(?!or)|cookie|api.?key|private|(?:^|[/._-])keys?(?=$|[/._-])", re.I)


def data_files(root):
    """被 git 忽略的使用者資料（相對路徑）：各層 data 資料夾裡的檔，與任何被忽略的資料庫檔。
    整個被忽略的資料夾只看最上層：更深的多半是程式產生的，數量也大。data 裡檔案太多就只留資料庫。"""
    found, plain = [], []
    for entry in git_out(["ls-files", "-o", "-i", "--exclude-standard", "--directory", "-z"], root).split("\0"):
        if not entry or _NOT_DATA.search(entry):
            continue
        names = [entry]
        if entry.endswith("/"):
            with os.scandir(os.path.join(root, entry)) as items:
                names = [entry + item.name for item in items if item.is_file(follow_symlinks=False)]
        for name in names:
            if _NOT_DATA.search(name) or is_secret_name(name) or _PRIVATE_DATA.search(name):
                continue
            if name.lower().endswith(_DATA_SUFFIXES):
                found.append(name)
            elif "data" in name.lower().split("/")[:-1] and not name.endswith(("-wal", "-shm", "-journal", ".log", ".lock")):
                plain.append(name)
    return (found + (plain if len(plain) <= DATA_MAX_FILES else []))[:DATA_MAX_FILES]


def file_digest(path):
    with open(path, "rb") as handle:
        return hashlib.sha256(handle.read()).hexdigest()


def in_use(path):
    """SQLite 有還沒併回主檔的 -wal：這時只複製或只蓋掉主檔，資料庫會壞。"""
    wal = path + "-wal"
    return os.path.isfile(wal) and os.path.getsize(wal) > 0


def keep_copy(base, rel, path):
    """把現在的內容存一份，回傳（內容雜湊, 相對於 base 的備份路徑）。同樣內容只有一份，每個檔最多留 DATA_KEEP 份。"""
    digest = file_digest(path)
    name = hashlib.sha1(rel.encode("utf-8")).hexdigest()[:12] + "/" + digest[:16] + os.path.splitext(rel)[1]
    copy = os.path.join(base, name)
    folder = os.path.dirname(copy)
    os.makedirs(folder, exist_ok=True)
    shutil.copyfile(path, copy)
    for stale in sorted((os.path.join(folder, n) for n in os.listdir(folder)), key=os.path.getmtime)[:-DATA_KEEP]:
        os.unlink(stale)
    return digest, name


def snapshot_data(root, key):
    """備份內容有變的資料檔並記下這一輪的起點。備份在 git 目錄裡，不進工作樹。"""
    base = git_dir_path(root, DATA_STORE)
    index_path = os.path.join(base, key + ".json")
    old, index = load_data_index(index_path), {}
    if os.path.isfile(index_path):
        os.unlink(index_path)  # 這次沒做完時，不能留著上一輪的起點叫 agent 還原
    names, names_path = data_files(root), files_list_path(base, key)
    if names:
        write_atomic(names_path, json.dumps(names, ensure_ascii=False))
    elif os.path.isfile(names_path):
        os.unlink(names_path)
    for rel in names:
        path = os.path.join(root, rel)
        try:
            info = os.stat(path)
            if info.st_size > DATA_MAX_BYTES or in_use(path):
                continue
            mark, entry = [info.st_size, info.st_mtime_ns], old.get(rel)
            if not entry or entry["mark"] != mark or not os.path.isfile(os.path.join(base, entry["copy"])):
                digest, copy = keep_copy(base, rel, path)
                entry = {"mark": mark, "digest": digest, "copy": copy}
        except OSError as exc:
            sys.stderr.write("collab_hook: %s 沒有備份（%s）；這一輪它變了不會提醒\n" % (rel, exc))
            continue
        index[rel] = dict(entry, told=False)
    if index:
        write_atomic(index_path, json.dumps(index, ensure_ascii=False))


def load_data_index(path):
    if not os.path.isfile(path):
        return {}
    try:
        with open(path, encoding="utf-8") as handle:
            return json.load(handle)
    except ValueError:
        return {}


def changed_data(root, data):
    """和這一輪起點不同的資料檔，每個一行說明。現在的內容也先存一份，還原錯了才救得回來。說過一次，還原後才會再說。"""
    session_id = session_id_of(data, root)
    if session_id is None:
        return []
    base = git_dir_path(root, DATA_STORE)
    index_path = os.path.join(base, session_key(session_id) + ".json")
    index, changed, dirty = load_data_index(index_path), [], False
    for rel, entry in index.items():
        path, same, now = os.path.join(root, rel), False, "檔案已不存在"
        if os.path.isfile(path):
            info = os.stat(path)
            same = entry["mark"] == [info.st_size, info.st_mtime_ns] or file_digest(path) == entry["digest"]
        if same == (not entry["told"]):
            continue
        entry["told"], dirty = not same, True
        if same:
            continue
        if in_use(path):
            now = "資料庫還有 -wal 檔、沒有另存，先停掉使用它的程式才能比對或還原"
        elif os.path.isfile(path):
            now = "現在的內容：" + data_copy(base, keep_copy(base, rel, path)[1])
        changed.append("- %s（開始時：%s；%s）" % (rel, data_copy(base, entry["copy"]), now))
    if dirty:
        write_atomic(index_path, json.dumps(index, ensure_ascii=False))
    return changed


def data_copy(base, name):
    copy = os.path.join(base, name)
    return copy.replace(os.sep, "/") if os.path.isfile(copy) else "備份已被較新的版本取代，不要還原"


# ---- 試跑專案程式前先擋一次（PreToolUse）----
# 真實資料有沒有，看這一輪備份時記下的檔名清單，不在每條指令重掃 git。
# 這是提醒，不是保護：判斷不出目錄或腳本時放行。

DATA_RUN_STORE = "collab-data-run"
REASON_DATA_RUN = (
    "這個專案有不在 git 裡的真實資料：{files}。這條指令會執行專案自己的程式，可能寫到它們。"
    "先把專案複製到新的暫存資料夾（`mktemp -d`），在那裡跑。user 本來就要你操作這些真實資料，或你確定只讀不寫，原指令再執行一次會放行。"
)
REASON_DATA_TEST = (
    "這個專案有不在 git 裡的真實資料：{files}。跑測試前先確認測試不會寫到它們（改過函式簽章後，舊測試可能寫進真實檔案）；"
    "不確定就把專案複製到新的暫存資料夾（`mktemp -d`）跑。確認過再執行一次會放行，本 session 之後的測試不再提醒。"
)
_CD_PROGRAMS = {"cd", "chdir", "pushd", "set-location", "sl", "push-location"}
_TEST_PROGRAMS = {"pytest", "py.test", "jest", "vitest", "mocha", "ava"}
_PACKAGE_MANAGERS = {"npm", "pnpm", "yarn", "bun"}
_STATIC_SCRIPTS = re.compile(r"^(build|lint|typecheck|type-check|tsc|check|format|fmt)($|[:\-])")
_SCRIPT_SUFFIXES = (".py", ".js", ".mjs", ".cjs", ".ts", ".sh", ".ps1", ".bat", ".cmd")
_UV_VALUE_OPTS = {"--with", "--with-requirements", "-p", "--python", "--env-file", "--extra", "--group", "--package", "--project"}


def files_list_path(base, key):
    return os.path.join(base, key + ".files.json")


def data_names(root, data):
    session_id = session_id_of(data, root)
    if session_id is None:
        return []
    path = files_list_path(git_dir_path(root, DATA_STORE), session_key(session_id))
    names = load_data_index(path)
    return names if isinstance(names, list) else []


def _local_path(arg, cwd):
    """指令裡的路徑換成絕對路徑；含變數、或相對路徑而目前目錄未知時回傳 None。"""
    if not arg or arg == "-" or "$" in arg or "%" in arg:
        return None
    if os.name == "nt":
        arg = re.sub(r"^/([A-Za-z])(?=/|$)", r"\1:", arg)  # Git Bash 的 /c/...
    arg = os.path.expanduser(arg)
    if os.path.isabs(arg):
        return arg
    return os.path.join(cwd, arg) if cwd else None


def _inside(arg, cwd, root):
    """在專案裡就回傳相對路徑，否則 None。"""
    path = _local_path(arg, cwd)
    rels = rels_to_root(path, cwd or root, root) if path else []
    return rels[0] if rels else None


def _skip_options(args, with_value):
    i = 0
    while i < len(args) and args[i].startswith("-") and args[i] != "-":
        i += 2 if args[i] in with_value else 1
    return args[i:]


def _script_target(arg, cwd, root):
    rel = _inside(arg, cwd, root)
    if rel is None or rel == "tools/outline.py" or rel.startswith("tools/hooks/") \
            or re.search(r"(^|/)(node_modules|\.venv|venv)/", rel):
        return []
    name = rel.rsplit("/", 1)[-1].lower()
    if re.search(r"(^|/)(tests?|__tests__)/", rel) or re.search(r"^test_|_test\.py$|\.(test|spec)\.[cm]?[jt]sx?$", name):
        return ["test"]
    return ["run:" + rel]


def _test_target(args, cwd, root):
    """測試指令：有指到路徑就看路徑，沒有就看目前目錄。"""
    paths = [p for p in (_local_path(a.split("::")[0], cwd) for a in _positional(args)) if p and os.path.exists(p)]
    if paths:
        return ["test"] if any(_inside(p, cwd, root) is not None for p in paths) else []
    return ["test"] if _inside(".", cwd, root) is not None else []


def _code_target(code, cwd, root, names):
    """python -c、node -e 的內容提到資料檔才算。"""
    text = re.sub(r"\\+", "/", code)
    if not any(n in text or n.rsplit("/", 1)[-1] in text for n in names):
        return []
    if _inside(".", cwd, root) is None and root.replace("\\", "/") not in text:
        return []
    return ["run:code " + hashlib.sha1(code.encode("utf-8")).hexdigest()[:8]]


def _module_target(module, args, cwd, root):
    if module in ("pytest", "unittest"):
        return _test_target(args, cwd, root)
    base = module.replace(".", "/")
    for candidate in (base + ".py", base + "/__main__.py", "src/" + base + ".py", "src/" + base + "/__main__.py"):
        path = _local_path(candidate, cwd)
        if path and os.path.isfile(path):
            return _script_target(path, cwd, root)
    return []


def _python_targets(args, cwd, root, names, command):
    i = 0
    while i < len(args):
        a = args[i]
        if a in ("-c", "-m") and i + 1 < len(args):
            if a == "-c":
                return _code_target(args[i + 1], cwd, root, names)
            return _module_target(args[i + 1], args[i + 2:], cwd, root)
        if a == "-" or a.startswith("<"):
            break
        if not a.startswith("-"):
            return _script_target(a, cwd, root)
        i += 2 if a in ("-X", "-W") else 1
    return _code_target(command, cwd, root, names)  # 從 stdin 讀程式（heredoc、管線）


def _package_targets(prog, args, cwd, root):
    for i, a in enumerate(args[:-1]):
        if a in ("--prefix", "-C", "--dir", "--cwd"):
            cwd = _local_path(args[i + 1], cwd)
            args = args[:i] + args[i + 2:]
            break
    if "--" in args:
        args = args[:args.index("--")]
    pos = _positional(args)
    if not pos or _inside(".", cwd, root) is None:
        return []
    sub, name = pos[0], None
    if sub in ("test", "t") or sub.startswith("test:"):
        return ["test"]
    if sub in ("run", "run-script") and len(pos) > 1:
        name = pos[1]
    elif sub == "start":
        name = sub
    elif prog != "npm":  # yarn seed、pnpm seed：只認 package.json 裡有的 script
        try:
            with open(os.path.join(cwd, "package.json"), encoding="utf-8") as handle:
                name = sub if sub in (json.load(handle).get("scripts") or {}) else None
        except (OSError, ValueError, AttributeError):
            name = None
    if name is None or _STATIC_SCRIPTS.match(name):
        return []
    return ["test"] if name.startswith("test") else ["run:%s run %s" % (prog, name)]


def run_targets(tokens, cwd, root, names, command):
    """一個簡單指令會跑到專案的什麼：[] 不算，"test" 是測試，"run:…" 是腳本或模組。"""
    program, args = tokens[0], tokens[1:]
    prog = _prog(program)
    if prog == "timeout":  # timeout [選項] 秒數 指令
        rest = _skip_options(args, {"-s", "-k", "--signal", "--kill-after"})[1:]
        return run_targets(rest, cwd, root, names, command) if rest else []
    if prog in ("uv", "poetry", "pipenv", "pdm", "rye") and args[:1] == ["run"]:
        rest = args[1:]
        while rest and rest[0].startswith("-") and rest[0] != "-m":
            if rest[0] == "--directory" and len(rest) > 1:
                cwd = _local_path(rest[1], cwd)
                rest = rest[2:]
            else:
                rest = rest[2 if rest[0] in _UV_VALUE_OPTS else 1:]
        if rest[:1] == ["-m"]:
            return _module_target(rest[1], rest[2:], cwd, root) if len(rest) > 1 else []
        if not rest:
            return []
        if rest[0].endswith(".py"):
            return _script_target(rest[0], cwd, root)
        return run_targets(rest, cwd, root, names, command)
    if prog in ("npx", "bunx") or (prog in ("npm", "pnpm", "yarn") and args[:1] in (["exec"], ["dlx"])):
        rest = _skip_options(args if prog in ("npx", "bunx") else args[1:], {"-p", "--package"})
        return run_targets(rest, cwd, root, names, command) if rest else []
    if prog == "python":
        return _python_targets(args, cwd, root, names, command)
    if prog in ("node", "nodejs", "tsx", "ts-node", "deno") or (prog == "bun" and args[:1] and args[0].endswith(_SCRIPT_SUFFIXES)):
        if "--check" in args or (prog == "node" and "-c" in args):
            return []
        if "--test" in args:
            return _test_target(args, cwd, root)
        for i, a in enumerate(args[:-1]):
            if a in ("-e", "-p", "--eval", "--print"):
                return _code_target(args[i + 1], cwd, root, names)
        rest = _skip_options(args, {"-r", "--require", "--import", "--loader"})
        if prog == "deno" and rest:
            if rest[0] == "test":
                return _test_target(rest[1:], cwd, root)
            if rest[0] != "run":
                return []
            rest = _skip_options(rest[1:], set())
        if prog == "tsx" and rest[:1] == ["watch"]:
            rest = rest[1:]
        return _script_target(rest[0], cwd, root) if rest else []
    if prog in _PACKAGE_MANAGERS:
        return _package_targets(prog, args, cwd, root)
    if prog in _TEST_PROGRAMS or (prog == "playwright" and args[:1] == ["test"]):
        return _test_target(args, cwd, root)
    if prog in ("cargo", "go", "make", "just"):
        sub = _positional(args)[:1]
        if sub == ["test"]:
            return _test_target([], cwd, root)
        if sub == ["run"] and prog in ("cargo", "go") and _inside(".", cwd, root) is not None:
            return ["run:%s run" % prog]
        return []
    if prog in _SHELLS:
        if any(a.lower() in _SHELL_PAYLOAD_FLAGS for a in args):
            return []  # 內容已由 _simple_commands 另外展開
        lowered = [a.lower() for a in args]
        rest = args[lowered.index("-file") + 1:] if "-file" in lowered else _positional(args)
        return _script_target(rest[0], cwd, root) if rest else []
    if ("/" in program or "\\" in program) and program.lower().endswith(_SCRIPT_SUFFIXES):
        return _script_target(program, cwd, root)
    return []


def trial_run(command, cwd, root, data):
    """回傳（要記的 key 清單, 擋下的理由）；不必擋回傳 ([], None)。"""
    names = data_names(root, data)
    if not names:
        return [], None
    keys, stack = [], []
    for tokens in _simple_commands(command) or []:
        prog = _prog(tokens[0])
        if prog in _CD_PROGRAMS:
            stack.append(cwd)
            rest = [a for a in tokens[1:] if not a.startswith("-") and a.lower() != "/d"]
            cwd = _local_path(rest[0], cwd) if rest else None
        elif prog in ("popd", "pop-location"):
            cwd = stack.pop() if stack else None
        else:
            keys += [k for k in run_targets(tokens, cwd, root, names, command) if k not in keys]
    if not keys:
        return [], None
    reason = REASON_DATA_TEST if keys == ["test"] else REASON_DATA_RUN
    return keys, reason.format(files=shown_list(names))


# ---- 收尾提醒（PostToolUse 記錄、Stop 檢查）----


def git_out(args, root):
    """跑 git 並回傳原樣 stdout；失敗就丟例外，由 main 以結束碼 1 收場（不擋人）。"""
    done = subprocess.run(
        ["git", "-C", root] + args, capture_output=True, timeout=20
    )
    if done.returncode != 0:
        raise RuntimeError("git %s 失敗：%s" % (" ".join(args[:2]), done.stderr.decode("utf-8", "replace").strip()))
    return done.stdout.decode("utf-8", "replace")


def close_round_store(root, session_id):
    return store_path(root, STORE, session_id)


def record_edits(agent, data, root):
    """每個改過的路徑一筆紀錄，四行：編輯當下 HEAD 與各分支指向的 commit、編輯留下的 blob、
    當時 git 有沒有追蹤這個路徑、相對專案根目錄的路徑。"""
    session_id = data.get("session_id")
    if not isinstance(session_id, str) or not session_id:
        return 0
    cwd = data.get("cwd") if isinstance(data.get("cwd"), str) else root
    targets = [p for action, p in agent.file_targets(data.get("tool_name") or "", data.get("tool_input")) if action == "edit"]
    if not targets:
        return 0
    store = close_round_store(root, session_id)
    for path in targets:
        full = os.path.normpath(path if os.path.isabs(path) else os.path.join(cwd, path))
        full = os.path.join(os.path.realpath(os.path.dirname(full)), os.path.basename(full))
        rel = rel_in_root(full, root)
        if rel is None:
            continue
        tips = git_out(["rev-parse", "HEAD"], root) + git_out(
            ["for-each-ref", "--format=%(objectname)", "refs/heads", "refs/remotes"], root
        )
        fields = (
            " ".join(sorted(set(tips.split()))),
            # 用 git 自己算的 blob，換行轉換等過濾器和 git add 時一致
            git_out(["hash-object", "--", rel], root).strip() if os.path.isfile(full) else NO_FILE,
            "tracked" if git_out(["--literal-pathspecs", "ls-files", "--", rel], root).strip() else "untracked",
            rel,
        )
        os.makedirs(store, exist_ok=True)
        name = hashlib.sha1(rel.encode("utf-8")).hexdigest()
        with open(os.path.join(store, name), "w", encoding="utf-8", newline="\n") as handle:
            handle.write("\n".join(fields))
    return 0


def edit_committed(root, tips, version, tracking, rel):
    """編輯之後做的 commit 有沒有收下這次編輯留下的版本。「之後」＝編輯當下沒有任何分支摸得到。
    只是近似：之後 fetch 或 reset 帶進來的舊 commit 也算；目前 HEAD 摸不到的 commit 不算。
    編輯當下 git 有追蹤的路徑被刪掉並提交也算（shell 刪檔不會被記錄）。"""
    wanted = {version, NO_FILE} if tracking == "tracked" else {version}
    # -m：否則 merge commit 不列檔案，而解完衝突的版本只存在那裡
    changes = git_out(
        ["--literal-pathspecs", "log", "--ignore-missing", "-m", "--raw", "--no-abbrev", "--no-renames",
         "--format=", "HEAD", "--not"] + tips.split() + ["--", rel],
        root,
    )
    return any(line.split()[3] in wanted for line in changes.splitlines() if line.startswith(":"))


def uncommitted_edits(root, store):
    """紀錄裡 git status 仍顯示、且最後一次編輯沒被任何 commit 收下的檔。其餘紀錄刪掉：
    之後的改動算別人的。"""
    if not os.path.isdir(store):
        return []
    entries = [os.path.join(store, n) for n in os.listdir(store)]
    if not entries:
        return []
    dirty = set(map(os.path.normcase, dirty_paths(root)))
    left = []
    for entry in entries:
        with open(entry, encoding="utf-8") as handle:
            fields = handle.read().split("\n", 3)
        if len(fields) == 4 and os.path.normcase(fields[3]) in dirty and not edit_committed(root, *fields):
            left.append(fields[3])
        else:
            os.unlink(entry)
    return sorted(left)


def new_edits(root, session_id, store, left):
    """left 裡有上次提醒之後才編輯過的檔時為真，並記下這次提醒過的內容。"""
    if not left:
        return False
    marks = []
    for name in sorted(os.listdir(store)):
        with open(os.path.join(store, name), encoding="utf-8") as handle:
            marks.append(handle.read())
    path = store_path(root, BASELINE_STORE, session_id) + ".edits"
    old = load_shown(path) if os.path.isfile(path) else []
    write_atomic(path, json.dumps(marks, ensure_ascii=False))
    return any(m not in old for m in marks)


def stop(agent, data, root):
    reason = ""
    session_id = data.get("session_id")
    if isinstance(session_id, str) and session_id:
        store = close_round_store(root, session_id)
        left = uncommitted_edits(root, store)
        if not data.get("stop_hook_active") and not data.get("background_tasks"):
            notes = [REMINDER.format(files=shown_list(left))] if new_edits(root, session_id, store, left) else []
            try:
                notes += questions_reminder(root, session_id)
            except (OSError, RuntimeError, subprocess.SubprocessError, ValueError) as exc:
                sys.stderr.write("collab_hook: 未答題比對失敗（%s），略過結束前提問\n" % exc)
            try:
                notes += todo_reminder(root, session_id)
            except (OSError, RuntimeError, subprocess.SubprocessError, ValueError) as exc:
                sys.stderr.write("collab_hook: session 清單讀不出來（%s），略過待做提醒\n" % exc)
            if notes:
                try:
                    notes += baseline_reminders(root, session_id, left)
                except (OSError, RuntimeError, subprocess.SubprocessError) as exc:
                    sys.stderr.write("collab_hook: 開工基線比對失敗（%s），不列其他檔\n" % exc)
                reason = "\n".join(notes)
    emit(agent.stop(reason))  # 有的工具即使放行也要 JSON
    return 0


def count_attempt(root, store, key):
    """這個 key 的嘗試次數加一並回傳（含這次）。紀錄放在 git 目錄下；讀寫失敗或內容壞掉就丟例外。"""
    base = git(["rev-parse", "--git-path", store], root)
    if not base:
        raise OSError("找不到 git 目錄")
    if not os.path.isabs(base):
        base = os.path.join(root, base)
    path = os.path.join(base, hashlib.sha1(key.encode("utf-8")).hexdigest())
    count = 0
    if os.path.exists(path):
        with open(path, encoding="utf-8") as handle:
            count = int(handle.read().strip())  # 壞掉就丟 ValueError
        if count < 1:
            raise ValueError("次數紀錄不合理：%d" % count)
    os.makedirs(base, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(str(count + 1))
    return count + 1


def gated_edit(agent, data, root, rels):
    """受保護檔。第 1 次擋下：規則檔要 agent 重想位置，契約檔要 agent 確認 user 已批准；
    第 2 次能跳出同意視窗的交給 user，不能的擋下要 agent 問 user、第 3 次起放行（user 已在問答裡同意）。
    能跳出視窗的第 2 次起每次都問。key＝session＋檔案清單：每個檔各自計數，user 對 AGENTS.md 的同意不會順帶放行程序檔。"""
    rules = [r for r in rels if is_rules_file(r)]
    contracts = [r for r in rels if not is_rules_file(r)]
    tail = DEFER.format(proposal=PROPOSAL_CONTRACT.format(path="、".join(contracts)) if contracts else "")
    session = data.get("session_id") or data.get("transcript_path") or "no-session"
    if not isinstance(session, str):
        session = "no-session"
    try:
        attempts = count_attempt(root, RULES_STORE, session + "\n" + "\n".join(rels))
    except (OSError, ValueError) as exc:
        sys.stderr.write("collab_hook: 受保護檔次數紀錄無法使用（%s），照舊擋下\n" % exc)
        return deny(agent, REASON_GATE_BROKEN.format(path="、".join(rels)) + tail)
    if attempts == 1:
        first = (REASON_RULES_FIRST.format(path="、".join(rules)) if rules else "") + (
            REASON_CONTRACT_FIRST.format(path="、".join(contracts)) if contracts else "")
        return deny(agent, first + tail)
    why = "；".join(
        ([REASON_RULES_WHY.format(path="、".join(rules))] if rules else [])
        + ([REASON_CONTRACT_WHY.format(path="、".join(contracts))] if contracts else [])
    )
    if agent.can_ask:
        return deny(agent, "要改受保護的檔：" + why + "。" + GATE_TAIL, ask=True)
    if attempts == 2:
        return deny(agent, "要改受保護的檔：" + why + "。" + REASON_GATE_NO_ASK + tail)
    return 0


def first_time(data, root, reason):
    """同一 session、同一個 key 的提醒是不是第一次。沒有 session 或紀錄無法使用時當成說過（只是提醒）。"""
    session = data.get("session_id")
    if not isinstance(session, str) or not session:
        return False
    try:
        return count_attempt(root, reason.store, session + "\n" + reason.key) == 1
    except (OSError, ValueError) as exc:
        sys.stderr.write("collab_hook: 提醒的次數紀錄無法使用（%s），放行\n" % exc)
        return False


def push_pass(root, ok):
    """留下或收回「這次推送已經問過 user」的一次性記號；ok 是問過的那一種（main、force、delete），git_guard.py 只放行同一種。寫不進去時 git 的 pre-push 會再擋一次，不會少擋。"""
    if git(["rev-parse", "--git-dir"], root) is None:
        return
    try:
        path = git_dir_path(root, PUSH_PASS_STORE)
        if ok:
            write_atomic(path, ok + "\n")
        elif os.path.isfile(path):
            os.unlink(path)
    except (OSError, RuntimeError, subprocess.SubprocessError) as exc:
        sys.stderr.write("collab_hook: 推送記號沒有更新（%s）\n" % exc)


def pre_tool_use(agent, data, root, allow_push_main):
    tool_name = data.get("tool_name") or ""
    tool_input = data.get("tool_input")
    cwd = data.get("cwd") or root
    command = agent.shell_command(tool_name, tool_input)
    spawn = agent.spawned(data, root)
    action = agent.session_action(data)
    if spawn is not None:
        reason = check_agent(agent, spawn, data, root)
    elif action is not None:
        reason = AskUser(REASON_SESSION.format(action=action), REASON_SESSION.no_ask_tail)
    elif command is not None:
        push_pass(root, None)  # 上一次問過但沒推的（user 拒絕）不能留給這一條用
        reason = check_shell(command, cwd, root, allow_push_main)
        if not reason or isinstance(reason, (AskUser, DenyOnce)):
            try:
                keys, why = trial_run(command, cwd, root, data)
            except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
                sys.stderr.write("collab_hook: 試跑檢查失敗（%s），放行\n" % exc)
                keys, why = [], None
            # 每個 key 都要記，不能短路
            if [k for k in keys if first_time(data, root, DenyOnce(why, DATA_RUN_STORE, k))]:
                if isinstance(reason, DenyOnce) and first_time(data, root, reason):
                    why = reason + "\n" + why
                return deny(agent, why)
        if reason is REASON_PUSH_MAIN:
            # 推 main 的同意只管推 main：同一行還有 force push 就以它為準；其他提醒先說一次，說過仍要核對推送
            other = check_shell(command, cwd, root, True)
            if isinstance(other, AskUser):
                reason = other
            elif isinstance(other, DenyOnce) and first_time(data, root, other):
                return deny(agent, str(other))
    elif _BROWSER_TOOL.match(tool_name) and contains_file_url(tool_input):
        reason = _REASON_FILE_PREVIEW
    else:
        reason = check_files(agent, tool_name, tool_input, cwd, root)
    if isinstance(reason, GatedEdit):
        return gated_edit(agent, data, root, list(reason))
    if isinstance(reason, DenyOnce):
        return deny(agent, str(reason)) if first_time(data, root, reason) else 0
    pushing = next((kind for kind, r in PUSH_KINDS if reason is r), None)
    if reason is REASON_PUSH_MAIN:
        allowed, tail = push_allowed(data, root)
        if allowed:
            push_pass(root, pushing)
            return 0
        reason = AskUser(reason + tail, reason.no_ask_tail)
    if isinstance(reason, AskUser):
        if agent.can_ask:
            if pushing:
                push_pass(root, pushing)
            return deny(agent, reason + ASK_TAIL, ask=True)
        return deny(agent, reason + reason.no_ask_tail)
    if reason:
        return deny(agent, reason)
    return 0


def parse_args(argv):
    agent, allow = None, False
    i = 0
    while i < len(argv):
        if argv[i] == "--agent" and i + 1 < len(argv):
            agent = argv[i + 1]
            i += 2
        elif argv[i] == "--allow-push-main":
            allow = True
            i += 1
        else:
            return None, False, "未知參數：%s" % argv[i]
    try:
        return adapters.load(agent), allow, None
    except ValueError as exc:
        return None, False, str(exc)


HEARTBEAT_STORE = "collab-heartbeat"


def heartbeat(root, agent, event):
    if git(["rev-parse", "--git-dir"], root) is None:
        return
    stamp = time.strftime("%Y-%m-%d %H:%M:%S %z")
    write_atomic(os.path.join(git_dir_path(root, HEARTBEAT_STORE), agent), "%s %s\n" % (stamp, event))


def health(argv):
    project = os.getcwd()
    if argv[:1] == ["--project"] and len(argv) == 2:
        project = argv[1]
    elif argv:
        return fail("--health 只接受 --project DIR")
    root = git(["rev-parse", "--show-toplevel"], project)
    if root is None:
        return fail("%s 不是 git 專案" % project)
    base = git_dir_path(root, HEARTBEAT_STORE)
    for agent in adapters.names() + ("generic",):
        path = os.path.join(base, agent)
        if os.path.isfile(path):
            with open(path, encoding="utf-8") as handle:
                emit("%s：最後觸發 %s\n" % (agent, handle.read().strip()))
        else:
            emit("" if agent == "generic" else "%s：未觸發（沒裝、沒被信任或還沒開過 session）\n" % agent)
    return 0


# ---- 沒有 hook 的工具：開工與收尾各跑一個指令 ----
def start_command(argv):
    root = git(["rev-parse", "--show-toplevel"], os.getcwd())
    if argv or root is None:
        return fail("用法：在 git 專案裡執行 --start（不接參數）")
    code = os.urandom(4).hex()
    data = {"session_id": code, "source": "startup"}
    heartbeat(root, "generic", "start")
    agent = adapters.Agent()
    agent.loads_state = True  # AGENTS.md 已經要它自己讀
    session_start(agent, data, root)
    try:
        snapshot_data(root, session_key(code))
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        emit("真實資料沒有備份（%s），收尾時不會檢查它有沒有變。\n" % exc)
    emit("開工代碼：%s\n回報前執行：python3 tools/hooks/collab_hook.py --finish %s\n%s\n" % (code, code, NOTE_HELP.format(key=session_key(code))))
    return 0


def finish_command(argv):
    root = git(["rev-parse", "--show-toplevel"], os.getcwd())
    if root is None or len(argv) != 1 or not re.match(r"[0-9a-f]{8}$", argv[0]):
        return fail("用法：在 git 專案裡執行 --finish <開工時給的代碼>")
    code = argv[0]
    if not os.path.isfile(store_path(root, BASELINE_STORE, code)):
        return fail("找不到開工代碼 %s 的紀錄：這個專案沒有用它開工過" % code)
    heartbeat(root, "generic", "finish")
    todo = [i for i in session_items(session_path(root, session_key(code)))[0] if i["kind"] == "todo"]
    notes = baseline_reminders(root, code, [], repeat=True) + questions_reminder(root, code)
    if todo:
        notes.append(REMINDER_TODO.format(items=item_lines(todo)))
    try:
        changed = changed_data(root, {"session_id": code})
        if changed:
            notes.append(DATA_CHANGED.format(files="\n".join(changed)))
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        notes.append("真實資料比對失敗（%s），自己確認有沒有被試跑或測試改到。" % exc)
    emit(("回報前還有這些要處理：\n" + "\n".join(notes) if notes else "沒有待收尾的事，可以回報。") + "\n")
    return 0


def main(argv):
    if argv[:1] == ["--health"]:
        return health(argv[1:])
    if argv[:1] == ["--start"]:
        return start_command(argv[1:])
    if argv[:1] == ["--finish"]:
        return finish_command(argv[1:])
    if argv[:1] == ["--skip-update"]:
        return skip_update(argv[1:])
    if argv[:1] == ["--note"]:
        return note(argv[1:])
    agent, allow_push_main, error = parse_args(argv)
    if error:
        return fail(error)
    try:
        data = json.loads(sys.stdin.buffer.read().decode("utf-8"))
    except (ValueError, OSError) as exc:
        return fail("stdin 不是有效的 JSON：%s" % exc)
    if not isinstance(data, dict):
        return fail("stdin 的 JSON 不是物件")
    data = agent.normalize(data)
    cwd = data.get("cwd") if isinstance(data.get("cwd"), str) else os.getcwd()
    root = project_root(cwd)
    event = data.get("hook_event_name")
    try:
        heartbeat(root, agent.name, event if isinstance(event, str) else "?")
    except (OSError, RuntimeError, subprocess.SubprocessError) as exc:
        sys.stderr.write("collab_hook: 心跳沒有記下（%s）\n" % exc)
    if event == "SessionStart":
        return session_start(agent, data, root)
    if event == "UserPromptSubmit":
        return user_prompt(agent, data, root)
    if event == "PreToolUse":
        return pre_tool_use(agent, data, root, allow_push_main)
    if event == "PostToolUse":
        return post_tool_use(agent, data, root)
    if event == "Stop":
        return stop(agent, data, root)
    if event == "Continue":  # 沒辦法在工具跑完後注入文字的工具，改在下一次呼叫模型前說
        warn_changed_data(agent, data, root, event)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except Exception as exc:  # 非預期錯誤：說明原因並以 1 結束，不能變成 2（阻擋）
        sys.exit(fail("非預期錯誤：%r" % (exc,)))
