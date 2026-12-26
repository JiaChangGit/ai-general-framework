# 做教學頁

教材要給人反覆看、有圖、有出處時用這個做法。回答一個問題，或只畫一張流程圖（用 Mermaid 樣板），就不用。專案已經有自己的網站產生器時，用它自己的。

網頁由 [VitePress](https://vitepress.dev/) 產生（把一個資料夾的 Markdown 變成網站的工具），圖由 [D2](https://d2lang.com/) 畫（用文字寫方塊和箭頭，它自己排位置）。AGF 做兩件事：把兩個工具準備好、照固定版本執行，和**拿 PDF 核對每一個出處**。第一次用時會下載，共約 190 MB（電腦上沒有夠新的 Node.js 時再多一份 Node.js），放在 `~/.local/share/agf/tools` 和那個資料夾的 `node_modules`。

## 順序

1. 先看使用者認可過的教材長什麼樣子，再決定這一次的字、顏色和版面。範例的樣子只是起點，不要原封不動交出去。要改寫舊的說明時，看著來源重新寫，不要改舊的句子：有一次六句舊說明本來就是錯的。
2. `agf make page example 資料夾` 寫出一個小網站：一章、一張圖、一個出處。照著改。
3. 寫完跑 `agf make page check 資料夾 --pdf "規格名稱=規格.pdf" --conditions`，改到沒有問題。再逐條看列出的條件句：自己漏掉的條件，會不會讓讀者得到錯的結論？
4. `agf make page 資料夾` 做成網站，放在 `資料夾/.vitepress/dist`。有斷掉的連結，VitePress 會停下來說是哪一頁。
5. 在電腦和手機寬度各看一次，亮色和暗色各看一次。D2 只負責排位置，不知道圖畫得對不對。
6. `agf make page site 資料夾/.vitepress/dist` 找斷掉的連結和不見的錨點。
7. 要公開的教材，請另一家的模型對照來源審一次：先確認來源可以給那個服務看，再用 `agf make page review 章.md 章.d2 --source S=規格.pdf --sources-may-be-sent`。它要對方每一句都附頁碼與原文，由程式回頭對，對不上的不算；只說「沒有問題」的回 `NOT_A_REVIEW`，就是沒有審到。`to_decide` 裡的每一項，先看頁面前後文和原文的下一句，再決定改不改。沒有 Codex CLI 時，把 `templates/pages/review-prompt.md` 的大寫字填好，送給別的模型，回來的 JSON 用 `agf read cite 規格.pdf --list 回覆.json` 核對。

這是普通的 VitePress 專案，沒有 AGF 也能用 `npm ci` 和 `npm run build` 做出來，寫法看它自己的說明就好。邊寫邊看用 `npm run dev`。

## 資料夾裡有什麼

| 檔案 | 是什麼 |
|---|---|
| `01-….md`、`02-….md` | 一章一個檔。側邊的目錄照檔名排，名字用第一個標題 |
| `名字.d2` | 一張圖。做網頁時會在旁邊產生 `名字.svg`，頁面用一般放圖片的寫法放進去，括號前面寫這張圖說了什麼 |
| `_look.d2` | 每張圖共用的顏色和字的大小。檔名用 `_` 開頭的不會自己變成圖 |
| `sources.json` | 出處的名稱、PDF 放哪裡、印的頁碼和檔案的頁碼差幾頁 |
| `.vitepress/config.mts`、`theme/style.css` | 網站名稱、目錄，和字、顏色 |

一章通常這樣排：一個情境和編號的主圖、每一節講一件事並附出處、容易搞混的地方、檢查自己。

## 出處怎麼寫

出處寫在 `::: details 想看原文` 裡，每一個一行：

```md
::: details 想看原文
- 範例規格 1.0 §2.1 表 4 第 3-4 頁：什麼時候可以交下一件 <!-- the sender shall wait until space is available -->
:::
```

- 開頭是 `sources.json` 裡的名稱，接著是章節、圖或表、頁碼（`第 3 頁`、`p. 3` 都可以），冒號後面寫要看什麼。章節和圖表可以省略，頁碼不行。
- `<!-- -->` 裡是那一頁的一段原文，只用來核對，不會出現在做好的網頁裡。至少 20 個字元，中文至少 10 個字，而且別頁沒有同一段。
- 看不懂的出處會被列出來，不會默默略過。沒有給 PDF 的出處列在 `not_compared`，狀態是 `INCOMPLETE`，不算通過。

`sources.json` 的 `offset` 是檔案的頁碼比印的頁碼多幾頁：

```json
{ "範例規格 1.0": { "file": "example-spec.pdf", "offset": 0 } }
```

PDF 不要放進公開的 Git；`file` 可以不寫，核對時用 `--pdf` 指定。

## 圖

```text
...@_look
direction: right
sender: "1 寄件人\n手上有包裹"
counter: "2 櫃台\n看架子有沒有空位" { class: main }
sender -> counter: 交出包裹
counter -> sender: 有空位了 { class: back }
```

- `class: main` 是這張圖的主角，`class: back` 是回頭的虛線。一張圖用同一種箭頭代表同一件事。
- 方塊要排成格子（暫存器的欄位、記憶體的位址範圍），用 D2 的 `grid-rows`、`grid-columns` 和 `width`。
- 訊息來回的先後，用 `shape: sequence_diagram`。
- 圖寬到手機放不下時會往旁邊滑，不會把字縮小。

## 放到網路上，或直接打開

- GitHub Pages 的專案網站在 `/專案名/` 底下：`agf make page 資料夾 --base /專案名/`，檢查連結時加 `--public https://帳號.github.io/專案名`。
- 要不開伺服器、直接用瀏覽器打開檔案：`--base ./`。只適用於所有章節放在同一層；手機版的目錄按鈕在這種情況下不能用。

## 要小心的

- Markdown 裡的 `{{ }}` 和 `<T>` 會被當成網頁程式。寫在 `` ` `` 或程式碼區塊裡，或前面加反斜線。
- 做網頁會執行那個資料夾自己的設定檔。別人給的資料夾，先看過 `.vitepress/` 再執行。
- 用的是 VitePress 2 的測試版 `2.0.0-alpha.21`：正式版 1.6.4 用的舊套件有已知漏洞，而且不會再修。版本都固定在 `package-lock.json`，`agf check alerts` 會查有沒有新的消息。
