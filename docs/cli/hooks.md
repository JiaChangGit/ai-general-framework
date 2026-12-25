# Hooks、守衛與範本

[回 8 個命令的總覽](../cli.md)

用 `agf install templates` 看有哪些範本，`agf install template 名稱` 取得一份，`agf install hook` 產生 hook。

Docker 範本是執行 `agf check tools` 的最小示範，不包含完整框架。從框架根目錄使用 `docker build -f templates/Dockerfile -t agf-doctor .` 時，Docker 會讀取同目錄的 `templates/Dockerfile.dockerignore`；它允許的原始程式檔只有 `agf/*.py` 與 `scripts/agf.py`，Dockerfile 也只複製這些檔案。Docker 仍需把 Dockerfile 和忽略檔本身送給 builder（建置器），這些檔案也不應包含秘密。建置會取得基礎 image，執行前應依當次授權處理。

若透過 `agf install template` 匯出，需同時匯出 `dockerfile` 和 `dockerfile-ignore`，把後者命名為「Dockerfile 檔名加上 `.dockerignore`」並放在 Dockerfile 旁；例如 `Dockerfile` 搭配 `Dockerfile.dockerignore`。Dockerfile 專屬忽略檔會優先於 context 根目錄的 `.dockerignore`，因此不能以為兩者會自動合併。通用的 `dockerignore` 範本另需放到 context 根目錄並命名 `.dockerignore`，用途與專屬白名單不同。兩者都不保證辨識所有秘密：檢查實際 build context、允許的來源檔、使用的 builder 與影像，再決定是否建置或分享。Docker 端的行為見[官方文件](https://docs.docker.com/build/concepts/context/#dockerignore-files)。

另一個 doctor 範本可從框架根目錄執行 `docker compose -f templates/docker-compose.yml run --rm doctor`。Compose 預設以該設定檔所在目錄解析相對路徑，兩個唯讀掛載分別指向框架的 `agf/` 與 `scripts/agf.py`；使用 `--project-directory` 或搬移設定檔時須重新核對路徑。唯讀掛載仍讓容器讀取整個 `agf/` 目錄，請先檢查內容；`network_mode: none` 不阻止事前拉取 image。掛載與權限需依實際 Docker／Windows 環境驗證。

```console
python scripts/agf.py install templates
python scripts/agf.py install template quality
python scripts/agf.py install template opencode-plugin
python scripts/agf.py install hook --target ../my-project --kind git
```

Git hook 與 OpenCode plugin 依同一 manifest 選共享來源或工具副本。先確認目標的 `.agf/quality.json` 是真正需要的檢查；Git hook 保留既有檔案，AI hook 先看版本相關接線計畫。OpenCode 範本只對成功的 edit/write 執行 quick checks，沒有涵蓋所有 shell、patch 或外部修改。

Git hook 的 `--apply` 與 `check --profile quick` 共用設定驗證：檢查名稱、參數陣列、profiles、工作目錄、timeout 及 encoding，並要求至少一項 quick 檢查。無效設定會在寫入 hook／安裝紀錄前拒絕；安裝時不執行設定中的命令。實際執行檔是否可用、命令是否成功，仍要在授權範圍內執行檢查確認；安裝成功不代表檢查已通過。

額度用完、對話被壓縮或換模型時，用 continuity hooks 把狀態留在檔案裡：`agf install template claude-continuity-hook` 取得程式，`agf install template claude-continuity-settings` 取得設定寫法。
它們做的事：session 開始時，若專案有交接檔（預設找 `HANDOFF.md`、`.ai/HANDOFF.md`、`docs/HANDOFF.md`）或上次留下的檢查點，提醒 AI 先讀；恢復一個快取已過期的舊對話時，告訴使用者重新讀入的估計費用。壓縮前要求摘要保留任務、決定、commit 與下一步；壓縮後、API 出錯（例如額度用完）、session 結束、換模型前，把 git 狀態、錯誤、AI 最後一則訊息與壓縮摘要寫進 `.agf/checkpoints/latest.md`（另留最近 10 份）。換模型時若快取還熱、重新寫入估計超過 0.5 美元，顯示費用提醒，預設不擋。AI 準備結束時，若這個 session 在交接檔最後一次修改或 commit 之後又做了 commit，提醒更新一次。
設定加 `"save_prompts": true`，並在 `UserPromptSubmit` 事件裝 `claude-continuity-hook.py user-prompt <設定檔>`，hook 會留下這個 session 使用者說過的話（每則最多 2,000 字、最多 20 則），檢查點附上最新的 5 則；這一段太長時，先捨掉較舊的。存下的檔案在 `.agf/checkpoints/`，7 天沒用到才刪除。這是為了「重要的決定只在對話裡說過」的情況：session 被截斷之後，新的 session 從檢查點看得到它。預設關閉，因為打進對話的東西可能有密碼或金鑰；開啟前確認 `.agf/` 不會被 commit 或分享。沒有交接檔也沒有檢查點時，它們什麼都不輸出，不增加 token。檢查點只有程式收集得到的事實，計畫與決定仍要寫在交接檔裡。`.agf/` 若不在專案的 `.gitignore`，記得加上。2026-11-18 用 Claude Code 2.1.325 的無頭 session 實測：SessionStart、Stop、SessionEnd 都會觸發；PreCompact、PostCompact、StopFailure（包括額度用完時會不會觸發）、PreModelSwitch 只有單元測試，Stop 的提醒模型有沒有照做也沒有實測。同一天的量測裡，4 個接手的新 session 都先讀了檢查點，但工作狀態本來就在檔案裡，沒有省到錢（[量測紀錄](../../studies/research-2026-11/G-measurement-2026-11-18.md)）。

原生權限擋不住的寫法（`git -C . push`、`sh -c`、從上層目錄啟動的 session），改用 guard hook：`agf install template claude-guard-hook` 取得 PreToolUse hook 的程式，`agf install template claude-guard-settings` 取得加進設定檔的寫法，再用一個 JSON 列出受保護的路徑。裝在 `~/.claude/settings.json` 時每個 session 都生效。它只看命令列，看不到程式執行後做的事或執行時才組出的命令；它防 AI 手滑，不防被操控的 AI。已知擋不住、也不打算再補的寫法：同一行裡定義又使用的 shell 或 Git 別名、`busybox sh -c`、由 `xargs` 從輸入讀到的子命令、腳本、`make`、`curl`。`gh` 與 `glab` 只放行讀取的命令（`view`、`list`、`status`、`diff`、`checks`、`checkout`、`download`、只用 GET 的 `api` 等），其他（開 PR、觸發 workflow、設定 secret、留言、印出登入 token）都擋，由使用者自己做。MCP 工具的名稱看得出是推送、開或合併 PR、建立 release、刪 repo，或是 GitHub、GitLab 伺服器上不是讀取的工具，也擋。會關掉 guard 的設定檔（各工具的 hook 與設定、`.claude/settings*.json`、`agf-guard.json`、`.agents/hooks.json`、`.git/config`）不能用 shell 或 patch 寫，只能用 Edit、Write，內容才檢查得到、也會先備份。讀不懂的呼叫一律擋。路徑裡的 shell 變數，同一行前面設過的（`R=dir; rm $R/x`、`export R=dir`）、`$PWD` 與環境變數會先代入；刪除類命令的路徑還留著看不懂的東西（沒設過的變數、`$(...)`、反引號、`${X:-y}`、`$1`、迴圈變數）時，只要設了 `delete_protected_paths` 就擋下，請把路徑寫出來或由使用者執行。heredoc（用 `<<EOF` 把多行文字接在命令後面）的內容，只有交給 shell 執行時（例如 `bash <<'EOF'`）才當命令檢查，其他時候只檢查會展開的 `$(...)` 與反引號；涵蓋與不涵蓋的寫法見程式開頭的說明與 `tests/test_guard_hook.py`。

設定檔還有三個鍵（2026-11-29 加的）：

- `worktree_roots`：Worktree（同一個 repo 開出的第二個工作目錄，各自在不同分支上改）可以放的地方。受保護的 repo 與它的 worktree 裡，只有 `git worktree add`、`move`、`remove` 而且路徑在這些目錄內才放行；`--force`、放在別處、直接 check out 受保護的分支都擋。沒給分支時 git 會用資料夾名稱當分支名，所以 `git worktree add ~/src/agf-wt/main` 也擋。之後在 worktree 裡照常 commit 到它自己的分支。
- `protected_branches`（預設 `["main", "master"]`）：只要一個 repo 共用的 `.git` 在受保護路徑裡（也就是受保護的 repo 與它所有的 worktree），會動到這些分支的命令都擋：分支被 check out 時的 commit、merge、rebase、reset、cherry-pick、revert、am、pull；rebase 它；`branch -f/-d/-D/-m/-c` 或建一個同名分支；`update-ref` 它（HEAD 是它時的 `update-ref HEAD` 也算）、`symbolic-ref` 指向它；`checkout`、`switch` 到它；目的地符合它的 fetch refspec（含 `*`）。從它開一個新分支（`git checkout -b topic main`）照樣可以。用 `-C`、`--git-dir` 或寫在命令前面的 `GIT_DIR=` 指到受保護的 repo 也一樣。其他 repo 不受影響。
- `delete_protected_paths`：你列出的目標開發專案。裡面的 `rm`、`rmdir`、`unlink`、`shred`、`truncate`、`find -delete` 與 `find -exec rm`（每一個起點都看），以及會刪檔或丟掉工作的 git 命令（`clean`、`reset --hard`、`checkout --`、`switch -f`、`restore`、`git rm`、`branch -d/-D`、`stash drop/clear`、`worktree remove --force`）都擋，由你自己跑；專案裡的 symlink 指到別處時，刪掉它也擋。沒涵蓋：把檔 `mv` 出專案、沒有 `--` 的 `git checkout <commit> <path>`。暫存目錄不要列進來。

Worktree 不是沙箱：檔案權限和原本一樣，guard 也照樣只看命令列。把 guard 自己的設定目錄（例如 `~/src/.claude`）加進 `protected_paths`，設定就只能由你改。新的鍵要等新版 hook 生效之後才能寫進設定檔：舊版 hook 看到不認識的鍵會拒絕所有呼叫。

Claude Code 的原生權限可從 `agf install template claude-permissions` 取得範本：擋受保護目錄的 Edit 與 Write，也擋 `git push` 與建立 PR／MR。把 `//ABSOLUTE/PATH/TO/PROTECTED/**` 換成實際的絕對路徑（`//` 開頭表示從根目錄算起），審閱後再合併進專案的 `.claude/settings.json`；`agf install exact` 不會替你寫入。佔位路徑沒換掉時，Edit 與 Write 的規則什麼都不保護。這份設定只在 Claude Code 從該專案目錄啟動時載入；從上層目錄啟動的 session 用不到它。2026-11-16 用 Claude Code 2.1.325 實測（每種情況一次）：Read 的規則擋下 Read、Glob 與 Grep；Edit、Write 的規則擋下這兩個工具，`cp` 寫進被保護的路徑也被擋，`python3 -c` 卻寫得進去。命令規則只比對開頭：`git push`、`gh pr create`、`glab mr create` 被擋，`git -C . push` 沒有。允許的工具裡沒有 Bash 時，`find`、`head` 這類唯讀命令仍會在工作目錄裡執行；要整個拿掉 Bash，用 `--disallowedTools Bash`。逐項紀錄與沒驗到的部分見 `adapters/claude.json` 的 `permissions`。這些規則只比對開頭，真正擋得住的是 guard hook；授權下的 push 在 `agf safe push` 裡執行，和這些規則不衝突（`docs/delivery.md` 的「臨時授權」）。

MCP 選用改查[工具指引](../tools.md)，不維護另一套 Python 名單與未實測的跨 host 設定產生器。Commit 理由直接依[寫作指引](../writing.md)和目標專案慣例撰寫，純文字拼接不再需要 `git intent`。v0.2 因此移除 `integration mcp` 與 `git intent`；其他 helper 依實際增益選用。
