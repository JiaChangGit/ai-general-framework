# agf check

[回 8 個命令的總覽](../cli.md)

檢查專案、執行命令並留證據、AI 痕跡、資安消息。

```console
python scripts/agf.py check run --cwd . --timeout 10 -- python examples/learning/queue_walkthrough.py
python scripts/agf.py check run --output-dir .agf/runs/queue-01 --max-chars 2000 -- python examples/learning/queue_walkthrough.py
python scripts/agf.py check run --max-output-bytes 1048576 -- python examples/learning/queue_walkthrough.py
python scripts/agf.py check --root . --config templates/quality.framework.json --profile full
```

<!-- agf commands: start (written by `python -m agf.commands`; do not edit) -->

## 命令和選項

### `agf check bug`

修錯前後各證明一次：先看到它出錯，改完重跑到夠多次才算修好；不加選項就列出已知的錯

`agf check bug -- COMMAND`

| 選項 | 說明 |
|---|---|
| `--says SAYS` | 哪裡錯，用使用者看得懂的話寫；會出錯的命令放在 -- 後面 |
| `--shows SHOWS` | 只有出這個錯時才會印出的字；別的失敗會另外算 |
| `--times TIMES` | 最多跑幾次，給偶爾才出現的錯用 |
| `--timeout TIMEOUT` | 一次最多幾秒；卡住也算出錯 |
| `--limit LIMIT` | 全部加起來最多幾秒 |
| `--text TEXT` | 寫錯的那句話，用來代替命令 |
| `--source SOURCE` | 配合 --text：正確的說法在哪裡；是文字檔就會核對原文 |
| `--quote QUOTE` | 配合 --text：依據的原文，一字不差 |
| `--witness NUMBER` | 給偶爾才出現的錯：-- 後面放一個每次都看得到它的檢查，要在修改以前登記 |
| `--sign SIGN` | 配合 --witness：它看到這個錯時才會印出的字 |
| `--fixed NUMBER` | 同一個命令再跑一次，過得了才記成修好 |
| `--cause CAUSE` | 配合 --fixed：為什麼會錯，用使用者看得懂的話寫 |
| `--how HOW` | 配合 --fixed：怎麼確定原因就是它；配合 --drop：怎麼知道這不是錯 |
| `--clue CLUE` | 配合 --fixed：新的線索；猜錯兩個原因以後一定要寫 |
| `--tests TESTS` | 配合 --fixed：專案自己的測試，寫成一個命令 |
| `--no-tests REASON` | 配合 --fixed：為什麼沒有別的測試可以跑 |
| `--exits CODE` | 配合 --fixed：這個結束碼也算正常，給本來就該拒絕的程式用 |
| `--held NUMBER` | 找不到原因：記成先擋住，沒有修好 |
| `--drop NUMBER` | 這不是程式的錯，例如是沙箱擋住的：撤回這筆紀錄，要寫 --how |
| `--stopgap STOPGAP` | 配合 --held：先怎麼擋，讓程式還能用 |
| `--tried TRIED` | 配合 --held：已經排除什麼（可以重複） |
| `--root ROOT` | 命令和 --tests 在哪個資料夾執行（預設：目前的資料夾） |
| `-- COMMAND` | 放在 -- 後面：會出錯的命令；配合 --witness 時是那個檢查 |

### `agf check`

跑專案自己設定的檢查；沒設定不算過

`agf check --config CONFIG`

| 選項 | 說明 |
|---|---|
| `--root ROOT` | 專案資料夾（預設：目前的資料夾） |
| `--config CONFIG` | 設定檔 |
| `--profile {quick,full,periodic}` | periodic 只跑有列在裡面的檢查：很慢、很少跑、壞了沒人發現的 |
| `--report REPORT` | 結果也寫進這個 JSON 檔，蓋掉舊的，當成收據；從執行的位置算起 |

### `agf check run`

執行一個命令，留下退出碼和有限的輸出

`agf check run -- COMMAND`

