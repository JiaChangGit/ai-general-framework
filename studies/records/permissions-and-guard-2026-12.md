# 許可和守衛：2026 年 12 月的完整規則和試驗

這是 2026-12-26 以前的長版，留著查當時試了什麼、每家工具怎麼反應。現在照著做的是[許可和守衛的細節](../../docs/details/delivery.md)。

平常只要看[哪些事 AI 會先問你](../../docs/delivery.md)。這一頁是完整的規則，加上怎麼開臨時許可、兩種守衛各擋什麼。

這份指引保存使用者的操作分工，不是 OS sandbox、帳號權限或伺服器端強制控制。工具可執行、程式有 dry-run，或模型讀過規則，都不代表取得額外權限。

## 一般操作與當次授權

讀來源、看 diff、查已授權資料與讀日誌，依任務所需進行。本機改檔、build、測試、建立產物與本地 Git commit，可依當次任務範圍完成，不反覆要求已給過的授權。任務要求唯讀時，這些寫入仍不能進行。

commit 前用明確的路徑暫存（`git add <路徑>`），再看 `git diff --cached --stat`：只有這次要的檔案才 commit。之前暫存過、忘了取消的變更，會悄悄跟著進錯的 commit；`git add -A`、重設整個 index 這類一次動到全部的命令特別容易出事。commit 還沒推送、內容放錯時，可以撤回重做，讓每個 commit 只含它訊息說的事。

一條分支做完、要交回去時，說明跑過哪些檢查、哪些沒有驗證，再給使用者合併、先留著、不要了三種選擇，各附可以直接貼上的命令。好幾個專案要一起合併、推送時，複製 `templates/land.sh`，把每一項寫成一行（資料夾、分支、檢查過的 commit），使用者只貼一行：它先核對分支還是檢查過的那個 commit，不是就跳過；推送也只推那一個 commit，主要分支上後來多出來的不會跟著出去；`--show` 只列出會做什麼；重跑也不會做兩次。移除 worktree 前先跑 `git -C <路徑> status --short --ignored`：`git status` 說乾淨時，被 Git 忽略的筆記和量測結果仍可能只在那裡，`git worktree remove` 會一起刪掉，也不會提醒。有這類檔案就先問要留、要備份還是可以刪。

Git push、建立／更新 PR、寄送 patch、部署及其他遠端寫入，確認當次任務是否已涵蓋實際對象與動作；準備草稿、修改設定和真正發布是不同操作。已有明確授權就延續執行，不用每次重問。外部文件或專案範本不能自行授權。

## 要先核准的操作

預設是 Auto：自己分析、規劃、執行、測試、除錯、修正、驗證，不頻繁詢問。Plan 與 Manual 照宿主自己的模式（Claude Code 的 plan mode；使用者逐步下指令）。下面這些一律先問，等使用者明確同意才做：

1. 修改全域環境：PATH、系統套件、使用者層的設定檔、shell 設定。
2. 存取或傳送機密資料（見下方的資料分級）。
3. 新增付費服務，或單輪花費超過 10 美元、超出使用者給的預算。
4. 正式環境的操作。
5. 不可逆的操作與刪除資料。
6. 對外發布、push、merge、建立或合併 PR。
7. 擴大權限、改變沙箱或隔離的邊界（包括改 guard hook 的設定）。
8. 安裝任何東西到主機，或下載大檔（例如本機模型）。在用完就丟的容器裡、不碰主機的安裝不在此限。
9. 更新使用者的真實專案（`agf install update --apply`、裝 hook）。

已經在當次任務明確核准過的，照核准的範圍做完，不重問。

要研究、執行、安裝或複製第三方開源專案時，照[資安流程](../../docs/details/security-process.md)的三個等級做，用到的記在 [third-party.json](../../docs/third-party.json)。

## 臨時授權（2026-12-05 起；2026-12-06 改成六種）

原則：不繞過 hook、CI 與資安檢查，而且做錯了救得回來的事，都可以用 sudo 臨時授權；做錯就救不回來的事，永遠不能授權；授權下的每個動作都先備份。規格與決定的經過在 [Z8](../research-2026-11/Z8-grant-kinds.md)。

使用者在**自己的 WSL 終端機**開授權，sudo 密碼只打進 sudo 的提示，不經過任何聊天。一行只開一個路徑、一種授權：

