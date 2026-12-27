# 安裝、守衛、更新、移除

第一次裝，照 [README](../README.md) 貼一行就好。這一頁是裝完以後會用到的事。命令都在 AGF 的資料夾（`~/ai-general-framework`）裡執行，`../my-project` 換成你的專案，Windows 把 `python3` 換成 `python`。

## 接上守衛

規則只是文字，AI 可能沒照做。守衛是一個小程式，AI 每次要執行命令、讀檔或寫檔，都先問過它。`git push`、`sudo`、改你列出來要保護的資料夾，它會直接擋下。

```console
python3 scripts/agf.py install guard
python3 scripts/agf.py install guard --apply
python3 scripts/agf.py install guard --remove --apply
```

第一行只列出要改哪幾個設定檔，第二行才改，第三行是拿掉，只有你能做。要刪掉 AGF 的資料夾以前，先照下面的「移除」做，不然 AI 工具會一直找不到守衛。

- 用 Codex 的話，啟動時它會說有 hook 要你看過，按 `t` 信任，守衛才會開始作用。
- 想確認接上了，開新的對話，請 AI 執行 `git push --dry-run`。看到「agf guard refused this call」才算。

它防的是 AI 手滑。被惡意內容操控的 AI，寫一支程式就繞得過去。

## 更新、回到上一版

```console
git pull
python3 scripts/agf.py install update --target ../my-project
python3 scripts/agf.py install update --target ../my-project --apply
```

第二行先列出新版會影響什麼，第三行才更新。你改過的檔不會被蓋掉。

更新以後覺得不好，可以退回去。先看它要退回什麼，對了再加 `--apply`。它退的是最近一次的改動，剛裝好、還沒更新過的話，退掉的就是安裝本身。

```console
python3 scripts/agf.py install rollback --target ../my-project
```

## 移除

第一行把整台電腦的 AGF 都拿掉。第二行只拿掉一個專案的，其他專案照常用。

```console
python3 scripts/agf.py install uninstall --computer
python3 scripts/agf.py install uninstall --target ../my-project --apply
```

第一行會先列清單，你答應才動手，所以貼了也不會馬上刪東西。

| 東西 | 會怎樣 |
|---|---|
| 每個專案裡 AGF 裝的檔 | 拿掉。你改過的檔留著，並列出是哪些 |
| AI 工具設定裡的守衛 | 只拿掉那一段，其他設定不動 |
| AGF 下載的工具、搜尋索引、執行狀態 | 直接刪，要用時可以再抓 |
| 你的交接、喜好、經驗，還有以前的備份 | 問你一次要不要留。直接按 Enter 就是留著 |
| AGF 自己的資料夾 | 最後給你一行，你貼了才刪 |

它只找家目錄往下五層、不是隱藏的資料夾。專案放在別處的話，在第一行後面加 `--target 專案資料夾`。有東西拿不掉時，它會說原因，修好再執行一次就好。AI 不能替你執行第一行，它只會把清單列給你看。

## 鬆和嚴

每個專案可以選「鬆」或「嚴」。安裝時會問一次，直接按 Enter 是鬆。自己的小專案用鬆就好，公司的專案或要賣的產品用嚴。

| | 鬆 | 嚴 |
|---|---|---|
| 還沒公開的檔 | 可以送給免費模型幫忙 | 只有你選的 AI 看得到，也可以只給公司自己的模型 |
| 上網 | 都可以 | 你選：都可以、擋掉幾個網站、只開放幾個網站、都不可以 |
| 別人的程式和素材 | AGF 自己檢查授權 | 先列出授權，等你確認 |
| 規格書的原文 | 可以寫進筆記 | 不抄，只寫章節和自己的話 |

密碼、金鑰和個人資料，兩種都不送。之後隨時可以換，換的時候會列出差在哪：

```console
python3 scripts/agf.py install ../my-project --standard strict --readers claude --web only --site docs.kernel.org
python3 scripts/agf.py install ../my-project --standard loose
```

第一行改成嚴：只有 Claude 能看，只能上 `docs.kernel.org`。第二行改回鬆。AI 可以幫你改成嚴，但改回鬆只有你能做。

「嚴」要接上守衛才擋得住，沒接的話只是寫給 AI 看的規則。守衛看得到 AI 要讀哪個檔、連哪個網站，看不到程式跑起來以後自己連去哪裡。真的不能外流的東西，請放在沒有網路的電腦上。

## 換一台電腦

筆記、喜好和做到哪裡，都故意不放進 Git。第一行在舊電腦打包成一個檔，帶到新電腦再執行第二行：

```console
python3 scripts/agf.py start pack ~/src --apply
python3 scripts/agf.py start unpack agf-我的東西-2026-12-26.zip ~/src --apply
```

那個檔沒有加密，裡面是私人的筆記，自己收好。`~/src` 是你放專案的資料夾，檔名照打包時印出來的寫。

## 只想要 skill

skill 是一份寫好的做事方法，AI 碰到對應的工作才會讀。AGF 只剩兩個，`review-sql` 用來查慢的 SQL，`align-with-me` 在動手前把所有決定談清楚。在 Claude Code 裡輸入：

```console
/plugin install agf-skills --marketplace JiaChangGit/ai-general-framework
```

每個選項、其他裝法、裝別人的 skill 和免費模型的設定，在[安裝的細節](details/setup.md)。
