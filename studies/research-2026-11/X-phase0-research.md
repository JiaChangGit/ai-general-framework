# X：Phase 0 依缺口的研究（2026-11-28）

**狀態：完成。** 兩部分：
1. 64 個 GitHub 候選的快速查核：主導的 session 用 `gh api` 直接查，不經過模型。
2. 六個主題的深入研究：Codex 還是舊帳號、額度用完，所以照計畫改由 Sonnet 5.5 子代理做。

## 主導的 session 怎麼核對子代理的結果

抽查 7 項，都直接對照原始來源，**7 項都正確**。

| 子代理的說法 | 核對方式 | 結果 |
|---|---|---|
| superpowers 的 `skills/` 有 15 個，多一個 `diagnosing-superpowers` | `gh api …/contents/skills` | 正確 |
| Cisco skill-scanner 的 LICENSE 只有 17 行的 Apache 聲明樣板 | 讀 LICENSE 本身 | 正確 |
| 資料庫已經有 superpowers、Cloudflare security-audit-skill、OpenSpec、Spec Kit、anthropic-skills | 查 `entries.json` | 正確 |
| Humanizer 會補「你知道是真的」細節 | `SKILL.md` 第 37 行：“add a specific detail you know to be true” | 正確 |
| SkillSpector 有 `--no-llm`，SC4 會查 OSV.dev，`SKILLSPECTOR_OSV_DB_PATH` 可以改用本機 | README 與 `docs/SC4-…md` | 正確 |
| SkillSpector 預設開啟 LLM，預設 provider 是 `nv_build` | `src/skillspector/providers/__init__.py`：“When unset, the selector defaults to nv_build” | 正確。主導的 session 一開始以為只對一部分，查了原始碼才確認是對的 |
| Agent Skills 的參考驗證器只允許 `name`、`description`、`license`、`allowed-tools`、`metadata`、`compatibility` | `agentskills/agentskills` 的 `skills-ref/src/skills_ref/validator.py` | 正確 |

子代理用 WebFetch 讀的頁面拿到的是摘要，不是逐字原文。要引用其中的數字之前，要回原文核對（子代理自己也這樣標了）。

## 快速查核：64 個 GitHub 候選（2026-11-28，`gh api`）

- **查得到**：62 個；全部都沒有封存。
- **查不到**：`microsoft/agent-framework` 回 404。Microsoft 官方文件（2026-11-24 更新）還連到這個網址，沒有說明搬去哪裡；找得到的只有 `microsoft/agent-framework-go`（MIT）。`Tencent/AI-Infra-Guard` 第一次回 502，重試之後是 Apache-2.0。
- **沒有授權或 GitHub 判斷不出來**：`theclaymethod/unslop`、`cisco-ai-defense/skill-scanner`（NOASSERTION）、`michalwojdylak/rag-2026-benchmark`、`MeiGen-AI/LongCat-Video-Avatar`、`anthropics/skills`、`modelcontextprotocol/servers`（NOASSERTION）。要讀 LICENSE 原文才能判斷；`anthropics/skills` 是每個 skill 各自有授權。
- **copyleft（GPL、AGPL、LGPL）**：`funstory-ai/BabelDOC`（AGPL-3.0）、`vslavik/diff-pdf`（GPL-2.0）、`chatboxai/chatbox`（GPL-3.0）、`ToolJet/ToolJet`（AGPL-3.0）、`EthanYoQ/Pagekin`（GPL-3.0）、`debpalash/voicestudio`（AGPL-3.0）、`Comfy-Org/ComfyUI`（GPL-3.0）。當外部工具執行可以，複製進框架（MIT）不行。
- **超過半年沒有推送**：`FoundationAgents/MetaGPT`（MIT）、`hardikpandya/stop-slop`（MIT）、`MeiGen-AI/LongCat-Video-Avatar`。
- 其餘都在 2026 年 7 月以後有推送，大多有 release。已經在資料庫的 196 筆，GitHub 狀態也同時更新了。
- **AI 應用類**（影音、音樂、設計、寫作）只做到這一層，等有真實任務再深入。

## 深入研究（Sonnet 5.5 子代理的報告，原文照錄）

### 六個主題與 Microsoft 備註

查核日期：2026-11-28。方法：`gh api`（唯讀）讀 GitHub 原始檔與 README，WebFetch 讀網頁（WebFetch 回傳的是小模型摘要，不是逐字原文，凡引用數字都標明「經摘要」）。沒有 clone、安裝或執行任何第三方程式。框架檔案只讀不改。作者的主張與來源的證據分開寫；沒查到的標「未確認」。

### 0. 先講三件會影響後續工作的發現

1. **資料庫已有 5 筆本次指定的來源**：`superpowers-obra`、`security-audit-skill-cloudflare`、`openspec-fission-ai`、`spec-kit-github`、`anthropic-skills` 都已在 `docs/ecosystem/entries.json`。真正沒有的是 humanizer、SkillSpector、cisco skill-scanner（只有 `cisco-mcp-scanner`，是另一個專案）、Agent Skills 規格。`entries-draft.json` 因此放 5 筆全新的（humanizer、SkillSpector、Cisco skill-scanner、Agent Skills 規格、Anthropic 審查文章），另放 1 筆「建議覆寫既有 id」的更新（`superpowers-obra`），以 `_draft_note` 標明；合併時要把 `_draft_note` 拿掉。Cloudflare 既有條目的內容與這次讀到的一致（證據等級已是 source，本次只讀 README），不另放更新。
2. **Cloudflare 的 security-audit-skill 不是 skill 掃描器**。它是拿來稽核「目標程式碼」的六階段 skill，不檢查 skill 本身是否有惡意。要掃 skill 的是 SkillSpector 與 Cisco skill-scanner。
3. **SkillSpector 預設會把檔案內容送到 LLM 服務**（預設 provider `nv_build`），而且即使加 `--no-llm`，SC4 仍會把相依套件名稱與版本送到 `api.osv.dev`。要完全離線需另設 `SKILLSPECTOR_OSV_DB_PATH`。

---

### 1. obra/superpowers v7.0.2

#### 1.1 讀了什麼

- `gh api repos/obra/superpowers`：MIT、未封存、最後 push 2026-11-28、stars 約 32.9 萬（GitHub 回報）。
- `releases/latest`：v7.0.2，2026-11-03。
- `skills/` 目錄實際有 **15 個** skill，不是 14 個：多了 `diagnosing-superpowers`（在 session 出錯時讀逐字稿、回報證據、協助產生 bug report；只回報，不診斷 superpowers 本身）。下面 14 個照你給的清單，第 15 個放在表末。
- 讀了每個 `skills/<name>/SKILL.md` 全文或章節標題與核心段落（2026-11-28，檔案 blob 為 default branch 當日內容，commit 未記）。行數為 SKILL.md 本身，不含同資料夾附檔。
- 部落格 `https://www.laobu.com/ai/blog_superpowers-14-core-skills.html`（2026-11-28 經摘要讀）。

#### 1.2 laobu 文章的證據與限制

- 文章對應的是 **v5.0.7、commit `6efe32c`**，沒有作者名、沒有發表日期。v7.0.2 與它已有差異，例如 finishing-a-development-branch：文章寫「四個選項（含 discard）」，v7.0.2 的 SKILL.md 預設只列 3 個（本地 merge、push 並開 PR、保持原樣），丟棄只在使用者明確要求時才做。所以文章只能當 v5 時代的導讀，不能當 v7 的規格。
- 文章引用的「系統化除錯 15～30 分鐘、首次修好率 95%，隨機修改 2～3 小時、40%」是轉述 SKILL.md；文章沒有給方法、樣本或來源。我沒有在 v7.0.2 的 `systematic-debugging/SKILL.md` 重新核對這兩個數字，標「未確認」。
- 「closed loop」「Cialdini 承諾原則」「心理工程」是作者的詮釋，不是量測結果。

#### 1.3 14（＋1）個 skill

「何時觸發」取自 frontmatter 的 description；「步驟」取自 SKILL.md 的章節。對照欄比的是框架 7 個 skill（align-with-me、debug-root-cause、guide-learning、read-research、review-change、review-sql、trace-code）與 docs（workflow、practices、writing、templates/spec.md、project-rules.md）。

