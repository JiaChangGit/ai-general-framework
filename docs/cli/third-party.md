# 第三方模組：審查別人的 skill

[回 8 個命令的總覽](../cli.md)

命令是 `agf install module vet`、`approve`、`verify`；選項在 [agf install](install.md)。

```console
python scripts/agf.py install module vet ../some-checkout
python scripts/agf.py install module vet ../some-checkout --apply
python scripts/agf.py install module vet ../some-skills --skill one-skill --name some-skills --apply
python scripts/agf.py install module approve some-module --by 審查者的名字 --apply
python scripts/agf.py install module verify
python scripts/agf.py install update --target ../my-project --module some-module
```

第三方模組是你自己 clone 的 Git checkout，agf 不會替你下載。有兩種：

- 最上層有 `module.json`（必填 `name`、`version`、`summary`、`license`，只能放 skill）、`LICENSE` 與 `skills/<名稱>/SKILL.md`。
- 沒有 `module.json`（多數現成的 skill 專案）：`agf install module vet` 自己找 skill。`.claude-plugin/plugin.json` 寫了 `skills` 就照它；否則找 `skills/<名稱>/`、`skills/<分類>/<名稱>/` 與最上層的 `SKILL.md`。最上層那種只裝 `SKILL.md` 與 `scripts/`、`references/`、`assets/`，README、測試不裝。名稱用 `SKILL.md` 的 `name`；兩份同名而內容相同時當成一份，不同就 BLOCK。`--skill` 只審查、只記錄選到的 skill，`--name` 指定記錄用的模組名稱（預設是外掛設定的 name 或資料夾名），版本記 commit。

授權要在名單裡：MIT、Apache-2.0、BSD、ISC、MPL-2.0、CC0、GPL 家族（含 LGPL、AGPL）。有 `module.json` 時看它宣告的；沒有時讀最上層的授權檔，沒有就讀那個 skill 資料夾自己的。認不出或不在名單就 BLOCK。`agf install module vet`：

- 固定在 checkout 的 HEAD，有未 commit 或未追蹤的檔就拒絕；每個追蹤中的檔都記 SHA-256。
- 檢查授權、`module.json`、每個 `SKILL.md` 是否合乎 Agent Skills 規格；不准 symlink，也不准和框架內建的模組或 skill 同名。
- 跑 Gitleaks 與 Trivy（沒跑、或沒有正常結束就 BLOCK）、Semgrep（沒跑是 WARNING）。掃的是一份拿掉了掃描器設定檔（`.gitleaksignore`、`.semgrepignore`、`.trivyignore` 等）的副本，免得模組替自己關掉掃描；那些設定檔與 `gitleaks:allow`、`nosemgrep` 這類跳過標記都列成 WARNING。
- 列出所有會執行的東西：腳本、執行檔（也看檔頭，沒有副檔名的二進位檔也算）、`package.json`、MCP 與 hook 設定、安裝程式、含 script 的網頁；`SKILL.md` 的 `hooks`、`shell`、`allowed-tools` 欄位與 `` !`命令` `` 行也算，因為宿主會照著執行。另列出看起來會連網的行。安裝只複製 `skills/<名稱>/` 底下的檔，所以只有這些要試跑、要人讀、要核准；放在外面的（評測程式、網站、給其他宿主的外掛檔）合成一筆 INFO 列出來，不試跑。試跑不了的檔依資料夾合成一筆 WARNING。
- 比對每個 skill 宣告的權限（`SKILL.md` 的 `allowed-tools`）和它實際帶的東西：腳本、叫模型執行命令的 bash 區塊或 `` !`命令` ``、連網的行。宣告了卻沒有 `Bash`，又帶了腳本或命令，是 BLOCK；宣告了卻沒有 `Bash`、`WebFetch`、`WebSearch`，又有連網的行，也是 BLOCK。沒有宣告但帶了腳本或命令的，那個 `SKILL.md` 也要人讀過（列在 `to_read`）。這是文字層面的比對，藏起來的行為（例如 base64 編碼後執行）比對不出來。沒有 `module.json` 時，模組的權限（`run_commands`、`network`）照比對到的實際行為記錄，專案的政策檔照這個比對。
- 本機有自己建好的 NVIDIA SkillSpector 映像（`agf-vet/skillspector`，或用 `AGF_SKILLSPECTOR_IMAGE` 指定）時，對每個 skill 要安裝的檔各跑一次（斷網、根目錄唯讀、`--no-llm`）：CRITICAL 是 BLOCK，HIGH 是 WARNING。NVIDIA 沒有發佈能用 digest 固定的映像，所以沒有映像就略過，結果的 `skillspector` 寫明。
- 有 Python 或 shell 腳本時，在斷網、根目錄唯讀、拿掉所有 capability、非 root 的容器裡各跑一次（沒有參數）。Python 腳本在 audit hook 底下跑，記下連網、啟動程式、寫檔：連網是 BLOCK，即使程式把模組名稱拆開藏起來也看得到，往事件管道灌假事件也擠不掉真的連網事件；寫到 `/tmp` 以外與啟動程式是 WARNING；提早結束或逾時是 WARNING，因為沒有看完。腳本再啟動的子程序不在 hook 底下。shell 腳本沒有 hook，只讀它的錯誤訊息，所以一律 WARNING、要人看；檔頭寫 bash 的用 bash 跑。其他種類的執行檔不跑，列為 WARNING，要人看。

