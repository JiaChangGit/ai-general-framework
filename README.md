# ai-general-framework

繁體中文 · [English](README.en.md)

ai-general-framework（簡稱 AGF）是裝進專案裡的一組規則和小工具，給 Claude Code、Codex CLI、OpenCode、Antigravity 這類 AI 工具用。

裝了以後多了什麼：

- **做事的規則**：會改變結果的事先問你，改完要真的執行過，沒驗證的要說沒驗證。
- **小工具**：請另一家的模型審查、在乾淨的容器裡照 README 走一次、核對引用規格的頁碼等等，你和 AI 都可以執行。
- **一道檢查**（guard，另外接）：AI 執行命令之前先看一次，擋下 `git push`、`sudo`、改動受保護的資料夾這類操作。

它不是模型，也不提供帳號，你原本用哪個 AI 工具就繼續用。Linux、WSL 和 Windows 都能執行。

## 五分鐘試一次

需要 Git 和一個 AI 工具（Claude Code、Codex CLI、OpenCode、Antigravity 都可以）。

1. 貼這一行。最後的 `my-project` 換成你的專案資料夾，它要已經存在：

   ```console
   git clone https://github.com/JiaChangGit/ai-general-framework.git ~/ai-general-framework && sh ~/ai-general-framework/install.sh my-project
   ```

   Windows 在 PowerShell 貼這一行：

   ```console
   git clone https://github.com/JiaChangGit/ai-general-framework "$HOME\ai-general-framework"; powershell -ExecutionPolicy Bypass -File "$HOME\ai-general-framework\install.ps1" my-project
   ```

   不用先裝 Python：電腦沒有 3.11 以上時，它會自己準備一份放在 AGF 的資料夾裡，不改系統。

2. 它先看專案裡有什麼檔、猜是哪一類，再問你對不對。按 Enter 才會寫檔案：

   ```text
   會裝的（看檔案猜的）：
     ✓ 核心（規則、做事流程、交接、授權）
     ✓ 韌體與系統程式（看到 boot.S、kernel.ld）
     － 先不裝，用到時 AI 會自己加：採用開源工具、影片、小說與音樂、教學與讀規格、網頁、App 與部署

   接上的 AI 工具：Codex、Claude Code
   你原本的 AGENTS.md 不會改；規則用另外的檔接上
   AGF 的檔不會進 Git

   注意：AI 可以用 agf ask 把瑣碎工作交給別家的模型，這個專案還沒公開的檔案也可以送；……
   不要的話加 --data-mode off；要拿去賣的產品加 --data-mode commercial。

   my-project 會裝核心，加上「韌體與系統程式」，對嗎？ [Y/n]
   ```

   接著它會問要不要接上守衛（guard）。守衛改的是 AI 工具的個人設定，所有專案都算；拿不定就先按 `n`，以後一行就能接上。

3. 到專案資料夾開一個新對話，試一件現在就看得出差別的事。裝完的畫面會照你的專案舉例，每個專案都能試的是這一件：

   > 先做一件小事，做完說「記下來，明天接著做」。再開一個新對話，隨便說一句話。

   新對話會先用三行告訴你停在哪、接著做什麼、有沒有事在等你，不用你重講一次。

4. 不想要了就移除。你改過的檔案和工作紀錄會留下來，並列出是哪些；拿掉的檔都有備份：

   ```console
   sh ~/ai-general-framework/scripts/agf.sh install uninstall --target my-project --apply
   ```

AGF 出了新版也不會自己更新。更新 `~/ai-general-framework` 以後，再執行一次第 1 步後半段的 `install.sh`，它會列出新版影響這個專案的哪些部分、建議要不要更新，你答應才改。

想看每一步的說明和更新、回復的做法，照[逐步教學](docs/micro-os-guide.md)走一次。

### 常見問題

**要裝第二個專案，或貼第一行時它說資料夾已經存在。** AGF 已經下載過了，只貼後半段：

