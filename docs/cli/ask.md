# agf ask

[回 8 個命令的總覽](../cli.md)

把瑣事交給別家的模型，或請別家審查 commit。

<!-- agf commands: start (written by `python -m agf.commands`; do not edit) -->

## 命令和選項

### `agf ask`

把快查、摘要、核對格式、初審交給量過的模型

`agf ask`

| 選項 | 說明 |
|---|---|
| `--task TASK` | review 審查、summary 摘要、quick-check 快查，或 check 核對（用 --list 看） |
| `--file FILE` | 要送的檔（可以重複）；是私人檔就停止 |
| `--prompt PROMPT` | 指示；或用 --prompt-file |
| `--prompt-file PROMPT_FILE` | 寫著指示的檔 |
| `--root ROOT` | 照哪個專案的資料模式（預設：目前的資料夾） |
| `--model MODEL` | 只用 models.json 裡的這個模型，不照順序 |
| `--no-fallback` | 不要退到 Claude Haiku |
| `--dry-run` | 只檢查資料、顯示順序，不送出 |
| `--timeout TIMEOUT` | 每個模型回答的時間上限，秒（預設 300） |
| `--deadline DEADLINE` | 全部加起來的時間上限，秒；到了就不再試剩下的模型和片段（預設不限） |
| `--split` | 配合 --task review：先請順序上的模型一次看完整個修改；沒有一個答得出來，才切成裝得下的片段送，每段附整個修改的索引；一個功能給一個 --file，只有單一個檔就裝不下時才會切開它 |
| `--index INDEX` | 配合 --split：整個修改裡每個函式的短索引（名稱、檔案、一行用途）；沒給就從檔案產生，只有名稱 |
| `--piece-tokens PIECE_TOKENS` | 配合 --split：一段最多幾個 token（預設：這次可能用到的模型裡最小的上限） |
| `--models MODELS` | 改用另一份 models.json（測試用） |
| `--list` | 顯示工作種類、模型，和今天備援花了多少 |

### `agf ask review`

請 Codex 正式審查一段 commit

`agf ask review --base BASE --intent-file INTENT_FILE`

| 選項 | 說明 |
|---|---|
| `--repo REPO` | Git 專案的資料夾（預設：目前的資料夾） |
| `--base BASE` | 上次審到的 commit；審查它之後的修改 |
| `--head HEAD` | 審查到哪個 commit（預設 HEAD） |
| `--intent-file INTENT_FILE` | 這次修改要做到什麼，一點一點寫，還有要看哪裡 |
| `--looked-at FILE` | 看起來像有金鑰、其實沒有的檔（可以重複） |
| `--looked-at-unchanged` | 這幾個 commit 沒改到的檔也一樣放行；一個專案先看過清單一次 |
| `--model MODEL` | Codex CLI 的哪個模型（預設：帳號的預設） |
| `--effort {low,medium,high}` | 模型思考的力度：low、medium、high |
| `--timeout TIMEOUT` | 整個審查的時間上限，秒（預設 1500） |
| `--out OUT` | 答案也寫進這個檔 |
| `--dry-run` | 檢查全部、顯示要送的指示；不複製也不送出 |

<!-- agf commands: end -->

## 細節和踩過的坑

### 交給免費模型

```console
python scripts/agf.py ask --list
python scripts/agf.py ask --task review --deadline 900 --file change.diff --prompt "列出真正的缺陷，每項附行號與後果"
python scripts/agf.py ask --task review --deadline 900 --split --file guard.diff --file backup.diff --index review-index.md --prompt "列出真正的缺陷，每項附行號與後果"
python scripts/agf.py ask --task summary --file notes/article.md --dry-run
python scripts/agf.py install update --target ../my-project --data-mode commercial --apply
```

`ask` 把機械性的工作交給量過的模型：

