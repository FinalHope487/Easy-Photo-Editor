# 程序：動過檔案之後、收尾與 push

觸發：本輪修改過檔案，進入任務收尾，或要 commit／push。只讀不寫的工作不套用。
讀者：agent。

先讀〈紀錄〉。要提交才讀〈commit〉，含程式碼先讀〈冷審查〉，要推送才讀〈push〉。user 要求不 commit 就不提交。只要求不 push 或推送受阻，仍提交驗證通過的改動。未驗證通過不得提交。

## 紀錄：條件成立才做

commit 前寫完，和這一輪的改動一起提交。冷審查之後才產生的紀錄，照〈commit〉再提交一次。

| 條件 | 動作 |
|---|---|
| 目標、契約、下一步或停損訊號變了 | 改 `STATE.md` |
| user 做了決定，或 agent 偏離既有規格、推翻已拍板的決定 | `DECISIONS.md` 加一行：日期、決定、user 原話、反悔代價 |
| 有項目做完或新發現 | `ROADMAP.md`：做完的刪掉；新發現先照 `AGENTS.md`〈選方案的偏好〉第 3 條判斷本輪修不修，本輪不修的才加上。找做完的項目：用這一輪改過的檔案路徑搜 `ROADMAP.md` 和 `ROADMAP/`，搬過的檔連舊路徑也搜 |
| 有新的待決問題，或 user 答了題 | 照 `docs/procedures/questions.md` |
| 碰到會重複出現的錯誤或環境坑 | 記到 `docs/troubleshooting.md`（不存在就建）。hook 收到的「先失敗後成功」候選不在這裡寫，另依 `docs/procedures/chores.md` 處理 |
| 任務跨多輪 | 寫交接摘要與目前進度 |
| 新做了以後還會再用的流程或工具 | `STATE.md`〈檔案地圖〉加一列指向它的入口，下次才找得到 |

沒有條件成立就不寫任何紀錄。不寫 devlog、不寫基線：`git log` 就是紀錄。
整理 `ROADMAP.md`、`QUESTIONS.md` 之類與任務無關的事不在這裡做，見 `docs/procedures/chores.md`。

## commit

- 中斷（user 按停、API 出錯、當機）後接著做：先用 `git status -sb` 查自己有沒有沒 commit 或沒 push 的改動。中斷時 `Stop` 收尾提醒不會跑
- 收尾前用 `git status` 找出自己改的全部檔案，包含用 shell 指令或腳本改的。`Stop` 收尾提醒（有裝 hook 時）看編輯工具改過、還沒 commit 的檔，另外列出開工後才變成未提交的檔（同樣內容只列一次，也可能是別的 session 改的）；沒被它擋下不代表收尾做完
- 本輪改動符合 `docs/procedures/verification.md` 的驗證條件後依下節時機 commit，無須等待 push 授權或 user 驗收。只 stage 屬於本輪的檔案與改動，提交前確認 index 沒有本輪外改動。驗證未通過的不 commit：留在工作目錄，寫進 `ROADMAP.md`〈待辦項目〉標 `[now]`。
- commit 一律遵循 Conventional Commits 格式，明確寫出改動範疇與動機。跑過測試就把指令與通過數寫進 commit message
- 多筆提交在 push 前（不推則收尾前）一次用 `git log --stat <批次開始前的提交>..HEAD` 核對每筆內容與訊息，無基準時看完整批次。發現混入他人改動就停下核對。git 指令之間用 `&&` 串接，前一步失敗就停
- 一個 commit 對應一個可單獨回退的決定或一批元件

## 冷審查（只在這一批有程式碼改動時）

先確認審查工具能看到什麼，照 `docs/cold-review.md` 審完整批次，涵蓋本輪已提交及尚未提交的全部程式碼改動。

- 只能看工作區時，驗證後先審整批再拆 commit。修後重審也在提交前做，避免已提交內容消失。達審查次數上限仍有阻擋時停止送審，保留已驗證的本機提交，禁止 push，回報阻擋原因並請 user 決定。
- 能看提交歷史時，先提交已驗證的部分，push 前合審所有已提交和未提交的程式碼。
- 已有提交看不到時，換用獲准且能看完整 diff 的方式或依備援程序。不可只審最後一筆或空工作區。核對推送內容與審查範圍一致。

審查確認的缺陷依 `docs/procedures/verification.md` 修復、重新驗證，再依〈commit〉及本程序開頭的條件決定是否 commit。只動文件或測試的批次不審。

## push

推到目前分支：`git push origin <目前分支>`。推 `main` / `master` 或預設分支前，先看 `docs/project-rules.md` 有沒有明寫放行、`python3 tools/hooks/grants.py` 列的長期授權有沒有涵蓋，或 user 這一輪有沒有叫你推到該分支；都沒有才問 user。`git remote -v` 是空的就不必問。force push 屬〈必須先問 user〉，未經同意不執行。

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
  - **純文件（T0）**：附適用的文件檢查結果。
  - **影響行為的改動**：照 `docs/procedures/verification.md` 選擇驗證範圍。UI、手感或 PoC 若適用免寫自動化測試，仍要附受影響行為的操作結果或執行輸出。
- `git remote -v` 是空的：不得自行設 remote，把「設 remote 後 push」寫進回報
- 有 remote 但沒有 `origin`，或目的 remote／分支不明確時，不自行新增、替換或猜測推送目的地。保留本地 commit 並回報。
