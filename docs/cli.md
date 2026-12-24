# CLI 操作

在 framework checkout 用 `python scripts/agf.py`。已配置專案的有效入口寫在 `.agf/managed/agf-cli.md`（常駐規則只留一句指路；S20 以前的配置在 `project update` 之前仍寫在專案規則裡）；共享模式使用來源 checkout，副本模式使用專案內 `.agf/managed/runtime/scripts/agf.py`。核心不需 pip 安裝。

想在任何目錄直接打 `agf`，在 framework checkout 的根目錄執行 `pipx install -e .`。這是 editable 安裝：agf 照樣從 checkout 讀 skill、指引與模組，所以 checkout 要留著；還沒有能單獨發布的 wheel。執行期只用標準函式庫；安裝時 pip 會下載 setuptools 來建置。

在終端機直接打命令，看到的是短文字：結果、重點和下一步可以直接貼的命令，太長的清單會縮短並寫明。接到管線、被程式或 AI 呼叫，或在最前面、最後面加 `--json` 時，輸出完整的 JSON。兩種的退出碼一樣。

0.3.0 起 JSON 的每個結果最前面都有共用欄位：`schema_version`（目前是 1）、`command`、`status`、`exit_code`、`summary`、`findings`、`changes`、`paths`、`next_steps`。命令原有的欄位照舊保留；名稱重疊時以原有的意思為準：`run` 的 `exit_code` 是子程序的，`source diff` 的 `changes` 是差異清單，`check` 與 `profile show` 的 `status` 照舊是 `PASS`、`RESOLVED` 這類值。

退出碼只加不改：0 完成，1 檢查發現問題，2 操作錯誤，3 缺少選用能力，5 被專案政策或資安關卡擋下（見下方的模組與政策、資安關卡與第三方模組）。不同命令的退出碼語意不同：`source diff` 成功完成比較時，即使發現差異也回傳 0，要檢查 JSON 中的差異內容，不能只靠退出碼。`PLAN`、`RECORDED`、`HEADER_RECOGNIZED` 與 `PASS` 意義不同，依輸出的說明判讀。

## 配置、更新與偏好

```console
python scripts/agf.py doctor --root ../my-project
python scripts/agf.py project plan --target ../my-project --skill review-sql
python scripts/agf.py project install --target ../my-project --skill review-sql --apply
python scripts/agf.py project update --target ../my-project --tools copy
python scripts/agf.py project status --target ../my-project
python scripts/agf.py project remove --target ../my-project --skill review-sql --apply
python scripts/agf.py project uninstall --target ../my-project --apply
python scripts/agf.py profile show --no-user
```

`project remove --skill 名稱` 拿掉裝過的 skill（可以重複寫 `--skill`），內建和第三方的都可以；`project uninstall` 拿掉整個框架。兩個都是先預覽，加 `--apply` 才做：

- 只刪框架裝的、和 manifest 記的雜湊相同的檔；你改過的檔保留、列在 `kept_changed`，之後不再受管理。
- `remove` 是少了這些 skill 的一次 update：存快照，`project rollback --apply` 可以回復；之後的 update 不會再裝回來。第三方模組帶了好幾個 skill 時，要一起拿掉，或重新 vet、只選要留的。
- `uninstall` 也拿掉 manifest、`.agf/history/`，以及「不留 AI 痕跡」寫的 `.git/info/exclude` 那一段與 commit-msg hook；`.agf/` 裡你自己的檔（例如 `lessons/`、`policy.json`）留著。刪之前先複製到 `~/.local/share/agf/backups/`，`agf backup restore <備份> --apply` 可以放回去（要那個專案的 delete 授權，或自己複製回去）。hook 與 `.git/info/exclude` 的副本放在備份的 `git/`，restore 不寫進 `.git`，要的話用 `agf traces exclude --apply`、`agf traces hook --apply` 寫回。你自己的入口檔（例如 `AGENTS.md`）還寫著 `.agf/managed` 時，結果會提醒你刪那一行。
- guard：AI 在目標專案執行這兩個命令的 `--apply`，要有那個專案的 delete 授權；你自己在終端機執行不受影響。

`doctor` 除了 PATH，也找已知的個人安裝位置：`~/.opencode/bin/opencode`、`~/.local/bin/claude`、`~/.claude/local/claude`；在 WSL 裡另找 Windows 那邊的 `codex.exe`（`/mnt/c/Users/*/AppData/Local/OpenAI/Codex/bin/*/`，新的在前）與 `opencode.exe`。找到的列在 `installs`，`found` 表示有沒有找到；舊欄位 `executable`、`available_on_path` 仍只代表 PATH。從 WSL 找到的 Windows 程式要經由 WSL interop 執行，傳給它的路徑要先用 `wslpath -w` 轉。這些都不執行，`doctor` 只找執行檔及明確提供目錄的管理資料標記；不驗證登入或 repository 有效性，也不從安裝了 gh／glab 推定專案平台。自管 GitLab、企業 GitHub 與 SVN 的實際連線由原生工具和當次任務處理。

配置、更新或回復時，避免其他程序同時修改相同的受管理檔案。工具會在寫入前再核對內容，若無法安全回復會保留競爭修改並回報快照；核對與檔案替換之間仍有競態，這不是跨程序鎖。

新配置預設不額外選 skills、共用工具。`--tools copy` 才帶工具副本。舊 manifest 沒有模式欄位時視為 copy；更新沿用選擇，明確指定才改。更新會列出來源已移除的受管理 skill，套用前保留 drift、未受管理檔與回復檢查；沒有永久別名或中央專案登錄服務。

偏好來源依序為框架預設、框架擁有者公開的偏好（`profiles/owner.json`）、使用者設定、專案 `.agf/profile.json`，較近的物件逐層合併，清單取代。`owner.json` 放在公開的 repo，只能有 `language`、`coding`、`writing`、`tools`、`workflow` 這幾個鍵（寫程式、寫作與語氣、工具與模型、工作流程四類）；讀取與 `audit` 時檢查裡面不能有 email、家目錄路徑或像 token 的字串。2026-12-15 起 `owner.json` 是空的：作者自己的習慣移到作者電腦上的使用者設定，別人裝的時候不會套到。`--no-owner` 跳過這一層。Windows 使用者路徑為 `%APPDATA%/ai-general-framework/profile.json`；Linux 為 `${XDG_CONFIG_HOME:-~/.config}/ai-general-framework/profile.json`。可明示 `--user`／`--project`；`profile init --output PATH` 先預覽，`--apply` 才建立且不覆寫。個人偏好不授予工具權限。

使用者設定可以多一個 `rules`：最多 30 句、每句一行、最多 400 字、沒有控制字元的工作習慣，例如回答用的語言、哪些操作要當次另外授權。`project install`、`update` 把它們附在專案規則最後一段「使用者自己的設定」，結果的 `notices` 寫明加了幾句、從哪個檔來；格式不對就報錯、什麼都不寫。這些句子只在你的機器上，不進公開的框架；但會寫進專案的 `project-rules.md`，專案若追蹤 `.agf/`，它們也會跟著進版本庫。

Manifest 是記錄受管理檔案、來源和模式的清單。`status` 分別顯示檔案是否被本地修改，以及工具入口是否仍可讀；檔案乾淨不代表已刪除的共享來源還能使用。工具入口可讀也不等於原生工具已登入或通過功能驗證。

### 模組、lock 與政策

```console
python scripts/agf.py module list
python scripts/agf.py module show review-sql
```

框架的內容分成模組，定義在 `modules/<名稱>/module.json`：`basic`（常駐規則、`agf-cli.md`、6 份指引與 tools，每個專案都裝）、`no-ai-traces`（由 `--exclude-ai-traces` 開啟）、每個 skill 各一個模組（名稱和 skill 相同，`--skill` 選了才裝）。`module list` 列出每個模組的內容、宣告的權限、成熟度與常駐文字的大小（`resident_bytes`：宿主每個 session 都會載入的來源文字，也就是規則樣板加上 skill 描述）。copy 模式的工具副本也帶 `modules/` 與 `profiles/`，在專案裡看得到這些定義；副本沒有 skill 與指引的來源，不能拿來配置別的專案。

0.3.0 起 manifest 是 schema 2：多記 `modules`，每個檔不再記 `source_root`。`source` 照舊留在 manifest，因為之前裝的 Git hook 與 OpenCode plugin 每次執行都讀它。0.3.0 讀得懂 schema 1：`status` 會寫 `migration_needed`，下一次 `project update --apply` 就升級，再 `rollback --apply` 會回到升級前的位元組。0.2.0 讀不懂 schema 2，升級過的專案要用 0.3.0 以後的 agf。

`.agf/agf.lock` 只記和機器無關的內容：agf 版本，以及每個模組的版本、檔案數與內容雜湊。shared 模式的 `agf-cli.md` 寫著本機的 checkout 路徑，不算進雜湊，所以同一份框架內容在不同機器上得到一樣的 lock。lock 本身是受管理的檔，手改會列在 drift。不留 AI 痕跡的專案把 `.agf/` 排除在 Git 外，lock 不會跟著 repo 走，只能在本機檢查。

專案可以放 `.agf/policy.json` 擋掉某些權限，例如 `{"version": 1, "deny": ["network"]}`。權限有 `project_files`、`git_metadata`、`network`、`run_commands`、`read_secrets`，意思寫在 `module show` 的結果裡。`plan`、`install`、`update` 會拿政策和要啟用的模組宣告的權限比對；`rollback` 也一樣，比的是要還原回去的那組模組。有衝突時預覽的退出碼是 5（同時有 drift 時也是 5），加 `--apply` 也不寫任何受管理的檔，退出碼 5。`basic` 宣告了 `project_files`、`network`、`run_commands`（agf 的工具在被要求時會寫檔、連網、執行命令），所以擋掉其中任何一個，整個框架都裝不了。宣告是模組自己寫的，只在這幾個操作時比對，工具執行時沒有任何機制擋；agf 也不會改這個檔。

來源裡還有某個已安裝的 skill、卻沒有它的 `module.json` 時，`update` 直接報錯，不會把它當成退役而刪掉。

`project install`、`update`、`rollback` 與政策擋下時，各在 `.agf/history/events.jsonl` 加一行：UTC 時間、事件、交易 ID、模組、agf 版本，不含路徑。它和回復快照一樣放在 `history`，不在 rollback 的範圍內。時間會透露工作的時段，`.agf/` 進版本庫的專案要留意。