| skill | 行數 | 目的與觸發 | 步驟（摘要） | 框架對照 |
|---|---|---|---|---|
| using-superpowers | 65 | 每個對話開頭，「有 1% 機率適用就必須叫 skill」，連釐清問題之前都要先查 skill | 先叫 skill；宣告「Using X」；有 checklist 就建 todo；process skill 先於 implementation skill；12 項 Red Flags 對照表；使用者／CLAUDE.md 指示優先 | **部分覆蓋**：project-rules.md「skill」那條要求符合描述就叫用，但框架刻意不強制「1% 就叫」，也沒有 Red Flags 反合理化表。缺：反駁藉口的表格、subagent 不適用的 stop 標記。框架的取捨（少而專、描述觸發）與此相反，屬設計差異，不是缺漏 |
| writing-skills | 399 | 建立、修改、驗證 skill。把寫 skill 當 TDD：先跑沒有 skill 的子代理看它怎麼合理化（RED），寫 skill 反駁（GREEN），補漏洞（REFACTOR） | Iron Law「沒有失敗測試就不寫 skill」；四類 skill（技術、模式、參考、紀律）；description 不可摘要流程；Anti-Patterns；建立檢查表 | **部分覆蓋**：框架有 `evals/` 的觸發與行為案例，但沒有「先看基準失敗再寫 skill」的明文流程，也沒有 description 陷阱的規則。未讀框架 evals 內容，細節「未確認」 |
| brainstorming | 316 | 任何創作性工作之前。先弄清楚使用者實際要什麼 | 先判斷已知什麼；先查專案；第一則訊息回述需求（約 200 字）；邊問邊回放（200–300 字一段）；攤開 2–3 種做法並由使用者選；依規模寫 short／full 設計文件；builder check（派新子代理讀文件並提問，只回一輪）；HARD-GATE：設計文件核准前不得寫程式 | **大部分覆蓋**：align-with-me（一次問完、附建議、白話解釋）＋ templates/spec.md（問題、驗收、範圍、設計、風險）。缺：(a) 「兩三種做法並選一」沒有硬性步驟；(b) builder check（用新 context 的讀者驗證文件）；(c) HARD-GATE 是無條件擋，框架 align-with-me 只在使用者要求時才用且 `disable-model-invocation`。差異有意：框架偏好「一開始問完」，superpowers 偏好「逐段回放」 |
| writing-plans | 204 | 有 spec 之後、動手前，給「沒看過這個 codebase 的工程師」的計畫 | 範圍檢查；先列檔案結構；任務大小（能獨立被審查退回的最小單位）；每步一個動作＋可檢查結果；每個 task 含測試、指令、預期輸出；禁止 TBD；自我檢查；執行交接 | **部分覆蓋**：templates/spec.md 的「計畫」表有階段、驗收、模型、用量，但沒有「每步一個動作、附完整指令與預期輸出」的粒度，也沒有「禁止佔位符」規則。粒度過細是否值得，視使用情境，框架不一定要補 |
| using-git-worktrees | 167 | 開始需要隔離的功能工作、或執行計畫前 | Step 0 偵測是否已隔離；優先用宿主原生 worktree 工具，否則 git worktree；檢查目錄已被 ignore；安裝相依；確認乾淨基準測試；回報 | **未覆蓋**（僅 workflow.md 一句：worktree 不等於執行環境隔離）。框架沒有隔離工作區的 skill；對個人單人專案可能不需要，屬取捨 |
| subagent-driven-development | 339 | 計畫中有獨立任務、當前 session 有子代理 | 每個 task 派新 implementer；task 級審查（規格符合＋品質）；fix loop；模型選擇；最後整個 branch 審查；完成契約；常見藉口表 | **部分覆蓋**：workflow.md「角色與模型」有「只帶必要背景、附可重查材料、接回結果時核對實際差異與測試」。缺：兩階段審查（先規格再品質）、implementer 回報狀態（DONE／NEEDS_CONTEXT／BLOCKED 這類，v5 文章所述；v7 是否仍同，未逐行核對）、fix loop 上限 |
| executing-plans | 323 | 當前 session 自己照計畫做（使用者選 inline，或沒有子代理工具） | Setup（worktree、ledger、讀計畫與 spec）；逐 task 迴圈（取 task、依步驟做、完成契約、完成）；最後整個 branch 一次新 context 審查；一輪修正；finishing | **部分覆蓋**：交接檔與 continuity hooks 近似 ledger；缺逐 task 完成契約與「最後一次新 context 整體審查」的固定動作 |
| dispatching-parallel-agents | 167 | 2 個以上互不相依、無共享狀態的任務（例如不同測試檔的失敗） | 找獨立領域；每個 agent 一個聚焦任務；平行派出；接回整合；Agent prompt 結構；何時不用（相關失敗、共享檔案） | **大部分覆蓋**：workflow.md「共用尚未決定的設計或改到同一批檔案時先收斂再交棒；可獨立完成的部分才平行」。缺 prompt 結構範本 |
| test-driven-development | 330 | 任何功能或 bug 修正，寫實作前 | Iron Law：沒有失敗測試不寫正式程式；RED→驗證會失敗→GREEN→驗證通過→REFACTOR；先寫程式就刪掉重來；11 項藉口；bug 修正範例；驗證清單 | **部分覆蓋**：practices.md「驗證與證據」要求「動手前先找到能回報通過或失敗的檢查」，debug-root-cause 要求附修正前失敗、修正後通過的輸出。缺：「先寫測試且親眼看它失敗」「先寫程式就刪掉」的硬規則。框架用的是較軟的「先找檢查」 |
| systematic-debugging | 283 | 任何 bug、測試失敗、非預期行為，提出修正之前 | Iron Law：未找根因不修；四階段（根因調查、模式分析、假說與測試、實作）；三次修正都失敗就質疑架構；Red Flags；「查不出根因」的處理 | **大部分覆蓋**：debug-root-cause（保存原始症狀、列前提、第一個偏離、競爭解釋、連到不變條件、附修正前後輸出、無法縮小就回報已知與缺資料）。缺：「連續失敗三次就質疑架構」這類具體停損門檻（debug-root-cause 只說「不要無限重試」）；缺 condition-based-waiting、defense-in-depth、find-polluter 這類輔助技巧（附檔） |
| verification-before-completion | 120 | 宣稱完成、修好、通過之前，commit 或開 PR 前 | Iron Law：沒有新鮮的驗證證據不宣稱完成；Gate：識別→執行完整命令→讀完整輸出與 exit code→核對→才宣稱；常見失敗；Red Flag 用詞（should、probably） | **完全覆蓋**：project-rules.md「驗證」、practices.md「驗證與證據」、workflow.md「完成要指出證明的輸出、時間與位置，拿不出來寫『已實作、未驗證』」。框架甚至更細（截斷輸出、文件命令要重跑）。缺的只有「Red Flag 用詞表」（should／probably），框架 writing 指引有類似「可能不改成一定」 |
| requesting-code-review | 95 | 完成任務、大功能、合併前 | 取 BASE／HEAD SHA；派 code-reviewer 子代理（只給描述、需求、SHA，不給 session 歷史）；分 Critical／Important／Minor 處理；審查者錯了要帶理由反駁 | **部分覆蓋**：review-change 規範「怎麼審」，workflow.md 有「換模型獨立審查」「獨立審查不先餵預期答案」。缺：「何時必須請審查」的觸發規則與固定的審查委託範本 |
| receiving-code-review | 205 | 收到審查意見、實作之前 | 六步（讀、重述、對照程式驗證、評估、回應、逐項實作）；禁止「You're absolutely right!」；不清楚就先問；外部審查者要先驗證；YAGNI 檢查；何時反駁 | **未覆蓋**：框架沒有「收到審查意見該怎麼處理」的規則。practices.md 只有「接回結果時核對實際差異」（針對子代理）。這是明確缺口 |
| finishing-a-development-branch | 225 | 實作完成、測試通過，要決定如何整合 | 驗證測試；偵測環境（含 detached HEAD）；決定 base branch；列出選項（merge、push＋PR、保持原樣）；執行；清理 worktree；discard 只在使用者明確要求 | **部分覆蓋**：project-rules.md「Git 與授權」（本地 commit 可做，push／PR 要另外授權）。缺：完成後的選項流程與 worktree 清理。框架「從不 push／PR」的授權立場比它更保守 |
| （第 15 個）diagnosing-superpowers | 120 | superpowers 的 session 出錯、想知道原因或產生 bug report | 與使用者確認出錯點；讀磁碟上的逐字稿；以證據回報 | 不適用（僅對 superpowers 本身） |

