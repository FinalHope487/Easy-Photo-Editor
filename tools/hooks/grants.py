#!/usr/bin/env python3
"""user 的長期授權：一個檔案，所有專案與所有 agent 共用，存在 ~/.collab-kit/grants.json。

    grants.py                                    列出全部，附編號
    grants.py add allow <動作> <範圍> '原話'     之後直接做，不用再問
    grants.py add ask <動作> <範圍> '原話'       例外：這個範圍照樣要問
    grants.py remove <編號>                      撤銷

範圍寫成「主機/帳號/專案」，專案可用 *，例如 'github.com/某帳號/*'；帳號一定要寫明，不能授權到所有人的 repo。
同一件事有 allow 也有 ask 時，以 ask 為準。
只有 ACTIONS 裡的動作能長期授權。刪資料、花錢、對外發訊息、force push、碰金鑰不在裡面，永遠逐次問。
檔案壞掉或讀不到時當作沒有授權。這是護欄，不是安全邊界：原話是不是真的，這裡查不出來。
"""
import contextlib
import fnmatch
import json
import os
import re
import sys
import tempfile
import time

ACTIONS = {
    "push-main": "推送到 main／master／預設分支（測試通過、沒有金鑰）",
    "merge-main": "把完成的分支併進 main（測試通過、沒有衝突、不涉及功能取捨）",
    "private-repo": "替只在本機的專案建 private repo 並推送備份（先掃過金鑰與個資）",
    "kit-upgrade": "測試與審查通過後推送 kit、升級各專案並推送（user 改過的檔不覆蓋）",
}


def store():
    return os.path.join(os.environ.get("COLLAB_KIT_HOME") or os.path.join(os.path.expanduser("~"), ".collab-kit"), "grants.json")


def clean_scope(text):
    """網址或 主機/帳號/專案 都收，存成同一種寫法；看不懂就回傳空字串，不要收下永遠比不中的範圍。"""
    scope = re.sub(r"(?:\.git)?/*$", "", re.sub(r"^[a-z][a-z0-9+.-]*://(?:[^/@]*@)?", "", text.strip().lower()))
    return scope if re.fullmatch(r"[a-z0-9.-]+\.[a-z0-9-]+(?:/[a-z0-9._~-]+)+/[a-z0-9._~*-]+", scope) else ""


def load():
    """讀不懂就丟 ValueError；沒有檔案是空清單。"""
    try:
        with open(store(), encoding="utf-8-sig") as handle:  # 記事本存檔會帶 BOM
            found = json.load(handle)
    except FileNotFoundError:
        return []
    except RecursionError:
        found = None
    if not isinstance(found, list) or not all(
            isinstance(g, dict) and all(isinstance(g.get(k), str) for k in ("decision", "action", "scope"))
            and g["decision"] in ("allow", "ask") and g["action"] in ACTIONS and clean_scope(g["scope"]) == g["scope"] for g in found):
        raise ValueError("%s 的內容看不懂" % store())
    return found


def save(grants):
    folder = os.path.dirname(store())
    os.makedirs(folder, exist_ok=True)
    handle, temp = tempfile.mkstemp(dir=folder, suffix=".tmp")
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as out:
            json.dump(grants, out, ensure_ascii=False, indent=2)
            out.write("\n")
        os.replace(temp, store())
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(temp)
        raise


def repo_name(url):
    """https://user@github.com/A/B.git、git@github.com:A/B.git、ssh://git@github.com/A/B 都變成 github.com/a/b。
    看不出主機的（本機路徑）或有會讓人認錯主機的字元時回傳空字串，不符合任何範圍。"""
    url = url.strip()
    if re.search(r"[%\\?#\s]", url) or url.lower().startswith("file:"):
        return ""
    match = re.fullmatch(r"(?:[a-z][a-z0-9+.-]*://)(?:[^/@]*@)?([^/:@]+)(?::\d+)?/(.+?)", url, re.I) \
        or re.fullmatch(r"(?:[^/@:]+@)([^/:@]+):(?!/)(.+?)", url)
    if not match:
        return ""
    path = re.sub(r"(?:\.git)?/*$", "", match.group(2))
    parts = path.split("/")
    if not all(parts) or any(p in (".", "..") for p in parts):
        return ""
    return ("%s/%s" % (match.group(1), path)).lower()


def decide(action, urls):
    """回傳 "allow"、"ask"，或 None（沒有相關授權，照各專案原本的規定）。一次推到好幾個地方時，全部有授權才算。"""
    listed, found = load(), set()
    for name in map(repo_name, urls):
        hit = {g["decision"] for g in listed if name and g["action"] == action and fnmatch.fnmatchcase(name, g["scope"])}
        found.add("ask" if "ask" in hit else "allow" if hit else None)
    return "ask" if "ask" in found else "allow" if found == {"allow"} else None


def lines():
    return ["%d. %s｜%s｜%s" % (n, "直接做" if g["decision"] == "allow" else "照樣要問", ACTIONS[g["action"]], g["scope"])
            for n, g in enumerate(load(), 1)]


def session_text():
    listed = lines()
    if not listed:
        return ""
    return ("user 的長期授權（所有專案共用；範圍內的直接做，不必再問，括號裡的條件要先達成）：\n%s\n"
            "user 要增加或撤銷時用 python3 tools/hooks/grants.py，不自己加。" % "\n".join(listed))


def main(argv):
    if not argv or argv == ["list"]:
        print("\n".join(lines()) or "目前沒有長期授權。")
        print("檔案：%s" % store())
        return 0
    if argv[0] == "add" and len(argv) == 5 and argv[1] in ("allow", "ask") and argv[2] in ACTIONS and argv[4].strip():
        scope = clean_scope(argv[3])
        if not scope:
            sys.stderr.write("範圍要寫成「主機/帳號/專案」，專案可用 *，例如 github.com/你的帳號/*\n")
            return 2
        new = {"action": argv[2], "scope": scope, "decision": argv[1],
               "said": " ".join(argv[4].split())[:300], "at": time.strftime("%Y-%m-%d")}
        same = ("action", "scope", "decision")
        save([g for g in load() if [g[k] for k in same] != [new[k] for k in same]] + [new])
        return main([])
    if argv[0] == "remove" and len(argv) == 2 and argv[1].isdigit() and 1 <= int(argv[1]) <= len(load()):
        left = load()
        left.pop(int(argv[1]) - 1)
        save(left)
        return main([])
    sys.stderr.write("用法：grants.py [list] ｜ add allow|ask <動作> <範圍> '原話' ｜ remove <編號>\n動作：\n"
                     + "".join("  %s  %s\n" % item for item in ACTIONS.items()))
    return 2


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    try:
        sys.exit(main(sys.argv[1:]))
    except (OSError, ValueError) as exc:
        sys.stderr.write("grants：%s\n" % exc)
        sys.exit(1)
