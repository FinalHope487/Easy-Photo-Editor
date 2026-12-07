# 程序：動過檔案之後、收尾與 push

觸發：本輪修改過檔案，進入任務收尾，或要 commit／push。只讀不寫的工作不套用。
讀者：agent。

完成改動後先驗證。user 明確要求不 commit 時不 commit；否則符合驗證條件就 commit。push 獨立依下方冷審查與推送條件判斷；user 明確要求不 push 時不 push。只要求不 push 不影響符合條件的本地 commit；push 受阻也不影響符合條件的本地 commit。各節照順序做。

## 紀錄：條件成立才做

commit 前寫完，和這一輪的改動一起提交。冷審查之後才產生的紀錄，照〈commit〉再提交一次。

| 條件 | 動作 |
|---|---|
| 目標、契約、下一步或停損訊號變了 | 改 `STATE.md` |
| user 做了決定，或 agent 偏離既有規格、推翻已拍板的決定 | `DECISIONS.md` 加一行：日期、決定、user 原話、反悔代價 |
| 有項目做完或新發現 | `ROADMAP.md`：做完的刪掉；新發現先照 `AGENTS.md`〈選方案的偏好〉第 3 條判斷本輪修不修，本輪不修的才加上。找做完的項目：用這一輪改過的檔案路徑搜 `ROADMAP.md` 和 `ROADMAP/`，搬過的檔連舊路徑也搜 |
| 有新的待決問題，或 user 答了題 | 照 `docs/procedures/questions.md` |
| 碰到會重複出現的錯誤或環境坑 | 記到 `docs/troubleshooting.md`（不存在就建）。hook 收到的「先失敗後成功」候選不在這裡寫，等冷審查一起判斷 |
| 任務跨多輪 | 寫交接摘要與目前進度 |

沒有條件成立就不寫任何紀錄。不寫 devlog、不寫基線：`git log` 就是紀錄。
整理 `ROADMAP.md`、`QUESTIONS.md` 之類與任務無關的事不在這裡做，見 `docs/procedures/chores.md`。

## commit

- 中斷（user 按停、API 出錯、當機）後接著做：先用 `git status -sb` 查自己有沒有沒 commit 或沒 push 的改動。中斷時 `Stop` 收尾提醒不會跑
- 收尾前用 `git status` 找出自己改的全部檔案，包含用 shell 指令或腳本改的。`Stop` 收尾提醒（有裝 hook 時）看編輯工具改過、還沒 commit 的檔，另外列出開工後才變成未提交的檔（同樣內容只列一次，也可能是別的 session 改的）；沒被它擋下不代表收尾做完
- 本輪改動符合 `docs/procedures/verification.md` 的驗證條件後立即 commit，不等待冷審查、push 授權或 user 驗收。只 stage 屬於本輪的檔案與改動，提交前確認 index 沒有本輪外改動。驗證未通過的不 commit：留在工作目錄，寫進 `ROADMAP.md`〈待辦項目〉標 `[now]`。
- commit 一律遵循 Conventional Commits 格式，明確寫出改動範疇與動機。跑過測試就把指令與通過數寫進 commit message
- 一輪拆成多個 commit 時，每個 commit 後看 `git log --stat -1`，確認內容與 message 相符再做下一個；push 前全部確認完。git 指令之間用 `&&` 串接，前一步失敗就停
- 一個 commit 對應一個可單獨回退的決定或一批元件

## 冷審查（只在這一批有程式碼改動時）

一批任務的程式碼改動全部做完後、push 前，對整批 diff 執行冷審查，照 `docs/cold-review.md`。

已驗證的 commit 不必等待冷審查。審查範圍須涵蓋本輪已提交及尚未提交的全部程式碼改動，不得只看最後一個 commit 或工作目錄 diff。

審查確認的缺陷依 `docs/procedures/verification.md` 修復、重新驗證，再依〈commit〉及本程序開頭的條件決定是否 commit。只動文件或測試的批次不審。

## push

推到目前分支：`git push origin <目前分支>`。推 `main` / `master` 或預設分支前，先看 `docs/project-rules.md` 有沒有明寫放行；沒有就先問 user。force push 屬〈必須先問 user〉，未經同意不執行。

符合下列條件時主動 push，不另行詢問是否執行：

- 本輪應提交的改動已全部 commit。
- 必要驗證已通過，證據對應最終提交的原始碼狀態。
- 已完成必要的冷審查，沒有尚未處理的阻擋意見。
- 即將推送的所有程式碼 commit 均須有對應冷審查證據；先前未審查的 commit 納入本次審查。
- 確認所有即將推送的 commit 均在本次授權範圍內。
- 目的 remote 與分支明確，且符合既有推送授權。

額外審查的選擇性詢問、建議項及其他不影響推送的待決事項，不阻擋 push。

推之前：

- 推之前 `git status -sb` 只有自己的改動，確認沒有他人未提交的半成品或衝突，也看一眼領先幾個 commit
- 只推綠的：
  - **應測範圍**：push 前最多只允許跑跟改動有關的測試，無關的不跑（改到核心公共模組跑改動相關全套但不盲目跑全體測試，若必須跑任意全套測試需要寫明理由）
  - **免寫自動化測試範圍（UI、手感、POC）或純動文件**：確認無破壞既有測試，附本機執行狀態／log 即放行
- `git remote -v` 是空的：不得自行設 remote，把「設 remote 後 push」寫進回報第 4 項〈未做的部分〉
- 有 remote 但沒有 `origin`，或目的 remote／分支不明確時，不自行新增、替換或猜測推送目的地。保留本地 commit 並回報。