- **任務類別**：review（第二意見初審）、summary（摘要）、quick-check（公開 repo 的快查）、check（連結、格式、文件核對）。
- **順序**：寫在 `adapters/models.json`，模型要先用 `evals/models/` 的已知答案題目量過，才能排進去。照順序叫；碰到限速、額度用完、過載或逾時就換下一個。
- **備援**：全部不能用時，退到 Claude Haiku 5.5。每天最多 1 美元，超過就停。每次呼叫前先在使用者設定目錄的 `ask-ledger.jsonl` 記下預留的 0.25 美元（用檔案鎖，同時跑兩個也不會一起過關），結束後改成實際花費；逾時或沒有回報花費時，預留的那筆就留著。`evals/models/run.py` 量 Haiku 時也照這個上限。
- **警告**：結果的 `warnings`（也接在 `summary` 後面）會說明兩種情況，有警告不影響退出碼。
  - review 是由備援的 Claude 回答的：如果改動也是 Claude 寫的，這次就不算另一家的審查。用 `--model` 指名 Claude 時不警告。
  - 閘道沒有回應：順序裡的模型其實一個都沒問到，要先把閘道啟動再重跑。
- **Codex**：經 `ask` 只收公開資料。它的唯讀 sandbox 只擋寫入、不擋讀取，送出的檔裡若藏了指令，可能讓它去讀私人檔。階段的正式審查直接叫 Codex CLI 看 repo，不經過 `ask`。
- **OpenRouter**：只准 `:free` 的模型，不會動到儲值。
- **只收公開資料的模型**：models.json 裡標了 `public_only` 的（例如會記錄提示文字的 preview 模型），碰到專案資料就跳過、換下一個。
- **輸入大小**：models.json 記了上限（`limit`，每次或每分鐘最多多少 token）的模型，估計的輸入超過上限就不送，直接換下一個，並在 attempts 寫明原因。
  - 估計刻意偏高：ASCII 每 3 個字元算 1 個 token，其他字元每個算 1.5 個。2026-12-05 那份 59 KB 的 Rust 與 diff，Groq 算出 16,381 個 token，估計值約多兩成。
  - 只記實際看過的上限。目前只有 Groq 免費方案的 gpt-oss-120b：每分鐘 8,000。
- **逾時**：`--timeout`（預設 300 秒）是每個模型整個回答的期限。以前它只管單次讀取，回答一點一點傳回來時永遠不會逾時：2026-12-05 設了 600 秒，結果等了 20 多分鐘。
- **總期限**：`--deadline`（選用，預設不限）是整個呼叫的期限，所有模型和所有段落加起來。
  - 每個模型最多等到 `--timeout` 和剩下時間兩者中較短的那個。
  - 時間到了以後，還沒試的模型和還沒送的段落都記成「沒有試」；每分鐘只能送一段的等待也算在裡面。
  - 2026-12-06 有一段初審在三個卡住的模型上各等滿 300 秒，所以初審建議用 `--deadline 900`。
- **密碼檢查與 token 數量**：`CLOUDFLARE_MAX_TOKENS = 4096`、`max_tokens: 8000` 這種「token 數量」的設定不算密碼。這裡的 token 是模型計算字數的單位。三個條件要同時成立：
  - 名稱是 token 數量的說法（token 或 tokens 的前一個字是 max、min、num、total、input、output、prompt、completion、context、reasoning 之一，或後一個字是 limit、count、budget、per、max、min、total 之一）。
  - 名稱裡沒有 key、secret、passw、pwd、credential、auth、api、bearer、session、access、refresh、private、cookie。
  - 值是 1 到 7 位的純數字。

  值只有 `true`、`false` 或 `null`（不分大小寫，後面可以有分號或逗號）的行也不算，例如 `vf_token = true;`：這是開關或空值，不會是金鑰。

  其他符合「名稱＝值」規則的行照樣當成密碼，同一個檔只要有一行是，整個檔就不送。
