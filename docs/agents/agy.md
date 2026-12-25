# Antigravity（agy）

觸發：你正在用 Antigravity（agy），而且要開代理、送審、選模型，或要看怎麼問 user、有哪些 hook。替其他模型排計畫時只看〈模型〉。
讀者：agent。由 kit 擁有，重裝時整份覆寫；本專案專屬的內容寫 `docs/project-rules.md`。

## 模型

| 階 | 任務級別 | 模型 |
|---|---|---|
| 高階（要先問 user） | M4、M3 | Gemini 4 Carbon、Gemini 4 Neon |
| 中階（審查用；每則 user 訊息 3 個以內直接開） | M2 | Gemini 4 Hydrogen |
| 低階（測試與小事，直接開） | M1 | Gemini 3.5 Flash-Lite（批次擷取、分類） |

只有 Neon 可用時，它可以承接 M4、M2 或 M1。各模型的用途：https://aistudio.google.com/docs/choosing-a-model

## 開代理

- `invoke_subagent` 不能指定模型，子代理沿用主對話的模型，所以用哪一階看你現在的模型：Carbon 或 Neon 要先問 user
- 同意後照 hook 訊息登記：`--note <清單代碼> allow high|mid <個數> 'user 的原話'`

## 問 user 與 hook

- 內建問答工具是 `ask_question`。hook 讀不到它的回答，要登記同意時引用 user 在對話裡打的話
- hook 設定在 `.agents/hooks.json`，照官方規格寫成，還沒在 agy 上實測。沒有收到 session 清單，或 `--health` 顯示未觸發，就是沒生效：改照 `docs/agents/generic.md` 做
- `.agents/hooks.json` 的啟動指令依安裝時的作業系統決定（Windows 用 `python`，其他用 `python3`）；換到另一種系統要重跑安裝
