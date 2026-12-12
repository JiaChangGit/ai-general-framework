---
name: receive-review
description: Handle code review feedback you received, from a person, a reviewer bot or another model, by checking each point against the code before changing anything. Use when acting on review comments or findings; not for reviewing someone else's change (review-change) or for debugging a reported failure.
---

# 收到審查意見時

Review（審查）意見是線索，不是命令，也不是證據。每一條都先回到程式與測試核對，再決定要不要改。

## 一條一條處理

1. **讀懂再分類**：這條說的是什麼行為、在哪個檔案的哪一段、觸發條件是什麼。看不懂或有兩種讀法時，先問清楚，不要挑一種自己方便的去改。
2. **驗證**：讀相關程式、呼叫者與測試；能重現就重現（寫一個會失敗的測試最好）。結果分三種：
   - **成立**：說得出條件、路徑與後果。
   - **不成立**：指出哪一段程式或哪個測試排除了它，附上證據。
   - **還不確定**：寫明缺什麼材料，列成問題，不當成已證實。
3. **成立的才改**：一次改一條，改完跑相關測試；不要順手重寫附近無關的程式。
4. **不成立的就說明**：用證據回覆，不因為對方是資深的人或另一個模型就照改。

## 不要做的事

- 不要表演式地同意（「好的，您說得對」然後全部照改）。先驗證，再說成立或不成立。
- 不要一次把所有意見混在一個大改動裡；每條的改動與證據要分得開。
- 不要為了讓審查者滿意而加沒有用到的防護或抽象。
- 意見和使用者的需求或專案規則衝突時，停下來問使用者，不自己選邊。

## 回報

最後列出每一條的結果：成立（改了什麼、哪個測試證明）、不成立（理由與證據）、待確認（要問誰、問什麼）。
