# 記憶與 context 管理

跨 session 記住偏好、專案決策與工作狀態的工具，以及長期記憶的評測。先看隱私：存下的內容之後再送給模型服務，使用者視為上雲端；寫入時還會另外送模型整理的系統（claude-mem、Mem0、Letta）都要先取得同意。比較見[記憶系統比較](../comparisons/memory-systems.md)。

框架現在用宿主的自動記憶、`profile`、交接檔與續接 hook，不加外部記憶服務。值得借的是 DejaVu 的「決策帶範圍與檢查規則」與 Graphiti 的「失效但保留歷史」。

<!-- ecosystem:table memory-context -->
| 名稱 | 類型 | Tier | 授權 | 最後更新 | 證據 | 說明 |
|---|---|---|---|---|---|---|
| [Beads (bd)](https://github.com/gastownhall/beads) | CLI | 1 | 可使用（MIT） | 2026-12-01 | 讀原始碼 | 給 coding agent 的版本化任務圖：以 Dolt（版本化 SQL）存放，hash ID（bd-a1b2，支援 .1 子任務）避免多分支衝突；bd ready 只列沒有未解阻擋的任務，bd update --claim 原子認領，bd remember 存專案記憶，bd prime 在 session 開始輸出工作流與記憶；bd setup/ init 為 Claude Code、Codex、Cursor 裝 hook 與 AGENTS.md 指引；compaction 把舊的已關閉任務摘要化。可 stealth 模式不進專案 repo。 |
| [claude-mem](https://github.com/thedotmack/claude-mem) | 專案 | 2 | 可使用（Apache-2.0） | 2026-12-04 | 讀原始碼 | 用 hook 收集每次工具呼叫，交給另一個模型（observer）寫成 observation 與 session 摘要，存進本機 SQLite（FTS5）加可選 Chroma；下一個 session 開頭注入精簡索引，需要時再用 MCP 分三步（search、timeline、get_observations）取細節。observer 預設走使用者的 Claude 方案，也可改接 Gemini、OpenRouter 或任何 OpenAI 相容端點（含 Ollama、LM Studio、vLLM）。 |
| [Context Mode](https://github.com/mksglu/context-mode) | MCP | 2 | 不建議（Elastic-2.0） | 2026-12-23 | 讀文件 | 把工具的長輸出留在本機資料庫，只把 agent 問到的部分放進對話。 |
| [DejaVu（HMAKT99，npm dejavu-dev）](https://github.com/HMAKT99/Dejavu) | CLI | 2 | 可使用（Apache-2.0） | 2026-10-18 | 讀原始碼 | 專案層的「決策記憶」：從 Claude Code／OpenClaw 對話紀錄用規則挖出決策候選，人工審核後寫進 DECISIONS.md，投影到 CLAUDE.md、AGENTS.md、.cursorrules，再用 `dejavu check` 找違反決策或重寫已存在函式的程式。 |
| [Forget Freely, Grep Later: Lossless, Index-Free Memory for Long-Horizon LLM Agents](https://arxiv.org/abs/2611.25123) | 論文 | 2 | 可使用 | — | 讀文件 | 本文提出 GrepMem，一種用於長程 LLM agent 的記憶機制，由 append-only 的純文字對話日誌與 regular expression 搜尋工具組成，不需要 embeddings、retrieval index 或額外模型。作者以 reinforcement learning 訓練 Qwen3.5-9B，並比較五種 context management 策略。結果顯示 GrepMem 在 ContextBench 上達到 95-97% 準確率，而有損失壓縮的 baseline 最多僅 21%。 |
| [Headroom](https://github.com/headroomlabs-ai/headroom) | 函式庫 | 2 | 可使用（Apache-2.0） | 2026-11-28 | 讀原始碼 | 在內容到達 LLM 前壓縮工具輸出、log、JSON、檔案與對話的函式庫＋本機 proxy＋MCP server。JSON 與 log 由 Rust 核心做有損取樣、丟掉的原文存進 CCR store 供 headroom_retrieve 取回；文字用本機 ModernBERT（有損）；另有只做可逆 densify 的 lossless 路線。 |
| [Is Grep All You Need? How Agent Harnesses Reshape Agentic Search](https://arxiv.org/abs/2605.15184) | 論文 | 2 | 可使用 | — | 讀文件 | 用 116 題英文對話記憶比較 grep 和語意搜尋接到幾種 AI 工具的結果。 |
| [Memory for Autonomous LLM Agents:Mechanisms, Evaluation, and Emerging Frontiers](https://arxiv.org/abs/2603.07670) | 論文 | 2 | 可使用 | — | 讀文件 | 本文是一篇關於 LLM agents 記憶機制的綜述，將記憶形式化為 write--manage--read 迴圈，並以時間範圍、representational substrate 與 control policy 三個維度建立分類法，同時檢視五類機制家族。文章也追蹤評估方式從靜態 recall benchmarks 轉向多輪 agentic 測試，並討論 coding agents 等應用與隱私治理等工程議題。 |
| [qmd](https://github.com/tobi/qmd) | CLI | 2 | 可使用（MIT） | — | 實際執行 | 在本機搜尋 Markdown：全文搜尋、語意比對、再用小模型重排，用命令列或 MCP 查。 |
| [ai-memory（akitaonrails）](https://github.com/akitaonrails/ai-memory) | CLI | 3 | 可使用（MIT） | 2026-12-27 | 讀文件 | 讓不同的 AI 程式工具共用一份專案記憶和交接，換工具時接得上。 |
| [Basic Memory](https://github.com/basicmachines-co/basic-memory) | MCP | 3 | 有條件（AGPL-3.0） | 2026-12-04 | 實際執行 | 本機優先的 Markdown 知識庫，透過 MCP 讓 AI 與人讀寫同一批檔案；observations 與 wikilink 形成知識圖，支援語意搜尋與可選的 cross-encoder rerank，雲端同步可選。 |
| [Graphiti（Zep）](https://github.com/getzep/graphiti) | 函式庫 | 3 | 可使用（Apache-2.0） | 2026-11-27 | 讀文件 | 建時間性知識圖的 Python 框架（Zep 的核心）：每個事實（edge）有有效期間，新資訊推翻舊事實時把舊的標成失效而不刪除，每個事實可回溯到原始 episode。 |
| [Letta（原 MemGPT，現為 Letta Code）](https://github.com/letta-ai/letta-code) | 應用 | 3 | 可使用（Apache-2.0） | 2026-11-28 | 讀文件 | Letta 的開發已移到 letta-code：一個有記憶、身分與「做夢」（背景整理記憶）的 agent harness，有 CLI、桌面／網頁、Slack／Telegram 等頻道。原 letta repo 只剩轉址，舊 V1 API server 放在 archive branch。 |
| [MCP reference servers (memory)](https://github.com/modelcontextprotocol/servers) | MCP | 3 | 有條件（NOASSERTION） | 2026-11-30 | 讀文件 | 官方參考實作集合，其中 src/memory 是以 JSON 檔存 entities／relations／observations 的知識圖 MCP server（Node，含 Dockerfile）。倉庫授權在由 MIT 轉 Apache-2.0 的過渡中。 |
| [mcp-memory-service](https://github.com/doobidoo/mcp-memory-service) | 服務 | 3 | 可使用（Apache-2.0） | 2026-12-04 | 讀原始碼 | 自架的 agent 記憶服務：REST API、MCP、OAuth、CLI、dashboard；知識圖有 typed edges（causes／fixes／contradicts），X-Agent-ID 標記來源，conversation_id 增量存檔，SSE 事件，自動 consolidation；embedding 號稱本機 ONNX；儲存後端含 SQLite-vec，也有 Cloudflare、Milvus。 |
| [Mem0](https://github.com/mem0ai/mem0) | 函式庫 | 3 | 可使用（Apache-2.0） | 2026-11-27 | 讀文件 | 給 AI 應用的記憶層：每次對話後用 LLM 抽出記憶，存進向量庫，之後用語意、BM25、實體三路檢索。有 library、self-hosted server、雲端 Platform 三種用法，另有 CLI、MCP（OpenMemory）與 agent skills。 |
| [Memory OS（ClaudioDrews，Hermes Agent 用）](https://github.com/ClaudioDrews/memory-os) | 專案 | 3 | 可使用（MIT） | 2026-09-20 | 讀文件 | Hermes Agent 的七層記憶：工作區檔案、session 全文搜尋、結構化事實、跨 session fabric、Qdrant 向量庫、自動整理的 wiki，以及要求 agent 把注入內容當權威的「Ground Truth」層。vocus 文章談的 memory-os 是這一份，不是 bmaltais 版。 |
| [OpenHuman](https://github.com/tinyhumansai/openhuman) | 應用 | 3 | 有條件（GPL-3.0） | 2026-11-24 | 讀文件 | vocus 文章介紹它時是「桌面記憶全家桶」（Memory Tree、118 個 OAuth 服務、TokenJuice 壓縮）；現在 README 改稱 Rust 寫的 agent harness，記憶是內建功能之一：每輪前在 token 預算內挑記憶並附出處。 |
| [Qdrant](https://github.com/qdrant/qdrant) | 服務 | 3 | 可使用（Apache-2.0） | 2026-12-23 | 讀文件 | 用意思相近來找資料的向量資料庫，Rust 寫的，可以在本機跑。 |
| [ragflow（infiniflow）](https://github.com/infiniflow/ragflow) | 服務 | 3 | 可使用（Apache-2.0） | — | 讀文件 | RAGFlow 是一個開源的 Retrieval-Augmented Generation (RAG) 引擎，結合 Agent 能力，作為 LLM 的 context layer，並提供 Docker 與原始碼部署方式。 |
| [〈AI Agent 的遺忘不是一個問題，是七個：memory-os 的分層設計〉](https://vocus.cc/article/6a37e0c6fd8978000159fc90) | 文章 | 3 | 可使用 | — | 讀文件 | 介紹 ClaudioDrews/memory-os 的七層記憶，主張向量搜尋＋注入只解決「找到」，沒解決「agent 會不會用」。 |
| [〈AI 每換一個工具就把你忘光？本地記憶層的四個開源答案〉](https://vocus.cc/article/6a48c442fd89780001ba1661) | 文章 | 3 | 可使用 | — | 讀文件 | 把 dejavu（pip dejavu-memory）、mem-agent、OpenHuman、memory-os（ClaudioDrews）從輕到重排成一排，依部署重量、隱私、授權、社群活躍度選。 |
| [dejavu（jsingletonai，pip dejavu-memory）](https://github.com/jsingletonai/dejavu) | 專案 | 4 | 不建議（Apache-2.0） | — | 只有搜尋摘要 | vocus〈本地記憶層的四個開源答案〉的第一個專案：`pip install dejavu-memory`，記使用者習慣與偏好，存在 ~/.dejavu/ 的 SQLite，提供 Python、CLI、REST、MCP 四種介面。和 HMAKT99/Dejavu（專案決策）是不同專案。 |
| [LatentRAG（zhengyijia）](https://github.com/zhengyijia/LatentRAG) | 專案 | 4 | 可使用（MIT） | — | 讀文件 | LatentRAG 是 NeurIPS 2026 論文的官方實作，提出在 continuous latent space 中進行 reasoning 與 retrieval 的 agentic RAG 框架，以降低推論延遲（約 90%），並支援 LLM 與 retriever 的端到端聯合優化。 |
| [mem-agent（Dria／firstbatch）](https://github.com/firstbatchxyz/mem-agent) | 專案 | 4 | 不建議 | 2025-10-09 | 只有搜尋摘要 | 用強化學習把「管理 Markdown 記憶」訓進 Qwen3-4B-Thinking 的 4B 模型；記憶是 Obsidian 風格的 user.md＋entities/ 資料夾，透過 mem-agent-mcp 讓其他模型在背景呼叫它讀寫記憶。 |
| [memory-os（bmaltais）](https://github.com/bmaltais/memory-os) | 專案 | 4 | 不建議 | 2026-06-28 | 讀原始碼 | 給 Claude Code、Grok、Pi 的多 agent 記憶：SessionStart 注入最多 32 KB 的「凍結快照」，Stop hook 把每輪對話寫成 Markdown log 與 SQLite，`memory-os recall` 用 FTS5＋向量混合搜尋並附出處。 |
<!-- /ecosystem -->
