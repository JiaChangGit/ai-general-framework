# App 與網頁：要讀的與要用的

做 App 或網頁時才讀。2026-12-05 整理。

- 版面與去 AI 味：照內容設計，交出去前跑 `agf natural page`，它列出常見的 AI 樣子和對比太低這類錯誤（原本的 design-ui skill 2026-12-23 退役，量測裡沒有比不裝好）。背後的 impeccable（Apache-2.0）預設開遙測，還會每天檢查更新，所以只在斷網的容器裡跑。
- 上架 App 前的合規：資料庫的 app-store-compliance（117 種被拒的模式，授權有營收門檻），見[agent skills](../../docs/ecosystem/categories/agent-skills.md)。
- 文字：英文介面文字可以用 Vale（MIT）檢查用語，規則檔由框架自帶，不用 `vale sync` 下載。
- 有使用者資料的功能：資料分級與送給外部模型的規則見[交付邊界](../../docs/delivery.md)。

實際做過一個 App 或網頁任務之後，再依經驗紀錄決定要不要加 skill。
