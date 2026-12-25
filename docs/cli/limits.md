# agf limits

[回 8 個命令的總覽](../cli.md)

這台電腦還能承受多少；跑很重的命令；在乾淨的容器裡照 README 走。

<!-- agf commands: start (written by `python -m agf.commands`; do not edit) -->

## 命令和選項

### `agf limits`

現在還有多少記憶體、磁碟、電力

`agf limits`

### `agf limits run`

有空間才開始跑很重的命令，不夠時先停掉它

`agf limits run --need SIZE -- COMMAND`

| 選項 | 說明 |
|---|---|
| `--need SIZE` | 估計這個命令會用多少記憶體，例如 1500m 或 4g |
| `--keep SIZE` | 一定要留多少記憶體（預設：全部的 15%，最多 4g） |
| `--log FILE` | 把命令的輸出接到這個檔後面，不顯示 |
| `--timeout SECONDS` | 超過這個時間就停掉命令 |
| `--battery PERCENT` | 沒接電源時，電池要有這麼多才開始（預設 25）；剩 10 一定停 |
| `-- COMMAND` | 要執行的命令，寫在 -- 後面 |

### `agf limits give-back`

把檔案快取的記憶體還給 Windows，只有 WSL 用得到

`agf limits give-back`

### `agf limits fresh`

在乾淨的容器裡照 README 或 CI 走一次

`agf limits fresh`

| 選項 | 說明 |
|---|---|
| `--root ROOT` | Git 專案的資料夾（預設：目前的資料夾） |
| `--readme README` | 寫著步驟的檔，從 --root 算起 |
| `--workflow FILE` | 改成執行這個 GitHub workflow 的步驟，推送前先試；一般容器做不到的會拒絕或列出來 |
| `--job JOB` | 配合 --workflow：有好幾個 job 時，要哪一個 |
| `--section SECTION` | 只走標題有這些字的那一節（預設：整份） |
| `--until UNTIL` | 走到有這些字的那一行之前就停，例如需要特別硬體的部分 |
| `--image IMAGE` | Debian 或 Ubuntu 的映像檔 |
| `--packages PACKAGES` | 文章用文字叫讀者裝、沒寫在區塊裡的套件 |
| `--setup SETUP` | 先執行的命令，給寫在別的檔案裡的步驟用（可以重複） |
| `--list` | 只列出會執行什麼，不執行 |
| `--pull` | 這台電腦沒有映像檔時就下載 |
| `--cpus CPUS` | 容器可以用幾個處理器 |
| `--memory MEMORY` | 容器可以用多少記憶體 |
| `--timeout TIMEOUT` | 全部區塊一共可以跑幾秒 |

<!-- agf commands: end -->

## 細節和踩過的坑

### 照 README 從零走一次

```console
python scripts/agf.py limits fresh --root ../my-project --section "Run it" --list
python scripts/agf.py limits fresh --root ../my-project --section "Run it" --pull
```

自己的電腦什麼都裝好了，看不出新手會卡在哪裡。這個命令把 README 某一節的 `bash`、`sh`、`shell`、`console` 區塊，照順序放進一個全新的 Ubuntu 容器執行，走到第一個失敗的區塊就停，並說是第幾行的哪個命令。`--list` 只列出會執行什麼。

- 整節用同一個 shell，和讀者一直用同一個終端機視窗一樣，`cd` 和變數會留到下一個區塊。
- `git clone` 那一行改成複製你電腦上最後一個 commit；還沒提交的修改不算，讀者也拿不到。沒有 `git clone` 時，會先複製好、進到專案資料夾。
- `--until 文字` 在那一行之前停，用來略過需要特別硬體的部分。
- 用文字說要裝的套件，寫在 `--packages "cmake ninja-build"`；別的檔案裡的步驟，寫在 `--setup 命令`（可以重複）。兩者會列在 `done_before`，提醒你確認文字真的有寫。
- 容器看不到這台電腦的檔案，用完就刪；它能連網路，因為要裝套件。讀者在裡面用 `sudo` 不用密碼。需要 Docker 和有 `apt-get` 的映像檔。

