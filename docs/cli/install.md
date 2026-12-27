# agf install

[回 8 個命令的總覽](../cli.md)

把 AGF 裝進專案、加裝一包、比較新版、移除。

<!-- agf commands: start (written by `python -m agf.commands`; do not edit) -->

## 命令和選項

### `agf install`

裝進專案；已經裝了就比較新舊，答應才更新

`agf install [FOLDER]`

| 選項 | 說明 |
|---|---|
| `FOLDER` | 專案資料夾（預設：目前的資料夾） |
| `--yes, --apply` | 真的寫入；沒寫、也沒有人在終端機可以問時，只回問題 |
| `--product PACK` | 自己選哪幾包，不看檔案猜（可以重複） |
| `--add PACK` | 在已經裝好的專案加一包，其他都不動（可以重複） |
| `--remove PACK` | 拿掉一包，其他都不動（可以重複） |
| `--host {codex,claude,gemini,opencode}` | 只接這幾個 AI 工具（預設：這台電腦找得到的都接） |
| `--skill SKILL` | 也裝這個 skill（可以重複） |
| `--data-mode {personal,commercial,off}` | agf ask 可以送什麼；commercial 還會提醒每一樣東西的授權 |
| `--standard {loose,strict}` | loose（鬆，預設）或 strict（嚴）：誰可以看沒公開的檔、可以上哪些網站、每一樣授權都先問 |
| `--readers {claude,codex,gemini,local}` | 嚴：誰可以看沒公開的檔；local 是公司自己的模型（可以重複） |
| `--model-host COMPUTER` | 嚴，和 --readers local 一起用：公司的模型在哪一台電腦（可以重複） |
| `--web {all,except,only,none}` | 嚴：all 都可以、except 擋掉列出的、only 只開放列出的、none 都不可以 |
| `--site SITE` | 嚴，和 --web except 或 only 一起用：一個網站和它底下的；search 是網路搜尋（可以重複） |
| `--keep-ai-traces` | 讓 AI 工具的檔進 Git |
| `--guard, --no-guard` | 也接上守衛，或不要問；它會改 AI 工具的個人設定，影響所有專案 |
| `--source SOURCE` | 框架的資料夾；預設是這一份，或專案紀錄的那一份 |

### `agf install status`

裝了什麼，檔案有沒有被改過、規則有沒有接上

`agf install status`

| 選項 | 說明 |
|---|---|
| `--target TARGET` | 專案資料夾（預設：目前的資料夾） |
| `--source SOURCE` | 框架的資料夾；預設是現在這一份，或紀錄的來源 |
| `--host {codex,claude,gemini,opencode}` | 要接哪個 AI 工具，可以重複；預設是紀錄的，或 opencode |
| `--skill SKILL` | 只裝寫出來的 skill（可以重複）。新專案預設不裝；更新時保留原本選的，退役的除外 |
| `--tools {shared,copy}` | shared：共用一份框架（新裝的預設）；copy：把工具複製進專案，離線也能用。更新時照紀錄的，除非在這裡寫明 |
| `--module MODULE` | 用名稱裝模組（可以重複）：內建的，或審查過的第三方模組 |
| `--accept-warn MODULE` | 審查有警告的第三方模組也要裝（可以重複） |
| `--apply` | 照預覽的計畫寫入（plan 和 status 永遠只讀） |
| `--data-mode {personal,commercial,off}` | agf ask 可以送什麼：personal 公開和專案的資料（新專案）；commercial 只送公開資料，專案資料只給備援的 Claude；off 都不送 |
| `--keep-ai-traces` | 不排除 AI 工具的檔，也不加「不留痕跡」的規則（新裝的預設會排除） |
| `--exclude-ai-traces` | 用 .git/info/exclude 讓 Git 看不到 AI 工具的檔，並加上「不留痕跡」的規則 |

### `agf install plan`

列出會寫哪些檔，不寫

`agf install plan`

選項和 `agf install status` 相同。

### `agf install exact`

每個選項都自己寫清楚的安裝，不猜

`agf install exact`

選項和 `agf install status` 相同。

### `agf install update`

照紀錄的選擇更新，每個選項可以自己寫

`agf install update`

選項和 `agf install status` 相同。

### `agf install rollback`

退回上一次安裝或更新之前

`agf install rollback`