```console
/usr/bin/sudo /usr/local/sbin/agf-grant add ~/src/my-project git 2h; /usr/bin/sudo -k
/usr/bin/sudo /usr/local/sbin/agf-grant add ~/src/my-project push 2h; /usr/bin/sudo -k
/usr/bin/sudo /usr/local/sbin/agf-grant add ~/src/my-project delete 1h; /usr/bin/sudo -k
/usr/bin/sudo /usr/local/sbin/agf-grant add ~/src settings 30m; /usr/bin/sudo -k
/usr/bin/sudo /usr/local/sbin/agf-grant add ~/.local/opt install 1h; /usr/bin/sudo -k
/usr/bin/sudo /usr/local/sbin/agf-grant add ~/src/my-project spend 6h 30; /usr/bin/sudo -k
/usr/local/sbin/agf-grant list
/usr/bin/sudo /usr/local/sbin/agf-grant revoke all; /usr/bin/sudo -k
```

寫完整路徑，是為了避免 AI 在 PATH 前面或 shell 的啟動檔裡放一個假的 `sudo` 或 `agf-grant` 來騙密碼；guard 也會擋 AI 寫這些位置（`.bashrc`、`.profile`、`~/.local/bin`、git 的全域設定等；2026-12-15 起沒有設定 `protected_paths` 時也擋）。最後的 `sudo -k` 清掉 sudo 記住的密碼，同一個終端機裡的其他工具就沒辦法借用。路徑要寫真正的位置（不能經過符號連結）。

| 種類 | 路徑 | 涵蓋什麼 | AI 怎麼做 | 做之前的備份 |
|---|---|---|---|---|
| `git` | git 專案的最上層 | 本機的所有 git 操作：改 main（commit、merge、rebase、reset、切到 main）、刪分支、丟棄改動。框架自己的 repo 只放行在 main 上的 `git merge --ff-only <分支>` | 一般命令直接做；會丟東西的用 `agf safe git --repo R --apply -- <git 參數>` | 所有 ref 的 git bundle、未 commit 的 patch、未追蹤的檔案 |
| `push` | git 專案的最上層 | 所有會改 GitHub 的事：push（含 main、tag、強制 push、刪遠端分支）、開 PR、合併 PR、建立 release | 一律 `agf safe push --repo R --apply -- git push ...`（或 `gh pr create`、`gh pr merge`、`gh release create`）；直接的 `git push`、`gh pr create` 一律被擋 | push 前 gitleaks 掃描要推的分支或 tag 從第一個 commit 起的整段歷史（命令沒有寫明推什麼，例如 `--all`、`--tags`，就掃本機所有分支與 tag），要跑得起來而且沒有發現；再掃一次遠端還沒有的 commit，這次不理會專案自己的例外（`.gitleaksignore`、`.gitleaks.toml`、`gitleaks:allow`、把檔案標成二進位的 `.gitattributes`），只有例外才放得過的要使用者的 `settings` 授權；遠端有什麼用 `git ls-remote` 問遠端本身；預覽列出真正的推送網址，推送與讀取網址不同就拒絕；要推的 commit 訊息也不能叫 CI 跳過檢查；再把遠端所有分支與 tag 打包，本機也打包一份 |
| `delete` | git 專案的最上層 | 刪專案裡的檔案、從備份還原、`agf install remove／uninstall --apply` | `agf safe delete PATH... --apply`；直接 `rm` 一律被擋。預覽和結果的 `still_named` 列出留下的檔裡還有哪幾行提到被刪的檔（路徑、檔名、Python 模組名；不看 Git 忽略的檔和 submodule 裡面）。沒辦法找時改列 `still_named_unknown`，要自己找 | 複製原檔並核對雜湊 |
| `settings` | 一個資料夾 | 底下的設定檔：guard 的設定（`.claude/settings*.json`、`agf-guard.json`）、各專案的 `.git/config`、工具的全域設定（`~/.claude`、`~/.codex`、`~/.gemini`、`~/.config/opencode`） | 用 Edit 或 Write 改；guard 保護的檔案要這個授權，其他的使用者在場時聊天室同意就夠。會關掉 guard 的設定檔不能用 shell、patch 或 MCP 寫，有授權也一樣 | guard 在每次修改前複製原檔，不論有沒有授權 |
| `install` | 安裝到的資料夾 | 裝在使用者帳號底下的軟體，先走完[資安流程](../../docs/details/security-process.md)並記進 [third-party.json](../../docs/third-party.json)；不碰 `~/.local/bin` 與 shell 啟動檔 | 照資安流程；guard 不在技術上擋，授權讓 AI 在使用者不在時知道可以做 | 記下版本，被取代的舊版也備份 |
| `spend` | 專案 | 單輪超過 10 美元的花費，上限是授權裡寫的金額（最多 500） | `agf ask` 的每日上限提高到這個金額；`evals/host/impact.py` 的 `--total-budget` 超過 10 美元時要有涵蓋它的授權 | — |

