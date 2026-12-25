# agf start

[回 8 個命令的總覽](../cli.md)

接著做：每個專案停在哪裡、留交接、記經驗。

```console
python scripts/agf.py start record --input examples/task.json --root . --output .agf/task.json
python scripts/agf.py start record-check .agf/task.json
```

<!-- agf commands: start (written by `python -m agf.commands`; do not edit) -->

## 命令和選項

### `agf start`

一次看完資料夾裡每個專案停在哪裡、什麼在等人

`agf start [FOLDER]`

| 選項 | 說明 |
|---|---|
| `FOLDER` | 專案，或放了好幾個專案的資料夾（預設：目前的資料夾） |

### `agf start handoff`

留交接：記下完成、正在做、下一步，和 Git 狀態

`agf start handoff`

| 選項 | 說明 |
|---|---|
| `--done DONE` | 做完的事，最好附 commit（可以重複） |
| `--doing DOING` | 正在做的事（可以重複） |
| `--next NEXT_STEPS` | 下一步，照順序（可以重複） |
| `--repo REPO` | 加上這個 Git 專案的分支、HEAD 和還沒提交的檔 |
| `--append APPEND` | 把這一段接到哪一份交接檔後面；還沒有就建一份 |
| `--risk RISKS` | 下一個 session 要知道的風險（可以重複） |

### `agf start tidy`

把交接檔的舊進度移到旁邊的檔，太長時用

`agf start tidy PATH`

| 選項 | 說明 |
|---|---|
| `PATH` | 交接檔 |
| `--keep KEEP` | 留下最新的幾筆（預設 5） |
| `--apply` | 真的做；沒寫就只列出會做什麼 |

### `agf start record`

記錄一個任務的範圍、決定和證據

`agf start record --input INPUT`

| 選項 | 說明 |
|---|---|
| `--input INPUT` | 寫著範圍、決定、證據的 JSON |
| `--output OUTPUT` | 把結果寫進這個檔 |
| `--root ROOT` | 專案資料夾（預設：目前的資料夾） |
| `--repo REPO` | 記下現在的 Git HEAD、已追蹤的差異和狀態 |

### `agf start record-check`

檢查任務紀錄有沒有缺欄位、過期

`agf start record-check PATH`

| 選項 | 說明 |
|---|---|
| `PATH` | 任務紀錄 |

### `agf start record-handoff`

從任務紀錄產生交接

`agf start record-handoff PATH`

| 選項 | 說明 |
|---|---|
| `PATH` | 任務紀錄 |
| `--output OUTPUT` | 把結果寫進這個檔 |

### `agf start lesson add`

記一筆經驗：同一件事卡兩次、被工具誤導、被糾正

`agf start lesson add --input INPUT`

| 選項 | 說明 |
|---|---|
| `--input INPUT` | 寫著 topics、context、evidence、suggestion 的 JSON |
| `--root ROOT` | 專案資料夾（預設：目前的資料夾） |
| `--same-as SAME_AS` | 同一件事又發生：把那一筆的次數加一，不新增 |
| `--distinct` | 只是看起來像某一筆；分開記 |

### `agf start lesson list`

還沒有決定的經驗，又發生過的排前面

`agf start lesson list`

| 選項 | 說明 |
|---|---|
| `--target TARGET` | 也讀這個專案自己的紀錄（可以重複；預設：目前的資料夾） |
| `--status {open,adopted,rejected,all}` | 只看這種狀態（預設：還沒決定的） |

### `agf start lesson collect`

把各專案的經驗收集到框架

`agf start lesson collect --target TARGET`

| 選項 | 說明 |
|---|---|
| `--target TARGET` | 要收集的專案 |
| `--apply` | 真的做；沒寫就只列出會做什麼 |

### `agf start lesson status`

決定一筆經驗採用或不採用

`agf start lesson status ID {open,adopted,rejected} --reason REASON`

| 選項 | 說明 |
|---|---|
| `ID` | 清單上的編號 |
| `{open,adopted,rejected}` | open 還沒決定、adopted 採用、rejected 不採用 |
| `--reason REASON` | 為什麼，用在哪裡 |

### `agf start lesson publish`

產生可以公開的經驗摘要

`agf start lesson publish ID`

| 選項 | 說明 |
|---|---|
| `ID` | 清單上的編號 |

<!-- agf commands: end -->

## 細節和踩過的坑

### 一次看完所有專案