選項和 `agf install status` 相同。

### `agf install remove`

拿掉一個 skill，你改過的檔留著

`agf install remove`

選項和 `agf install status` 相同。

### `agf install uninstall`

移除整個 AGF，你改過的檔留著並列出

`agf install uninstall`

| 選項 | 說明 |
|---|---|
| `--computer` | 把整台電腦的 AGF 都移除：每個專案、守衛、下載的工具和執行狀態；你的紀錄會問一次 |
| `--records {keep,delete}` | 和 --computer 一起用：交接、喜好、經驗和備份要留（keep）還是刪（delete）；沒說就留 |
| `--target TARGET` | 專案資料夾（預設：目前的資料夾） |
| `--source SOURCE` | 框架的資料夾；預設是現在這一份，或紀錄的來源 |
| `--host {codex,claude,gemini,opencode}` | 要接哪個 AI 工具，可以重複；預設是紀錄的，或 opencode |
| `--skill SKILL` | 只裝寫出來的 skill（可以重複）。新專案預設不裝；更新時保留原本選的，退役的除外 |
| `--tools {shared,copy}` | shared：共用一份框架（新裝的預設）；copy：把工具複製進專案，離線也能用。更新時照紀錄的，除非在這裡寫明 |
| `--module MODULE` | 用名稱裝模組（可以重複）：內建的，或審查過的第三方模組 |
| `--accept-warn MODULE` | 審查有警告的第三方模組也要裝（可以重複） |
| `--apply` | 照預覽的計畫寫入（plan 和 status 永遠只讀） |
| `--data-mode {personal,commercial,off}` | agf ask 可以送什麼：personal 公開和專案的資料（新專案）；commercial 只送公開資料，專案資料只給備援的 Claude；off 都不送 |
| `--keep-ai-traces` | 不排除 AI 工具的檔，也不加「不留痕跡」的規則（新裝的預設會排除） |
| `--exclude-ai-traces` | 用 .git/info/exclude 讓 Git 看不到 AI 工具的檔，並加上「不留痕跡」的規則 |

### `agf install module list`

列出每個模組、權限和常駐文字的大小

`agf install module list`

| 選項 | 說明 |
|---|---|
| `--source SOURCE` | 框架的資料夾；預設是現在這一份 |

### `agf install module show`

一個模組的完整內容

`agf install module show NAME`

| 選項 | 說明 |
|---|---|
| `NAME` | 名稱 |
| `--source SOURCE` | 框架的資料夾；預設是現在這一份 |

### `agf install module vet`

審查別人的 skill：固定版本、掃描、隔離試跑

`agf install module vet PATH`

| 選項 | 說明 |
|---|---|
| `PATH` | 已經下載好的第三方 skill 或模組的資料夾 |
| `--skill SKILL` | 沒有 module.json 時：只審查和記錄這幾個 skill（可以重複） |
| `--name NAME` | 沒有 module.json 時：要記錄的模組名稱（預設：外掛資料裡的名稱，或資料夾名稱） |
| `--apply` | 真的做；沒寫就只列出會做什麼 |
| `--pull` | 下載還沒有的掃描器映像檔（會連網） |

### `agf install module approve`

記錄有人看過第三方模組裡會執行的檔

`agf install module approve NAME --by BY`

| 選項 | 說明 |
|---|---|
| `NAME` | 名稱 |
| `--by BY` | 誰看過這些檔 |
| `--apply` | 真的做；沒寫就只列出會做什麼 |

### `agf install module verify`

重新核對第三方模組的雜湊

`agf install module verify [NAME]`

| 選項 | 說明 |
|---|---|
| `NAME` | 名稱 |
| `--apply` | 真的做；沒寫就只列出會做什麼 |

### `agf install profile show`

目前生效的個人與專案習慣

`agf install profile show`

| 選項 | 說明 |
|---|---|
| `--root ROOT` | 專案資料夾（預設：目前的資料夾） |
| `--user USER` | 改用另一份個人設定檔 |
| `--project PROJECT` | 改用另一份專案設定檔 |
| `--no-user` | 不看個人設定 |
| `--no-owner` | 不看框架擁有者公開的偏好 |
| `--work WORK` | 加上這類工作的習慣，例如 spec-teaching |

### `agf install profile note`

記下使用者的一個要求，確認前不生效

