# 安裝的細節

一行安裝、更新、移除、換電腦都在[安裝](../setup.md)。這裡放其他裝法，還有每個選項是什麼意思。

命令都在 AGF 的資料夾裡執行，`../my-project` 換成你的專案。Windows 把 `python3` 換成 `python`。

## 安裝程式做了什麼

| 情況 | 它怎麼做 |
|---|---|
| 電腦沒有 Python 3.11 以上 | 下載一份放在 AGF 的 `.tools/`，約 140 MB。先核對下載的內容，不符就停。不用管理員權限，也不改系統設定 |
| 電腦一個 AI 工具都沒有 | 列出四家的官方安裝命令和要不要付費，不替你裝 |
| 連不上 GitHub | 說清楚停在哪裡，專案不會改到一半。自己先裝好 Python 3.11 就不用下載 |
| 要用哪種語言 | 照電腦的語言，不是中文時問你一次。以後想換，在命令前面加 `AGF_LANG=zh` 或 `AGF_LANG=en` |
| AI 替你安裝 | 守衛不會自己接，會回來問你 |

2026-12-26 在沒有 Python 的 Debian、Ubuntu、Kali、Alpine，還有 Fedora 和 Windows 11，都從安裝走到移除。macOS 還不支援。

Windows 平常不准執行下載來的 `.ps1`。安裝那一行裡的 `-ExecutionPolicy Bypass` 只對那一次有效。

## 自己決定裝什麼

安裝程式會猜你要哪幾包。想自己寫清楚，用這兩行，第一行只列出會做什麼：

```console
python3 scripts/agf.py install plan --target ../my-project --host opencode --skill review-sql
python3 scripts/agf.py install exact --target ../my-project --host opencode --skill review-sql --apply
```

| 選項 | 意思 |
|---|---|
| `--host` | 你用哪個 AI 工具：`claude`、`codex`、`gemini`（Antigravity 也用這個）、`opencode`。可以寫好幾次 |
| `--skill` | 多裝一個 skill。`review-sql` 看很慢的查詢和資料庫變更，`align-with-me` 在動手前把決定一題一題談完；你說「先問我問題再開始」就會用到它 |
| `--data-mode` | 只管 `agf ask` 能送什麼。`personal` 可以送還沒公開的檔，`commercial` 不給免費模型，`off` 什麼都不送。選了「嚴」就不用管它，會自己跟著變 |
| `--keep-ai-traces` | 不要在 Git 裡擋 AI 的檔案和署名 |
| `--tools copy` | 把工具整份複製進專案，給沒有網路的電腦用。平常共用 AGF 資料夾那一份 |
| `--source` | AGF 的資料夾搬了位置，用這個指到新的地方 |

有哪些可以選，用 `python3 scripts/agf.py install module list` 看。

你自己的習慣，例如用什麼語言回答，寫在 `~/.config/ai-general-framework/profile.json` 的 `rules`。安裝時會接在專案規則後面，不會進 Git。

專案裡原本就有的 `CLAUDE.md`、`GEMINI.md` 不會被改，所以 AI 也不會自動讀到 AGF 的規則。想讓它每次都讀，自己加一行 `@.agf/managed/project-rules.md`。

## 「嚴」的選項

這些接在 `agf install 專案資料夾` 後面。專案已經是嚴的時候，只寫要改的那一項，其他照舊。

| 選項 | 意思 |
|---|---|
| `--standard` | `loose` 是鬆，`strict` 是嚴 |
| `--readers` | 誰可以看還沒公開的檔：`claude`、`codex`、`gemini`（Antigravity），或 `local`（公司自己的模型）。可以寫好幾次 |
| `--model-host` | 公司的模型在哪一台電腦，例如 `llm.example.com`；就在這台的話寫 `localhost` |
| `--web` | `all` 都可以，`except` 擋掉 `--site` 列的，`only` 只開放 `--site` 列的，`none` 都不可以 |
| `--site` | 一個網站，它底下的也算。寫 `search` 是指網路搜尋。可以寫好幾次 |

- **只給公司自己的模型時**，用 OpenCode，或把 `ANTHROPIC_BASE_URL` 指到公司電腦的 Claude Code。守衛看的是模型在哪一台，不是工具叫什麼名字，所以指到別處一樣會擋。Codex 不會告訴守衛它用哪個模型，這種專案就不能用它。
- **對話讀過嚴的專案，就一直照那個專案的上網規則**，換到別的資料夾也一樣，因為內容已經在對話裡了。要做別的事，開新的對話。
- Codex 自己的網路搜尋不經過守衛，所以 AGF 另外寫一行在專案的 `.codex/config.toml`。那個檔原本就有的話不會動它，只告訴你要加哪一行。
- 連到別的服務的 MCP（讓 AI 用外部工具的外掛），守衛只看得懂寫著網址的那種。嚴的專案不要接不需要的。