| 選項 | 說明 |
|---|---|
| `--cwd CWD` | 在哪個資料夾執行 |
| `--timeout TIMEOUT` | 幾秒後停掉它 |
| `--max-chars MAX_CHARS` | 最多顯示幾個字 |
| `--max-output-bytes MAX_OUTPUT_BYTES` | stdout 和 stderr 合計可以收多少 byte；超過就停掉命令，算失敗 |
| `--encoding ENCODING` | 命令輸出的實際編碼；解不開會回報 |
| `--output-dir OUTPUT_DIR` | 新的資料夾，放原始的 stdout、stderr 和結果 JSON；從執行的位置算起 |
| `-- COMMAND` | 要執行的命令，寫在 -- 後面 |

### `agf check alerts`

用到的工具有沒有資安消息；給更新或退版的建議

`agf check alerts`

| 選項 | 說明 |
|---|---|
| `--target TARGET` | 也查這個專案用到的套件，在容器裡讀 |
| `--only-target` | 配合 --target：不查框架自己用的工具 |
| `--pull` | 沒有讀套件清單的映像檔時下載固定的那一版（會連網） |

### `agf check traces`

找出 AI 工具的檔和署名有沒有進 Git

`agf check traces`

| 選項 | 說明 |
|---|---|
| `--target TARGET` | 專案資料夾（預設：目前的資料夾） |
| `--max-commits MAX_COMMITS` | 看最新的幾個 commit |
| `--after COMMIT` | 已經定案的歷史：只看這個 commit 之後的訊息，它要是 HEAD 的祖先。已追蹤的檔和檔案裡的痕跡照樣全部檢查 |

### `agf check traces hook`

裝上擋 AI 署名的 commit-msg hook

`agf check traces hook`

| 選項 | 說明 |
|---|---|
| `--target TARGET` | 專案資料夾（預設：目前的資料夾） |
| `--apply` | 真的做；沒寫就只列出會做什麼 |
| `--remove` | 拿掉這個命令裝的 hook |

### `agf check traces exclude`

讓 Git 看不到 AI 工具的檔

`agf check traces exclude`

| 選項 | 說明 |
|---|---|
| `--target TARGET` | 專案資料夾（預設：目前的資料夾） |
| `--apply` | 真的做；沒寫就只列出會做什麼 |

### `agf check traces remove`

拿掉上面那個設定

`agf check traces remove`

| 選項 | 說明 |
|---|---|
| `--target TARGET` | 專案資料夾（預設：目前的資料夾） |
| `--apply` | 真的做；沒寫就只列出會做什麼 |

### `agf check tools`

這台電腦有哪些 AI 工具和開發工具

`agf check tools`

| 選項 | 說明 |
|---|---|
| `--host {codex,claude,gemini,opencode,all}` | 哪一個 AI 工具 |
| `--root ROOT` | 順便看這個專案有沒有 .git、.svn、.hg |

### `agf check framework`

框架自己的體檢，不花錢

`agf check framework`

| 選項 | 說明 |
|---|---|
| `--root ROOT` | 框架的資料夾 |
| `--scan` | 另外用 agf safe scan 跑 Gitleaks 和 Zizmor（要 Docker） |

### `agf check package`

框架的檔案結構、連結、文件和程式是否一致

`agf check package`

| 選項 | 說明 |
|---|---|
| `--root ROOT` | 框架的資料夾 |

<!-- agf commands: end -->

## 細節和踩過的坑

### 資安消息：用到的工具有沒有出事

```console
python scripts/agf.py check alerts
python scripts/agf.py check alerts --target ../my-project
```