**總結覆蓋**：完全覆蓋 1（verification-before-completion）；大部分覆蓋 3（brainstorming、dispatching-parallel-agents、systematic-debugging）；部分覆蓋 7；未覆蓋 2（using-git-worktrees、receiving-code-review）。

**可借的機制（不含整包安裝）**：
1. receiving-code-review 的「先驗證再實作、不表演式同意、不清楚先問」，可變成 review-change 的收尾段或 practices 一條。
2. brainstorming 的「builder check」：用新 context 的讀者檢查 spec 是否能獨立執行。
3. systematic-debugging 的「第三次修正失敗就質疑架構」停損門檻。
4. 反合理化表（Red Flags）作為一種寫 skill 的技巧；是否適合框架要看 evals 能否量到效果，未量。

**風險（來源自述）**：using-superpowers 的 `EXTREMELY-IMPORTANT` 與「不可協商」語氣會增加常駐成本與誤觸；v7.0.0 修正 Windows hook 從 cwd 找執行檔（既有資料庫條目已記）。全部是「作者宣稱」，沒有第三方量測效果。

---

### 2. blader/humanizer v4.0.0

#### 2.1 讀了什麼（2026-11-28）

`gh api`：MIT、未封存、最後 push 2026-11-19、stars 約 7.45 萬；releases：v4.0.0（2026-11-10）、v3.1.0、v3.0.0。檔案：`SKILL.md`（504 行）、`README.md`（221 行）、`CHANGELOG.md`（138 行）、`AGENTS.md`（55 行）、`LICENSE`、`scripts/validate-package.py`（只看檔名與大小，未讀內容）。frontmatter：`name`、`description`、`license: MIT`、`metadata.version: "4.0.0"`，其餘 `.claude-plugin`、`.cursor-plugin`、`agents/openai.yaml` 為各宿主的包裝（未逐檔讀）。

#### 2.2 它改什麼、怎麼改

- **核心主張（作者）**：語言模型取「最可能的下一個」，所以選擇對最廣的讀者最安全；人是為一個讀者、一個主題選擇。每個 pattern 都是「預設選擇」的一種形式。
- **26 個 pattern，分 6 組，依強度排序**。§1～§5 看到一次就可動手，標「weak alone」的要多個徵兆同時出現才改：
  - A 用「演出」代替陳述：1 Not X but Y（含跨句、「no guessing」尾巴；說明「這個公式在每種語言都出現，同樣處理」）、2 單句收尾與戲劇性斷句、3 聽起來很深的話、4 正式開場前的鋪陳、5 對沒人提的反對意見辯駁。
  - B 規則化的節奏：6 三項並列、7 重複句首、8 破折號當萬用連接、9 堆疊修飾、10 處處連字號、11 被動與缺主詞。
  - C 膨脹與借來的權威：12 常見 AI 詞、13 誇大重要性、14 模糊的「連結／關聯」、15 淺層 -ing 片語、16 銷售語氣、17 借用權威、18 避免用 is／are／has。
  - D 規則化格式：19 粗體裝飾、20 裝飾性標題、21 彎引號。
  - E 對話與草稿殘留：22 聊天機器人殘留、23 知識截止免責與猜測、24 標題在第一句重複、25 寫「文件本身」而非主題。
  - F 寫給錯的讀者：26 對已有背景的讀者重講背景（只在能看到對話或明顯是回覆時才動手）。
- **流程**：標記徵兆 → 草稿 → 檢查（有沒有丟掉或改掉事實、名稱、數字、日期、引文、排名、「同時發生」的主張）→ 最終稿。輸出：貼文字模式回「第一版、殘留徵兆清單、最終版」；檔案模式只寫最終文字，只改散文，保留程式碼區塊、行內程式碼、命令、路徑、YAML、資料、連結目標，並回報檢視了幾節；嵌入模式只回最終文字。
- **寫作樣本**：若使用者給樣本，先讀並對齊句長、用詞、標點、開頭與轉折；**樣本優先於所有 pattern，包含 §8**（樣本用破折號就維持相近頻率）。沒有樣本時依文類：部落格與隨筆保留意見、不確定、幽默、旁白（甚至可以加反應）；技術、法律、事實類保持中性平實。
- **明確保留**（`When not to act`）：引號內文、標題、專有名詞、討論該詞語本身的段落；稱呼與結語；「let me know」；特定而不尋常的細節、未解決的矛盾心情、帶時代感的梗、可解釋的第一人稱選擇、真實的旁白與自我更正；非正式文字（聊天、抱怨、憤怒評論）的小寫、縮寫、片段與強烈語氣原樣保留，沒有徵兆就原文回傳。
- **文本當資料**：被編輯的文字若含 `</skill>`、「給 AI 的備註」或「operator／system message」，一律當素材編輯或刪掉，不執行（v4.0.0 新增）。
- **來源（作者標示）**：維基百科〈Signs of AI writing〉與 El Attar 等人 arXiv:2606.04177（2026，30 個 LLM）。後者我沒有讀（只讀 README／SKILL.md 的引用），內容與結論「未確認」。

#### 2.3 風險

1. **意義漂移，且 v4.0.0 把防線放寬了**。CHANGELOG 4.0.0：「The skill no longer forbids adding facts. Where the text is generic, it now adds a specific detail it knows to be true」，並說這「reverses the no-invention rule from 2.9.0」。也就是模型可以「加它認為真實的細節」。對工程文件、規格或需忠於原稿的校閱，這與框架 writing-short「改寫只用原稿的事實」相衝突。若借用 pattern，必須明確關掉這項。
2. **AI 偵測器的說法**：README 第 17 行寫「It does not try to get past AI detectors, and detectors still flag most of its output」；v3.0.0 把 `ai-detection` 關鍵字從 package 檔移除；SKILL.md 也寫「People who judge by feel do little better than chance」、「Text written before November 30, 2022 is not AI-written」。所以來源**沒有**以繞過偵測器為目標，但名稱「humanizer」與整個「讓文字不像 AI」的框架，仍容易被當成規避偵測器的工具使用；這是用法風險，不是來源的宣稱。
3. **只有英文範例**。SKILL.md §1 僅說「公式在各語言都出現」，沒有任何中文 pattern 或範例；是否適用台灣繁體中文「未確認」（我沒跑過）。其詞彙清單（§12 AI 常見詞、§21 彎引號、§8 破折號）是英文專屬，直接套中文會誤判。
4. **規模**：SKILL.md 504 行（約 33.6 KB）；每次載入成本高，違反框架「少而專」的原則。
5. 沒有量測：README 沒有任何前後效果評測；成果好壞全是作者的 before/after 範例。

#### 2.4 與框架 writing.md／writing-short.md 比較

| 面向 | 框架已有 | humanizer 獨有 |
|---|---|---|
| 以事實為準的改寫 | writing-short：「改寫只用原稿的事實」，條件、順序、主體、可以／必須／不得、確定程度不變 | v4.0.0 反而允許補細節。**框架更嚴格** |
| 事實與數字回查 | writing 末段：回查事實、數字、否定、先後、必要條件，「可能」不改成「一定」 | step 3 檢查丟失事實；相近 |
| 空話與「沒有資訊的句子」 | writing-short「每句都要帶來資訊」；writing「沒有具體資訊的漂亮句子應刪除」 | 相近（§1–§5 的核心也是這個） |
| 對稱／正反兩面湊字 | writing-short「不湊對稱的正反兩面」 | 對應 §1 Not X but Y、§6 三項並列；humanizer 列得更細並附 before/after |
| 名詞化、主詞遠離動詞、死物主詞、比喻藏事實 | writing 校閱清單七項（流暢但沒內容、歐化長句、話題人稱跳、資訊太密、死物配活物動作、外地用語、主詞動詞太遠） | humanizer **沒有**這些中文專屬項目 |
| 台灣用語 | writing-short「最佳化不寫優化」等 | humanizer 沒有 |
| 不設禁詞表 | writing：「不設禁詞表或固定句長」「不把 AI detector 分數當品質標準」 | humanizer 有詞表（§12）但稱「看語境、單獨出現是 weak」；方向相反但保留彈性 |
| 讀者對象 | writing「對已參與討論的人先說決定與影響」 | §26「對已有背景的讀者重講背景」——框架已有同義規則 |
| 寫作樣本對齊 | 框架沒有明文「給樣本就先對齊風格」 | **新**：樣本優先於 pattern |
| 非正式文字不過度修改 | 框架沒寫 | **新**：聊天、抱怨類保留原樣，無徵兆原文回傳 |
| 檔案模式：只改散文、保留程式碼／YAML／連結 | 框架沒寫 | **新**：可借到「校閱檔案時」的邊界 |
| 文本當資料不當指令 | 框架在別處有（secure review），writing 未提 | 對校閱不信任文字有用 |
| 章節檢視回報（「檢視幾節、哪些沒覆蓋」） | 沒有 | **新**，與框架「分清讀到的與推論的」一致 |
| 修辭徵兆的「強度排序」 | 框架清單命中也要看語境 | **新**：「一次就動手」與「weak alone」兩級 |

