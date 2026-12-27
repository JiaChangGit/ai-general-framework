# agf start

[回 8 個命令的總覽](../cli.md)

接著做：每個專案停在哪裡、留交接、記經驗。

```console
python scripts/agf.py start
python scripts/agf.py start step --root ../my-project
```

<!-- agf commands: start (written by `python -m agf.commands`; do not edit) -->

## 命令和選項

### `agf start`

一次看完資料夾裡每個專案停在哪裡、什麼在等人

`agf start [FOLDER]`

| 選項 | 說明 |
|---|---|
| `FOLDER` | 專案，或放了好幾個專案的資料夾（預設：目前的資料夾） |

### `agf start step`

每做完一步記一次，改寫新對話先讀的那一頁；不加選項就看那一頁

`agf start step`

| 選項 | 說明 |
|---|---|
| `--done DONE` | 這一步做了什麼（可以重複） |
| `--why WHY` | 做了什麼決定、為什麼（可以重複） |
| `--next NEXT_STEPS` | 接著做什麼，照順序（可以重複）；取代之前寫的 |
| `--wait WAIT` | 只有使用者能決定或能做的事（可以重複）；會一直留在那一頁，直到他答了 |
| `--answered NUMBER` | 使用者已經決定的那一件的編號（可以重複） |
| `--root ROOT` | 專案資料夾（預設：目前的資料夾） |

### `agf start pack`

換電腦：把喜好、習慣和交接打包成一個檔，自己帶過去

`agf start pack [FOLDER]`

| 選項 | 說明 |
|---|---|
| `FOLDER` | 一個專案，或放了好幾個專案的資料夾（預設：目前的資料夾） |
| `--output FILE` | 要寫的檔（預設：放在家目錄，檔名有日期） |
| `--apply` | 真的做；沒寫就只列出會做什麼 |

### `agf start unpack`

在新電腦打開；已經有的不會蓋掉

`agf start unpack FILE [FOLDER]`

| 選項 | 說明 |
|---|---|
| `FILE` | `agf start pack` 做的那個檔 |
| `FOLDER` | 一個專案，或放了好幾個專案的資料夾（預設：目前的資料夾） |
| `--apply` | 真的做；沒寫就只列出會做什麼 |

### `agf start tidy`

把交接檔的舊進度移到旁邊的檔，太長時用

`agf start tidy PATH`

| 選項 | 說明 |
|---|---|
| `PATH` | 交接檔 |
| `--keep KEEP` | 留下最新的幾筆（預設 5） |
| `--apply` | 真的做；沒寫就只列出會做什麼 |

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

### 每做完一步就記

每做完一步，用 `agf start step`。例如：

```bash
agf start step --done "看板加上記憶體用量" --why "用長條，因為要一眼看懂" --next "第五課：中斷"
```

它把這一步存進 `.agf/steps.jsonl`，再改寫交接檔裡「現在」那一段：停在哪、接著做什麼、在等使用者什麼、為什麼這樣決定。那一段只留最近的，所以不會越來越長；交接檔的其他部分不動。改了哪些檔、最後一次檢查有沒有過，由程式查，AI 不用自己寫；檢查要用 `agf check run -- 命令` 跑，程式才看得到。

- 寫在哪裡：依序找 `.ai/HANDOFF.md`、`HANDOFF.md`、`docs/HANDOFF.md`，都沒有就建 `.ai/HANDOFF.md`。Git 有追蹤的交接檔不寫，因為裡面可能有不能公開的事；連 `.ai/HANDOFF.md` 都被追蹤時，寫到 `.agf/HANDOFF.md`。
- `--wait` 記只有使用者能決定的事，會一直留著，直到用 `--answered 編號` 說他答了。
- 每一條最多 240 個字元；像金鑰的內容不記。
- 安裝 AGF 時，會替 Claude Code、Codex、Antigravity、OpenCode 各寫一份專案設定（`.claude/settings.json`、`.codex/hooks.json`、`.agents/hooks.json`、`opencode.json`）。新對話一開始就拿到那一頁，先說三行、等使用者點頭，在那之前只能看檔案，改檔案的工具和不是單純讀取的 shell 命令會被擋；一輪結束時改過檔案卻沒有記，會被要求補一次。已經有設定檔的專案不改，安裝結果會說哪一家沒有接上、要加哪一段。裝好以後設定檔被你或 Claude Code 改過，就算你的：更新和移除 AGF 都不再動它。OpenCode 用外掛做同樣的事；用 `opencode run` 只跑一次時，漏記交接的那個提醒來不及出現。Codex 要在畫面上信任過這個 hook 才會執行。
- `.agf/steps.json` 可以寫三件事：`page`（換一個交接檔）、`repos`（一個資料夾管好幾個專案時，要看哪些）、`"hooks": "off"`（關掉）。沒有人在旁邊的自動執行，設環境變數 `AGF_UNATTENDED=1`，就不等點頭。

2026-12-26 以前的交接檔裡可能有很多「檢查點」。`agf start tidy HANDOFF.md` 列出可以收走幾個，加 `--apply` 把舊的移到旁邊的 `HANDOFF-archive.md`，只留最新的 5 個（`--keep` 可以改），其他內容一個字都不動。

### 踩過的坑

```console
python scripts/agf.py start lesson add --input lesson.json --root .
python scripts/agf.py start lesson list --target .
python scripts/agf.py start lesson collect --target . --apply
python scripts/agf.py start lesson status L-20261222-1257-40cc adopted --reason "寫進 practices"
```

`add` 把一次經驗記在專案的 `.agf/lessons/`；`collect` 收到只在這台電腦的共用資料夾；`status` 記下採用或不採用和理由，只改共用資料夾那一份。`list` 列出還沒決定的，重複發生的排前面，讀不懂的紀錄列在 `damaged`；`collected` 是 `false` 的要先 `collect` 才能記決定。改框架之前先看一次 `list`，才不會漏掉。
