# 第 6 輪：熱門專案怎麼讀規格、論文、做研究報告，以及怎麼個人化（2026-12-19）

要回答的問題：熱門的開源專案怎麼讀表格（是不是要 OCR）、怎麼讀規格和論文、怎麼做研究報告，以及 AGF 可以怎麼個人化。材料是第 6 輪改寫的教學網站。

星數是當天用 GitHub API 查的。專案的做法讀自它們的 README，沒有安裝、沒有執行；作者自己公布的成績不當成證據。

## 讀表格

先前的試驗（[docparse](../ecosystem-2026-11/trials/docparse/RESULTS.md)、[S24](../research-2026-11/W-s24-result.md)）已經知道：NVMe 規格有文字層，不需要 OCR，OCR 反而少掉 12% 的數字；真正的難題是「表中有表」的位元欄位，轉換工具會把編號和欄位接錯。

這次換一個方法：規格的表格都畫了格線，所以直接從 PDF 讀格線的座標，看欄位落在哪一格，再取左邊那一格的位元編號。只用 pdfminer.six（MIT），不用 OCR，也不用模型。

| 方法 | 27 題（S24 的標準答案） |
|---|---|
| pymupdf4llm（S24） | 15 |
| Docling（S24，只有 14 題） | 10/14 |
| **格線座標（這次，第一次執行）** | **27**，4.6 秒 |

整份文件的自我檢查：兩份規格共 2,319 個欄位直接讀到位元或位元組範圍；另外 417 個的左邊一格是 Type、Reset 或必選／選配的欄，要先認出表頭才能取對欄。相鄰範圍不連續的有 418 處，抽看 24 處都是中間有保留列、或換了一張表，沒有看到讀錯的；沒有逐一核對。

PDF 的書籤有完整的章節樹：Base 1,032 個、NVM 197 個，包括抽文字時遺失編號的第四層以下標題。

限制：只試了同一家、用 Word 產生、有畫格線的規格。沒有格線的表格、掃描件和論文的表格不適用。

## 讀規格、讀論文、做研究報告

| 專案 | 星數 | 授權 | 值得借的做法 |
|---|---|---|---|
| [PageIndex](https://github.com/VectifyAI/PageIndex) | 41,395 | MIT | 先從版面取出目錄樹，不切塊、不用向量；模型沿著目錄找，答案附頁碼 |
| [paper-qa](https://github.com/Future-House/paper-qa) | 9,796 | Apache-2.0 | 三步：找論文、收集證據（每段先依問題摘要並評分）、用最好的幾段作答 |
| [STORM](https://github.com/stanford-oval/storm) | 32,067 | MIT | 先從不同角度提問，再寫大綱，最後才寫內容；直接叫模型提問的效果不好 |
| [academic-research-skills](https://github.com/Imbad0202/academic-research-skills) | 61,194 | 非標準授權，先當成只能參考 | 每個引用都有定位；可選的查證步驟會把來源抓回來，判斷說法有沒有被支持；每一階段停下來讓人確認 |
| [scientific-agent-skills](https://github.com/K-Dense-AI/scientific-agent-skills) | 61,013 | MIT | 大量科學類 skill，還沒有細看 |
| [opendataloader-pdf](https://github.com/opendataloader-project/opendataloader-pdf) | 30,575 | Apache-2.0 | 輸出每個元素的座標；本機模式是固定規則，複雜表格才交給模型；會濾掉藏在文件裡的指令 |

研究報告的引用普遍不可靠。[DeepTRACE](https://www.microsoft.com/en-us/research/publication/deeptrace-auditing-deep-research-ai-systems-for-tracking-reliability-across-citations-and-evidence)（ICLR 2026）的摘要說各系統的引用正確率在 40%～80%。這和我們自己的經驗一致：請 Codex 審查時，172 句引文有 45 句不在原文裡。

AGF 現在有的：`agf source cite` 檢查引文、頁碼、圖號在不在。**沒有的**：沿著章節樹找、讀表格、檢查說法有沒有被引文支持、檢查同一份作品前後有沒有矛盾。

## 個人化

| 專案 | 星數 | 授權 | 做法 |
|---|---|---|---|
| [claude-reflect](https://github.com/BayramAnnakov/claude-reflect) | 2,042 | MIT | 使用者糾正時自動記到待辦，使用者按下確認才寫進規則；也能從過去的對話找重複的工作 |
| [agent-os](https://github.com/buildermethods/agent-os) | 5,704 | MIT | 從現有成果整理出標準，再依正在做的事帶入相關的那幾條 |
| [compound-engineering](https://github.com/EveryInc/compound-engineering-plugin) | 26,515 | MIT | 每次做完記下學到的事，下一次計畫時讀它 |

AGF 現在的個人設定（`~/.config/ai-general-framework/profile.json`）只有語言、寫作、提問方式這類通用的偏好。使用者對某一類工作的要求（例如教材每題分幾段、只講觀念）只寫在那個專案的規則檔，或某一個模型自己的記憶裡，換一個專案或換一個模型就讀不到。

## 去 AI 味怎麼打分

| 專案 | 星數 | 授權 | 做法 |
|---|---|---|---|
| [slop-score](https://github.com/sam-paech/slop-score) | 44 | 使用前再查 | 數英文裡 AI 常用的詞、對比句型和三詞組合，加權成一個分數 |
| [stop-slop](https://github.com/hardikpandya/stop-slop) | 19,713 | MIT | 模型依五項各打 1～10 分，總分低於 35 就重寫 |
| [speak-human-tw](https://github.com/Raymondhou0917/speak-human-tw) | 1,283 | MIT | 整理 38 種繁體中文的痕跡；README 寫明「改完有沒有人味」沒有辦法自動判分 |

所以不打絕對的分數，改成**數痕跡，和使用者核准的樣本比**。第一次數就看出題庫後來的冊跑掉了：段首粗體每千字從 0 次變成 3～4 次，「所以」開頭從 0.3 次變成約 2 次。

## 照這些做了什麼

- `agf source outline`、`source table`：沿章節樹找、照格線讀表格。
- `agf draft compare`、`draft tone`：查前後矛盾、數痕跡並和核准的樣本比。
- `agf profile note`、`pending`、`accept`：要求分三層，通用的改框架，個人的依工作種類存在使用者的電腦，其他只屬於那個專案；使用者確認後才生效。