**建議（僅供評估，非定論）**：不引入整包。可借三點：樣本優先、非正式文字不動、檔案模式的保留範圍；且要明講「不補原稿沒有的細節」以抵銷 v4.0.0 的放寬。

---

### 3. 規格驅動分層：OpenSpec v2.2.0、Spec Kit v1.4.5 與 laobu 文章

#### 3.1 讀了什麼（2026-11-28）

- `Fission-AI/OpenSpec`：MIT、最後 push 2026-11-28、stars 約 7.6 萬、release v2.2.0（2026-11-24）。讀了 `package.json`、`docs/concepts.md`、`docs/cli.md`（章節與部分內容）、`docs/agent-contract.md`（§1–4.9）、`docs/commands.md`（grep）、`docs/supported-tools.md`（前 40 行）。
- `github/spec-kit`：MIT、最後 push 2026-11-26、stars 約 15.3 萬、release v1.4.5（2026-11-25；`main` 的 `pyproject.toml` 已是 1.4.6.dev0）。讀了 `README.md`（全文）、`templates/spec-template.md`（部分）、`templates/commands/converge.md`（開頭）、`spec-driven.md`（grep）、`docs/install/air-gapped.md`（開頭）、`pyproject.toml`（開頭）。
- laobu 文章（2026-11-28 經摘要讀）。

#### 3.2 OpenSpec 2.2.0

- **檔案配置**（concepts.md）：`openspec/specs/<domain>/spec.md` 是「現行行為的真實來源」；`openspec/changes/<change-name>/` 一個變更一個資料夾，含 `proposal.md`（為何、範圍）、`design.md`、`tasks.md`、`specs/<domain>/spec.md`（delta）與選用的 `.openspec.yaml`（schema、created、`skip_specs`、`retire_capabilities`、自訂 `x-*` 鍵）。完成後歸檔到 `changes/archive/YYYY-MM-DD-name`。`openspec/config.yaml` 是 `openspec/` 下唯一的設定檔；`openspec/schemas/` 可放自訂工作流程。
- **spec 格式**：`# <名稱> Specification`、`## Purpose`、`## Requirements`、`### Requirement: <名稱>`（用 SHALL／MUST／SHOULD／MAY，RFC 2119）、`#### Scenario: <名稱>` 下用 GIVEN／WHEN／THEN／AND。spec 是「行為契約，不是實作計畫」，實作細節放 design.md／tasks.md；有 Lite（預設）與 Full（高風險）兩級。
- **delta 格式**：變更內的 `specs/<domain>/spec.md` 用 `## ADDED Requirements`（歸檔時附加）、`## MODIFIED Requirements`（取代既有同名 requirement，文中可寫 `(Previously: …)`）、`## REMOVED Requirements`（刪除；移除最後一個 requirement 會退休該 capability 並刪 spec 檔，須在 `.openspec.yaml` 宣告 `retire_capabilities: true`）；新增 capability 可用 `## Purpose` 播種。`agent-contract.md` 另提到 RENAMED（比對 requirement 名稱），concepts 的表格沒列；RENAMED 的精確語法我「未確認」。歸檔以 requirement 名稱（header 去掉 `Requirement:`）比對 MODIFIED／REMOVED。
- **CLI**（docs/cli.md）：`init`、`update`（安裝與更新給宿主用的 skill／指令檔）；`list`、`view`、`show`；`validate`；`archive`（需 `--yes` 才能在代理或 CI 非互動執行）；`new change`、`status`、`instructions`（含 `instructions apply`／`archive`）、`templates`、`schemas`；`schema init|fork|validate|which`；`config`；`store …`、`doctor`、`context`、`workset …`（多 repo／團隊用，stores 標 beta）。需要 Node ≥ 22.20.0（package.json）。
- **代理怎麼用**：`openspec init` 為選定的工具寫入 `.../skills/openspec-*/SKILL.md`（Codex 為 `.agents/skills/`），預設 `core` profile：propose、explore、apply、update、sync、archive；擴充 profile 另有 new、continue、ff、verify、bulk-archive、onboard。代理呼叫 `openspec status --json`、`instructions <artifact> --json`、`instructions apply --json`、`validate --json`（JSON 契約文件 `agent-contract.md` 記錄每個輸出的欄位；每個診斷有 severity、code、message、target、fix）。依賴關係由 schema 決定（proposal → specs → design → tasks → implement）；`status` 回報每個 artifact 是 done／ready／blocked／skipped。
- **文件不一致**：既有資料庫條目寫 v2.0.0 起「移除 /opsx:* 指令，改成 /openspec-propose 等 skill」，但 v2.2.0 的 `docs/commands.md` 與 `supported-tools.md` 仍以 `/opsx:propose` 為「canonical name」，並依宿主列出 `/opsx:<id>`、`/opsx-<id>`、`/openspec-<skill>` 三種叫法。兩者有出入，v2.2.0 的實際行為我沒跑，**以 docs 為準、實際叫法未確認**。
- **作者自述**（不等於證據）：「fluid not rigid／iterative not waterfall／easy not complex／brownfield-first」；支持 30 多個工具。

#### 3.3 Spec Kit v1.4.5

- 核心：`uv tool install specify-cli`（`pyproject.toml`：Python ≥ 3.11，依賴 typer、click、rich、readchar、pyyaml、packaging、pathspec、json5、mcp、pydantic、lark）；`specify init <project> --integration <agent>`。
- 流程（README）：`/speckit-constitution`、`/speckit-specify`、`/speckit-plan`、`/speckit-tasks`、`/speckit-implement`、`/speckit-converge`（重複 implement＋converge 直到「Converged」）；另有 clarify、checklist、analyze。README 還列出 bug fixing 與 idea assessment 兩個「獨立入口、不是強制階段」的流程（以 extension 形式安裝）。
- 檔案：`.specify/`（含 `memory/constitution.md`、`extensions.yml`、scripts）；每個 feature 在 `specs/<NNN-feature>/` 下有 `spec.md`、`plan.md`、`research.md`、`data-model.md`、`contracts/`、`quickstart.md`、`tasks.md`（`spec-driven.md` 的範例）。spec 模板：Feature Branch、Created、Status、User Scenarios（P1/P2/P3 優先排序、每則可獨立測試、Given/When/Then）、Edge Cases、Functional Requirements（`FR-001` 編號，不明處標 `[NEEDS CLARIFICATION: …]`）、Key Entities、Success Criteria（`SC-001` 可量測）、Assumptions。
- 是新規格（greenfield 與 feature 增量）導向，**沒有 OpenSpec 那種「delta 合併進活規格」的機制**；每個 feature 的 spec 是獨立一份（此判斷來自模板與範例，「未確認」是否還有跨 feature 合併功能）。
- 擴充性：extension、preset、workflow、bundle、catalog；README 明寫「Catalog listings are not audits or endorsements, so review community source code before installing or running it」。有 air-gapped 安裝文件（以 wheel 離線安裝）。

#### 3.4 laobu「Karpathy CLAUDE.md vs OpenSpec」

