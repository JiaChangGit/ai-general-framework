# agf read

[回 8 個命令的總覽](../cli.md)

讀規格和大檔案的一小段，核對引用。

```console
python scripts/agf.py read search timeout --root . --glob '*.py' --max-results 12 --max-chars 6000
python scripts/agf.py read lines agf/execution.py --start 1 --end 60 --max-chars 6000
python scripts/agf.py read text examples/research/mini-spec.md --query capacity
python scripts/agf.py read cite spec.pdf --page 375 --quote "in units of 100 milliseconds" --printed 349 --figure 338
python scripts/agf.py read cite spec.pdf --page 368-371 --figure 338 --field CTRATT,MDTS
python scripts/agf.py read cite spec.pdf --list citations.json
python scripts/agf.py read outline spec.pdf --find sanitize
python scripts/agf.py read outline spec.pdf --section 8.1.27.4
python scripts/agf.py read table spec.pdf --figure 338 --field SES,PI
```

<!-- agf commands: start (written by `python -m agf.commands`; do not edit) -->

## 命令和選項

### `agf read info`

文件的格式、大小、雜湊，不印內容

`agf read info INPUT`

| 選項 | 說明 |
|---|---|
| `INPUT` | 檔案 |

### `agf read text`

讀指定的頁或行，或找字出現的地方

`agf read text INPUT`

| 選項 | 說明 |
|---|---|
| `INPUT` | 檔案 |
| `--query QUERY` | 要找的字，不分大小寫；在 PDF 裡斷行也找得到 |
| `--regex` | 要找的是正規表示式 |
| `--pages PAGES` | PDF 的頁，第一頁是 1：686-689 或 2,4-6；搜尋也只看這幾頁 |
| `--start-line START_LINE` | 從第幾行開始，第一行是 1 |
| `--end-line END_LINE` | 到第幾行 |
| `--context CONTEXT` | 每個地方前後各顯示幾行 |
| `--limit LIMIT` | 最多顯示幾筆 |
| `--max-chars MAX_CHARS` | 最多顯示幾個字 |

### `agf read outline`

PDF 的章節目錄，或某一節的文字

`agf read outline INPUT`

| 選項 | 說明 |
|---|---|
| `INPUT` | 檔案 |
| `--level LEVEL` | 標題顯示到第幾層 |
| `--find FIND` | 顯示符合這個寫法的標題，不管第幾層 |
| `--section START` | 印出標題用這個開頭的那一節，例如 8.1.27.4 |
| `--start START` | 配合 --section：跳過前面這麼多字 |
| `--max-chars MAX_CHARS` | 最多顯示幾個字 |
| `--limit LIMIT` | 最多顯示幾筆 |

### `agf read table`

PDF 表格的列，欄位和 bit 不會對錯

`agf read table INPUT`

| 選項 | 說明 |
|---|---|
| `INPUT` | 檔案 |
| `--pages PAGES` | 檔案的第幾頁，第一頁是 1，或一段，例如 208-209 |
| `--figure FIGURE` | 有這個圖表標題的每一頁，加上表格接下去的頁：217，或 "Table 7-4" |
| `--field FIELD` | 只看定義這些欄位的列，例如 SES,PI 或 "Memory Space Enable" |
| `--width WIDTH` | 一列最多顯示幾個字 |

### `agf read cite`

核對一句引文和它的頁碼、圖號

`agf read cite INPUT`

| 選項 | 說明 |
|---|---|
| `INPUT` | 檔案 |
| `--page PAGE` | 檔案的第幾頁，第一頁是 1，或一段，例如 147-149 |
| `--section SECTION` | 章節編號，例如 7.5.1.2.1：和書籤比對，不寫 --page 也可以 |
| `--quote QUOTE` | 逐字抄下來的句子；... 代表省略 |
| `--printed PRINTED` | 那一頁印著的頁碼 |
| `--figure FIGURE` | 圖號，或 "Table 3" |
| `--field NAMES` | 引用的那幾頁一定要有的欄位名稱，用逗號分開；會說哪一頁定義它 |
| `--list FILE` | 一份 JSON 清單：{page, section, quote, printed, figure, fields, document}；只印有問題的 |
| `--conditions` | 也印出引文前後有條件的句子（if、unless、only、permitted…），和你寫的比對 |

### `agf read quotes`

查別的模型給的引文是不是真的在檔案裡

`agf read quotes ANSWER.json ...`

| 選項 | 說明 |
|---|---|
| `ANSWER.json` | 發現的清單，每一筆有檔案（或章）和一句或好幾句引文 |
| `--root ROOT` | 檔名從哪個資料夾算起 |