`agf install profile note TEXT --layer {framework,personal,project}`

| 選項 | 說明 |
|---|---|
| `TEXT` | 使用者的要求，用原話 |
| `--layer {framework,personal,project}` | framework：對大家都有用，該改框架；personal：這個使用者的習慣，留在他的電腦，不是通用的就分工作種類；project：只限這個專案 |
| `--work WORK` | 配合 --layer personal：屬於哪一類工作 |
| `--why WHY` | 使用者說這句話時發生了什麼事 |
| `--user USER` | 改用另一份個人設定檔 |

### `agf install profile pending`

還在等使用者確認的要求

`agf install profile pending`

| 選項 | 說明 |
|---|---|
| `--user USER` | 改用另一份個人設定檔 |

### `agf install profile accept`

使用者確認了，留下

`agf install profile accept IDS ...`

| 選項 | 說明 |
|---|---|
| `IDS` | 清單上的編號（可以寫好幾個） |
| `--user USER` | 改用另一份個人設定檔 |
| `--root ROOT` | 專案資料夾（預設：目前的資料夾） |
| `--layer {personal,project}` | 使用者選的層和記下的不同 |
| `--work WORK` | 留在這一類工作底下 |
| `--apply` | 真的做；沒寫就只列出會做什麼 |

### `agf install profile drop`

使用者沒有確認，忘掉

`agf install profile drop IDS ...`

| 選項 | 說明 |
|---|---|
| `IDS` | 清單上的編號（可以寫好幾個） |
| `--user USER` | 改用另一份個人設定檔 |
| `--root ROOT` | 專案資料夾（預設：目前的資料夾） |
| `--apply` | 真的做；沒寫就只列出會做什麼 |

### `agf install profile init`

建立一份個人設定檔

`agf install profile init`

| 選項 | 說明 |
|---|---|
| `--output OUTPUT` | 把結果寫進這個檔 |
| `--from-file FROM_FILE` | 從這個檔開始 |
| `--apply` | 真的做；沒寫就只列出會做什麼 |

### `agf install guard`

接上或拿掉守衛；影響這台電腦的所有專案

`agf install guard`

| 選項 | 說明 |
|---|---|
| `--host {codex,claude,gemini,opencode}` | 只處理這個 AI 工具（可以重複；預設：這台電腦找得到的都處理） |
| `--guard-config FILE` | 給守衛用：寫著要保護哪些資料夾的 JSON 檔 |
| `--remove` | 把守衛拿掉 |
| `--apply` | 真的做；沒寫就只列出會做什麼 |

### `agf install templates`

列出可以拿來用的範本

`agf install templates`

### `agf install template`

印出或寫出一份範本，例如守衛的設定

`agf install template {github-actions,gitlab-ci,profile,quality,quality-framework,permissions,claude-permissions,dockerfile,dockerfile-ignore,docker-compose,dockerignore,k8s-job,gdb,qemu-gdb,bug-record,project-rules,spec,spec-architecture,spec-change,opencode-plugin,git-hook-runner,claude-guard-hook,claude-guard-settings,claude-sandbox-settings,srt-settings,cc-safety-net-policy,codex-guard-hooks,antigravity-guard-hooks,opencode-guard-plugin,agf-grant,pre-commit,vale-config}`

| 選項 | 說明 |
|---|---|
| `{github-actions,gitlab-ci,profile,quality,quality-framework,permissions,claude-permissions,dockerfile,dockerfile-ignore,docker-compose,dockerignore,k8s-job,gdb,qemu-gdb,bug-record,project-rules,spec,spec-architecture,spec-change,opencode-plugin,git-hook-runner,claude-guard-hook,claude-guard-settings,claude-sandbox-settings,srt-settings,cc-safety-net-policy,codex-guard-hooks,antigravity-guard-hooks,opencode-guard-plugin,agf-grant,pre-commit,vale-config}` | 哪一份範本；agf install templates 會列出來 |
| `--output OUTPUT` | 把結果寫進這個檔 |
| `--guard-config FILE` | 給守衛用：寫著要保護哪些資料夾的 JSON 檔 |
| `--apply` | 真的做；沒寫就只列出會做什麼 |

### `agf install hook`

產生 Git 或 AI 工具的 hook

`agf install hook`

