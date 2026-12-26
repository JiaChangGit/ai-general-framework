# 現在能做什麼、還缺什麼、接下來往哪走

更新日期：2026-12-22。這一頁給第一次看這個框架的人一個總覽；怎麼操作看 [CLI 操作](../cli.md)，每一輪改了什麼看 [CHANGELOG](../../CHANGELOG.md)。

框架由三種東西組成：給 AI 讀的規則與 skill、擋得住操作的 hook，以及一組小工具（`agf`）。它不是模型，也不會自己指揮模型；平常做事的仍是 Claude Code、Codex CLI 這些工具，文件裡叫它們「宿主」。

## 現在有的功能

### 裝進專案

| 功能 | 入口 |
|---|---|
| 一行裝好：看檔案猜是哪一類產品，只裝核心和需要的包；做到一半缺哪一包，AI 自己加；有新版時先比較、給建議 | `install.sh`（Windows 是 `install.ps1`）、`agf install` |
| 接上守衛：第一次安裝時問一次，寫完當場試它有沒有擋；一行可以拿掉 | `agf install guard` |
| 預覽、安裝、更新、回復；你改過的檔案不會被蓋掉 | `agf install plan／install／update／rollback` |
| 拿掉一個 skill 或整個框架；你改過的檔留著並列出 | `agf install remove --skill`、`agf install uninstall` |
| 審查、核准、安裝別人的 skill，沒有 `module.json` 也可以；核准要使用者的授權 | `agf install module vet／approve`、`--module` |
| 檢查裝好的檔案有沒有被改、入口有沒有接上 | `agf install status` |
| 11 個模組、2 個 skill，只裝選到的；新專案預設不裝 skill | `agf install module list`、`--skill`、`--module` |
| 支援 Claude Code、Codex CLI、Antigravity（`agy`）與 OpenCode | `--host`（`agy` 用 `gemini`） |
| 只用 Claude Code 的人用外掛裝 skill；guard 是另一個外掛 | `/plugin install agf-skills --marketplace JiaChangGit/ai-general-framework` |
| 你自己的工作習慣放在個人設定，安裝時附在專案規則最後 | 使用者設定的 `rules` |

安裝只寫規則、skill 與指引。預設的「不留 AI 痕跡」另外在 Git 專案寫 `.git/info/exclude` 的一段與 commit-msg hook，預覽的 `outside_managed_files` 會列出來，`--keep-ai-traces` 不寫。guard 會先問過使用者才接，AI 替人安裝時不會自己接；續接 hook 要照 [交付指引](delivery.md) 自己接。

### 幫 AI 把事情做對

- **先問再動**：會改變結果的問題在開始時一次問完，附上建議。想在動手前把所有決定一題一題談完時，叫用 `align-with-me`。
- **審查**：`agf ask review` 請另一家的模型自己讀 commit、跑測試，沒審到會說沒審到。
- **研究與教學**：`agf read` 照章節與表格讀規格、核對引用；`agf make page` 把一個資料夾的 Markdown 和圖做成教學網頁，並拿 PDF 核對出處，`agf make page review` 請別家的模型拿來源逐句核對它；`agf limits fresh` 在全新的容器裡照 README 走一次。
- **資料庫**：`review-sql`。

### 擋住危險的操作

- **guard hook**：在命令執行前擋下直接 push、`gh` 與 `glab` 除了讀取以外的命令、會改 GitHub 的 MCP 工具、sudo、略過檢查、刪除目標專案的檔案、用 shell 改設定檔。它防的是 AI 手滑；**被操控的 AI 寫個腳本就能繞過**，已知的限制列在 [交付指引](delivery.md)。
- **臨時授權**：使用者在自己的終端機輸入密碼，開一個限路徑、限種類、最長 48 小時的授權。AI 偽造不了。
- **先備份再做**：`agf safe git`、`agf safe push`、`agf safe delete`；`agf safe backups` 列出與還原。
- **推送前掃密鑰**：掃要推的整段歷史，有發現就不推，並列出檔案、行號與 commit。再掃一次遠端還沒有的 commit，這次不理會專案自己的例外；只有例外放得過的，要使用者的授權。預覽列出真正的推送網址。
- **第三方內容**：`agf install module vet` 固定版本、掃描、隔離試跑，再由人看過；`agf safe scan` 跑 Gitleaks、Trivy、Semgrep 與 Zizmor。
- **不留 AI 痕跡**：新配置預設把 AI 工具檔排除在版本庫外，commit 也不准加 AI 署名。`agf check traces` 檢查殘留。對方專案要求揭露 AI 使用時，照對方的規定。

