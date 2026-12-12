# 影片與動畫

不靠大型影片生成模型、用程式產生影片：AI 寫腳本、分鏡與場景程式碼，本機的 renderer 組成 MP4。最貼近這個流程的有兩個：Cinematic Skill（旁白紀錄片，一個連續鏡頭掃過照片、地圖與數字，素材從 Wikimedia Commons 下載時就記下授權並拒絕非自由授權的檔案）與 Stickman Kino（火柴人動畫，全本機、用 Kokoro 做旁白、旁白長度決定畫面）；Remotion（React，個人與三人以下公司免費）、Hyperframes（HTML 加 GSAP）、Manim（數學與演算法動畫）、Motion Canvas 是不同的場景寫法。

8 GB 的 WSL 跑得動，瓶頸在 headless Chrome 逐格渲染。Stickman Kino 的安裝腳本會下載並安裝 Chrome 函式庫與 TTS 模型，要先在容器裡評估。

<!-- ecosystem:table ai-video -->
| 名稱 | 類型 | Tier | 授權 | 最後更新 | 證據 | 說明 |
|---|---|---|---|---|---|---|
| [Cinematic Skill](https://github.com/Moh4696/cinematic-skill) | skill | 1 | 可使用（MIT） | 2026-11-09 | 讀原始碼 | 讓 coding agent 用程式做旁白紀錄片：寫腳本、錄旁白、找公有領域的圖片並記下授權，再把照片、文件、地圖與數字放在同一張大看板上，用一個連續的鏡頭移動串起來，每個畫面重點對準旁白的字。不是影片生成模型，每一格都由 Python 的 Skia 畫出來。 |
| [Remotion](https://github.com/remotion-dev/remotion) | 函式庫 | 1 | 有條件（Remotion License（自訂）） | 2026-11-28 | 讀原始碼 | 用 React 寫影片：程式化的場景與動畫，由 Chrome 逐格渲染，ffmpeg 編碼成 MP4；含 Studio 預覽、CLI、Lambda、字幕與 Whisper 整合、以及一組 agent skills。 |
| [Stickman Kino（dsauce）](https://github.com/dsauce/stickman-kino) | skill 集 | 1 | 可使用（MIT） | 2026-10-08 | 讀原始碼 | 由 coding agent 導演、以程式碼渲染的火柴人影片：agent 寫 film.json 與 scenes.js，本機 Kokoro 旁白與合成音樂，HyperFrames 逐格渲染成 MP4；不用任何影片生成模型或 API。 |
| [claude-animated-shorts（mromidev）](https://github.com/mromidev/claude-animated-shorts) | skill | 2 | 有條件（MIT） | 2026-11-01 | 讀原始碼 | 一個 Claude skill（cartoon-3d-short）：用 three.js 與 Remotion 做 55～70 秒直式 2D 角色加 3D 世界的動畫短片；流程為題材與事實、腳本、旁白、story.ts 鏡頭表、靜態影格、渲染、QA。 |
| [FFmpeg](https://github.com/FFmpeg/FFmpeg) | CLI | 2 | 有條件（LGPL-2.1-or-later／GPL-2.0-or-later（依編譯選項；GitHub 回報 NOASSERTION）） | 2026-11-28 | 只有搜尋摘要 | 音訊與影片的轉碼、剪輯、擷取影格、混音、字幕燒錄與串流的標準工具。 |
| [HyperFrames（HeyGen）](https://github.com/heygen-com/hyperframes) | 函式庫 | 2 | 可使用（Apache-2.0） | 2026-11-28 | 讀文件 | 把 HTML＋GSAP 暫停時間軸在 headless Chrome 逐格 seek 渲染成影片的框架（Stickman Kino 的渲染底層）。 |
| [Manim（Community Edition）](https://github.com/ManimCommunity/manim) | 函式庫 | 2 | 可使用（MIT） | 2026-11-27 | 只有搜尋摘要 | 3Blue1Brown 風格的數學與演算法動畫，Python 場景類別，輸出 MP4／GIF。 |
| [autoclip（zhouxiaoka）](https://github.com/zhouxiaoka/autoclip) | 應用 | 3 | 可使用（MIT） | — | 讀文件 | AutoClip 是一個開源、本機優先（local-first）的 AI 視訊剪輯桌面工具，可將播客、訪談、遊戲直播等長視頻自動剪成短視頻，並生成字幕、封面與標題，同時內建 MCP 供 AI agents 使用。 |
| [ComfyUI（Comfy-Org）](https://github.com/Comfy-Org/ComfyUI) | 應用 | 3 | 有條件（GPL-3.0） | — | 讀文件 | ComfyUI 是一個以 graph/nodes 介面運作的模組化 diffusion model GUI、API 與 backend，用於本地端與雲端的圖像、影片、3D、音訊等 AI 內容生成。 |
| [CutVoke（frankShan001）](https://github.com/frankShan001/CutVoke) | 應用 | 3 | 可使用（MIT） | — | 讀文件 | 開源、本地優先（local-first）的 AI 影片剪輯器，內建 MCP server，讓 Claude Code、Codex、Cursor 等 AI agent 與使用者共同編輯同一條多軌 timeline，並以 FFmpeg 匯出成片。 |
| [Hallo3（Fudan Generative Vision）](https://github.com/fudan-generative-vision/hallo3) | 專案 | 3 | 有條件（MIT（程式與 Hugging Face 上的權重）） | — | 讀文件 | 用一張照片和一段聲音產生人像說話影片的模型（以 CogVideoX-5B 影像轉影片模型微調）；程式與權重都是 MIT。取代沒有授權的 LongCat-Video-Avatar。 |
| [LongCat-Video（meituan-longcat）](https://github.com/meituan-longcat/LongCat-Video) | 專案 | 3 | 可使用（MIT） | — | 讀文件 | LongCat-Video 是一個開源的影片生成基礎模型（13.6B 參數），支援 Text-to-Video、Image-to-Video 與 Video-Continuation 任務，並能生成長影片。 |
| [MoneyPrinterTurbo（harry0703）](https://github.com/harry0703/MoneyPrinterTurbo) | 專案 | 3 | 可使用（MIT） | — | 讀文件 | MoneyPrinterTurbo 是一個 Python 開源工具，利用 AI 大模型和自動化工作流，根據主題或關鍵詞一鍵生成高清短視頻。 |
| [Motion Canvas](https://github.com/motion-canvas/motion-canvas) | 函式庫 | 3 | 可使用（MIT） | 2026-07-02 | 只有搜尋摘要 | 用 TypeScript generator 函式寫向量動畫並在編輯器預覽、匯出影片的工具，偏講解類動畫。 |
| [Revideo](https://github.com/midrender/revideo) | 函式庫 | 3 | 可使用（MIT） | 2026-07-15 | 只有搜尋摘要 | Motion Canvas 的分支，提供可程式化的影片渲染 API（renderVideo）與 Player，面向應用程式內產生影片。 |
| [video-agent-skills（Melvynx）](https://github.com/Melvynx/video-agent-skills) | skill 集 | 3 | 可使用（MIT） | — | 讀文件 | 一組免費的 Claude Code skills，用來撰寫腳本、剪輯、翻譯並發布短影音（YouTube Shorts、TikTok、Instagram Reels）與完整 YouTube 影片。 |
| [ViMax（HKUDS）](https://github.com/HKUDS/ViMax) | 專案 | 3 | 可使用（MIT） | — | 讀文件 | ViMax 是一個 agentic 影片生成框架，可整合 Script、storyboard、image generation、video generation 與 final assembly，從一句概念自動產出完整影片。 |
| [Kdenlive](https://github.com/KDE/kdenlive) | 應用 | 4 | 有條件（GPL-3.0） | — | 只有搜尋摘要 | KDE 的本機非線性影片剪輯軟體，專案檔以 MLT XML 儲存，可程式化產生或批次處理；GPL-3.0。 |
| [LongCat-Video-Avatar（MeiGen-AI）](https://github.com/MeiGen-AI/LongCat-Video-Avatar) | 專案 | 4 | 不建議（none） | — | 讀文件 | LongCat-Video-Avatar 是一個統一的音訊驅動角色動畫影片生成模型，支援 Audio-Text-to-Video、Audio-Text-Image-to-Video 與 Video Continuation 等任務。 |
<!-- /ecosystem -->
