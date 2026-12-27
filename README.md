# ai-general-framework

繁體中文 · [English](README.en.md)

你用 Claude Code、Codex 這類 AI 工具寫程式，隔天開新的對話，它不記得昨天做到哪裡。它說改好了，其實沒有跑過。有時候還沒問你，就把東西推了出去。

ai-general-framework（AGF）是裝進專案資料夾的一組規則和小工具，處理的就是這些事。裝了以後：

- 新的對話先用三行告訴你昨天停在哪、接著做什麼、有沒有事在等你。
- 會影響結果的事先問你。改完要真的跑過，沒跑過就要說沒跑過。
- 推送、刪檔、改系統這些事，可以另外接一道檢查，AI 想自己做會被擋下來。這道檢查叫守衛（guard）。

它不是模型，你原本用哪個 AI 工具就繼續用。Claude Code、Codex、OpenCode、Antigravity 都可以，Linux、WSL 和 Windows 都能裝。

## 裝起來

先有 Git 和一個 AI 工具，不用先裝 Python。貼這一行，最後的 `my-project` 換成你的專案資料夾：

```console
git clone https://github.com/JiaChangGit/ai-general-framework.git ~/ai-general-framework && sh ~/ai-general-framework/install.sh my-project
```

Windows 在 PowerShell 貼這一行：

```console
git clone https://github.com/JiaChangGit/ai-general-framework "$HOME\ai-general-framework"; powershell -ExecutionPolicy Bypass -File "$HOME\ai-general-framework\install.ps1" my-project
```

它看過資料夾，會列出打算裝什麼，按 Enter 才開始寫檔案。接著問你要不要接守衛。守衛改的是整台電腦的 AI 工具設定，還不確定就按 `n`，以後一行就能接上。

## 試一次

在專案裡開一個新對話，請 AI 做一件小事，做完說「記下來，明天接著做」。再開一個新對話，隨便說一句話。它會先告訴你停在哪裡，不用你重講。

## 不想要了

```console
sh ~/ai-general-framework/scripts/agf.sh install uninstall --computer
```

Windows 在 PowerShell 貼這一行：

```console
powershell -ExecutionPolicy Bypass -File "$HOME\ai-general-framework\scripts\agf.ps1" install uninstall --computer
```

它先列出會拿掉什麼，你答應才動手。你的交接和喜好會另外問一次要不要留，你改過的檔都留著。最後它給你一行，刪掉 AGF 自己的資料夾。只想從一個專案拿掉，看[安裝](docs/setup.md)。

## 裝之前先知道

- 只寫你指定的資料夾。同名的檔已經在，就停下來告訴你，不會蓋掉。Git 專案會多一個檢查，不讓 AI 的檔案和署名進到版本裡，不要就加 `--keep-ai-traces`。
- AI 可以把瑣碎的工作交給別家的免費模型，**還沒公開的檔案也可能送出去**，那些公司可能拿去改進產品。不要就在安裝那一行最後加 `--data-mode off`。公司的專案或要賣的產品，安裝問你「鬆還是嚴」時選[嚴](docs/setup.md#鬆和嚴)，就由你決定誰看得到、可以上哪些網站。密碼、金鑰和個人資料一律不送。
- 沒有使用統計，AGF 也不會自己更新。只有一個例外：它下載的工具有嚴重漏洞時，會換成修好的版本，並告訴你。不要就執行 `agf check alerts --by-itself off`。會連網的命令都列在[這張表](docs/details/network.md)。

## 卡住了

- 它說資料夾已經存在，是 AGF 下載過了。只貼後半段 `sh ~/ai-general-framework/install.sh my-project`。
- 想換成英文畫面，貼 `AGF_LANG=en sh ~/ai-general-framework/install.sh my-project`。
- 其他的，[告訴我們](https://github.com/JiaChangGit/ai-general-framework/issues/new?template=stuck.yml)你輸入了什麼、看到了什麼就好。發現資安漏洞也寫在那裡。那一頁是公開的，先拿掉你的個人資料和金鑰。

## 再看下去

| 想知道 | 看這裡 |
|---|---|
| 守衛怎麼接、怎麼更新、換電腦 | [安裝](docs/setup.md) |
| 哪些事 AI 會先問你 | [先問你的事](docs/delivery.md) |
| 每個命令 | [命令](docs/cli.md) |
| 其他全部，用到才看 | [細節](docs/details/README.md) |

授權是 [MIT](LICENSE)。
