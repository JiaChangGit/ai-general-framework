# 外部資源資料庫

改善框架、選工具、設計工作流程之前，先查這裡有沒有人研究過。每一筆記錄一個外部專案、skill、MCP、CLI、服務或文章：它是什麼、怎麼運作、授權、資料送往哪裡、限制、對這個框架有什麼用，以及查到哪個深度、哪一天查的。

它是研究紀錄，不是推薦名單，也不是安全背書。外部專案會變，真正採用前照 [tools 指引](../tools.md)與[審查清單](security.md)再查一次版本與資料流。

## 怎麼查

依關鍵字查（在框架根目錄執行，輸出有上限，適合讓 AI 先查再讀相關頁）：

```console
python -m agf.ecosystem find pdf 表格
python -m agf.ecosystem find kernel --limit 5
```

也可以直接用 jq 查 [entries.json](entries.json)：

```console
jq -r '.entries[] | select(.tier == 1) | "\(.id)\t\(.category)\t\(.license.label)"' docs/ecosystem/entries.json
jq '.entries[] | select(.runs == "local" and .category == "document-processing") | {id, resources}' docs/ecosystem/entries.json
```

找到新專案時，先跑 `candidate`：它檢查星數、更新、授權，也會說這個專案是不是已經讀過（`known`：哪天讀的、哪一版、學到什麼），不必重讀一次。

```console
python -m agf.ecosystem candidate zenstory-ai/oh-story
```

