# 網頁、App 與部署

做網站、網頁、App、伺服器，或設定自動測試與部署時讀。範本都在框架根目錄（位置寫在 `.agf/managed/agf-cli.md`）。

## 畫面

- 照內容設計，不套常見的 AI 樣子。交出去前跑 `agf make natural page`，它列出常見的 AI 樣子，和對比太低、字疊在一起這類錯誤；第一次要先建好容器：在框架根目錄執行 `docker build -t agf-impeccable:4.13.16 templates/natural`。
- 真的用瀏覽器走一次，手機寬度也看。整個網站組好以後，`agf make page site 資料夾` 用 lychee 走過每一個連結，列出斷掉的、錨點不見的、沒有別頁連到的；上線後改給網址再走一次（照網站的 `sitemap.xml`）。
- 英文介面文字可以用 Vale（MIT）檢查用語，規則檔在 `templates/vale/`，不用 `vale sync` 下載。

| 遇到的問題 | 可選的方法與工具 | 要保留的判斷 |
|---|---|---|
| APP 看起來正常但使用流程走不完 | 真實瀏覽器流程；專案已有 Playwright 時可搭配 axe 做部分無障礙檢查 | 先到達 dialog、錯誤等相關狀態；鍵盤、焦點與人工檢查仍需要，不能以掃描通過宣稱全面合規 |
| 獨立開發的服務常在介面交接時失敗 | 既有消費端／提供端測試；需要持續跨版本協作時再評估 Pact | 契約測試不代替完整業務流程、資料副作用與效能驗證 |

## 資料與後端

- 有使用者資料的功能：資料分級，和能不能送給外部模型，見 delivery 指引的「資料分級」。
- 慢的 SQL、資料庫變更：選配的 `review-sql`，用 `agf install update --target 專案 --skill review-sql --apply` 加裝。
- 情緒支持、陪伴、教練或生活建議的聊天機器人：先讀 [support-chatbot.md](support-chatbot.md)。
- 上架 App 前的合規：研究資料庫的 app-store-compliance（117 種被拒的模式；授權有營收門檻），在框架根目錄執行 `python -m agf.ecosystem find app-store`。

## 自動測試與部署

- GitHub Actions 的起點是 `templates/github-actions.yml`，GitLab 是 `templates/gitlab-ci.yml`，容器是 `templates/Dockerfile`。設定用 zizmor 掃描（`agf safe scan` 已經內建），語法用 actionlint。Action 用 commit SHA 固定版本，升版用 pinact（MIT）：`pinact run --update` 會用 GitHub API 查版本，需要你自己設定的 `GITHUB_TOKEN`。
- commit 前的檢查：`agf check` 可以由 pre-commit（MIT）呼叫，範本是 `agf install template pre-commit`。
- 部署和正式環境的操作一律先問使用者。要加新的第三方，先裝 `adopt-open-source`。