### `agf read names`

同一個縮寫有幾種全名，這一頁用哪個

`agf read names SOURCE ...`

| 選項 | 說明 |
|---|---|
| `SOURCE` | 從哪些文件學名稱：PDF、HTML 或文字 |
| `--page FILE` | 也顯示這一頁用的是哪個全名（可以重複） |

### `agf read diff`

兩版文件差在哪裡

`agf read diff BEFORE AFTER`

| 選項 | 說明 |
|---|---|
| `BEFORE` | 舊的那一版 |
| `AFTER` | 新的那一版 |
| `--limit LIMIT` | 最多顯示幾筆 |
| `--max-chars MAX_CHARS` | 最多顯示幾個字 |

### `agf read lines`

讀檔案的某幾行

`agf read lines PATH`

| 選項 | 說明 |
|---|---|
| `PATH` | 檔案或資料夾 |
| `--start START` | 從第幾行開始，第一行是 1 |
| `--end END` | 到第幾行 |
| `--max-chars MAX_CHARS` | 最多顯示幾個字 |
| `--max-lines MAX_LINES` | 最多顯示幾行 |
| `--encoding ENCODING` | 檔案的編碼（預設 UTF-8） |

### `agf read search`

在程式碼裡找字，結果有上限

`agf read search PATTERN`

| 選項 | 說明 |
|---|---|
| `PATTERN` | 要找的字或正規表示式 |
| `--root ROOT` | 在哪個資料夾找 |
| `--glob GLOB` | 只看這種檔名，例如 *.c |
| `--max-results MAX_RESULTS` | 最多顯示幾個地方 |
| `--max-chars MAX_CHARS` | 最多顯示幾個字 |

### `agf read bytes`

二進位檔某個位置的數值

`agf read bytes INPUT OFFSET SIZE`

| 選項 | 說明 |
|---|---|
| `INPUT` | 存好的一般檔案，副檔名不限；只讀 |
| `OFFSET` | 在檔案裡的位置，十進位或 0x 開頭的十六進位 |
| `SIZE` | 1 到 64 個 byte，當成一個無號整數 |
| `--endian {little,big}` | 位元組順序：little 或 big |

### `agf read bits`

二進位檔的某幾個 bit

`agf read bits INPUT OFFSET BIT_OFFSET NUM_BITS`

| 選項 | 說明 |
|---|---|
| `INPUT` | 存好的一般檔案，副檔名不限；只讀 |
| `OFFSET` | 在檔案裡的位置，十進位或 0x 開頭的十六進位 |
| `BIT_OFFSET` | 0 到 7；bit 0 是第一個 byte 的最低位 |
| `NUM_BITS` | 1 到 64，little-endian，從最低位算 |

### `agf read dump`

二進位檔一段的 hex dump

`agf read dump INPUT OFFSET LENGTH`

| 選項 | 說明 |
|---|---|
| `INPUT` | 存好的一般檔案，副檔名不限；只讀 |
| `OFFSET` | 在檔案裡的位置，十進位或 0x 開頭的十六進位 |
| `LENGTH` | 1 到 4096 個 byte；原樣印出，沒有位元組順序 |

<!-- agf commands: end -->

## 細節和踩過的坑

### 來源與檔案

`agf read search` 使用既有 ripgrep，預設匹配文字合計上限為 16,000 字元，可用 `--max-chars` 調整；路徑與 JSON 包裝不計入。`text_truncated` 表示單筆文字不完整，`capture_truncated` 表示底層輸出被截斷；遇到超長行而無法解析任何完整匹配時回傳錯誤，不回報查無結果。`agf read lines` 只讀已儲存的一般檔案，拒絕裝置、pipe 和目錄，並對同一個已開啟的檔案計算 SHA-256。摘錄上限不限制讀取長行時的記憶體或整檔雜湊的 I/O，這不是資源隔離。

`agf read text` 讀文件的一部分：`--pages 686-689`（或 `2,4-6`）讀 PDF 的那幾頁，`--query "timer expires"` 列出每個出現的地方和前後文，`matching_pages` 是有出現的頁，頁面上印的頁碼不同時另外列在 `printed`；加 `--regex` 就把它當成正規表示式。在 PDF 裡，詞被換行切開也找得到，不分大小寫。讀 PDF 用 poppler 的 `pdftotext` 和 `pdfinfo`，沒有才用選用的 pypdf，都沒有就回報 `UNAVAILABLE`。`inspect` 只查頁數與雜湊，不抽文字。網頁用宿主自己的網頁工具：2026-12-15 起框架不再提供 `source fetch`，每個宿主都有自己的，框架的版本也沒有人用（[對照表](../../studies/records/inventory-2026-12-15.md)第 18 項）。

