# agf make

[回 8 個命令的總覽](../cli.md)

做教學頁、圖、文章、影片，做完檢查。

```console
python scripts/agf.py make text compare new.md --finished chapters/
python scripts/agf.py make text tone new.md --like approved.md
python scripts/agf.py make natural text new.md
python scripts/agf.py make natural voice narration.wav --script script.txt --heard heard.json
python scripts/agf.py make natural motion moves.json
python scripts/agf.py make natural page cover.html
python scripts/agf.py make page example lessons
python scripts/agf.py make page check chapter.md --pdf B=spec.pdf --conditions
python scripts/agf.py make page chapter.md --out chapter.html
python scripts/agf.py make page review chapter.md --source B=spec.pdf --sources-may-be-sent
python scripts/agf.py make diagram examples/diagrams/files-transaction.json --format mermaid
```

<!-- agf commands: start (written by `python -m agf.commands`; do not edit) -->

## 命令和選項

### `agf make page`

把一個資料夾的 Markdown 和圖做成教學網頁（VitePress、D2）

`agf make page FOLDER`

| 選項 | 說明 |
|---|---|
| `FOLDER` | 放教學頁的資料夾（agf make page example 做出來的那種） |
| `--out OUT` | 做好的網站放哪裡（預設：那個資料夾的 .vitepress/dist） |
| `--base /PATH/` | 網站在伺服器上的路徑，例如 GitHub Pages 的 /project/；寫 ./ 就可以不開伺服器、直接從資料夾打開 |

### `agf make page check`

拿 PDF 核對頁面上的每一個出處

`agf make page check INPUT`

| 選項 | 說明 |
|---|---|
| `INPUT` | 一頁，或放全部頁面的資料夾 |
| `--pdf NAME=FILE` | 某個出處的 PDF；可以重複 |
| `--conditions` | 也印出每個出處前後有條件限制的句子 |

### `agf make page review`

請 Codex 拿來源逐句核對教學頁

`agf make page review PAGE ... --source NAME=FILE`

| 選項 | 說明 |
|---|---|
| `PAGE` | 教學頁的文字檔 |
| `--source NAME=FILE` | 教學頁根據的文件：PDF、HTML、文字或程式碼（可以重複） |
| `--sources-may-be-sent` | 你知道這些文件的全文可能會送給 Codex（OpenAI） |
| `--focus FOCUS` | 先看什麼、什麼已經定案、什麼不用看 |
| `--model MODEL` | Codex CLI 的哪個模型（預設：帳號的預設） |
| `--effort {low,medium,high}` | 模型思考的力度：low、medium、high |
| `--timeout TIMEOUT` | 整個審查的時間上限，秒（預設 1500） |
| `--out OUT` | 比對過的句子也寫進這個檔，格式是 JSON |
| `--dry-run` | 檢查全部、顯示要送的指示；不送出 |

### `agf make page site`

找整個網站斷掉的連結（lychee）

`agf make page site BASE`

| 選項 | 說明 |
|---|---|
| `BASE` | 網址，例如 https://name.github.io，或產生出來的資料夾 |
| `--public ADDRESS` | 配合資料夾：用這個網址開頭的連結算是網站自己的 |
| `--outside` | 連到別的網站的連結也打開看 |
| `--show SHOW` | 每一種最多顯示幾個（預設 40） |

### `agf make page example`

寫出一份可以照著改的範例

`agf make page example FOLDER`

| 選項 | 說明 |
|---|---|
| `FOLDER` | 新的資料夾 |

### `agf make page steps`

寫出一個按「下一步」看的網頁，內容是程式真的跑過的紀錄

`agf make page steps FOLDER`

| 選項 | 說明 |
|---|---|
| `FOLDER` | 新的資料夾 |

### `agf make diagram`

從簡單的描述產生 Mermaid 或 draw.io 圖

`agf make diagram INPUT --format {mermaid,drawio}`