只有 INFO 的結果算 PASS。有會執行的東西、或沒宣告權限卻帶了命令時，結果是 `NEEDS_REVIEW`，要有人讀過 `to_read` 列的檔，再用 `agf install module approve` 記下是誰、哪個 commit（agf 無法確認真的有人讀）。`approve --apply` 要有那個 checkout 資料夾的 install 授權（`sudo agf-grant add <checkout> install <時間>`），沒有就退出碼 5、什麼都不記，所以 AI 不能自己核准。安裝時不只看狀態字串：有會執行的東西，就一定要有這個 commit 的核准紀錄。`--apply` 才寫進每個使用者自己的登錄檔 `~/.config/ai-general-framework/registry.json`（Windows 在 `%APPDATA%`；環境變數 `AGF_REGISTRY` 可以指到別處），權限 600。

`agf install exact` 或 `update` 加 `--module 名稱` 才裝第三方模組（內建的 skill 模組也可以用 `--module`，和 `--skill` 一樣）。PASS 直接可裝；WARNING 要加一次 `--accept-warn 名稱`，manifest 會記住；BLOCK、`NEEDS_REVIEW` 或不在登錄裡的，預覽退出碼 5，`--apply` 不寫任何檔、退出碼 5。每次 install、update 與 status 都重新比對 checkout 的 HEAD 與每個檔的雜湊：

- 部署的是雜湊和審查時相同的那些位元組，不是 checkout 之後的樣子。
- 對不上的：install 直接擋下；已經裝了的，`status` 回報 `THIRD_PARTY_FAILED`、退出碼 1，下一次 `update --apply` 把它的檔移除。登錄裡改成別的 commit（重新 vet 過新版）時，`status` 也會提醒要 update。要重新啟用就再 vet 一次。`agf install module verify --apply` 會把對不上的標成 `DISABLED`。
- rollback 也算一次使用：要還原的第三方模組，登錄必須仍然認可那個 commit，否則退出碼 5、什麼都不寫。所以更新到新版之後，不能用 rollback 回到舊版，要重新 vet 舊版。
- lock 記第三方模組的 commit；政策檔也比對第三方模組宣告的權限，rollback 也一樣。

這是篩選，不是保證：Phase 0 的研究查到光靠規則只抓得到一小部分惡意 skill；權限是模組自己宣告的；試跑只看得到沒有參數時跑到的部分。agf 擋不住宿主讀取已經在專案裡的檔，所以「停用」是把檔移除，而不是讓宿主不讀。登錄檔與政策檔都是紀錄，不是鎖：能寫你設定目錄或 `.agf/` 的程式（包括 AI agent）就能改它們；在 Claude Code 上可以把它們加進 guard hook 保護的路徑。

從 S20 以前升級的 copy 模式專案，若用專案內的舊快照執行 `agf install update --apply`，要跑兩次：第一次換掉快照裡的程式，第二次才會產生 `agf-cli.md`。用框架 checkout 執行時一次就好。

常駐規則的 skill 一段只在更新後仍裝有框架 skill 時寫入；只有使用者自己的 skill 或外掛 skill 時不寫。

`status` 也檢查各宿主自己會讀的入口有沒有接到 `.agf/managed/project-rules.md`：Claude Code 看 `CLAUDE.md` 或 `.claude/CLAUDE.md`，沿著 `@` import 往下找，最多五層，程式碼區塊裡的不算；Codex、OpenCode 與 Antigravity 看 `AGENTS.md` 有沒有寫到它。Antigravity 也讀 `GEMINI.md`，但不展開 `@` 開頭的行（agy 1.5.25，2026-12-06 實測），所以 `GEMINI.md` 不另外檢查。沒接上時列在 `warnings`，退出碼不變。框架不改寫既有的入口檔；要每個 session 都載入規則，自己加一行 `@.agf/managed/project-rules.md`。

配置了 Claude Code 時，`status` 另外列出專案上層有自己 Claude Code 設定的目錄（`parent_claude_dirs`，有 `.claude/settings.json`、`.claude/settings.local.json`、`.claude/skills` 或 `CLAUDE.md`；家目錄不算，`~/.claude` 是使用者層級）。從那種目錄啟動的 session，用的是那裡的設定：2026-11-18 用 Claude Code 2.1.325 的無頭 session 實測，專案自己的 `.claude/settings.json`（權限與 hook）沒有載入，專案的 skill 也不在清單裡；從專案目錄啟動時兩者都有。同一天有一個從上層啟動的桌面版 session 列出了子專案的 skill，並註明「處理那個目錄的檔案時適用」；只看過這一次，但 skill 這部分可能依宿主而異。提醒寫在 `launch_notices`，不算 `warnings`，因為專案本身沒有問題。
