# AGF 的 8 個命令

通常是 AI 在用這些命令，你只要說要做什麼。每個命令一頁：前半是完整的選項，後半是細節和踩過的坑。

<!-- agf commands: start (written by `python -m agf.commands`; do not edit) -->

| 命令 | 什麼時候用 | 例子 |
|---|---|---|
| [`agf install`](cli/install.md) | 把 AGF 裝進專案、加裝一包、比較新版、移除 | `agf install --add web` |
| [`agf start`](cli/start.md) | 接著做：每個專案停在哪裡、留交接、記經驗 | `agf start handoff --done "..." --next "..." --append HANDOFF.md` |
| [`agf check`](cli/check.md) | 檢查專案、執行命令並留證據、AI 痕跡、資安消息 | `agf check run --output-dir out -- make test` |
| [`agf ask`](cli/ask.md) | 把瑣事交給別家的模型，或請別家審查 commit | `agf ask --task summary --file notes.md --prompt "..."` |
| [`agf safe`](cli/safe.md) | 推送、刪除、會丟掉東西的 Git 命令：先備份再做 | `agf safe push --repo . -- git push origin main` |
| [`agf read`](cli/read.md) | 讀規格和大檔案的一小段，核對引用 | `agf read outline spec.pdf` |
| [`agf make`](cli/make.md) | 做教學頁、圖、文章、影片，做完檢查 | `agf make page page.txt --out page.html` |
| [`agf limits`](cli/limits.md) | 這台電腦還能承受多少；跑很重的命令；在乾淨的容器裡照 README 走 | `agf limits run --need 4g -- make -j2` |

<!-- agf commands: end -->

另外兩頁：[審查別人的 skill](cli/third-party.md)、[hooks、守衛與範本](cli/hooks.md)。哪些命令會連網、送出什麼、怎麼關：[連網一覽](network.md)。

## 怎麼執行

- **在框架的資料夾**：`python scripts/agf.py start`。沒有合適的 Python 時用 `sh scripts/agf.sh`（Windows 用 `scripts/agf.ps1`）。
- **在裝了 AGF 的專案**：能用的寫法在 `.agf/managed/agf-cli.md`，AI 會先讀它。
- **想在任何資料夾直接打 `agf`**：在框架的資料夾執行 `pipx install -e .`。它照樣從那個資料夾讀 skill 和指引，所以資料夾要留著；安裝時 pip 會下載 setuptools。

## 找命令

`agf --help` 列出 8 個命令，`agf safe` 列出那一個底下的全部，`agf safe push --help` 列出選項。打錯名字時會列出最接近的幾個。

說明有中文和英文，依序看：環境變數 `AGF_LANG`（`zh` 或 `en`）、你的個人設定檔裡的 `language`、電腦的語言。JSON 的欄位名稱都是英文，不會變。

2026-12-25 以前有 31 個命令。舊名字照樣能用，結果裡的 `renamed` 會寫新的叫什麼；對照表在 [CHANGELOG](../CHANGELOG.md)。

## 看結果

- **終端機**是短文字：結果、重點、可以直接貼的下一步。**接到別的程式、由 AI 執行，或加 `--json`**（放最前面或最後面）是完整的 JSON，退出碼一樣。
- 每個 JSON 最前面都有：`schema_version`（目前是 1）、`command`、`status`、`exit_code`、`summary`、`findings`、`changes`、`paths`、`next_steps`。名稱重疊時以命令自己的意思為準：`agf check run` 的 `exit_code` 是你那個命令的，`agf read diff` 的 `changes` 是差異清單。
- **會改東西的命令**先列出要做什麼，加 `--apply` 才做（`agf install` 是問一次，或加 `--yes`）。

| 退出碼 | 意思 |
|---|---|
| 0 | 完成。`agf read diff` 找到差異也是 0，要看內容 |
| 1 | 檢查發現問題 |
| 2 | 用法或操作錯誤 |
| 3 | 缺少某個工具，所以那一項沒有做；不算通過 |
| 5 | 被專案政策或資安關卡擋下 |