### 換模型、換對話也接得下去

- 交接檔的規則、`agf start handoff`、額度用完或對話壓縮時自動留紀錄的 hook（存檔前會遮掉看起來像金鑰的內容）。
- `agf ask review`：請 Codex CLI 正式審查一段 commit；它讀一份乾淨的複本，可以執行測試，沒有真的審到會說沒有。
- `agf ask`：把初審、摘要、快查交給其他模型，依資料等級決定能不能送。看得出形狀的私人資料不送（金鑰、密碼、e-mail、電話、卡號、身分證字號）；姓名、地址與客戶名單認不出來。開發商用產品時用 `--data-mode commercial`。
- `agf start pack`、`agf start unpack`：換電腦時，把喜好、工作習慣、交接和筆記打包成一個檔自己帶過去。
- `agf start lesson`：把踩過的坑記成別人看得懂的紀錄，核准後才寫進規則。

### 讀資料與留證據

- `agf read`：有限制地搜尋與摘錄文字、PDF 與二進位檔；`agf read cite` 核對引文、頁碼與圖號，`agf read outline`、`agf read table` 沿書籤找章節、照格線讀表格。
- `agf make page`：用 VitePress 和 D2 做有圖、有出處的教學網頁，並拿 PDF 核對每個出處；`agf make page site` 用 lychee 找斷掉的連結。
- `agf make text`：新稿子和寫完的部分對照同一個名稱的說法；和核准的文字比較寫作習慣。
- `agf make diagram`：產生 Mermaid、draw.io；`agf check`、`agf check run`：執行命令與檢查，保留退出碼與輸出。
- `agf check alerts`：查用到的第三方工具有沒有資安消息，建議更新或退回哪一版。
- `agf start`：一次看完一個資料夾裡的所有專案，列出等人處理的事；`agf check framework`、`agf check package`、`agf check tools`：檢查專案、框架本身與環境。
- [外部資源資料庫](../ecosystem/README.md)：390 筆工具與專案的授權、資料流向與限制，加上每個主題先看哪個、上次學到什麼、何時再看。

## 有什麼證據

| 量了什麼 | 結果 | 要小心的地方 |
|---|---|---|
| 裝與不裝，四類共 24 題短任務，Opus 5.5 | 平均多 15.8 個百分點（區間 +1.0～+30.7） | 幾乎只來自「先問再動」與「跨對話接手」，拿掉其中一類就不成立；另外兩類（照證據、工程判讀）看不到差別 |
| 後來改過交接規則，重量接手的 6 題 | 差距 +96.7 個百分點（上一列的接手類是 +23.3） | 兩組各一次 |
| 同一批任務的花費 | 裝了之後每題約 1.57 倍；縮短規則後約省 7% | 省錢是確定的；「分數沒有變差」在事先定的判定沒有過，追加量測後才過，只能參考。長任務沒有量過 |
| 沒裝、瘦身前、瘦身後，三類工作共 9 題各 3 次，Opus 5.6 | 文字盲評：瘦身後對沒裝 16 勝 1 平 1 負，對瘦身前 16 勝 2 平。程式評分 163、171、171（滿分 171），差別只在「先問再動」和「記得之後的決定」 | 評審是兩個 Sonnet，和受試的是同一家；花費仍是沒裝的 1.6 倍，瘦身沒有讓短任務變省；韌體和網站的題目三組都滿分；[紀錄](../../studies/records/three-kinds-2026-12-25.md) |
| 同一批任務，Haiku 5.5 | 看不到好處，花費同樣是約 1.54 倍 | 便宜的模型不能代替 Opus 量這套題 |
| 2026-11-29 加的 9 個 skill，和不裝比 | 最近一次量測沒有一個比較好，全部退役；最後 5 個用 Sonnet 5.6 量，不裝時主要成果也有 5/6 以上 | 每題 2 到 3 次，題目短；換模型要重量，`test-first` 在 Sonnet 5.5 上曾經有幫助；[紀錄](../../studies/records/default-off-skills-2026-12-23.md) |
| 換 `agy` 接手 | 裝 6/6，不裝 1/6 | 每題只跑一次 |
| 換 Codex 接手 | 第一輪 5/6 沒達標；修正一句規則後 11/12 | 兩輪不合併 |