| 選項 | 說明 |
|---|---|
| `INPUT` | 描述方塊和連線的 JSON |
| `--format {mermaid,drawio}` | 圖的格式 |
| `--output OUTPUT` | 把結果寫進這個檔 |

### `agf make text compare`

新的一段和寫好的部分有沒有前後不一

`agf make text compare NEW --finished FILE_OR_FOLDER`

| 選項 | 說明 |
|---|---|
| `NEW` | 新寫的那一段 |
| `--finished FILE_OR_FOLDER` | 已經寫好的部分（可以重複） |
| `--name NAME` | 只看這些名稱，用逗號分開 |
| `--common COMMON` | 寫好的部分裡，出現在超過這麼多句的名稱不看 |
| `--sentences SENTENCES` | 每個名稱顯示幾句 |
| `--limit LIMIT` | 最多顯示幾筆 |
| `--skip SKIP` | 不看哪些名稱 |

### `agf make text tone`

和使用者認可的文字比，哪裡像 AI 寫的

`agf make text tone TEXTS ... --like APPROVED_TEXT`

| 選項 | 說明 |
|---|---|
| `TEXTS` | 要比較的文章 |
| `--like APPROVED_TEXT` | 使用者認可的一篇 |
| `--margin MARGIN` | 每一千字多幾個就算走樣 |

### `agf make natural text`

中文裡像 AI 寫的句子

`agf make natural text FILES ...`

| 選項 | 說明 |
|---|---|
| `FILES` | 文章 |
| `--limit LIMIT` | 顯示幾個句子 |

### `agf make natural motion`

動畫的節奏

`agf make natural motion FILE`

| 選項 | 說明 |
|---|---|
| `FILE` | 檔案 |

### `agf make natural voice`

旁白念錯的字、停頓、速度

`agf make natural voice FILE`

| 選項 | 說明 |
|---|---|
| `FILE` | 檔案 |
| `--script SCRIPT` | 應該唸的稿子，用來算速度 |
| `--heard HEARD` | 語音辨識聽到的內容，來自 templates/voice/listen.py；唸錯字時退出碼是 1 |
| `--limit LIMIT` | 顯示幾個停頓 |

### `agf make natural page`

網頁有哪些 AI 常見的樣子

`agf make natural page FILE`

| 選項 | 說明 |
|---|---|
| `FILE` | 檔案 |

### `agf make film`

寫下影片計畫，列出還要決定的事

`agf make film FOLDER`

| 選項 | 說明 |
|---|---|
| `FOLDER` | 影片的資料夾 |
| `--title TITLE` | 影片的名稱 |

### `agf make film check`

對照計畫檢查做好的影片

`agf make film check FOLDER`

| 選項 | 說明 |
|---|---|
| `FOLDER` | 影片的資料夾 |
| `--image IMAGE` | 沒有裝 ffmpeg 時用的容器映像檔；不連網，也不會自己下載 |
| `--open-sources` | 打開每個事實的出處（會連網），找那一句引文 |

<!-- agf commands: end -->

## 細節和踩過的坑

### 影片：先問清楚，做完再檢查

```console
python scripts/agf.py make film my-film --title 讓路
python scripts/agf.py make film check my-film
python scripts/agf.py make film check my-film --image 有ffmpeg的映像
```

`agf make film` 寫一份 `film.json`，列出要問使用者的九題（看完會知道什麼、給誰看、放在哪裡、多長、比例、樣子、誰講話、字幕、不做什麼）。再執行一次，只列還沒回答的。畫圖、錄音、剪接用別的開源工具，做的順序在[創作指引](../packs/creative.md)。

`film.json` 裡的 `beats` 是故事：至少三段，每段寫誰做了什麼、因此有什麼不一樣、畫面裡什麼東西自己在動。

`agf make film check` 拿成品和 `film.json` 比，不改任何檔案：

