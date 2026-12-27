# Claude Code

觸發：你正在用 Claude Code，而且要開代理、開 session、送審、選模型，或要看怎麼問 user、有哪些 hook。替其他模型排計畫時只看〈模型〉。
讀者：agent。由 kit 擁有，重裝時整份覆寫；本專案專屬的內容寫 `docs/project-rules.md`。

## 模型

| 階 | 任務級別 | 模型 |
|---|---|---|
| 高階（要先問 user） | M4、M3 | Fable、Opus |
| 中階（審查用；每則 user 訊息 3 個以內直接開） | M2 | Sonnet |
| 低階（測試與小事，直接開） | M1 | Haiku |

Haiku 5.5 單次請求的輸入超過 10 萬 token，單價變 5 倍：看的是一個代理當下的上下文，不是累計，也不是整批合計。派出前用它切工作，派出後讓它做完。

## 開代理

- 每次都明填 `model`：不填會沿用主對話的模型，hook 會退回。`effort` 照 `docs/procedures/model-selection.md` 填 `low`、`medium` 或 `high`
- workflow 照同一套標準看裡面用什麼模型、開幾個，不因為是 workflow 就要問；ultracode 開著也不算同意。每個 `agent()` 都直接寫上 `model`，Sonnet 不寫在迴圈、`map` 或 `pipeline` 裡，不然 hook 數不出幾個
- 內建審查指令可能用到 Opus 或開很多個，照上表先問
- 同意後照 hook 訊息登記：`--note <清單代碼> allow high|mid|fork|workflow <個數> 'user 的原話'`

## 開 session

- 子代理的結果只回到本對話。user 要能自己點進去看、接手的工作才開 session
- 有 `start_session`（桌面 app）就用它。提議時 `initiation` 填 `offer`（user 這則訊息點名的任務）或 `own_initiative`：會先跳卡片，user 點了才開
- `user_asked` 只在 user 明說要開時填。它、啟動舊提案、交接、傳訊給別的 session，hook 會跳權限提示
- 沒有開 session 的工具：把交辦內容寫給 user 自己開

## 問 user 與 hook

- 內建問答工具是 AskUserQuestion
- 裝 hook 時，`.claude/settings.json` 沒有 `attribution` 就補一份，關掉內建的提交與 PR 署名。雲端 session 一次開多個 repo 時不讀專案設定，也不跑專案的 hook，要自己照 `AGENTS.md` 不加署名、用 user 的身分提交
- `CLAUDE.md` 已匯入 `AGENTS.md` 與 `STATE.md`，不用重讀
- 需要同意的動作（推 main、force push、金鑰檔、改規則檔第 2 次）會跳出權限提示，user 按允許就由你執行
