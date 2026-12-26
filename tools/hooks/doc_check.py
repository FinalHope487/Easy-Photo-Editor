#!/usr/bin/env python3
"""collab-kit-init 的 git pre-commit 文件檢查。與 agent 無關，人和任何 agent 的 commit 都適用。

只檢查這次暫存的檔案：
  1. 任意 Markdown 不超過 32 KiB
  2. STATE.md 不超過 6 KiB
  3. 各家工具的入口檔有匯入規則檔（在 agent_<名稱>.py 的 check_docs，相關檔這次有動時才查）
  4. 產生區塊沒過期：Markdown 裡 `<!-- generated: 名稱 -->` 到 `<!-- /generated: 名稱 -->` 之間的內容，
     要等於 `python tools/gen/<名稱>.py` 印出的內容（只跑這次暫存檔裡出現的區塊）。腳本不存在只警告
  以上有問題時列出全部、以結束碼 1 擋下 commit；確定要略過時用 git commit --no-verify。

專案文件的位置：.collab-kit-manifest 記 layout=docs 時，STATE.md 等在 docs/ 底下（大小與匯入檢查跟著換路徑；
規則檔寫的 `STATE.md` 這類檔名，在 docs/ 底下找得到就不算斷掉）。

另外有兩項只警告、不擋 commit：
  a. 新增了工具腳本（tools/ 或 scripts/ 底下、根目錄），STATE.md 與 README.md 都沒提到它：下次不會知道有這個工具
  b. 專案文件（STATE.md、DECISIONS.md、QUESTIONS.md、ROADMAP、
docs/procedures 等）裡用反引號寫的檔案路徑不存在。反引號裡的字串可能是分支名、URL 路徑或
尚未建立的規劃路徑，誤報率高，不適合擋 commit。以 / 開頭的絕對路徑不檢查。
腳本自己出錯（git 失敗等）也以 1 結束並說明原因：不能靜默放行，也不吞錯。
"""
import os
import re
import subprocess
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import collab_adapters as adapters  # noqa: E402

MD_MAX = 32 * 1024
STATE_MAX = 6 * 1024

REF_CHECKED = re.compile(
    r"^(AGENTS\.md|(docs/)?(STATE|DECISIONS|QUESTIONS|ROADMAP)\.md|(docs/)?ROADMAP/[^/]+\.md"
    r"|docs/(?:procedures|agents)/[^/]+\.md|docs/(plans/README|testing|cold-review|project-rules|spec)\.md)$"
)
PROJECT_DOCS = ("STATE.md", "DECISIONS.md", "QUESTIONS.md", "ROADMAP.md", "ROADMAP", "DESIGN.md", "DESIGN.proposed.md")
REF_ALLOW = re.compile(
    r"^(docs/troubleshooting\.md|docs/environment\.md|docs/spec\.proposed\.md|DESIGN(\.proposed)?\.md|docs/specs/.*|docs/plans/.+|\.github/.*|archive/)$"
)
ENTRY_FILES = tuple(f for name in adapters.names() for f in adapters.load(name).entry_files)
TOOL = re.compile(r"^(?:(?:tools|scripts)/(?!hooks/|gen/)(?:[^/]+/)*)?[^/]+\.(?:py|js|mjs|ts|sh|ps1)$")
TEST_NAME = re.compile(r"(?:^|/)(?:test_|conftest|__init__)|[._-]test\.|\.config\.|^setup\.py$")
BACKTICK = re.compile(r"`([^` <>]+)`")
GENERATED = re.compile(
    r"<!--[ \t]*generated:[ \t]*([\w-]+)[ \t]*-->[ \t]*\r?\n(.*?)<!--[ \t]*/generated:[ \t]*\1[ \t]*-->", re.S
)
GENERATOR_TIMEOUT = 60


class CheckError(Exception):
    pass


def git(args, text=True):
    # git 輸出一律是 UTF-8；不指定的話 Windows 會用 ANSI 碼頁（如 cp950）解碼，中文路徑就崩
    enc = "utf-8" if text else None
    done = subprocess.run(["git"] + args, capture_output=True, text=text,
                          encoding=enc, errors="replace" if text else None)
    if done.returncode != 0:
        err = done.stderr if text else done.stderr.decode("utf-8", "replace")
        raise CheckError("git %s 失敗：%s" % (" ".join(args), err.strip()))
    return done.stdout


def staged_files():
    out = git(["diff", "--cached", "--name-only", "--diff-filter=ACMR", "-z"], text=False)
    return [p for p in out.decode("utf-8", "replace").split("\0") if p]


def staged_blob(path):
    """index 裡（要提交的）版本；git 失敗就丟 CheckError，不把空內容當成通過。"""
    return git(["show", ":" + path], text=False)


def generated_blocks(text):
    """回傳 [(名稱, 區塊內容)]；內容的換行統一成 LF。"""
    return [(name, body.replace("\r\n", "\n")) for name, body in GENERATED.findall(text)]