rollback 會移除那次交易新建、還原後變空的目錄；schema 1 的快照沒有這項紀錄，只還原檔案。

### 一次看完所有專案

```console
python scripts/agf.py overview ~/src
```

給一個放了好幾個專案的資料夾（或直接給幾個專案），列出每個專案的分支、還沒提交的檔案、做完但還沒合併的分支、和遠端差幾個 commit、有遠端卻沒有授權檔、裝在裡面的框架規則是不是舊的，以及臨時授權到什麼時候。等人處理的事都在 `waiting`；合併會附一行可以直接貼的命令。

只讀不改，也不連網路，所以和遠端的差距是上次抓取時的數字。推送只給數字、不給命令：有些分支本來就只能留在這台電腦，Git 分不出來。

### 照 README 從零走一次

```console
python scripts/agf.py fresh --root ../my-project --section "Run it" --list
python scripts/agf.py fresh --root ../my-project --section "Run it" --pull
```

自己的電腦什麼都裝好了，看不出新手會卡在哪裡。這個命令把 README 某一節的 `bash`、`sh`、`shell`、`console` 區塊，照順序放進一個全新的 Ubuntu 容器執行，走到第一個失敗的區塊就停，並說是第幾行的哪個命令。`--list` 只列出會執行什麼。

- 整節用同一個 shell，和讀者一直用同一個終端機視窗一樣，`cd` 和變數會留到下一個區塊。
- `git clone` 那一行改成複製你電腦上最後一個 commit；還沒提交的修改不算，讀者也拿不到。沒有 `git clone` 時，會先複製好、進到專案資料夾。
- `--until 文字` 在那一行之前停，用來略過需要特別硬體的部分。
- 用文字說要裝的套件，寫在 `--packages "cmake ninja-build"`；別的檔案裡的步驟，寫在 `--setup 命令`（可以重複）。兩者會列在 `done_before`，提醒你確認文字真的有寫。
- 容器看不到這台電腦的檔案，用完就刪；它能連網路，因為要裝套件。讀者在裡面用 `sudo` 不用密碼。需要 Docker 和有 `apt-get` 的映像檔。

讀者輸入的那一行自己回報失敗，才算失敗；函式或腳本裡面失敗、最後卻回報成功的，看不出來。自己處理錯誤（`trap … ERR`）的區塊會直接說無法判斷。

全部走完是 `PASS`，只表示這些命令在那個映像檔裡沒有失敗。文字好不好懂、別的系統行不行，它不知道。

### 哪些命令會連網

```console
python scripts/agf.py network
```

列出會連到別的電腦的命令、連到哪裡、送出什麼，以及不想連的話怎麼做；這個命令自己不連網。說明和這份清單怎麼保持正確，見 [network.md](network.md)。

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

### 做影片：先問清楚，做完再檢查

```console
python scripts/agf.py film start my-film --title 讓路
python scripts/agf.py film check my-film
python scripts/agf.py film check my-film --image 有ffmpeg的映像
```

`film start` 寫一份 `film.json`，列出要問使用者的九題（看完會知道什麼、給誰看、放在哪裡、多長、比例、樣子、誰講話、字幕、不做什麼）。再執行一次，只列還沒回答的。畫圖、錄音、剪接用別的開源工具，做的順序在[創作指引](../templates/domains/creative.md)。

`film.json` 裡的 `beats` 是故事：至少三段，每段寫誰做了什麼、因此有什麼不一樣、畫面裡什麼東西自己在動。

`film check` 拿成品和 `film.json` 比，不改任何檔案：

| 看什麼 | 擋下（退出碼 1） | 只提醒 |
|---|---|---|
| 計畫 | 還有題目沒回答；`beats` 少於三段，或有一段沒寫因此有什麼不一樣 | 整段只有鏡頭在動 |
| 影片檔 | 長度或比例和計畫不同；手機放不出來的格式；說明欄裡有本機路徑或電子郵件 | 音量離網路影片的習慣太遠、太大聲；中間有黑畫面、不動的畫面、沒聲音的地方；要整個下載完才能放 |
| 字幕（.srt） | 時間重疊；超過片長；播放器讀不懂的段落 | 讀不完、一行太長、混進簡體字 |
| 事實 | 沒有出處 | 字幕說到的數字，計畫裡沒有；標成編的，卻像真的數字 |
| 素材 | 沒有授權或出處；不准營利或修改；CC BY 沒有寫出作者；`materials/` 裡有沒登記的檔 | 相同方式分享；不認得的授權 |
| 真人 | 在世的人沒有本人同意 | |

畫圖之前就可以先查一次：影片檔還沒有，計畫、字幕和素材照樣檢查。影片檔用 ffmpeg 量。沒有安裝時，用 `--image` 指定容器映像：不連網、只能讀、不會下載。兩個都沒有，其他項目照查，退出碼 3。它看不出好不好看，也不知道出處寫的是不是真的；結果的 `not_checked` 會列出來。

### 框架體檢

```console
python scripts/agf.py health
python scripts/agf.py health --scan
```

一次跑完不花錢、靜態查得到的框架檢查：`audit`（結構、連結、文件裡的命令、skill 規格、元件登錄）、hook 設定（沒有 timeout、同一個命令掛兩次、hook 自己去叫 Claude 造成重複觸發）、CI（頂層 `permissions`、action 有沒有釘到完整 commit SHA、checkout 有沒有 `persist-credentials: false`）、交接格式比參考清單少了哪些欄位、owner 偏好與交接檔有沒有重複、研究資料庫有沒有超過 120 天沒查的紀錄、最近一次 skill 觸發量測是哪一天。`--scan` 另外用 Docker 跑 Gitleaks 與 Zizmor。有 BLOCK 時退出碼 1。skill 觸發、交接品質與記憶對不對要在真的 host 上量，要花錢，不在這裡跑。

### 資安關卡與第三方模組

什麼情況要做到哪一級檢查、授權怎麼判斷，見[資安流程](security-process.md)；這裡只說明命令。

```console
python scripts/agf.py gate scan --root ../some-checkout --third-party
python scripts/agf.py module vet ../some-checkout
python scripts/agf.py module vet ../some-checkout --apply
python scripts/agf.py module vet ../some-skills --skill one-skill --name some-skills --apply
python scripts/agf.py module approve some-module --by 審查者的名字 --apply
python scripts/agf.py module verify
python scripts/agf.py project update --target ../my-project --module some-module
```

`gate scan` 用 Docker 跑 `adapters/scanners.json` 列的掃描器：Gitleaks（祕密；`--history` 改讀 Git 歷史）、Trivy（祕密、設定錯誤與相依套件的已知漏洞；嚴重度 HIGH 以上是 WARNING）、Semgrep（程式樣式，會列出它解析不了、所以沒掃到的檔）、Zizmor（GitHub Actions）。映像檔都用 digest 固定，本機沒有就不跑，加 `--pull` 才下載。Trivy 與 Semgrep 要上網抓規則，不會送出被掃的檔；Gitleaks 與 Zizmor 斷網跑。結果分 PASS、INFO（只是註記）、WARNING（可以接受但要記下的風險）、BLOCK（重大風險，不能裝），BLOCK 時退出碼 1；不確定的重大風險不會判 PASS。掃描器沒跑時，加了 `--third-party` 算 BLOCK，否則算 WARNING（框架自己的內容）。每一項結果都標上 `where`（`ci`、`tests-examples-docs`、`shipped`），`groups` 依位置計數；加了 `--third-party` 時，不在會發佈的程式裡的 BLOCK 改成 WARNING，原本的等級留在 `original_level`。`module vet` 以「安裝會不會複製這個檔」判斷是不是會發佈的程式。CI 的 `security` 工作就是用這個命令跑 Gitleaks 與 Zizmor。

第三方模組是你自己 clone 的 Git checkout，agf 不會替你下載。有兩種：

- 最上層有 `module.json`（必填 `name`、`version`、`summary`、`license`，只能放 skill）、`LICENSE` 與 `skills/<名稱>/SKILL.md`。
- 沒有 `module.json`（多數現成的 skill 專案）：`module vet` 自己找 skill。`.claude-plugin/plugin.json` 寫了 `skills` 就照它；否則找 `skills/<名稱>/`、`skills/<分類>/<名稱>/` 與最上層的 `SKILL.md`。最上層那種只裝 `SKILL.md` 與 `scripts/`、`references/`、`assets/`，README、測試不裝。名稱用 `SKILL.md` 的 `name`；兩份同名而內容相同時當成一份，不同就 BLOCK。`--skill` 只審查、只記錄選到的 skill，`--name` 指定記錄用的模組名稱（預設是外掛設定的 name 或資料夾名），版本記 commit。

授權要在名單裡：MIT、Apache-2.0、BSD、ISC、MPL-2.0、CC0、GPL 家族（含 LGPL、AGPL）。有 `module.json` 時看它宣告的；沒有時讀最上層的授權檔，沒有就讀那個 skill 資料夾自己的。認不出或不在名單就 BLOCK。`module vet`：

