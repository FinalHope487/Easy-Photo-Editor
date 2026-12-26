#!/usr/bin/env python3
"""collab-kit-init 的 git 保護，與哪個 agent 無關。由 git 的 pre-push、pre-commit 呼叫。

    git_guard.py push <remote> <url>   從 stdin 讀 git 給的「本地 ref、本地 commit、遠端 ref、遠端 commit」
    git_guard.py commit                檢查這次暫存的內容

擋：推到 main／master／預設分支（清單記 allow-push-main=1，或 grants.py 的長期授權放行時不擋）、force push、刪除遠端的這些分支、提交金鑰檔或金鑰內容。
放行的方式，依序看：
  1. 有 hook 的 agent 已經問過 user：collab_hook.py 會在 git 目錄留一次性記號，用掉就刪
  2. 環境變數 COLLAB_USER_OK 有 user 的原話：放行並記在 git 目錄的 collab-user-ok.log
  3. 人在終端機：問一次，按 y 才繼續。agent 執行時沒有終端機，直接擋下
確定要略過整個檢查時，由 user 自己加 --no-verify。這是護欄，不是安全邊界：原話是不是真的，這裡查不出來。
"""
import os
import re
import sys
import time

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import collab_adapters as adapters  # noqa: E402
import collab_hook as core  # noqa: E402

ZERO = re.compile(r"^0+$")
PASS_MAX = 3600  # 秒
BINARY_MAX = 1024 * 1024  # git 當成二進位的檔（例如 UTF-16 文字）超過這個大小就不掃
OK_LOG = "collab-user-ok.log"
# 只列格式明確、幾乎不會誤認的
KEYS = re.compile(
    r"-----BEGIN (?:[A-Z]+ )?PRIVATE KEY-----|\bsk-[A-Za-z0-9_-]{32,}|\bAKIA[0-9A-Z]{16}\b|\bgh[pousr]_[A-Za-z0-9]{36,}"
    r"|\bgithub_pat_[A-Za-z0-9_]{50,}|\bAIza[0-9A-Za-z_-]{35}|\bxox[abprs]-[0-9A-Za-z-]{20,}"
)


def pushes(root, lines, url=""):
    """逐條看要推什麼，回傳需要 user 同意的 [(種類, 原因)]。種類和 collab_hook.py 的 PUSH_KINDS 相同。"""
    allow_main = core.may_push_main([url], core.manifest_option(root, "allow-push-main") == "1")
    protected, reasons = core.protected_branches(root), []
    for line in lines:
        if not line.strip():
            continue
        fields = line.rsplit(None, 3)  # 本地 ref 可能含空格（HEAD@{1 day ago}）
        if len(fields) != 4:
            reasons.append(("unknown", "看不懂 git 給的這一行：%s" % line.strip()[:120]))
            continue
        local, target, remote = fields[1], fields[2], fields[3]
        branch = target[len("refs/heads/"):] if target.startswith("refs/heads/") else None
        main = branch in protected
        if ZERO.match(local):
            if main:
                reasons.append(("delete", "刪除遠端的 %s" % branch))
        elif not ZERO.match(remote) and target.startswith("refs/") and core.git(["merge-base", "--is-ancestor", remote, local], root) is None:
            reasons.append(("force", "force push %s：遠端有 %s 不在你要推的內容裡，推上去會蓋掉" % (branch or target, remote[:7])))
        elif main and not allow_main:
            reasons.append(("main", "推到 %s" % branch))
    return reasons