```console
sh ~/ai-general-framework/install.sh another-project
```

**畫面想換成英文（或換回中文）。** 在命令前面加 `AGF_LANG=en`（或 `AGF_LANG=zh`）再執行一次安裝，之後的命令都會照著。

**這台電腦還沒有 AI 工具。** AGF 自己不會做事，要有一個 AI 工具才有作用。安裝的畫面會列出各家官方的安裝命令和大概的費用，AGF 不會替你裝。

**會不會動到我原本的檔案？** 不會。同名的檔案已經存在時，它會停下來告訴你是哪一個，不會蓋過去。

哪一步卡住了，[告訴我們](https://github.com/JiaChangGit/ai-general-framework/issues/new?template=stuck.yml)：寫下你輸入了什麼、看到了什麼就好，不用找原因。

## 要不要加 skill

skill 是一份寫好的做事方法，AI 碰到對應的工作才會讀。先不加就好。AGF 曾經有十幾個，和不裝比過成果，看不出幫助的都拿掉了，剩下這兩個：

| 你想做的事 | skill |
|---|---|
| 查慢的 SQL、審資料庫變更 | `review-sql` |
| 動手前把所有決定談清楚（只有你能叫它） | `align-with-me` |

要加的話，在上面的安裝命令後面寫 `--skill review-sql`；已經裝好的專案，再執行一次同樣的命令。怎麼比的、有什麼限制，見[紀錄](studies/records/default-on-skills-2026-12-23.md)。

只想要 skill、不要規則和工具：Claude Code 用外掛，其他工具用 `npx skills`，做法在[安裝說明](docs/setup.md)。

## 接上 guard

規則是文字，AI 可能沒照做；要真的擋住操作，得接上 guard。在 Claude Code 裡輸入這一行就好：

```console
/plugin install agf-guard --marketplace JiaChangGit/ai-general-framework
```

它防的是手滑，擋不住被惡意內容操控的 AI。其他工具怎麼接、怎麼列出要保護的資料夾、怎麼確認它有作用，見[安裝說明](docs/setup.md)的「接上 guard」。

## 會寫什麼、會送出什麼

- 安裝只寫你指定的專案資料夾。Git 專案另外會寫 `.git/info/exclude` 和一個 commit-msg hook，讓 AI 工具的檔案和署名不進版本庫；不要的話加 `--keep-ai-traces`。
- 會把專案內容送到外部模型的命令有三個：`agf ask`（你自己架的閘道接到的免費模型；都不能用時，退到你的 Claude Code 帳號裡的 Haiku，每天最多 1 美元）、`agf ask review`（你的 Codex 帳號），以及 `agf make page review`（也是你的 Codex 帳號；它會送出教學頁所根據的文件，你加了 `--sources-may-be-sent` 才會送）。
- **預設允許把專案內容送給別家的模型**，安裝時會特別寫明：AI 可以用 `agf ask` 把瑣碎工作交給免費模型，還沒公開的檔案也算在內，那些公司可能拿去改進產品。密碼、金鑰、`.env` 和個人資料一律不送。不要的話安裝時加 `--data-mode off`。
- **要拿去賣的產品加 `--data-mode commercial`**，規則會變嚴格：免費模型只收已經公開的檔案，還沒公開的只可能送到你的 Claude 帳號（備援的 Haiku），不執行 `agf ask review`，加入任何第三方的東西都先問授權，閘道的程式有重大漏洞或查不到資安消息時就不用。
- 紀錄留在你的電腦，沒有使用統計。會連網的命令一共就那幾個，連到哪裡、送出什麼，看[這份清單](docs/network.md)。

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
python3 scripts/agf.py check package
```

第一個跑全部測試，第二個檢查結構、連結，以及文件寫到的命令和選項還在不在。改之前先看[維護指引](docs/maintenance.md)。

授權是 [MIT](LICENSE)。