```console
python scripts/agf.py start ~/src
```

給一個放了好幾個專案的資料夾（或直接給幾個專案），列出每個專案的分支、還沒提交的檔案、做完但還沒合併的分支、和遠端差幾個 commit、有遠端卻沒有授權檔、裝在裡面的框架規則是不是舊的，以及臨時授權到什麼時候。等人處理的事都在 `waiting`；合併會附一行可以直接貼的命令。

只讀不改，也不連網路，所以和遠端的差距是上次抓取時的數字。推送只給數字、不給命令：有些分支本來就只能留在這台電腦，Git 分不出來。

### 任務紀錄、檢查點與交接

Task 記錄可明列任何本地檔案，不依賴 Git。`verification`、`next_steps`、`boundaries` 是可選的字串陣列，分別保留已做／未做的驗證、下一步及操作範圍；驗證項目應寫實際時間與結果位置。`checks` 也是可選的字串陣列，寫接手者要自己執行的核對命令和預期結果；`agf start record-handoff` 把它放在最前面一節。工具自動加入的 UTC `recorded_at` 只代表建立紀錄的時間，不代表剛重跑過測試。換到另一個工具（OpenCode、Codex）接手時要的五項也在紀錄裡（2026-11-29 加的）：`task_id`（沒給就產生一個，例如 `T-20261129-1530-a1b2`）、`task_status`（todo、doing、blocked、review、done，預設 doing）、`done`、`risks`，以及 `changed_files`：有 `--repo` 時由 git 補上未 commit 的路徑，分支也一併記下。交接的開頭先寫任務編號與狀態。`agf start record-handoff .agf/task.json --output .agf/handoff.md` 會核對證據並產生交接；舊版 v1 紀錄仍可讀取，未記載的續接資訊不會自行補造。

每個里程碑都寫一份完整的 task 紀錄太重時，用 `agf start handoff`：只寫已完成、進行中、下一步三種，可重複；`--risk` 另外記下一個 session 要知道的風險。加 `--repo .` 會補上分支、HEAD 與未 commit 的路徑，這些由程式收集，不靠記憶；加 `--append <交接檔>` 會把一段「檢查點」接在那個檔案的最後，不改動其他內容；還沒有那個檔就建一個。例如：

```console
python scripts/agf.py start handoff --done "parse() 完成（a1b2c3d）" --doing "format()" --next "跑 format 的測試" --repo . --append HANDOFF.md
```

檢查點只會往後加，接手的人每次都要整份讀完。`agf start tidy HANDOFF.md` 列出可以收走幾個，加 `--apply` 把舊的移到旁邊的 `HANDOFF-archive.md`，只留最新的 5 個（`--keep` 可以改），其他內容一個字都不動。超過 10 個時，`agf start handoff` 和 `agf check framework` 會提醒。

只有選用 `--repo` 才保存 Git 身分；SVN revision 或其他版本條件可用原生命令取得並列為證據。hash 相同只是檔案身分檢查，接手仍需讀來源及目前變更。`git summary/scope` 維持 Git 專用，不包裝成通用版本控制 API。

Git 狀態無法可靠解碼為 UTF-8 時，交接紀錄會報錯，不將替代字元當成原始路徑。`git summary/scope` 和 `agf start record --repo` 會執行本機 Git：雖然 diff 已停用 textconv／external diff，Git 仍可能依本機設定啟動 clean filter（將工作檔轉換後再交給 Git 的外部程式）。對不可信的工作目錄或 Git 設定應先審查、使用適當隔離；這些命令不是 sandbox。停用文字轉換後，較早記錄的 Git 狀態雜湊可能改變；先檢查實際差異，再決定是否重新記錄交接。

### 踩過的坑

```console
python scripts/agf.py start lesson add --input lesson.json --root .
python scripts/agf.py start lesson list --target .
python scripts/agf.py start lesson collect --target . --apply
python scripts/agf.py start lesson status L-20261222-1257-40cc adopted --reason "寫進 practices"
```

`add` 把一次經驗記在專案的 `.agf/lessons/`；`collect` 收到只在這台電腦的共用資料夾；`status` 記下採用或不採用和理由，只改共用資料夾那一份。`list` 列出還沒決定的，重複發生的排前面，讀不懂的紀錄列在 `damaged`；`collected` 是 `false` 的要先 `collect` 才能記決定。改框架之前先看一次 `list`，才不會漏掉。
