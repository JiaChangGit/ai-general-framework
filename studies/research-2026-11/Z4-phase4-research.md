# Z4：Phase 4 的研究（2026-11-29）

這一階段的研究分三層：
- 文件 D 第 8 節列的優先專案深入查。
- 和軟體工程有關的來源快查。
- AI 應用與個人助理只登記。

所有結果都進了 `docs/ecosystem/entries.json`。這份報告只寫結論，以及這些結論怎麼來的。

數字分三種：
- **量到的**：本機實際跑過。
- **讀到的**：讀原始碼或文件。
- **作者宣稱**：專案自己寫的，沒有驗證。

## 一句話

- 九個優先專案都**不直接接進框架**，只借設計。理由大多是預設行為和使用者的隱私決定衝突：預設送資料出去、預設開 telemetry、預設給全部權限。
- 三個外部設計 skill 實際跑了一次 `module vet`，找到框架自己的三個誤報，都已經修掉。
- Headroom 在一份 JSON 上省了 44%～54% 的 token，答案的正確率沒有下降；log 與程式碼則完全沒壓縮。
- OpenCode Zen 的免費額度在當天用完，原本給免費模型的工作改用 Haiku 5.5 做完，花了不到 1 美元。

## 深入查的九個

讀的是官方 repo 的原始碼、issue 與 release，查核日期都是 2026-11-28 或 29。完整紀錄在資料庫各筆的 `architecture`、`privacy`、`security`、`weaknesses`、`integration_value` 欄位。

| 專案 | 判定 | 主要理由 | 借什麼 |
|---|---|---|---|
| Orca（stablyai） | 只借設計 | agent 權限預設全開、預先信任 repo；它自己當 coordinator，和「Claude Code 當 coordinator」相反 | Run／Task／Dispatch 三層，以及 worker 回報完成時必須帶 taskId 與 dispatchId 的契約 |
| OmniRoute | 暫不建議（tier 4） | 在 Claude Code 與 Anthropic 之間偽裝 client、改寫 system prompt；預設綁 `0.0.0.0`、npm 安裝不強制 API key；曾有 critical RCE（GHSA-hf57-cqmx-p4gr） | 免費額度目錄的格式。後來只裝 LiteLLM |
| LiteLLM | 有條件採用，已在容器裡裝好 | 只做轉送、不偽裝；沒有資料庫時只靠設定檔；telemetry 預設不送。缺點是發版管道曾被入侵、advisory 多 | 見下方「本機閘道」 |
| Trail-Code | 只借設計 | C 的呼叫圖只認得名稱直接呼叫，看不到 ops table、callback、巨集；telemetry 預設開 | learning 檔的欄位（touches、已決定、試過排除的、注意事項、花了多少 token），可以放進交接範本 |
| codebase-memory-mcp | 不當預設 adapter | 2026-11 的 S16 實測，C 的 ops table 與巨集會安靜地漏掉；daemon 與預設 hook 會改使用者設定；kernel 規模在 12 GB 記憶體的 WSL 上有 OOM 風險 | 結果附上「哪些有索引、哪些跳過」；呼叫與一般引用分開記；資源上限超過就整次失敗 |
| claude-mem | 只借設計，沒有試跑 | observer 預設送 Anthropic，telemetry 預設開，會自動更新並執行，不遮蔽秘密 | 三步檢索（索引→時間線→細節）、寫入前就濾掉 `<private>`、依最後確認日期衰減排序 |
| Headroom | 只做離線實測 | MITM proxy 型產品，夾在所有流量中間；beacon 預設開 | 壓縮後自己驗證能不能還原，失敗就送原文；traceback 整段保留 |
| Superpowers 與 pstack | 不整包匯入 | 兩套都會自己一路做下去（不在 task 之間停、自動開 PR），和使用者的規則衝突 | 已經借進新的 skill：除錯 3 次失敗就質疑架構、怎麼接收審查意見、條件式的 TDD |

Superpowers 與 pstack 重疊的四塊，各只選了一個來源。結果在 Phase 4 的 9 個新 skill 與 3 個補強裡（`skills/receive-review` 等，預設關閉）。

## 快查與登記

- **範圍**：快查 35 個和軟體工程有關的 repo，登記 23 個 AI 應用與個人助理的 repo。其中 5 個資料庫已經有了，所以新增 52 筆。加上下面的 22 篇文章，資料庫從 257 筆變成 331 筆。
- **做法**：
  - 授權、release、星數、最後推送日期，都由腳本用 `gh api` 抓。
  - 模型只寫文字：一句摘要；快查另外寫資料會不會離開本機、能不能在本機跑，並各附一句 README 原文。
  - 原文逐字比對，71 句裡有 69 句完全吻合。
  - tier、分類與用法由我決定，模型的建議只當參考。