第一行查 AGF 自己用到的第三方工具（清單在 `docs/third-party.json`），大約 4 秒；第二行加查一個專案的套件，在容器裡用 Google 的 [osv-scanner](https://github.com/google/osv-scanner) 讀 `requirements.txt`、`package-lock.json` 這類檔。

- **兩邊都查**：OSV.dev 是公開的漏洞資料庫，會把中毒的版本另外標出來；GitHub 上各專案自己的公告常常更早。2026-12-25 查 LiteLLM 1.111.0，一週前公布的嚴重漏洞只有第二邊有。
- **結果**：`malicious` 是有人在裡面放了惡意程式，要馬上停用、換掉它讀得到的金鑰；`weakness` 是一般漏洞。`do` 寫該更新到哪一版、或退回哪一版，`pinned_in` 列出要改的檔和行號。
- **怎麼挑版本**：沒有任何公告、而且發布滿 7 天的最近一版；中毒的版本通常幾天內會被發現，所以不建議一出來就換。沒有完全乾淨的，就挑剩下問題最輕的，並寫明還剩什麼。它只建議，不會自己更新。
- **什麼時候會自己查**：`agf ask` 要用閘道之前，一天查一次閘道的程式，中毒就不送，有漏洞會提醒；商用專案有重大漏洞或查不到時也不送。`agf start` 會提醒上次查到什麼、多久沒查。公開的 repository 每天早上由 GitHub 查一次，有事會寄信給擁有者。
- **看不到的**：沒有人公布的問題；沒有固定版本的工具（列在 `not_checked`）。有一邊沒回答就是 `INCOMPLETE`、退出碼 3，不算通過。

### 找工具

配置、更新或回復時，避免其他程序同時修改相同的受管理檔案。工具會在寫入前再核對內容，若無法安全回復會保留競爭修改並回報快照；核對與檔案替換之間仍有競態，這不是跨程序鎖。

### 框架體檢

```console
python scripts/agf.py check framework
python scripts/agf.py check framework --scan
```

一次跑完不花錢、靜態查得到的框架檢查：`agf check package`（結構、連結、文件裡的命令、skill 規格、元件登錄）、hook 設定（沒有 timeout、同一個命令掛兩次、hook 自己去叫 Claude 造成重複觸發）、CI（頂層 `permissions`、action 有沒有釘到完整 commit SHA、checkout 有沒有 `persist-credentials: false`）、交接格式比參考清單少了哪些欄位、owner 偏好與交接檔有沒有重複、研究資料庫有沒有超過 120 天沒查的紀錄、最近一次 skill 觸發量測是哪一天。`--scan` 另外用 Docker 跑 Gitleaks 與 Zizmor。有 BLOCK 時退出碼 1。skill 觸發、交接品質與記憶對不對要在真的 host 上量，要花錢，不在這裡跑。

### 不留 AI 痕跡

```console
python scripts/agf.py check traces --target ../my-project
python scripts/agf.py check traces exclude --target ../my-project --apply
python scripts/agf.py check traces remove --target ../my-project --apply
```

新配置預設不留 AI 痕跡（使用者 2026-11-22 的決定）：`agf install exact --apply` 在專案規則加一行「commit 不加 AI 署名、公開文件不提工具名、AI 工具檔不進版本庫」，並在該 clone 的 `.git/info/exclude` 寫一段有標記的排除清單（CLAUDE.md、AGENTS.md、GEMINI.md、`.claude/`、`.agents/`、`.agf/`、`.ai/` 等）。這個檔案只在本機生效、不會被 commit，也不會影響已經被追蹤的檔案。`agf install plan` 的 `outside_managed_files` 列出這段清單與 commit-msg hook 這兩樣管理檔案以外的寫入，以及關掉的方法。`--keep-ai-traces` 關掉這個預設；沒有這個欄位的舊配置維持原樣，更新時加 `--exclude-ai-traces` 才開啟。回復（rollback）會依還原後的配置拿掉或保留那段清單。目標目錄不是 Git work tree 的根目錄（例如在另一個 repo 底下）時，不會去改外層 repo 的檔案。

`agf install profile note "一句話" --layer framework|personal|project` 記下使用者的要求或糾正，`--work spec-teaching` 表示只用在某一種工作。它只寫進使用者設定旁邊的 `pending.json`，不會生效。`agf install profile pending` 分層列出，給使用者看過之後，`agf install profile accept 編號 --apply` 放進對應的一層：個人的進使用者設定（`rules`，或 `work` 裡的那一種工作），專案的進 `.agf/profile.json` 的 `project_rules`，框架的只提示要改哪裡或記成 `lessons`。改寫前留一份 `.bak`；`agf install profile drop 編號 --apply` 拿掉。`agf install profile show --work spec-teaching` 才會帶出那一種工作的習慣，其他種類只列名稱。

`agf check traces` 只讀：列出被追蹤的 AI 工具檔（附移出版本庫、但保留檔案的 `git rm --cached` 命令）、commit 訊息裡的 AI 共同作者、`Assisted-by`／`Generated-by` 尾行或「Generated with」字樣、檔案裡的同類字樣，以及排除清單與 commit-msg hook 在不在。找到痕跡，或排除清單不在，退出碼都是 1。歷史 commit 只回報、不改寫。已決定不改寫的舊歷史用 `agf check traces --after <commit>` 略過：只檢查那個 commit 之後的訊息（它必須是 HEAD 的祖先），輸出寫明略過了幾個；被追蹤的檔與檔案裡的字樣照樣全部檢查。共同作者行只認整個名字就是 AI 工具（可帶型號）或帳號屬於 AI 工具的，含有同一個字的人名（例如 Jane Claude）不算。

`agf check traces hook --apply` 寫一支 commit-msg hook（git 在建立 commit 前執行的程式）：訊息裡有 AI 共同作者、`Assisted-by`／`Generated-by` 尾行或「Generated with」字樣就拒絕（Linux kernel 2026-01 要求的 `Assisted-by` 已在 2026-10-14 取消，改成在 cover letter 寫清楚用了什麼工具；對方要求揭露時照對方的規定，不適用這支 hook）；人名照樣放行，錯誤訊息說明怎麼改；專案原本就有 commit-msg hook 時不覆蓋；`core.hooksPath` 指到共用或會被追蹤的目錄、或 hook 是 symlink 時不寫，回報 `CUSTOM_HOOKS_PATH` 或 `FOREIGN_HOOK`；機器上沒有能執行的 Python 3 時不擋 commit，也就不會檢查。不留痕跡的配置會一起裝。`--keep-ai-traces` 的配置與之後的更新都不動排除清單與 hook，只有從不留痕跡切回 keep 時，才移除這個模式加的那兩樣。排除清單在 Git worktree 之間共用。

### 修錯前後的證明

程式行為的錯，還沒改以前先讓程式看到它出錯，改完再證明它不見了：

```bash
agf check bug --says "餘額變成負的" --times 2000 -- ./bank
agf check bug --fixed 1 --cause "檢查餘額和扣錢之間，另一個人可以插進來" --how "加鎖以後，專門抓它的檢查不再報" --tests "make test"
```

結果是 `FIXED` 才能跟使用者說修好了，`tell_the_user` 就是要說的三行。偶爾才出現的錯，跑再多次也只能到 `NOT_PROVEN`（沒有再出現，還沒證明）；要用 `--witness` 登記一個每次都看得到它的檢查，而且要在修改以前登記。怎麼找這種檢查、教學內容寫錯怎麼做，見[修錯](../debugging.md)。

紀錄在 `.agf/bugs/`（給程式）和 `.ai/bugs/`（給人看，一個錯一頁），只留在這台電腦；被 Git 追蹤時不執行，因為裡面的命令可能是別人寫的。存起來的命令每次重跑以前，再給守衛看一次。還沒修好的錯會出現在交接頁的「現在」。平常修錯不一定要用這個命令，什麼時候值得用見[修錯](../debugging.md)。

Claude Code、Codex 和 OpenCode 說「修好了」，但這一輪沒有用它證明、`agf check run` 也沒有在現在的檔案上通過時，hook 會問一次是怎麼知道的；Antigravity 不把最後那段話交給 hook，只在 `agf start step` 寫了「修好了」時檢查。這個判斷只看字面，會漏掉換個說法的句子。

### 命令參數會留下紀錄

`agf check run` 的結果與可選紀錄包含完整命令參數，避免把密碼或權杖直接放進參數；工具不會自動辨識或遮罩秘密。

### 執行與檢查

`agf check run` 會真的執行傳入的程式，需在當次授權內。它用參數陣列，支援 `--max-chars`、`--encoding`、逾時與截斷回報；`.cmd/.bat` 需專用接線。品質 JSON 的 `{python}` 換成目前 interpreter；空檢查不能通過。

輸出太長被截斷時，`stdout`／`stderr` 只放開頭。命令失敗或逾時的話，另外用 `stdout_tail`／`stderr_tail` 放最後一段（最多 4,000 字，也不超過 `--max-chars`），因為錯誤訊息多半在最後面。`check` 也一樣。命令通過或輸出沒被截斷時，沒有這兩個欄位。

`--max-chars` 只限制回傳文字。需要限制原始輸出時，另用 `--max-output-bytes N`，限制 stdout、stderr 合計保存的 bytes；品質 JSON 的單項 check 也可設 `max_output_bytes`。超限會停止命令並回傳 FAIL、結果內 `exit_code: 125`，CLI 自身退出 1；逾時仍為 124。恰好等於上限且完整結束可通過。`capture_complete: false` 表示證據不完整，`process_exit_code` 保留子程序實際退出碼；`stdout_bytes`／`stderr_bytes` 只代表已保存量，不能當成原程式總輸出，無法取得長度時為 `null`。即使子程序已回 0，輸出超限或擷取失敗仍不能通過；命令已執行，不應只為補回輸出而重跑可能有副作用的操作。

未指定 byte 上限時會持續暫存輸出，大量輸出仍可能耗盡磁碟。兩種模式都等待父程序結束及 stdout／stderr 管線關閉；後代若繼續持有管線，會等到管線關閉或逾時，逾時回報不完整擷取。這不代表後代若自行關閉或重新導向管線，便已經結束。上限不涵蓋 metadata、程式自行寫檔、記憶體或網路，也不是程序隔離。POSIX 會嘗試清除 process group；Windows 在父程序先退出、後代仍持有管線時，會回報 `parent_exited_descendants_unknown` 與不完整擷取，不能保證清除後代。需要完整診斷時提高上限或縮小命令輸出，不為補記錄自動重跑有副作用的命令。

需要保存診斷時，可選 `agf check run --output-dir DIR`。路徑相對於呼叫 CLI 的目錄，不隨 `--cwd` 改變；目錄必須尚未存在，包含 symlink 在內的既有目的地一律拒絕。命令啟動前先建立並開啟三個檔案：`stdout.bin`、`stderr.bin` 保存已擷取 bytes，`result.json` 記錄退出碼、編碼、byte 數、摘要是否截斷及檔案路徑。超限、非零退出和逾時的輸出也會保存；未指定此選項時不留下額外紀錄。保存的內容沒有自動脫敏，依任務選擇本機位置與分享範圍。

POSIX 環境以 `0700` 建立最終保存目錄，不調整既有父目錄；其他平台依本機存取控制處理，這不是隔離或自動隱私保證。若命令完成後 metadata 保存失敗，回傳的 `evidence.metadata_saved` 為 false，並保留實際執行結果；命令的 PASS／FAIL 與紀錄是否存妥須分開看。先查原始輸出及當前狀態，不為補紀錄重跑已完成的寫入。啟動前的準備失敗可能留下新建目錄與空檔，錯誤會明示命令未啟動。

### 檢查的結果和很少跑的檢查

`check --profile periodic` 只跑在 `profiles` 裡寫了 `periodic` 的檢查，給很慢、平常不跑、卻最容易悄悄壞掉的檢查用：文件教讀者執行的示範、README 裡的命令、在新目錄從頭建置。`agf install template quality` 的範本附了這三種的例子，換成專案真的有的腳本，沒有的就刪掉。宣告一個階段完成或打 tag 之前，`full` 和 `periodic` 都跑一次。

`check` 的整體結果有四種。`PASS`：全部通過，而且跑的途中來源沒變。`FAIL`：至少一項失敗（退出碼 1）。`BLOCKED`：某一項的程式找不到，所以沒有跑，其他項照樣跑完；這不算通過，也不算失敗（退出碼 3）。`STALE`：開始與結束各記一次來源指紋（HEAD 加上已追蹤檔案的 staged 與 unstaged 差異的雜湊），兩次不同，表示結果不屬於同一個版本，要重跑（退出碼 1）。沒有追蹤的新檔不在指紋裡；不在 Git 裡時，`sources.available` 是 false。每一項可以寫 `proves`，說明通過代表什麼、不代表什麼，結果原樣帶出。`--report 路徑` 把整份結果另存成收據檔（覆蓋舊的），路徑相對於執行命令的目錄。工作目錄寫錯照舊在開跑前就報錯，因為那是設定錯誤，不是環境缺工具。
