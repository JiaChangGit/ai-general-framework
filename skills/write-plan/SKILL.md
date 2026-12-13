---
name: write-plan
description: Write an implementation plan for a multi-step change that someone else, or a later session, can follow without the conversation - one action per step, exact files, commands and expected results, no placeholders. Use when the change spans several files or sessions and the plan will be handed off or reviewed; not for small edits, and not for settling unclear requirements (align-with-me).
---

# 寫一份別人照著就能做的計畫

先確認需求已經清楚。還有會改變做法的問題，先問（必要時用 align-with-me），不要把疑問藏進計畫裡。項目取自交接檔、待辦清單或舊文件時，每一項先查程式、測試或 git 紀錄，確認還沒做；已經做完的不要排進計畫，改成回報那份清單過時。

**先釐清**（借自 spec-kit 的 clarify）：依類別逐一看需求哪裡不清楚，包括範圍、資料、邊界情況、效能與資安這類非功能需求、上線與維運。像「穩定」「很快」這種沒有數字的形容詞也算不清楚。只問答案會改變架構、資料、步驟、測試、使用者看到的行為或資安的問題，一次問完。每題寫清楚是什麼、各選項會改變什麼，並且能用二到五個選項或一句短答回答。答案寫回規格。

## 計畫的格式

存成檔案，放在專案慣用的計畫或規格目錄，或交接檔旁邊，不要只留在對話裡。開頭寫：

- 目標：一兩句，說完成後什麼會不一樣。
- 範圍：會改哪些檔案或模組；明確不改的也寫。
- 驗收：怎麼知道做完了，用可以執行的檢查表示。

接著是步驟。每一步：

- **只有一個動作**：例如「在 `agf/gate.py` 的 `parse` 加上輸出型別檢查」。
- **寫出要動的檔案與函式**，用真實的路徑與名稱。
- **寫出要跑的命令與預期的結果**：例如「`python3 -B -m unittest tests.test_gate` → 全部通過，新的 `test_wrong_shape` 先失敗後通過」。
- **寫出這一步的風險或要注意的地方**（只在真的有時寫）。

## 不要有的東西

- 佔位符：「TODO」、「之後再補」、「適當處理錯誤」、`<填入路徑>`。不知道的地方，先查清楚，查不到就列成「待確認」並說明誰能回答。
- 一步裡塞好幾件事，或「重構相關程式」這種沒有邊界的步驟。
- 沒有命令可以驗證的步驟。

## 交出去之前

**交叉檢查**（借自 spec-kit 的 analyze）：需求與驗收的每一條，都要對應到至少一個步驟和一個檢查。沒有對應的需求、沒有對應需求的步驟、重複或互相矛盾的需求、沒有數字的形容詞，都先改掉再開始做。

自己從頭讀一次，假裝沒看過這段對話：每一步都能直接做嗎？命令可以直接貼上嗎？做完一步怎麼知道成功？有一步做不到，就改那一步。
