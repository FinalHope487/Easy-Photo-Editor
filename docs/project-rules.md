<!--
本專案專屬規則：規則檔的通用規則在本專案代入的值。
放：專案目錄、各層驗證指令、真依賴與替身、開發服務埠、專案專屬工具的執行方式、外部審查／委派工具與授權（選填：核准的工具、操作與上限、push `main` / `master` 是否放行）。
不放：通用規則（寫規則檔）、測試數字（寫 commit message）、決策（寫 DECISIONS.md）、公開契約與驗收（寫 docs/spec.md）、專案現況（寫 STATE.md）。
授權類內容（push `main` / `master` 放行、外部工具、額度上限）只在 user 明示後寫入，agent 不自行偵測或從舊檔搬入。
與規則檔衝突時以規則檔為準，並修正這份。
-->

## 驗證指令

- 內層：不適用。沒有獨立的單元測試層：`js/` 的邏輯直接操作 DOM 與 canvas。
- 使用者層：`npm test`（進入點 `tests/run.js`）。啟動真 Electron 視窗載入 `index.html`，用 CDP Input domain 發真 touch／mouse／key 事件，斷言真 DOM 與 canvas 狀態；不 stub DOM、不直接呼叫內部函式。viewport：desktop 1280×800、tablet 820×1100、mobile 390×844。單跑一組：`npm test -- <關鍵字>`。
- WebKit：`npm run test:webkit`，已併入 `npm test`。使用者也用 iPhone／iPad 的 Safari 開網站版。只驗版面、堆疊、命中測試與單點觸控；多段觸控拖曳只有 Electron 那層驗得到。
- 真依賴與替身：不適用。純前端，沒有後端、資料庫或外部 API。
