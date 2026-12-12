# DevOps 與 CI/CD：要讀的與要用的

做 CI/CD、部署、容器時才讀。2026-12-05 整理。

- GitHub Actions：用 zizmor 掃描設定（框架的 `agf gate scan` 已經內建），用 actionlint 檢查語法。Action 用 commit SHA 固定版本，升版時用 pinact（MIT）更新：在專案裡執行 `pinact run --update`，它會用 GitHub API 查版本，需要 `GITHUB_TOKEN`（由你自己設定，不經過模型）。要在本機預演 workflow 時用 act（MIT），它需要 Docker，映像檔也很大。
- commit 前的檢查：框架的 `agf check` 可以由 pre-commit（MIT）呼叫，設定範本是 `agf integration template pre-commit`。
- 部署與正式環境的操作，一律先問使用者（見[交付邊界](../../docs/delivery.md)的核准清單）。
- 用到的第三方都照[資安流程](../../docs/security-process.md)檢查並登記授權。

實際做過一個 DevOps 任務之後，再依經驗紀錄決定要不要加 skill。
