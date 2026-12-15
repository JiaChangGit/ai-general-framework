---
name: isolate-work
description: Isolate parallel or risky work in its own git worktree and branch, so it cannot touch the main working copy, and clean it up afterwards. Use when two lines of work must not interfere, or a change should be tried away from the user's checkout; not a sandbox, and not needed for a single small edit.
---

# 用 worktree 把工作隔開

Worktree 是同一個 git repo 開出的另一個工作目錄，各自 check out 不同的分支，改檔互不影響。它**不是沙箱**：檔案權限、網路、能讀的範圍都和原本一樣，在裡面 commit 也會寫進主 repo 的 `.git`。

## 建立

1. 先看專案或 guard hook 允許把 worktree 放在哪裡（例如 AGF 的 guard 設定裡的 `worktree_roots`）。不知道就問，不要放在主目錄裡面。
2. 從要的基準開一個新分支：`git -C <主 repo> worktree add -b <新分支> <允許的目錄>/<名稱> <基準>`。分支名說明用途，例如 `fix-rollback-policy`。
3. 不要 check out main 或其他受保護的分支，也不要用 `--force`。

## 在裡面工作

- 只在這個 worktree 裡改檔與 commit；確認目前目錄（`git rev-parse --show-toplevel`）再動手。
- 同時有好幾個 worktree 時，每個只做一件事，分到不會改同一批檔案。
- 交接檔或檢查點寫明 worktree 的路徑、分支與基準 commit，讓下一個 session 找得到。

## 收尾

做完用 finish-branch：驗證、摘要、讓使用者決定要不要合併。使用者決定之後，先用 `git -C <路徑> status --short --ignored` 列出會一起消失的檔案（Git 忽略的檔案不會出現在一般的 `git status`），有這類檔案或沒 commit 的改動就先問，再 `git worktree remove <路徑>`；不用 `--force`。

## 不需要的時候

只改一兩個檔、不會和別的工作衝突時，直接在目前的分支做。
