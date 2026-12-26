# Z7：開源專案研究與精簡清單（2026-12-05）

原則是盡量直接用高品質開源專案，不重複造輪子。每個候選都要過[資安流程](../../docs/details/security-process.md)，並記錄授權。

## 怎麼做的

- 9 類，每類用 GitHub 的數據（星數、最近 push、是否封存、授權）篩出 5 個候選，深查前 2 個。
- 深查的方式：
  1. 用 `git clone --depth 1` 取得原始碼，記下 commit。
  2. 讀 LICENSE 原文、進入點、安裝腳本、對外連線與遙測，以及資安相關的 issue。
  3. 跑 `agf gate scan --third-party`。
  4. 不安裝、不執行對方的任何程式。
- 由兩個 Sonnet 子代理分工；我抽查兩成（10 項），全部屬實。
- 45 筆結果併進[研究資料庫](../../docs/ecosystem/README.md)：新增 27 筆、更新 11 筆。另有 7 筆新證據比原本的弱（例如只有搜尋結果），所以保留舊資料，只補參考來源。
- 原始輸出（各類的 JSON、clone、掃描結果）沒有公開。

## 深查結果

結論的意思：

- **直接用**：照原樣使用。
- **接進來**：透過 adapter 呼叫。
- **借設計**：只參考它的設計，不用它的程式碼。
- **只研究**：不取代任何東西。
- **不用**：排除。

| 類別 | 專案（授權） | 結論 | 對應框架的哪裡、為什麼 |
|---|---|---|---|
| 安全與授權 | cc-safety-net（MIT） | 接進來 | 同一套危險指令分析器支援 16 種工具，包括 Claude Code、Codex、Gemini CLI、OpenCode。可以取代 guard 裡「危險指令」那一半；框架保留 push、PR、main、目標專案與臨時授權的政策。還沒確認能不能寫出「擋所有 git push」的自訂規則。 |
| 安全與授權 | anthropics/sandbox-runtime（Apache-2.0） | 接進來 | 作業系統層的沙箱（bubblewrap），讀不到 `~/.ssh` 與 `.env`，網路只開白名單。它不取代 guard，而是多一層保護，對沒有 hook 的工具也有效。還沒確認在 WSL2 能不能用。 |
| 品質檢查與 git hook | pre-commit（MIT） | 接進來（選用） | 產生一個 `repo: local` 的設定來呼叫 `agf check`，可以取代 `templates/git-hook.py` 的安裝部分。代價是多一個 Python 相依。 |
| 品質檢查與 git hook | lefthook（MIT） | 借設計 | 它的 `ai:` 區塊從一份設定產生 Claude、Codex、Cursor、Copilot 各自的 hook 檔，而且保留使用者原有的設定。這正是臨時授權要做的「一支 guard、多個工具」。 |
| 交接與記憶 | beads（MIT） | 借設計 | 「只列沒被擋住的任務」「原子認領」「session 開頭自動輸出現況」可以借給交接。不直接用：它需要 Dolt，而且 `bd init` 會改 AGENTS.md。 |
| 交接與記憶 | mcp-memory-service（Apache-2.0） | 只研究 | 是常駐服務，相依多、可接雲端；和框架的離線檔案紀錄定位不同。 |
| 量測與模型路由 | promptfoo（MIT） | 接進來（之後再試） | 有「skill 有沒有被叫用」的斷言，也支援 Claude、Codex、OpenCode，可能取代部分 `evals/host`。遙測、更新檢查與雲端產生功能預設都開著，要設 3 個環境變數關掉。 |
| 量測與模型路由 | inspect_ai（MIT） | 借設計 | 題目、做法、評分三層分開，加上沙箱與 log 檢視器；相依約 40 個，不直接用。 |
| 量測與模型路由 | LiteLLM 內建的 router | 不換 | `order`、`fallbacks`、cooldown 只能取代 `agf ask` 裡很短的順序迴圈；資料分級、`public_only`、Haiku 備援與每日上限它都做不到。 |
| vibe coding | superpowers（MIT） | 借設計 | 和框架的 write-plan、test-first、isolate-work、delegate-work 一一對應。不整包裝：它預設會從自己的網站載入 logo 來計算使用量（可關），還有 SessionStart hook。 |
| vibe coding | compound-engineering-plugin（MIT） | 借設計 | `ce-compound`（把解決過的問題寫回文件）正好對應這階段的經驗紀錄（E）；`ce-noslop` 對應 humanize-text。 |
| 去 AI 味 | Vale（MIT） | 接進來（英文） | 把「AI 腔詞表」寫成 Vale 規則，就能做確定性的檢查。規則檔由框架自帶，不用 `vale sync` 下載。中文的支援還沒驗證。 |
| 去 AI 味 | impeccable（Apache-2.0） | 借設計 | 審查清單與設計詞彙可以借給 design-ui。遙測預設開啟、每天檢查更新、還會下載 Rust 引擎，所以不直接用。 |
| 流程框架 | spec-kit（MIT） | 借設計 | spec、plan、tasks、constitution 範本，以及 clarify、analyze 命令，可以拿來對照框架的 `templates/spec*.md`。沒有遙測。 |
| 流程框架 | OpenSpec（MIT） | 借設計 | 「變更資料夾，封存時併入規格」的做法可以借。匿名統計預設開啟（設 `DO_NOT_TRACK=1` 關掉）。 |
| CI/CD | pinact（MIT） | 接進來（選用） | zizmor 會找出沒固定版本的 Action，pinact 負責固定並更新。框架的 workflow 已經用 SHA 固定，所以價值在之後升版時。 |
| CI/CD | act（MIT） | 文件裡的選用步驟 | 在本機預演 workflow；需要 Docker，映像檔很大。 |
| 創作 | novelWriter（GPL-3.0） | 只研究 | 本機的純文字長篇寫作工具，可以當 `modules/creative` 的參考。 |
| 創作 | krita-ai-diffusion（GPL-3.0） | 只研究 | 本機的圖像生成流程。它有雲端選項會把圖片送出去，要在參考裡警告。 |