- **分段初審**（`--split`，只用在 review）：改動太大、可能送不進某些模型時用。
  - **先整份送**：先照順序把整個改動送出去，順序裡只要有模型收下並回答（例如上下文很大的 Gemini 3.5 Flash），就不分段。順序裡的模型都沒有回答，才切成幾段，每段再照順序送。分段之前，段落大小和索引會先算好，設定有錯就整個呼叫停下，什麼都不送。這是 2026-12-12 照 [Z9](../../studies/research-2026-11/Z9-split-index.md) 的建議改的：分段時，模型容易把別段的函式當成不存在。
  - **每段多大**：不超過可用模型中最小的上限，也可以用 `--piece-tokens` 指定。
  - **怎麼切**：整個檔放得下就不切。放不下的 diff 先依檔案切，再依 hunk 切（hunk 是 diff 裡以 `@@` 開頭的一段修改），每段都重複那個檔的檔頭；其他文字依最外層的區塊切。先依功能把 diff 分成幾個檔、每個檔一個 `--file`，切出來的段落就會跟功能對齊。
  - **索引**：每段都附上整個改動的函式索引，並要求模型只回報這一段裡看得到的程式碼。`--index` 可以帶自己寫的索引（名稱、檔案、一句用途）；沒給的話會從 diff 自動產生，只有檔名和函式名。
  - **送的速度**：每分鐘有上限的模型，一分鐘只送一段。
  - **回報**：寫明分成幾段、每段由哪個模型回答。用這些意見時，要對照完整的改動再判斷，並在審查報告寫明初審是分段做的。2026-12-05 的 Raft 審查分段送出時沒有附索引，約 85 條意見沒有一條成立，多半是把別段的函式當成不存在。

**送出前的資料分級**：

- **私人**：一律不送，整個呼叫退出碼 5。要送的內容（檔與 `--prompt`）先用下面的規則看，再用釘住版本的 Gitleaks 在斷網的容器裡掃一次（2026-12-15 起），兩個都過才送：十二種服務的假金鑰，下面的規則抓到 8 種，Gitleaks 抓到 11 種，兩者合起來全部抓到。沒有 Docker 或映像檔時只靠下面的規則，結果的 `secret_scan` 會寫明。包括：
  - 金鑰、憑證與環境檔（`.env*`、`*.env`、`.envrc`、`*.key`、`*.pem`、`id_rsa*`、檔名有 credential、secret 或 password 的）。
  - 家目錄下所有以 `.` 開頭的檔與資料夾（`.ssh`、`.claude`、`.config`、`.bash_history`、`.gitconfig`、`.codex` 等），以及 `/proc`、`/etc` 這類系統路徑。
  - 內容裡看起來像金鑰或密碼的字串，包括 `API_KEY=...`、`password: ...` 這種沒加引號的設定行；`password = getpass()` 這種執行時才讀的不算。
  - 二進位或不是 UTF-8 的檔（例如 UTF-16），因為沒辦法檢查。
  - 沒有寫在設定名稱後面的登入資料：JSON Web Token、`Bearer` token、網址裡的密碼（`user:password` 這類範例字樣除外）、Slack 與 Discord 的 webhook，以及一行中間的 `api_key = 長字串`。
  - 還沒公開的檔裡的個人資料：e-mail（`example.com`、`.invalid` 這類保留給範例的網域與 `git@主機` 除外）、電話（台灣手機與 `+` 開頭的國際號碼）、台灣身分證字號與信用卡號。身分證字號與卡號要通過檢查碼，一般的長數字不算。姓名、地址、客戶名單沒有固定的形狀，**認不出來**，所以「沒擋下」不代表沒有個資。
  - 不在這次呼叫的專案裡、又沒公開的檔。
- **公開**：已追蹤、沒改過、和 origin 的遠端分支上是同一份，而且 origin 是公開的 repo。追蹤的是本機分支或另一個 remote（例如私人的 fork）都不算。repo 是否公開用 `gh api` 查，快取一天。
- **專案**：其他檔，以及 `--prompt` 的文字。

