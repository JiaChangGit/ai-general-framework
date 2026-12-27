# 讀規格和論文

要從 PDF 規格或論文找答案、寫有出處的說明時讀。交出去之前的核對，見 practices 指引。

| 遇到的問題 | 可選的方法與工具 | 要保留的判斷 |
|---|---|---|
| PDF 抽字、掃描檔 OCR、兩版 PDF 的差異 | `pdftotext`、`ocrmypdf`＋`tesseract`、`diff-pdf`；頁碼與內文要對照原檔 | 抽字會丟版面與表格；OCR 的數字要抽查；視覺差異不代表內容差異。規格裡「表中有表」的 bit 欄位，轉成 Markdown 後可能黏在一起或接到隔壁列（[S24](../../studies/research-2026-11/W-s24-result.md)）；有畫格線的用 `agf read table` 照格線讀，沒有的看原頁；寫好的引用用 `agf read cite` 對照 |

PDF 規格不用整章讀，沿著它自己的結構找：

1. `agf read outline 檔案.pdf --find 關鍵字` 從書籤找章節，`--section 8.1.27.4` 只取那一節；不知道在哪一節時用 `agf read text 檔案.pdf --query "words"`。
2. `agf read table 檔案.pdf --figure 338 --field SES,PI` 照格線讀欄位。整張表的適用條件常常只寫在表格前面的段落，看結果的 `before`。寫錯會出事的數字，再用做法不同的工具讀一次，例如 opendataloader-pdf 加 `--use-struct-tree`（要 Java，PDF 要有結構標籤）；兩邊一致才用，不一致就看原頁。
3. 交出前用 `agf read cite 檔案.pdf --list 清單.json --conditions` 對照引文、頁碼與圖號，並列出每個出處旁邊帶條件的句子。請別的模型對照來源審查時，要求每一項都附頁碼與原文，再逐項核對；沒附或對不上就不算審過。`agf make page review` 一次做完送審和核對；意見是別的模型或子代理給的，就請它回成 JSON（每一項有 `file` 和 `quote`），用 `agf read quotes 答案*.json --root 資料夾` 核對，它也會列出哪幾份還沒有答案，額度恢復後只補那幾份。
4. 規格裡同一個縮寫常有兩個全名，逐句審查看不出頁面用錯了哪一個：`agf read names 規格.pdf --page 頁面.html` 會列出來。
