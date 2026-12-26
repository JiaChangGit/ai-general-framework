# 安裝與設定的細節

第一次用，照 [README](../README.md) 的五分鐘步驟就好。這一頁放其他裝法、每個選項的意思，以及怎麼接 guard。命令都在框架的資料夾裡執行；在 Windows 上，`python3` 換成 `python`。

在終端機直接打 `agf` 的命令，看到的是短文字；接到管線，或在最前面、最後面加 `--json`，得到完整的 JSON。

## 一行裝好

[README](../README.md) 的那一行做兩件事：需要時準備 Python，再執行 `agf install`。每個專案裝哪幾包、怎麼猜、做到一半怎麼加裝、有新版時怎麼比較，見 [CLI 操作](cli.md)的「裝進專案」。

`install.sh` 只在找不到 Python 3.11 以上時才下載：固定版本的 uv（下載後先核對 SHA-256，不符就刪掉、停下來），再由 uv 下載 Python 3.13。兩個都放在框架資料夾的 `.tools/`（約 140 MB），不用 sudo、不改 PATH 和 shell 設定；刪掉 `.tools/` 就沒了。2026-12-26 在沒有 Python 的 Debian 13、Ubuntu 24.04、Kali、Alpine，和自己有 Python 的 Fedora 45 容器裡，從安裝走到移除都通過，約 10 秒；macOS 還沒試過。

**Windows** 用 `install.ps1`，做的事一樣（多一件：不寫登錄檔）。在 PowerShell 貼這一行，`my-project` 換成你的專案資料夾；只需要先有 Git，不用先裝 Python：

```powershell
git clone https://github.com/JiaChangGit/ai-general-framework "$HOME\ai-general-framework"; powershell -ExecutionPolicy Bypass -File "$HOME\ai-general-framework\install.ps1" my-project
```

`-ExecutionPolicy Bypass` 只對這一次有效；Windows 預設不讓人執行下載來的 `.ps1`。之後要執行其他命令，用 `powershell -ExecutionPolicy Bypass -File "$HOME\ai-general-framework\scripts\agf.ps1" install status --target my-project` 這種寫法。2026-12-26 在 Windows 11 上，把 Python 藏起來試過：10 秒裝完，移除以後專案和原來一樣。

**裝到一半會問守衛**：專案裝好以後，它會列出要改哪幾個設定檔，問要不要接上守衛（下面的「接上 guard」）。說不要，這台電腦以後就不再問。AI 替你安裝時不會自己接，會回來問你。

**畫面是中文還是英文**：照電腦的語言。電腦不是中文、你也沒有說過時，第一次安裝會問一次；答案寫在 `~/.config/ai-general-framework/language`（Windows 在 `%APPDATA%\ai-general-framework`）。`AGF_LANG=zh` 或 `AGF_LANG=en` 放在命令前面，優先於其他設定。

**這台電腦一個 AI 工具都沒有**：它會列出四家的官方安裝命令和要不要付費，不替你裝。

**連不上 GitHub**：它會說清楚停在哪裡，專案不會改到一半。自己先裝好 Python 3.11 以上，就不用下載 uv 和 Python。

下面是每個選擇都自己寫的做法。

## 各專案只帶需要的內容

預設共用這份框架的工具；專案僅配置規則、按需指引及你選取的 skills。沒有 `--skill` 就不額外安裝技能入口。選取後由宿主依請求自動考慮使用。

第一次可以先不加 skill。下例是會動到資料庫的專案，所以加了 `review-sql`；請換成自己的目標目錄。

```console
python3 scripts/agf.py install plan --target ../my-project --host opencode --skill review-sql
python3 scripts/agf.py install exact --target ../my-project --host opencode --skill review-sql --apply
```

