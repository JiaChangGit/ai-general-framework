---
name: finish-branch
description: Wrap up a finished development branch - verify it, summarize what changed and what was not verified, and give the user the choices (merge, keep, or discard) with exact commands, without pushing or merging on your own. Use when the work on a branch or worktree is done and needs handing back; not for ordinary mid-task commits.
---

# 分支做完之後

## 先確認真的做完了

1. 跑專案的測試、lint 與建置；結果要是這次實際跑出來的，不是記憶中的。
2. `git status` 乾淨：沒有忘記 commit 的檔，也沒有不該 commit 的暫存檔。
3. 對照當初的驗收條件，一條一條寫通過、沒通過或沒驗證。

有失敗或沒驗證的，先修或寫清楚，不要說「做完了」。

## 給使用者的摘要

- 分支名稱、基準（從哪個 commit 開的）、commit 數。
- 改了什麼、為什麼（每個重點一句）。
- 驗證了什麼、怎麼驗的；**沒有驗證的**另外列。
- 已知的風險與之後要做的事。

## 給選項，不替使用者決定

推送、合併、刪除分支都由使用者決定（push、merge 屬於要先核准的操作）。列出選項與可以直接貼上的命令，命令用真實的路徑與分支名：

- 合併進主線（例如 `git -C <真實路徑> merge --ff-only <分支>`，實際寫出來）。
- 先留著，之後再看。
- 不要了：說明刪掉之後救不回來的是什麼。

## Worktree 的清理

分支是在 worktree（同一個 repo 開出的另一個工作目錄）裡做的：等使用者決定之後才移除。

1. 先列出移除時會一起消失的檔案：`git -C <路徑> status --short --ignored`。`git status` 說乾淨，不代表沒有東西：被 Git 忽略的筆記、量測結果、`.env` 都不會列出來，`git worktree remove` 也不會提醒就刪掉。
2. 有這類檔案或沒 commit 的改動時，列給使用者，問要保留、先備份到別處，還是可以刪。沒有回答就不要移除。
3. 確認後才 `git worktree remove <路徑>`；不用 `--force`。

## 不做的事

不自己 push、不自己 merge、不刪別人的分支、不在使用者回覆前清掉任何東西。
