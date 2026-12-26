# 哪些命令會連網，會送出什麼

AGF 沒有使用統計，也不會自己檢查更新。只有下面這些命令會連到別的電腦，而且要你（或你同意的 AI）執行才會。

| 命令 | 連到哪裡 | 送出什麼 | 不想連的話 |
|---|---|---|---|
| `agf ask` | 你允許的模型：這台電腦上的閘道（由它轉給免費模型）、Anthropic 或 OpenAI 自己的命令列工具；另外問 GitHub 這個 repository 是不是公開的 | 你的問題和你點名的檔案，先檢查有沒有金鑰、email、電話、卡號；給 GitHub 的只有 repository 名稱 | 商用專案不送專案資料；沒有閘道、也沒有登入那些工具，就送不出去 |
| `agf check alerts` | OSV.dev（Google 的公開漏洞資料庫）、GitHub 上那些工具自己的公告；要建議換哪一版時再問 PyPI 或 npm。加 `--target` 時由 osv-scanner 查專案的套件 | 工具和套件的名稱、版本，都是公開的東西；不含專案名稱和程式。商用專案改成把清單下載回來，在這台電腦比對，連套件名稱都不送 | 不執行就不會查；`agf ask` 用閘道前每天會查一次閘道的程式 |
| `agf ask review` | OpenAI（經過 Codex） | 你選的那幾個 commit 的複本裡，審查的模型讀到的內容；沒有更早的歷史、作者、被忽略或還沒提交的檔案 | 不執行就不會送，沒有別的命令會自己開始審查 |
| `agf make page review` | OpenAI（經過 Codex） | 你點名的頁面和來源文件 | 沒有加 `--sources-may-be-sent` 就不會開始 |
| `agf safe scan` | 掃描工具的映像倉庫（加了 `--pull` 才會）、Trivy 的已知弱點清單、Semgrep 的規則 | 只有下載的請求。Trivy 和 Semgrep 要自己抓清單，所以執行時有網路；你的檔案以唯讀掛進去，使用統計、版本檢查都關掉了 | 只用 `--tool gitleaks`、`--tool zizmor`，這兩個在沒有網路的容器裡執行 |
| `agf install module vet` | 同 `agf safe scan`；第一次用時從 GitHub 和 PyPI 下載官方的 skill 格式檢查 | 同 `agf safe scan`；下載時只有一般的下載請求 | 不裝第三方模組就用不到 |
| `agf make film check` | `film.json` 裡寫的出處，加了 `--open-sources` 才會 | 一般的網頁請求，不含專案的內容 | 不加 `--open-sources` 就只看這台電腦 |
| `agf make page` | 第一次用時：GitHub（D2）、nodejs.org（電腦上沒有夠新的 Node.js 才會）、npm 的套件倉庫（VitePress） | 一般的下載請求，不含專案的內容 | 下載過的留在這台電腦，之後做網頁不用連網 |
| `agf make page site` | 你給的那個網站，加了 `--outside` 才連別的；第一次用時從 GitHub 下載 lychee | 一般的網頁請求 | 改給它組好的網站資料夾 |
| `agf limits fresh` | README 或 workflow 裡的命令要連哪裡就連哪裡，都在容器裡；映像倉庫（加了 `--pull` 才會） | 那些命令送的東西；專案會複製進容器 | `--list` 只列出命令，不執行 |
| `agf safe push` | 推送授權裡寫的位址，例如 GitHub | 你要推的 commit、PR 或 release，先掃過有沒有秘密 | 沒有推送授權就停下來；沒加 `--apply` 只會預覽 |
| `agf check run`、`agf check`、`agf limits run`、`agf safe git` | 看你給的命令 | 看你給的命令；AGF 沒有另外加東西 | 換掉那個命令 |
| 第一次安裝的 `install.sh`（Windows 是 `install.ps1`），找不到 Python 3.11 以上時才會 | GitHub：uv 的固定版本，和 uv 下載的 Python | 一般的下載請求，不含專案的內容 | 先自己裝好 Python 3.11 以上 |
| `python -m agf.ecosystem refresh, candidate` | GitHub（經過 `gh`）和 api.securityscorecards.dev | 清單上開源專案的名稱 | 只有維護 AGF 的人用得到；`due` 不連網，加 `--news` 才會問 GitHub |

其他命令和守衛（guard）都不連網，包括 `agf install`：它只比對這台電腦上的檔案，不會上網找新版本。

## 這份清單怎麼保持正確

`tests/test_network.py` 會在下面這些情況失敗，所以多一個連線不會沒有人知道：

- 多了一個命令，卻沒有寫進上面的表，也沒有列在測試的「不連網」清單。
- 程式裡多了一個執行外部程式的地方，或載入會連網的函式庫，卻沒有歸類。
- 容器會自己去下載映像，或掃描工具的使用統計沒有關。
- 在禁止連線的情況下，常用的命令不能執行。

它看不到的：你交給 `agf check run` 這類命令執行的程式、AI 工具本身的連線，以及 Codex 在審查時讀了哪些檔案（`agf ask review` 的結果會列出複本以外的路徑）。