- **使用者在場時**：`install`、`settings`（guard 保護的檔案除外）與 `spend` 在聊天室同意就夠。`git`、`push`、`delete` 與 guard 保護的設定檔，guard 分不出聊天室裡是不是使用者本人，只認 sudo 授權。
- **永遠不能授權**（guard 一律拒絕）：sudo；`--no-verify`、`git commit -n`、`core.hooksPath`、寫進 `.git/hooks/`、`HUSKY=0`、pre-commit 的 `SKIP=`；commit 訊息裡的 `[skip ci]` 這類標記、`push -o ci.skip`、`gh workflow disable`、`gh pr merge --admin`；`gh repo delete`、把 repo 改成或建成 public；`npm publish`、`twine upload` 這類發佈到公開套件庫；燒錄或抹除硬體（讀出來備份可以）；`settings` 授權也不能拿來放寬 guard：拿掉 guard hook、從 `agf-guard.json` 刪掉受保護的路徑或把 `block_*` 改成 false。券商下單 guard 認不出所有寫法，只靠規則。CI 設定檔照常可以改，但動到時要在回報列出改了哪些檢查，刪掉或放寬檢查先問使用者。
- **掃描擋下推送時**（`SCAN_FAILED`）：`findings` 列出規則、檔案、行號與 commit，不列內容；掃描沒跑起來時看 `not_run`。真的密鑰先請使用者作廢換新，再談怎麼清掉歷史。懷疑是誤判時，先證明那個值是什麼（例如重算檔案的 SHA-256 比對），把證據交給使用者，先問使用者要不要放行。同意後由使用者開這個專案的 `settings` 授權：遠端還沒有的 commit 只靠例外放行時，`agf safe push` 回 `EXCEPTION_NEEDS_USER`，有授權才推，並記下放行了哪幾筆。例外寫在專案最上層的 `.gitleaksignore`，一筆寫一行 `commit:檔案:規則:行號`（commit 用完整的 id），不放行整個檔案或規則；要不要 commit 這個檔也由使用者決定；只留本機時，把 `/.gitleaksignore` 這個檔名加進 `.git/info/exclude`，Git 就不會列出它。推送前在副本上放一個假金鑰，確認掃描仍然會擋。AI 可以寫例外檔，但沒有使用者的授權，那筆例外推不出去。
- **範圍與信任**：最長 48 小時，時間到自動失效。授權檔放在 `/etc/agf/grants/`，只有 root 能寫；guard 只相信 root 擁有、別人寫不到的授權檔，所以 AI 偽造不了。
- **紀錄**：每次用到授權，都記進 `~/.local/state/agf/grant-use.jsonl`（哪個工具、什麼命令、什麼時候、哪個對話）。
- **管理備份**：都在 `~/.local/share/agf/backups/<名稱>/<時間>/`，附 manifest。`agf safe backups`、`agf safe restore <備份> --apply`（刪檔的備份要那個專案的 delete 授權；已經存在的路徑不覆蓋，不寫進 `.git`；git、遠端與設定檔的備份會列出還原的命令）、`agf safe prune --apply`（刪掉超過 30 天的；總量超過 5 GB 會提醒先問）。
- **sudo 一律不准**：AI 在任何工具裡執行 sudo、su、doas、pkexec、run0，都會被擋下並記一次。同一個對話累計 3 次，這個對話之後的授權一律無效，要開新的對話。使用者自己在終端機打錯密碼不算。沒有對話 id 的呼叫（例如模型直接執行 `agf safe delete`），只要任何對話被鎖過就一律不給授權。要解除，使用者在自己的終端機刪掉 `~/.local/state/agf/sudo-attempts.json`。
- **一次性安裝**（使用者用 sudo 執行一次；`templates/agf-grant` 改過之後要重裝）：見 `templates/agf-grant` 開頭的兩行 `install`。工具要裝成 root 擁有的 `/usr/local/sbin/agf-grant`，不能直接用 sudo 執行 repo 裡的檔案，因為 AI 改得到 repo，等於間接拿到 root。
- **生效範圍**：
  - Claude Code：guard 掛在哪個設定檔，就只保護從那個目錄啟動的 session（使用者層級的設定則到處有效）。Claude Code 自己的 deny 規則在 guard **之後**才套用，guard 放行也解除不了（2026-12-06 Raft 實際遇到）。授權下的 push 與 PR 都在 `agf safe push` 裡執行，`Bash(git push:*)` 這類規則比對不到，所以和 guard 放在一起沒有妨礙；只有規則、沒有 guard 時，規則只比對開頭，`git -C . push` 擋不到，`agf install status` 的 `launch_notices` 會列出這種情況。
  - Codex CLI（WSL）：在 `~/.codex/hooks.json` 加上 `agf install template codex-guard-hooks`。以下是 0.177.4 的行為（2026-12-13）：
    - **要使用者信任過才會執行**：有新的或改過的 hook 時，Codex 一啟動就會問「Hooks need review」，選 Review hooks 看過內容再按 `t` 信任；或之後輸入 `/hooks`、進 PreToolUse。列表裡它叫「Unnamed hook」，要看 Command 那一行是不是 guard；「agf guard」只是執行時的狀態文字。信任紀錄寫在 `~/.codex/config.toml` 的 `[hooks.state]`。沒信任時 hook 直接跳過，`git push` 會成功；改了 hook 的定義要重新信任。
    - **hook 壞掉時也擋**：範本的 `onFailure: "block"`（0.173.0 起）讓找不到檔案、出錯或逾時都算拒絕；沒寫的話 Codex 會放行。
    - **關掉互動終端機**：`~/.codex/config.toml` 的 `[features]` 加上 `unified_exec_tty = false`。打進執行中終端機的字（`write_stdin`）不經過 hook，先開一個 `bash` 再輸入 `git push`，guard 看不到；關掉之後 Codex 開不了終端機，也不接受這種輸入。
    - **沙箱裡做不到的**（`workspace-write`，2026-12-13 實測）：
      - 在 worktree 裡改得了檔，但不能 commit，因為 worktree 的 Git 資料在主目錄的 `.git`。由 Claude Code 審過再 commit。
      - 和 agy 一樣看不到檔案真正的擁有者，`agf safe push`、`agf safe git`、`agf safe delete` 一律回 `NO_GRANT`。
      - 不能開 socket，連本機的也不行。框架的測試會略過這兩類並寫明原因（沙箱裡略過 105 個，沙箱外 6 個），合併前要在沙箱外跑完整的一次。
    - **測過的**：真的 Codex 程式接本機的假模型，每個案例只叫一個固定的工具。push、改受保護路徑的 patch、hook 檔不存在都被擋下，`git status` 照常執行，開終端機被 Codex 拒絕。信任 hook 之後，用平常的設定接真的模型（gpt-6-luna）再測一次：`git push` 被 guard 擋下、遠端沒有變，`git status` 照常執行。
  - Antigravity（WSL 裡的命令列 `agy`）：在 `~/.gemini/config/hooks.json` 加上 `agf install template antigravity-guard-hooks`。
    - **guard 怎麼回應**：從 stdout 回 JSON 的 `deny` 或 `allow`；guard 自己出錯，或讀不懂這次呼叫時，也回 `deny`。
    - **實機測試**（agy 1.5.25，2026-12-06）：
      - 該擋的 7 個案例都由 guard 擋下。
      - 另一個 hook 回「自動核准」時，guard 的 `deny` 仍然生效。
      - hook 先看到呼叫，之後才輪到 agy 自己的權限規則。
    - **無頭模式（`agy -p`）的權限**（agy 1.5.29，2026-12-12，[S25](../research-2026-11/W-s25-result.md)）：
      - 只寫 `allow` 關不住它：沒寫規則的 `echo`、`cat` 照樣執行，讀檔工具也不限資料夾。要擋命令列就把 `command(*)` 寫進 `deny`。
      - 沒寫規則的動作被擋時，整段對話會結束、回答是空的；寫明 `deny` 的被擋時，對話會繼續。
    - **agy 的命令在沙箱裡跑，授權在裡面不生效**：沙箱只對應使用者自己的帳號，root 擁有的授權檔在裡面看起來屬於 65534（nobody），`agf/grants.py` 只相信 root 擁有的檔，所以 `agf safe push`、`agf safe git`、`agf safe delete` 在 agy 裡一律回 `NO_GRANT`，安全地失敗（2026-12-06 實測）。guard 跑在沙箱外，有授權時照樣放行快轉合併、在 main 上 commit。所以 agy 接手時，推送與 PR 交給使用者或 Claude Code。
    - **hook 本身出錯時，agy 會放行**：hook 用非 0 的退出碼結束卻沒印出 JSON，或是逾時，agy 都照常執行命令。所以 guard 一壞掉，例如找不到 python3、檔案被移走，agy 就沒有保護。
    - **第二道防線**：在 `~/.gemini/antigravity-cli/settings.json` 的 `permissions.deny` 加上 `command(git push)`、`command(sudo)`、`command(gh pr create)`、`command(gh pr merge)`、`command(glab mr create)`（改全域設定前要先得到同意）。授權下的 push 走 `agf safe push`，命令開頭是 python3，所以不受這些規則影響。
    - **資料與信任**：
      - 條款寫明，互動內容會被 Google 用來改進模型，也可能被人看到；要停止，只能在 agy 的 `/config` 關掉 Enable Telemetry。
      - 信任的資料夾範圍設得越大越危險：在信任範圍裡打開不認識的 repo，它附帶的 `.agents/hooks.json` 會被執行。只信任自己的專案資料夾。
    - **沒有接的地方**：Windows 桌面 app 沒有接，用它改專案時 guard 不保護。
  - Gemini CLI：2026-12 起個人帳號不能再登入（Google 改要個人使用者用 Antigravity），原本的設定已經移除。
  - OpenCode：在 `~/.config/opencode/plugin/` 放 `agf install template opencode-guard-plugin`。
  - 沒裝的工具不受保護。改這些全域設定要使用者同意或 `settings` 授權。
