# ai-general-framework

繁體中文 · [English](README.en.md)

ai-general-framework（簡稱 AGF）是裝進專案裡的一組規則和小工具，給 Claude Code、Codex CLI、OpenCode、Antigravity 這類 AI 工具用。

裝了以後多了什麼：

- **做事的規則**：會改變結果的事先問你，改完要真的執行過，沒驗證的要說沒驗證。
- **小工具**：請另一家的模型審查、在乾淨的容器裡照 README 走一次、核對引用規格的頁碼等等，你和 AI 都可以執行。
- **一道檢查**（guard，另外接）：AI 執行命令之前先看一次，擋下 `git push`、`sudo`、改動受保護的資料夾這類操作。

它不是模型，也不提供帳號，你原本用哪個 AI 工具就繼續用。程式只用 Python 標準函式庫，Linux、WSL 和 Windows 都能執行。

## 五分鐘試一次

需要 Python 3.11 以上、Git 和一個 AI 工具。下面以 Claude Code 為例；用別的工具時，把 `--host claude` 換成 `codex`、`opencode` 或 `gemini`（Antigravity）。在 Windows 上，`python3` 換成 `python`。

1. 下載，再看看這台電腦缺不缺東西：

   ```console
   git clone https://github.com/JiaChangGit/ai-general-framework.git
   cd ai-general-framework
   python3 scripts/agf.py doctor
   ```

2. 預覽會寫哪些檔案，這一步什麼都不改。`../my-project` 換成你的專案資料夾，它要已經存在：

   ```console
   python3 scripts/agf.py project plan --target ../my-project --host claude
   ```

3. 看過沒問題再裝：

   ```console
   python3 scripts/agf.py project install --target ../my-project --host claude --apply
   ```

4. 到專案資料夾開一個新對話，給它一件小事，例如「審查我最後一個 commit」。想知道規則有沒有載入，看工具自己的紀錄，不要只聽 AI 說。

5. 不想要了就移除。你改過的檔案會留下來，並列出是哪些：

   ```console
   python3 scripts/agf.py project uninstall --target ../my-project --apply
   ```

想看每一步的說明和更新、回復的做法，照[逐步教學](docs/micro-os-guide.md)走一次。

哪一步卡住了，[告訴我們](https://github.com/JiaChangGit/ai-general-framework/issues/new?template=stuck.yml)：寫下你輸入了什麼、看到了什麼就好，不用找原因。

## 要不要加 skill

skill 是一份寫好的做事方法，AI 碰到對應的工作才會讀。先不加就好：AGF 曾經有十幾個，和不裝比過成果，看不出幫助的都拿掉了，剩兩個：

| 你想做的事 | skill |
|---|---|
| 查慢的 SQL、審資料庫變更 | `review-sql` |
| 動手前把所有決定談清楚（只有你能叫它） | `align-with-me` |

要加的話，在上面的安裝命令後面寫 `--skill review-sql`。怎麼比的、有什麼限制，見[紀錄](studies/records/default-on-skills-2026-12-23.md)。

只想要 skill、不要規則和工具：Claude Code 用外掛，其他工具用 `npx skills`，做法在[安裝說明](docs/setup.md)。

## 接上 guard

規則是文字，AI 可能沒照做；要真的擋住操作，得接上 guard。在 Claude Code 裡輸入這一行就好：

```console
/plugin install agf-guard --marketplace JiaChangGit/ai-general-framework
```

它防的是手滑，擋不住被惡意內容操控的 AI。其他工具怎麼接、怎麼列出要保護的資料夾、怎麼確認它有作用，見[安裝說明](docs/setup.md)的「接上 guard」。

## 會寫什麼、會送出什麼

- 安裝只寫你指定的專案資料夾。Git 專案另外會寫 `.git/info/exclude` 和一個 commit-msg hook，讓 AI 工具的檔案和署名不進版本庫；不要的話加 `--keep-ai-traces`。
- 會把專案內容送到外部模型的命令有三個：`agf ask`（你自己架的閘道接到的免費模型；都不能用時，退到你的 Claude Code 帳號裡的 Haiku，每天最多 1 美元）、`agf review`（你的 Codex 帳號），以及 `agf page review`（也是你的 Codex 帳號；它會送出教學頁所根據的文件，你加了 `--sources-may-be-sent` 才會送）。
- 商用專案安裝時加 `--data-mode commercial`：免費模型只收已經公開的檔案，還沒公開的只可能送到你的 Claude 帳號（備援的 Haiku）。加 `--data-mode off` 就都不送。這兩種模式都不會執行 `agf review`。
- 紀錄留在你的電腦，沒有使用統計。會連網的命令一共就那幾個，連到哪裡、送出什麼，執行 `agf network` 或看[這份清單](docs/network.md)。

## 再看下去

| 想知道 | 看這裡 |
|---|---|
| 其他裝法、每個選項、guard、免費模型 | [安裝說明](docs/setup.md) |
| 每個命令 | [CLI 操作](docs/cli.md) |
| 現在能做什麼、還缺什麼 | [總覽](docs/roadmap.md) |
| 哪些實際執行過、哪些還沒驗證 | [驗證紀錄](studies/records/verification.md) |
| 哪些操作要先問你、怎麼給臨時授權 | [交付指引](docs/delivery.md) |
| 哪些命令會連網、送出什麼 | [連網清單](docs/network.md) |
| 為什麼這樣設計 | [設計說明](docs/design.md) |
| 資安審查找到什麼 | [安全稽核紀錄](studies/records/security-review.md) |

## 改這個框架

```console
python3 scripts/run_tests.py
python3 scripts/agf.py audit
```

第一個跑全部測試，第二個檢查結構、連結，以及文件寫到的命令和選項還在不在。改之前先看[維護指引](docs/maintenance.md)。

授權是 [MIT](LICENSE)。