要看說明與取捨，從下面的分類頁或[比較](#比較)進去。

## 分類

<!-- ecosystem:index -->
| 分類 | 項目 | Tier 1 | Tier 2 | Tier 3 | Tier 4 |
|---|---|---|---|---|---|
| [AI coding 工作流程](categories/agent-workflows.md) | 47 | 6 | 17 | 19 | 5 |
| [記憶與 context 管理](categories/memory-context.md) | 26 | 1 | 8 | 13 | 4 |
| [程式理解與 code graph](categories/code-understanding.md) | 28 | 5 | 12 | 10 | 1 |
| [Agent skills 與規則](categories/agent-skills.md) | 28 | 3 | 12 | 10 | 3 |
| [MCP、CLI 與 API 整合](categories/mcp-cli-api.md) | 12 | 1 | 3 | 6 | 2 |
| [Shell 工具與格式轉換](categories/shell-utilities.md) | 52 | 0 | 17 | 23 | 12 |
| [文件解析、OCR 與 PDF](categories/document-processing.md) | 27 | 5 | 12 | 8 | 2 |
| [圖解與視覺化](categories/visualization.md) | 22 | 2 | 8 | 12 | 0 |
| [網頁研究、資料集與擷取](categories/web-research.md) | 20 | 3 | 7 | 10 | 0 |
| [CI/CD、資安與授權工具](categories/security-devops.md) | 44 | 5 | 16 | 19 | 4 |
| [評測、模型路由與可觀測性](categories/benchmark-evaluation.md) | 32 | 3 | 7 | 17 | 5 |
| [寫作、研究與 Podcast](categories/ai-writing.md) | 22 | 3 | 8 | 10 | 1 |
| [音樂與音訊](categories/ai-music.md) | 18 | 2 | 3 | 9 | 4 |
| [影片與動畫](categories/ai-video.md) | 33 | 6 | 9 | 16 | 2 |
<!-- /ecosystem -->

## 各主題先看哪個

同一個主題裡讀過、做得好的專案。做新功能之前先看這張表，不從零開始；「下次看」到了再回去讀，看它有沒有新做法可以拿來改進框架。

<!-- ecosystem:topics -->
| 主題 | 專案 | 好在哪裡 | 授權 | 讀過的版本 | 下次看 |
|---|---|---|---|---|---|
| 長篇小說不前後矛盾 | [Oh Story](https://github.com/zenstory-ai/oh-story) | 狀態檔的做法最完整：一份主資料、逐章提交、真相和讀者已知分開；MIT 可以直接借。 | 可使用（MIT） | 2026-12-23（78d4ed8） | 2027-03-23 |
|  | [novel-studio（Xiaoyangy）](https://github.com/Xiaoyangy/novel-studio) | 角色只知道自己該知道的事。 | 可使用（Apache-2.0） | 2026-12-23（88a3dbe） | 2027-06-21 |
| 同人與混合世界觀 | [InkOS](https://github.com/Narcooo/inkos) | 先選同人模式，原作事實和新事件分開；下一章給幾條走向挑。只借做法（AGPL）。 | 有條件（AGPL-3.0） | 2026-12-23（9a46f83） | 2027-03-23 |
|  | [SillyTavern](https://github.com/SillyTavern/SillyTavern) | 設定書：提到才帶進來，世界多也不會塞爆。 | 有條件（AGPL-3.0） | 2026-12-23（591f1eb） | 2027-03-23 |
| 歷史戰役與地圖動畫 | [Explainer Video](https://github.com/doorlessai/explainer-video) | 有現成的海戰航跡、戰役地圖樣式，全用程式畫，不用付費模型。 | 可使用（MIT） | 2026-12-23（54a75ec） | 2027-02-21 |
|  | [Cinematic Skill](https://github.com/Moh4696/cinematic-skill) | 旁白決定節奏；照片下載時就記授權。 | 可使用（MIT） | 2026-11-22（bf43556） | 2027-01-21 |
| 分鏡、節奏與聲音設計 | [Cinetic](https://github.com/Leonxlnx/cinetic) | 導演規則寫得最細：概念比較、鏡頭銜接、聲音落點。 | 有條件（MIT） | 2026-12-23（3f7836b） | 2027-03-23 |
|  | [drama-skills](https://github.com/zenstory-ai/drama-skills) | 分鏡表的格式清楚；花錢前一定先預覽。 | 可使用（MIT） | 2026-12-23（8c2f51d） | 2027-03-23 |
| 剪接、字幕、音量與成片檢查 | [ffmpeg-skill](https://github.com/kajisho5/ffmpeg-skill) | 41 個剪輯命令，剪完自己驗證；不連網，Scorecard 8.3。 | 可使用（MIT） | 2026-12-23（6e452fe） | 2027-03-23 |
| 影片工具的實測比較 | [Awesome Claude Video Skills](https://github.com/zhuyansen/awesome-claude-video-skills) | 16 個工具做同一題，也比了「什麼都不裝」。 | 需人工確認 | 2026-12-23（85c8975） | 2027-02-21 |
| 該給模型多少指示 | [Freehand（Microsoft）](https://github.com/microsoft/FreeHand) | 有對照數據：頂級模型說明越少越好，小模型相反（作者自報）。 | 可使用（MIT） | 2026-12-23（a7c857e） | 2027-03-23 |
| 修好的錯不再回來 | [ffmpeg-skill](https://github.com/kajisho5/ffmpeg-skill) | 新測試要在舊程式上失敗才算數；同類錯三次就要有總檢查。 | 可使用（MIT） | 2026-12-23（6e452fe） | 2027-03-23 |
| 工具輸出太長 | [Context Mode](https://github.com/mksglu/context-mode) | 做法最完整，但授權不在名單，只學不裝。 | 不建議（Elastic-2.0） | 2026-12-23（01a9550） | 2027-06-21 |
| 讀大型 C 程式 | [CodeGraph（colbymchenry 版）](https://github.com/colbymchenry/codegraph) | 實際跑過，唯一找出 ops table 函式指標的工具；要先關統計。 | 可使用（MIT） | 2026-11-21（461a5d8） | 2027-02-19 |
|  | [codebase-memory-mcp](https://github.com/DeusData/codebase-memory-mcp) | 會說自己哪裡沒看到。 | 可使用（MIT） | 2026-11-29（5e78b05） | 2027-02-27 |
| 把網頁變成乾淨的文字 | [Crawl4AI](https://github.com/unclecode/crawl4ai) | 本機執行，去掉網頁雜訊；Apache-2.0。 | 可使用（Apache-2.0） | 2026-11-21（67a7177） | 2027-02-19 |
| 技術簡報 | [Slidev](https://github.com/slidevjs/slidev) | 用 Markdown 寫，程式碼逐行顯示。 | 可使用（MIT） | 2026-12-23（d6246ea） | 2027-06-21 |
| 一步一步變形的概念動畫 | [Manim（Community Edition）](https://github.com/ManimCommunity/manim) | 3Blue1Brown 風格的開源工具，本機輸出。 | 可使用（MIT） | 2026-12-24（a317623） | 2027-06-22 |
| 不模仿真人的旁白和配音 | [VoxCPM2](https://github.com/OpenBMB/VoxCPM) | 用文字描述做聲音；旁白範本已經實際用過。 | 可使用（Apache-2.0） | 2026-12-24（300e426） | 2027-03-24 |
| 在 8 GB 顯示卡上畫圖、讓圖動起來 | [stable-diffusion.cpp](https://github.com/leejet/stable-diffusion.cpp) | 一個程式跑多種模型；模型檔的授權要逐個看。 | 有條件（MIT） | 2026-12-24（56bf821） | 2027-02-22 |
| 學一支影片的手法，做全新的內容 | [ReelMimic](https://github.com/edenfunf/reelmimic) | 先量鏡頭和節拍；每一鏡由另一個 agent 檢查。 | 有條件（MIT） | 2026-12-24（0c3bfa1） | 2027-02-22 |
| 自己寫詞的歌 | [ACE-Step（1.5）](https://github.com/ace-step/ACE-Step-1.5) | 本機、MIT；還沒試過中文和台語的咬字。 | 有條件（MIT） | 2026-12-24（2e59c9d） | 2027-03-24 |
<!-- /ecosystem -->

## Tier 1：優先研究

對框架有明顯價值、值得讀原始碼或試跑的項目。

<!-- ecosystem:tier1 -->
| 名稱 | 分類 | 授權 | 證據 | 對框架的價值 |
|---|---|---|---|---|
| [ACE-Step（1.5）](https://github.com/ace-step/ACE-Step-1.5) | [音樂與音訊](categories/ai-music.md) | 有條件（MIT） | 實際執行 | 自己寫詞、自己的角色唱新歌，用它在本機做：一次做八段以上，用聽寫程式挑出歌詞清楚的。不拿它翻唱別人的歌。 |
| [Agent Skills 規格（agentskills.io）與 skills-ref](https://github.com/agentskills/agentskills) | [Agent skills 與規則](categories/agent-skills.md) | 可使用（Apache-2.0） | 實際執行 | 2026-12-26 起 `agf install module vet` 用它的 skills-ref 檢查別人的 skill（固定 commit f130f348，直接從官方的 GitHub 下載）。AGF 自己多檢查一條：設定中間藏了 `---`，它會漏掉。 |
| [Anthropic：Claude Code best practices](https://code.claude.com/docs/en/best-practices) | [AI coding 工作流程](categories/agent-workflows.md) | 可使用 | 讀文件 | S17 依此寫 workflow 的「兩次糾正都沒改好就重來」與 maintenance 的升級順序；框架的 guard hook 與常駐規則分工正是這個區分。 |
| [Beads (bd)](https://github.com/gastownhall/beads) | [記憶與 context 管理](categories/memory-context.md) | 可使用（MIT） | 讀原始碼 | 2026-12-25 試過，不採用（studies/records/beads-trial-2026-12-25.md）：換一家 AI 要能直接讀文字檔，它的資料要有 bd 才讀得到。工作多到一頁放不下、好幾個 AI 同時認領時再看。 |
| [CC Safety Net](https://github.com/kenryu42/cc-safety-net) | [CI/CD、資安與授權工具](categories/security-devops.md) | 可使用（MIT） | 讀原始碼 | 與 claude-guard-hook.py 並列掛在 PreToolUse：它負責通用破壞性指令與秘密檔，AGF 保留「不 push、不開 PR、不動 main」與 grant 判斷；Codex／Gemini／OpenCode 直接用它的 host adapter。 |
| [Cinematic Skill](https://github.com/Moh4696/cinematic-skill) | [影片與動畫](categories/ai-video.md) | 可使用（MIT） | 讀原始碼 | 最貼近「簡單的 AI 影片」與「授權要可追溯」兩個需求的現成 skill。要用時 clone 到專案、照審查清單看過再啟用，不跑 curl \| bash。 |
| [Claude Code 的 OpenTelemetry 監控](https://code.claude.com/docs/en/monitoring-usage) | [評測、模型路由與可觀測性](categories/benchmark-evaluation.md) | 可使用 | 讀文件 | Tier 1：用 console 或本機 Prometheus 接收、只開 metrics 與 api_request event、不開內容紀錄，就能量 skill、子代理與換模型的實際成本，不違反使用者的隱私決定。框架量測工具可讀這份輸出。 |
| [codebase-memory-mcp](https://github.com/DeusData/codebase-memory-mcp) | [程式理解與 code graph](categories/code-understanding.md) | 可使用（MIT） | 實際執行 | 不當預設 adapter，不加 daemon、不預設 hooks。對 C／kernel 只當選用的候選產生器（結果標推論，「沒有呼叫者」要回原始碼確認），kernel 追路徑仍優先 ctags／cscope／cflow --cpp／clangd＋compile_commands.json。可借 coverage 查詢與 CALLS／USAGE 分級的用語，寫進 tools.md 對索引結果的判讀。若試用：Docker 或獨立帳號、--skip-config、--no-hooks、CBM_ALLOWED_ROOT、CBM_MEM_BUDGET_MB、index_max_rss_mb，只索引 kernel 子目錄用 fast 模式。 2026-12-26 選查詢工具時沒有再試：五則資安公告，而且 11 月的五題沒有一題全對。 |
| [CodeGraph（codegraph-ai 版）](https://github.com/codegraph-ai/CodeGraph) | [程式理解與 code graph](categories/code-understanding.md) | 可使用（Apache-2.0） | 讀原始碼 | 對 kernel／韌體的 ops table 查詢有參考價值，可列入 Docker 試跑候選，觀察 find_implementors 在 drivers/ 的命中與漏抓。不建議預設接入（telemetry 預設開、資料庫全域）。 |
| [CodeGraph（colbymchenry 版）](https://github.com/colbymchenry/codegraph) | [程式理解與 code graph](categories/code-understanding.md) | 可使用（MIT） | 實際執行 | 沿用 studies/records/link-study.md 的結論（按需查、不預設全庫索引），這次新增 C 的 fn-pointer 與 `#ifdef` 能力，值得在 Docker 用 kernel 子目錄試跑。仍不預設接入，因為 telemetry 預設開、安裝是 curl \| sh。 S16 試跑（1.6.4，斷網、關 telemetry）：唯一解出 ops table 函式指標的工具（dev->ops->open 對到 uart_open、spi_open），137 MB、0.3 秒建圖。 2026-12-26 採用 1.6.7 的命令列（agf read callers）：固定版本與雜湊、關統計、給一份程式的副本，不裝它的 MCP server 和 hook。OSV 沒有已知漏洞；三個函式的呼叫者和原始碼數的一致；從組合語言跳進 C 的呼叫找不到。 |
| [Codex CLI](https://github.com/openai/codex) | [CI/CD、資安與授權工具](categories/security-devops.md) | 可使用（Apache-2.0） | 讀原始碼 | AGF 臨時授權的 Codex 端：寫 hooks.json 呼叫共用 guard，並用 execpolicy 的 forbidden prefix_rule（git push、gh pr）當第二道；execpolicy 的 match／not_match 自帶測試可借來測 AGF guard 規則。 |
| [Crawl4AI](https://github.com/unclecode/crawl4ai) | [網頁研究、資料集與擷取](categories/web-research.md) | 可使用（Apache-2.0） | 讀原始碼 | 網頁研究的首選候選（Apache-2.0、本機、MCP）。Docker 內跑 server，開 check_robots_txt 與限速，輸出 fit markdown＋來源 URL＋抓取時間。 |
| [D2](https://github.com/d2lang/d2) | [圖解與視覺化](categories/visualization.md) | 有條件（MPL-2.0） | 實際執行 | 2026-12-26 起 AGF 的教學頁用它畫圖（`agf make page`，下載固定版本）。 |
| [Docling（IBM／LF AI & Data）](https://github.com/docling-project/docling) | [文件解析、OCR 與 PDF](categories/document-processing.md) | 可使用（MIT） | 實際執行 | 本輪文件解析試跑的首選：授權乾淨（MIT）、保留頁碼與座標、純本機。建議 Docker 內試跑，輸出 Markdown＋JSON（含 bbox）並與原始 PDF 並存。 S16 試跑：文字型 PDF 全對；JSON 每段有頁碼與 bbox，適合要引用頁碼時用；`--enrich-formula` 能把圖片公式轉成 LaTeX。 |
| [Explainer Video](https://github.com/doorlessai/explainer-video) | [影片與動畫](categories/ai-video.md) | 可使用（MIT） | 讀原始碼 | 中途島的兩段樣本直接用它的海戰樣式起頭：俯視航跡（ops-room-track、flotilla-track-diagram）和戰役畫卷（epichistory-3d-campaign、battle-map-tactics）；旁白換成本機聲音。 |
| [ffmpeg-skill](https://github.com/kajisho5/ffmpeg-skill) | [影片與動畫](categories/ai-video.md) | 可使用（MIT） | 讀原始碼 | 影片的剪接、字幕、音量、輸出檢查用它就好，不自己寫 ffmpeg 命令。防止錯誤再犯的兩個做法直接用在框架。 |
| [Firecrawl](https://github.com/firecrawl/firecrawl) | [網頁研究、資料集與擷取](categories/web-research.md) | 有條件（AGPL-3.0（主要）；SDK 與部分 UI 為 MIT） | 讀原始碼 | 需要大量網頁轉 Markdown 時的選項之一；本框架優先 Crawl4AI（Apache-2.0、純本機）。若用 Firecrawl 務必設 FIRECRAWL_CLOUD=off 並避免 MCP 雲端工具。 |
| [Freehand（Microsoft）](https://github.com/microsoft/FreeHand) | [AI coding 工作流程](categories/agent-workflows.md) | 可使用（MIT） | 讀原始碼 | 不換執行環境。它的結果支持 AGF 已經在做的事：指引越短越好，skill 沒有量到用處就拿掉，換模型要重量。 |
| [Gemini CLI](https://github.com/google-gemini/gemini-cli) | [CI/CD、資安與授權工具](categories/security-devops.md) | 可使用（Apache-2.0） | 讀原始碼 | AGF 臨時授權的 Gemini 端：settings.json 的 BeforeTool 呼叫共用 guard；policies/*.toml 放 commandPrefix = "git push" deny 當第二道。 |
| [gh／glab（原生 CLI 取代 MCP）](https://github.com/cli/cli) | [MCP、CLI 與 API 整合](categories/mcp-cli-api.md) | 可使用（MIT） | 讀文件 | 維持框架現行規則；這次的新證據是 Playwright 官方也改推 CLI＋skill。 |
| [InkOS](https://github.com/Narcooo/inkos) | [寫作、研究與 Podcast](categories/ai-writing.md) | 有條件（AGPL-3.0） | 讀原始碼 | 同人和混搭的做法參考首選；多條走向讓使用者挑，正好接「每 10 章看一次」。 |
| [Joern](https://github.com/joernio/joern) | [程式理解與 code graph](categories/code-understanding.md) | 可使用（Apache-2.0） | 讀原始碼 | 不整合進框架；值得在 Docker 試跑一個小型 C 專案的 data flow 查詢，作為「code graph MCP 做不到的事」的對照。 |
| [Lauren Tan：先建立信任，再放手讓 AI 合併 PR（AI Engineer 2026 演講）](https://www.inside.com.tw/article/42920-lauren-tan-spacexsi-trust-pyramid-ai-engineer-code-2026) | [AI coding 工作流程](categories/agent-workflows.md) | 可使用 | 只有搜尋摘要 | S17 依此在 practices 加「驗證與證據」、在 maintenance 加「錯誤出現第二次就升級成檢查」與「檢查的錯誤訊息寫成修正指示」。 |
| [LiteLLM (Router and proxy)](https://github.com/BerriAI/litellm) | [評測、模型路由與可觀測性](categories/benchmark-evaluation.md) | 有條件（MIT） | 讀文件 | agf ask 現在自己排免費模型順序（adapters/models.json）並處理失敗；順序、重試、cooldown 可改交 LiteLLM 的 order／fallbacks／cooldown（config.yaml），AGF 只保留資料模式（personal／commercial）與秘密過濾，因為 LiteLLM 沒有這種「資料能不能出去」的政策。Zen 額度用完這類情況可用 fallbacks 接到 Haiku。 |
| [lychee](https://github.com/lycheeverse/lychee) | [網頁研究、資料集與擷取](categories/web-research.md) | 可使用（Apache-2.0 OR MIT） | 實際執行 | 2026-12-26 起 `agf make page site` 用它；AGF 補上：照 sitemap.xml 列出每一頁、列出沒有別頁連到的頁、沒有讀完就說沒讀完。星數只過放寬的標準（1,000 星、半年內有更新），同類的沒有過 5,000 星的。 |
| [Mermaid CLI（mmdc）與 Mermaid](https://github.com/mermaid-js/mermaid-cli) | [圖解與視覺化](categories/visualization.md) | 可使用（MIT） | 讀文件 | 維持基準。建議補兩點：（1）從 cflow／clang-uml／code graph 的輸出產生 .mmd，而不是讓 AI 憑記憶畫呼叫圖；（2）記下所用 Mermaid 版本與排版引擎。 |
| [MinerU（OpenDataLab）](https://github.com/opendatalab/MinerU) | [文件解析、OCR 與 PDF](categories/document-processing.md) | 有條件（Apache-2.0 加附加條款（MinerU Open Source License）） | 讀原始碼 | 試跑的第三候選：先關遙測（MINERU_TELEMETRY_DISABLED=1），走 basic／standard ONNX。重點觀察 doclib 的引用定位、中文表現。README 的 agent 安裝指令不要執行。 |
| [music-composition-skills（jtydhr88）](https://github.com/jtydhr88/music-composition-skills) | [音樂與音訊](categories/ai-music.md) | 有條件（MIT） | 讀原始碼 | 純創作輔助 skill 的代表；可借 ARR-SPEC 概念並接本機工具（music21／LilyPond 驗證和弦與小節）。不依賴任何雲端。 |
| [OCRmyPDF](https://github.com/ocrmypdf/OCRmyPDF) | [文件解析、OCR 與 PDF](categories/document-processing.md) | 可使用（MPL-2.0） | 實際執行 | 掃描 PDF 的第一步：先 ocrmypdf --skip-text --sidecar out.txt in.pdf out.pdf，得到可搜尋 PDF 與逐頁文字，頁碼不會跑掉；結構化 Markdown 再交 Docling／Marker。 S16 試跑：掃描件的中文字全部認對，原頁面影像與頁碼不變；全形標點會變半形。 |
| [Oh Story](https://github.com/zenstory-ai/oh-story) | [寫作、研究與 Podcast](categories/ai-writing.md) | 可使用（MIT） | 讀原始碼 | 長篇小說功能的骨架：四層資料夾、逐章提交、兩條時間線直接照這個做法。 |
| [Open Notebook（lfnovo）](https://github.com/lfnovo/open-notebook) | [寫作、研究與 Podcast](categories/ai-writing.md) | 可使用（MIT） | 讀原始碼 | 「多來源整合保留引用＋轉 Podcast」的完整應用，適合在 Docker 內試跑；框架本身不整合，只作需求對照。啟動時務必改綁 127.0.0.1。 |
| [OpenAI：Harness engineering（2026-02-11）](https://openai.com/index/harness-engineering/) | [AI coding 工作流程](categories/agent-workflows.md) | 可使用 | 讀文件 | 框架 S13～S14 已把常駐規則縮短、細節按需讀，方向相同；S17 依此在 maintenance 加 lint 訊息的寫法。doc-gardening 可列為之後的工作（框架現有 `check --profile periodic` 只重跑命令，不比對文件與程式）。 |
| [pre-commit](https://github.com/pre-commit/pre-commit) | [CI/CD、資安與授權工具](categories/security-devops.md) | 可使用（MIT） | 讀原始碼 | 可產生含 `repo: local`（language: system，entry: agf check --profile fast）的 .pre-commit-config.yaml，用 default_install_hook_types 同裝 commit-msg，取代 templates/git-hook.py 的安裝；代價是 Python 相依，只在使用者已有 pre-commit 時採用。遠端 hook repo 要鎖 SHA。gate scan：BLOCK 11（全是 workflow unpinned-uses）。 |
| [Promptfoo](https://github.com/promptfoo/promptfoo) | [評測、模型路由與可觀測性](categories/benchmark-evaluation.md) | 可使用（MIT） | 讀原始碼 | 官方指南 site/docs/guides/test-agent-skills.md 與 evaluate-coding-agents.md 直接講 skill 觸發與版本比較：skill-used／not-skill-used 斷言、trajectory:step-count，provider 有 claude-agent-sdk、codex-sdk、opencode-sdk；可把 evals/host 的任務轉成 promptfoo config 或借其 skill-used 判斷。遙測（PostHog）、更新檢查、遠端生成預設開，要設 PROMPTFOO_DISABLE_TELEMETRY、PROMPTFOO_DISABLE_UPDATE、PROMPTFOO_DISABLE_REMOTE_GENERATION。gate scan：BLOCK 83（多為文件假 key），未見真實憑證。 |
| [pstack（上游，cursor/plugins/pstack）](https://github.com/cursor/plugins/tree/main/pstack) | [AI coding 工作流程](categories/agent-workflows.md) | 可使用（MIT） | 讀原始碼 | 框架已有 debug-root-cause、review-change、trace-code；可借 correct 的「強制層級」與「規則—強制對照表」改進 maintenance 指引，借 why 的「只從紀錄答」補 read-research／trace-code。不建議整包安裝：自主開 PR／合併與使用者規則衝突，58 個 skill 也違反「少而專」。 與 Superpowers 的 skill 對 AGF 7 個 skill 的對應表見 phase4/superpowers-vs-pstack.md。 |
| [pymupdf4llm](https://github.com/pymupdf/pymupdf4llm) | [文件解析、OCR 與 PDF](categories/document-processing.md) | 有條件（AGPL-3.0） | 實際執行 | 速度與記憶體是優點，但 AGPL 與無 OCR 限制多；研究對照用，不當框架依賴。 S16 試跑：文字型 PDF 每一項都對（表格、雙欄順序、中文、符號），1.3 秒、327 MB，是最快最省的。AGPL：框架只能當外部命令呼叫，不能 import。 |
| [Remotion](https://github.com/remotion-dev/remotion) | [影片與動畫](categories/ai-video.md) | 有條件（Remotion License（自訂）） | 讀原始碼 | 「Claude 寫場景程式 → 本機渲染 MP4」的主力工具之一；需先確認授權身份。在 Docker 內設定 REMOTION_TMP 與 --concurrency 試跑。 |
| [second-opinion（Trail of Bits skills）](https://github.com/trailofbits/skills/tree/main/plugins/second-opinion) | [AI coding 工作流程](categories/agent-workflows.md) | 有條件（CC-BY-SA-4.0） | 讀文件 | 直接對應框架 workflow 的「換模型審查」；可把這幾條契約用自己的話補進 review-change 或 workflow，不複製原文（CC-BY-SA）。 |
| [security-audit（Cloudflare）](https://github.com/cloudflare/security-audit-skill) | [Agent skills 與規則](categories/agent-skills.md) | 可使用（MIT） | 讀原始碼 | 與 review-change、debug-root-cause 的證據分級相近，可借三分法與「做不到隔離就不執行」的規則；不需要搬整套流程。 |
| [Serena](https://github.com/oraios/serena) | [程式理解與 code graph](categories/code-understanding.md) | 有條件（GPL-3.0-or-later） | 讀原始碼 | C／C++ 專案若已有 compile_commands.json，Serena 或直接用 clangd 是最接近「編譯器看到什麼」的選項。建議 Docker 試跑，重點看 clangd 背景索引完成前後的 references 差異。GPL 不影響本機使用。 |
| [Stickman Kino（dsauce）](https://github.com/dsauce/stickman-kino) | [影片與動畫](categories/ai-video.md) | 可使用（MIT） | 讀原始碼 | 本輪「技術報告 → 腳本 → 分鏡 → 動畫 → 旁白 → MP4」流程最完整的實例，且全本機、無付費 API；建議在 Docker 試跑 samples 的 chorus 或 hello-stickman，量時間與記憶體。 |
| [Trail of Bits Skills Marketplace](https://github.com/trailofbits/skills) | [Agent skills 與規則](categories/agent-skills.md) | 有條件（CC-BY-SA-4.0） | 讀原始碼 | 讀 testing-handbook 與 c-review 的方法；不安裝整個 marketplace。安裝個別 plugin 前要檢查 hooks 與 .mcp.json。 |
| [VitePress](https://github.com/vuejs/vitepress) | [文件解析、OCR 與 PDF](categories/document-processing.md) | 可使用（MIT） | 實際執行 | 2026-12-26 起 `agf make page` 用它，取代自己寫的 704 行產生器；AGF 只留「拿 PDF 核對每個出處」。 |
| [VoxCPM2](https://github.com/OpenBMB/VoxCPM) | [影片與動畫](categories/ai-video.md) | 可使用（Apache-2.0） | 實際執行 | 框架的旁白範本就是用它；README 寫支援九種中文方言，包括閩南話，台灣腔要試過才知道。 |
| [zizmor](https://github.com/zizmorcore/zizmor) | [CI/CD、資安與授權工具](categories/security-devops.md) | 可使用（MIT） | 讀文件 | 框架 CI 範本的首選掃描；pre-commit 與 CI 都可跑；輸出用 --format sarif 或 plain，限制量。 |
<!-- /ecosystem -->

## 比較

同類工具放在一起看，找出真正不同的技術方向：

- [記憶系統](comparisons/memory-systems.md)
- [程式理解工具](comparisons/code-understanding.md)
- [文件解析](comparisons/document-parsers.md)
- [網頁研究](comparisons/web-research.md)
- [AI coding 工作流程](comparisons/agent-workflows.md)

其他：[使用者提供的文章](articles.md)、[建議與待確認](recommendations.md)、[外部資源審查清單](security.md)、[授權判讀](license.md)。

## 欄位與標記

每一筆的欄位定義在研究規格 [SPEC.md](../../studies/ecosystem-2026-11/SPEC.md)；`python -m agf.ecosystem check`（`agf audit` 也會跑）檢查格式與表格是否和資料一致。幾個標記：

| 欄位 | 值 |
|---|---|
| `tier` | 1 優先研究；2 值得參考，設計可學但不一定引入；3 特定情境才用；4 暫不建議（維護差、重複、授權不明、資安風險或資源不符） |
| `evidence` | 查到的最深一級：實際執行（`ran`）、讀原始碼（`source`）、讀文件（`docs`）、只有搜尋摘要（`search`） |
| `license.label` | 可使用、有條件、需人工確認、不建議，判讀方式見[授權判讀](license.md) |
| `use` | `direct` 直接用、`integrate` 適合整合、`learn` 學架構、`borrow` 借鑑 skill 的做法、`study-only` 值得研究但不建議安裝、`needs-review` 需要人工確認 |
| `checked` | 最後一次人或 AI 查核內容的日期 |
| `study` | 認真讀過的紀錄：`on` 哪天、`version` 哪一版、`took` 學到或採用了什麼（沒採用就寫原因）、`next` 下次看什麼、`every` 幾天後再看（不寫就是主題推薦 90 天、其他 180 天） |
| `github` | `refresh` 從 GitHub API 抓的事實：最後 push、是否封存、stars、GitHub 偵測的授權、抓取日期 |

`github` 是程式抓的，其他欄位是研究者讀了之後寫的；兩者分開，才知道哪些會自動更新、哪些要人重看。stars 只看熱度，不代表品質。

## 新增或更新一筆

1. 在 `entries.json` 加一筆或改既有的一筆，照 SPEC 的欄位寫；沒查到的寫 `null`，不要猜。
2. 有 GitHub repo 的，執行 `python -m agf.ecosystem refresh --id <id>` 抓維護狀態（需要已登入的 `gh`，只用唯讀 API）。
3. 執行 `python -m agf.ecosystem render` 更新各頁的表格，再跑 `python -m agf.ecosystem check`。
4. 值得多說的，在分類頁的表格下方寫一段：做法、限制、和其他項目差在哪。表格以外的文字是手寫的，`render` 不會動它。

5. 認真讀過的，把學到什麼寫進 `study`；同一個主題裡做得最好的，再加進檔案最前面的 `topics`，並寫一句好在哪裡。沒有 `study` 的專案不能列為推薦。

## 定期回來學

```console
python -m agf.ecosystem due
python -m agf.ecosystem due --news
```

`due` 列出該重看的專案，主題推薦排最前面，並附上「下次看什麼」。加 `--news` 會問 GitHub：上次讀的那一版之後多了幾個 commit、出了哪些新版本，並給一個只看差異的網址；沒有新東西就把日期改成今天，不用重讀。讀完更新 `study`，學到的東西要嘛改進框架，要嘛寫一句為什麼不用。`agf health` 也會說有幾個到期了。

另外，`refresh` 全部重抓一次可以看出哪些已封存或很久沒更新。

## 和其他紀錄的關係

- [link-study.md](../../studies/records/link-study.md)、[research.md](../../studies/records/research.md)、[memory-prompt-study.md](../../studies/records/memory-prompt-study.md)、[skillkit-study.md](../../studies/records/skillkit-study.md) 與 [studies/](../../studies/README.md) 是當時的研究紀錄，寫完不再更新；資料庫的項目在 `references` 指回它們。
- 這一輪（S16）的研究規格、子代理的原始筆記與草稿在 [studies/ecosystem-2026-11/](../../studies/ecosystem-2026-11/SPEC.md)。
- 框架要怎麼用這些研究結果，排在[分析報告第六輪](../../studies/records/analysis-2026-11.md#第六輪2026-11-21s16兩份需求的對照與路線圖)的路線圖。

## 限制

- 2026-11-21～22 第一次建立：三個子代理研究，主 session 核對、合併（[merge.py](../../studies/ecosystem-2026-11/merge.py) 列出主 session 改過的每一處）。2026-11-22（S17）加到 245 筆。2026-12-23 起加上 `study` 與主題推薦；在那之前的項目多半還沒有 `study`，輪到重看時再補。第一次建立時，實際執行過 13 筆（文件解析與 C 程式理解的[試跑](../../studies/ecosystem-2026-11/trials/README.md)）、讀過原始碼 49 筆、讀過文件 94 筆、只有搜尋摘要 89 筆（多數是知名的 shell 工具）。作者自己公布的 benchmark 寫成作者自報。
- 資安事件只有標「已核對」的讀過一手來源，見[審查清單](security.md)的近期事件。
- 授權標記不是法律意見。
- 只查了公開資料；沒有使用者帳號內、公司內網或付費資料庫的資訊。
