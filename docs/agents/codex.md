# Codex

觸發：你正在用 Codex，而且要開代理、送審、選模型，或要看怎麼問 user、有哪些 hook。替其他模型排計畫時只看〈模型〉。
讀者：agent。由 kit 擁有，重裝時整份覆寫；本專案專屬的內容寫 `docs/project-rules.md`。

## 模型

| 階 | 任務級別 | 模型 |
|---|---|---|
| 高階（要先問 user） | M4 | Astra |
| 中階（審查用；每則 user 訊息 3 個以內直接開） | M3、M2 | Sol |
| 低階（測試與小事，直接開） | M1 | Luna |

Luna 沒有大輸入加價的門檻，照一般額度限制。

## 開代理

- `spawn_agent` 每次都明填 `model`：不填會沿用主對話的模型
- 同意後照 hook 訊息登記：`--note <清單代碼> allow high|mid <個數> 'user 的原話'`
- hook 會不會收到 `spawn_agent` 還沒實測；沒有被擋不代表不用問，照上表自己守

## 問 user 與 hook

- hook 不能跳出同意視窗：要同意的動作一律先擋下。用內建問答工具問，沒有就寫在回報
- 改規則檔、契約檔：user 同意後再改一次，第 3 次放行。推 main：user 這一輪已經叫你推，就照 hook 訊息登記原話再推；沒有就由 user 自己推
- hook 要先在 `/hooks` 核准才會跑；hook 或腳本改過要重新核准