**排除：** destructive_command_guard。它的授權附加條款明文不授權給 OpenAI、Anthropic 以及它們的 agent，所以沒有 clone。

## 四個工具的 hook（臨時授權要靠這個）

| 工具 | 執行前的 hook | 其他機制 | 能不能接同一支 guard |
|---|---|---|---|
| Claude Code | PreToolUse（退出碼 2 擋下） | 權限規則、內建沙箱 | 可以（框架現在就是這樣） |
| Codex CLI | PreToolUse、PermissionRequest（`hooks.json` 或 `config.toml`） | Starlark 寫的 execpolicy、三種沙箱模式 | 可以；改了 hook 可能要在 TUI 重新核准（未完全確認） |
| Gemini CLI | BeforeTool（退出碼 2 擋下） | TOML 規則（`~/.gemini/policies/`）、沙箱 | 可以 |
| OpenCode | plugin 的 `tool.execute.before`（丟出錯誤就擋下） | allow、deny、ask 規則；沒有沙箱 | 要一個約 30 行的 plugin 轉接 |

四個工具都沒有「有時限的授權」，所以 guard 要自己讀授權檔。git 層的 hook 可以用 `--no-verify` 或改 `core.hooksPath` 繞過，只能當第二層。真正擋住 push 的是各工具的 guard；遠端的分支保護只有使用者能設定。

## 共通的發現

- **資安掃描分不出「對方的 CI 有問題」和「我們要用的程式有問題」。** 深查的 18 個專案，`gate scan` 全部是 BLOCK。來源幾乎都是對方自己的 GitHub Actions 設定（zizmor），或是測試用的假金鑰（gitleaks），沒有一個來自安裝腳本。所以第 2、3 級的判斷要看 BLOCK 出現在哪些檔案，而不是只看總結果。提案：`gate scan` 依檔案位置把結果分成 CI 設定、測試與範例、會發佈的程式三組。
- **預設開啟遙測很常見**：superpowers、OpenSpec、impeccable、promptfoo 都是。「接進來」之前一律先找出關閉的方法並寫進 adapter。

## 精簡清單（等使用者核准）

依據：

- 真實專案（Raft、shm_ipc、cxl-fw、micro-os、sriov-fw-lab）的文件、腳本與事件紀錄裡出現幾次。
- 框架自己有沒有在用。
- 有沒有量到效果。
- 上面的研究結果。

