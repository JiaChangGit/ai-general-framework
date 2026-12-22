---
name: design-ui
description: Design or restyle a web page, report page, artifact or app screen so it follows the content instead of the usual AI-generated look, with every visual choice explained. Use for front-end layout, typography, color and component styling; not for backend code, data analysis, or writing the page's text (writing guides).
---

# 網頁與 UI：照內容設計，不用常見的 AI 樣子

先弄清楚這頁給誰看、要他們做什麼、在什麼裝置上看（手機要能讀）。專案或使用者已有的設計規範優先，這裡只補空白。

## 每個選擇都要說得出理由

顏色、字型、間距、圓角、陰影都定義成 token（例如 CSS 的 `:root` 變數），在 token 旁用註解寫為什麼這樣選。說不出理由的裝飾就拿掉。

- **字型**：依內容的語言與性質選；中文要選字形完整的字型並給備用字型。標題與內文的大小用固定的級距。
- **顏色**：中性色要有一點偏向主色的色相，不要用預設的灰；淺色與深色主題都要設計，對比要夠。
- **版面**：用 flex 或 grid 的 gap 排間距；寬表格、程式碼放在自己可以橫向捲動的框裡，頁面本身不橫向捲動。

## 避開常見的 AI 樣子

- 寬字距的全大寫小標（eyebrow）、用「·」串起來的資訊列、一排大數字卡片（除非數字本身就是重點）。
- 每個區塊都套同樣的圓角、陰影與左側色條；卡片裡再包卡片。
- 紫藍漸層的開頭大圖、米色底配襯線字配赤陶色、深色底配單一螢光色。
- 用 emoji 當圖示、編造的數字、logo 或推薦語。
- 沒有內容根據的編號（01／02／03）；編號只用在真的有順序的東西。

## 一定要有

- 所有可以操作的元件都有看得到的 `:focus-visible` 樣式。
- `prefers-reduced-motion` 時不做動畫。
- 表單元件有 label；按鈕寫清楚按了會發生什麼。
- 頁面載入完就看得到全部內容，不靠捲動才淡入。

## 交出去之前

照著用的人的角度看一次（借自 impeccable 的審查清單與 Nielsen 的可用性原則）：

- 一組要同時記住或比較的選項不超過四個；更多就分組，或分步驟出現。
- 畫面上的字是讀者的話，不是內部術語或程式名稱。
- 同一種東西長得一樣、放在同一個位置；不同的東西不要長得一樣。
- 操作之後看得到結果（載入中、已儲存、失敗與原因），會刪除或送出的動作可以取消或有確認。
- 拿掉一個裝飾，資訊不會變少的話，就拿掉。
- 粗體只留給標題，每一段說明最多標一句；到處加粗就找不到重點。
- 手機會看的頁面，先用約 390 px 寬看第一頁成品，再做同類的其他頁。窄螢幕上把表格的一列疊成「欄名：內容」，只有程式碼和圖才橫向捲動。
- 檢查連結的工具只知道網址有回應，不知道頁面有沒有內容。每一種頁面（首頁、列表、標籤、搜尋、文章）都實際打開一次，看畫面，不只看狀態碼。

## 參考與限制

規則借自 nutlope/hallmark、leonxlnx/taste-skill、miqdadbadjuber/anti-slop 的設計清單，以及 pbakaus/impeccable（Apache-2.0）的審查清單，只借設計。不安裝它們的 plugin、MCP 伺服器、安裝腳本或 JS 元件；要用第三方元件時先走 `agf module vet`。