def run_generator(script):
    """跑產生腳本，回傳 stdout（換行統一成 LF）；失敗或逾時丟 CheckError。"""
    try:
        done = subprocess.run([sys.executable, script], capture_output=True, timeout=GENERATOR_TIMEOUT,
                              env=dict(os.environ, PYTHONUTF8="1"))
    except subprocess.TimeoutExpired:
        raise CheckError("%s 超過 %d 秒沒結束" % (script, GENERATOR_TIMEOUT))
    if done.returncode != 0:
        raise CheckError("%s 失敗：%s" % (script, done.stderr.decode("utf-8", "replace").strip()))
    return done.stdout.decode("utf-8", "replace").replace("\r\n", "\n")


def docs_layout():
    """.collab-kit-manifest 記 layout=docs 時回傳 True（在專案根目錄執行）。"""
    try:
        with open(".collab-kit-manifest", encoding="utf-8", errors="replace") as handle:
            return any(line.startswith("# option:") and "layout=docs" in line.split() for line in handle)
    except OSError:
        return False


def referenced_paths(text):
    refs = set()
    for token in BACKTICK.findall(text):
        if not ("/" in token or re.search(r"\.(md|json|jsonl|py)$", token)):
            continue
        if re.match(r"^(cd |-|git|npm|node|https?:)", token):
            continue
        if re.search(r"[*$…／]", token) or token.startswith("/"):
            continue
        token = re.sub(r"[#:].*$", "", token)
        if token and not REF_ALLOW.match(token):
            refs.add(token)
    return sorted(refs)


def run():
    root = git(["rev-parse", "--show-toplevel"]).strip()
    os.chdir(root)
    files = staged_files()
    tracked = set(git(["ls-files", "--cached", "-z"], text=False).decode("utf-8", "replace").split("\0"))
    problems, warnings = [], []
    in_docs = docs_layout()
    state_path = "docs/STATE.md" if in_docs else "STATE.md"

    for path in files:
        size = len(staged_blob(path))
        if path.lower().endswith(".md") and size > MD_MAX:
            problems.append("%s 有 %d 位元組，超過 32 KiB，請拆分" % (path, size))
        if path == state_path and size > STATE_MAX:
            problems.append("%s 有 %d 位元組，超過 6 KiB 上限，請刪去沿革與過時內容" % (path, size))

    for path in files:
        if not REF_CHECKED.match(path) and path not in ENTRY_FILES:
            continue
        text = staged_blob(path).decode("utf-8", "replace")
        for ref in referenced_paths(text):
            moved = in_docs and ref.split("/")[0] in PROJECT_DOCS and ("docs/" + ref in tracked or os.path.exists("docs/" + ref))
            if not (os.path.exists(ref) or ref in tracked or moved):
                warnings.append("%s 引用的 %s 不存在（只警告，不擋 commit）" % (path, ref))

    generators = {}
    for path in files:
        if not path.lower().endswith(".md"):
            continue
        for name, body in generated_blocks(staged_blob(path).decode("utf-8", "replace")):
            script = os.path.join("tools", "gen", name + ".py")
            if not os.path.isfile(script):
                warnings.append("%s 的產生區塊 %s 找不到 %s（只警告，不擋 commit）" % (path, name, script))
                continue
            try:
                if name not in generators:
                    generators[name] = run_generator(script)
            except CheckError as exc:
                problems.append("%s 的產生區塊 %s：%s" % (path, name, exc))
                continue
            if generators[name].strip() != body.strip():
                problems.append("%s 的產生區塊 %s 過期：跑 python %s --write 後重新 git add" % (path, name, script))

    # 各家工具自己的檢查（例如入口檔有沒有匯入規則檔），寫在 agent_<名稱>.py
    for name in adapters.names():
        problems += adapters.load(name).check_docs(files, tracked, state_path, lambda p: staged_blob(p).decode("utf-8", "replace"))

    state_text = "".join(staged_blob(p).decode("utf-8", "replace") for p in (state_path, "README.md") if p in tracked)
    if state_path in tracked:
        added = [p for p in git(["diff", "--cached", "--name-only", "--diff-filter=A", "-z"]).split("\0") if p]
        for path in added:
            if TOOL.match(path) and not TEST_NAME.search(path) and os.path.basename(path) not in state_text:
                warnings.append("新增的 %s 沒有寫進 %s〈檔案地圖〉。以後還會再用就補一列入口並一起提交；只用一次就不用（只警告，不擋 commit）" % (path, state_path))

    if warnings:
        sys.stderr.write("collab pre-commit 警告：\n")
        for item in warnings:
            sys.stderr.write("  - %s\n" % item)
    if problems:
        sys.stderr.write("collab pre-commit：%d 個問題（確定要略過時用 git commit --no-verify）\n" % len(problems))
        for item in problems:
            sys.stderr.write("  - %s\n" % item)
        return 1
    return 0


if __name__ == "__main__":
    try:
        sys.exit(run())
    except CheckError as exc:
        sys.stderr.write("collab pre-commit：檢查本身失敗，commit 被擋下：%s\n" % exc)
        sys.exit(1)