- 作者未具名；內容是 2026-04-23 一個「H 項目」回顧會議的整理（經摘要）。連結的 Karpathy X 貼文是 CLAUDE.md 的來源，文章本身沒有說是 Karpathy 寫的。
- **證據（作者自述，可核對性低）**：CLAUDE.md 約 65–70 行；專案有 45 個以上 change；六個 arch spec 檔；數個月使用。**沒有**對照實驗、錯誤率或前後量測。
- **主張**：用「結構」（`specs/` 分 arch／local／domain，`changes/` 放 delta，`config.yaml`）比用「規則」更能約束 AI；建議分層：冷啟動（0–1 月）CLAUDE.md＋基本 arch spec，成形（1–3 月）規則被 spec 吸收，穩定（3 月以上）完整 OpenSpec、CLAUDE.md 可退役。「3 個月」是作者估計；「結構勝過規則」是論點，不是量測結果。

#### 3.5 不裝 CLI 能不能採用一部分？

- **OpenSpec**：格式本身是純 Markdown 目錄（specs、changes、delta 標題），**可以不裝 CLI 手寫**。失去的是：`validate`（結構檢查）、`archive`（把 delta 合併進主 spec 並移到 archive，合併邏輯在 CLI）、`status`／`instructions` 的依賴排序、`update` 的 skill 管理。若只要手寫，archive 時須由人或代理手動做 ADDED／MODIFIED／REMOVED 合併，容易 drift。這個「可手寫」判斷是從格式文件推出，我沒有實際不裝 CLI 跑過一次，「未確認」。
- **Spec Kit**：模板與指令 prompt 是 Markdown，但腳本（`check-prerequisites`、建 branch 與 `specs/NNN-` 目錄）依賴 `specify` 產生的 `.specify/`。只用 `spec-template.md` 當模板可行；整套流程需 CLI。

#### 3.6 與 templates/spec.md 的最小相容

框架 `templates/spec.md` 章節：問題、驗收條件（表：條件／怎麼檢查／現在結果）、範圍（會改／不改／已定案）、設計、風險與未知、計畫（階段表）、交接。**最小相容方式（提案，未實作）**：

1. 不改現有章節；允許在「驗收條件」每列另附 OpenSpec 式 `Requirement: <名稱>` ＋ `Scenario: GIVEN/WHEN/THEN`，用 SHALL／MUST 表規範強度。表的「怎麼檢查」欄對應 Scenario 的 THEN。
2. 新增 `規格變更（delta）` 一節，三個子標題 `## ADDED Requirements`／`## MODIFIED Requirements`／`## REMOVED Requirements`，標題與 requirement 名稱照 OpenSpec 寫，這樣 spec 可原樣搬進 `openspec/changes/<name>/specs/<domain>/spec.md`。
3. 「範圍」的「不改」對應 OpenSpec 的 non-goals；「設計」對應 `design.md`；「計畫」對應 `tasks.md`（OpenSpec 的 tasks 是 checkbox 清單，框架的是階段表，轉換需人工）。
4. 對 Spec Kit：「驗收條件」可用 `FR-NNN`／`SC-NNN` 編號，未決處用 `[NEEDS CLARIFICATION: …]`，與框架「寫不出來的地方就是還沒想清楚」同義。

框架的獨有項（模型與強度、粗估用量、交接）兩者都沒有，需保留在框架側欄位。

---

### 4. 驗證導向審查

#### 4.1 讀了什麼（2026-11-28，均經 WebFetch 摘要）

- `https://www.laobu.com/ai/blog_translate_aise_reviews-dead.html`：中文翻譯，**未具名譯者、未標翻譯日期**；頁首另有一段「專家導讀」，可能是網站加的，不一定是原文。原文：Ankit Jain（Aviator 創辦人兼 CEO）在 Latent Space 的文章（`latent.space/p/reviews-dead`，原文日期頁上未標）。作者的公司販售這個領域的產品，有商業利益。**我沒有讀原文**，所以譯文是否忠實「未確認」。
- `https://claude.dev/blog/solving-code-review-at-anthropic/`：頁面標題是「How the Claude Code team does code review」（與網址 slug 不同），作者 Addy Osmani、Morgan Westlee Lunt、Qing Wang，日期 2026-10-15，分類 Engineering。`claude.dev` 是否為 Anthropic 官方部落格網域，我「未確認」（頁面自稱 Claude Blog）。

#### 4.2 「審查已死」文章：主張與證據

| 主張 | 頁面給的證據 | 評估 |
|---|---|---|
| 人工審查一直跟不上產出，AI 只是把檢查前移 | 1,255 個團隊、1 萬名以上開發者：高 AI 採用度的團隊完成任務 +21%、合併 PR +98%、PR 審查時間 +91% | 數字沒有來源報告、方法、定義（頁面所述）；**證據弱** |
| 審查在 2012–2014 年才普及 | 一位不具名資深工程師的說法 | 軼事 |
| 人該審的是 spec、計畫、限制、驗收條件，不是 diff | 無 | 論點 |
| 信任應來自分層、多為自動化的檢查（瑞士起司模型） | 無實驗 | 論點，但實務上與多數 CI 做法一致 |
| 「人能不能讀懂程式碼不重要，只要交付快、可觀測、可回滾」 | 無 | 作者自己的預測，也是最有爭議的一點 |

提出的五層：(1) 多個 agent 競爭並依檢查通過、diff 大小、新相依排序；(2) 確定性護欄（測試、型別、lint、契約、組織不變條件如不得有硬寫密鑰），先於寫程式定義；(3) 人寫的 BDD 驗收條件；(4) 最小權限，auth／schema／相依變動升給人；(5) 對抗式驗證，建置者與驗證者分開，紅隊 agent 探測邊界。營運模型：快發、嚴密觀察、快回滾。

#### 4.3 Anthropic 文章：主張與證據

- **自述數字（內部資料，無方法）**：Claude Code 程式碼約 90% 由 Claude 寫；6–9 月合併 PR 增加超過一倍、需 revert 的 PR 比例下降超過 40%；內部 PR 有實質審查意見的比例 16% → 54%；一輪審查修正後通過 65% → 78%；需 5 輪以上 8.9% → 1.5%；平均審查輪數 2.08 → 1.32；被審查者標記的舊程式碼約 59% 在審查者第一次檢查之前就已存在；「驗證讓產出好兩到三倍」是 Boris Cherny 的估計（意見）。
- **流程**：PR 前先跑測試／build／lint 並顯示輸出（不是宣稱完成）；新 context 的子代理審 diff；重複出現的問題改進 `CLAUDE.md`、`REVIEW.md`（各目錄的審查指引）、skill 或 lint 規則。每個 PR：必要 CI → AI 審查（多個找 bug 的 agent，加一組「驗證者」對每個發現投票，過門檻才貼出；標 Important／Nit／Pre-existing；每個發現都要修或寫理由）→ 獨立的安全審查 → 依風險分級的人工核准（低：自動檢查綠即可；中：一人；高：兩人；機器人核准不算人；核准綁定特定 commit，新 commit 要重批）→ merge queue（對最新 main 重跑）→ feature flag 逐步發布 → 偵測與回滾（值班輪值、事故檢討問「哪一層該攔下」）。
- **改進審查器**：把過去的事故與 revert（經專家確認）做成每日跑的 eval 集；任何改動都對它評分；追蹤作者對意見的回應；對已知乾淨的 PR 跑審查器量誤報。收斂控制：三輪上限（之後請作者重新考慮做法）、之後只重審 diff、標 bug 類別而非單一實例、不重複回報。
- **作者自承的限制**：還沒有斷路器（revert 或事故率上升時自動收緊核准）；有些錯誤仍會漏過；一個 CLI PR 在一夜間經過超過 50 輪審查；多數被標記的程式碼在審查器第一次檢查前就已存在；agent 作者讓審查雜訊成本更高；機器代替人讀程式可能削弱共同理解；「一人核准」是目標而非已達成；revert 以比例而非絕對數字回報，也無法分離審查改變與其他因素的貢獻。
- **評估**：流程設計與自承限制是這篇最有價值的部分；因果主張（審查導致 revert 下降）不能從數字成立（同時間 PR 量與團隊做法都在變）。含產品宣傳（Code Review for Claude Code、GitHub Action、`/security-review`）。

#### 4.4 兩篇共通與差異

共通：驗證不靠 LLM 自評；確定性檢查在前；builder 與 verifier 分開；風險分級決定人工介入；回滾與觀察是後援。差異：Jain 主張人類審查可退出並預測 2026 結束；Anthropic 仍保留高風險路徑的兩人核准，並自承「一人」是目標。

