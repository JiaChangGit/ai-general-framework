---
name: humanize-text
description: Rewrite text that reads as machine-generated so it sounds like the author, starting from a sample of their own writing, changing wording only and never adding facts or details the original does not have. Use when the user asks to make a draft sound more natural or less AI-like; not for translation, fact checking, or technical review of the content.
---

# 讓文字讀起來像本人寫的

## 先要樣本

請使用者給一段他自己寫的文字（同一類的最好：郵件就給郵件，報告就給報告）。照樣本的句長、用詞、語氣與標點改，不照一般的「好文章」標準改。沒有樣本時，先問；使用者說不用，就照寫作指引的原則，並在交回時說明沒有樣本。

使用者已經核准過自己專案裡的某一篇，就拿那一篇當樣本；有 agf 時先跑 `agf draft tone 稿子.md --like 核准的那篇.md`，看哪些寫法比樣本多。它只數得出習慣，讀起來自不自然仍由使用者判斷。沒有樣本、又是 200 字以上的中文時，跑 `agf natural text 稿子.md --kind 類別`，它和真人寫的同類文字比，90 以上再看它列出的句子。

## 只改說法，不改內容

- **不補原稿沒有的細節**：數字、例子、經歷、原因、引用都不能新增。原稿缺的就缺著；覺得需要補，列成問題給使用者。
- 保留所有事實、否定、條件、日期、人名、責任人與「不確定」的說法；改完逐句對照一次。
- 本來就是口語、隨手寫的文字（聊天、筆記）不要改成正式文章。

## 常見要改的地方

空泛的開場與結尾、每段都用同一種句型、「不只是…而是…」、冒號之後揭曉、一路列三點、過多的破折號與括號補充、翻譯腔、為了顯得周到而加的但書。只改真的有這些問題的句子，清楚的原文保留。

和真人的文字量下來，模型最明顯的兩個習慣是：同一個東西一直換說法，以及小句都差不多長。所以同一個東西從頭到尾用同一個名稱；一句話該短就短、該長就長，不要湊得一樣長。三項並列和引號強調只在真的需要時用。破折號和括號不是問題，真人用得比模型還多，不必為了「不像 AI」而刪。

旁白和字幕照講話的方式寫：不用問句開場、不用口號收尾、一句只講一件事，寫完念一次，念不順的地方就改。

## 檔案模式

改的是檔案（Markdown、文件）時，只動文字：程式碼區塊、指令、連結、表格結構、標題層級、front matter 都不動。改完給 diff 或逐段對照，讓使用者看得出改了哪裡。

## 交回

附上改了哪些類型的問題，以及有沒有地方因為缺資訊而保留原樣。
