# 沒有專屬檔的工具

觸發：`docs/agents/` 沒有你這個工具的檔，或專屬檔說 hook 沒生效。
讀者：agent。由 kit 擁有，重裝時整份覆寫。

你的工具沒有 hook 幫你帶出提醒，所以開工和收尾各自己跑一個指令。在專案根目錄執行，`python3` 不能用就改 `python`。專案沒有 `tools/hooks/collab_hook.py` 時，跳過這兩個指令，照 `AGENTS.md` 自己核對。

1. 開工：`python3 tools/hooks/collab_hook.py --start`。照印出的內容先問未答題，記下它給的開工代碼
2. 每收到 user 一則訊息：把要記的要求、待做、等候用開工時印出的 `--note` 指令記下
3. 回報前：`python3 tools/hooks/collab_hook.py --finish <開工代碼>`。處理完它列出的事再回報；處理不了的寫進回報

## 模型

分不出你的模型算哪一階時，把主對話的模型當高階。開代理前能選模型就明填；不能選，子代理就和主對話同階，照 `AGENTS.md`〈用最省的做法〉決定要不要先問 user。

## 哪些有東西擋、哪些靠你自己守

- git 會擋：推 `main`／`master`／預設分支、force push、刪除遠端的這些分支、提交金鑰。user 這一輪已經同意時，附上原話再執行一次：`COLLAB_USER_OK='user 的原話' git push ...`（PowerShell 先 `$env:COLLAB_USER_OK='…'`）。沒有原話就不要填，改用文字問 user
- 沒有東西擋，照 `AGENTS.md` 自己守：讀取金鑰檔、改規則檔與契約檔、開代理、跑全套測試
- 沒有內建問答工具時，把問題寫在回報裡問 user
