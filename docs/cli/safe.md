# agf safe

[回 8 個命令的總覽](../cli.md)

推送、刪除、會丟掉東西的 Git 命令：先備份再做。

```console
python scripts/agf.py safe scan --root ../some-checkout --third-party
```

<!-- agf commands: start (written by `python -m agf.commands`; do not edit) -->

## 命令和選項

### `agf safe push`

掃密鑰、備份遠端，再 push、開 PR 或發行

`agf safe push -- COMMAND`

| 選項 | 說明 |
|---|---|
| `--repo REPO` | Git 專案的資料夾（預設：目前的資料夾） |
| `--apply` | 真的做；沒寫就只列出會做什麼 |
| `-- COMMAND` | 寫在 -- 後面：git push、gh pr create、gh pr merge 或 gh release create |

### `agf safe git`

備份後執行會丟掉修改的 Git 命令

`agf safe git -- COMMAND`

| 選項 | 說明 |
|---|---|
| `--repo REPO` | Git 專案的資料夾（預設：目前的資料夾） |
| `--apply` | 真的做；沒寫就只列出會做什麼 |
| `-- COMMAND` | 寫在 -- 後面：會丟掉修改的 Git 命令 |

### `agf safe delete`

備份後刪除專案裡的檔案

`agf safe delete PATHS ...`

| 選項 | 說明 |
|---|---|
| `PATHS` | 要刪的檔案或資料夾 |
| `--apply` | 真的做；沒寫就只列出會做什麼 |

### `agf safe backups`

列出備份

`agf safe backups`

### `agf safe restore`

從備份放回去

`agf safe restore BACKUP`

| 選項 | 說明 |
|---|---|
| `BACKUP` | 哪一份備份，照 agf safe backups 列的寫 |
| `--apply` | 真的做；沒寫就只列出會做什麼 |

### `agf safe prune`

清掉過期的備份

`agf safe prune`

| 選項 | 說明 |
|---|---|
| `--apply` | 真的做；沒寫就只列出會做什麼 |

### `agf safe scan`

用固定版本的掃描器檢查一個資料夾

`agf safe scan`

| 選項 | 說明 |
|---|---|
| `--root ROOT` | 要檢查的資料夾 |
| `--tool {gitleaks,trivy,semgrep,zizmor}` | 用哪個掃描器，可以重複；預設是用得上的全部 |
| `--third-party` | 有掃描器沒跑成，就算不通過 |
| `--history` | Gitleaks 看 Git 的歷史，不看現在的檔案 |
| `--pull` | 下載還沒有的映像檔（會連網） |

<!-- agf commands: end -->

## 細節和踩過的坑

### 掃描與第三方模組

什麼情況要做到哪一級檢查、授權怎麼判斷，見[資安流程](../details/security-process.md)；這裡只說明命令。

`agf safe scan` 用 Docker 跑 `adapters/scanners.json` 列的掃描器：Gitleaks（祕密；`--history` 改讀 Git 歷史）、Trivy（祕密、設定錯誤與相依套件的已知漏洞；嚴重度 HIGH 以上是 WARNING）、Semgrep（程式樣式，會列出它解析不了、所以沒掃到的檔）、Zizmor（GitHub Actions）。映像檔都用 digest 固定，本機沒有就不跑，加 `--pull` 才下載。Trivy 與 Semgrep 要上網抓規則，不會送出被掃的檔；Gitleaks 與 Zizmor 斷網跑。結果分 PASS、INFO（只是註記）、WARNING（可以接受但要記下的風險）、BLOCK（重大風險，不能裝），BLOCK 時退出碼 1；不確定的重大風險不會判 PASS。掃描器沒跑時，加了 `--third-party` 算 BLOCK，否則算 WARNING（框架自己的內容）。每一項結果都標上 `where`（`ci`、`tests-examples-docs`、`shipped`），`groups` 依位置計數；加了 `--third-party` 時，不在會發佈的程式裡的 BLOCK 改成 WARNING，原本的等級留在 `original_level`。`agf install module vet` 以「安裝會不會複製這個檔」判斷是不是會發佈的程式。CI 的 `security` 工作就是用這個命令跑 Gitleaks 與 Zizmor。