## 確認裝好了

```console
python3 scripts/agf.py install status --target ../my-project
```

它檢查檔案有沒有被改、每個 AI 工具有沒有接上規則，沒接上的寫在 `warnings`。AI 有沒有真的讀，要開一個新對話才知道。

## 守衛的細節

接上和拿掉的命令在[安裝](../setup.md#接上守衛)。它會先備份，只加自己那一段，寫完馬上拿一句 `git push --dry-run` 試。沒有擋下來，就把設定改回去。

| 你要做什麼 | 怎麼做 |
|---|---|
| 保護一個資料夾不讓 AI 改 | 寫一個 JSON 檔，內容像 `{"protected_paths": ["/path/to/repo"]}`，接守衛時加 `--guard-config 那個檔` |
| 自己貼設定 | `install template claude-guard-settings` 會印出來。別的工具換成 `codex-guard-hooks`、`antigravity-guard-hooks`、`opencode-guard-plugin` |
| 只在一個專案用 | Claude Code 的那一段放進專案的 `.claude/settings.json`，從那個資料夾啟動才有效 |
| Windows 上，2026-12-26 以前就接過 | 再接一次。舊的看不到 PowerShell 的命令 |

它也會看會改 GitHub 的 MCP 工具。擋不到什麼，寫在[許可和守衛的細節](delivery.md)。

## 不下載整個 AGF 的裝法

**Claude Code 外掛。** 在 Claude Code 裡打第一行裝 skill，打第二行裝守衛：

```console
/plugin install agf-skills --marketplace JiaChangGit/ai-general-framework
/plugin install agf-guard --marketplace JiaChangGit/ai-general-framework
```

外掛沒有規則和 `agf` 工具。守衛外掛在 Windows 上需要 Git for Windows 附的 Git Bash。

**其他 AI 工具，只裝 skill。** 需要 Node.js，在你的專案裡執行：

```console
DISABLE_TELEMETRY=1 npx -y skills@1.11.0 add https://github.com/JiaChangGit/ai-general-framework/tree/main --skill review-sql --agent codex -y
```

`codex` 可以換成 `opencode`、`cursor`、`gemini-cli`、`antigravity` 或 `claude-code`。Windows 先執行 `$env:DISABLE_TELEMETRY = "1"`，再從 `npx` 開始打。

這個工具是 Vercel 做的，預設會把安裝紀錄送出去，`DISABLE_TELEMETRY=1` 就是關掉它。網址要寫完整，只寫 `JiaChangGit/ai-general-framework` 的話，內容會從 skills.sh 下載。`1.11.0` 是查過的版本，換新版以前先自己看一次。

不要了，執行 `npx -y skills@1.11.0 remove review-sql -y`，再刪掉 `skills-lock.json`。

## 裝別人寫的 skill

別人的 skill 會被 AI 當成指示來讀，所以先檢查再裝。`OWNER/REPO` 和 `SKILL_NAME` 換成那個專案和 skill 的名字：

```console
git clone https://github.com/OWNER/REPO ~/vendor/REPO
python3 scripts/agf.py install module vet ~/vendor/REPO --skill SKILL_NAME --apply
python3 scripts/agf.py install update --target ../my-project --module REPO --apply
```

第二行會記下版本、看授權、掃描，再列出它會執行什麼。有需要人看的，讀完再執行 `agf install module approve REPO --by 你的名字 --apply`。這一步要你先開安裝許可，AI 不能自己核准。

不要了，執行 `agf install remove --target ../my-project --skill SKILL_NAME --apply`。檢查的順序和理由在[這一頁](security-process.md)。

## 免費模型的閘道（選用）

`agf ask` 把快查、摘要、核對這類工作交給免費模型，前提是你自己架一個閘道（把請求轉給各家模型的本機服務）。沒有架也沒關係：`agf ask --list` 會說明這台電腦沒有閘道，AI 在對話裡自己做就好。

要架的話，需要這些：

- 一個在 `127.0.0.1:4000`、接受 OpenAI 格式請求的服務。作者用 LiteLLM 的容器，選擇、設定與檢查的經過見[這份紀錄](../../studies/research-2026-11/Z4-phase4-gateway.md)。
- 閘道的 key 放在 `~/.config/agf/litellm.key`，權限 600。
- 各家供應商的帳號與 key，由你自己申請。模型名稱要和 `adapters/models.json` 一致；位置或名稱不同時改那個檔。

免費供應商多半會保留送去的內容，有的會拿去改進產品，條款記在 `adapters/models.json`。目前沒有一鍵安裝，這一節也沒有在全新的電腦上照做過。
