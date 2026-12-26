# 用別人的東西以前：對照 OpenSSF 的 36 項

流程本身在[資安流程](../../docs/details/security-process.md)。這裡記的是 OpenSSF [Concise Guide for Evaluating Open Source Software](https://best.openssf.org/Concise-Guide-for-Evaluating-Open-Source-Software)（2025-04-23 版）的每一項，AGF 是怎麼做的。

「自動」是程式做的，「人工」是讀過再判斷，「不做」寫明理由。

| OpenSSF 項目 | 這裡怎麼做 |
|---|---|
| 1 必要性 | 第 0 步，人工 |
| 2 真的是官方那一份、25 名字仿冒 | 第 1 步：`candidate` 擋 fork；人工比對作者、組織與官網 |
| 3 活動、6 release 的時間 | 自動：`candidate` 的最後 commit 與最新 release；門檻比 OpenSSF 的 12 個月嚴（90 天） |
| 4 維護者的公告、5 維護者不只一人 | 人工看 release notes 與貢獻者；單人維護不擋，但記成風險 |
| 7 版本是否標成不穩定 | 人工：`0.x`、alpha、beta 記成風險 |
| 8 SAFECode 評估框架 | 不做：這份流程已經涵蓋它要的檢查 |
| 9 OpenSSF Best Practices 徽章 | 人工看 README；沒有不擋 |
| 10 相依夠新、18 目前版本沒有重要的已知漏洞 | 自動：Trivy 掃相依（第 2 級）；Scorecard 的 Vulnerabilities |
| 11 保護規則、13 安全開發做法、16 Scorecard 分數、17 CI 有跑測試 | 自動：Scorecard 的分數與各項；沒有分數時人工看 |
| 12 外部稽核、34 資安審查清單 | 人工查 OpenSSF 的 security-reviews；多數專案沒有，不擋 |
| 14 說明為什麼安全、22 安全使用的說明 | 人工讀文件；沒有不擋 |
| 15 資安問題修得快 | 人工看 Security Advisories 與 issue |
| 19 介面好不好安全地用、20 介面穩定 | 人工；只對要寫程式接它的專案 |
| 21 預設設定是安全的 | 第 3 級人工：預設會不會開網路、送資料、要高權限；不安全就不用 |
| 23 有回報漏洞的管道 | 第 1 級人工 |
| 24 授權 | 第 1 步自動、第 1 級人工讀原文 |
| 26 有很多人用 | 自動：星數門檻 |
| 27 適不適合 | 第 3 步效果 |
| 28 行為測試、32 沙箱試跑 | 第 2 級隔離試跑；`agf install module vet` 對腳本記錄連網、啟動程式與寫檔 |
| 29 多出不需要的相依 | 第 2 級：Trivy 列出的相依，人工看有沒有不該出現在執行時的 |
| 30 未完成的程式、33 輸入驗證等安全寫法、35 靜態分析 | 第 2 級：Semgrep 的結果，人工看嚴重的幾項 |
| 31 惡意程式 | 第 3 級人工讀；skill 另用 SkillSpector |
| 36 跑它自己的測試 | 第 2 級隔離試跑 |

OpenSSF 的準則沒有提到 AI 工具。這份另外加的是：skill 與 MCP 裡藏的指令（SkillSpector 與人工閱讀）、使用統計（第 3 級第 2 項）、效果量測（第 3 步）。
