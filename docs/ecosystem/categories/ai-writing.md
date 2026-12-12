# 寫作、研究與 Podcast

寫作、長篇小說、研究筆記、引用管理與文件轉 Podcast。長篇小說的一致性（角色、時間線、伏筆）有兩種做法：Mythpen 是給人操作的桌面應用，集中管理角色、關係、伏筆、世界觀與時間線，也能從既有稿件反推這些資料（打包版預設開啟錯誤回報與使用統計，設定 → Privacy 可以關）；Novel Studio 是給 agent 跑的引擎，用結構化台帳與狀態機管章節。引用管理用 Zotero 加 zotero-mcp（本機讀 zotero.sqlite）；論文結構化用 GROBID（在文件解析類）。

Open Notebook 能從多份來源產生帶引用的筆記與 Podcast，但預設綁所有網路介面且沒有密碼，要改綁 127.0.0.1。文字品質由框架的寫作指引處理，這些工具負責素材與流程。

<!-- ecosystem:table ai-writing -->
| 名稱 | 類型 | Tier | 授權 | 最後更新 | 證據 | 說明 |
|---|---|---|---|---|---|---|
| [Open Notebook（lfnovo）](https://github.com/lfnovo/open-notebook) | 應用 | 1 | 可使用（MIT） | 2026-11-18 | 讀原始碼 | 開源、可自架的 NotebookLM 替代：多來源筆記本、含來源與筆記引用的問答、1～4 位講者的 Podcast 生成、REST API、20 多家模型 provider（含 Ollama）。 |
| [Mythpen](https://github.com/niyongsheng/mythpen) | 應用 | 2 | 有條件（GPL-3.0） | 2026-11-25 | 讀原始碼 | 本機優先的小說寫作駕駛艙：角色、關係、伏筆、大綱、世界觀、時間線集中管理，有六步引導的寫作模式與 AI 協作模式；可匯入既有的 TXT／EPUB，由模型切出卷與章並建立角色、世界觀、時間線、伏筆與敘事記憶；介面支援 11 種語言（含繁體中文）。 |
| [novel-studio（Xiaoyangy）](https://github.com/Xiaoyangy/novel-studio) | 專案 | 2 | 可使用（Apache-2.0） | 2026-09-23 | 讀原始碼 | Go 寫的本地優先、可恢復的長篇小說生產引擎：先推演世界與角色、封存章節計畫、逐章渲染與審核；角色獨立 Agent、世界裁決、RAG、伏筆與資源台帳、Dashboard。 |
| [The shrinking landscape of linguistic diversity in the age of large language models](https://www.nature.com/articles/s41562-026-02550-0) | 論文 | 2 | 可使用 | — | 讀文件 | 本研究以三項研究、七個資料集及超過 88 萬篇文本，檢視 LLMs 作為寫作輔助工具普及後的語言多樣性變化。結果顯示，LLMs 在潤飾與改寫時雖保留核心內容，卻會讓寫作風格趨於同質化，writing-complexity variance 降低 21–50%，並強化主流特徵、抑制其他特徵。作者指出，此趨勢可能影響 diagnostic processes、personalization、hiring assessments 與文化保存。 |
| [unslop（theclaymethod）](https://github.com/theclaymethod/unslop) | skill | 2 | 不建議（none） | — | 讀文件 | 一個開源的 agent skill，用於偵測並改寫帶有 AI 生成痕跡的公式化文字，同時保留原意與語氣；附帶獨立的 Python scanners、voice teach/mimic 功能與評估套件。 |
| [Zotero](https://github.com/zotero/zotero) | 應用 | 2 | 有條件（AGPL-3.0-or-later） | 2026-11-26 | 只有搜尋摘要 | 開源文獻管理：收集、註解、引用格式輸出（CSL）、同步，內建 PDF 閱讀器。 |
| [zotero-mcp（54yyyu）](https://github.com/54yyyu/zotero-mcp) | MCP | 2 | 可使用（MIT） | 2026-11-24 | 讀文件 | 把 Zotero 文獻庫接給 AI：搜尋（標題、作者、全文、語意）、讀 PDF 註解、本機讀 zotero.sqlite，需要時寫入。 |
| [AI writing assistants shrink linguistic diversity and blur personal identity](https://www.nature.com/articles/s41562-026-02549-7) | 文章 | 3 | 可使用 | — | 讀文件 | 研究分析約 88 萬篇文本，發現 ChatGPT 發布後，隨著 AI 使用普及，寫作變得較不多元。LLM 雖能保留原文語意，卻壓縮了語言多樣性，並使從文字推論出的作者特質產生偏差。 |
| [Awesome Novel Studio（MJbae）](https://github.com/MJbae/awesome-novel-studio) | skill 集 | 3 | 可使用（Apache-2.0） | 2026-04-14 | 讀原始碼 | Claude Code plugin：18 個專責 agent 與 10 個 skill，涵蓋 propose→design→create→polish→rewrite 的網文流程。 |
| [Humanizer](https://github.com/blader/humanizer) | skill | 3 | 可使用（MIT） | — | 讀原始碼 | 把「像 AI 寫的」英文散文改成像作者自己寫的、但不改內容的 skill：26 個依強度排序的 pattern（Not X but Y、單句收尾、三項並列、破折號、膨脹用詞、粗體裝飾、聊天殘留、對有背景的讀者重講背景等），流程為標記、改寫、檢查有沒有丟事實、定稿。 |
| [Krita AI Diffusion](https://github.com/Acly/krita-ai-diffusion) | 應用 | 3 | 有條件（GPL-3.0） | — | 讀原始碼 | Krita 的圖像生成外掛：inpaint／outpaint、ControlNet、圖層整合；後端用本機或自架 ComfyUI，也有雲端選項（會送出資料）。 |
| [novelWriter](https://github.com/vkbo/novelWriter) | 應用 | 3 | 有條件（GPL-3.0） | — | 讀原始碼 | 純文字長篇小說編輯器：每個場景一個文字檔、專案可用 git 管理、有大綱與註記、可匯出 ODT／DOCX／HTML。本機桌面程式（PyQt6），無遙測；作者的 AI_POLICY.md 限制 AI 生成的貢獻。可作為 creative 模組的本機寫作工具參考。 |
| [Pagekin（EthanYoQ）](https://github.com/EthanYoQ/Pagekin) | 應用 | 3 | 有條件（GPL-3.0） | — | 讀文件 | 書童 Pagekin 是一款免費開源的 AI 小說寫作軟體（桌面應用，支援 Windows 與 macOS），用章節藍圖、人物時間線與伏筆追蹤推進長篇與網文寫作，並可接自帶的模型 API Key 或本機 Ollama 模型。 |
| [Podcastfy](https://github.com/souzatharsis/podcastfy) | 函式庫 | 3 | 可使用（Apache-2.0） | 2026-05-04 | 讀文件 | 把網頁、PDF、YouTube、文字轉成對話式 Podcast 的 Python 套件與 CLI，LLM 寫稿、TTS 合成語音。 |
| [SurfSense（MODSetter）](https://github.com/MODSetter/SurfSense) | 應用 | 3 | 可使用（Apache-2.0） | — | 讀文件 | SurfSense 是一款開源的桌面應用程式，提供類似 NotebookLM 的私有 AI agent，可在本機研究、轉換與編輯機密文件，並支援 Docker 自架與 MCP plugin。 |
| [sloptrim](https://github.com/seyedehsanhadi/sloptrim) | CLI | 4 | 可使用（Apache-2.0） | — | 只有搜尋摘要 | 本機偵測 AI 寫作樣式並評分，宣稱在 agent 存檔後檢查每個散文檔；Apache-2.0，442 星，2026-12-02 仍有 push。只查 gh api，內容未讀。 |
<!-- /ecosystem -->