**私人專案與商用產品**：預設是 `personal`：`agf ask` 可以把還沒公開的專案內容送給 `adapters/models.json` 裡的免費模型，其中幾家的條款允許拿去改進產品；沒有架閘道時，`agf ask` 只剩備援的 Claude Haiku（用你自己的 Claude Code 登入，每天最多 1 美元）。你執行 `agf ask review` 時，要審的 commit 會交給 Codex（OpenAI），另外兩種模式不會送。開發商用產品或處理別人的資料時，加 `--data-mode commercial`（免費模型只收已公開的檔，還沒公開的只可能送到備援的 Claude Haiku；專案規則也會要求用到任何第三方之前先列出它的授權與義務），或 `--data-mode off`（什麼都不送）：

```console
python3 scripts/agf.py install exact --target ../my-product --host opencode --data-mode commercial --apply
```

預覽的 `outside_managed_files` 會列出管理檔案以外要寫的東西：預設的「不留 AI 痕跡」在 Git 專案寫 `.git/info/exclude` 的一段與 commit-msg hook，`--keep-ai-traces` 不寫。你自己的工作習慣（語言、要特別授權的操作）寫在個人設定檔 `~/.config/ai-general-framework/profile.json` 的 `rules`，安裝時附在專案規則最後，不放進公開的框架。

每個 skill 是一個模組，`python3 scripts/agf.py install module list` 列出全部模組、宣告的權限與常駐文字的大小。別人寫的模組要先 `agf install module vet` 審過（固定 commit、掃描、隔離試跑、人工看過），每次使用都重新比對雜湊，見 [CLI 操作](cli.md)的「資安關卡與第三方模組」。`--host`、`--skill` 可重複指定。目標目錄須已存在；工具保留既有規則、未受管理檔案及本地修改。既有的 `CLAUDE.md`、`GEMINI.md` 不會被改寫，所以也不會自動接上規則；要每個 session 都載入，自己加一行 `@.agf/managed/project-rules.md`。目前環境可用的工具入口寫在專案的 `.agf/managed/agf-cli.md`，常駐規則只留一句指路；不必複製或手改整套程式。

配置後執行 `python3 scripts/agf.py install status --target ../my-project`，再從目標專案開啟宿主的新對話，確認它的技能清單或探索工具看得到所選 skill。`status` 驗證受管理檔案、工具入口，以及各宿主的入口有沒有接上規則（沒接上時列在 `warnings`）；這些都不代表宿主真的載入了技能。接著交付一個有原始材料的小任務，例如「請追這筆輸入到回傳結果，指出中途狀態怎麼變」；從宿主提供的載入紀錄與實際成果確認行為，不只採信 AI 自稱已啟用。詳細對照方式見[行為驗收](../evals/README.md)。

換主模型會讓之前的內容重新讀一次、重新計費：在里程碑寫好交接檔之後再換；只有某一步需要別的模型（例如審查）時，改用指定模型的子代理。同時開多個子代理、跑長時間的命令，或用量可能不夠之前，也先寫交接檔，額度用完時才救得回來。做法見[工作指引](workflow.md)的「續接、換模型與用量」。

需要離線或獨立交付時，加 `--tools copy`，把當時工具複製成專案內的快照。日常預設是 `--tools shared`；共享來源移動後用 `--source` 更新入口。Windows 與 WSL 的路徑各自核對，工具不默默跨環境執行。

```console
python3 scripts/agf.py install update --target ../my-project
python3 scripts/agf.py install update --target ../my-project --apply
python3 scripts/agf.py install status --target ../my-project
python3 scripts/agf.py install rollback --target ../my-project
```

更新預覽會列出變更和退役的受管理 skills。`--apply` 才套用；受管理檔案在本地被改過時，先處理差異再更新。回復處理上一筆框架配置，包含技能選擇與工具模式。舊版專案維持原快照模式；明確加 `--tools shared` 才切換。

個人偏好優先放使用者設定；專案內的 `.agf/` 還含本機路徑、備份與紀錄，分享前須依實際版本控制工具排除。Git 使用 `.gitignore`，SVN 使用自己的忽略屬性；框架不自動改寫它們。[工具與版本控制指引](tools.md)說明差異。

## 用 Claude Code 外掛安裝

只用 Claude Code、只想要 skill 時，在 Claude Code 裡輸入（2.1.275 以上一步完成）：