引文至少 20 個字元；中文 10 個字以上也可以，但整份文件只能有這一頁有這段字，公文常常每頁重複同樣的句子。PDF 的文字若是 OCR 讀出來的（檔案寫了 OCR 程式的名稱，或那一頁是一整張圖），結果會有 `text_from_ocr`：先拿那一頁的圖用眼睛對過，再說引文錯。

`agf read cite` 拿引用對照 PDF：引文有沒有逐字出現在那一頁、印刷頁碼對不對、圖或表的標題在不在那一頁，不對時說出實際在哪一頁。`--page` 是檔案的第幾頁（第一頁是 1），和印在頁面上的頁碼常常不同。`--page` 也可以是範圍，例如 `147-149`。`--section 7.5.1` 用 PDF 的書籤核對那幾頁屬於這一節；沒給 `--page` 時，就在這一節的頁裡找（需要選用的 pdfminer.six）。沒有引文的出處，給 `--figure` 或 `--field` 就能查位置；`--field` 的名稱不在那幾頁時，會說出定義在哪一頁，回傳的 `place_only` 是只查了位置的筆數。`--list` 一次檢查一份 JSON 清單，每項有 `page`（或 `pdf_page`）、`quote`，可加 `printed`（或 `printed_page`）、`figure`、`fields`、`document`；只列出有問題的，`document` 指到別的檔的項目跳過、另外計數。狀態是 `MATCH`（退出碼 0）、`MISMATCH`（1）或 `UNAVAILABLE`（3，沒有 `pdftotext` 也沒有 pypdf；不會自動安裝）。空白、斷行、行尾拆字的連字號與引號形狀的差異不算錯；接到下一頁的句子算對；`...` 表示中間略過，前後要照原文的順序、在同一頁。圖表標題認得 `Figure 3:`、`Fig. 3`、`Table A-1`、`圖 3`、`表 2` 這幾類寫法；長表格中間一兩頁沒重複標題，仍算在同一張表裡，但最後一次出現標題之後的接續頁會回報成不在那一頁。870 頁的規格，一次約 5 秒。它不判斷引文支不支持說法；找不到印刷頁碼時不回報；沒有文字層的頁（掃描件）會說要用眼睛核對。加 `--conditions` 會另外列出每段引文前三句到後四句裡帶條件的句子，拿來和自己寫的比有沒有漏掉條件；引文的句子以冒號結尾時（「the following conditions are met:」），後面的清單也會列出來。它只列句子，不判斷有沒有漏。

`agf read outline` 讀 PDF 內建的書籤當章節目錄，`--level` 決定列到第幾層，`--find` 用正規表示式找標題，`--section` 只取那一節的文字（從它的標題切到下一個同層標題，去掉頁首頁尾（只比對前後各 40 頁，所以只在一章裡出現的頁首有時會留著）；標題的編號沒有抽出來也找得到）。頁上印的頁碼和檔案的頁碼不同時，兩個都列，例如 `(p. 195, printed 169)`；寫出處時用印的那個。`agf read table` 照頁面上畫的格線讀表格：每一列的最後一格是內容，前面各格接成路徑，例如 `331:328 > O > O > R > 29`；表格裡的表格帶著外層那一列，`-` 是空格子。`--field` 只列定義了那些欄位的列，縮寫（`SES`）或全名（`"Memory Space Enable"`）都可以；`--figure` 找有那張圖標題的每一頁，表格寫成 `"Table 7-4"`，標題只印一次的長表格會接著讀到表頭不再重複為止，並在 `before` 附上章節標題到圖之間的文字：整張表的適用條件常常只寫在那裡。兩個都要選用的 pdfminer.six（MIT），沒有就回 `UNAVAILABLE`（3），不會自動安裝。沒有書籤回 `NO_OUTLINE`，沒有畫格線的表格或掃描件回 `NO_TABLE`（都是 1），要看原頁。在兩份 NVMe 規格（870 頁與 177 頁）上，S24 留下的 27 個 bit 欄位全部對上自己的編號；整份 870 頁約 45 秒，單一頁不到 1 秒。

為降低大型或重複資料耗盡資源的風險，文字來源限 50 MB、50,000 行，HTML 另限 50,000 個文字單位；PDF 單次選取不超過 50,000 頁、抽取文字總計不超過 2,000 萬字元。超限明確報錯，不把未讀內容當成完整結果；可縮小檔案或 PDF 選頁，已知行號可用 `agf read lines`。不同來源的 `agf read diff` 另限兩側單位合計 10,000 且數量乘積不超過 400 萬，相同的正規化內容可直接比較；超過時先縮小本地比對範圍。輸出 `--limit` 不等於運算時間或記憶體上限。PDF 解析器仍可能在抽取單頁前消耗大量資源，這些限制不是隔離機制。

