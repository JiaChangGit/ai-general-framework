---
name: review-change
description: Use when asked to review a specified diff or patch - read the change together with its callers and tests, report only defects the change introduces or touches, each with file and line, the input that triggers it and the consequence, most severe first, put unconfirmed points as questions, and say so plainly when nothing was found. Not for diagnosing a reported failure, explaining code, acting on review comments you received, reviewing SQL, query plans or database changes (review-sql), editing prose or creative critique.
---

# 依證據審查變更

先確認要看的 diff（相對某個版本的修改內容）、基準與使用情境。讀取變更及必要的呼叫者、資料結構、測試和歷史理由；不要只憑片段推斷整體行為。沒有指定修改對象時先釐清，不把一般「看看這段程式」當成全庫審查。

提出發現前，確認：

- 這個問題由本次變更引入，或本次變更實際觸及了既有缺陷。
- 能指出觸發條件、執行路徑與具體後果。
- 問題尚未由現有防護排除，且值得作者修改。

以最小相關行範圍定位。每項發現說明條件、原因和影響，按專案的嚴重度定義排序；沒有定義時用實際阻斷程度說明，不自行假裝有精確評分標準。無法確認的事項用問題呈現，與已證實缺陷分開。

改動碰到會判定 PASS 的東西（驗證器、checker、gate、測試 harness、比對腳本）時，逐項看它在什麼情況該拒絕：輸入是空的、缺欄位或缺預期結果、只有部分案例、命令沒啟動或被中斷、輸出擷取不完整、非零退出、逾時、還有殘留的程序。每一種都要有一個會讓它失敗的測試，少了就列為發現。靠放寬驗證器、加大 timeout 或自動重試讓檢查通過的修法，也列為發現。

避免只因個人風格、可能的未來需求或孤立的理論風險要求修改。安全、效能與資源生命週期只有在相關路徑及後果足以支持時才列為發現。

要請別人（人、子代理或另一個模型）審查時：改動大、跨模組、碰到資安或資料遷移，或自己已經改了很久看不出問題時才請；小改動不必。交出去的說明寫清楚：要看的 diff 與基準、這次改動的目的、已經驗證過什麼、最擔心哪裡、回報格式（每項發現附檔案行號、觸發條件與後果）。收到的意見先逐條對照程式與測試驗證，成立的才改；它舉的例子重現不出來時，先試幾種相近的寫法，再說不成立。改動已經 commit、要請另一家的模型正式審查時，用 `agf review --base <上次審過的 commit> --intent-file FILE`；它回 `NOT_A_REVIEW` 就是沒有審到，不能寫成審過。

專案裝了 model-routing 時，每次改完先做一次便宜的初審：把 diff 存成檔，執行 `agf ask --task review --deadline 900 --file 那個檔 --prompt "列出真正的缺陷，每項附行號與後果"`（`--deadline` 讓整個初審最多等 15 分鐘）。它會依資料模式決定能不能送、送給量過的免費模型；被擋下或沒有模型回答時照常自己審。結果的 `warnings` 說是由備援的 Claude 回答時，它和寫程式的可能是同一家，不能當成另一家的審查，報告要寫明。改動大的時候加上 `--split`：它會先整份送，順序裡有模型收下就不分段，都沒有回答才切成幾段。為了可能要分段，先依功能把 diff 分成幾個檔，每個檔一個 `--file`；再寫一個索引檔用 `--index` 帶上，列出整個改動裡的每個函式（名稱、檔案、一句用途）。結果寫著分段時，每段只看得到自己那一段，所以「別處缺了某個檢查」這類意見要對照完整的改動再判斷，審查報告也要寫明初審是分段做的。初審的意見也要逐條驗證，不能取代階段驗收時的正式審查。

必要時做有針對性的重現或檢查，並標明是否真的執行。沒有 actionable finding 就直接回報未發現，交代審查範圍與材料缺口；不為了湊數新增評論。除非本次任務包含修正，先完成審查，不擅自改檔。