| 項目 | 現況 | 提案 |
|---|---|---|
| guard 的危險指令分析 | 自己寫，51 個測試 | 先保留；臨時授權（D）照計畫把同一支 guard 接到 Codex、Gemini、OpenCode。cc-safety-net 能寫出 push 規則的話再評估替換。 |
| 品質檢查的 git hook 安裝 | `templates/git-hook.py` | 保留，另外提供 pre-commit 設定當選用。 |
| `agf ask` 的模型順序 | 自己寫，很短 | 不換。 |
| `evals/host` | 自己寫，有凍結的題目 | 保留；promptfoo 之後用一題試跑再決定。 |
| `agf git`、`agf files` | 真實專案都沒用過，skill 也沒用 | 封存：移除命令與測試，留在 git 歷史。 |
| `agf module`、`gate`、`health` | 真實專案沒用，但資安流程與體檢要用 | 保留。 |
| 9 個預設關閉的新 skill | 真實專案沒裝；觸發量過，test-first 改寫後有效 | 保留；關閉時沒有常駐成本。 |
| `docs/` 裡的研究與紀錄（analysis-2026-11、verification、research、link-study、memory-prompt-study、skillkit-study、writing-research、capability-decisions、security-review） | 約 210 KB，和使用指引混在一起 | 移到 `studies/records/`，`docs/` 只留使用指引。後續的模型比較不會把舊紀錄當成現行規則。 |
| 常駐規則（basic 模組 3,246 bytes） | S22 量過有效 | 不動，改了要重量。 |
| `studies/` 的量測原始資料 | 整個 repo 才 6 MB | 不動。 |

## 試跑結果（2026-12-05）

**sandbox-runtime（Anthropic，Apache-2.0）**：

- WSL2 的核心（6.18）允許一般使用者建立 user 與 network namespace，主機上也已經有 `bwrap`（bubblewrap）。
- 用主機現有的 bwrap 示範了 sandbox-runtime 在 Linux 上的做法，命令包在裡面時：
  - 看不到 `~/.ssh` 與金鑰目錄。
  - 不能連網。
  - 只能寫專案資料夾；寫其他地方會被拒絕。
- sandbox-runtime 本身沒有跑。它要裝到主機（npm 套件加 socat），屬於第 3 級，要使用者決定。
- 結論：WSL2 上可以用。

**cc-safety-net（MIT，2.9.1）**：

- 在固定 digest 的 node 容器裡斷網、唯讀執行，沒有安裝；餵 Claude Code 格式的工具呼叫。
- 第一次所有命令都被擋，原因是容器裡沒有對應的工作目錄，它就一律拒絕（安全的預設）。掛上真的 repo 之後的結果：

| 命令 | 結果 |
|---|---|
| `git push --force`、`git reset --hard`、`git branch -D`、`rm -rf /`、`curl ... \| bash`、`cat ~/.ssh/id_rsa` | 擋下，並附上規則名稱與比較安全的替代做法 |
| `git push origin main`、`git commit`、`rm -rf build`、`sudo ls`、`python3 -c` 裡刪檔 | 放行 |

- 它和框架的 guard 是互補的。它擋的是明顯會毀損的命令與讀取機密路徑，guard 沒有涵蓋讀機密；push、main、目標專案的刪除、sudo 與臨時授權，它不管。
- 它的自訂規則（rulebook，自己寫的 JSON）格式說明在網站上，這次沒有離線驗證「擋所有 git push」的寫法。
- 建議：臨時授權上線後，把它當第二層裝在 guard 前面；它的設定在 `~/.cc-safety-net` 與專案的 `.cc-safety-net/`，也要列進 guard 保護的路徑。安裝是第 3 級，要使用者決定。

**Vale（MIT，3.29.0）**：已接進來（`templates/vale`）。壞樣本抓到 7 處，好樣本 0 處，框架自己的英文文件沒有誤報。

**promptfoo（MIT）**：沒有跑。它的 Claude 測試要用 Anthropic API key，或把 Claude Code 的登入憑證掛進執行第三方程式、而且要連網的容器；後者違反「不碰憑證」，要使用者決定。