| 看什麼 | 擋下（退出碼 1） | 只提醒 |
|---|---|---|
| 計畫 | 還有題目沒回答；`beats` 少於三段，或有一段沒寫因此有什麼不一樣 | 整段只有鏡頭在動 |
| 影片檔 | 長度或比例和計畫不同；手機放不出來的格式；說明欄裡有本機路徑或電子郵件 | 音量離網路影片的習慣太遠、太大聲；中間有黑畫面、不動的畫面、沒聲音的地方；要整個下載完才能放 |
| 字幕（.srt） | 時間重疊；超過片長；播放器讀不懂的段落 | 讀不完、一行太長、混進簡體字 |
| 事實 | 沒有出處 | 字幕說到的數字，計畫裡沒有；標成編的，卻像真的數字 |
| 素材 | 沒有授權或出處；不准營利或修改；CC BY 沒有寫出作者；`materials/` 裡有沒登記的檔 | 相同方式分享；不認得的授權 |
| 真人 | 在世的人沒有本人同意 | |

畫圖之前就可以先查一次：影片檔還沒有，計畫、字幕和素材照樣檢查。影片檔用 ffmpeg 量。沒有安裝時，用 `--image` 指定容器映像：不連網、只能讀、不會下載。兩個都沒有，其他項目照查，退出碼 3。它看不出好不好看，也不知道出處寫的是不是真的；結果的 `not_checked` 會列出來。

### 教學頁、圖和文字

