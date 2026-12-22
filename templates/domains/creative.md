# 創作：本機工具與要注意的授權

做小說、音樂、影片、圖像這類創作時才讀。這裡只列工具；寫作的方法在[寫作指引](../../docs/writing.md)，成品像不像 AI 做的用 `agf natural` 檢查（見[工具指引](../../docs/tools.md)）。2026-12-05 依研究資料庫整理，用之前照[資安流程](../../docs/security-process.md)做檢查。

## 先看三件事

- **在哪裡跑**：優先選完全在本機跑的。標成 hybrid 的工具有雲端選項，會把文字、圖片或聲音送出去，例如 krita-ai-diffusion 的雲端模式。要用雲端選項，先確認那家服務的資料條款。
- **授權**：GPL 類的工具當獨立程式用沒有問題，但它的程式碼不能複製進框架。模型權重、音色、素材常和程式碼的授權不同，例如 MusicGen 的權重只能非商用；YuE2 的權重是 CC BY-NC，另外允許個人創作者拿成品營利。每次都要看當時的條款。
- **成品的權利**：用 AI 生成的作品能不能商用、要不要標示，依平台與地區的規定，交付前查清楚。

## 不要像 AI 做的

先請使用者說哪裡像，再改；工具只負責指出地方。文字、動畫、旁白、網頁各有一個檢查（`agf natural`，見 [tools.md](../../docs/tools.md)），要知道分數和人的感覺合不合，就用 `agf natural vote` 做一頁盲測。平台要求標示 AI 內容時照樣標示：去掉的是讓人看了不舒服的習慣，不是來源。

- **旁白**：一句只講一件事，照講話的順序寫；專有名詞念錯要重做，不能只改字幕。不用陌生人的錄音複製聲音，公共領域的錄音也不行。有旁白的影片先錄旁白，每句存一個檔，念壞一句只重錄那一句；`templates/voice/listen.py` 會給每個字的時間，畫面的動作就接在那個字上。混好音以後，再從成品聽寫一次。
- **動畫**：動作長短不要都一樣，間隔也不要都一樣；真的一起發生的事就一起動。
- **講事實的影片**：不只旁白，圖也在講事實。畫之前先列出這張圖說了哪些數字、原因和先後順序，一項一項回原始資料找；兩份資料不一樣時，用最接近當事人的那一份。
- **素材**：先找人做的（免費、可商用），記下出處和授權；找不到才用生成的。

## 工具

| 類別 | 工具（授權） | 說明 |
|---|---|---|
| 長篇寫作 | novelWriter（GPL-3.0） | 純文字，一個場景一個檔，適合用 git 管理版本 |
| 文獻 | Zotero（AGPL-3.0）、zotero-mcp（MIT） | 引用管理；MCP 連接會讀取你的文獻庫 |
| 現成的音樂 | [incompetech](https://incompetech.com/music/royalty-free/)（Kevin MacLeod，CC BY 4.0，可營利） | 人做的，目錄 `pieces.json` 有樂器、氣氛和日期；出處要寫在影片的說明欄，沒寫會被自動申訴版權 |
| 樂譜與音樂 | music21（BSD-3-Clause）、LilyPond（GPL-3.0）、ABC notation（MIT） | 用文字寫樂譜、分析樂曲，都在本機跑 |
| 把音符彈出來 | FluidSynth（LGPL-2.1）加 FluidR3 GM 音色庫（MIT） | MIDI 檔變成錄音，Debian 有現成套件，裝在容器裡就好。音符要自己寫，彈出來也不是真人演奏，交付時要說 |
| 語音 | VoxCPM2（Apache-2.0，權重相同）、Kokoro TTS（MIT，權重 Apache-2.0）、Piper（GPL-3.0）、whisper.cpp（MIT） | 文字轉語音、語音轉文字，都在本機跑。`templates/voice` 用 VoxCPM2 照一段描述做出聲音，不模仿真人；需要 8 GB 的 NVIDIA 顯示卡 |
| 影片 | FFmpeg（LGPL／GPL）、manim（MIT）、Motion Canvas（MIT）、Kdenlive（GPL-3.0） | 剪接、轉檔、用程式做動畫 |
| 圖像 | ComfyUI（GPL-3.0）、krita-ai-diffusion（GPL-3.0） | 本機的圖像生成流程；krita 的雲端選項會把圖片送出去 |

完整清單與授權細節在研究資料庫的[寫作](../../docs/ecosystem/categories/ai-writing.md)、[音樂](../../docs/ecosystem/categories/ai-music.md)、[影片](../../docs/ecosystem/categories/ai-video.md)三類。實際做過一個創作任務之後，再依經驗紀錄決定要不要加 skill。