| 選項 | 說明 |
|---|---|
| `--target TARGET` | 專案資料夾（預設：目前的資料夾） |
| `--kind {git,ai}` | git：commit 之前；ai：在 AI 工具裡 |
| `--host {codex,claude,gemini,opencode}` | 哪一個 AI 工具 |
| `--config CONFIG` | 設定檔 |
| `--apply` | 真的做；沒寫就只列出會做什麼 |

<!-- agf commands: end -->

其他：[第三方模組](third-party.md)、[hooks、守衛與範本](hooks.md)。

## 細節和踩過的坑

### 裝進專案

```console
python scripts/agf.py install ../my-project
python scripts/agf.py install ../my-project --yes
python scripts/agf.py install ../my-project --add web
python scripts/agf.py install ../my-project --remove web
```

第一次執行時，它看專案裡的檔名猜是哪一類產品，找出這台電腦上的 AI 工具，列出會裝什麼，再問一次。在終端機按 Enter 就裝；由程式或 AI 呼叫時只回問題（`status` 是 `ASK`），加 `--yes` 才寫。

| 包 | 什麼時候裝 | 內容 |
|---|---|---|
| 核心 | 每個專案 | 規則、做事流程、交接、授權、工具 |
| `firmware` 韌體與系統程式 | 看到組語、linker script、C、裝置樹這類檔 | 照規格寫程式、找當機的原因、寫 kernel 模組、看懂大型程式、讀規格 |
| `web` 網頁、App 與部署 | 看到 HTML、CSS、`package.json`、Dockerfile | 畫面檢查、資料與後端、部署、聊天機器人的安全邊界 |
| `teaching` 教學與讀規格 | 看到 `tutorial/`、`lessons/`、notebook | 帶人讀程式和規格、教學頁的格式 |
| `creative` 影片、小說與音樂 | 看到字幕、樂譜、`film.json`、章節 | 工具與授權、做的順序、像不像 AI 做的 |
| `other-models` 別家的模型 | 開工的模型不是 Claude，或要交給別家時 | 每一家實際試過的注意事項；資料模式是 `off` 以外時會一起裝 |
| `adopt-open-source` 採用開源工具 | 要加第三方的東西時；商用專案一開始就裝 | 安全與授權的檢查 |

- **猜的原則**：看到一個符合的檔就裝那一包；一個都看不出來時，四種產品的包都裝。多裝只是規則裡的一行不同，少裝會讓成品變差。`--product 名稱` 自己指定，可以重複。別人的程式和編譯結果（`node_modules/`、`vendor/`、`build/`…）不看。
- **做到一半工作變了**：常駐規則最後有一張表，AI 改檔之前對照這次的工作，缺哪一包就自己執行 `--add`，跟你說一行。它只動那一包：就算框架有新版，其他檔案維持原樣。
- **你自己的 `AGENTS.md`、`CLAUDE.md` 不會改**。每一家另外讀一個 Git 看不到的檔：Claude Code 是 `.claude/rules/agf.md`，Codex 是 `AGENTS.override.md`，Antigravity 是 `.agents/rules/agf.md`，OpenCode 是 `opencode.json`。同名的檔已經存在時不動它，改成提醒你自己加一行。
- **新版**：不會自己更新。已經裝過的專案再執行一次 `agf install`，會比對新舊、列出影響哪些部分（每次對話都會讀的規則改了什麼、哪幾份指引的哪一節），附上建議：安全規則改了建議現在更新，只改了指引就不急。答應才改；`agf install rollback` 可以退回去。提交前的 `agf check traces`、`agf start` 和 `agf install status` 會用一行提醒有新版。
- **會不會送東西給別家**：預設允許（`personal`），安裝時會特別寫明送什麼、不送什麼。不要就加 `--data-mode off`，之後 AI 自己加裝 `other-models` 也不會打開它。商用產品加 `--data-mode commercial`，比較嚴格，見 [agf ask](ask.md)。
- `--host`、`--skill`、`--data-mode`、`--keep-ai-traces`、`--source` 的意思見上面的選項表；沒寫 `--host` 時，接上這台電腦找得到的每一個 AI 工具。

每個選擇都想自己寫清楚時，用 `agf install plan` 和 `agf install exact`。

### 更新、移除與偏好

