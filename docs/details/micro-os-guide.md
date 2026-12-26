# 跟著一個真的專案走一次

[micro-os](https://github.com/JiaChangGit/micro-os) 是一個很小的作業系統，自己有規則檔 `AGENTS.md`，也有自己的測試。拿它來試，可以看到 AGF 裝進一個已經有東西的專案會怎樣。你不用懂作業系統，也不用把它編譯起來。

需要 Git，還有 Claude Code 或 Codex。命令從家目錄開始打，大約十分鐘。

## 1. 下載，裝進去

```console
git clone https://github.com/JiaChangGit/ai-general-framework.git ~/ai-general-framework
git clone https://github.com/JiaChangGit/micro-os.git ~/micro-os
sh ~/ai-general-framework/install.sh ~/micro-os
```

它看過資料夾，猜裡面有韌體、教學和網頁，列出打算裝什麼，按 Enter 才寫。問到守衛時按 `n`，這次先不接。

micro-os 原本的 `AGENTS.md` 不會被改。

## 2. 看它放了什麼

```console
git -C ~/micro-os status --short
ls ~/micro-os/.agf/managed ~/micro-os/.agf/managed/guides
```

第一行什麼都沒印，因為 AGF 的檔案預設不進 Git，別人看不到。第二行列出來的，是 AI 開工要讀的規則，還有做到那件事才讀的指引。

## 3. 請 AI 做一件小事

在 `~/micro-os` 打開 Claude Code 或 Codex，貼這一段：

> 我想知道時鐘服務當掉以後，問它時間的程式會怎樣。先看文件和程式，用三句話告訴我，附上是哪個檔的第幾行。不要改檔案，也不要執行。做完記下來，明天接著看它怎麼重開。

看兩件事。它說的那一行，打開來真的是那樣嗎？它最後有沒有說記在哪裡？

## 4. 開一個新的對話

關掉，再打開一次，只打「早」。它會用三行說昨天做到哪裡、接著做什麼、有沒有事在等你，然後等你點頭。

它讀的是這一頁，你也可以自己打開：

```console
cat ~/micro-os/.ai/HANDOFF.md
```

## 5. 拿掉

```console
sh ~/ai-general-framework/scripts/agf.sh install uninstall --target ~/micro-os --apply
```

`.ai/HANDOFF.md` 是你們的工作紀錄，會留著。

## 不順的時候

| 看到什麼 | 怎麼辦 |
|---|---|
| 說有同名的檔，停下來了 | 照它列的路徑打開看，是你要留的就改名，再裝一次 |
| 新對話沒有先說三行 | 打「先讀 .ai/HANDOFF.md」。會動的話，是你的 AI 工具沒有接上開場的提醒，照[安裝](../setup.md)再裝一次 |
| 不知道裝好了沒 | `sh ~/ai-general-framework/scripts/agf.sh install status --target ~/micro-os` |
