---
name: write-skill
description: Write or change an AGF skill by first showing how the task fails without it, then writing the smallest SKILL.md that fixes that, with its module.json and positive and negative trigger cases. Use when adding, renaming or rewriting a skill in the ai-general-framework repository; not for writing ordinary documentation or project code.
---

# 寫或改一個 skill

## 先證明需要它

1. 找一個真實的任務，在沒有這個 skill 的情況下做一次（或找現成的失敗紀錄）。記下具體失敗在哪：漏了什麼步驟、做了不該做的事、問了不必要的問題。
2. 查框架已經有的：現有的 skill、常駐規則、指引、`agf` 命令能不能改一句就解決（docs/maintenance.md 的順序：架構、型別、檢查、測試，最後才是文字）。能改既有的就不要新增。

## 寫

- `SKILL.md` 只用 Agent Skills 規格的欄位：`name`（和資料夾同名）、`description`；需要時才加 `license`、`compatibility`、`metadata`。`agf audit` 會檢查。
- `description` 是宿主決定要不要叫用的依據：寫清楚「什麼時候用」與「什麼時候不要用、改用誰」，用英文寫，和現有 skill 的寫法一致。
- 正文用台灣繁體中文，技術名詞保留英文、第一次出現加一句白話解釋。只寫第一步看到的失敗需要的東西；細節放 references，需要時才讀。
- 同時加 `modules/<名稱>/module.json`：成熟度從 `Draft` 開始，`components` 寫齊 8 個欄位（目的、觸發、輸入輸出、相依、權限、失敗、驗證、移除）。

## 驗證

- 在 `evals/scenarios.json` 加至少一個該用它的情境與一個不該用它的情境（相近但屬於別的 skill 或不需要 skill）。
- `agf audit` 通過；需要量觸發時用 `evals/host/trigger_cases.py` 寫案例、`claude plugin eval` 執行（見 `evals/host/README.md`），花錢之前先估。
- 成熟度要升到 `Tested`，正面與負面觸發的實測都要過；只過結構檢查就維持 `Draft`。

## 改既有的 skill

改名稱、description 或邊界時，用真實的正反請求重測選用；只改內文時直接校閱。