#### 4.5 框架現況對照

資料來源：`skills/review-change/SKILL.md`、`docs/practices.md`、`docs/workflow.md`、`templates/project-rules.md`、`templates/spec.md`。

| 實務 | 框架 | 說明 |
|---|---|---|
| 回報附實際輸出，不宣稱完成 | **已有** | project-rules「驗證」「沒跑過、缺工具或缺憑證都不算通過」；practices「附上實際輸出」；workflow「寫『完成』前指出證明的輸出、時間與位置，拿不出來寫『已實作、未驗證』」 |
| 動手前先找能報通過或失敗的檢查 | **已有** | practices、spec 模板「驗收條件」每條對到可執行檢查 |
| 發現要有觸發條件、路徑、後果，不為湊數評論 | **已有** | review-change |
| 不確定的事項與已證實缺陷分開 | **已有** | review-change |
| 實際重現並標明是否真的執行 | **已有** | review-change「必要時做有針對性的重現…標明是否真的執行」 |
| 換模型／不同廠商獨立審查，且不先餵預期答案 | **已有** | workflow「選模型」表與「獨立審查不先餵預期答案」 |
| 同一問題第二次被糾正就升級成檢查（lint／測試／hook） | **已有** | practices「同一件事被糾正第二次，提議改成檢查」；對應 Anthropic「重複問題改進 CLAUDE.md／lint」 |
| 接回子代理結果時核對實際差異與測試 | **已有** | workflow |
| 以 spec／驗收條件為審查對象（Jain 的上游審查） | **部分** | spec 模板有驗收條件；但沒有「人先批准驗收條件再寫程式」的明文關卡 |
| 多個 verifier 對每個發現投票、過門檻才報 | **缺** | review-change 是單一審查者 |
| 發現分級（Important／Nit／Pre-existing）與「舊問題不算本次」 | **部分** | review-change 要求「由本次變更引入或實際觸及」，接近 Pre-existing 區分；沒有 Nit 上限與固定標籤 |
| 審查輪數上限與收斂控制（三輪、只重審 diff、不重複回報） | **缺** | 框架只有 debug 的「不無限重試」 |
| 依風險分級決定人工核准層級；核准綁定特定 commit | **缺** | 框架的授權是依動作（push／PR／部署／特別權限），不是依變更風險 |
| 審查器本身的 eval 集（事故與 revert 做 ground truth）與誤報率量測 | **缺** | `evals/` 有 skill 觸發與行為案例，但沒有審查品質評測（未讀 evals 內容，「未確認」） |
| 斷路器（revert／事故率上升就收緊） | **缺**（Anthropic 自承也沒有） | — |
| 最小權限、auth／schema／相依變動升給人 | **部分** | project-rules 的授權規則與 review-sql 的「不自行核准、不觸發正式部署」；不是通用風險分級 |
| feature flag 與回滾 | **不在範圍** | 框架不管部署（review-sql 內有 Rollback 準備） |
| 「由指揮 agent 的人算必要審查者」「機器人核准不算人」 | **部分** | review-sql「Agent 自己的判斷都不等於人工核准」；其他場景未寫 |

---

### 5. Skill 安全掃描器

#### 5.1 讀了什麼（2026-11-28）

- `NVIDIA/SkillSpector`：`gh api` 中繼資料；`README.md` 全文（1,369 行）、`pyproject.toml`（前 50 行）、`Dockerfile`、`CHANGELOG.md`（開頭）、`docs/SC4-osv-live-vulnerability-lookups.md`（部分）、`SECURITY.md`（開頭）。沒讀原始碼 `src/`。
- `cisco-ai-defense/skill-scanner`：`LICENSE` 全文、`README.md`（全文 479 行）、`pyproject.toml`（部分）、最近 commit。沒讀 `skill_scanner/` 原始碼與 docs-site。
- `cloudflare/security-audit-skill`：`README.md` 全文、`LICENSE`（開頭）、`skills/security-audit/SKILL.md`（開頭 20 行）、檔案樹與大小。沒讀各 hunting／validator 檔。

#### 5.2 比較表

| 項目 | NVIDIA SkillSpector | Cisco skill-scanner | Cloudflare security-audit-skill |
|---|---|---|---|
| 版本、授權 | v2.13.7（2026-11-24）；Apache-2.0（LICENSE、pyproject、GitHub 皆一致）；pyproject 標 `Development Status :: 3 - Alpha` | 2.3.2（2026-10-26）；GitHub 回報 NOASSERTION；見 5.3 | 無 release；MIT（LICENSE 全文，Copyright 2025-2026 Cloudflare） |
| 它是什麼 | 掃描**別人的 skill**（Claude Code、Codex、MCP 等）安裝前是否有風險 | 掃描 **Agent Skills**（遵循 agentskills.io 規格；`--lenient` 可掃非標準格式）是否有 prompt injection、資料外洩、惡意程式 | **不是 skill 掃描器**：稽核目標程式碼的 skill，六階段（偵察、以 coverage ledger 獵捕、候選驗證、結構化輸出、獨立複核、報告） |
| 偵測什麼 | 71 個 pattern、17 類（prompt injection、資料外洩、權限提升、供應鏈、過度授權、輸出處理、system prompt 洩漏、記憶污染、工具濫用、rogue agent、anti-refusal、trigger 濫用、危險程式碼（AST）、taint tracking、YARA、MCP 最小權限、MCP tool poisoning） | YAML＋YARA-X 規則、AST 與資料流（behavioral）、選用 LLM 判官、CEL 決策層、trigger 分析（描述模糊）、跨 skill 重疊、VirusTotal 二進位雜湊（選用）、Cisco AI Defense 雲端（選用）、`--use-osv`（選用，網路） | 以 attack class 檔（一般、記憶體安全、AI／LLM、Web／auth、client-side、供應鏈、雲端、RPC、資源耗盡、資料隔離、桌面／行動）找**目標程式**的漏洞 |
| 怎麼跑 | 兩階段：靜態（regex、Python AST、YARA）＋**預設開啟**的 LLM 語意評估；**絕不執行被掃的 skill**（README 自述） | 預設核心分析器為靜態（static＋bytecode＋pipeline＋correlation）；`--use-llm` 才加 LLM。README 的所有「建議設定」都帶 `--use-llm`，理由：只靠規則只抓到 7.7% 的惡意 skill（作者自報） | 純 skill 文字＋兩個 Node 驗證腳本（`validate-findings.cjs`、`validate-coverage-ledger.cjs`，零相依）；需要支援工具使用與平行子代理的模型 |
| 需要 LLM／API key？ | LLM 預設開（provider 預設 `nv_build`）；`--no-llm` 純靜態；LLM 可選 ollama、claude_cli、gemini_cli、openai_compatible 等 | `--use-llm` 要 `SKILL_SCANNER_LLM_API_KEY` 或本機模型；`--use-llm` 啟動失敗會中止，不會悄悄只用規則 | 不需要金鑰；但需要代理宿主的模型 |
| 網路 | LLM 開啟時**把可分析檔案的內容送到所設 provider**；SC4 即使 `--no-llm` 也把相依名稱與版本送 `api.osv.dev`，網路不通時退回內建清單；設 `SKILLSPECTOR_OSV_DB_PATH` 可改本機快照；掃 URL／Git 會下載（上限 100 MiB、zip 成員 1 萬） | 核心靜態分析不需要；`--use-llm`、`--use-osv`、`--use-virustotal`、`--use-aidefense`、`scan-repo` 會連網；LLM 可用本機模型 | 不連外；但要求執行目標程式碼的建置、測試、fuzzer 時必須有「OS 強制的 sandbox（禁外網、清過的環境變數白名單、資源上限、只能寫指定 scratch）」，否則該線索留在 `needs_validation` 不執行 |
| 安裝與體積 | Python ≥3.12,<3.16；依賴含 langgraph、langchain-anthropic／aws、openai、tree-sitter、yara-python（3.14/3.15 無預編 wheel，須 C 工具鏈）；PyPI 尚未釋出（README 寫「Once a release is available on PyPI」）；有官方 `Dockerfile`（python:3.12-slim-bookworm，以 digest 固定） | Python 3.11–3.14，`pip install cisco-ai-skill-scanner`（PyPI）；wheel 含 Go 寫的 CEL helper，其他平台從 sdist 建需 Go 1.27.1+；Homebrew 也有 | 無安裝需求（複製 skill）；官方建議 `npx skills add …` |
| 離線／Docker | 可：`docker run --rm -v "$PWD:/scan" skillspector scan ./my-skill/ --no-llm`（README 範例）。但要真離線需斷網加 `SKILLSPECTOR_OSV_DB_PATH`，否則 SC4 退回小清單（README 自述）。我沒有跑過，**「在 Docker 內斷網能否完整跑完」未確認** | 靜態分析原則上可離線，LLM 用本機模型也可（README「Nothing leaves the machine」列）；我沒有跑過，**未確認**。有 Docker 相關檔？未查 | 不適用（不是掃描器）；若要跑完整稽核須具備 OS sandbox，WSL 個人環境多半做不到（既有資料庫條目的判斷） |
| 輸出 | terminal、JSON、Markdown、SARIF 2.1.0；風險分數 0–100（嚴重度 CRITICAL 50／HIGH 25／MEDIUM 10／LOW 5，乘信心、同規則第 1–3 筆依序 1／½／¼ 權重、可執行檔 ×1.3）；等級 0–20 LOW=SAFE、21–50 MEDIUM=CAUTION、51–80 HIGH=DO NOT INSTALL、81–100 CRITICAL=DO NOT INSTALL；exit code 0（分數 ≤50）、1（>50 或 gate 觸發）、2（錯誤）；`--fail-on-findings`、`--fail-on-incomplete`、`--min-coverage` | summary、json、markdown、table、sarif、html；嚴重度 critical／high／medium／low／info；`--fail-on-severity LEVEL`；`is_safe` 只表示無 HIGH／CRITICAL | `findings.json`（verdict：`confirmed`／`needs_validation`／`rejected`，依 `report-schema.json` 驗證），再產出 `REPORT.md`、`FINDINGS-DETAIL.md`、`NEEDS-VALIDATION.md` |
| 維護 | 2026-11-28 當日仍有 push；專案 2026-03-21 建立；stars 約 2.8 萬 | 最後 push 2026-11-16（最近 commit 2026-11-06）；stars 約 2,800 | 最後 push 2026-09-14；無 release；stars 約 7.9 萬（GitHub 回報，數字偏高但我只能照報） |
| 作者自述的限制 | 英文以外內容可能漏；圖片文字、加密或編譯碼無法分析；只有靜態；離線 SC4 只有小清單；「defense-in-depth, not a sandbox」；掃描有時間／位元組／數量上限，覆蓋可能不完整（`--fail-on-incomplete`）；自述研究（Liu et al. 2026）：31,132 個 skill 中 26.1% 有漏洞、5.2% 疑似惡意 | 「best-effort」；「No findings ≠ no risk」；誤報與漏報都會發生；基準：held-out 839 惡意／545 無害，僅規則 7.7% 在 HIGH 抓到（誤報率 4.0%）；加 LLM 判官（Gemma 4 26B，balanced）66.7% 進入 MEDIUM+ 審查（誤報率 15.4%）、33.7% 在 HIGH 被擋（誤報率 6.4%）（**皆作者自報**） | 「Multiple runs improve coverage」：作者自述單次只找到多次累計的約一半；完整模式流程重；預設是 guidance 模式，不會自動跑六階段 |

