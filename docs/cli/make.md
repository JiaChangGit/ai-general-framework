# agf make

[回 8 個命令的總覽](../cli.md)

做教學頁、圖、文章、影片，做完檢查。

```console
python scripts/agf.py make text compare new.md --finished chapters/
python scripts/agf.py make text tone new.md --like approved.md
python scripts/agf.py make natural text new.md --kind explain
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

從一份文字檔做出教學頁

`agf make page INPUT --out OUT`

| 選項 | 說明 |
|---|---|
| `INPUT` | 教學頁的文字檔 |
| `--out OUT` | 把結果寫進這個檔 |
| `--edition EDITION` | 做這個短版（像 `--- en` 這種區塊），不做整頁 |
| `--fragment` | 只輸出內文，給有自己版型的網站用 |
| `--force` | 檔案已經存在時蓋掉它 |
| `--series SERIES` | 系列檔（預設：同一個資料夾的 series.json） |

### `agf make page check`

檢查圖、圖號和每一個出處

`agf make page check INPUT`

| 選項 | 說明 |
|---|---|
| `INPUT` | 教學頁的文字檔 |
| `--pdf NAME=FILE` | 某個出處的 PDF；可以重複 |
| `--conditions` | 也印出每個出處前後有條件限制的句子 |
| `--series SERIES` | 系列檔（預設：同一個資料夾的 series.json） |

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

走過整個網站，找斷掉的連結

`agf make page site BASE`

| 選項 | 說明 |
|---|---|
| `BASE` | 網址，例如 https://name.github.io，或產生出來的資料夾 |
| `--public ADDRESS` | 配合資料夾：用這個網址開頭的連結算是網站自己的 |
| `--most MOST` | 看過這麼多個檔就停（預設 5000） |
| `--show SHOW` | 每一種最多顯示幾個（預設 40） |

### `agf make page example`

寫出一份可以照著改的範例

`agf make page example FOLDER`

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

### `agf make diagram validate`

檢查圖的內容

`agf make diagram validate INPUT --format {mermaid,drawio}`

| 選項 | 說明 |
|---|---|
| `INPUT` | 檔案 |
| `--format {mermaid,drawio}` | 圖的格式 |

### `agf make diagram render`

用裝好的工具把圖轉成圖片

`agf make diagram render INPUT --format {mermaid,drawio} --output OUTPUT`

| 選項 | 說明 |
|---|---|
| `INPUT` | 檔案 |
| `--format {mermaid,drawio}` | 圖的格式 |
| `--output OUTPUT` | 把結果寫進這個檔 |
| `--tool TOOL` | 畫圖的程式，例如 mmdc |
| `--tool-arg TOOL_ARG` | 接在畫圖程式後面的參數；例如 --tool 是 node.exe 時的 JS 檔 |
| `--timeout TIMEOUT` | 幾秒後停掉它 |
| `--execute` | 真的執行；沒寫就只印出命令 |

### `agf make diagram transitions`

從紀錄數出狀態怎麼轉換

`agf make diagram transitions INPUT --state-column STATE_COLUMN`

| 選項 | 說明 |
|---|---|
| `INPUT` | 一列一個狀態的表格 |
| `--state-column STATE_COLUMN` | 哪一欄是狀態 |
| `--group-column GROUP_COLUMN` | 分開的來源或 session 是哪一欄；不同組不會接在一起 |
| `--delimiter {comma,tab,pipe}` | 欄位用什麼分開：comma、tab、pipe |
| `--output OUTPUT` | 把統計和圖的內容寫成 JSON；檔案已存在就拒絕 |

### `agf make diagram trace`

把 GDB 或 ftrace 的紀錄變成圖

`agf make diagram trace INPUT --format {gdb,ftrace}`

| 選項 | 說明 |
|---|---|
| `INPUT` | 存好的紀錄檔 |
| `--format {gdb,ftrace}` | gdb 或 ftrace |
| `--output OUTPUT` | 把結果寫進這個檔 |
| `--limit LIMIT` | 最多顯示幾筆 |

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
| `--kind KIND` | news 新聞、explain 解說、speech 演講、essay 散文或 story 故事（預設 explain） |
| `--limit LIMIT` | 顯示幾個句子 |
| `--reference FILE` | 改和你自己的作品比：agf make natural learn 的 --output |

### `agf make natural motion`

動畫的節奏

`agf make natural motion FILE`

| 選項 | 說明 |
|---|---|
| `FILE` | 檔案 |
| `--kind KIND` | 你自己的 --reference 裡的種類（預設 vector） |
| `--reference FILE` | 改和你自己的作品比：agf make natural learn 的 --output |

### `agf make natural voice`

旁白的停頓、速度、音高

`agf make natural voice FILE`

| 選項 | 說明 |
|---|---|
| `FILE` | 檔案 |
| `--script SCRIPT` | 應該唸的稿子，用來算速度 |
| `--heard HEARD` | 語音辨識聽到的內容，來自 templates/voice/listen.py；唸錯字時退出碼是 1 |
| `--limit LIMIT` | 顯示幾個停頓 |
| `--kind KIND` | 你自己的 --reference 裡的種類（預設 narration） |
| `--reference FILE` | 改和你自己的作品比：agf make natural learn 的 --output |

### `agf make natural page`

網頁有哪些 AI 常見的樣子

`agf make natural page FILE`

| 選項 | 說明 |
|---|---|
| `FILE` | 檔案 |

### `agf make natural vote`

做一份盲選問卷

`agf make natural vote PAIRS --output OUTPUT`

| 選項 | 說明 |
|---|---|
| `PAIRS` | 題目的 JSON 清單，每題有 "id"、"kind"、"people"、"machine"；每一邊放 text、html、audio 或 image，也可以放分數 |
| `--output OUTPUT` | 把結果寫進這個檔 |
| `--seed SEED` | 換一個數字，題目和左右的順序就不同 |
| `--overwrite` | 檔案已經存在時蓋掉它 |

### `agf make natural tally`

統計盲選的結果

`agf make natural tally KEY --answers NAME=CODE`

| 選項 | 說明 |
|---|---|
| `KEY` | agf make natural vote 產生的答案檔 |
| `--answers NAME=CODE` | 第一個投票的人是其他人比較的基準 |

### `agf make natural learn`

用你自己的作品當比較的基準

`agf make natural learn WORKS`

| 選項 | 說明 |
|---|---|
| `WORKS` | 一行一個 JSON：有 "kind"、"by"、"pair"，和 "text"、"moves" 或 "file" |
| `--old KIND` | 人的作品全是舊作的種類：那裡的習慣要在別的種類也出現才算 |
| `--output OUTPUT` | 把結果寫進這個檔 |
| `--overwrite` | 檔案已經存在時蓋掉它 |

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

`natural` 把一份作品和真人做的同類作品比，看它有多少模型的習慣。`agf make natural text FILE --kind news|explain|speech|essay|story` 給 0 到 100 的分數：100 件真人寫的同類文字裡，有幾件的這些習慣比它少。90 以上回 `WARN`，附上是哪些習慣、在哪幾句、哪一段最像；不到 200 個中文字不給分。`agf make natural motion` 讀 Lottie 檔或動作清單（JSON：`element`、`property`、`start`、`duration`、`easing`），看每個動作的長短、間隔有沒有變化。`agf make natural voice` 讀 16-bit WAV，把停頓、一口氣的長短、音高和真人朗讀常見的範圍並排；它不給分數，因為每個人的念法差太多，換一批錄音就分不開。給 `--heard`（`templates/voice/listen.py` 聽寫的結果）就核對有沒有念錯字，聽起來不同就回 `MISREAD`，退出碼 1，因為那是錯誤，不是風格；聽寫自己也會聽錯，所以要去聽那幾個地方。數字聽寫出來都是「2024」，分不出念的是年份還是數量，所以另外列在 `listen_yourself`，要自己聽。`agf make natural page` 用 [Impeccable](https://github.com/pbakaus/impeccable)（Apache-2.0，容器、斷網）找常見的 AI 網頁樣子，沒有那個映像回 3。分數只提醒，不擋；**它量的是習慣，不能證明是誰做的**，真人的作品也會超過 90（`checked.people_at_90`）。

`agf make natural vote PAIRS.json --output vote.html` 做一頁盲測：兩份作品放一起，選哪一份比較像 AI 做的；答案另外存在 `vote.key.json`，頁面裡沒有。`agf make natural tally vote.key.json --answers 我=碼 別家=碼` 算每個人猜對幾題、亂猜猜到這麼多的機率、分數和人的看法合不合；別家的 AI 要和人至少有 12 題都作答、七成五以上相同，才能拿來代替人。`agf make natural learn WORKS.jsonl` 用自己的作品重新量標準（每列有 `kind`、`by`、`pair`，和 `text`、`moves`、`file` 其中一個；真人和模型的作品每一類至少各 10 件），之後用 `--reference FILE` 拿它來比。數字怎麼來、有什麼限制見 [tools.md](../tools.md)。

`agf make page` 把一份文字檔變成單一 HTML 教學頁：情境、編號圖、各節與出處、容易搞混、自我檢查；明暗主題與手機寬度都處理好，不載入外部檔案。`--edition en` 改輸出短版，`--fragment` 只輸出內文，給有自己版型的網站用。`agf make page check` 不開瀏覽器就檢查：字比方塊寬、字疊在一起、線穿過字、方塊互相壓到、圖號不連續、`series.json` 訂的限制（每節粗體數、出處數、不該出現的寫法），給了 `--pdf 代號=檔案` 就逐條核對出處；有問題時狀態是 `PROBLEMS`（退出碼 1）。字寬是估計值；它看不出圖或文字的意思對不對。`agf make page example` 產生一章範例。格式見 [teaching-page.md](../teaching-page.md)。

`agf make page review` 請另一家的模型（Codex CLI）拿來源核對教學頁，可以一次給好幾頁、好幾份來源（`--source 代號=檔案`，PDF、HTML、純文字或程式碼）。它在暫存資料夾裡只放這幾個檔，對方只能讀、不能連網路，並且每比對一句就要附頁碼和原文；程式再把每段原文找一次：在那一頁（`on-the-page`；沒有頁碼的來源另外列出行號 `line`）、在別頁（`on-another-page`）、找不到（`not-found`，放進 `not_counted`，不算數）。`to_decide` 是對方認為有問題的，`pages_without_a_statement` 是沒有人看過的頁。超過三分之一的原文找不到時，`next_steps` 會請你一次少送幾頁再問；`--focus` 不要規定「每段至少幾句」，那樣會換來編造的原文。沒有任何一句對得上、沒有一個命令印出來源的文字、或沒跑完，都回 `NOT_A_REVIEW`（退出碼 1）。**來源的全文會送出去**，很多規格和論文不允許，所以沒加 `--sources-may-be-sent` 就只回 `BLOCKED`（5），不會送；`--dry-run` 只顯示要送的提示。頁面裡有像金鑰或個人資料的內容、或專案不是 `personal` 模式時也不送；來源被擋下時，`blocked` 會說是檔名還是內容，內容列出行號（`lines`），不印出那一行寫了什麼。`--focus "先看哪裡、哪些已經談定"` 會附在提示後面。它核對的是「原文有沒有這句話」，頁面對不對還是要你讀。

`agf make diagram` 將 flowchart／sequence／state 的 JSON 模型轉成圖源；`--format mermaid` 預設採 `look: neo`。模型需有 1–15 個節點、每個標籤 1–12 個顯示字元（不計 `<br/>` 換行），超過就拆圖或明確映射短別名，不自動截斷。流程圖節點可加 `"shape": "decision"` 畫菱形，所有出線都需非空條件標籤；draw.io 也保留菱形。其他圖型直接改[圖解樣板](../../templates/diagrams/README.md)，不另外包 JSON 語法。

`agf make diagram transitions INPUT --state-column NAME [--group-column NAME] [--delimiter comma|tab|pipe] [--output FILE]` 先計算狀態轉移，再由 `agf make diagram FILE --format mermaid` 畫圖。輸入必須是 UTF-8、有唯一表頭的分隔表格，與副檔名無關；自由文字 log 需先明確正規化。上限 20 MB、100,000 筆及 15 個不同狀態，超限報錯；state 需為 1–12 字，不自動去除空白或合併狀態。依各群組的檔案列序，計入相鄰重複狀態；不按時間排序、不推定合法性、因果或末筆狀態的持續時間。輸出含來源 SHA-256、分組、筆數、轉移次數與相容模型；未指定輸出只回傳 JSON，指定輸出不覆寫已有檔案。

`agf make diagram validate` 能辨識上述三類、block／block-beta、timeline、gantt 與前置設定，只檢查宣告及回報 neo 檔頭提示，不解析完整語法、不計算自寫圖的節點或字數。`render ... --execute` 才啟動原生工具，可用 `--tool` 與重複 `--tool-arg` 指定真正的 executable／JS 入口，保留既有輸出。缺 `mmdc` 回報 UNAVAILABLE，不安裝或改用 AI 生成圖片；成功輸出仍須檢查圖意與版面。[圖解範例](../../examples/diagrams/README.md)與[trace 範例](../../examples/trace/README.md)各列觀察範圍。