```console
python scripts/agf.py check tools --root ../my-project
python scripts/agf.py install plan --target ../my-project --skill review-sql
python scripts/agf.py install exact --target ../my-project --skill review-sql --apply
python scripts/agf.py install update --target ../my-project --tools copy
python scripts/agf.py install status --target ../my-project
python scripts/agf.py install remove --target ../my-project --skill review-sql --apply
python scripts/agf.py install uninstall --target ../my-project --apply
python scripts/agf.py install profile show --no-user
```

`agf install remove --skill 名稱` 拿掉裝過的 skill（可以重複寫 `--skill`），內建和第三方的都可以；`agf install uninstall` 拿掉整個框架。兩個都是先預覽，加 `--apply` 才做：

- 只刪框架裝的、和 manifest 記的雜湊相同的檔；你改過的檔保留、列在 `kept_changed`，之後不再受管理。
- `remove` 是少了這些 skill 的一次 update：存快照，`agf install rollback --apply` 可以回復；之後的 update 不會再裝回來。第三方模組帶了好幾個 skill 時，要一起拿掉，或重新 vet、只選要留的。
- `uninstall` 也拿掉 manifest、`.agf/history/`，以及「不留 AI 痕跡」寫的 `.git/info/exclude` 那一段與 commit-msg hook；`.agf/` 裡你自己的檔（例如 `lessons/`、`policy.json`）留著。刪之前先複製到 `~/.local/share/agf/backups/`，`agf safe restore <備份> --apply` 可以放回去（要那個專案的 delete 授權，或自己複製回去）。hook 與 `.git/info/exclude` 的副本放在備份的 `git/`，restore 不寫進 `.git`，要的話用 `agf check traces exclude --apply`、`agf check traces hook --apply` 寫回。你自己的入口檔（例如 `AGENTS.md`）還寫著 `.agf/managed` 時，結果會提醒你刪那一行。
- guard：AI 在目標專案執行這兩個命令的 `--apply`，要有那個專案的 delete 授權；你自己在終端機執行不受影響。

`agf check tools` 除了 PATH，也找已知的個人安裝位置：`~/.opencode/bin/opencode`、`~/.local/bin/claude`、`~/.claude/local/claude`；在 WSL 裡另找 Windows 那邊的 `codex.exe`（`/mnt/c/Users/*/AppData/Local/OpenAI/Codex/bin/*/`，新的在前）與 `opencode.exe`。找到的列在 `installs`，`found` 表示有沒有找到；舊欄位 `executable`、`available_on_path` 仍只代表 PATH。從 WSL 找到的 Windows 程式要經由 WSL interop 執行，傳給它的路徑要先用 `wslpath -w` 轉。這些都不執行，`agf check tools` 只找執行檔及明確提供目錄的管理資料標記；不驗證登入或 repository 有效性，也不從安裝了 gh／glab 推定專案平台。自管 GitLab、企業 GitHub 與 SVN 的實際連線由原生工具和當次任務處理。

新配置預設不額外選 skills、共用工具。`--tools copy` 才帶工具副本。舊 manifest 沒有模式欄位時視為 copy；更新沿用選擇，明確指定才改。更新會列出來源已移除的受管理 skill，套用前保留 drift、未受管理檔與回復檢查；沒有永久別名或中央專案登錄服務。

偏好來源依序為框架預設、框架擁有者公開的偏好（`profiles/owner.json`）、使用者設定、專案 `.agf/profile.json`，較近的物件逐層合併，清單取代。`owner.json` 放在公開的 repo，只能有 `language`、`coding`、`writing`、`tools`、`workflow` 這幾個鍵（寫程式、寫作與語氣、工具與模型、工作流程四類）；讀取與 `agf check package` 時檢查裡面不能有 email、家目錄路徑或像 token 的字串。2026-12-15 起 `owner.json` 是空的：作者自己的習慣移到作者電腦上的使用者設定，別人裝的時候不會套到。`--no-owner` 跳過這一層。Windows 使用者路徑為 `%APPDATA%/ai-general-framework/profile.json`；Linux 為 `${XDG_CONFIG_HOME:-~/.config}/ai-general-framework/profile.json`。可明示 `--user`／`--project`；`agf install profile init --output PATH` 先預覽，`--apply` 才建立且不覆寫。個人偏好不授予工具權限。