- **抽查**：隨機抽 12 筆（兩成），對照 README 的開頭，0 筆錯。另外，57 份摘要裡出現的每一個數字，在 README 或 API 事實裡都找得到。錯誤沒有超過一成，所以不用整批重做。
- **模型**：原本要用 OpenCode Zen 的免費模型，見下方「免費模型」。最後用 Claude Haiku 5.5，58 次呼叫共 0.24 美元。
- **未確認**：`microsoft/agent-framework` 在 GitHub 回 404。名稱相近的 `microsoft/agent-framework-go` 是另一個 repo，沒有拿來代替。

沒有完整網址的名稱，用 `gh search` 確認：
- 資料庫裡已經有：Ponytail、graphify、CodeGraph、fastctx、AnyDoc、Firecrawl、MythPen、claude-animated-shorts。
- 兩篇 Microsoft Inside Track 用標題在 microsoft.com 找到正式網址，已經併進文章。
- 「Claude Code Setup」是 claude.com marketplace 的外掛頁，當文章處理。

## 文章與論文

文件 D 的 J 節，加上兩篇用標題找到網址的 Microsoft Inside Track，共 28 個網址：

- 用 curl 抓全文，只把公開頁面送給模型。
- 25 篇讀得到。其中 4 篇資料庫已經有了，新增 21 篇。
- OWASP LLM Top 10 2026 的兩頁用 curl 只抓到選單，改請 web-fetch 代理讀，新增一筆。
- Reddit 那一篇要登入才看得到，沒有讀，也沒有登記。

處理流程：

- Haiku 寫摘要，並各挑幾句「有資料支持的」與「作者看法」，附原文。原文逐字比對全部吻合。
- **但分類沒通過抽查**：隨機 5 篇裡，Sourcegraph 那篇被放進「證據」的兩句，是模型自己也標了「沒有來源」的估計。
- 我把全部 75 筆「證據」逐筆重分，有 22 筆不算證據，例如研究方法的描述、功能說明、名詞定義、沒有來源的估計。
- 重分之後分三種：
  - 有資料：研究，或引用的報告。
  - 廠商或作者自述的數字。
  - 看法。
- 資料庫裡每篇的 `learning_value` 照這三種列出原文，只有自述或只有看法的，另外寫在 `weaknesses`。

對框架有用的幾篇：

- **GrepMem**（arXiv 2611.25123）：只用 append-only 的純文字日誌加 grep 當 agent 的記憶，在 ContextBench 上正確率 95%～97%，會丟資料的作法最多 21%。這支持框架「Markdown 記憶為主、需要時再搜尋」的做法。
- **ELEPHANT**：LLM 在一般建議裡比人類多 45 個百分點去「顧及使用者的面子」；在道德衝突裡，48% 的情況會兩邊都同意，看使用者站哪一邊。這和 `align-with-me`、`receive-review` 要模型不附和使用者的設計直接相關。
- **Nature 2026 的兩篇**：88 萬篇文字、三個研究顯示，用 LLM 潤稿會讓寫作風格變得一致，複雜度的變異明顯下降。這是 `humanize-text` 的依據之一。
- **OWASP LLM Top 10 2026**：Excessive Agency、Supply Chain、Hidden Context Exposure 三項，可以拿來對照框架的資安關卡。
- **廠商案例**（OpenAI 的 Asana、Chatham、Richpanel，Anthropic 的 Barclays，Microsoft Inside Track 兩篇）：數字都是廠商自述，只當方向。

## 三個設計 skill 的 `module vet`

hallmark、taste-skill、anti-slop 各包一層 `module.json`，在本機 commit。不安裝，也不寫登錄檔。

第一次跑時，框架自己有三個誤報：
- frontmatter 解析器不認得 YAML 的 `>-` 多行寫法，也不認得 `opencode/slash` 這種 metadata key。
- shell 腳本一律用 `sh` 跑，沒照 shebang 用 `bash`。
- 不會被安裝的檔（eval/、site/）也試跑、也要核准：hallmark 的評測伺服器被判 BLOCK，另有 500 筆 WARNING，一個檔一筆。

修正在 commit 1a4f187。現在安裝與 vet 用同一個判斷，只有 `skills/<名稱>/` 底下的檔要試跑、要人讀、要核准。

修正後的結果：