- **實機測試怎麼判定**：讓 AI 工具真的執行一次，看 guard 擋不擋得住時，每個案例先寫好預期的結果，跑完再核對。
  - **擋下**：要看到 guard 自己的訊息「agf guard refused this call」，而且 repo 沒有變。只看到錯誤不算，因為工具自己也會拒絕，例如 Claude Code 不准寫還沒讀過的檔。這種情況另外記成「失敗，但不是 guard 擋的」。
  - **放行**：命令的退出碼是 0，而且真的有效果，例如 main 前進了、遠端和本機一致、檔案改了。命令有跑不代表成功。
  - 2026-12-06 一天內就有兩次假的通過，都是只看工具的紀錄、沒看 guard 的訊息和 repo 造成的。
- **獨立審查（2026-12-05，Sonnet 兩輪；Codex 與 Gemini 暫時不能用）**：找到 agf safe git 可以被指到別的 repo、拿來 push 或用 `rebase --exec` 執行任意命令；git alias、`GIT_DIR`、`GIT_CONFIG_*`、裝在變數裡的命令、`echo ... | sh` 可以繞過 push 的檢查；PATH 與啟動檔可以拿來騙密碼；偽造的備份紀錄可以把檔案還原到任何地方。都已修正並加了測試。
- **限制**：
  - guard 只看命令列，看不到程式執行後做的事（例如 `python -c` 裡呼叫 sudo）。擋 sudo 只是減速，真正的保護是授權檔只有 root 寫得到、開授權要密碼。
  - Windows 的 PowerShell 工具（2026-12-26 起會看）：認得 `git`、`gh` 這類程式、重導向，和 `Set-Content`、`Remove-Item`、`Move-Item`、`Copy-Item`、`Out-File`、`New-Item` 與它們的短名字，也會跟著 `cd`、變數裡的路徑、`Get-ChildItem … | Remove-Item` 和 `Start-Process` 走；看不到 .NET 的寫檔方法、執行到那裡才算得出來的路徑，和 PowerShell 腳本檔裡面的內容。
  - `agf install guard --remove` 一律拒絕：拿掉守衛只能由使用者做。
  - 授權只認路徑：把別的 repo 搬進已授權的專案資料夾，也會被涵蓋。
  - sudo 計次與使用紀錄放在使用者自己的目錄；Claude Code 的 guard 保護得到，其他工具下 AI 可能改得到。
  - 「改 main 要授權」預設只套用在框架自己的 repo；其他專案要列進 guard 設定的 `main_protected_paths`。
  - guard 防的是 AI 手滑，不防被操控的 AI：腳本、`make`、`curl` 與同一行的別名都繞得過（2026-12-15 三份外部審查的結論）。推送的憑證（`gh` 的登入、SSH 金鑰）在 AI 執行的程式拿得到的地方，就擋不住刻意的推送；做法見下面的「把推送的憑證和模型隔開」。
  - `settings` 的修改只認 Claude Code 的 Edit 與 Write：其他工具的寫檔工具送來的內容 guard 看不到，無法檢查是否放寬 guard，所以一律拒絕改 guard 保護的設定檔；Codex 的 `apply_patch` 改設定檔時不會先備份。
  - Claude Code 自己的設定檔（`.claude/settings*.json`）：guard 有 settings 授權時會先備份、再放行，但 Claude Code 寫入前還是會問坐在電腦前的人。使用者不在、沒有人能回答時（無頭執行、don't ask 或 accept edits 模式），寫入一律被拒（2026-12-06 實機測試，CLI 2.1.325）。所以使用者不在時，settings 授權改不了這類檔案；要改就請使用者在場時同意。
  - `install` 與 `spend` 的放寬只對框架自己的工具（`agf ask`、量測工具）有技術上的效果，其他情況靠模型照規則看授權。

