# Z8 規格：六種 sudo 臨時授權（2026-12-06）

## 背景

Raft 的 S17 收尾第一次在真實專案用臨時授權。使用者開了 6 小時的授權後出門，剩下的步驟（合併框架的 main、改 guard 的設定）卻不在任何一種授權裡，只能等他回來。使用者因此重新定義了授權的範圍，經過兩輪問答確定下面的設計。

## 原則（使用者的話）

- 不會繞過 hook、CI/CD、資安檢查，而且做錯了救得回來的事，都可以用 sudo 臨時授權。
- 做錯了無法挽回、沒有回退方法、沒有備份的事，永遠不能授權。
- 多做備份。

## 六種授權

用法不變：`/usr/bin/sudo /usr/local/sbin/agf-grant add <路徑> <種類> <時長>; /usr/bin/sudo -k`。一行一個路徑、一種，最長 48 小時；`spend` 多一個金額。

| 種類 | 路徑 | 涵蓋 | 做之前的備份 | guard 技術上擋嗎 |
|---|---|---|---|---|
| `git` | git 專案的最上層 | 該專案本機的所有 git 操作：改 main（commit、merge、rebase、reset、切到 main）、刪分支、丟棄改動（經 `agf safe-git`）。框架自己的 repo 只放行在 main 上的 `git merge --ff-only <分支>` | 丟東西的操作：整個 repo 的 git bundle、未 commit 的 patch、未追蹤的檔案 | 擋 |
| `push` | git 專案的最上層 | 所有會改 GitHub 的事：push（含 main、tag、強制 push、刪遠端分支）、開 PR、合併 PR（不含 `--admin`）、建立 release。一律經 `agf safe-remote` | 先抓下遠端所有分支與 tag 的現況打包；push 前 gitleaks 掃描要通過 | 擋 |
| `delete` | git 專案的最上層 | 刪專案裡的檔案（`agf safe-delete`）、從備份還原 | 複製原檔並核對雜湊 | 擋 |
| `settings` | 一個資料夾 | 底下的設定檔：guard 的設定（`.claude/settings*.json`、`agf-guard.json`）、工具的全域設定（`~/.claude`、`~/.codex`、`~/.gemini`、`~/.config/opencode`）、專案的本機設定 | 複製原檔 | 只擋 guard 保護的檔案 |
| `install` | 安裝到的資料夾（例如 `~/.local/opt`） | 裝在使用者帳號底下的軟體，先走完三級資安流程並記進 `docs/third-party.json` | 記下版本，被取代的舊版也備份 | 不擋（紀錄用） |
| `spend` | 專案 | 單輪超過 10 美元的花費，上限是授權裡寫的金額 | — | `agf ask` 與量測工具照上限停 |

使用者在電腦前時，`install`、`settings`（guard 保護的檔案除外）、`spend` 在聊天室同意就夠；`git`、`push`、`delete` 和 guard 保護的設定檔，guard 分不出聊天室裡是不是使用者本人，只認 sudo 授權。

## 永遠不能授權（guard 一律拒絕）

1. sudo 本身（以及 su、doas、pkexec 等）。
2. 繞過 git hook：`--no-verify`、`git commit -n`、`core.hooksPath`（`-c` 或 `git config`）、寫進 `.git/hooks/`、`HUSKY=0`、pre-commit 的 `SKIP=`。
3. 繞過 CI：commit 訊息含 `[skip ci]` 這類標記、`push -o ci.skip`、`gh workflow disable`、`gh pr merge --admin`。
4. 繞過資安檢查：gitleaks 沒過還 push、`agf gate scan` 沒過還安裝。
5. 刪除 GitHub 上的整個 repo（`gh repo delete`）。
6. 把 repo 改成或建成 public（`gh repo edit --visibility public`、`gh repo create --public`）。
7. 發佈到公開套件庫（`npm publish`、`twine upload`、`uv publish`、`poetry publish`、`cargo publish`、`gem push` 等）。
8. 券商下單（只能靠規則，guard 認不出所有寫法）。
9. 燒錄或抹除硬體（`st-flash`、`STM32_Programmer_CLI`、`dfu-util`、`esptool` 的寫入與抹除、`openocd` 的 program）。
10. 改 `~/.bashrc`、`~/.local/bin`、git 的全域設定這類可以放假 sudo 騙密碼的地方（既有規則）。

CI 設定檔照常可以改；動到時，回報與交接要列出改了哪些檢查，刪掉或放寬檢查要先問使用者。`settings` 授權也不能拿來放寬 guard：拿掉設定檔裡的 guard hook、從 `agf-guard.json` 刪掉受保護的路徑或把 `block_*` 改成 false，都要使用者自己改。

## 備份

所有備份放在 `~/.local/share/agf/backups/<名稱>/<時間>/`，附 manifest；保留 30 天，`agf backup prune` 清理，總量超過 5 GB 先問使用者。`agf backup list/restore` 照舊。

## 和原本的差別

- `main` 授權併進 `git`；`delete` 授權不再涵蓋 git 的丟棄操作（那些改由 `git` 授權、經 `agf safe-git`）。
- 一般的 `git push` 不再直接放行，一律經 `agf safe-remote`，才能保證掃描與遠端備份。
- 2026-12-06 稍早決定的「框架 main 只放行快轉合併」「settings 改前備份」「pr 只開 PR」併進上表（pr 改為 `push` 的一部分）。
- 已安裝的 `/usr/local/sbin/agf-grant` 要用 sudo 重裝一次才認得新種類。

## 驗證

- 單元測試：每一種的放行與阻擋、永不授權清單的每一項、備份內容可以還原、`spend` 的上限。
- 實機測試（使用者重裝 agf-grant、開測試用的授權）：在暫存 repo 與暫存設定資料夾，用無頭 Claude Code session 跑每一種的放行與阻擋。
- 獨立審查：另一家的模型看程式的 diff。