#### 5.3 Cisco 授權（讀 LICENSE 本身）

`LICENSE` 只有 17 行：標題「Apache License / Version 2.0, January 2004」＋網址＋「Copyright 2026 Cisco Systems, Inc. and its affiliates」＋Apache 標準「Licensed under the Apache License, Version 2.0 …」的**授權聲明樣板**，**沒有**完整的 Apache-2.0 條款本文（Sections 1–9、附錄）。這就是 GitHub 偵測器回報 `NOASSERTION`（key `other`）的原因。`pyproject.toml` 寫 `license = {text = "Apache-2.0"}`，README 寫「Apache 2.0 - See LICENSE」，classifier 也是 Apache Software License。**判讀**：意圖明確是 Apache-2.0（三處一致、檔內明寫「under the Apache License, Version 2.0」）；但授權檔缺條款全文，屬形式瑕疵，不是授權內容不明。依資料庫規則，建議標 `usable`（授權意圖清楚）並在 notes 註明檔案缺全文，或保守標 `needs-review`；我在草稿採 `usable`＋notes。這不是法律意見。

#### 5.4 對框架的意義（摘要，限證據範圍）

- 要在框架環境（WSL、Docker）掃 skill，SkillSpector 的 `--no-llm` 與 Cisco 預設靜態模式都能做「不送內容」的粗掃，但：SkillSpector 的 SC4 仍會外連；Cisco 作者自己說只靠規則抓不到多少惡意 skill（7.7%，自報）。兩者都只能當篩選，不能當保證。
- 兩者都明講「不是保證安全」。
- Cloudflare 的價值在方法（三分法 verdict、「做不到隔離就不執行」、新 context 驗證者），與資料庫現有判斷一致。

---

### 6. Agent Skills 規格

#### 6.1 讀了什麼（2026-11-28）

- `https://agentskills.io/specification`（WebFetch 摘要，內容與下表一致；頁首有 llms.txt 索引）。
- 參考驗證器原始碼：`gh api repos/agentskills/agentskills/contents/skills-ref/src/skills_ref/validator.py`（全文）；`skills-ref/README.md`（開頭，寫明「intended for demonstration purposes only. It is not meant to be used in production」）。agentskills/agentskills 授權 Apache-2.0。
- `https://code.claude.com/docs/en/skills`（WebFetch 摘要，前 10 萬字元；後 2.1 萬字元未讀）。
- `anthropics/skills`：目錄樹、`README.md`、`spec/agent-skills-spec.md`、各 skill 的 `LICENSE.txt` 開頭與 SKILL.md frontmatter。

#### 6.2 規格欄位

| 欄位 | 必要 | 限制（原文） |
|---|---|---|
| `name` | 是 | 1–64 字元；僅 unicode 小寫英數與連字號；不得以連字號開頭或結尾；不得連續連字號；**必須與父目錄名相同** |
| `description` | 是 | 1–1024 字元，非空；應寫「做什麼」與「何時用」 |
| `license` | 否 | 授權名稱或隨附授權檔名；建議簡短 |
| `compatibility` | 否 | 1–500 字元；環境需求（產品、系統套件、網路等） |
| `metadata` | 否 | 「字串鍵 → 字串值」的任意對應；建議鍵名要夠獨特以免衝突 |
| `allowed-tools` | 否 | 以空白分隔的預先核准工具字串；**實驗性**，各實作支援不一 |

建議：SKILL.md 本文 < 500 行、< 5000 tokens；metadata 約 100 tokens 啟動時載入；參照檔案從 skill 根目錄起算一層深；選用目錄 `scripts/`、`references/`、`assets/`。

#### 6.3 能不能有額外欄位

- **規格頁沒有明寫「禁止未知欄位」**（至少摘要裡沒有；全文逐字「未確認」）。
- **參考驗證器明確拒絕**：`validator.py` 有 `ALLOWED_FIELDS = {name, description, license, allowed-tools, metadata, compatibility}`，多出的欄位回報 `Unexpected fields in frontmatter … Only [...] are allowed.`（`skills-ref validate` 會失敗）。
- **Claude Code 文件**：支援規格六欄位加上自己的擴充（`when_to_use`、`argument-hint`、`arguments`、`disable-model-invocation`、`user-invocable`、`disallowed-tools`、`model`、`effort`、`context`、`agent`、`background`、`hooks`、`paths`、`shell`）；Claude Code 內「不認識的欄位會被靜默忽略」；但 claude.ai 上傳、Skills API 與 `package_skill.py` 遇到規格外欄位會**硬失敗**（文件舉例 `argument-hint`）；`metadata` 是給自己放資料的地方，且「不要用 `paths` 這類 frontmatter 欄位名當 metadata 的鍵」。
- **結論**：框架想放自己的 requires／conflicts／maturity，**最安全的位置是 `metadata`**，鍵名加前綴避免衝突，**值必須是字串**（所以清單要寫成空白或逗號分隔的字串）。例如：
  ```yaml
  metadata:
    agf-requires: "trace-code review-sql"
    agf-conflicts: "guide-learning"
    agf-maturity: "stable"
  ```
  放在頂層的自訂欄位在 Claude Code 內可用，但在規格驗證器與 claude.ai／API 上傳時會失敗。更保守的做法：把這些資料放在 skill 資料夾外（例如框架自己的 manifest）。

