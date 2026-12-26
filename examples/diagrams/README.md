# 以同一份來源資料產生圖

其他圖型與完整選圖／渲染流程見[圖解樣板](../../templates/diagrams/README.md)。AI 產出精簡 Mermaid 文字，mermaid-cli 負責 SVG／PNG；不把圖片座標或整份 SVG 原文寫進對話。

`files-transaction.json` 依 `agf/files.py` 的 `apply_plan` 畫出簡化流程。它是原始碼導讀範例，沒有聲稱執行過某次檔案轉換。修改程式後，仍需核對圖中的節點和分支。

在專案根目錄執行下列指令。未指定 `--output` 時，只在 JSON 回覆中預覽內容。

```text
python scripts/agf.py make diagram examples/diagrams/files-transaction.json --format mermaid
python scripts/agf.py make diagram examples/diagrams/files-transaction.json --format drawio
python scripts/agf.py make diagram examples/diagrams/files-transaction.json --format drawio --output .agf/artifacts/files.drawio
```

Mermaid 的 `kind` 可用 `flowchart`、`sequence`、`state`，新產物以 `look: neo` 為檔頭首項。模型最多 15 節點、標籤最多 12 字；長名稱另附對照。流程節點加 `"shape": "decision"` 會畫菱形，所有出線需有條件標籤。draw.io 產物使用未壓縮 XML，保留來源 metadata，提供基本節點與連線排列。結構檢查只核對 XML 和參照；圖是否清楚、箭頭是否符合程式，仍要看來源和實際畫面。

轉成圖片用現成的工具，AGF 不會安裝它們：

```text
mmdc -i examples/diagrams/files-transaction.mmd -o files.svg
drawio --export --format svg --output files.svg examples/diagrams/files-transaction.drawio
```

這份範例保留與目前模型一致的 [Mermaid 原始檔](files-transaction.mmd)及 [draw.io 原始檔](files-transaction.drawio)。SVG 請使用現有 `mmdc` 從圖源產生，避免來源更新後仍引用舊圖；歷次渲染與本輪驗證的範圍見[驗證紀錄](../../studies/records/verification.md)。