讀者輸入的那一行自己回報失敗，才算失敗；函式或腳本裡面失敗、最後卻回報成功的，看不出來。自己處理錯誤（`trap … ERR`）的區塊會直接說無法判斷。

全部走完是 `PASS`，只表示這些命令在那個映像檔裡沒有失敗。文字好不好懂、別的系統行不行，它不知道。

### 這台電腦還能承受多少

```console
python scripts/agf.py limits
python scripts/agf.py limits run --need 4g -- cmake --build build -j2
python scripts/agf.py limits give-back
```

`limits` 只讀不改，約 4 秒，列出：

| 項目 | 怎麼知道的 |
|---|---|
| 記憶體與置換空間 | Linux 的 `/proc/meminfo`；在容器裡以容器的上限為準；Windows 問系統 |
| WSL 時，Windows 自己還剩多少 | `powershell.exe`。Linux 用的記憶體是跟 Windows 拿的，兩邊都要夠 |
| 放在記憶體裡的資料夾 | 掛載表裡的 `tmpfs`，常見的是 `/tmp`：大檔放進去，等於占掉記憶體 |
| 有沒有插電、電池剩多少 | Linux 與 WSL 的 `/sys/class/power_supply`；Windows 問系統；macOS 用 `pmset` |
| 處理器、顯示卡、磁碟 | 系統與 `nvidia-smi` |
| 沒有設上限的容器、很大的程式、忘了關的瀏覽器 | `docker inspect` 與 `/proc`；只列名稱，不列參數 |
| 上次記憶體用完的時間 | 這次與上次開機的核心紀錄 |

`advice` 是換算好的建議：要留多少給系統（15%，最多 4 GB）、一個工作最多用多少、編譯開幾個程序（每個以 1.5 GB 估）、容器的參數。

`limits run` 執行一個很吃資源的命令：

- 放不下 `--need` 就不開始，並列出原本就占著記憶體的大程式（只有名稱）；中途停掉時也一樣，原因常常在那裡。同一時間只准一個。WSL 上只差 Windows 的記憶體時，先等最多 30 秒：前一個工作剛結束，Windows 要一下才收得回來。
- 每 0.25 秒看一次，剩下的記憶體低於要保留的量，或整個系統有四分之一的時間都在等記憶體，就把命令和它開的程式全部結束，回報 `STOPPED`。
- 命令結束後還留著的程式也會結束掉，並列出來。
- `docker run` 沒有 `--memory` 會被拒絕：容器不是這個命令的子程式，只能靠自己的上限。`docker build` 會跟著停。腳本裡的 `docker run` 也要自己加上 `--memory` 和 `--init`（沒有 `--init`，容器常常不理會結束的要求）；命令被停掉後還在跑的容器會列出來。
- WSL 上每 20 秒也看一次 Windows：剩不到 2 GB，先把 Linux 的檔案快取還回去；連兩次剩不到 600 MB，就結束命令。
- 執行的是 shell 腳本、有好幾步又沒有 `set -e`：結束碼 0 只代表最後一步成功，結果裡會提醒。
- 沒有插電、電池不到 25% 就不開始（`--battery 15` 可以放寬，給很短的工作）；跑到一半剩 10% 就結束。2026-12-24 在一台筆電上，模型跑約兩分鐘用掉 4%。
- `--log 檔案` 把輸出寫進檔案；`--timeout 秒` 限制時間。不需要 root。macOS 讀不到可用的記憶體，會直接說明，不會開始。

`limits give-back` 只在 WSL 有用：Linux 會把讀過的檔案留在記憶體裡，這些都算在 Windows 頭上，而 WSL 只有閒置時才會還。這個命令先借一下記憶體把快取擠掉，再放開，Windows 就拿得回來。快取是檔案的複本，不會少掉任何東西。2026-12-24 在一台 15.5 GB 的電腦上，Windows 可用的從 1.5 GB 變成 4.6 GB，約 20 秒。

它只看著用它開始的工作。要整台電腦都有保護，可以另外裝 [earlyoom](https://github.com/rfjakob/earlyoom)（MIT，Ubuntu 套件庫就有）：記憶體快用完時，先結束最大的程式。