`agf make text compare` 找新稿子用到的技術名稱（欄位、狀態、命令），把寫完的部分怎麼說同一個名稱並排列出，少見的在前面；`--name` 指定名稱，`--common` 調整「太常見就不列」的門檻。它不判斷有沒有矛盾，要人或模型讀。`agf make text tone` 數十二種常見的 AI 中文習慣（段首粗體、自問自答的小標、空泛的形容等）每千字出現幾次，和使用者核准的文字比，多出兩倍以上又多出 `--margin` 次就列出來（`DRIFTED`，退出碼 1）；粗體佔全文的比例也比（Markdown 和 HTML 的標記，不含標題；樣式表設定的粗體看不出來）。它量不出文字好不好；種類參考 [speak-human-tw](https://github.com/Raymondhou0917/speak-human-tw) 與 [stop-slop](https://github.com/hardikpandya/stop-slop)（都是 MIT），規則是自己寫的。

`natural` 指出一份作品裡像 AI 做的地方，不給分數：2026-12-22 的盲測裡，分數和使用者的感覺對不上，照分數改寫也沒有比較自然。`agf make natural text` 列出三種習慣在哪幾句（「不是…而是…」、三項以上並列、用引號強調；真人和模型的作品相比，模型在這三種明顯較多），和兩種錯（回 `WARN`）：夾在中文字中間的半形標點、一句話裡有兩個冒號。`agf make natural motion` 讀 Lottie 檔或動作清單（JSON：`element`、`property`、`start`、`duration`、`easing`），列出用最多次的長度和間隔、哪些動作同時開始。`agf make natural voice` 讀 16-bit WAV，列出每個停頓和說話的速度；給 `--heard`（`templates/voice/listen.py` 聽寫的結果）就核對有沒有念錯字，聽起來不同就回 `MISREAD`，退出碼 1，因為那是錯誤，不是風格；聽寫自己也會聽錯，所以要去聽那幾個地方。數字聽寫出來都是「2024」，分不出念的是年份還是數量，所以另外列在 `listen_yourself`，要自己聽。`agf make natural page` 用 [Impeccable](https://github.com/pbakaus/impeccable)（Apache-2.0，容器、斷網）找常見的 AI 網頁樣子，沒有那個映像回 3。習慣只提醒，不擋；**它不能證明是誰做的**，真人也會這樣寫。

`agf make page 資料夾` 把一個資料夾的 Markdown 和圖做成網站：網頁由 [VitePress](https://vitepress.dev/) 產生，圖由 [D2](https://d2lang.com/) 畫，亮色、暗色和手機寬度都有，不從別的網站載入東西。第一次用時下載兩個工具（固定版本，和清單上的雜湊一樣才留下）；電腦上沒有夠新的 Node.js 也會下載一份，只給 AGF 用。`--base /專案名/` 給 GitHub Pages，`--base ./` 讓網頁不用伺服器就能打開。`--out` 指到放著別的東西的資料夾會停下來，因為 VitePress 會先清空它。它會執行那個資料夾自己的設定檔，只用在信得過的資料夾。

`agf make page check` 拿 PDF 核對每一個出處：章節、頁碼、圖或表的標題，和 `<!-- -->` 裡的那段原文。看不懂的出處會列出來。有不對的是 `PROBLEMS`，有出處沒有給 PDF 是 `INCOMPLETE`（退出碼都是 1）；沒有讀出 PDF 的內容，不會說通過。它看不出圖或文字的意思對不對。`agf make page example` 寫出一個可以照著改的小網站。格式見 [teaching-page.md](../teaching-page.md)。

`agf make page steps` 寫出一個按「下一步」看的網頁：小程式真的跑一次，每一步存成 `steps.json`，網頁照著播。`python record.py --check` 看存著的和重跑的一樣不一樣，`node walk.mjs .` 用三種寬度走過每一步（要 Node.js 22 以上，和 Chrome 或 Chromium；沒有瀏覽器時會說還沒檢查，不算通過）。做法見 [step-page.md](../step-page.md)。

`agf make page site` 用 [lychee](https://lychee.cli.rs/) 找斷掉的連結和不見的錨點，另外列出沒有別頁連到的頁。給組好的資料夾或網址都可以；給網址時照 `sitemap.xml` 讀每一頁，網站沒有這個檔就只讀開頭那一頁，並回 `INCOMPLETE`。別的網站的連結平常不看，加 `--outside` 才會。

`agf make page review` 請另一家的模型（Codex CLI）拿來源核對教學頁，可以一次給好幾頁、好幾份來源（`--source 代號=檔案`，PDF、HTML、純文字或程式碼）。它在暫存資料夾裡只放這幾個檔，對方只能讀、不能連網路，並且每比對一句就要附頁碼和原文；程式再把每段原文找一次：在那一頁（`on-the-page`；沒有頁碼的來源另外列出行號 `line`）、在別頁（`on-another-page`）、找不到（`not-found`，放進 `not_counted`，不算數）。`to_decide` 是對方認為有問題的，`pages_without_a_statement` 是沒有人看過的頁。超過三分之一的原文找不到時，`next_steps` 會請你一次少送幾頁再問；`--focus` 不要規定「每段至少幾句」，那樣會換來編造的原文。沒有任何一句對得上、沒有一個命令印出來源的文字、或沒跑完，都回 `NOT_A_REVIEW`（退出碼 1）。**來源的全文會送出去**，很多規格和論文不允許，所以沒加 `--sources-may-be-sent` 就只回 `BLOCKED`（5），不會送；`--dry-run` 只顯示要送的提示。頁面裡有像金鑰或個人資料的內容、或專案不是 `personal` 模式時也不送；來源被擋下時，`blocked` 會說是檔名還是內容，內容列出行號（`lines`），不印出那一行寫了什麼。`--focus "先看哪裡、哪些已經談定"` 會附在提示後面。它核對的是「原文有沒有這句話」，頁面對不對還是要你讀。

`agf make diagram` 將 flowchart／sequence／state 的 JSON 模型轉成圖源；`--format mermaid` 預設採 `look: neo`。模型需有 1–15 個節點、每個標籤 1–12 個顯示字元（不計 `<br/>` 換行），超過就拆圖或明確映射短別名，不自動截斷。流程圖節點可加 `"shape": "decision"` 畫菱形，所有出線都需非空條件標籤；draw.io 也保留菱形。其他圖型直接改[圖解樣板](../../templates/diagrams/README.md)，不另外包 JSON 語法。轉成圖片用 mermaid-cli：`mmdc -i 圖.mmd -o 圖.svg`；成功的輸出仍要看過意思和版面。[圖解範例](../../examples/diagrams/README.md)列出它看了什麼。