### 二進位檔

`binary` 只需標準庫，唯讀指定的已儲存檔案，任何副檔名皆可。下列步驟在框架根目錄執行；已配置專案改用 `.agf/managed/agf-cli.md` 所列 CLI 路徑。`offset` 是從檔案開頭算起、以 byte 為單位的位移；整數參數可用十進位或 `0x` 十六進位。

先建立 8 bytes 的教學檔；這段只建立合成資料，若檔案已存在會拒絕覆寫。可以在 PowerShell 或 Linux shell 貼上整段：

```console
python -c "from pathlib import Path
p = Path('.agf/artifacts/bin-demo.bin')
p.parent.mkdir(parents=True, exist_ok=True)
with p.open('xb') as f:
    f.write(bytes.fromhex('34 12 AB 80 01 FF 00 41'))"
```

再讀兩個 bytes、讀跨 byte 欄位，以及查看完整原始排列：

```console
python scripts/agf.py read bytes .agf/artifacts/bin-demo.bin 0x0 2
python scripts/agf.py read bits .agf/artifacts/bin-demo.bin 0x3 7 2
python scripts/agf.py read dump .agf/artifacts/bin-demo.bin 0 8
python scripts/agf.py read bytes .agf/artifacts/bin-demo.bin 0 2 --endian big
```

第一個結果是 `value_hex: "0x1234"`、`value_decimal: "4660"`；第二個從 `80 01` 的第一個 byte 之 bit 7 開始讀 2 bits，得到 `0x3`／`"3"`。最後一個明確改為 big-endian，得到 `0x3412`／`"13330"`。`dump_lines` 每列含位移、至多 16 bytes 的 hex 及可列印 ASCII；控制字元顯示為 `.`，原始資料未被改寫。

| 命令 | 範圍與解讀 |
|---|---|
| `agf read bytes FILE OFFSET SIZE [--endian little\|big]` | 一次將 1–64 bytes 當成無號整數；預設 little-endian |
| `agf read bits FILE OFFSET BIT_OFFSET NUM_BITS` | `BIT_OFFSET` 0–7、`NUM_BITS` 1–64；固定 little-endian／LSB-first，最多跨 9 bytes |
| `agf read dump FILE OFFSET LENGTH` | 1–4096 bytes 的原始 hex／ASCII；不做端序轉換 |

little-endian 表示低位元組在前；LSB-first 表示先從最低位元起算。它們是兩項獨立約定，不能因為檔案是 big-endian，就推定 bit 0 的位置。只提供欄位名、硬體位址或 signed／MSB 編號時，先核對規格及檔案對照，不直接猜參數。更大的檔案可分段讀，不先掃整檔。

成功數值包含 `raw_hex`、`value_hex`、十進位字串 `value_decimal` 及實際 `byte_order`；bits 另列位元順序、起點與寬度。共用資訊含要求／實得 bytes、開檔時大小與 `range_sha256`，後者只對實際片段計算，不是整檔雜湊，也不證明來源沒有並行變更。JSON 的十進位用字串，保留超過一般 JavaScript 整數精度的數值。

負數、零長度、超限或 `offset + 讀取量` 超過有號 64-bit 檔案位置時，讀檔前就拒絕。`bytes/bits` 檔尾不足回傳 ERROR 與非零退出碼，不輸出假數值；`dump` 則回傳已讀列、`PARTIAL`、要求／實得長度，退出碼為 1。上述示範改為 `dump ... 0 16` 就會得到 8／16 bytes 的部分結果；呼叫者必須檢查狀態與退出碼。缺檔、無權讀取及一般操作錯誤為非零；參數解析錯誤使用標準 help／錯誤輸出。

開啟前後都確認一般檔案，POSIX 系統可用時加非阻塞旗標，避免檔案被換成 FIFO（具名管道）後卡住；一般檔案的 symlink 仍可沿用系統讀取行為。虛擬或網路檔案系統也可能呈現一般檔案，類型檢查不證明內容是靜態快照。這不是沙箱，也不保證所有檔案系統的競態或特殊路徑皆被隔離。沒有 Python 時使用已安裝的 `python3` 或 Windows `py -3`，不自動安裝解譯器。端序語意參考 [Python `int.from_bytes`](https://docs.python.org/3/library/stdtypes.html#int.from_bytes)，檔案操作依 [Python `os`](https://docs.python.org/3/library/os.html)。