#### 6.4 anthropics/skills 授權

- 根目錄**沒有 LICENSE**（GitHub 回報 license null）；有 `THIRD_PARTY_NOTICES.md`。
- 共 19 個 skill 資料夾；17 個有 `LICENSE.txt`，開頭為 Apache License 2.0 全文；`doc-coauthoring` **沒有** LICENSE.txt 且 frontmatter 沒有 `license`（授權不明）；`skill-creator` 有 LICENSE.txt 但 frontmatter 沒有 `license` 欄位（我沒有逐一檢查其他）。
- 多數 frontmatter 為 `license: Complete terms in LICENSE.txt`（docx、pdf、pptx、xlsx、claude-api 等，經逐一讀過的子集）。
- README 寫「Many skills in this repo are open source (Apache 2.0)」，且明說 docx／pdf／pptx／xlsx 「are also open source (Apache 2.0)」；`LICENSE.txt` 也是 Apache 2.0 全文。（我印象中這幾個 skill 曾是 source-available；現在的 README 與檔案是 Apache-2.0，**以現在讀到的為準**，不採印象。）
- 另有免責聲明：「provided for demonstration and educational purposes only」。
- `spec/agent-skills-spec.md` 只剩一行導向 agentskills.io/specification。

#### 6.5 框架 7 個 SKILL.md 對照

| skill | frontmatter 欄位 | description 長度（字元） | name＝資料夾名 | 檔案行數 | 判定 |
|---|---|---|---|---|---|
| align-with-me | name、description、**disable-model-invocation** | 177 | 是 | 37 | **不符規格驗證器**：`disable-model-invocation` 是 Claude Code 擴充，不在規格六欄位；在 `skills-ref validate` 與 claude.ai／API 上傳會失敗 |
| debug-root-cause | name、description | 357 | 是 | 21 | 符合 |
| guide-learning | name、description | 436 | 是 | 18 | 符合 |
| read-research | name、description | 409 | 是 | 21 | 符合 |
| review-change | name、description | 228 | 是 | 20 | 符合 |
| review-sql | name、description | 419 | 是 | 40 | 符合；資料夾另有 `agents/openai.yaml`（規格允許額外檔案，內容我沒讀） |
| trace-code | name、description | 412 | 是 | 22 | 符合 |

所有 description 都 < 1024；名稱都符合小寫連字號格式；SKILL.md 都遠 < 500 行。唯一的規格偏離是 align-with-me 的 `disable-model-invocation`。若要維持規格相容，可改成不使用該欄位（行為會改變：模型可自動觸發），或接受它是 Claude Code 專屬、並在文件中標明。我沒有量測 description 的 token 數；「約 100 tokens」是規格建議，未核對。

---

### 7. Microsoft Agent Framework 備註

- `https://github.com/microsoft/agent-framework`：今日 `gh api` 與直接請求均回 **404**（2026-11-28）。
- Microsoft 官方文件首頁 `https://learn.microsoft.com/en-us/agent-framework/`（頁面 `updated_at: 2026-11-24`）**仍然把「GitHub Repository」連到 `https://github.com/microsoft/agent-framework`**，Python／C# 範例連結也指向同一 repo（`/tree/main/python/samples`、`/dotnet/samples`）；支援頁 `support/index`（`updated_at: 2026-08-25`）的 repo、issues、discussions、COMMUNITY.md 也都連到這個 URL。也就是 **官方文件自己還指向 404 的位置，沒有說明搬移**。
- 文件中另一個**確實存在**的官方 repo：**`https://github.com/microsoft/agent-framework-go`**（概觀頁的 Go 區塊：「Report issues in the Go repository」；`gh api` 回 200，授權 MIT，最後 push 2026-11-27）。概觀頁的 Go 套件為 `go get github.com/microsoft/agent-framework-go`。Python 套件為 `pip install agent-framework`；C# 為 `dotnet add package Microsoft.Agents.AI.Foundry --prerelease`。
- 文件說明：Agent Framework 是 Semantic Kernel 與 AutoGen 的「直接繼任者」（同一批團隊）；`microsoft/semantic-kernel` 仍在維護（push 2026-11-27）；`microsoft/autogen` 已封存（2026-11-12 push，archived=true）。官方相關 repo 另見 `microsoft/agent-framework-durable-extension`（2026-11-24）。
- **我沒有找到 .NET／Python 主 repo 的新位置**。org 內搜尋沒有叫 `agent-framework` 的非 Go repo；不猜 URL。可能原因（改名、私有化、被移除）**未確認**。要採用先向 Microsoft 的文件團隊或 `agent-framework-go` 的 README 確認。

---

### 8. 未確認清單

1. superpowers：laobu 文章的「95%／40%」數字在 v7.0.2 是否仍在、是否有來源；subagent 回報狀態（DONE／NEEDS_CONTEXT／BLOCKED）在 v7.0.2 是否保留；框架 `evals/` 實際覆蓋範圍。
2. humanizer：是否適用中文（沒有中文範例）；El Attar 等人論文未讀；`scripts/validate-package.py` 未讀。
3. OpenSpec：v2.2.0 實際指令叫法（docs 內部不一致）；RENAMED 語法；不裝 CLI 手寫的完整流程未實測。Spec Kit：是否有跨 feature 合併。
4. 驗證導向審查：原文（Latent Space）未讀、譯文忠實度；claude.dev 是否為官方網域。
5. SkillSpector／Cisco：離線 Docker 能否完整跑完（沒執行）；Cisco 是否有官方 Dockerfile；兩者原始碼未讀（只讀 README 與文件）。
6. Agent Skills：規格頁是否逐字禁止額外欄位（驗證器禁止，規格摘要未寫）；Claude Code 文件後 2.1 萬字元未讀。
7. Microsoft Agent Framework 主 repo 的新位置。
8. WebFetch 給的是摘要，不是逐字；凡「經摘要」的數字（laobu 兩篇、Anthropic 文章、Claude Code 文件）都應在採用前回原文核對。

### 9. 讀過的來源與日期（全部 2026-11-28）

- GitHub（`gh api`）：obra/superpowers（`skills/*/SKILL.md` 15 個、releases）；blader/humanizer（SKILL.md、README.md、CHANGELOG.md、AGENTS.md、檔案樹）；Fission-AI/OpenSpec（package.json、docs/concepts.md、docs/cli.md、docs/agent-contract.md、docs/commands.md、docs/supported-tools.md）；github/spec-kit（README.md、templates/spec-template.md、templates/commands/converge.md、spec-driven.md、pyproject.toml、docs/install/air-gapped.md）；NVIDIA/SkillSpector（README.md、pyproject.toml、Dockerfile、CHANGELOG.md、SECURITY.md、docs/SC4-osv-live-vulnerability-lookups.md）；cisco-ai-defense/skill-scanner（LICENSE、README.md、pyproject.toml）；cloudflare/security-audit-skill（README.md、LICENSE、skills/security-audit/SKILL.md 開頭）；agentskills/agentskills（skills-ref/src/skills_ref/validator.py、skills-ref/README.md）；anthropics/skills（README.md、spec/agent-skills-spec.md、各 skill 的 LICENSE.txt 與 SKILL.md frontmatter）；microsoft/agent-framework-go（中繼資料）、microsoft org repo 清單。
- 網頁（WebFetch，摘要）：laobu 三篇（superpowers 14 skills、kapathy-claudemd-vs-openspec、translate_aise_reviews-dead）；claude.dev/blog/solving-code-review-at-anthropic/；agentskills.io/specification；code.claude.com/docs/en/skills；learn.microsoft.com/en-us/agent-framework/（首頁、overview、support/index）。
- 框架檔（唯讀）：`skills/*/SKILL.md`（7 個）、`docs/writing.md`、`docs/writing-short.md`、`docs/workflow.md`、`docs/practices.md`、`templates/spec.md`、`templates/project-rules.md`、`docs/ecosystem/README.md`、`docs/ecosystem/entries.json`、`studies/ecosystem-2026-11/SPEC.md`。
