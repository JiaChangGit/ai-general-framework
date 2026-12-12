---
name: delegate-work
description: Hand a well-separated task to a subagent or another model with a written contract - goal, inputs, files it may change, output format, acceptance checks and budget - then check its result against the diff and the checks instead of trusting its report. Use when work truly splits into independent parts or needs an independent second opinion; not for work that shares state or must be done in order.
---

# 交給另一個 agent 或模型做

先問：這件事真的能獨立做嗎？會改同一批檔案、要接著上一步的結果、或需要對話裡才有的判斷，就自己做（single-agent first）。

## 寫成契約

交出去的說明要讓對方不看這段對話也能做：

- **目標**：一兩句，做完後什麼會不一樣。
- **輸入**：要讀的檔案、資料、網址；不能讀或不能送出去的資料寫明（照資料分級）。
- **範圍**：可以改的檔案或目錄；不能碰的也寫。要隔離就給它一個 worktree（見 isolate-work）。
- **輸出**：交回什麼、存在哪裡、什麼格式。
- **驗收**：用命令與預期結果表示。
- **限制**：可以用的工具、不能做的操作（push、安裝、刪除…）、時間或花費上限。
- **回報方式**：最後回 `DONE`、`BLOCKED`（卡在哪、缺什麼）或 `NEEDS_CONTEXT`（要問什麼），加上做了什麼的短摘要。

## 收回來之後

回報是對方的說法，不是證據。依序檢查：

1. **有沒有照規格**：看實際的 diff 或檔案，對照範圍與輸出格式；超出範圍的改動要退回或拆開。
2. **品質**：跑驗收命令與相關測試，結果以自己跑出來的為準；必要時再請另一個模型或 review-change 看一次。
3. 抽查它引用的事實與來源；錯的比例高，就整批重做，不要逐條修補。

## 平行的時候

同時派好幾個時，每個的範圍不能重疊，結果各自存檔；全部回來再合併。注意花費與額度，能少派就少派。