- 固定在 checkout 的 HEAD，有未 commit 或未追蹤的檔就拒絕；每個追蹤中的檔都記 SHA-256。
- 檢查授權、`module.json`、每個 `SKILL.md` 是否合乎 Agent Skills 規格；不准 symlink，也不准和框架內建的模組或 skill 同名。
- 跑 Gitleaks 與 Trivy（沒跑、或沒有正常結束就 BLOCK）、Semgrep（沒跑是 WARNING）。掃的是一份拿掉了掃描器設定檔（`.gitleaksignore`、`.semgrepignore`、`.trivyignore` 等）的副本，免得模組替自己關掉掃描；那些設定檔與 `gitleaks:allow`、`nosemgrep` 這類跳過標記都列成 WARNING。
- 列出所有會執行的東西：腳本、執行檔（也看檔頭，沒有副檔名的二進位檔也算）、`package.json`、MCP 與 hook 設定、安裝程式、含 script 的網頁；`SKILL.md` 的 `hooks`、`shell`、`allowed-tools` 欄位與 `` !`命令` `` 行也算，因為宿主會照著執行。另列出看起來會連網的行。安裝只複製 `skills/<名稱>/` 底下的檔，所以只有這些要試跑、要人讀、要核准；放在外面的（評測程式、網站、給其他宿主的外掛檔）合成一筆 INFO 列出來，不試跑。試跑不了的檔依資料夾合成一筆 WARNING。
- 比對每個 skill 宣告的權限（`SKILL.md` 的 `allowed-tools`）和它實際帶的東西：腳本、叫模型執行命令的 bash 區塊或 `` !`命令` ``、連網的行。宣告了卻沒有 `Bash`，又帶了腳本或命令，是 BLOCK；宣告了卻沒有 `Bash`、`WebFetch`、`WebSearch`，又有連網的行，也是 BLOCK。沒有宣告但帶了腳本或命令的，那個 `SKILL.md` 也要人讀過（列在 `to_read`）。這是文字層面的比對，藏起來的行為（例如 base64 編碼後執行）比對不出來。沒有 `module.json` 時，模組的權限（`run_commands`、`network`）照比對到的實際行為記錄，專案的政策檔照這個比對。
- 本機有自己建好的 NVIDIA SkillSpector 映像（`agf-vet/skillspector`，或用 `AGF_SKILLSPECTOR_IMAGE` 指定）時，對每個 skill 要安裝的檔各跑一次（斷網、根目錄唯讀、`--no-llm`）：CRITICAL 是 BLOCK，HIGH 是 WARNING。NVIDIA 沒有發佈能用 digest 固定的映像，所以沒有映像就略過，結果的 `skillspector` 寫明。
- 有 Python 或 shell 腳本時，在斷網、根目錄唯讀、拿掉所有 capability、非 root 的容器裡各跑一次（沒有參數）。Python 腳本在 audit hook 底下跑，記下連網、啟動程式、寫檔：連網是 BLOCK，即使程式把模組名稱拆開藏起來也看得到，往事件管道灌假事件也擠不掉真的連網事件；寫到 `/tmp` 以外與啟動程式是 WARNING；提早結束或逾時是 WARNING，因為沒有看完。腳本再啟動的子程序不在 hook 底下。shell 腳本沒有 hook，只讀它的錯誤訊息，所以一律 WARNING、要人看；檔頭寫 bash 的用 bash 跑。其他種類的執行檔不跑，列為 WARNING，要人看。

只有 INFO 的結果算 PASS。有會執行的東西、或沒宣告權限卻帶了命令時，結果是 `NEEDS_REVIEW`，要有人讀過 `to_read` 列的檔，再用 `module approve` 記下是誰、哪個 commit（agf 無法確認真的有人讀）。`approve --apply` 要有那個 checkout 資料夾的 install 授權（`sudo agf-grant add <checkout> install <時間>`），沒有就退出碼 5、什麼都不記，所以 AI 不能自己核准。安裝時不只看狀態字串：有會執行的東西，就一定要有這個 commit 的核准紀錄。`--apply` 才寫進每個使用者自己的登錄檔 `~/.config/ai-general-framework/registry.json`（Windows 在 `%APPDATA%`；環境變數 `AGF_REGISTRY` 可以指到別處），權限 600。

`project install` 或 `update` 加 `--module 名稱` 才裝第三方模組（內建的 skill 模組也可以用 `--module`，和 `--skill` 一樣）。PASS 直接可裝；WARNING 要加一次 `--accept-warn 名稱`，manifest 會記住；BLOCK、`NEEDS_REVIEW` 或不在登錄裡的，預覽退出碼 5，`--apply` 不寫任何檔、退出碼 5。每次 install、update 與 status 都重新比對 checkout 的 HEAD 與每個檔的雜湊：

- 部署的是雜湊和審查時相同的那些位元組，不是 checkout 之後的樣子。
- 對不上的：install 直接擋下；已經裝了的，`status` 回報 `THIRD_PARTY_FAILED`、退出碼 1，下一次 `update --apply` 把它的檔移除。登錄裡改成別的 commit（重新 vet 過新版）時，`status` 也會提醒要 update。要重新啟用就再 vet 一次。`module verify --apply` 會把對不上的標成 `DISABLED`。
- rollback 也算一次使用：要還原的第三方模組，登錄必須仍然認可那個 commit，否則退出碼 5、什麼都不寫。所以更新到新版之後，不能用 rollback 回到舊版，要重新 vet 舊版。
- lock 記第三方模組的 commit；政策檔也比對第三方模組宣告的權限，rollback 也一樣。

這是篩選，不是保證：Phase 0 的研究查到光靠規則只抓得到一小部分惡意 skill；權限是模組自己宣告的；試跑只看得到沒有參數時跑到的部分。agf 擋不住宿主讀取已經在專案裡的檔，所以「停用」是把檔移除，而不是讓宿主不讀。登錄檔與政策檔都是紀錄，不是鎖：能寫你設定目錄或 `.agf/` 的程式（包括 AI agent）就能改它們；在 Claude Code 上可以把它們加進 guard hook 保護的路徑。

從 S20 以前升級的 copy 模式專案，若用專案內的舊快照執行 `project update --apply`，要跑兩次：第一次換掉快照裡的程式，第二次才會產生 `agf-cli.md`。用框架 checkout 執行時一次就好。

常駐規則的 skill 一段只在更新後仍裝有框架 skill 時寫入；只有使用者自己的 skill 或外掛 skill 時不寫。

`status` 也檢查各宿主自己會讀的入口有沒有接到 `.agf/managed/project-rules.md`：Claude Code 看 `CLAUDE.md` 或 `.claude/CLAUDE.md`，沿著 `@` import 往下找，最多五層，程式碼區塊裡的不算；Codex、OpenCode 與 Antigravity 看 `AGENTS.md` 有沒有寫到它。Antigravity 也讀 `GEMINI.md`，但不展開 `@` 開頭的行（agy 1.5.25，2026-12-06 實測），所以 `GEMINI.md` 不另外檢查。沒接上時列在 `warnings`，退出碼不變。框架不改寫既有的入口檔；要每個 session 都載入規則，自己加一行 `@.agf/managed/project-rules.md`。

配置了 Claude Code 時，`status` 另外列出專案上層有自己 Claude Code 設定的目錄（`parent_claude_dirs`，有 `.claude/settings.json`、`.claude/settings.local.json`、`.claude/skills` 或 `CLAUDE.md`；家目錄不算，`~/.claude` 是使用者層級）。從那種目錄啟動的 session，用的是那裡的設定：2026-11-18 用 Claude Code 2.1.325 的無頭 session 實測，專案自己的 `.claude/settings.json`（權限與 hook）沒有載入，專案的 skill 也不在清單裡；從專案目錄啟動時兩者都有。同一天有一個從上層啟動的桌面版 session 列出了子專案的 skill，並註明「處理那個目錄的檔案時適用」；只看過這一次，但 skill 這部分可能依宿主而異。提醒寫在 `launch_notices`，不算 `warnings`，因為專案本身沒有問題。

### 不留 AI 痕跡

```console
python scripts/agf.py traces check --target ../my-project
python scripts/agf.py traces exclude --target ../my-project --apply
python scripts/agf.py traces remove --target ../my-project --apply
```

新配置預設不留 AI 痕跡（使用者 2026-11-22 的決定）：`project install --apply` 在專案規則加一行「commit 不加 AI 署名、公開文件不提工具名、AI 工具檔不進版本庫」，並在該 clone 的 `.git/info/exclude` 寫一段有標記的排除清單（CLAUDE.md、AGENTS.md、GEMINI.md、`.claude/`、`.agents/`、`.agf/`、`.ai/` 等）。這個檔案只在本機生效、不會被 commit，也不會影響已經被追蹤的檔案。`project plan` 的 `outside_managed_files` 列出這段清單與 commit-msg hook 這兩樣管理檔案以外的寫入，以及關掉的方法。`--keep-ai-traces` 關掉這個預設；沒有這個欄位的舊配置維持原樣，更新時加 `--exclude-ai-traces` 才開啟。回復（rollback）會依還原後的配置拿掉或保留那段清單。目標目錄不是 Git work tree 的根目錄（例如在另一個 repo 底下）時，不會去改外層 repo 的檔案。

`profile note "一句話" --layer framework|personal|project` 記下使用者的要求或糾正，`--work spec-teaching` 表示只用在某一種工作。它只寫進使用者設定旁邊的 `pending.json`，不會生效。`profile pending` 分層列出，給使用者看過之後，`profile accept 編號 --apply` 放進對應的一層：個人的進使用者設定（`rules`，或 `work` 裡的那一種工作），專案的進 `.agf/profile.json` 的 `project_rules`，框架的只提示要改哪裡或記成 `lessons`。改寫前留一份 `.bak`；`profile drop 編號 --apply` 拿掉。`profile show --work spec-teaching` 才會帶出那一種工作的習慣，其他種類只列名稱。

`traces check` 只讀：列出被追蹤的 AI 工具檔（附移出版本庫、但保留檔案的 `git rm --cached` 命令）、commit 訊息裡的 AI 共同作者、`Assisted-by`／`Generated-by` 尾行或「Generated with」字樣、檔案裡的同類字樣，以及排除清單與 commit-msg hook 在不在。找到痕跡，或排除清單不在，退出碼都是 1。歷史 commit 只回報、不改寫。已決定不改寫的舊歷史用 `traces check --after <commit>` 略過：只檢查那個 commit 之後的訊息（它必須是 HEAD 的祖先），輸出寫明略過了幾個；被追蹤的檔與檔案裡的字樣照樣全部檢查。共同作者行只認整個名字就是 AI 工具（可帶型號）或帳號屬於 AI 工具的，含有同一個字的人名（例如 Jane Claude）不算。

`traces hook --apply` 寫一支 commit-msg hook（git 在建立 commit 前執行的程式）：訊息裡有 AI 共同作者、`Assisted-by`／`Generated-by` 尾行或「Generated with」字樣就拒絕（Linux kernel 2026-01 要求的 `Assisted-by` 已在 2026-10-14 取消，改成在 cover letter 寫清楚用了什麼工具；對方要求揭露時照對方的規定，不適用這支 hook）；人名照樣放行，錯誤訊息說明怎麼改；專案原本就有 commit-msg hook 時不覆蓋；`core.hooksPath` 指到共用或會被追蹤的目錄、或 hook 是 symlink 時不寫，回報 `CUSTOM_HOOKS_PATH` 或 `FOREIGN_HOOK`；機器上沒有能執行的 Python 3 時不擋 commit，也就不會檢查。不留痕跡的配置會一起裝。`--keep-ai-traces` 的配置與之後的更新都不動排除清單與 hook，只有從不留痕跡切回 keep 時，才移除這個模式加的那兩樣。排除清單在 Git worktree 之間共用。

## 來源、檔案與圖解

