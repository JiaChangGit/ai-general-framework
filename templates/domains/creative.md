# 創作：本機工具與要注意的授權

做小說、音樂、影片、圖像這類創作時才讀。這裡只列工具；寫作的方法在[寫作指引](../../docs/writing.md)與 humanize-text skill。2026-12-05 依研究資料庫整理，用之前照[資安流程](../../docs/security-process.md)做檢查。

## 先看三件事

- **在哪裡跑**：優先選完全在本機跑的。標成 hybrid 的工具有雲端選項，會把文字、圖片或聲音送出去，例如 krita-ai-diffusion 的雲端模式。要用雲端選項，先確認那家服務的資料條款。
- **授權**：GPL 類的工具當獨立程式用沒有問題，但它的程式碼不能複製進框架。模型權重、音色、素材常和程式碼的授權不同，例如 MusicGen 與 YuE 的權重只能非商用，要另外看。
- **成品的權利**：用 AI 生成的作品能不能商用、要不要標示，依平台與地區的規定，交付前查清楚。

## 工具

| 類別 | 工具（授權） | 說明 |
|---|---|---|
| 長篇寫作 | novelWriter（GPL-3.0） | 純文字，一個場景一個檔，適合用 git 管理版本 |
| 文獻 | Zotero（AGPL-3.0）、zotero-mcp（MIT） | 引用管理；MCP 連接會讀取你的文獻庫 |
| 樂譜與音樂 | music21（BSD-3-Clause）、LilyPond（GPL-3.0）、ABC notation（MIT） | 用文字寫樂譜、分析樂曲，都在本機跑 |
| 語音 | Kokoro TTS（MIT，權重 Apache-2.0）、Piper（GPL-3.0）、whisper.cpp（MIT） | 文字轉語音、語音轉文字，都在本機跑 |
| 影片 | FFmpeg（LGPL／GPL）、manim（MIT）、Motion Canvas（MIT）、Kdenlive（GPL-3.0） | 剪接、轉檔、用程式做動畫 |
| 圖像 | ComfyUI（GPL-3.0）、krita-ai-diffusion（GPL-3.0） | 本機的圖像生成流程；krita 的雲端選項會把圖片送出去 |

完整清單與授權細節在研究資料庫的[寫作](../../docs/ecosystem/categories/ai-writing.md)、[音樂](../../docs/ecosystem/categories/ai-music.md)、[影片](../../docs/ecosystem/categories/ai-video.md)三類。實際做過一個創作任務之後，再依經驗紀錄決定要不要加 skill。