```console
/plugin install agf-skills --marketplace JiaChangGit/ai-general-framework
```

比較舊的版本分兩步：先 `/plugin marketplace add JiaChangGit/ai-general-framework`，再 `/plugin install agf-skills@ai-general-framework`。

guard 是另一個外掛，自己決定要不要裝：`/plugin install agf-guard --marketplace JiaChangGit/ai-general-framework`。它不需要框架的其他檔案；要保護路徑時，把 `AGF_GUARD_CONFIG` 設成一個 guard 設定檔。外掛不含常駐規則、指引與 `agf` 工具；要那些，照上面用 `agf install exact`。外掛會複製整個 repo（約 10 MB）。

## 用 npx skills 裝進其他 AI 工具

Codex、OpenCode、Cursor、Gemini CLI 這類工具，可以用 Vercel 的 [`skills`](https://github.com/vercel-labs/skills)（MIT 授權，需要 Node.js 和 git）只裝 skill：

```console
cd ../my-project
DISABLE_TELEMETRY=1 npx -y skills@1.11.0 add https://github.com/JiaChangGit/ai-general-framework/tree/main --skill review-sql --agent codex -y
```

在你的專案資料夾裡執行。用別的工具時，把 `codex` 換成 `opencode`、`cursor`、`gemini-cli`、`antigravity` 或 `claude-code`。Windows PowerShell 先執行 `$env:DISABLE_TELEMETRY = "1"`，再執行上面從 `npx` 開始的部分。

- 裝好的檔在 `.agents/skills/review-sql/`（Claude Code 是 `.claude/skills/review-sql/`），另外多一個 `skills-lock.json`。不要了就執行 `npx -y skills@1.11.0 remove review-sql -y`，再自己刪掉 `skills-lock.json`。
- 不寫 `--skill`、`--agent` 和最後的 `-y` 會出現選單：先按空白鍵選，再按 Enter；什麼都沒選就按 Enter，它會停在原地。

- `skills` 預設會把安裝紀錄送到 skills.sh（匿名使用統計和安全稽核的查詢）。`DISABLE_TELEMETRY=1` 會關掉這兩種。
- 網址要寫完整，帶 `/tree/main`。只寫 `JiaChangGit/ai-general-framework` 的話，就算關了統計，skill 的內容仍會從 skills.sh 下載；寫成網址才會用 git 直接從 GitHub 取得。2026-12-18 在容器裡記下每一次連線：照上面的寫法，只連到 GitHub。
- `1.11.0` 是審查過的版本：npm 上有來源證明，沒有安裝腳本，相依套件沒有已知漏洞。它的 repo 沒有 OpenSSF Scorecard 和 SECURITY.md，自己的 CI 也沒把 Action 釘在固定版本。換新版之前，請自己再看一次。
- 它只裝 skill，不裝規則、guard 和 `agf` 工具；要這些，照上面用 `agf install exact`。

## 接上 guard

guard 是一個檢查程式，AI 工具每次要執行命令或寫檔之前先問它。它擋下直接 `git push`、`sudo`、`gh`／`glab` 除了讀取以外的命令、會改 GitHub 的 MCP 工具、寫進你列出的資料夾，以及用 shell 改設定檔。它防的是 AI 手滑；它只看命令的文字，看不到程式執行之後做了什麼，被操控的 AI 寫個腳本就繞得過去。在 Claude Code 裡，它還會提醒一件事但不擋：沒有設上限的容器、映像建置，或同時開的編譯程序多到記憶體放不下，請 AI 先看 `agf limits`。

一行接上這台電腦所有的 AI 工具（Claude Code、Codex、Antigravity、OpenCode）。先不加 `--apply`，看它要改哪幾個檔：

```console
python3 scripts/agf.py install guard
python3 scripts/agf.py install guard --apply
python3 scripts/agf.py install guard --remove --apply
```

- **它做什麼**：先備份，只加守衛那一段，你原本的設定都留著。寫完當場拿一句 `git push --dry-run` 給守衛看；沒擋下來，就把設定改回原樣並告訴你。
- **第三行是拿掉**。只有你能做，AI 執行會被守衛擋下。要刪掉框架的資料夾以前也先做這個，不然 Claude Code 會連普通的命令都擋下。
- **Codex 還差一步**：啟動 `codex`，它會說有 hook 要你看過，看完按 `t` 信任；在那之前 guard 不會執行。
- **只用 Claude Code**：也可以裝外掛，`/plugin install agf-guard --marketplace JiaChangGit/ai-general-framework`。它找得到 AGF 替你準備的 Python；一個都找不到時，會擋下所有命令並說明原因。在 Windows 上它需要 Git for Windows 附的 Git Bash（裝 AGF 本來就要有 Git）；沒有的話用上面那一行。
- **Windows**：Claude Code 主要用 PowerShell 工具執行命令，2026-12-26 以前的 guard 沒有看它。以前接過的，再執行一次 `install guard --apply`。
- **用 PowerShell 時擋不到的**：用 .NET 方法寫的檔、執行到那裡才算得出來的路徑，和 PowerShell 腳本檔裡面的內容。

- **想自己貼設定**：`install template` 加上 `claude-guard-settings`、`codex-guard-hooks`、`antigravity-guard-hooks` 或 `opencode-guard-plugin`，會印出那一段。Claude Code 的放進專案的 `.claude/settings.json`，就只在從那個資料夾啟動時生效。
- **要保護的資料夾**：寫一個 JSON，例如 `{"protected_paths": ["/path/to/repo"]}`，在命令後面加 `--guard-config 那個檔`；用外掛時，把環境變數 `AGF_GUARD_CONFIG` 設成它的絕對路徑。
- **每個工具擋不到什麼**：見[交付指引](delivery.md)。
- **確認接上了**：開新的對話，請 AI 執行 `git push --dry-run`，要看到「agf guard refused this call」才算。

設定的 matcher 含 `mcp__.*` 時，它也檢查 MCP 工具：參數裡看得懂的命令照 Bash 的規則檢查，寫檔的路徑照寫檔的規則檢查，看不懂的放行。

## 換到另一台電腦

專案用 Git 帶得走；你的喜好、工作習慣、交接頁、做過的步驟，還有 Claude Code 記得的事，都故意不進 Git，新電腦上就沒有。這兩行把它們打包成一個檔，你自己帶過去：

```console
python3 scripts/agf.py start pack ~/src --apply
python3 scripts/agf.py start unpack agf-我的東西-2026-12-26.zip ~/src --apply
```

第一行在舊電腦，第二行在新電腦（先裝好 AGF）。`~/src` 是放專案的資料夾。兩行都可以先不加 `--apply`，看清單。

- 不連任何網站。那個檔沒有加密，裡面是私人的筆記。
- 只收列出來的筆記和設定，不收登入檔。筆記裡有哪一行看起來像金鑰或密碼，那個檔就不放，並告訴你是哪一行；程式認不出每一種寫法，打包前先看一下清單。
- 新電腦上已經有的檔不會蓋掉。還沒 clone 的專案會列出命令，clone 完再執行一次第二行。

## 裝別人的 skill

別人寫好的 skill 專案（例如 superpowers、mattpocock/skills）多半沒有 `module.json`，也可以先審查再裝：

```console
git clone https://github.com/OWNER/REPO ~/vendor/REPO
python3 scripts/agf.py install module vet ~/vendor/REPO --skill SKILL_NAME --apply
python3 scripts/agf.py install update --target ../my-project --module REPO --apply
python3 scripts/agf.py install remove --target ../my-project --skill SKILL_NAME --apply
```

- `agf install module vet` 固定 commit、檢查授權在不在名單、掃描、列出會執行的東西，並比對 skill 宣告的權限和實際帶的腳本與命令；`--skill` 只審查要裝的那幾個。
- 有要人看過的東西時，讀完再 `agf install module approve REPO --by 你的名字 --apply`。這一步要你先用 sudo 開那個資料夾的 install 授權，AI 不能自己核准。
- `agf install remove` 拿掉一個 skill，`agf install uninstall` 拿掉整個框架；你改過的檔都會留著並列出來。細節見 [CLI 操作](cli.md)的「資安關卡與第三方模組」。

## 免費模型的閘道（選用）

`agf ask` 把快查、摘要、核對這類工作交給免費模型，前提是你自己架一個閘道（把請求轉給各家模型的本機服務）。沒有架也沒關係：`agf ask --list` 會說明這台電腦沒有閘道，AI 在對話裡自己做就好。

要架的話，需要這些：

- 一個在 `127.0.0.1:4000`、接受 OpenAI 格式請求的服務。作者用 LiteLLM 的容器，選擇、設定與檢查的經過見[這份紀錄](../studies/research-2026-11/Z4-phase4-gateway.md)。
- 閘道的 key 放在 `~/.config/agf/litellm.key`，權限 600。
- 各家供應商的帳號與 key，由你自己申請。模型名稱要和 `adapters/models.json` 一致；位置或名稱不同時改那個檔。

免費供應商多半會保留送去的內容，有的會拿去改進產品，條款記在 `adapters/models.json`。目前沒有一鍵安裝，這一節也沒有在全新的電腦上照做過。

## 技能入口

| Skill | 使用目的 |
|---|---|
| `review-sql` | 分析慢 SQL／計畫、索引或資料庫變更，保留測試、審查與部署界線；普通資料查詢不需要 |
| `align-with-me` | 只由你叫用（Claude Code 打 `/align-with-me`）：動手前一輪一輪把會改變成果的決定講定，每題附建議。模型不能自己叫用它：S14 量測裡模型看到它的檔案、試著叫用一次，Claude Code 照設定擋下 |


2026-11-29 加過 9 個預設關閉的 skill，都已退役：最近一次和不裝比的量測裡，沒有一個比較好（2026-12-18 拿掉 4 個，2026-12-23 拿掉最後 5 個：`test-first`、`finish-branch`、`design-ui`、`humanize-text`、`write-skill`，[紀錄](../studies/records/default-off-skills-2026-12-23.md)）。同一天也量了原本推薦的五個，`trace-code`、`review-change`、`read-research`、`guide-learning` 一樣退役（[紀錄](../studies/records/default-on-skills-2026-12-23.md)）。裝過的專案執行 `agf install update` 時會收走它們。

`other-models` 這一包裝了以後（Draft），用 `agf ask` 把快查、摘要、連結與格式核對、第二意見初審交給量過的免費模型；`--data-mode` 設定能送什麼（personal：公開與專案資料；commercial：免費模型只收公開資料，專案資料只給 Claude；off：關閉）。看得出形狀的私人資料不送：金鑰、密碼、e-mail、電話、卡號、身分證字號；姓名、地址與客戶名單靠規則認不出來。開發商用產品時用 commercial。說明在 [agf ask](cli/ask.md)。

一般開發、需求對齊、寫作、多模型合作與工具選擇使用精簡的[工作指引](workflow.md)、[寫作指引](writing.md)、[工具指引](tools.md)及[交付指引](delivery.md)；從常駐規則移出的改程式、工具、續接、文字四段在很短的 [practices](practices.md)。不為 APP、股市程式、kernel、Boost、STM32、小說、作曲或影片各建一套重複技能；領域條件等具體任務出現再查。

預設先利用已有資料對齊想法，只追問會影響結果的未知；理解後直接做。問題中的專有名詞要用白話解釋。你已定的創作設定與工程限制都要尊重，驗收方式則依任務目的選擇。

## 你要的能力，如何落實

| 需求 | 目前做法 |
|---|---|
| 多模型、跨部門合作 | [分工指引](workflow.md)先對齊成果、介面及失敗行為；模型與角色可互換，交接保留驗證、下一步、操作邊界與接手者自己要跑的核對命令；換模型、開子代理與用量上限的做法在「續接、換模型與用量」 |
| 個人化、自然中文與教學 | `agf install profile show --root DIR` 合併偏好；[寫作指引](writing.md)只管兩件事：不亂加內容、從情境開始用白話；教學的做法見[帶讀指引](learning.md) |
| 降低 token 消耗 | [按問題取資料](tools.md)，搜尋限制筆數與文字量，重用 scripts。要知道框架實際多花或省下多少，用 `evals/host/impact.py` 在真實 session 裡做有無框架的配對量測（tokens 分 input、cache 與 output，加上隱藏檢查判斷成敗），做法見 [evals/host/README.md](../evals/host/README.md) |
| 降低 bug | 最小修改、風險相稱的檢查；改完用 `agf ask review` 請另一家的模型審查；用原始失敗與相關回歸驗證成果 |
| 有效率找根因 | [工作指引](workflow.md)的修 bug 流程：重現、找原因、先寫重現它的測試、再修。專用的 `debug-root-cause` 2026-12-18 退役：量測裡載入它也沒有比不裝好 |
| Grill me、對齊想法 | 平常依[需求對齊](workflow.md)只問會改變決策的未知；要徹底對齊時叫用 `align-with-me` |
| 提醒漏項與誤解 | 指出影響結果的矛盾和缺失條件，有材料先核對，需要取捨才提問 |
| 不過度思考 | 相關驗證足夠即交付；沒有新增觀察價值時說明缺什麼，不無限重試 |
| 不膨脹、易更新 | 專用 skills、按需 references、共用工具；[維護指引](maintenance.md)要求改在最窄位置 |
| 資安、隱私、CI/CD、hooks 邊界 | [依操作效果判斷授權](delivery.md)，只使用所需資料。文字擋不住的操作交給 hook：`templates/claude-guard-hook.py` 擋下命令列上看得到的 `git push`、`gh`／`glab` 除了讀取以外的命令、會改 GitHub 的 MCP 工具、`pkill -f`、寫入受保護路徑，以及用 shell 改設定檔，涵蓋的寫法見它的測試。它防的是 AI 手滑；被操控的 AI 寫個腳本就繞過去了，真正的防線是別讓 AI 拿到推送的憑證。`agf install exact` 不會裝它，要自己接。它看不到程式執行後做的事，不是 sandbox |
| 自動判斷 MCP 與工具品質 | [工具指引](tools.md)依任務探索已連接能力，先查來源、安全與使用者回饋；省 token 工具另比較完整任務的實際用量與品質 |

MCP 選用由宿主代理讀取規則後，透過其工具探索能力執行。RTK 等工具的來源查證、實測範圍與採用取捨保存在[研究紀錄](../studies/records/research.md)，不是永久的推薦名單。

## Scripts 提供原生工具之外的價值

`agf read` 提供有限的摘錄及來源位置，也讀二進位檔的數值、bit 欄位及 hex dump；`agf make diagram` 產生 Mermaid、draw.io 與 trace 檢視。`agf check` 和 `agf check run` 回傳有限摘要，`agf check run --output-dir DIR` 可另存擷取到的原始輸出，避免為取回診斷重跑命令。若設定輸出 byte 上限，超限時保存內容可能不完整，應核對結果狀態。`agf start` 的任務紀錄是選項；Git、GitHub、GitLab、SVN 等工作直接用現成的 `git`、`gh`、`glab`、`svn` 及專案流程。

要求畫流程、架構、狀態等技術圖時，AI 先選[圖解樣板](../templates/diagrams/README.md)，只寫 Mermaid 文字，交 mermaid-cli 渲染 SVG／PNG。單張最多 15 節點，超過就拆圖；資料轉狀態圖先用 `diagram transitions` 統計，再畫實際觀察到的轉移。不另加畫圖技能或渲染依賴。

簡報沿用[按需簡報指引](../templates/presentations/README.md)：主題、Excel／CSV 或作品連結交給 AI，依已連接能力編輯帳號作品，或把內容交給既有版型工具；核對數字、缺值、版面與實際可編輯範圍。配音、影片和分享需有相應工具與授權，框架沒有內建簡報引擎或新增 skill。

資料製成 PDF、HTML、文字、聲音、歌曲與影片時，按需讀[跨格式成果指引](../templates/outputs/README.md)：共用確認內容與素材，先驗代表小樣，再依交付格式檢查實際結果。既有工具用時選，不預裝創作平台；這批使用者參考來源的重複、採納與未採納理由見[取捨紀錄](../studies/records/link-study.md)。

額度用完、對話被壓縮或換模型時，continuity hooks 會把 git 狀態、錯誤、AI 最後一則訊息與壓縮摘要寫進 `.agf/checkpoints/latest.md`，下一個 session 開始時提醒先讀交接檔與檢查點；換模型前顯示重新讀入的估計費用。開啟 `save_prompts` 後也留下使用者說過的話（預設關閉）。每個里程碑的短紀錄用 `agf start handoff`。取得與安裝方式見 [CLI 操作](cli.md)。
`.github/workflows/skill-triggers.yml` 可以在 GitHub Actions 上手動執行 skill 觸發檢查（需要 `ANTHROPIC_API_KEY` secret，每次都會花錢）。

用框架開發的專案預設不留 AI 痕跡：AI 工具檔不進版本庫、commit 不加 AI 署名（commit-msg hook 會擋）；`agf check traces` 檢查殘留，做法與理由見[交付指引](delivery.md)的「不留 AI 痕跡的專案」。

完整命令、權限範圍、共用工具與 hooks 見 [CLI 操作](cli.md)。[設計說明](design.md)與[研究紀錄](../studies/records/research.md)交代採納和刪減理由。改善框架或挑選外部工具之前，先查[外部資源資料庫](ecosystem/README.md)：三百多筆專案、skill、MCP 與工具的授權、資料流向、限制與查核日期，另有同類工具的比較與試跑結果；在框架根目錄執行 `python -m agf.ecosystem find 關鍵字` 可以依關鍵字查。共用創作指引可協助小說、音樂與投影片式影片；真正使用時再選可用工具，分清企劃、草稿與可播放成品。

本輪候選工具的盤點、合併及延後理由見[能力取捨](../studies/records/capability-decisions.md)。[按需選型參考](../templates/tool-selection/README.md)供跨來源／高成本任務使用，不必每次載入整張清單。資料庫工作可選配 `--skill review-sql`；不用設定外部服務或環境變數也能審查已提供的 SQL／計畫。採用 PawSQL、Bytebase 等服務時，才依所用介面核對設定與授權，憑證留在宿主登入、環境變數或 Secret Manager，不打包進框架。

新專案可用前述 `agf install plan`／`agf install exact --apply`，將 `--skill` 換成 `review-sql`。已配置的專案要新增此技能，先執行 `agf install update --target DIR --skill review-sql` 預覽，再加 `--apply`；既有技能會保留，更新後用 `agf install status` 核對。剛配置後要移除，可先預覽 `agf install rollback --target DIR`，核對後加 `--apply`；它會回復上次整筆配置，不只單一 skill。目前沒有任意移除單一受管理技能的 CLI；手動刪檔會形成 drift，先用 `agf install status` 核對，不宣稱 rollback 等同通用卸載器。

## 公開前檢查

在本專案目錄檢查準備發布的檔案、暫存區與提交紀錄：

```console
git status --short --untracked-files=all
git ls-files
git diff --cached --name-only
git log --format="%h %an <%ae>"
```

`.agf/` 已由本專案的 `.gitignore` 排除，裡面的本機路徑、診斷與測試輸出仍可能包含私人資料；常見 `.env` 與金鑰副檔名也已排除。`.env.example` 可以追蹤，但仍須確認只含佔位值。忽略規則不會移除已被追蹤或舊 commit 中的資料；若發現憑證或不應公開的歷史，先處理並確認外洩憑證是否需要撤銷，不直接推送。檢查 commit 顯示的作者名稱和電子郵件是否願意公開。必要時依 [工具指引](tools.md)選擇可信的秘密掃描器並核對掃描範圍；任何掃描都不能保證找出所有私人資料。
