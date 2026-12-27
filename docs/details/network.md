# 哪些命令會連網，會送出什麼

AGF 不統計你怎麼用，也不會自己上網找新版本。守衛和 `agf install` 都只看這台電腦上的檔案。

只有下面這些命令會連到別的電腦，而且要你執行，或你同意 AI 執行，才會連。

## 會送出你的內容

| 命令 | 送到哪裡、送什麼 |
|---|---|
| `agf ask` | 送你的問題和你點名的檔案，給你允許的那個模型。送之前先檢查裡面有沒有金鑰、email、電話和卡號。也會問 GitHub 這個專案是不是公開的，只送專案名稱。商用專案的資料不送 |
| `agf ask review` | 送你選的那幾次提交，給 OpenAI 的 Codex 審查。更早的歷史、作者、還沒提交的檔案都不在裡面 |
| `agf make page review` | 送你點名的網頁和它的來源文件，給 OpenAI 的 Codex。沒有加 `--sources-may-be-sent` 就不會開始 |
| `agf safe push` | 送你要推的提交、PR 或 release，到推送授權裡寫的那個位址。會先掃過有沒有秘密，沒有加 `--apply` 只會預覽 |
| `agf limits fresh` | 在容器裡照 README 的命令做一次，命令連哪裡就連哪裡。專案會複製進容器。加 `--list` 只列出命令 |

## 只查東西或下載工具

這些送出去的只有工具名稱、套件名稱、版本或網址，沒有你的程式。

| 命令 | 連到哪裡 |
|---|---|
| `agf check alerts` | OSV.dev（公開的漏洞清單）和 GitHub 上的公告。要建議換哪一版時，再問 PyPI 或 npm。商用專案改成把清單下載回來比對，連套件名稱都不送 |
| `agf safe scan` | 下載 Trivy 和 Semgrep 的清單，你的檔案不會送出去。加 `--pull` 才下載掃描工具。只用 `--tool gitleaks` 或 `--tool zizmor` 就不連網 |
| `agf install module vet` | 和 `agf safe scan` 一樣。第一次用時，從 GitHub 和 PyPI 下載 skill 的格式檢查工具 |
| `agf make page` | 第一次用時，從 GitHub、nodejs.org 和 npm 下載做網頁的工具，之後不用連網 |
| `agf make page site` | 連你給的那個網站，加 `--outside` 才連別的。第一次用時下載 lychee。改給它電腦裡的網站資料夾，就不用連 |
| AGF 自己換掉有漏洞的工具 | 執行 `agf check alerts` 查到嚴重漏洞時，向 GitHub 或 nodejs.org 要那個工具的檔案和公布的 SHA-256。用 `agf check alerts --by-itself off` 關掉 |
| `agf read callers` | 第一次用時，從 GitHub 下載 codegraph。它的使用統計和查新版都關掉，你的程式不會送出去 |
| `agf make film check` | 加了 `--open-sources`，才打開 `film.json` 裡寫的網址 |
| 第一次安裝的 `install.sh`、`install.ps1` | 電腦裡沒有 Python 3.11 以上時，從 GitHub 下載 uv，再由它下載 Python |
| `python -m agf.ecosystem refresh, candidate` | 問 GitHub 和 securityscorecards.dev 開源專案的狀況。只有維護 AGF 的人用得到；`due` 加了 `--news` 才會連 |

`agf ask` 用到閘道時，每天也會查一次閘道的程式有沒有漏洞。閘道是在你電腦上、替你轉給免費模型的程式。

## 看你給什麼命令

| 命令 | 連到哪裡 |
|---|---|
| `agf check run`、`agf check`、`agf limits run`、`agf safe git` | 它們執行你給的命令。那個命令要連哪裡就連哪裡，AGF 沒有另外加東西 |

## 怎麼知道這份清單沒有漏

自動測試 `tests/test_network.py` 會看程式。多了一個會連網的地方卻沒有寫在這裡，測試就失敗。

它看不到三件事：你交給 AGF 執行的程式做了什麼、AI 工具本身的連線、Codex 審查時讀了哪些檔案。最後一件，`agf ask review` 會在結果裡列出它讀了複本以外的哪些路徑。