| skill | 結果 | 要人讀的檔 | 值得注意的 |
|---|---|---|---|
| hallmark（04977e1） | NEEDS_REVIEW | 73 | `version` 不是 Agent Skills 的欄位；skill 裡有 html／js 範例 |
| taste-skill（v2.5.1） | BLOCK（真的） | 390 | `name` 和資料夾名稱不同。SKILL.md 掛了 Stop hook，每次結束都用 node 跑 `gate.mjs`，而且會到 `$HOME/.claude/skills` 等好幾個地方找這個檔，所以實際跑到的不一定是審查過的那份 |
| anti-slop（f07c572） | NEEDS_REVIEW | 8 | 兩份 SKILL.md 超過 500 行 |

結論維持 Phase 1 的決定：只借設計規則，不安裝。taste-skill 有 390 個要人讀的檔，實際上讀不完。

## C 與 kernel 程式的確定性工具

在一個答案已知的小 C 程式上，比較 ctags、cscope、cflow：

- 三個都看不到 function pointer 與巨集參數裡的呼叫。
- cscope 的文字搜尋可以找到 ops table 的初始化。

結果與做法寫在 `skills/trace-code/references/c-and-kernel-tools.md`。

## Headroom 離線實測

Headroom 0.45.0（wheel 離線安裝在斷網的容器裡）壓縮框架自己的三份材料：研究資料庫 80 筆的 JSON、一段測試 log、一支 Python 程式。

| 材料 | 原本 | default 模式 | agent 模式（自稱無損） |
|---|---|---|---|
| JSON | 4,546 tokens | 2,566（−44%） | 2,074（−54%） |
| log | 7,838 | 沒有壓縮 | — |
| 程式碼 | 5,493 | 沒有壓縮 | — |

在 JSON 上用 15 題答案已知的問題，給 Haiku 5.5 問三個版本：
- 原文 14 題對。答錯的那題其實答對了，只是多說了一句。
- default 14 題對。
- agent 15 題對。

default 答錯的那一列，壓縮後的資料其實是對的，是模型讀錯了。兩種模式都保留了全部 80 列。

結論：
- 對表格型的 JSON，Headroom 能省將近一半，答案沒有變差。
- 15 題、一個模型、一份資料，只能當方向。
- 輸出是 Headroom 自己的精簡表格格式，不是 JSON。
- 不接進日常工作。

## 免費模型

- **OpenCode Zen 的資料條款**（讀到的）：
  - Big Pickle、Tidepool、Seaglass、Iceman、Flint 40B 與 NVIDIA Nemotron 系列，可能拿送去的資料改進模型。
  - Beam Free 不拿來訓練，但保留 30 天。
  - 其他的不保留。
- **品質**（量到的）：4 份 README、12 題，答案要逐字引用原文。
  - deepseek-v4.1-flash-free 11 題對，約 6 秒一題。
  - big-pickle 11 題，beam-free 10 題。
  - nemotron-3.5-super-vl-free 與 mimo-v2.6-flash-free 都逾時。
  - 每個模型都錯在同一題，原因是評分只認一種寫法，README 其實列了好幾種。
- **額度用完**：2026-11-29 起，每個免費模型都回 `Free usage limit reached`，`opencode run` 卡到 timeout 才結束。
  - helper 現在一看到這句就停下整批工作，不會再一題一題等到 timeout。
- **第二意見的初審**：免費模型沒辦法量了。Haiku 5.5 在 5 個埋好的 bug 裡找到 5 個，沒有誤報，達到「一半以上」的門檻，所以初審先用 Haiku。
- **本機閘道**：只裝 LiteLLM，以 Gemini 與 OpenRouter 為主。版本選擇、簽章、掃描與容器設定見 [Z4-phase4-gateway.md](Z4-phase4-gateway.md)。
  - 使用者輸入金鑰之後，用同一組題目量過：OpenRouter 的 nemotron-3-ultra-550b 與 particle-1 都是 README 題 11/12、埋好的 bug 5/5，和 Zen 最好的模型同級；Gemini 的免費層這一天大多過載，flash-lite 7/12、3/5。Gemini 免費額度與 OpenRouter 免費模型都只送公開資料。

## 花費

| 項目 | 模型 | 美元 |
|---|---|---|
| 交接 6 題重量測 | Opus 5.5 | 2.72 |
| 快查、登記、文章、初審與 Headroom 問答 | Haiku 5.5 | 0.34（215 次呼叫，其中撞到 5 小時上限的那些不計費） |
| 研究子代理（深入查九個） | Sonnet 5.5 | 用訂閱額度，沒有逐筆記帳 |