細節與原始判定在 [studies/](../../studies/README.md)。沒有列在表裡的功能，有測試確認程式照設計執行，但沒有量過對成果有沒有幫助。

外部研究的方向一致：規則檔與 skill 加得越多，花費越高，好處卻常常量不到（例如 [AGENTS.md 的評估](https://arxiv.org/html/2602.11988)、[SWE-Skills-Bench](https://arxiv.org/html/2603.15401)、[SkillsBench](https://arxiv.org/html/2602.12670v1)）。所以這個框架不追求功能數量。

## 還沒做、或做了但還沒驗證

**還沒有的功能**
- 能單獨發布的安裝套件。Claude Code 外掛只帶 skill 與 guard；規則、指引與 `agf` 工具仍要保留一份 checkout。
- 簡報、配音與影片的產生引擎；只有指引，實際產生要靠已經有的工具。
- 真的陌生人用過的結果。2026-12-22 在一套全新的 Kali Linux 照 README 走過一次，找到的五個問題已修；2026-12-23 起有 `agf limits fresh`，在全新的 Ubuntu 容器裡照 README 的命令走。兩者都不能代替人。外掛在空的 Claude Code 設定裡裝過，skill 和 guard 都有作用，見[驗證紀錄](../../studies/records/verification.md)。

**擋不到的**
- 程式執行之後做的事，例如腳本裡面再去推送或刪檔。guard 不是沙箱；推送的憑證在 AI 執行的程式拿得到的地方，就擋不住刻意的推送。照 [交付指引](delivery.md) 的「把推送的憑證和模型隔開」開沙箱之後才擋得住。
- 同一行裡定義又使用的別名、`busybox sh -c`、`xargs` 讀到的子命令：這類刻意的寫法不再補。
- Windows 桌面上的 Codex 與 Antigravity：沒有接。

**有程式，但沒有在真實情況驗證過**
- `review-sql` 有沒有幫助：2026-12-23 比過，要點平均 100% 對 92%，沒有達到事先定的標準（高 10 個百分點）；差別是五個裡最大的，使用者決定留下。它和題目用到的 20 條 PostgreSQL 說法，2026-12-23 在真的 PostgreSQL 18.7 上都成立（`evals/database-review/postgres_facts.py`）；其他資料庫沒有試過。`align-with-me` 2026-12-18 比過（3/4 對 0/4）。
- 中文的真掃描件，以及歪斜、有污點或手寫的紙本。2026-12-23 量過兩份 NASA 的英文掃描件、兩份雙欄英文論文、三份中文公文和自己做成圖片再 OCR 的兩份，見[驗證紀錄](../../studies/records/verification.md)。
- 網頁、DevOps 與創作的真實任務。
- 續接 hook 的自動壓縮（對話太長時自己觸發的那種）。手動壓縮的前後、請求失敗、換模型前，2026-12-23 都在真的 Claude Code 裡觸發過，見[驗證紀錄](../../studies/records/verification.md)。
- macOS：**還不支援**。2026-12-15 在 GitHub 的 CI 上試過：第一次 96 個測試沒過，同一天修了四次之後只剩一個，也已修正，但之後兩次 GitHub 都分不到 macOS 的機器，沒有跑完。使用者決定短期不處理，CI 只跑 Linux 與 Windows；要支援時，把 macOS 加回 `.github/workflows/ci.yml` 的 `os` 那一行。

## 改進方向

以下是排好的方向，不是承諾的時程；每一步都寫了怎樣算做到，做不到就不說有改善。

| 順序 | 做什麼 | 怎樣算做到 |
|---|---|---|
| 1 | 補 guard、推送掃描與資料外送的漏洞，改正文件 | 每個漏洞有修正前失敗、修正後通過的測試（2026-12-15 完成） |
| 2 | 把推送的憑證和 AI 隔開：縮小權杖權限、作業系統層的沙箱、授權記下推送網址 | AI 執行的腳本推不上去；走 `agf safe push` 推得上去（沙箱範本與授權記網址 2026-12-15 完成；sandbox-runtime 與 Claude Code 的沙箱範本都在一個真實專案試過；沙箱外用 `agf safe push` 實際推送已用過多次） |
| 3 | 讓別人裝得起來：Claude Code 外掛、英文說明、macOS 的 CI；作者自己的偏好移出公開規則 | 在空容器只照 README 就能裝好並用到一個 skill（外掛、macOS 的 CI、偏好移出、英文的 README 與三份主要文件、空容器安裝 2026-12-15 完成；macOS 還沒跑過） |
| 4 | 能審查、安裝、移除別人寫好的 skill | 挑幾個現成的 skill 專案，三個步驟都走得完（2026-12-19 用 superpowers、mattpocock/skills、humanizer 走完） |
| 5 | 縮減固定成本：一次拿掉一件規則重量 | 花費下降，「先問再動」與「接手」的分數沒有變差（2026-12-19 結束，規則不動：估算再拿掉兩段約只省 1.7%，不值得量，見[第 5 輪規格](../../studies/records/round5-spec-2026-12-19.md)） |
| 6 | 一次一個領域，用真實任務驗收，先從論文與規格開始 | 先寫判定標準；和不裝比，沒有比較好就不收（規格與教材 2026-12-22 做完：一個公開網站的 NVMe 題庫和 20 章 PCIe 教材；題庫先寫幾冊和不用框架的比過，見[比較結果](../../studies/records/round6-site-comparison-2026-12-19.md)，PCIe 沒有做對照。影片和小說做過樣本，2026-12-25 使用者決定停在這裡，工具和指引留著） |
| 7 | 瘦身和省 token：逐一看每個命令、指引、範本有沒有人用、有沒有效，沒用的拿掉或合併 | 每次開工讀進來的變少，短任務的花費低於現在的 1.57 倍，「先問再動」與「接手」的分數沒有變差（2026-12-25 做完四輪：分數沒有變差、寫的文字變好，但花費還是 1.6 倍，這一項沒有達到，見[紀錄](../../studies/records/three-kinds-2026-12-25.md)） |
| 8 | 隔天接手更順：交接、經驗、使用者的習慣整理成接手要讀的一頁 | 換一個對話、換一家的 AI，只讀那一頁就接得上，不用使用者重講（2026-12-25 做好 `agf start step` 和三家的 hook；Claude Code、Codex、Antigravity 在一個公開的小專案上輪流接手，都接得上，每種情況只試一次，見[紀錄](../../studies/records/takeover-2026-12-25.md)） |
| 9 | 除錯和找根本原因：先重現、先寫下證據再修 | 用幾個真的錯誤比過：修的是原因，不是症狀（2026-12-25 做過一個命令 `agf check bug`，分得出假修正和真修正；三家的模型在一個真的專案上試過，見[紀錄](../../studies/records/bug-proof-2026-12-25.md)；和不用它比了 18 對，沒有修對更多、還比較慢，所以 2026-12-26 拿掉，只留一句提醒，見[比較](../../studies/records/bug-compare-2026-12-26.md)） |
| 10 | 好安裝、別台也能用 | 使用者自己在 Kali 上照 README 裝起來並用到，卡住的地方都改了（2026-12-26 做完：使用者在 Kali 照 README 裝、用、移除都成功，卡住的地方改了；空白的 Linux 五種和 Windows 都裝得起來、安裝時問要不要接守衛、個人的東西打包成一個檔） |

不打算做的：自己的模型調度器、每個領域各一套重複的 skill、讓 AI 自動產生 skill，以及用沒有量過的數字宣稱省了多少。理由在[設計說明](design.md)與[能力取捨](../../studies/records/capability-decisions.md)。