def secrets(root):
    found = ["新增金鑰或憑證類檔案 %s" % p for p in core.git_out(
        ["diff", "--cached", "--name-only", "--diff-filter=A", "--no-renames", "-z"], root).split("\0") if p and core.is_secret_name(p)]
    path = None
    for line in core.git_out(["diff", "--cached", "--no-color", "--no-ext-diff", "-U0"], root).splitlines():
        if line.startswith("+++ "):
            path = line[6:]
        elif line.startswith("+") and KEYS.search(line):
            found.append("%s 的內容看起來是金鑰" % path)  # 不印內容
    for row in core.git_out(["diff", "--cached", "--numstat", "--diff-filter=d", "--no-renames", "-z"], root).split("\0"):
        if row.startswith("-\t-\t"):  # git 當成二進位，上面看不到內容
            path = row[4:]
            if int(core.git_out(["cat-file", "-s", ":" + path], root)) <= BINARY_MAX and KEYS.search(
                    core.git_out(["cat-file", "blob", ":" + path], root).replace("\0", "")):
                found.append("%s 的內容看起來是金鑰" % path)
    return list(dict.fromkeys(found))


def passed(root, kinds):
    """有 hook 的 agent 問過的是同一種推送才算數：推 main 的同意不能拿來 force push。"""
    path = core.git_dir_path(root, core.PUSH_PASS_STORE)
    if not os.path.isfile(path):
        return False
    fresh = time.time() - os.path.getmtime(path) < PASS_MAX
    with open(path, encoding="utf-8") as handle:
        kind = handle.read().strip()
    os.unlink(path)
    return fresh and kinds == {kind}


def at_terminal():
    """人在終端機操作才回 True。agent 的指令輸出是接走的；有的 agent 會假裝有終端機，再看它設的環境變數。"""
    marks = [name for agent in adapters.names() for name in adapters.load(agent).env]
    if not sys.stderr.isatty() or any(os.environ.get(name) for name in marks):
        return False
    if os.name != "nt":
        return True
    import ctypes  # Windows 把 NUL 也當成終端機，要真的是主控台才問，不然會一直等
    import msvcrt
    mode = ctypes.c_ulong()
    return bool(ctypes.windll.kernel32.GetConsoleMode(ctypes.c_void_p(msvcrt.get_osfhandle(sys.stderr.fileno())), ctypes.byref(mode)))


def approved(root, what, reasons):
    said = " ".join(os.environ.get("COLLAB_USER_OK", "").split())
    if said:
        with open(core.git_dir_path(root, OK_LOG), "a", encoding="utf-8") as handle:
            handle.write("%s %s：%s｜原話：%s\n" % (time.strftime("%Y-%m-%d %H:%M"), what, "；".join(reasons), said[:300]))
        return True
    if not at_terminal():
        return False
    try:
        with open("CONIN$" if os.name == "nt" else "/dev/tty", encoding="utf-8", errors="replace") as terminal:
            sys.stderr.write("確定要繼續嗎？[y/N] ")
            sys.stderr.flush()
            return terminal.readline().strip().lower() in ("y", "yes")
    except OSError:
        return False


def main(argv):
    root = core.git(["rev-parse", "--show-toplevel"], os.getcwd())
    if root is None or argv[:1] not in (["push"], ["commit"]):
        return core.fail("用法：git_guard.py push|commit（在 git 專案裡）")
    pushing = argv[0] == "push"
    if pushing:  # git 給的是 UTF-8，不能用系統碼頁讀
        needed = pushes(root, sys.stdin.buffer.read().decode("utf-8", "replace").splitlines(), (argv[2:3] or [""])[0])
        kinds, reasons = {kind for kind, _ in needed}, [text for _, text in needed]
    else:
        kinds, reasons = set(), secrets(root)
    if not reasons:
        return 0
    what = "推送" if pushing else "提交"
    sys.stderr.write("collab：這次%s要 user 同意：\n" % what + "".join("  - %s\n" % r for r in reasons))
    if pushing and passed(root, kinds) or approved(root, what, reasons):
        return 0
    sys.stderr.write("已擋下。agent：user 這一輪已經同意，就附上原話再執行一次（COLLAB_USER_OK='user 的原話'）；還沒同意就先問 user，不要自己加 --no-verify。\n")
    return 1


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main(sys.argv[1:]))