**專案的資料模式**記在 manifest 的 `data_mode`，由 `agf install exact/update --data-mode` 設定。`ask` 從 `--root` 往上找最近的 `.agf/manifest.json`；送出的檔分屬不同專案時，取最嚴的模式。manifest 沒寫模式、讀不懂或寫了別的值時，當成 `off`；完全不在 agf 專案裡時，當成 `personal`，結果會寫 `"data_mode_from": "default"`，並提醒商用產品要改用 commercial。

- `personal`：公開與專案資料可以送 models.json 裡的任何模型。新專案沒指定時用這個，`agf install` 會特別寫明，並提醒商用產品加 `--data-mode commercial`。替使用者安裝時，先問這個專案是不是商用產品：程式分辨不出來。
- `commercial`：外部模型只收公開資料，專案資料只給 Claude（Haiku 備援）。專案規則另外多一句：用到任何第三方的程式碼、套件、素材、模型或資料集之前，先列出它的授權與商用義務，請使用者確認（2026-12-15 起）。
- `off`：什麼都不送。之後 AI 自己加裝 `other-models` 也不會打開它，只有你寫 `--data-mode` 才會變。

personal 與 commercial 都會裝 `other-models` 這一包，常駐規則多一句「機械性的工作先用 `agf ask`」。這個模組宣告了 `network`、`run_commands`、`read_secrets` 權限：政策檔擋這些權限時，要用 `--data-mode off` 配置。

閘道的 key 從權限 600 的檔讀，別人讀得到時拒絕。專案的事件紀錄只記任務、模型、成敗、資料等級與 token 數，不記送出的內容。`--list` 列出任務、模型、量測結果、今天的備援花費、這台電腦有沒有閘道的 key，以及閘道連不連得上。沒有架閘道時它會直說這個命令可以不用；要架，見[安裝說明](../setup.md)。

OpenCode 與 Codex 開新 session 時讀的是 AGENTS.md。新配置的專案，框架產生的 AGENTS.md 會指到最新的交接；你自己寫的 AGENTS.md 不會被改寫，沒有指到交接檔時，`agf install status` 的 `handoff_notices` 會提醒。

### 請另一家的模型正式審查

```console
python scripts/agf.py ask review --base 上次審過的commit --intent-file intent.md --out review.md
```

`agf ask --task review` 是便宜的初審，只看得到送出去的檔。`agf ask review` 是正式審查：請 Codex CLI 自己讀 `--base` 之後的 commit，也可以執行程式和測試。

- **它拿到的是乾淨的複本**：只有從 `--base` 到 `--head` 的 commit，沒有更早的歷史、別的分支、作者的名字和 email、被 Git 忽略的檔，也沒有還沒 commit 的修改（結果的 `uncommitted_not_reviewed` 是有幾個檔沒審到）。複本用完就刪，它改不到你的專案，也不能連網路。
- **擋不住的**：它的沙箱仍然讀得到這台電腦上的其他檔案。結果的 `outside` 列出它的命令提到哪些複本以外的路徑；只看命令的文字，程式裡面自己開的檔看不到；`../` 開頭的路徑從複本最上層算。submodule 的內容不在複本裡，有改到的列在 `submodules_not_reviewed`。
- **怎樣才算審過**：執行失敗、逾時、中途停掉、沒有執行過任何命令，或沒有寫回答，都回 `NOT_A_REVIEW`、退出碼 1。
- **什麼不送**：資料模式不是 `personal` 的專案；要審的 commit 裡有檔名像金鑰的檔；改到的檔或 commit 訊息看起來有密碼，或檔裡有個人資料（會列出哪個 commit、第幾行）。後來的 commit 刪掉了也算，因為歷史裡還讀得到。看過確定不是真的，才加 `--looked-at 那個檔`。這些 commit 沒改到的檔也看，第一次用在一個專案時會一次全部列出來；看過之後加 `--looked-at-unchanged`，以後只看改到的檔。
- **`--intent-file`**：逐點寫這次改動要做到什麼、最該檢查哪裡。`--dry-run` 只檢查並列出要送的文字。