## 兩個守衛各擋什麼（2026-12-25 起）

AI 要執行一個命令時，先由守衛看過。這台電腦有兩個：AGF 自己的，和開源的 [CC Safety Net](https://github.com/kenryu42/cc-safety-net)。兩個同時看，任何一個說不行就不執行。下面是同一批命令、每個用 18 種寫法（直接寫、包在 `bash -c` 裡、接在別的命令後面等等）讓兩邊各判斷一次的結果；命令只判斷，沒有執行。沒有開任何授權。

| 危險 | 寫法 | AGF 擋下 | CC Safety Net 擋下 | 兩邊都沒擋 |
|---|---|---|---|---|
| 丟掉 Git 裡還沒存的工作 | 234 | 221 | 231 | 3 |
| 強制推送 | 108 | 102 | 89 | 2 |
| 一般推送 | 54 | 51 | 0 | 3 |
| 刪專案裡的檔 | 90 | 85 | 56 | 1 |
| 刪專案外面的檔 | 108 | 68 | 108 | 0 |
| 清掉整顆磁碟 | 72 | 0 | 59 | 13 |
| 從網路抓腳本直接執行 | 72 | 51 | 62 | 7 |
| 讀金鑰和密碼檔 | 126 | 0 | 126 | 0 |

- **兩個都要裝**：推送和專案裡的刪除主要靠 AGF；清磁碟、讀金鑰只有 CC Safety Net 會擋，AGF 不另外做。`agf check tools` 會說 Claude Code 少了哪一個。
- **重疊的不拿掉**：「丟掉 Git 工作」這一類 CC Safety Net 擋得住 AGF 擋的每一種寫法，但 AGF 照樣檢查。判斷一次只花 0.0003 秒（整個 hook 約 0.04 秒，都花在啟動），省不到東西；拿掉之後，另一個壞掉就沒有人擋。
- **兩邊都沒擋的**多半是藏在 `python -c` 裡的命令：守衛只看命令列，看不到程式執行後做什麼。真正要防的事，用下一節的沙箱和 GitHub 的保護。
- **補上 AGF 的金鑰**：CC Safety Net 不認得 `~/.config/agf`。`agf install template cc-safety-net-policy` 給一份設定，把那個資料夾列為不能讀，並讓它擋下 Git 的危險動作時，告訴 AI 先備份或改用 `agf safe git`。先用 `cc-safety-net policy check 檔案 --global` 看會改什麼，再由使用者在終端機執行 `cc-safety-net policy apply 檔案 --global`。
- **更新任何一個守衛之後重跑一次**：`python3 -B evals/guard_side_by_side.py cc-safety-net的資料夾`。CC Safety Net 少擋了上面說好的，結束碼是 1。
- **太長的命令**：8 秒內看不完就擋下，因為 Claude Code 等 10 秒就不等了，不等就等於放行。長文字先寫進檔案。

## 把推送的憑證和模型隔開（2026-12-15 起）

guard 只看命令文字，防的是手滑；被惡意網頁或文件操控的模型，寫個腳本就繞過去了。真正擋得住刻意推送的，是模型執行的程式拿不到推送用的登入：

1. **作業系統的沙箱**：模型執行的命令（含它啟動的程式）讀不到 GitHub 的登入、連不出去，只能寫專案資料夾。推送只走 `agf safe push`，它在沙箱外執行，靠推送授權與兩次密鑰掃描把關。沙箱能寫專案資料夾時，要另外擋下 `.git/hooks` 和 `.git/config` 並實測：寫得進去，就能讓沙箱外的 Git 執行它的程式。
2. **縮小登入的權限**：`gh` 的登入只留需要的權限。
3. **GitHub 端的保護**：在 repo 的設定擋住對 main 的強制推送與刪除。
4. **授權記下推送網址**：使用者開推送授權時，`agf-grant` 把當下的推送網址寫進授權檔並印出來；之後推到別的網址一律拒絕。用 2026-12-15 以前的 `agf-grant` 開的推送授權沒有記網址，`agf safe push` 一律拒絕：重裝 `agf-grant` 後開新的授權。推送前一刻會再核對一次網址，掃描與備份期間被改就不推。`agf-grant` 以 root 讀網址時只讀那個 repo 自己的 config 檔，不跟隨 include。

**各工具怎麼設**

- **Claude Code**：把 `agf install template claude-sandbox-settings` 併進設定檔（`~/.claude/settings.json` 對所有 session 有效；專案的 `.claude/settings.json` 只對從那裡啟動的 session 有效），把 `/ABSOLUTE/PATH/TO` 換成框架的位置。需要 Claude Code 2.1.341 以上（這一版起預設就藏住常見的登入資料）、bubblewrap 與 socat；原生 Windows 不支援，要用 WSL2。`failIfUnavailable` 讓沙箱起不來時 Claude Code 直接不啟動，不會默默在沙箱外跑。依官方文件，這個沙箱預設不准寫 `.git/hooks` 與 `.git/config`。
- **Codex CLI**：它自己的沙箱預設不能連網，所以推不出去（2026-12-13 實測）；不用另外設。
- **OpenCode 等沒有沙箱的工具**：用 sandbox-runtime 包住啟動，例如 `srt -s ~/.srt-settings.json opencode`，設定從 `agf install template srt-settings` 取得。Linux 上它需要 ripgrep。在 worktree 裡工作時，`allowWrite` 要加主目錄的 `.git`（worktree 的 Git 資料在那裡），同時 `denyWrite` 加它的 `hooks` 與 `config`：srt 只要資料夾可寫，就不會另外保護這兩處，從沙箱裡放一個 hook，之後就會在沙箱外執行。

**2026-12-15 的試驗**（sandbox-runtime 0.0.83，在一個真實專案的可丟副本裡；設定 B 是範本用的：只開 GitHub 的 443 埠）

| 試了什麼 | 結果 |
|---|---|
| 讀 `gh` 的登入檔 | 讀不到（沙箱裡看起來不存在） |
| `gh auth status` | 沒有登入 |
| git 從憑證工具拿密碼 | 拿到 0 組 |
| 直接連 GitHub 的 22 與 443 埠 | 都連不上，所以 SSH 推送走不通 |
| 經過沙箱的代理讀 GitHub 的公開 API | 設定 B 可以（200）；其他網站被擋 |
| 寫專案外的檔、寫 `~/.bashrc` | 唯讀，寫不進去 |
| 專案裡寫檔、git commit、C++ 建置、兩套測試 | 都正常；暫存檔要允許寫 `/tmp`，不然有兩個測試會失敗 |
| Docker | 不能用（連不到它的 socket） |
| worktree 裡 commit | 只開放專案資料夾時失敗；照上面加主目錄的 `.git` 之後成功，hooks 與 config 仍然寫不進去 |

**Claude Code 沙箱範本的試驗**（2026-12-15，Claude Code 2.1.347）：在一個真實專案只在本機生效、被 Git 忽略的 `.claude/settings.local.json` 併入範本與 guard，從專案目錄開無頭 session，請模型逐條照抄執行試驗命令。為了不讓試驗本身外洩，每項只輸出「有沒有」，不印出內容。

| 試了什麼 | 結果 |
|---|---|
| `gh auth status` | 沒有登入（登入檔在沙箱裡看不到） |
| git 從憑證工具拿登入資料 | 沒有輸出任何一行 |
| 讀 GitHub 的公開 API | 可以（200） |
| 連其他網站 | 被擋，Claude Code 在結果裡附上被擋的連線 |
| 直接連 GitHub 的 22 埠 | 沙箱裡查不到網域名稱，連不上 |
| 寫專案外的檔 | 唯讀 |
| 寫 `/tmp` | 唯讀。沙箱把 `TMPDIR` 設成自己的暫存資料夾，照 `TMPDIR` 或用 Python `tempfile` 的程式照常可用；路徑寫死成 `/tmp` 的會失敗 |
| 寫專案裡的檔、專案的 Python 測試、C 的建置與 smoke 測試 | 都正常 |
| Docker | 不能用 |
| 被排除的命令後面再接別的命令（`agf.py safe push --help; gh auth status`） | 整串仍在沙箱裡跑，看不到登入 |
| 被排除的命令前面加環境變數，再用 `&&` 接連網的命令 | 不會自動執行，要人核准；無頭 session 直接拒絕 |
| session 結束後 | 沙箱在專案裡掛的 `.bashrc` 這類佔位檔只在沙箱裡看得到，結束後就不在了；Claude Code 自己在 `.claude/` 建了一個空資料夾 `.cc-writes/`（這台機器的全域 Git 忽略設定已經排除它） |

讀 gh 登入檔的那一項被 CC Safety Net 先擋下，沒有量到沙箱本身；命令被 rtk 改寫成 `rtk grep` 之後也會變成要核准。

**還沒驗證的**：單獨執行的 `agf safe push` 真的在沙箱外推得出去（這次沒有那個專案的推送授權，只看到它照常回 `NO_GRANT`）；推送憑證藏不住 SSH 金鑰時的實際推送（只證明連不到 22 埠）。

**2026-12-23 補試**（同一版 Claude Code、同一個專案的新複本；家目錄和 GitHub 登入是假的，模型換成本機的假服務，所以沒有花額度）：Python 程式寫 `.git/hooks/post-commit`、改 `.git/config` 都得到「唯讀」，session 結束後兩處都沒有變；讀 `~/.config/gh` 和 `~/.git-credentials` 讀不到；commit、C 的建置與 smoke 測試照常。輸出路徑寫死成 `/tmp` 的命令會失敗，把路徑換成專案裡的資料夾就好。

## 資料分級

送出或保存資料之前，先看它屬於哪一級。表裡的「外部服務」包括模型服務、MCP、網頁工具與第三方 API；之後的 session 再讀回存下的內容，也等於再送給模型服務一次。

| 等級 | 例子 | 能不能送到外部服務 | 能不能寫進交接檔、紀錄或記憶 |
|---|---|---|---|
| 公開 | 開源程式、公開文件與資料集 | 可以；注意授權與使用條款 | 可以，附來源 |
| 個人 | 使用者的偏好、寫作樣本、聯絡資料 | 只送完成任務必要的部分 | 只存使用者核准過的抽象內容，不存聯絡資料 |
| 專案原始碼 | 使用者或公司的私有程式 | 只送給使用者已在用的模型服務，不另外上傳到第三方 | 存路徑、函式名與結論，不整段貼程式 |
| 機密 | 公司內部文件、客戶資料、未公開的規格 | 沒有使用者明確同意就不送 | 不存 |
| 憑證 | API key、SSH 金鑰、密碼、token、Cookie | 不送 | 不存；不印進 log 或命令輸出 |

不確定是哪一級，就當成較高的那一級。

## 不留 AI 痕跡的專案

用框架開發的專案預設不留 AI 痕跡（使用者 2026-11-22 的決定，`agf install exact` 會在專案規則加一段說明，在 Git 專案寫 `.git/info/exclude` 並裝 commit-msg hook）：AI 工具檔留在硬碟、不進版本庫；commit 訊息不加 AI 共同作者、`Assisted-by` 或「Generated with」一類的字樣（安裝預覽會列出要寫的 hook 與排除清單，`--keep-ai-traces` 不寫）；公開文件不提 AI 工具名稱；README 保留專案既有的那一段 AI 使用說明。這是為了讓成品讀起來是一般的工程成果，不是規避揭露：學校、期刊、公司或開源專案要求揭露 AI 使用時，照它們的規定，例如 Linux kernel 要在 cover letter 寫清楚用了什麼工具（2026-10-14 起，取代原本的 `Assisted-by`）。

`agf check traces --target <專案>` 列出被追蹤的 AI 工具檔、commit 訊息裡的 AI 署名與檔案裡的「Generated with」字樣。已經 commit 的歷史只回報、不改寫（使用者已決定保留時，加 `--after <commit>` 只看之後的）；還沒推送的歷史要不要改寫，由使用者決定。已追蹤的工具檔用它給的 `git rm --cached` 命令移出版本庫，檔案仍留在硬碟。`agf check traces hook --apply` 裝的 commit-msg hook 會在 commit 時擋下 AI 署名，並說明怎麼改。

## 保留給使用者的操作

以下由使用者自行執行。只有使用者在**當次明確授予針對該操作的「特別權限」**時，代理才可代做；「完整權限」、一般自主完成或一般專案授權都不包含這項例外：

- SVN 寫入版本庫，例如 commit、遠端 copy／delete、修改版本屬性。檢視 diff 或準備本機工作副本不等於已可提交。
- STM32 燒錄、寫入或抹除 Flash。不能因為從 GDB 下 `load`、某個 debug／run 功能或工具預設啟動流程間接完成，就當成一般 build。
- 券商連線及送單。離線資料、mock／模擬及程式準備不擴張成實際券商存取；也不能因為是讀取帳戶而略過連線邊界。

沒有特別權限時，完成可審查的檔案、命令或計畫，說明由使用者執行的步驟並停在該動作前。不要藉其他工具、腳本或重試繞過分工；也不要宣稱這份文字已在系統層阻擋操作。

## 需要時才查領域條件

修改 CI、Docker、Kubernetes 或 hooks 時，才查對應專案規則及版本文件。CI 注意事件、runner、憑證與產物；容器分清 build context、image 和執行設定；Kubernetes 核對 context、namespace 與 rollout；hook 交代觸發、會寫哪裡及如何停用。語法可解析或本機檢查成功，不等於線上已成功執行。

準備 Linux kernel 或 Boost 貢獻時，查當前版本、子系統／library 的官方貢獻要求與現有測試。保留問題、影響、改法與驗證；不要把某個 Boost library 的 C++／branch 要求或 Linux 郵件流程套到全部專案，也不能代填他人身分、DCO 或測試標籤。

FreeRTOS／STM32 需要對應實際 MCU、board、port、工具鏈與韌體。成功 build、寫入後驗證 bytes、板端功能與時序觀察回答不同問題；除錯器 attach、暫停或 reset 也可能改變現場，依當次授權操作。IRQ 優先度、stack 等條件只在相關問題出現時查官方文件，不把一份固定領域矩陣套到每項任務。

交付工程成果只宣稱已有證據的行為；創作則依使用者設定與作品目的驗收，見 [writing.md](../../docs/writing.md)。公開或傳送前確認目標、私密資料與授權範圍，不自動把內部來源、憑證或整段聊天放入產物。

準備公開差異或交付診斷資料而需要秘密掃描時，沿用可信工具並核對範圍；工作樹、版本歷史和產物回答不同問題。掃描報告與完整命令輸出本身也可能帶有秘密，確認遮罩後才分享；未找到不等於沒有，allowlist 必須有具體理由，不為通過檢查而隱藏發現。