```console
python scripts/agf.py context search timeout --root . --glob '*.py' --max-results 12 --max-chars 6000
python scripts/agf.py context extract agf/execution.py --start 1 --end 60 --max-chars 6000
python scripts/agf.py source excerpt examples/research/mini-spec.md --query capacity
python scripts/agf.py source cite spec.pdf --page 375 --quote "in units of 100 milliseconds" --printed 349 --figure 338
python scripts/agf.py source cite spec.pdf --page 368-371 --figure 338 --field CTRATT,MDTS
python scripts/agf.py source cite spec.pdf --list citations.json
python scripts/agf.py source outline spec.pdf --find sanitize
python scripts/agf.py source outline spec.pdf --section 8.1.27.4
python scripts/agf.py source table spec.pdf --figure 338 --field SES,PI
python scripts/agf.py draft compare new.md --finished chapters/
python scripts/agf.py draft tone new.md --like approved.md
python scripts/agf.py natural text new.md --kind explain
python scripts/agf.py natural voice narration.wav --script script.txt --heard heard.json
python scripts/agf.py natural motion moves.json
python scripts/agf.py natural page cover.html
python scripts/agf.py page example lessons
python scripts/agf.py page check chapter.md --pdf B=spec.pdf --conditions
python scripts/agf.py page build chapter.md --out chapter.html
python scripts/agf.py page review chapter.md --source B=spec.pdf --sources-may-be-sent
python scripts/agf.py diagram create examples/diagrams/files-transaction.json --format mermaid
```

`context search` 使用既有 ripgrep，預設匹配文字合計上限為 16,000 字元，可用 `--max-chars` 調整；路徑與 JSON 包裝不計入。`text_truncated` 表示單筆文字不完整，`capture_truncated` 表示底層輸出被截斷；遇到超長行而無法解析任何完整匹配時回傳錯誤，不回報查無結果。`context extract` 只讀已儲存的一般檔案，拒絕裝置、pipe 和目錄，並對同一個已開啟的檔案計算 SHA-256。摘錄上限不限制讀取長行時的記憶體或整檔雜湊的 I/O，這不是資源隔離。

`source excerpt` 讀文件的一部分：`--pages 686-689`（或 `2,4-6`）讀 PDF 的那幾頁，`--query "timer expires"` 列出每個出現的地方和前後文，`matching_pages` 是有出現的頁，頁面上印的頁碼不同時另外列在 `printed`；加 `--regex` 就把它當成正規表示式。在 PDF 裡，詞被換行切開也找得到，不分大小寫。讀 PDF 用 poppler 的 `pdftotext` 和 `pdfinfo`，沒有才用選用的 pypdf，都沒有就回報 `UNAVAILABLE`。`inspect` 只查頁數與雜湊，不抽文字。網頁用宿主自己的網頁工具：2026-12-15 起框架不再提供 `source fetch`，每個宿主都有自己的，框架的版本也沒有人用（[對照表](../studies/records/inventory-2026-12-15.md)第 18 項）。

引文至少 20 個字元；中文 10 個字以上也可以，但整份文件只能有這一頁有這段字，公文常常每頁重複同樣的句子。PDF 的文字若是 OCR 讀出來的（檔案寫了 OCR 程式的名稱，或那一頁是一整張圖），結果會有 `text_from_ocr`：先拿那一頁的圖用眼睛對過，再說引文錯。

`source cite` 拿引用對照 PDF：引文有沒有逐字出現在那一頁、印刷頁碼對不對、圖或表的標題在不在那一頁，不對時說出實際在哪一頁。`--page` 是檔案的第幾頁（第一頁是 1），和印在頁面上的頁碼常常不同。`--page` 也可以是範圍，例如 `147-149`。`--section 7.5.1` 用 PDF 的書籤核對那幾頁屬於這一節；沒給 `--page` 時，就在這一節的頁裡找（需要選用的 pdfminer.six）。沒有引文的出處，給 `--figure` 或 `--field` 就能查位置；`--field` 的名稱不在那幾頁時，會說出定義在哪一頁，回傳的 `place_only` 是只查了位置的筆數。`--list` 一次檢查一份 JSON 清單，每項有 `page`（或 `pdf_page`）、`quote`，可加 `printed`（或 `printed_page`）、`figure`、`fields`、`document`；只列出有問題的，`document` 指到別的檔的項目跳過、另外計數。狀態是 `MATCH`（退出碼 0）、`MISMATCH`（1）或 `UNAVAILABLE`（3，沒有 `pdftotext` 也沒有 pypdf；不會自動安裝）。空白、斷行、行尾拆字的連字號與引號形狀的差異不算錯；接到下一頁的句子算對；`...` 表示中間略過，前後要照原文的順序、在同一頁。圖表標題認得 `Figure 3:`、`Fig. 3`、`Table A-1`、`圖 3`、`表 2` 這幾類寫法；長表格中間一兩頁沒重複標題，仍算在同一張表裡，但最後一次出現標題之後的接續頁會回報成不在那一頁。870 頁的規格，一次約 5 秒。它不判斷引文支不支持說法；找不到印刷頁碼時不回報；沒有文字層的頁（掃描件）會說要用眼睛核對。加 `--conditions` 會另外列出每段引文前三句到後四句裡帶條件的句子，拿來和自己寫的比有沒有漏掉條件；引文的句子以冒號結尾時（「the following conditions are met:」），後面的清單也會列出來。它只列句子，不判斷有沒有漏。

`source outline` 讀 PDF 內建的書籤當章節目錄，`--level` 決定列到第幾層，`--find` 用正規表示式找標題，`--section` 只取那一節的文字（從它的標題切到下一個同層標題，去掉頁首頁尾（只比對前後各 40 頁，所以只在一章裡出現的頁首有時會留著）；標題的編號沒有抽出來也找得到）。頁上印的頁碼和檔案的頁碼不同時，兩個都列，例如 `(p. 195, printed 169)`；寫出處時用印的那個。`source table` 照頁面上畫的格線讀表格：每一列的最後一格是內容，前面各格接成路徑，例如 `331:328 > O > O > R > 29`；表格裡的表格帶著外層那一列，`-` 是空格子。`--field` 只列定義了那些欄位的列，縮寫（`SES`）或全名（`"Memory Space Enable"`）都可以；`--figure` 找有那張圖標題的每一頁，表格寫成 `"Table 7-4"`，標題只印一次的長表格會接著讀到表頭不再重複為止，並在 `before` 附上章節標題到圖之間的文字：整張表的適用條件常常只寫在那裡。兩個都要選用的 pdfminer.six（MIT），沒有就回 `UNAVAILABLE`（3），不會自動安裝。沒有書籤回 `NO_OUTLINE`，沒有畫格線的表格或掃描件回 `NO_TABLE`（都是 1），要看原頁。在兩份 NVMe 規格（870 頁與 177 頁）上，S24 留下的 27 個 bit 欄位全部對上自己的編號；整份 870 頁約 45 秒，單一頁不到 1 秒。