使用者設定可以多一個 `rules`：最多 30 句、每句一行、最多 400 字、沒有控制字元的工作習慣，例如回答用的語言、哪些操作要當次另外授權。`agf install exact`、`update` 把它們附在專案規則最後一段「使用者自己的設定」，結果的 `notices` 寫明加了幾句、從哪個檔來；格式不對就報錯、什麼都不寫。這些句子只在你的機器上，不進公開的框架；但會寫進專案的 `project-rules.md`，專案若追蹤 `.agf/`，它們也會跟著進版本庫。

Manifest 是記錄受管理檔案、來源和模式的清單。`status` 分別顯示檔案是否被本地修改，以及工具入口是否仍可讀；檔案乾淨不代表已刪除的共享來源還能使用。工具入口可讀也不等於原生工具已登入或通過功能驗證。

### 模組、lock 與政策

```console
python scripts/agf.py install module list
python scripts/agf.py install module show review-sql
```

框架的內容分成模組，定義在 `modules/<名稱>/module.json`：`basic`（常駐規則、`agf-cli.md`、6 份指引與 tools，每個專案都裝）、上面那六包（`module.json` 裡的 `pack` 寫名稱、什麼時候需要、看到哪些檔就算；`project` 用 `--module 名稱` 裝）、`no-ai-traces`（由 `--exclude-ai-traces` 開啟）、每個 skill 各一個模組（名稱和 skill 相同，`--skill` 選了才裝）。`agf install module list` 列出每個模組的內容、宣告的權限、成熟度與常駐文字的大小（`resident_bytes`：宿主每個 session 都會載入的來源文字，也就是規則樣板加上 skill 描述）。copy 模式的工具副本也帶 `modules/` 與 `profiles/`，在專案裡看得到這些定義；副本沒有 skill 與指引的來源，不能拿來配置別的專案。

0.3.0 起 manifest 是 schema 2：多記 `modules`，每個檔不再記 `source_root`。`source` 照舊留在 manifest，因為之前裝的 Git hook 與 OpenCode plugin 每次執行都讀它。0.3.0 讀得懂 schema 1：`status` 會寫 `migration_needed`，下一次 `agf install update --apply` 就升級，再 `rollback --apply` 會回到升級前的位元組。0.2.0 讀不懂 schema 2，升級過的專案要用 0.3.0 以後的 agf。

`.agf/agf.lock` 只記和機器無關的內容：agf 版本，以及每個模組的版本、檔案數與內容雜湊。shared 模式的 `agf-cli.md` 寫著本機的 checkout 路徑，不算進雜湊；常駐規則裡加裝用的那行命令也先換成同一個寫法再算，所以同一份框架內容在不同機器上得到一樣的 lock。lock 本身是受管理的檔，手改會列在 drift。不留 AI 痕跡的專案把 `.agf/` 排除在 Git 外，lock 不會跟著 repo 走，只能在本機檢查。

專案可以放 `.agf/policy.json` 擋掉某些權限，例如 `{"version": 1, "deny": ["network"]}`。權限有 `project_files`、`git_metadata`、`network`、`run_commands`、`read_secrets`，意思寫在 `agf install module show` 的結果裡。`plan`、`install`、`update` 會拿政策和要啟用的模組宣告的權限比對；`rollback` 也一樣，比的是要還原回去的那組模組。有衝突時預覽的退出碼是 5（同時有 drift 時也是 5），加 `--apply` 也不寫任何受管理的檔，退出碼 5。`basic` 宣告了 `project_files`、`network`、`run_commands`（agf 的工具在被要求時會寫檔、連網、執行命令），所以擋掉其中任何一個，整個框架都裝不了。宣告是模組自己寫的，只在這幾個操作時比對，工具執行時沒有任何機制擋；agf 也不會改這個檔。

來源裡還有某個已安裝的 skill、卻沒有它的 `module.json` 時，`update` 直接報錯，不會把它當成退役而刪掉。

`agf install exact`、`update`、`rollback` 與政策擋下時，各在 `.agf/history/events.jsonl` 加一行：UTC 時間、事件、交易 ID、模組、agf 版本，不含路徑。它和回復快照一樣放在 `history`，不在 rollback 的範圍內。時間會透露工作的時段，`.agf/` 進版本庫的專案要留意。

rollback 會移除那次交易新建、還原後變空的目錄；schema 1 的快照沒有這項紀錄，只還原檔案。