`draft compare` 找新稿子用到的技術名稱（欄位、狀態、命令），把寫完的部分怎麼說同一個名稱並排列出，少見的在前面；`--name` 指定名稱，`--common` 調整「太常見就不列」的門檻。它不判斷有沒有矛盾，要人或模型讀。`draft tone` 數十二種常見的 AI 中文習慣（段首粗體、自問自答的小標、空泛的形容等）每千字出現幾次，和使用者核准的文字比，多出兩倍以上又多出 `--margin` 次就列出來（`DRIFTED`，退出碼 1）；粗體佔全文的比例也比（Markdown 和 HTML 的標記，不含標題；樣式表設定的粗體看不出來）。它量不出文字好不好；種類參考 [speak-human-tw](https://github.com/Raymondhou0917/speak-human-tw) 與 [stop-slop](https://github.com/hardikpandya/stop-slop)（都是 MIT），規則是自己寫的。

`natural` 把一份作品和真人做的同類作品比，看它有多少模型的習慣。`natural text FILE --kind news|explain|speech|essay|story` 給 0 到 100 的分數：100 件真人寫的同類文字裡，有幾件的這些習慣比它少。90 以上回 `WARN`，附上是哪些習慣、在哪幾句、哪一段最像；不到 200 個中文字不給分。`natural motion` 讀 Lottie 檔或動作清單（JSON：`element`、`property`、`start`、`duration`、`easing`），看每個動作的長短、間隔有沒有變化。`natural voice` 讀 16-bit WAV，把停頓、一口氣的長短、音高和真人朗讀常見的範圍並排；它不給分數，因為每個人的念法差太多，換一批錄音就分不開。給 `--heard`（`templates/voice/listen.py` 聽寫的結果）就核對有沒有念錯字，聽起來不同就回 `MISREAD`，退出碼 1，因為那是錯誤，不是風格；聽寫自己也會聽錯，所以要去聽那幾個地方。數字聽寫出來都是「2024」，分不出念的是年份還是數量，所以另外列在 `listen_yourself`，要自己聽。`natural page` 用 [Impeccable](https://github.com/pbakaus/impeccable)（Apache-2.0，容器、斷網）找常見的 AI 網頁樣子，沒有那個映像回 3。分數只提醒，不擋；**它量的是習慣，不能證明是誰做的**，真人的作品也會超過 90（`checked.people_at_90`）。

`natural vote PAIRS.json --output vote.html` 做一頁盲測：兩份作品放一起，選哪一份比較像 AI 做的；答案另外存在 `vote.key.json`，頁面裡沒有。`natural tally vote.key.json --answers 我=碼 別家=碼` 算每個人猜對幾題、亂猜猜到這麼多的機率、分數和人的看法合不合；別家的 AI 要和人至少有 12 題都作答、七成五以上相同，才能拿來代替人。`natural learn WORKS.jsonl` 用自己的作品重新量標準（每列有 `kind`、`by`、`pair`，和 `text`、`moves`、`file` 其中一個；真人和模型的作品每一類至少各 10 件），之後用 `--reference FILE` 拿它來比。數字怎麼來、有什麼限制見 [tools.md](tools.md)。

`run` 的結果與可選紀錄包含完整命令參數，避免把密碼或權杖直接放進參數；工具不會自動辨識或遮罩秘密。

為降低大型或重複資料耗盡資源的風險，文字來源限 50 MB、50,000 行，HTML 另限 50,000 個文字單位；PDF 單次選取不超過 50,000 頁、抽取文字總計不超過 2,000 萬字元。超限明確報錯，不把未讀內容當成完整結果；可縮小檔案或 PDF 選頁，已知行號可用 `context extract`。不同來源的 `source diff` 另限兩側單位合計 10,000 且數量乘積不超過 400 萬，相同的正規化內容可直接比較；超過時先縮小本地比對範圍。輸出 `--limit` 不等於運算時間或記憶體上限。PDF 解析器仍可能在抽取單頁前消耗大量資源，這些限制不是隔離機制。


`page build` 把一份文字檔變成單一 HTML 教學頁：情境、編號圖、各節與出處、容易搞混、自我檢查；明暗主題與手機寬度都處理好，不載入外部檔案。`--edition en` 改輸出短版，`--fragment` 只輸出內文，給有自己版型的網站用。`page check` 不開瀏覽器就檢查：字比方塊寬、字疊在一起、線穿過字、方塊互相壓到、圖號不連續、`series.json` 訂的限制（每節粗體數、出處數、不該出現的寫法），給了 `--pdf 代號=檔案` 就逐條核對出處；有問題時狀態是 `PROBLEMS`（退出碼 1）。字寬是估計值；它看不出圖或文字的意思對不對。`page example` 產生一章範例。格式見 [teaching-page.md](teaching-page.md)。

`page review` 請另一家的模型（Codex CLI）拿來源核對教學頁，可以一次給好幾頁、好幾份來源（`--source 代號=檔案`，PDF、HTML、純文字或程式碼）。它在暫存資料夾裡只放這幾個檔，對方只能讀、不能連網路，並且每比對一句就要附頁碼和原文；程式再把每段原文找一次：在那一頁（`on-the-page`；沒有頁碼的來源另外列出行號 `line`）、在別頁（`on-another-page`）、找不到（`not-found`，放進 `not_counted`，不算數）。`to_decide` 是對方認為有問題的，`pages_without_a_statement` 是沒有人看過的頁。超過三分之一的原文找不到時，`next_steps` 會請你一次少送幾頁再問；`--focus` 不要規定「每段至少幾句」，那樣會換來編造的原文。沒有任何一句對得上、沒有一個命令印出來源的文字、或沒跑完，都回 `NOT_A_REVIEW`（退出碼 1）。**來源的全文會送出去**，很多規格和論文不允許，所以沒加 `--sources-may-be-sent` 就只回 `BLOCKED`（5），不會送；`--dry-run` 只顯示要送的提示。頁面裡有像金鑰或個人資料的內容、或專案不是 `personal` 模式時也不送；來源被擋下時，`blocked` 會說是檔名還是內容，內容列出行號（`lines`），不印出那一行寫了什麼。`--focus "先看哪裡、哪些已經談定"` 會附在提示後面。它核對的是「原文有沒有這句話」，頁面對不對還是要你讀。

`diagram create` 將 flowchart／sequence／state 的 JSON 模型轉成圖源；`--format mermaid` 預設採 `look: neo`。模型需有 1–15 個節點、每個標籤 1–12 個顯示字元（不計 `<br/>` 換行），超過就拆圖或明確映射短別名，不自動截斷。流程圖節點可加 `"shape": "decision"` 畫菱形，所有出線都需非空條件標籤；draw.io 也保留菱形。其他圖型直接改[圖解樣板](../templates/diagrams/README.md)，不另外包 JSON 語法。

`diagram transitions INPUT --state-column NAME [--group-column NAME] [--delimiter comma|tab|pipe] [--output FILE]` 先計算狀態轉移，再由 `diagram create FILE --format mermaid` 畫圖。輸入必須是 UTF-8、有唯一表頭的分隔表格，與副檔名無關；自由文字 log 需先明確正規化。上限 20 MB、100,000 筆及 15 個不同狀態，超限報錯；state 需為 1–12 字，不自動去除空白或合併狀態。依各群組的檔案列序，計入相鄰重複狀態；不按時間排序、不推定合法性、因果或末筆狀態的持續時間。輸出含來源 SHA-256、分組、筆數、轉移次數與相容模型；未指定輸出只回傳 JSON，指定輸出不覆寫已有檔案。

`diagram validate` 能辨識上述三類、block／block-beta、timeline、gantt 與前置設定，只檢查宣告及回報 neo 檔頭提示，不解析完整語法、不計算自寫圖的節點或字數。`render ... --execute` 才啟動原生工具，可用 `--tool` 與重複 `--tool-arg` 指定真正的 executable／JS 入口，保留既有輸出。缺 `mmdc` 回報 UNAVAILABLE，不安裝或改用 AI 生成圖片；成功輸出仍須檢查圖意與版面。[圖解範例](../examples/diagrams/README.md)與[trace 範例](../examples/trace/README.md)各列觀察範圍。

## 二進位檔：數值、位元欄位與 hex dump

`binary` 只需標準庫，唯讀指定的已儲存檔案，任何副檔名皆可。下列步驟在框架根目錄執行；已配置專案改用 `.agf/managed/agf-cli.md` 所列 CLI 路徑。`offset` 是從檔案開頭算起、以 byte 為單位的位移；整數參數可用十進位或 `0x` 十六進位。

先建立 8 bytes 的教學檔；這段只建立合成資料，若檔案已存在會拒絕覆寫。可以在 PowerShell 或 Linux shell 貼上整段：

```console
python -c "from pathlib import Path
p = Path('.agf/artifacts/bin-demo.bin')
p.parent.mkdir(parents=True, exist_ok=True)
with p.open('xb') as f:
    f.write(bytes.fromhex('34 12 AB 80 01 FF 00 41'))"
```

再讀兩個 bytes、讀跨 byte 欄位，以及查看完整原始排列：

```console
python scripts/agf.py binary bytes .agf/artifacts/bin-demo.bin 0x0 2
python scripts/agf.py binary bits .agf/artifacts/bin-demo.bin 0x3 7 2
python scripts/agf.py binary dump .agf/artifacts/bin-demo.bin 0 8
python scripts/agf.py binary bytes .agf/artifacts/bin-demo.bin 0 2 --endian big
```

第一個結果是 `value_hex: "0x1234"`、`value_decimal: "4660"`；第二個從 `80 01` 的第一個 byte 之 bit 7 開始讀 2 bits，得到 `0x3`／`"3"`。最後一個明確改為 big-endian，得到 `0x3412`／`"13330"`。`dump_lines` 每列含位移、至多 16 bytes 的 hex 及可列印 ASCII；控制字元顯示為 `.`，原始資料未被改寫。

| 命令 | 範圍與解讀 |
|---|---|
| `binary bytes FILE OFFSET SIZE [--endian little\|big]` | 一次將 1–64 bytes 當成無號整數；預設 little-endian |
| `binary bits FILE OFFSET BIT_OFFSET NUM_BITS` | `BIT_OFFSET` 0–7、`NUM_BITS` 1–64；固定 little-endian／LSB-first，最多跨 9 bytes |
| `binary dump FILE OFFSET LENGTH` | 1–4096 bytes 的原始 hex／ASCII；不做端序轉換 |

little-endian 表示低位元組在前；LSB-first 表示先從最低位元起算。它們是兩項獨立約定，不能因為檔案是 big-endian，就推定 bit 0 的位置。只提供欄位名、硬體位址或 signed／MSB 編號時，先核對規格及檔案對照，不直接猜參數。更大的檔案可分段讀，不先掃整檔。

成功數值包含 `raw_hex`、`value_hex`、十進位字串 `value_decimal` 及實際 `byte_order`；bits 另列位元順序、起點與寬度。共用資訊含要求／實得 bytes、開檔時大小與 `range_sha256`，後者只對實際片段計算，不是整檔雜湊，也不證明來源沒有並行變更。JSON 的十進位用字串，保留超過一般 JavaScript 整數精度的數值。

負數、零長度、超限或 `offset + 讀取量` 超過有號 64-bit 檔案位置時，讀檔前就拒絕。`bytes/bits` 檔尾不足回傳 ERROR 與非零退出碼，不輸出假數值；`dump` 則回傳已讀列、`PARTIAL`、要求／實得長度，退出碼為 1。上述示範改為 `dump ... 0 16` 就會得到 8／16 bytes 的部分結果；呼叫者必須檢查狀態與退出碼。缺檔、無權讀取及一般操作錯誤為非零；參數解析錯誤使用標準 help／錯誤輸出。

開啟前後都確認一般檔案，POSIX 系統可用時加非阻塞旗標，避免檔案被換成 FIFO（具名管道）後卡住；一般檔案的 symlink 仍可沿用系統讀取行為。虛擬或網路檔案系統也可能呈現一般檔案，類型檢查不證明內容是靜態快照。這不是沙箱，也不保證所有檔案系統的競態或特殊路徑皆被隔離。沒有 Python 時使用已安裝的 `python3` 或 Windows `py -3`，不自動安裝解譯器。端序語意參考 [Python `int.from_bytes`](https://docs.python.org/3/library/stdtypes.html#int.from_bytes)，檔案操作依 [Python `os`](https://docs.python.org/3/library/os.html)。

## 執行、檢查與交接

```console
python scripts/agf.py run --cwd . --timeout 10 -- python examples/learning/queue_walkthrough.py
python scripts/agf.py run --output-dir .agf/runs/queue-01 --max-chars 2000 -- python examples/learning/queue_walkthrough.py
python scripts/agf.py run --max-output-bytes 1048576 -- python examples/learning/queue_walkthrough.py
python scripts/agf.py check --root . --config templates/quality.framework.json --profile full
python scripts/agf.py task record --input examples/task.json --root . --output .agf/task.json
python scripts/agf.py task check .agf/task.json
```

`run` 會真的執行傳入的程式，需在當次授權內。它用參數陣列，支援 `--max-chars`、`--encoding`、逾時與截斷回報；`.cmd/.bat` 需專用接線。品質 JSON 的 `{python}` 換成目前 interpreter；空檢查不能通過。

輸出太長被截斷時，`stdout`／`stderr` 只放開頭。命令失敗或逾時的話，另外用 `stdout_tail`／`stderr_tail` 放最後一段（最多 4,000 字，也不超過 `--max-chars`），因為錯誤訊息多半在最後面。`check` 也一樣。命令通過或輸出沒被截斷時，沒有這兩個欄位。

`--max-chars` 只限制回傳文字。需要限制原始輸出時，另用 `--max-output-bytes N`，限制 stdout、stderr 合計保存的 bytes；品質 JSON 的單項 check 也可設 `max_output_bytes`。超限會停止命令並回傳 FAIL、結果內 `exit_code: 125`，CLI 自身退出 1；逾時仍為 124。恰好等於上限且完整結束可通過。`capture_complete: false` 表示證據不完整，`process_exit_code` 保留子程序實際退出碼；`stdout_bytes`／`stderr_bytes` 只代表已保存量，不能當成原程式總輸出，無法取得長度時為 `null`。即使子程序已回 0，輸出超限或擷取失敗仍不能通過；命令已執行，不應只為補回輸出而重跑可能有副作用的操作。

未指定 byte 上限時會持續暫存輸出，大量輸出仍可能耗盡磁碟。兩種模式都等待父程序結束及 stdout／stderr 管線關閉；後代若繼續持有管線，會等到管線關閉或逾時，逾時回報不完整擷取。這不代表後代若自行關閉或重新導向管線，便已經結束。上限不涵蓋 metadata、程式自行寫檔、記憶體或網路，也不是程序隔離。POSIX 會嘗試清除 process group；Windows 在父程序先退出、後代仍持有管線時，會回報 `parent_exited_descendants_unknown` 與不完整擷取，不能保證清除後代。需要完整診斷時提高上限或縮小命令輸出，不為補記錄自動重跑有副作用的命令。

需要保存診斷時，可選 `run --output-dir DIR`。路徑相對於呼叫 CLI 的目錄，不隨 `--cwd` 改變；目錄必須尚未存在，包含 symlink 在內的既有目的地一律拒絕。命令啟動前先建立並開啟三個檔案：`stdout.bin`、`stderr.bin` 保存已擷取 bytes，`result.json` 記錄退出碼、編碼、byte 數、摘要是否截斷及檔案路徑。超限、非零退出和逾時的輸出也會保存；未指定此選項時不留下額外紀錄。保存的內容沒有自動脫敏，依任務選擇本機位置與分享範圍。

POSIX 環境以 `0700` 建立最終保存目錄，不調整既有父目錄；其他平台依本機存取控制處理，這不是隔離或自動隱私保證。若命令完成後 metadata 保存失敗，回傳的 `evidence.metadata_saved` 為 false，並保留實際執行結果；命令的 PASS／FAIL 與紀錄是否存妥須分開看。先查原始輸出及當前狀態，不為補紀錄重跑已完成的寫入。啟動前的準備失敗可能留下新建目錄與空檔，錯誤會明示命令未啟動。

Task 記錄可明列任何本地檔案，不依賴 Git。`verification`、`next_steps`、`boundaries` 是可選的字串陣列，分別保留已做／未做的驗證、下一步及操作範圍；驗證項目應寫實際時間與結果位置。`checks` 也是可選的字串陣列，寫接手者要自己執行的核對命令和預期結果；`task handoff` 把它放在最前面一節。工具自動加入的 UTC `recorded_at` 只代表建立紀錄的時間，不代表剛重跑過測試。換到另一個工具（OpenCode、Codex）接手時要的五項也在紀錄裡（2026-11-29 加的）：`task_id`（沒給就產生一個，例如 `T-20261129-1530-a1b2`）、`task_status`（todo、doing、blocked、review、done，預設 doing）、`done`、`risks`，以及 `changed_files`：有 `--repo` 時由 git 補上未 commit 的路徑，分支也一併記下。交接的開頭先寫任務編號與狀態。`task handoff .agf/task.json --output .agf/handoff.md` 會核對證據並產生交接；舊版 v1 紀錄仍可讀取，未記載的續接資訊不會自行補造。

每個里程碑都寫一份完整的 task 紀錄太重時，用 `task checkpoint`：只寫已完成、進行中、下一步三種，可重複；`--risk` 另外記下一個 session 要知道的風險。加 `--repo .` 會補上分支、HEAD 與未 commit 的路徑，這些由程式收集，不靠記憶；加 `--append <交接檔>` 會把一段「檢查點」接在那個既有檔案的最後，不改動其他內容。例如：

```console
python scripts/agf.py task checkpoint --done "parse() 完成（a1b2c3d）" --doing "format()" --next "跑 format 的測試" --repo . --append HANDOFF.md
```

檢查點只會往後加，接手的人每次都要整份讀完。`task tidy HANDOFF.md` 列出可以收走幾個，加 `--apply` 把舊的移到旁邊的 `HANDOFF-archive.md`，只留最新的 5 個（`--keep` 可以改），其他內容一個字都不動。超過 10 個時，`task checkpoint` 和 `agf health` 會提醒。

只有選用 `--repo` 才保存 Git 身分；SVN revision 或其他版本條件可用原生命令取得並列為證據。hash 相同只是檔案身分檢查，接手仍需讀來源及目前變更。`git summary/scope` 維持 Git 專用，不包裝成通用版本控制 API。

Git 狀態無法可靠解碼為 UTF-8 時，交接紀錄會報錯，不將替代字元當成原始路徑。`git summary/scope` 和 `task record --repo` 會執行本機 Git：雖然 diff 已停用 textconv／external diff，Git 仍可能依本機設定啟動 clean filter（將工作檔轉換後再交給 Git 的外部程式）。對不可信的工作目錄或 Git 設定應先審查、使用適當隔離；這些命令不是 sandbox。停用文字轉換後，較早記錄的 Git 狀態雜湊可能改變；先檢查實際差異，再決定是否重新記錄交接。

### 踩過的坑

```console
python scripts/agf.py lessons add --input lesson.json --root .
python scripts/agf.py lessons list --target .
python scripts/agf.py lessons collect --target . --apply
python scripts/agf.py lessons status L-20261222-1257-40cc adopted --reason "寫進 practices"
```

`add` 把一次經驗記在專案的 `.agf/lessons/`；`collect` 收到只在這台電腦的共用資料夾；`status` 記下採用或不採用和理由，只改共用資料夾那一份。`list` 列出還沒決定的，重複發生的排前面，讀不懂的紀錄列在 `damaged`；`collected` 是 `false` 的要先 `collect` 才能記決定。改框架之前先看一次 `list`，才不會漏掉。

## 交給免費模型

```console
python scripts/agf.py ask --list
python scripts/agf.py ask --task review --deadline 900 --file change.diff --prompt "列出真正的缺陷，每項附行號與後果"
python scripts/agf.py ask --task review --deadline 900 --split --file guard.diff --file backup.diff --index review-index.md --prompt "列出真正的缺陷，每項附行號與後果"
python scripts/agf.py ask --task summary --file notes/article.md --dry-run
python scripts/agf.py project update --target ../my-project --data-mode commercial --apply
```

`ask` 把機械性的工作交給量過的模型：

- **任務類別**：review（第二意見初審）、summary（摘要）、quick-check（公開 repo 的快查）、check（連結、格式、文件核對）。
- **順序**：寫在 `adapters/models.json`，模型要先用 `evals/models/` 的已知答案題目量過，才能排進去。照順序叫；碰到限速、額度用完、過載或逾時就換下一個。
- **備援**：全部不能用時，退到 Claude Haiku 5.5。每天最多 1 美元，超過就停。每次呼叫前先在使用者設定目錄的 `ask-ledger.jsonl` 記下預留的 0.25 美元（用檔案鎖，同時跑兩個也不會一起過關），結束後改成實際花費；逾時或沒有回報花費時，預留的那筆就留著。`evals/models/run.py` 量 Haiku 時也照這個上限。
- **警告**：結果的 `warnings`（也接在 `summary` 後面）會說明兩種情況，有警告不影響退出碼。
  - review 是由備援的 Claude 回答的：如果改動也是 Claude 寫的，這次就不算另一家的審查。用 `--model` 指名 Claude 時不警告。
  - 閘道沒有回應：順序裡的模型其實一個都沒問到，要先把閘道啟動再重跑。
- **Codex**：經 `ask` 只收公開資料。它的唯讀 sandbox 只擋寫入、不擋讀取，送出的檔裡若藏了指令，可能讓它去讀私人檔。階段的正式審查直接叫 Codex CLI 看 repo，不經過 `ask`。
- **OpenRouter**：只准 `:free` 的模型，不會動到儲值。
- **只收公開資料的模型**：models.json 裡標了 `public_only` 的（例如會記錄提示文字的 preview 模型），碰到專案資料就跳過、換下一個。
- **輸入大小**：models.json 記了上限（`limit`：每次或每分鐘最多多少 token）的模型，估計的輸入超過上限就不送，直接換下一個，並在 attempts 寫明原因。
  - 估計刻意偏高：ASCII 每 3 個字元算 1 個 token，其他字元每個算 1.5 個。2026-12-05 那份 59 KB 的 Rust 與 diff，Groq 算出 16,381 個 token，估計值約多兩成。
  - 只記實際看過的上限。目前只有 Groq 免費方案的 gpt-oss-120b：每分鐘 8,000。
- **逾時**：`--timeout`（預設 300 秒）是每個模型整個回答的期限。以前它只管單次讀取，回答一點一點傳回來時永遠不會逾時：2026-12-05 設了 600 秒，結果等了 20 多分鐘。
- **總期限**：`--deadline`（選用，預設不限）是整個呼叫的期限，所有模型和所有段落加起來。
  - 每個模型最多等到 `--timeout` 和剩下時間兩者中較短的那個。
  - 時間到了以後，還沒試的模型和還沒送的段落都記成「沒有試」；每分鐘只能送一段的等待也算在裡面。
  - 2026-12-06 有一段初審在三個卡住的模型上各等滿 300 秒，所以初審建議用 `--deadline 900`。
- **密碼檢查與 token 數量**：`CLOUDFLARE_MAX_TOKENS = 4096`、`max_tokens: 8000` 這種「token 數量」的設定不算密碼。這裡的 token 是模型計算字數的單位。三個條件要同時成立：
  - 名稱是 token 數量的說法（token 或 tokens 的前一個字是 max、min、num、total、input、output、prompt、completion、context、reasoning 之一，或後一個字是 limit、count、budget、per、max、min、total 之一）。
  - 名稱裡沒有 key、secret、passw、pwd、credential、auth、api、bearer、session、access、refresh、private、cookie。
  - 值是 1 到 7 位的純數字。

  值只有 `true`、`false` 或 `null`（不分大小寫，後面可以有分號或逗號）的行也不算，例如 `vf_token = true;`：這是開關或空值，不會是金鑰。

  其他符合「名稱＝值」規則的行照樣當成密碼，同一個檔只要有一行是，整個檔就不送。
- **分段初審**（`--split`，只用在 review）：改動太大、可能送不進某些模型時用。
  - **先整份送**：先照順序把整個改動送出去，順序裡只要有模型收下並回答（例如上下文很大的 Gemini 3.5 Flash），就不分段。順序裡的模型都沒有回答，才切成幾段，每段再照順序送。分段之前，段落大小和索引會先算好，設定有錯就整個呼叫停下，什麼都不送。這是 2026-12-12 照 [Z9](../studies/research-2026-11/Z9-split-index.md) 的建議改的：分段時，模型容易把別段的函式當成不存在。
  - **每段多大**：不超過可用模型中最小的上限，也可以用 `--piece-tokens` 指定。
  - **怎麼切**：整個檔放得下就不切。放不下的 diff 先依檔案切，再依 hunk 切（hunk 是 diff 裡以 `@@` 開頭的一段修改），每段都重複那個檔的檔頭；其他文字依最外層的區塊切。先依功能把 diff 分成幾個檔、每個檔一個 `--file`，切出來的段落就會跟功能對齊。
  - **索引**：每段都附上整個改動的函式索引，並要求模型只回報這一段裡看得到的程式碼。`--index` 可以帶自己寫的索引（名稱、檔案、一句用途）；沒給的話會從 diff 自動產生，只有檔名和函式名。
  - **送的速度**：每分鐘有上限的模型，一分鐘只送一段。
  - **回報**：寫明分成幾段、每段由哪個模型回答。用這些意見時，要對照完整的改動再判斷，並在審查報告寫明初審是分段做的。2026-12-05 的 Raft 審查分段送出時沒有附索引，約 85 條意見沒有一條成立，多半是把別段的函式當成不存在。

**送出前的資料分級**：

- **私人**：一律不送，整個呼叫退出碼 5。要送的內容（檔與 `--prompt`）先用下面的規則看，再用釘住版本的 Gitleaks 在斷網的容器裡掃一次（2026-12-15 起），兩個都過才送：十二種服務的假金鑰，下面的規則抓到 8 種，Gitleaks 抓到 11 種，兩者合起來全部抓到。沒有 Docker 或映像檔時只靠下面的規則，結果的 `secret_scan` 會寫明。包括：
  - 金鑰、憑證與環境檔（`.env*`、`*.env`、`.envrc`、`*.key`、`*.pem`、`id_rsa*`、檔名有 credential、secret 或 password 的）。
  - 家目錄下所有以 `.` 開頭的檔與資料夾（`.ssh`、`.claude`、`.config`、`.bash_history`、`.gitconfig`、`.codex` 等），以及 `/proc`、`/etc` 這類系統路徑。
  - 內容裡看起來像金鑰或密碼的字串，包括 `API_KEY=...`、`password: ...` 這種沒加引號的設定行；`password = getpass()` 這種執行時才讀的不算。
  - 二進位或不是 UTF-8 的檔（例如 UTF-16），因為沒辦法檢查。
  - 沒有寫在設定名稱後面的登入資料：JSON Web Token、`Bearer` token、網址裡的密碼（`user:password` 這類範例字樣除外）、Slack 與 Discord 的 webhook，以及一行中間的 `api_key = 長字串`。
  - 還沒公開的檔裡的個人資料：e-mail（`example.com`、`.invalid` 這類保留給範例的網域與 `git@主機` 除外）、電話（台灣手機與 `+` 開頭的國際號碼）、台灣身分證字號與信用卡號。身分證字號與卡號要通過檢查碼，一般的長數字不算。姓名、地址、客戶名單沒有固定的形狀，**認不出來**，所以「沒擋下」不代表沒有個資。
  - 不在這次呼叫的專案裡、又沒公開的檔。
- **公開**：已追蹤、沒改過、和 origin 的遠端分支上是同一份，而且 origin 是公開的 repo。追蹤的是本機分支或另一個 remote（例如私人的 fork）都不算。repo 是否公開用 `gh api` 查，快取一天。
- **專案**：其他檔，以及 `--prompt` 的文字。

**專案的資料模式**記在 manifest 的 `data_mode`，由 `project install/update --data-mode` 設定。`ask` 從 `--root` 往上找最近的 `.agf/manifest.json`；送出的檔分屬不同專案時，取最嚴的模式。manifest 沒寫模式、讀不懂或寫了別的值時，當成 `off`；完全不在 agf 專案裡時，當成 `personal`，結果會寫 `"data_mode_from": "default"`，並提醒商用產品要改用 commercial。

- `personal`：公開與專案資料可以送 models.json 裡的任何模型。新專案沒指定時用這個，`project plan` 會寫明，並提醒商用產品加 `--data-mode commercial`。替使用者安裝時，先問這個專案是不是商用產品：程式分辨不出來。
- `commercial`：外部模型只收公開資料，專案資料只給 Claude（Haiku 備援）。專案規則另外多一句：用到任何第三方的程式碼、套件、素材、模型或資料集之前，先列出它的授權與商用義務，請使用者確認（2026-12-15 起）。
- `off`：什麼都不送，也不裝 model-routing 模組。2026-11-29 以前配置的專案，沒指定就是這個。

personal 與 commercial 都會打開 model-routing 模組，常駐規則多一句「機械性的工作先用 `agf ask`」。這個模組宣告了 `network`、`run_commands`、`read_secrets` 權限：政策檔擋這些權限時，要用 `--data-mode off` 配置。

閘道的 key 從權限 600 的檔讀，別人讀得到時拒絕。專案的事件紀錄只記任務、模型、成敗、資料等級與 token 數，不記送出的內容。`--list` 列出任務、模型、量測結果、今天的備援花費、這台電腦有沒有閘道的 key，以及閘道連不連得上。沒有架閘道時它會直說這個命令可以不用；要架，見[安裝說明](setup.md)。

OpenCode 與 Codex 開新 session 時讀的是 AGENTS.md。新配置的專案，框架產生的 AGENTS.md 會指到最新的交接；你自己寫的 AGENTS.md 不會被改寫，沒有指到交接檔時，`project status` 的 `handoff_notices` 會提醒。

## 請另一家的模型正式審查

```console
python scripts/agf.py review --base 上次審過的commit --intent-file intent.md --out review.md
```

`agf ask --task review` 是便宜的初審，只看得到送出去的檔。`agf review` 是正式審查：請 Codex CLI 自己讀 `--base` 之後的 commit，也可以執行程式和測試。

- **它拿到的是乾淨的複本**：只有從 `--base` 到 `--head` 的 commit，沒有更早的歷史、別的分支、作者的名字和 email、被 Git 忽略的檔，也沒有還沒 commit 的修改（結果的 `uncommitted_not_reviewed` 是有幾個檔沒審到）。複本用完就刪，它改不到你的專案，也不能連網路。
- **擋不住的**：它的沙箱仍然讀得到這台電腦上的其他檔案。結果的 `outside` 列出它的命令提到哪些複本以外的路徑；只看命令的文字，程式裡面自己開的檔看不到；`../` 開頭的路徑從複本最上層算。submodule 的內容不在複本裡，有改到的列在 `submodules_not_reviewed`。
- **怎樣才算審過**：執行失敗、逾時、中途停掉、沒有執行過任何命令，或沒有寫回答，都回 `NOT_A_REVIEW`、退出碼 1。
- **什麼不送**：資料模式不是 `personal` 的專案；要審的 commit 裡有檔名像金鑰的檔；改到的檔或 commit 訊息看起來有密碼，或檔裡有個人資料（會列出哪個 commit、第幾行）。後來的 commit 刪掉了也算，因為歷史裡還讀得到。看過確定不是真的，才加 `--looked-at 那個檔`。這些 commit 沒改到的檔也看，第一次用在一個專案時會一次全部列出來；看過之後加 `--looked-at-unchanged`，以後只看改到的檔。
- **`--intent-file`**：逐點寫這次改動要做到什麼、最該檢查哪裡。`--dry-run` 只檢查並列出要送的文字。

## Hooks 與範本

Docker 範本是執行 `doctor` 的最小示範，不包含完整框架。從框架根目錄使用 `docker build -f templates/Dockerfile -t agf-doctor .` 時，Docker 會讀取同目錄的 `templates/Dockerfile.dockerignore`；它允許的原始程式檔只有 `agf/*.py` 與 `scripts/agf.py`，Dockerfile 也只複製這些檔案。Docker 仍需把 Dockerfile 和忽略檔本身送給 builder（建置器），這些檔案也不應包含秘密。建置會取得基礎 image，執行前應依當次授權處理。

若透過 `integration template` 匯出，需同時匯出 `dockerfile` 和 `dockerfile-ignore`，把後者命名為「Dockerfile 檔名加上 `.dockerignore`」並放在 Dockerfile 旁；例如 `Dockerfile` 搭配 `Dockerfile.dockerignore`。Dockerfile 專屬忽略檔會優先於 context 根目錄的 `.dockerignore`，因此不能以為兩者會自動合併。通用的 `dockerignore` 範本另需放到 context 根目錄並命名 `.dockerignore`，用途與專屬白名單不同。兩者都不保證辨識所有秘密：檢查實際 build context、允許的來源檔、使用的 builder 與影像，再決定是否建置或分享。Docker 端的行為見[官方文件](https://docs.docker.com/build/concepts/context/#dockerignore-files)。

另一個 doctor 範本可從框架根目錄執行 `docker compose -f templates/docker-compose.yml run --rm doctor`。Compose 預設以該設定檔所在目錄解析相對路徑，兩個唯讀掛載分別指向框架的 `agf/` 與 `scripts/agf.py`；使用 `--project-directory` 或搬移設定檔時須重新核對路徑。唯讀掛載仍讓容器讀取整個 `agf/` 目錄，請先檢查內容；`network_mode: none` 不阻止事前拉取 image。掛載與權限需依實際 Docker／Windows 環境驗證。

```console
python scripts/agf.py integration list
python scripts/agf.py integration template quality
python scripts/agf.py integration template opencode-plugin
python scripts/agf.py integration hook --target ../my-project --kind git
```

Git hook 與 OpenCode plugin 依同一 manifest 選共享來源或工具副本。先確認目標的 `.agf/quality.json` 是真正需要的檢查；Git hook 保留既有檔案，AI hook 先看版本相關接線計畫。OpenCode 範本只對成功的 edit/write 執行 quick checks，沒有涵蓋所有 shell、patch 或外部修改。

`check --profile periodic` 只跑在 `profiles` 裡寫了 `periodic` 的檢查，給很慢、平常不跑、卻最容易悄悄壞掉的檢查用：文件教讀者執行的示範、README 裡的命令、在新目錄從頭建置。`integration template quality` 的範本附了這三種的例子，換成專案真的有的腳本，沒有的就刪掉。宣告一個階段完成或打 tag 之前，`full` 和 `periodic` 都跑一次。

`check` 的整體結果有四種。`PASS`：全部通過，而且跑的途中來源沒變。`FAIL`：至少一項失敗（退出碼 1）。`BLOCKED`：某一項的程式找不到，所以沒有跑，其他項照樣跑完；這不算通過，也不算失敗（退出碼 3）。`STALE`：開始與結束各記一次來源指紋（HEAD 加上已追蹤檔案的 staged 與 unstaged 差異的雜湊），兩次不同，表示結果不屬於同一個版本，要重跑（退出碼 1）。沒有追蹤的新檔不在指紋裡；不在 Git 裡時，`sources.available` 是 false。每一項可以寫 `proves`，說明通過代表什麼、不代表什麼，結果原樣帶出。`--report 路徑` 把整份結果另存成收據檔（覆蓋舊的），路徑相對於執行命令的目錄。工作目錄寫錯照舊在開跑前就報錯，因為那是設定錯誤，不是環境缺工具。

Git hook 的 `--apply` 與 `check --profile quick` 共用設定驗證：檢查名稱、參數陣列、profiles、工作目錄、timeout 及 encoding，並要求至少一項 quick 檢查。無效設定會在寫入 hook／安裝紀錄前拒絕；安裝時不執行設定中的命令。實際執行檔是否可用、命令是否成功，仍要在授權範圍內執行檢查確認；安裝成功不代表檢查已通過。

額度用完、對話被壓縮或換模型時，用 continuity hooks 把狀態留在檔案裡：`integration template claude-continuity-hook` 取得程式，`integration template claude-continuity-settings` 取得設定寫法。
它們做的事：session 開始時，若專案有交接檔（預設找 `HANDOFF.md`、`.ai/HANDOFF.md`、`docs/HANDOFF.md`）或上次留下的檢查點，提醒 AI 先讀；恢復一個快取已過期的舊對話時，告訴使用者重新讀入的估計費用。壓縮前要求摘要保留任務、決定、commit 與下一步；壓縮後、API 出錯（例如額度用完）、session 結束、換模型前，把 git 狀態、錯誤、AI 最後一則訊息與壓縮摘要寫進 `.agf/checkpoints/latest.md`（另留最近 10 份）。換模型時若快取還熱、重新寫入估計超過 0.5 美元，顯示費用提醒，預設不擋。AI 準備結束時，若這個 session 在交接檔最後一次修改或 commit 之後又做了 commit，提醒更新一次。
設定加 `"save_prompts": true`，並在 `UserPromptSubmit` 事件裝 `claude-continuity-hook.py user-prompt <設定檔>`，hook 會留下這個 session 使用者說過的話（每則最多 2,000 字、最多 20 則），檢查點附上最新的 5 則；這一段太長時，先捨掉較舊的。存下的檔案在 `.agf/checkpoints/`，7 天沒用到才刪除。這是為了「重要的決定只在對話裡說過」的情況：session 被截斷之後，新的 session 從檢查點看得到它。預設關閉，因為打進對話的東西可能有密碼或金鑰；開啟前確認 `.agf/` 不會被 commit 或分享。沒有交接檔也沒有檢查點時，它們什麼都不輸出，不增加 token。檢查點只有程式收集得到的事實，計畫與決定仍要寫在交接檔裡。`.agf/` 若不在專案的 `.gitignore`，記得加上。2026-11-18 用 Claude Code 2.1.325 的無頭 session 實測：SessionStart、Stop、SessionEnd 都會觸發；PreCompact、PostCompact、StopFailure（包括額度用完時會不會觸發）、PreModelSwitch 只有單元測試，Stop 的提醒模型有沒有照做也沒有實測。同一天的量測裡，4 個接手的新 session 都先讀了檢查點，但工作狀態本來就在檔案裡，沒有省到錢（[量測紀錄](../studies/research-2026-11/G-measurement-2026-11-18.md)）。

原生權限擋不住的寫法（`git -C . push`、`sh -c`、從上層目錄啟動的 session），改用 guard hook：`integration template claude-guard-hook` 取得 PreToolUse hook 的程式，`integration template claude-guard-settings` 取得加進設定檔的寫法，再用一個 JSON 列出受保護的路徑。裝在 `~/.claude/settings.json` 時每個 session 都生效。它只看命令列，看不到程式執行後做的事或執行時才組出的命令；它防 AI 手滑，不防被操控的 AI。已知擋不住、也不打算再補的寫法：同一行裡定義又使用的 shell 或 Git 別名、`busybox sh -c`、由 `xargs` 從輸入讀到的子命令、腳本、`make`、`curl`。`gh` 與 `glab` 只放行讀取的命令（`view`、`list`、`status`、`diff`、`checks`、`checkout`、`download`、只用 GET 的 `api` 等），其他（開 PR、觸發 workflow、設定 secret、留言、印出登入 token）都擋，由使用者自己做。MCP 工具的名稱看得出是推送、開或合併 PR、建立 release、刪 repo，或是 GitHub、GitLab 伺服器上不是讀取的工具，也擋。會關掉 guard 的設定檔（各工具的 hook 與設定、`.claude/settings*.json`、`agf-guard.json`、`.agents/hooks.json`、`.git/config`）不能用 shell 或 patch 寫，只能用 Edit、Write，內容才檢查得到、也會先備份。讀不懂的呼叫一律擋。路徑裡的 shell 變數，同一行前面設過的（`R=dir; rm $R/x`、`export R=dir`）、`$PWD` 與環境變數會先代入；刪除類命令的路徑還留著看不懂的東西（沒設過的變數、`$(...)`、反引號、`${X:-y}`、`$1`、迴圈變數）時，只要設了 `delete_protected_paths` 就擋下，請把路徑寫出來或由使用者執行。heredoc（用 `<<EOF` 把多行文字接在命令後面）的內容，只有交給 shell 執行時（例如 `bash <<'EOF'`）才當命令檢查，其他時候只檢查會展開的 `$(...)` 與反引號；涵蓋與不涵蓋的寫法見程式開頭的說明與 `tests/test_guard_hook.py`。

設定檔還有三個鍵（2026-11-29 加的）：

- `worktree_roots`：Worktree（同一個 repo 開出的第二個工作目錄，各自在不同分支上改）可以放的地方。受保護的 repo 與它的 worktree 裡，只有 `git worktree add`、`move`、`remove` 而且路徑在這些目錄內才放行；`--force`、放在別處、直接 check out 受保護的分支都擋。沒給分支時 git 會用資料夾名稱當分支名，所以 `git worktree add ~/src/agf-wt/main` 也擋。之後在 worktree 裡照常 commit 到它自己的分支。
- `protected_branches`（預設 `["main", "master"]`）：只要一個 repo 共用的 `.git` 在受保護路徑裡（也就是受保護的 repo 與它所有的 worktree），會動到這些分支的命令都擋：分支被 check out 時的 commit、merge、rebase、reset、cherry-pick、revert、am、pull；rebase 它；`branch -f/-d/-D/-m/-c` 或建一個同名分支；`update-ref` 它（HEAD 是它時的 `update-ref HEAD` 也算）、`symbolic-ref` 指向它；`checkout`、`switch` 到它；目的地符合它的 fetch refspec（含 `*`）。從它開一個新分支（`git checkout -b topic main`）照樣可以。用 `-C`、`--git-dir` 或寫在命令前面的 `GIT_DIR=` 指到受保護的 repo 也一樣。其他 repo 不受影響。
- `delete_protected_paths`：你列出的目標開發專案。裡面的 `rm`、`rmdir`、`unlink`、`shred`、`truncate`、`find -delete` 與 `find -exec rm`（每一個起點都看），以及會刪檔或丟掉工作的 git 命令（`clean`、`reset --hard`、`checkout --`、`switch -f`、`restore`、`git rm`、`branch -d/-D`、`stash drop/clear`、`worktree remove --force`）都擋，由你自己跑；專案裡的 symlink 指到別處時，刪掉它也擋。沒涵蓋：把檔 `mv` 出專案、沒有 `--` 的 `git checkout <commit> <path>`。暫存目錄不要列進來。

Worktree 不是沙箱：檔案權限和原本一樣，guard 也照樣只看命令列。把 guard 自己的設定目錄（例如 `~/src/.claude`）加進 `protected_paths`，設定就只能由你改。新的鍵要等新版 hook 生效之後才能寫進設定檔：舊版 hook 看到不認識的鍵會拒絕所有呼叫。

Claude Code 的原生權限可從 `integration template claude-permissions` 取得範本：擋受保護目錄的 Edit 與 Write，也擋 `git push` 與建立 PR／MR。把 `//ABSOLUTE/PATH/TO/PROTECTED/**` 換成實際的絕對路徑（`//` 開頭表示從根目錄算起），審閱後再合併進專案的 `.claude/settings.json`；`project install` 不會替你寫入。佔位路徑沒換掉時，Edit 與 Write 的規則什麼都不保護。這份設定只在 Claude Code 從該專案目錄啟動時載入；從上層目錄啟動的 session 用不到它。2026-11-16 用 Claude Code 2.1.325 實測（每種情況一次）：Read 的規則擋下 Read、Glob 與 Grep；Edit、Write 的規則擋下這兩個工具，`cp` 寫進被保護的路徑也被擋，`python3 -c` 卻寫得進去。命令規則只比對開頭：`git push`、`gh pr create`、`glab mr create` 被擋，`git -C . push` 沒有。允許的工具裡沒有 Bash 時，`find`、`head` 這類唯讀命令仍會在工作目錄裡執行；要整個拿掉 Bash，用 `--disallowedTools Bash`。逐項紀錄與沒驗到的部分見 `adapters/claude.json` 的 `permissions`。這些規則只比對開頭，真正擋得住的是 guard hook；授權下的 push 在 `agf safe-remote` 裡執行，和這些規則不衝突（`docs/delivery.md` 的「臨時授權」）。

MCP 選用改查[工具指引](tools.md)，不維護另一套 Python 名單與未實測的跨 host 設定產生器。Commit 理由直接依[寫作指引](writing.md)和目標專案慣例撰寫，純文字拼接不再需要 `git intent`。v0.2 因此移除 `integration mcp` 與 `git intent`；其他 helper 依實際增益選用。
