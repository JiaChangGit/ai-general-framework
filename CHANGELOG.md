# 修改紀錄

每一輪寫：改了什麼、為什麼、怎麼驗證、還沒驗證什麼。細節在各 commit 的訊息與 [studies/records/verification.md](studies/records/verification.md)。

## 2026-12-26：別人做得好的就換過去，沒用到的拿掉

使用者定的原則：有可替代的，就不用留。

**換掉的**

| 原本自己寫的 | 換成 | 還留著什麼 | 驗證 |
|---|---|---|---|
| `agf make page`：把一份文字檔變成單一網頁，圖用座標畫 | [VitePress](https://vitepress.dev/) 做網頁，[D2](https://d2lang.com/) 畫圖；教材是一個資料夾的 Markdown | 拿 PDF 核對每一個出處（章節、頁碼、圖表、原文） | `tests/test_pages.py`；範例在電腦寬度、手機寬度、亮色、暗色、不開伺服器直接打開，各看過一次 |
| `agf make page site` 的爬蟲 | [lychee](https://lychee.cli.rs/) | 列出沒有別頁連到的頁；沒有讀完就說沒讀完 | `tests/test_web.py`；真的網站 277 頁、13,297 個連結，65 秒，沒有斷的 |
| `agf install module vet` 檢查 SKILL.md 格式的部分 | 規格作者的 [skills-ref](https://github.com/agentskills/agentskills) | 一條它會漏掉的：設定中間藏了 `---`，後面的設定就沒有人檢查 | `tests/test_skillspec.py`、`tests/test_thirdparty.py` |

別人的工具在第一次用到時才下載（`agf/outside.py`）：版本固定，和 `adapters/tools.json` 的雜湊一樣才留下，放在 `~/.local/share/agf/tools`。npm 的 141 個套件由 lock 檔固定，不執行它們的安裝程式。`agf check alerts` 每天也會查這些工具和套件，2026-12-26 沒有已知漏洞。

換了以後不一樣的地方：

- 教學頁不再是一個檔，是一個資料夾。要不開伺服器直接打開，用 `--base ./`，所有章節要在同一層。
- 舊的教材格式、短版（`--edition`）、`series.json` 的限制、檢查圖上的字有沒有疊在一起，都沒有了。D2 自己排位置，不會疊。
- 檢查上線的網站時，照它的 `sitemap.xml` 讀每一頁；沒有這個檔就只讀開頭那一頁，並回 `INCOMPLETE`。
- SKILL.md 的設定用一行式的 YAML（`[a, b]`、`{}`）會被擋下，因為官方的檢查不接受。
- VitePress 用的是 2.0 的測試版：正式版 1.6.4 綁著有已知漏洞的舊套件。

**拿掉的**

| 拿掉的 | 哪一種 | 改用 |
|---|---|---|
| `agf read bytes`、`bits`、`dump` | 沒用過 | `xxd`、`readelf`、`objdump` |
| `agf make diagram validate`、`render`、`transitions`、`trace` | 沒用過 | mermaid-cli 的 `mmdc`；`agf make diagram` 產生圖源的部分留著 |
| `agf make natural vote`、`tally`（盲選投票） | 用過但沒幫助：分數和使用者的感覺對不上 | 兩個版本直接給使用者看 |
| `agf check bug`（修錯前後的證明） | 用過但沒幫助：比了 18 對，沒有修對更多，還比較慢 | [修錯](docs/debugging.md)的四步；說「修好了」時問一次的提醒留著 |

打舊的命令會告訴你改用什麼。`agf/` 少了約 1,500 行。

守衛有一個改變：專案裡如果還是舊的 AGF，`agf check bug` 的 `--fixed` 和 `--tests` 現在會被擋下，因為它們會執行守衛看不到的命令。直接跑程式和測試就好，或把那個專案的 AGF 更新。

審查：Claude Sonnet 5.6 的子代理看了守衛、下載、做網頁、找連結、檢查別人的 skill 五個部分，找到 9 項，都改了，每一項都有測試；改過的地方沒有再請別人看。嚴重的三項：

- `agf make page --out` 只要看到 `index.html` 就當成做好的網站，會清空別人的專案。現在只清 VitePress 自己做的。
- 別人的 SKILL.md 把設定縮排，或用特別的寫法，就能藏住會自動執行的 `hooks`。現在這樣寫的一律擋下。
- 守衛一度放行舊版 AGF 的 `--tests "git push"`。

驗證：Linux 整套 1,310 個測試，0 失敗、7 個跳過；Windows 整套 1,310 個測試，0 失敗、180 個跳過。守衛的新舊版用約一萬八千種組合寫法和一萬八千個以前的命令比過，沒有多放行任何一種。拿 anthropics/skills 的兩個 skill 走過一次完整審查。找連結的規模測試是在審查修改之前跑的。macOS 和 ARM 沒有試。

## 2026-12-26：使用者在 Kali 試裝以後改的

他用公開版走完五步：安裝、做一件小事、移除，都成功。改的是他看到的和試的時候發現的問題。

| 修改 | 為什麼 | 驗證 |
|---|---|---|
| 裝完會列出兩件現在就能請 AI 做的事，以及你會看到什麼；第二件照專案的種類選 | 他裝完不知道有什麼用 | `tests/test_install.py`；假的家目錄裡裝一次，看過畫面 |
| 移除的畫面改成白話，說拿掉幾個檔、留下哪些、備份在哪 | 原本是英文，而且沒說留下什麼 | 測試；同上 |
| 移除時一起拿掉記錄步驟的 hook 自己用的檔（`.agf/steps/`）；你的工作紀錄留著、列出名字，並提醒 Git 以後看得到它們 | 他移除以後，專案裡多了一個沒人提過的 `.agf` | 測試；同上 |
| 安裝、移除、接守衛的畫面有中文和英文。電腦不是中文、你也沒說過時，第一次問一次，之後都照著 | 試的那台是英文系統，用的人讀中文；別人可能讀不懂中文 | 測試：英文畫面裡不能有任何中文字 |
| README：Windows 改成 `install.ps1` 那一行；加上「常見問題」 | 舊的那一行要先有 Python；第二個專案貼同一行會停下來 | 兩行命令前一節已經實際執行過 |

這一節的修改風險低，只跑測試，沒有請別的模型審。

## 2026-12-26：好安裝，先做不用等使用者試的部分

四個方向的第四個。使用者會自己在 Kali 試裝，README 和畫面的文字等他試完才改；這裡是他一個人試不到的部分。

| 修改 | 為什麼 | 驗證 |
|---|---|---|
| `install.ps1`：Windows 沒有 Python 也能一行裝好，用固定版本的 uv 準備 Python 3.13，只放在 `.tools/`，不動登錄檔 | 使用者選的 | Windows 11 上把 Python 藏起來，在真的主控台裡裝、再裝一次、移除 |
| `scripts/agf.ps1` 會真的啟動找到的 Python | 新的 Windows 上 `python` 是通往 Microsoft Store 的捷徑，找得到但不能用 | 測試（只在 Windows 跑） |
| `install.sh`、`install.ps1` 先看資料夾在不在，再下載；連不上 GitHub 時說清楚停在哪裡 | 以前下載完才說資料夾打錯 | 測試 |
| `agf install guard`：接上、檢查、拿掉守衛。先備份，只加自己那一段；寫完當場拿一句推送的命令給它看，沒擋下就改回原樣 | 以前要自己貼設定，貼錯了不會有人說 | `tests/test_connect.py`；假的家目錄裡接 Codex 和 Claude Code 各一次 |
| 第一次安裝時問一次要不要接守衛；AI 替人安裝時不接，把問題帶回來 | 使用者選的 | 測試 |
| 守衛會看 Claude Code 在 Windows 用的 PowerShell 工具 | **以前完全沒看**，在 Windows 上直接推送會過去 | `tests/test_windows_start.py`；Windows 上真的 Claude Code 沒有試 |
| 守衛啟動不了時擋下，不再放行（`onFailure: "block"`，Claude Code 2.1.295 起）；外掛自己找 Python，找不到就說明原因 | 新電腦沒有 `python3` 時，外掛的守衛等於不在，也沒有人知道 | 測試 |
| 守衛一律擋下 `agf install guard --remove` | 拿掉守衛只能由使用者做 | 測試 |
| `agf start pack`、`agf start unpack`：喜好、習慣、交接、筆記打包成一個檔；像金鑰的檔不放，已經有的檔不蓋掉 | 使用者選的 | `tests/test_carry.py` |
| 沒有 AI 工具時，列出四家的官方安裝命令和要不要付費 | 只有 AGF 沒有作用 | 測試；命令 2026-12-26 對過各家網頁，沒有實際執行 |
| 測試改用假的家目錄 | 這一輪的一個測試改到使用者真的設定檔，加了一段守衛；備份還在 | 跑完整套以後，真的設定檔沒有變 |

另外在 Debian 13、Ubuntu 24.04、Kali、Alpine、Fedora 45 的容器裡，用公開版從安裝走到移除，都通過；macOS 和 ARM 沒有試。

審查：Claude Sonnet 5.6 的子代理看了守衛、接守衛的命令、安裝和打包，找到 12 項，都改了，每一項都有測試；改過的地方沒有再請別人看。影響比較大的四項：重新接守衛時會丟掉使用者要保護的資料夾；PowerShell 的註解或訊息裡有一個撇號，後面那一行就看不到，或把一句話當成命令；先 `cd` 再刪、路徑放在變數裡、`Get-ChildItem … | Remove-Item`，都過得去；別人做的假打包檔可以寫進家目錄裡用點開頭的資料夾。

## 2026-12-26：整套修錯做法改成想用才用

和「不用它」比了 18 對：沒有修對更多，比較慢，還有一次因此沒修（[紀錄](studies/records/bug-compare-2026-12-26.md)）。

| 修改 | 為什麼 | 驗證 |
|---|---|---|
| 新對話的開頭不再叫 AI 先跑 `agf check bug`；命令留著，[修錯](docs/debugging.md)寫什麼時候值得用 | 使用者事先選的：沒有差別就只留提醒 | 比較的結果；測試 |
| 說「修好了」時只問是怎麼知道的；`agf check run` 在現在的檔案上通過就不問 | 模型本來就會驗證，不用照工具的順序再做一遍 | 測試；叫 Claude Code 和 Codex 不驗證就說修好了，各一次，都改口說「改了，還沒驗證」 |
| 提醒不再說可以把修改收回，改說舊版另外複製一份 | 有一個 AI 因此拆掉對的修正，剛好在那時中斷 | 測試 |
| 重現不出來時，改說程式裡看得出原因就修，並告訴使用者沒看到它出錯 | 有一個 AI 照舊的句子停手，什麼都沒改 | 只改了文字 |
| `agf check run` 時間到時，交接頁寫「時間到，沒有跑完」，不寫「沒有通過」 | 兩次的 AI 都要另外解釋 | 測試 |
| 守衛也檢查 `--tests` 裡的命令，和 `--fixed` 要重跑的那些已經存起來的命令，用的是你自己的守衛設定 | 以前只由 AGF 用預設設定檢查，寫得進你保護的資料夾 | 測試 |
| 命令用反斜線換行時，守衛照 shell 的讀法接起來再看 | 以前把 `git` 和 `push` 拆成兩行就看不出來；這個洞在這一輪以前就有 | 測試 |
| `agf check bug`：檢查沒跑滿次數不算乾淨；程式本來就該拒絕時用 `--exits` 說明；測試在命令的資料夾執行；像金鑰的輸出不留；輸出超過 20 MB 就停；紀錄可能是別人放的、或指到專案外面時不執行；壞掉的紀錄不影響交接頁 | 審查找到的 | 每一項一個測試 |
| OpenCode：問過「修好了」以後，漏記交接也會提醒；找 Python 時不看專案的資料夾 | 審查找到的 | 測試；Windows 上的 OpenCode 沒有試 |

審查：Claude Sonnet 5.6 的子代理看了守衛、`agf/bugs.py` 和 OpenCode 外掛，找到的 12 項和一個舊洞都改了；改過的地方沒有再請別人看。還留著一項：OpenCode 分不出一段話後面還有沒有要做的事，所以可能在做到一半時就問「怎麼知道修好了」。

## 2026-12-25：沒有證明，就不能說「修好了」

四個方向的第三個。三家的模型在一個真的專案上試過（[紀錄](studies/records/bug-proof-2026-12-25.md)）；隔天和「不用它」比過，見上面。使用者最困擾的是 AI 說修好了，其實沒有。以前教 AI 怎麼除錯的 skill 量過沒有比不裝好，已經拿掉，所以這次由程式留證據，不只靠文字。

| 修改 | 為什麼 | 驗證 |
|---|---|---|
| 新命令 `agf check bug`：改以前要看到它出錯；改完同一個命令再跑、專案的測試也過、寫得出原因，才記成修好 | 「修好了」由程式說 | `tests/test_bugs.py` |
| 偶爾才出現的錯，要多一個每次都看得到它的檢查，而且在修改以前登記；沒有就最多到「還沒證明」 | 第一版只看連續通過幾次。把空檔縮短、什麼都沒修，它也說修好了 | 小程式實測：假修正第 1 次就被 TSan 抓到，加鎖才過 |
| 猜錯兩個原因以後，要先有新線索才能再試；找不到就記成「先擋住，沒有修好」 | 使用者選的 | 測試 |
| 教學內容寫錯：對照規格原文，每個檔都沒有那句話才算修好 | 使用者選的測試題目之一 | 三家都改對一份真教材裡的兩處；只改一處時程式說還沒好 |
| 交接頁列出還沒修好的錯；三家的 hook 在結束前提醒，Claude Code 和 Codex 說「修好了」卻沒有證明時也會問 | 換對話、換一家也一樣 | 叫 AI 不要驗證、直接說修好了：Claude Code 和 Codex 都被問到，都改口說還沒修好。Antigravity 拿不到最後那段話，沒有這一項，這題也沒試 |
| 守衛認得 `agf check bug -- 命令`；存起來的命令重跑以前再給守衛看一次 | 不然 `git push` 可以從這裡過去 | 測試 |
| OpenCode 也有了：新對話拿到交接頁、等使用者點頭、說「修好了」卻沒證明時會被問 | 使用者要的；它沒有結束前的 hook，所以外掛在那段話講完的當下就問 | 真的 OpenCode 1.19.6 各試一次：一個模型說了「修好了」就被問，另一個讀到交接頁的說明，自己就說還沒驗證；測試 |
| 專案裡沒有的命令（例如照抄範例的 `make test`）不再算「看到出錯」 | 小模型真的這樣做，被記成看到了 | 測試 |
| 看到失敗以後，先把輸出給 AI 看，請它比對是不是使用者說的那個錯；弄錯的紀錄用 `--drop` 撤回 | Codex 的沙箱讓程式一啟動就停，30 次都失敗，被記成那個偶爾才出現的錯 | 測試 |
| 測試沒過以後換了別的測試，紀錄會寫出來；`--tests` 裡接兩個命令會先拒絕；只有別的測試沒過時，同一個原因可以再試 | 都是 Codex 試的時候碰到的：它換成搜尋自己剛寫的句子，那一定會過 | 測試 |
| [修錯](docs/debugging.md)的指引：TSan、ASan、兩個程式共用記憶體時怎麼辦 | TSan 看不到兩個程式之間的錯，100 次抓到 0 次 | 每個做法都在這台電腦量過 |
| GitHub 上 Windows 3.13 沒過的守衛計時測試，改成量夠久 | Windows 的時鐘 15.6 毫秒才跳一格，短的那次量成 0 | 模擬同樣的時鐘、慢 3 倍：舊的 10 次錯 2 次，新的 5 次都過；GitHub 上還沒重跑 |

**沒有採用的**：rr（把一次執行錄下來重播）。這台電腦的 AMD Zen 要用 root 改 CPU 設定它才可靠，兩個執行緒的錄影 8 次重播都失敗。

## 2026-12-25：換一個對話、換一家 AI，接著做得下去

四個方向的第二個。使用者最常重講的是「上次做到哪」和「我要什麼樣子」。以前只有一條規則請 AI 把決定寫下來，12 次只有 3 次做到。

| 修改 | 為什麼 | 驗證 |
|---|---|---|
| 新命令 `agf start step`：每做完一步記一次，改寫交接檔的「現在」（停在哪、接著做什麼、在等使用者什麼、為什麼這樣決定）。改了哪些檔、最後一次檢查有沒有過，由程式查 | 原本的 `agf start handoff` 只會一直往後加，接手的人要整份讀完 | `tests/test_steps.py`；記 40 步，那一頁長度不變 |
| 同一支 hook（工具在固定時機自動執行的小程式）接 Claude Code、Codex、Antigravity：新對話一開始就拿到那一頁；改了檔案卻沒記，結束前提醒一次 | 使用者要的：換別家的模型也要記得這樣做 | 三家在一個公開專案上真的輪流換手（[紀錄](studies/records/takeover-2026-12-25.md)）；每種情況一次 |
| 新對話先說三行、等使用者點頭。第一輪只能看檔案，由程式擋 | 使用者選的。只用文字說，Codex 兩次都直接做下去 | 三家實測；測試 |
| 使用者的喜好清單（`likes.md`，放在個人設定的資料夾）安裝時帶進每個專案，做成品前先讀。AI 的檔會進 Git 的專案不帶 | 使用者要每一家的模型都讀得到 | 測試；Codex 接手時自己讀了試用的假清單，另外兩家沒有確認 |
| `agf check run` 留下最後一次檢查的結果，給上面那一頁用 | 「測試過了」由程式說，不靠 AI 自己說 | 測試 |

**沒有採用的**：Beads（替 AI 記待辦的開源工具，29.8k 星）。資料很穩，但新對話讀到的是它自己的說明，看不到上次的決定；資料要有它才讀得到（[紀錄](studies/records/beads-trial-2026-12-25.md)）。其他幾個把對話搬到另一家的工具都是小專案，只查過，沒有試。

**更新已經裝好的專案時會多出**：`.claude/settings.json`、`.codex/hooks.json`、`.agents/hooks.json`（原本就有的不改，結果會列出要加的那一段）。不想要：在 `.agf/steps.json` 寫 `{"hooks": "off"}`。Codex 第一次會問要不要信任這個 hook，信任以前不會提醒，也不會等點頭。

**審查**：Claude Sonnet 5.6 審了 `b33d4f3` 到 `ace68c3` 的守衛修正和這一輪的 hook，一次。守衛沒有找到問題。hook 找到 12 項，都改了，各有測試；改完的部分沒有再審。比較重要的：

- 交接檔有被 Git 追蹤時，那一頁可能寫進會公開的檔。現在寫之前先查，會公開就換地方或不寫。
- 文字裡提到那一頁的記號，下一次改寫會連中間的內容一起刪掉。現在只認單獨一行的記號。
- AGF 裝在 repository 的子資料夾時，看不到改了哪些檔。
- 「只能看檔案」原本放行 `sed -i`、`./scripts/test`，又擋住 `grep "a|b"`。現在照引號拆開命令再判斷。
- 使用者或 Claude Code 改過 `.claude/settings.json` 以後，AGF 再也不能更新。現在那個檔改算使用者的。

**沒有做的**：使用者在第一輪按 Esc 中斷，再回一句「好」時，AI 會多說一次三行才動手；兩個對話同時開在一個資料夾時，分不出檔案是誰改的，提醒文字有說明。

## 2026-12-25：兩個守衛放在一起比；寫作指引只剩兩件事；每次都讀的規則少三成；量了「沒裝、改前、改後」

瘦身的第四輪，也是第一個方向的最後一輪。

| 修改 | 為什麼 | 驗證 |
|---|---|---|
| 同一批 864 種寫法，讓 AGF 的守衛和 CC Safety Net 各判一次，把「誰擋什麼」寫進 [delivery](docs/delivery.md)；`agf check tools` 說出 Claude Code 少裝了哪一個 | 兩個都裝著，沒有人知道重疊多少。結果：推送只有 AGF 擋，清掉磁碟和讀金鑰只有 CC 擋，丟掉 Git 裡還沒存的工作兩個都擋 | `evals/guard_side_by_side.py` 可以重跑 |
| 重疊的那一塊**兩個都留** | 省下的只有每個命令 0.3 毫秒，另一個守衛壞掉時卻沒有人擋 | 同上 |
| 新範本 `agf install template cc-safety-net-policy`：AI 讀不到 `~/.config/agf` 的金鑰，被擋時告訴它改用 `agf safe git` | 那個資料夾原本兩個守衛都不擋 | 用 CC Safety Net 自己的檢查跑過，在另外的資料夾試過 |
| 守衛讀長命令的時間不再跟長度的平方成長；8 秒內判不完就擋。超過 4,000 個字元的命令交給另一個程序判，時間到可以真的停掉它 | GitHub 的 Windows 測試失敗，是因為 28 KB 的命令要判 1.7 秒以上。Claude Code 等 10 秒沒有答案就會放行 | 新測試；真的啟動守衛跑過 9 種長命令，最久 8.1 秒 |
| 守衛檢查 `pwsh -c`、`powershell -Command`、`cmd /c` 後面的命令；看不懂的編碼命令直接擋 | 審查找到的，其中一種以前擋得住 | 測試；以前真的執行過的 17,371 個命令，新舊判斷都相同 |
| 寫作指引從兩份變一份，只剩「不亂加內容」和「從情境開始，用白話」；長篇小說的做法搬到創作那一包 | 使用者最在意的兩件事 | 見下面的量測 |
| `agf make natural` 不再打分數，只指出重複的句型、太整齊的節奏、念錯的字；程式從 75 KB 變 22 KB | 盲選時分數猜不中使用者的喜好，照分數改寫的三篇都被認為更像 AI | 測試 |
| 每次都讀的規則從 4.0 KB 變 2.8 KB。留下：先問再動、把之後的決定寫下來、安全和授權、使用者的習慣。其餘搬到「別家的模型」那一包 | 每個專案、每次對話都要付這些 token | 見下面的量測 |
| `agf check alerts`：有安裝授權時，叫 AI 直接換成安全的版本，換完告訴使用者；沒有授權就停用並準備好。只換到出來滿一週、有名字的版本，而且授權要是那個資料夾的 | 使用者決定的；後兩個條件是審查找到的 | 測試 |
| LiteLLM 換成 1.112.9；兩個已經下架的免費模型從順序裡拿掉 | 1.111.0 有嚴重漏洞 | 簽章核對過、啟動過一次、問過四個免費模型 |
| 每一包的每份指引各寫一行「什麼時候要讀」，韌體和網站的條件改窄 | 量測發現：寫一個 C 檔也去讀 GDB 和 PDF 工具的說明，花了錢，成品沒有比較好 | 測試；改了以後**沒有再量** |

**量測**：沒裝、改前、改後三組，三類工作共九題，各三次，Opus 5.6，14.8 美元的 Pro 額度（[紀錄](studies/records/three-kinds-2026-12-25.md)）。

- 新的寫作指引有用，留下：兩個 Sonnet 盲評，改後對沒裝 16 勝 1 平 1 負，對改前 16 勝 2 平 0 負。
- 縮短後的規則留下：「先問再動」和「記得之後的決定」都是滿分，和改前一樣；沒裝的時候 21 分拿 13 分。
- **沒有比較省**：每題花費是沒裝的 1.6 倍，和改前一樣。這一項目標沒有達到。
- 韌體和網站的題目三組都滿分，這兩包在短題目上看不到幫助，所以維持選裝。

**拿掉的**：`docs/writing-short.md`、`agf make natural learn`、`--reference`、`--kind`、`adapters/natural.json`。

**審查**：Claude Sonnet 5.6 審 `0b14b3f` 到 `b33d4f3` 的守衛、授權、資安消息（和寫程式的是同一家）。8 項（高 3、中 3、低 2），全部重現過、全部改了，都有測試。改的時候另外發現：短命令也有判很久的寫法（4,000 個字元要 12 秒），所以原本的計時器也留著。改好的部分沒有再審一次。

**測試**：Linux 和 Windows 的完整測試都沒有失敗。守衛新舊版比對：18,299 種組合、17,371 個以前真的執行過的命令，沒有一個是新版多放過的。

## 2026-12-25：31 個命令變成 8 個，每一家的 AI 都要用得對；追蹤工具的資安消息

瘦身的第三輪。使用者幾乎不自己打命令，都交給 AI，所以標準是：**AI 只讀專案裡那一份短說明，第一次就寫對**。

| 修改 | 為什麼 | 驗證 |
|---|---|---|
| 31 個命令收成 8 組：`install`、`start`、`check`、`ask`、`safe`、`read`、`make`、`limits`。名字只寫在 `agf/commands.py` 一張表，命令列、說明、文件、專案裡的短說明都從它產生 | 名字太多，AI 常常猜錯；同一件事寫在四個地方，會漏改 | `tests/test_commands.py`。舊名字照樣能用，結果多一欄 `renamed` 寫新名字；對照表在這一節最後 |
| 請各家的 AI 寫 10 件小事的命令，用真的程式判斷對不對 | 使用者要求：別家的模型也要看得懂 | 第一次就全對的：Codex、Gemini Helium（Medium）。Claude Haiku 只對 4 題，免費的 Nemotron 6 題，Gemini Helium（Low）9 題；照下一列改了以後是 10、9、10 題。每種只做一到三次。另外請 Codex 和 Haiku 真的執行四件事，都做對。DeepSeek 免費版兩次都在 100 秒內沒有回答，不算 |
| 指定專案的寫法統一：每個命令都收 `--root`，也收 `--target`、`--repo`、`--cwd`，不寫就是目前的資料夾；`start handoff` 就是留交接；`--host` 也收 `antigravity`；短說明替每個命令寫幾個字 | Haiku 錯的 6 題，有 4 題是同一件事：每個命令要的選項名字不同 | 每個命令、四種寫法都有測試 |
| 說明跟著電腦的語言，中文或英文；`docs/cli.md` 只剩一頁總覽，每一組另有一頁，選項表由程式產生 | 使用者選的。原本一頁 60 KB | 每個選項兩種語言都要有說明，少一個測試就失敗；文件過期時 `agf check package` 不通過 |
| 新的 `agf check alerts`：查 AGF 用到的第三方工具有沒有資安消息，分出「被放了惡意程式」和「一般漏洞」，建議更新或退回哪一版、列出要改的行；加 `--target` 也查專案的套件 | 使用者要的：快速知道，快速更新或退版 | `tests/test_alerts.py`；實際查過，認得出 LiteLLM 1.82.8 和 1.107.0 被放了惡意程式。**查到我們固定的 LiteLLM 1.111.0 有一週前公布的嚴重漏洞**，OSV.dev 還沒有，只有它自己的 GitHub 頁面有，所以兩邊都查 |
| `agf ask` 用閘道之前，一天查一次閘道的程式；中毒就不送；商用專案有重大漏洞或查不到時也不送。每天早上 GitHub 也查一次 | 同上 | 測試；GitHub 的那一份還沒實際跑過，推上去才會開始 |
| 資料模式預設改回「可以送」，安裝時特別寫明；商用專案更嚴格 | 使用者決定的。上一輪改成預設不送 | `tests/test_install.py`；AI 自己加裝一包時，仍然不能把人選的「都不送」或「商用」改鬆 |
| 守衛看得懂新名字，也看得懂 `agf.sh`、`agf.ps1` | 上一輪加了 `agf.sh`，用它啟動的 `git push` 守衛沒有看到。還沒公開過 | 守衛測試；以前真的執行過的 16,924 個命令，新舊判斷不同的只有 3 個，都是本來就該放行的 |
| 守衛：`--a`（`--apply` 的縮寫）也算 | 原本只認四個字以上的縮寫 | 1 個測試 |
| `agf start` 列出沒有裝 AGF 的專案；`docs/practices.md` 加一條：需要 root 的事不要先試 | 有一輪整輪做完才發現那個專案沒裝 | 1 個測試；第二項是文字 |
| `agf ask`：答案寫到一半被截斷，算失敗，改問下一個模型 | 原本當成完整的答案送回來 | 1 個測試 |

**試過、不採用**：LiteLLM 自己的分流。在沒有網路的容器裡放六個假的模型：出錯、額度用完、太慢時它會換下一個，但空白和被截斷的答案都當成功，壞掉的那個每次都重問。先後順序和「什麼資料能給誰」留在 AGF，LiteLLM 只負責連線。

**審查**：Claude Sonnet 5.6 審 `672668e` 到 `0b14b3f` 的守衛、資安消息、資料模式（和寫程式的是同一家）。9 項（高 2、中 5、低 2），每項都附重現方法，逐項對過程式，全部成立、全部改了，也都有測試。

- 最重要的兩項都在守衛，都還沒公開過：`bash -c '…'` 裡的字剛好用 `/agf` 結尾時，裡面的命令沒有檢查；這一輪新加的 `--root .` 讓守衛把那個點當成要執行的命令。
- 第二項加的測試會核對每一個帶值的選項，當場又抓到一個審查沒看到的：`agf limits run --battery`。
- `check alerts`：看不懂範圍的公告會被當成沒事，現在列出來請人讀，也不算通過；查詢失敗以後會提醒；商用專案原本每一項都說「還沒有修好的版本」，現在用公告寫的版本；`-next.1` 這類試用版不再被推薦；資料模式是 `off` 的專案，套件名稱也不送出去。
- 裝在商用專案的子資料夾時，資料模式跟著上層，不會自己變成可以送。

已知的限制：`pwsh -Command "…"` 裡的命令守衛不檢查（一直都是）。DeepSeek 免費版沒有測到。Windows 的完整測試跑過，抓到兩個測試寫法的問題，修好了。

<details>
<summary>舊名字和新名字</summary>

| 舊的 | 新的 |
|---|---|
| `agf project status` | `agf install status` |
| `agf project plan` | `agf install plan` |
| `agf project install` | `agf install exact` |
| `agf project update` | `agf install update` |
| `agf project rollback` | `agf install rollback` |
| `agf project remove` | `agf install remove` |
| `agf project uninstall` | `agf install uninstall` |
| `agf module list` | `agf install module list` |
| `agf module show` | `agf install module show` |
| `agf module vet` | `agf install module vet` |
| `agf module approve` | `agf install module approve` |
| `agf module verify` | `agf install module verify` |
| `agf profile show` | `agf install profile show` |
| `agf profile note` | `agf install profile note` |
| `agf profile pending` | `agf install profile pending` |
| `agf profile accept` | `agf install profile accept` |
| `agf profile drop` | `agf install profile drop` |
| `agf profile init` | `agf install profile init` |
| `agf integration list` | `agf install templates` |
| `agf integration template` | `agf install template` |
| `agf integration hook` | `agf install hook` |
| `agf overview` | `agf start` |
| `agf task checkpoint` | `agf start handoff` |
| `agf task tidy` | `agf start tidy` |
| `agf task record` | `agf start record` |
| `agf task check` | `agf start record-check` |
| `agf task handoff` | `agf start record-handoff` |
| `agf lessons add` | `agf start lesson add` |
| `agf lessons list` | `agf start lesson list` |
| `agf lessons collect` | `agf start lesson collect` |
| `agf lessons status` | `agf start lesson status` |
| `agf lessons publish` | `agf start lesson publish` |
| `agf run` | `agf check run` |
| `agf alerts` | `agf check alerts` |
| `agf traces check` | `agf check traces` |
| `agf traces hook` | `agf check traces hook` |
| `agf traces exclude` | `agf check traces exclude` |
| `agf traces remove` | `agf check traces remove` |
| `agf doctor` | `agf check tools` |
| `agf health` | `agf check framework` |
| `agf audit` | `agf check package` |
| `agf review` | `agf ask review` |
| `agf safe-remote` | `agf safe push` |
| `agf safe-git` | `agf safe git` |
| `agf safe-delete` | `agf safe delete` |
| `agf backup list` | `agf safe backups` |
| `agf backup restore` | `agf safe restore` |
| `agf backup prune` | `agf safe prune` |
| `agf gate scan` | `agf safe scan` |
| `agf source inspect` | `agf read info` |
| `agf source excerpt` | `agf read text` |
| `agf source outline` | `agf read outline` |
| `agf source table` | `agf read table` |
| `agf source cite` | `agf read cite` |
| `agf source quotes` | `agf read quotes` |
| `agf source names` | `agf read names` |
| `agf source diff` | `agf read diff` |
| `agf context extract` | `agf read lines` |
| `agf context search` | `agf read search` |
| `agf binary bytes` | `agf read bytes` |
| `agf binary bits` | `agf read bits` |
| `agf binary dump` | `agf read dump` |
| `agf page build` | `agf make page` |
| `agf page check` | `agf make page check` |
| `agf page review` | `agf make page review` |
| `agf page site` | `agf make page site` |
| `agf page example` | `agf make page example` |
| `agf diagram create` | `agf make diagram` |
| `agf diagram validate` | `agf make diagram validate` |
| `agf diagram render` | `agf make diagram render` |
| `agf diagram transitions` | `agf make diagram transitions` |
| `agf diagram trace` | `agf make diagram trace` |
| `agf draft compare` | `agf make text compare` |
| `agf draft tone` | `agf make text tone` |
| `agf natural text` | `agf make natural text` |
| `agf natural motion` | `agf make natural motion` |
| `agf natural voice` | `agf make natural voice` |
| `agf natural page` | `agf make natural page` |
| `agf natural vote` | `agf make natural vote` |
| `agf natural tally` | `agf make natural tally` |
| `agf natural learn` | `agf make natural learn` |
| `agf film start` | `agf make film` |
| `agf film check` | `agf make film check` |
| `agf fresh` | `agf limits fresh` |

</details>

## 2026-12-25：一行裝好，只裝這個專案用得到的

瘦身三輪的第一輪。以前每個專案都裝一模一樣的 6 份指引，要先懂十幾個選項才裝得好。

| 修改 | 為什麼 | 驗證 |
|---|---|---|
| `agf install 資料夾`：看檔名猜是哪一類產品，問一次，裝核心和需要的包 | 使用者選的：它先猜，人點頭；拿不準就多裝一包，因為少裝會讓成品變差 | `tests/test_install.py`；裝進 micro-os 和一個真的網站的複本：先猜錯兩次（把 GitHub 的檢查設定當成網站；沒認出 `pcie-course` 是教材），改了線索以後都對 |
| 六包：韌體、網站、教學、影片小說音樂、別家的模型、採用開源工具。內容在 `docs/packs/` | 指引照產品分開，沒用到的不占專案；`docs/tools.md` 從 26 KB 變 12 KB | 每一份指引只屬於核心或某一包，有測試 |
| 做到一半缺哪一包，AI 看規則最後的表自己加裝，只動那一包 | 工作常常中途變。第一版寫成兩份清單，Sonnet 沒有加裝；第二版沒有附完整命令，4 次只有 1 次裝成；改成一張表加完整命令 | 在韌體專案裡請它做一個小網頁：Sonnet 兩次、Opus 5.6、Codex 各一次，4 次都有加裝。次數很少，只能說做得到 |
| 有新版時先比較：每次對話都讀的規則改了哪幾行、哪幾份指引的哪一節，附上建議；答應才更新 | 使用者選的：提醒並比較，不要自己更新 | 測試；提交前檢查、專案總覽和 `project status` 各多一行提醒 |
| 專案自己的 `AGENTS.md`、`CLAUDE.md` 完全不碰，每一家另外讀一個 Git 看不到的檔 | 以前要使用者自己加一行，忘了就等於沒裝 | 四家的命令列各實際問一次有沒有讀到；裝、加、減、移除之後，原本的檔一個 byte 都沒變 |
| `install.sh`：新電腦貼一行。沒有 Python 3.11 以上時，準備一份只給 AGF 用的 | 使用者選的：什麼語言都可以，條件是一行裝好。「核心只用 Python 標準函式庫」這條規則拿掉了，已有的程式不重寫 | 沒有 Python 的 Ubuntu 26.04 容器，照 README 貼，6 秒裝完；雜湊故意改錯時會停下來。macOS 沒試過 |
| 拿掉 `agf network` 命令和三個空的模組 | 名單放在 [docs/network.md](docs/network.md) 就好；「沒列出來就連網會失敗」的測試照舊 | `tests/test_network.py` |
| `agf fresh`：`git clone 網址 資料夾 && 命令` 這種一行的寫法，也換成本機的版本 | 照 README 走時抓到 GitHub 上的舊版 | 1 個測試 |

**試過、不採用**：[Ruler](https://github.com/intellectronica/ruler) 和 [rulesync](https://github.com/dyoshikawa/rulesync) 可以把一份規則寫給很多家工具。在沒有網路的容器裡各跑一次：兩個都會改掉專案原有的 `AGENTS.md` 和 `CLAUDE.md`；Ruler 下一次執行會蓋掉使用者後來加的字，還原時把 `AGENTS.md` 整個刪掉。所以寫入的部分照舊用自己的。

| 舊的 | 新的 |
|---|---|
| `agf project plan`、再 `project install --host … --skill …` | `agf install 資料夾`（`project` 還在，要每個選項自己寫時用） |
| `agf network` | [docs/network.md](docs/network.md) |
| `templates/domains/*.md` | `docs/packs/*.md` |
| 模組 `model-routing` | `other-models` |
| 模組 `app-web`、`devops` | `web` |

**審查**：Claude Sonnet 5.6 審 `6133400` 到 `672668e`（和寫程式的是同一家）。9 項（高 2、中 1、低 6），逐項對過程式：8 項成立，都改了，除了 uv 那一項都加了測試。

- 最重要的一項：AI 自己加裝「別家的模型」時，資料模式會從「都不送」變成「可以送」。現在只有寫了 `--data-mode` 才會變，用 `agf install` 裝的專案預設都不送。
- 舊的安裝加裝別的包時，資料模式被改成「都不送」；有已經退役的 skill 時直接當掉。
- `.claude` 是連結時整個裝不了；舊的副本模式寫了一個不存在的命令；兩包共用的指引被順便更新；印出來給人貼的命令沒有處理特殊字元。
- uv 預設先連 `releases.astral.sh`，清單上沒有寫。現在固定只從 GitHub 下載，用擋掉那個網址的容器確認過。
- 沒有改的一項：專案自己的 `opencode.json` 還沒進 Git 時，裝了以後 Git 看不到它。這是「AI 工具的檔不進 Git」本來的意思，已經在 Git 裡的不受影響；不要的話加 `--keep-ai-traces`。

沒有驗證：上面這些修正沒有再審。Windows 的完整測試等公開之前再跑。真的模型只試了「做到一半加裝」這一件事，每種一到兩次。省了多少 token 還沒量，等瘦身三輪都做完一起量。

## 2026-12-25：創作先停在這裡；檢查網站時，沒看完就不說沒問題

| 修改 | 為什麼 | 驗證 |
|---|---|---|
| [盲選紀錄](studies/records/film-blind-2026-12-25.md)：同一段短片，免費和付費的模型各做一份 | 想知道 AGF 有沒有用。同一個模型，有 AGF 的都排在沒有的前面；只有一個人看，每種只做一次 | 看的人選完才對照是誰做的 |
| `agf natural text` 列出夾在中文字中間的半形標點，並提醒 | 一篇小說整篇都是半形逗號，分數看不出來 | 1 個測試 |
| `agf film check` 少一個字幕檔時，列成一項，其他照樣檢查 | 原本整個停掉，什麼都沒說 | 1 個測試 |
| 創作指引：回答做不做得出來之前先想過五條路；素材庫要登記；打鬥怎麼打得中；旁白一句一句量 | 太早說做不到，被使用者反問；做了一段 15 秒的對打證明可以 | 沒有測試，是文字 |
| 創作指引、`docs/workflow.md`、`docs/practices.md`：先給最小的樣本再做整個；同一條路試兩輪不對就換路；看不到、聽不到的不要用數字代替；刪專案資料夾之前查哪四種東西只在本機 | 創作收尾：十一支短片有四支被說看不懂，台灣口音的旁白三輪都沒選到，原因都不在工具 | 沒有測試，是文字 |
| `agf page site`：首頁沒有標明是 HTML、頁面太長沒讀完、一頁都沒讀到，都不再說沒問題；網站地圖裡打不開或寫壞的網址列成斷掉；`%2F` 不當成資料夾 | 審查：檢查沒做完卻回 `CLEAN` | 新增或改過的 7 個測試（和下一列、半形標點合計）在舊程式上都失敗；一個真的網站重查過，357 頁，結果是 CLEAN |
| `agf film check --open-sources`：不跟著轉址去 `ftp`；連到內部網路的電腦時，還沒說話就斷線 | 審查：HTTPS 會先送出 TLS 的招呼 | 用一個真的本機連線測，對方收到 0 個 byte |
| `HANDOFF.md` 重寫，24 KB 變 7 KB；路線圖加上使用者選的四個方向 | 舊的停在 2026-12-22，worktree 和 commit 都不對了；換一個對話接手，第一份讀的就是它 | `tests/test_handoff.py`，裡面的命令跑過 |
| 創作指引：講真的事用真的照片和口述；編碼後抽一張有字的畫面看；旁白的描述怎麼寫才不會越唸越快 | 這一輪的經驗 | 沒有測試，是文字 |

**審查**：Claude Sonnet 5.6 審 `309603b` 到 `b15742f`（和寫程式的是同一家）。9 項（中 2、低 7），逐項對過程式，全部成立、全部改了；另外指出新的交接檔漏掉 3 件事，都補回去。下一次從 `b15742f` 之後的修正開始審。

沒有驗證：這些修正沒有再審。網址要經過 proxy、而且名字只有 proxy 查得到時，看不出它是不是內部的電腦；這是已知的限制，沒有改，因為擋掉的話，在公司網路裡就什麼都打不開。

## 2026-12-25：手寫的腳本變成命令；26 筆經驗都有結論

這幾天的審查、網站和影片，用了好幾支只放在這台電腦上的腳本。真的用過兩次以上的，搬進 AGF，換一家的模型也能用。

| 修改 | 為什麼 | 驗證 |
|---|---|---|
| `agf film check --open-sources`：打開每個出處，找 `quote` 那一句 | 憑記憶寫的出處，頁面上沒有那句話，隔天才發現 | 不開這台電腦和區域網路的位址，轉址過去也不行，連上以後再看一次實際連到哪一台；用在四份短片的計畫上，抓到一句抄錯、兩個打不開 |
| `agf page site 網址或資料夾`：斷的連結、不見的錨點、沒人連到的頁 | 網站上線前後都要查，原本每次用手寫的腳本 | 一個真的網站，資料夾版 1.4 秒：356 頁（舊腳本說 383，把 `/a` 和 `/a/` 算成兩頁），斷掉的連結和錨點都是 0；沒看完會說 INCOMPLETE |
| `agf fresh --workflow 檔案`：推送前先在乾淨的容器裡走一次 GitHub 的步驟 | 推上去才知道 CI 過不過，要多推一次。複雜的 workflow 不硬做，會說改用開源的 act | 7 個真的 workflow 列得出步驟，其中一個實際跑完（104 秒）；做不到的（Windows、macOS、matrix、GitHub 自己的變數）會拒絕，不會說通過 |
| `agf source quotes 答案.json`：模型給的意見，引文要真的在它說的檔案裡；列出哪幾份還沒有答案 | 任何一家的模型都會引錯；額度用完時，恢復後只補沒做完的 | 拿小說的 12 項意見和這次審查的 16 項意見跑過；抄錯一半的會說從哪裡開始不同 |
| `agf source names`：規格裡同一個縮寫有兩個全名時列出來 | 12 次審查都沒看出 9 處用錯全名 | 1 個測試；三份規格列出 128 個 |
| `agf health`、`agf overview`：每次開對話都會載入的檔超過 24 KB 就提醒 | 一份交接檔長到 48 KB，每次開口之前都要先付這筆；縮成 11 KB | 1 個測試 |
| 守衛的測試：從命令列的定義找出每個會執行別人命令的子命令，逐一問守衛會不會放行推送 | `agf run` 從一開始就漏掉，多一個命令就可能再漏一次 | 就是這個測試 |
| 指引：長篇小說怎麼防矛盾、旁白的聲音、畫有數量的東西、換版本時再看一次使用統計 | 這幾天的經驗 | 沒有測試，是文字 |

**審查**：Claude Sonnet 5.6 審 `7c0eb3c` 到 `2472b73`（和寫程式的是同一家，不能代替別家的審查）。16 項，逐項對過程式，全部成立、全部改了：

- 高 1 項：出處的網址把主機名稱編碼（`%6cocalhost`）就能繞過「不開這台電腦的位址」。改成連上以後看實際連到哪一台，不靠比對寫法。
- 中 4 項，都是「其實沒看完或看錯，卻說沒問題」：不是清單的答案、碰到 `--most` 上限、轉址以後的相對連結、Windows 的 workflow 在 Ubuntu 裡跑。
- 低 11 項：奇怪的輸入會中斷、`data-id` 被當成錨點、文件說不會連到別的網站其實會跟著轉址，等等。

請同一位再看一次修正（`2472b73` 到 `309603b`），又找到 7 項，都是修正帶進來的或沒修乾淨的，也都改了。最重的一項：網址裡有中文的網站，每個連結都被當成別的網站，結果卻是「沒問題」。原因是自己用文字比對拆網頁和網址；改用 Python 內建的 HTML 解析器，網址先統一寫法再比。

26 筆經驗：25 筆做了，1 筆不做（一次建一整個系列的網頁，目前沒有第二個系列）。

沒有驗證：第二次那 7 項的修正沒有再審；`fresh --workflow` 看不到步驟呼叫的腳本裡用了哪些 GitHub 變數；舊的 `film.json` 沒有 `quote`，會提醒要補；要登入或靠程式產生內容的頁面，會說打不開或找不到。

## 2026-12-25：Codex 審完 `device-limits`，四個問題都改了

審的是 `dc58280` 到 `7c0eb3c`。守衛沒有發現漏洞。

| 問題 | 改法 | 驗證 |
|---|---|---|
| 中：`film check` 讀出處說明檔時，可以讀到影片資料夾外面 | 和影片檔、字幕檔一樣，指到外面就拒絕 | 新測試，在舊程式上會失敗 |
| 中：Windows 上，`limits run` 的第一個程式先結束時，它留下的程式會繼續跑，也沒有人看著 | 用 Windows 的 Job Object 把整個命令綁成一組；綁不起來時會說 | 原本在 Windows 跳過的測試拿掉跳過：在真的 Windows 上，舊程式失敗、新程式通過 |
| 低：評價一個人的句子標成「編的」就放行 | 程式分不出哪個名字是真人，所以看 `people`：說到裡面的人卻標成編的，就提醒。沒有寫進 `people` 的人還是抓不到 | 新測試，在舊程式上會失敗 |
| 低：指引寫了影片模型要跑多久，目錄卻說還沒試 | 是真的跑過，補上[紀錄](studies/records/film-video-model-2026-12-24.md)，目錄也改了 | 時間從紀錄檔和影片檔的時間算出來 |

另外修了一個測試：Windows 的 `bash` 可能是 WSL 的，讀不到 Windows 的路徑；不修的話，下一次公開版在 GitHub 的 Windows 檢查可能會失敗。

全部測試在 Linux 和 Windows 都過（1,133 個）。沒有驗證：Windows 上，綁成一組之前的那一瞬間就開出去的程式抓不到；這四項修改本身還沒有請 Codex 複審，下一次從 `7c0eb3c` 開始。

## 2026-12-24：做影片的流程和檢查；筆電沒插電時，重的工作不開始

| 修改 | 為什麼 | 驗證 |
|---|---|---|
| 新命令 `agf film start`：開工前該問使用者的九題，寫成一份 `film.json` | 這幾天做了 13 支短片，後面要重做的，多半是一開始沒問：橫的直的、給誰看、不做什麼 | 12 個測試 |
| 新命令 `agf film check`：長度、比例、音量、黑畫面、字幕、事實的出處、素材的授權、檔案裡的個人資料 | 這些都能用程式看，不必花模型的額度，也不必靠記得 | 在 14 支真的影片上跑：找到 1 處字幕時間重疊、11 份英文字幕裡有太長或太快的句子，都是之前沒發現的 |
| `film check` 在影片做好之前就能查計畫、字幕和素材；字幕檔壞一段，其他照查；標成「編的」卻像真的數字，會提醒 | 三家的模型試做時碰到的：一家把聽說的「40 公里」標成編的，留在旁白裡；一家少寫小時，整個檢查就停了 | 2 個新測試 |
| `film check` 要看 `beats`：少於三段，或有一段寫不出「因此有什麼不一樣」，就要改；整段只有鏡頭在動會提醒。指引多了「故事」這一步 | 看樣本的人說四支看不懂、沒有內容；其中有計畫檔的那一支，檢查卻全部通過 | 1 個新測試；還沒有用它做過一支新的影片 |
| `film check`：聲音檔的授權寫「公有領域」，卻沒有分開寫詞、曲、錄音，會提醒 | 找可以公開的真歌時碰到的：〈望春風〉的曲可以用，詞還不行；只寫一個「公有領域」看不出來 | 1 個新測試 |
| 指引加：走進一張畫和用影片模型各要注意什麼、花多久；評價一個人的句子也要查 | 在 8 GB 的顯示卡上真的做過；中途島的腳本原本寫一艘船的艦長「沒有做錯什麼」，查了才知道那艘船當天殺了俘虜 | 沒有測試，是文字 |
| 創作指引加「做一支影片」的步驟和踩過的坑；工具表加唱歌、畫圖、讓圖動起來 | 換一家的模型也照得到 | 請三家的模型照著做一份計畫，見[紀錄](studies/records/film-other-models-2026-12-24.md) |
| `agf limits` 會看電池；`limits run` 沒插電又不到 25% 就不開始，剩 10% 就結束 | 筆電沒插電時跑模型，剩 19% 才發現 | 3 個測試；在那台筆電上剩 12% 時，真的沒有開始 |
| `limits run` 不開始或中途停掉時，列出旁邊已經占著記憶體的程式 | 歌聲模型被停了兩次，才發現是免費模型的閘道占著 1 GB | 1 個新測試 |

沒有驗證：Windows 與 macOS 讀電池的部分只照文件寫，還沒有在真的電腦上跑過。

## 2026-12-24：哪些命令會連網，列成一份會自己檢查的清單

README 說沒有使用統計，但沒有一個地方能一次看到哪些命令會連到別的電腦、送出什麼。整理時發現說法不完全對：`agf gate scan` 執行的 Trivy 預設會把匿名使用統計送給它的廠商，AGF 沒有關掉。

| 修改 | 為什麼 | 驗證 |
|---|---|---|
| 新命令 `agf network` 和 [docs/network.md](docs/network.md)：每個會連網的命令連到哪裡、送出什麼、不想連要怎麼做 | 別人敢不敢裝，先看這個 | 逐一對過程式 |
| `tests/test_network.py`：多了命令、多了執行外部程式的地方、載入會連網的函式庫，沒有歸類就失敗；常用的 12 個命令在禁止連線的情況下真的執行一次 | 手寫的清單會過期 | 把 `urlopen` 偷偷加進 `agf network`，測試會失敗；拿掉就通過 |
| 執行 Trivy 時加 `--disable-telemetry --skip-version-check --offline-scan`；Semgrep 加 `--disable-version-check` | Trivy 的紀錄寫著 `Running version check and sending anonymous telemetry`；`--offline-scan` 讓它不去問套件伺服器 | 真的跑過：紀錄變成 `Version check and telemetry are disabled, skipping request`，仍然找得到舊套件的 5 個已知弱點 |
| 所有 `docker run` 都加 `--pull never` | 映像不在時，Docker 會自己去下載；規則是加了 `--pull` 才能下載 | 測試逐行檢查 |

沒有驗證：Semgrep 關掉版本檢查之後，網路上實際少了哪些連線（只看了它的說明）；Trivy 只看它自己的紀錄，沒有另外監看封包。

## 2026-12-24：先知道這台電腦的限制，重的工作快不夠時先停

一次編譯把電腦弄當了：6 個程序編譯 CUDA 程式，加上之前忘了關的瀏覽器，用光 WSL 的記憶體，Linux 卡死約十分鐘後重開。沒有專案檔案損壞。原因是開始前沒看還剩多少，容器也沒有設上限。

| 修改 | 為什麼 | 驗證 |
|---|---|---|
| 新命令 `agf limits`：記憶體、放在記憶體裡的資料夾、處理器、顯示卡、磁碟、沒設上限的容器、忘了關的瀏覽器、上次記憶體用完的時間；WSL 上也看 Windows 還剩多少 | 限制都查得到，只是沒有人先查；處理器有 16 個，先撞到的卻是記憶體 | 在這台電腦的 WSL 和 Windows 上都跑過，找得到當機那次的紀錄；新測試 |
| `agf limits run --need 大小 -- 命令`：放不下就不開始，一次一個，執行中剩太少就把整組程式結束 | 只寫「要小心」擋不住下一次 | 在上限 700 MB 的容器裡放一個一直吃記憶體的程式，剩 161 MB 時被停下，它開的子程式也結束，容器照常；`docker build` 也會跟著停。真的把整台電腦吃滿的情況沒有試。同一天重跑那次編譯：一個編譯程序自己就超過容器的 3.5 GB，只有它被結束，電腦至少還剩 2.3 GB |
| WSL 上，`limits run` 也看 Windows 還剩多少，不夠時先把 Linux 的檔案快取還回去；單獨用是 `agf limits give-back` | 編譯時 Linux 只用了 1.8 GB，卻留著 6.9 GB 的檔案快取，Windows 只剩 1.4 GB，開始壓縮別的程式。WSL 只有閒置時才會自己還 | 真的跑過：Windows 可用的從 1503 MB 變成 4644 MB，不用 root；新測試。同一晚真的擋下一次：Windows 剩 449 MB，編譯被停掉，那時 Linux 還有 5 GB |
| 只有 Windows 那邊不夠時，`limits run` 先等最多 30 秒再決定不開始，並說等了多久 | 前一個工作剛結束，Windows 要一下才收回記憶體：當時看到 1747 MB 就拒絕，一分鐘後有 3647 MB。在背景跑的工作被拒絕，沒有人看到 | 新測試在修正前失敗；Linux 自己就不夠時不會白等 |
| `limits run` 執行的腳本有好幾步、又沒有 `set -e` 時，結束碼 0 旁邊加一句提醒 | bash 只回報最後一步的結果。兩天內第三次：前面一步失敗，後面一步成功，整體顯示通過 | 五種腳本各一個案例；只提醒，不擋 |
| 只有「等記憶體等太久」時，電腦還剩很多就不停，改成做完後提醒：是命令自己的上限太小 | 同一次編譯被停了兩次，其實是容器碰到自己的 `--memory`，電腦還有 4 GB 以上。從外面看，兩種情況的數字一樣 | 新測試在修正前失敗；拿掉誤判後，同一次編譯做完了 |
| 包在 `agf run`、`agf limits run` 裡的命令可以有空白的參數，錯誤訊息也說清楚 | `程式 ""` 是合法的寫法，卻被當成「空的命令」拒絕，看不出錯在哪裡 | 新測試在修正前失敗 |
| 命令被停掉後，還在跑的新容器會列出來 | 那次腳本停了，它開的容器還在編譯 | 新測試 |
| **守衛看懂 `agf run -- 命令` 和 `agf limits run -- 命令`** | 包在裡面的 `git push`、`sudo` 以前看不到。做新命令時才發現，`agf run` 早就這樣 | 新測試在舊守衛上失敗；以前用過的 15,200 個命令，新舊判斷都相同；`evals/guard_combinations.py` 加上這種寫法：168 種真的會推送的，舊版放行、新版擋下，沒有新版多放行的 |
| 守衛多一個提醒，不擋：沒有上限的容器、映像建置、編譯程序多到記憶體放不下 | 規則要靠 AI 記得；當機那次的命令正是 `docker build` | 真的 Claude Code 2.1.347 配假模型：提醒送得到模型，命令照常執行，無關的命令沒有提醒。其他工具收不收得到沒有試，所以只對 Claude Code 說 |
| `docker run` 沒有 `--memory` 就拒絕 | 容器不是這個命令的子程式，停掉命令不一定停得了它 | 新測試 |
| 常駐規則、`docs/practices.md`、`AGENTS.md` 都寫上：很吃資源的工作先查再跑 | 換模型或換專案也要知道 | `agf audit` |
| `scripts/run_tests.py` 依剩下的記憶體決定同時開幾個 | 以前只看處理器 | 新測試；整套測試實測只多用約 550 MB |
| 文件檢查不再把 `--` 後面的選項當成 agf 的 | 說明裡的 `-- cmake --build` 被判成錯誤 | 新測試在修正前失敗 |
| 資源資料庫加上 earlyoom（共 395 筆） | 整台電腦的保護用現成的，AGF 不自己做 | 裝了 1.9.0，服務在跑；還沒看過它真的動作 |

## 2026-12-23：讀過的好專案記得住，而且會回頭再學

一次讀了 21 個開源專案之後發現：看過的會再看一次，也沒有記下每個主題誰做得好。沒有另外做一份清單，直接加在原本的外部資源資料庫裡。

Codex 審了 `5142a8b` 之後的這一批，一個中等問題，決定不改：`--prove` 會在專案資料夾裡跑現在的測試。平常跑測試也是這樣，而且有些測試要用到沒有進 Git 的檔案，換到複本裡反而會失敗；拿來比的舊程式一直都在複本裡。

| 修改 | 為什麼 | 驗證 |
|---|---|---|
| 資料庫每一筆可以有 `study`（哪天、讀哪一版、學到什麼、下次看什麼），檔案最前面多了 `topics`：12 個主題各列一到兩個做得最好的。沒有 `study` 不能列為推薦 | 以前只知道「查過」，不知道學了什麼，也看不出同一個主題先看誰 | 新測試；`agf audit` 會檢查格式和表格 |
| 新命令 `python -m agf.ecosystem due [--news]`：該重看的專案，主題推薦排最前面；`--news` 問 GitHub 從上次那一版之後多了什麼。`agf health` 也會提醒 | 定期回去學，而且沒有新東西就不必重讀 | 新測試；對四個真的專案問過 |
| `candidate` 會說這個專案是不是讀過（`known`） | 同一個專案不要從頭讀兩次 | 新測試 |
| `refresh` 同時問 6 個 | 以前一個一個問 | 31 個專案約 5 秒；原有的測試 |
| `scripts/run_tests.py --prove BASE`：把新增和改過的測試拿去跑舊程式 | 每次修正都要證明「新測試在修正前失敗」，以前是手動做。做法來自 ffmpeg-skill 的 `revert_proof.py`（MIT），程式是自己寫的 | 用在上一節的守衛修正：九個測試有八個在舊程式上失敗，另一個是速度測試，兩邊都過 |
| 資料庫 365 筆變成 390 筆：21 個專案都在裡面（17 個是新的），另加 8 個自己找到的 | 下次同一個主題直接從讀過的開始 | 9 個讀到程式或 skill 本身，其他只讀 README 和授權；都沒有執行 |
| 12-24 再加 4 筆（共 394）和 5 個主題（共 17）：本機聲音、本機畫圖、概念動畫、學手法做新片、自己寫詞的歌；ACE-Step 和 Manim 兩筆更新 | 做影片樣本要用。模型的程式授權和模型檔授權不同：Qwen-Image-2.1 是研究用、LTX-2.3 是自訂授權，要公開的作品先不用 | 模型檔授權是 12-24 從 Hugging Face 查的；除了 VoxCPM2，其他都沒有執行過 |

讀到而還沒做的兩件事，值得考慮：同一類錯誤第三次出現時，要求有一個涵蓋全部的檢查（ffmpeg-skill）；把框架會連網的地方列成表，用測試守住（context-mode）。

## 2026-12-23：守衛看懂引號套引號和註解；Codex 審完上一批

Codex 審了 `3635285` 到 `038f8c9`：兩個低等級的問題，守衛沒有新的漏洞。等審查時遇到一次誤擋，追下去才發現同一個原因會漏掉真的推送。

| 修改 | 為什麼 | 驗證 |
|---|---|---|
| guard 用一個新的函式先讀懂引號：`"$(...)"` 裡面的引號、`$'...'`、`${...}`、反引號、`case`，還有註解 | 以前 `x="$(grep -o '"' f)"; git push`，或前一行是 `# don't …` 的 `git push`，守衛都看不到，會放行；反過來，`echo "$(grep -oE '"(a|b)"' $f)"` 這種無害的命令會被擋。`sudo`、改設定檔、把下載的東西送進 shell 也一樣 | `evals/guard_combinations.py --quotes`：五批約 34,600 種隨機寫法交給真的 bash 和假的 git，舊版放行了 1,302 個真的推送，新版一個都沒有；14,821 個以前的命令只有 13 個判斷不同，都是以前誤擋的 |
| 「用管線餵給 shell」這條規則也看 `$(...)` 裡面 | `x="$(curl … \| bash)"` 以前放行 | 新測試在修正前失敗 |
| `agf source cite`：只要有一頁被退回的引文是掃描頁，就提醒文字來自 OCR；清單再長，每一頁都會看，一頁只看一次 | 以前只看第一頁，後來只看前 50 筆（兩次都是 Codex 找到） | 新測試在修正前失敗 |
| `agf review`、`agf page review`：沒審成時，Codex 說的原因排第一，而且只寫一次 | 額度用完時，第一行是一段被截斷、講設定的字，照著看會找錯方向 | 新測試在修正前失敗 |
| `agf page review` 的說明多一句：原文要從命令的輸出照抄，寧可少 | 21 篇報告的一次審查要求「每課至少兩句」，對方的 235 句原文有 140 句在它說的來源裡找不到 | 程式把編造的都擋下來了。拿掉數量要求、每批變小之後，前三批的 49 句只有 3 句找不到 |
| 超過三分之一的原文找不到時，`agf page review` 會說出來，並建議一次少送幾頁 | 以前狀態一樣是 `REVIEWED`，要自己看 `quotes` 的數字才知道這次幾乎沒有核對到 | 新測試 |

沒有改的一項：Codex 建議印出來源裡很短的一行（例如 `short`）也算打開過來源。短字容易碰巧相同，放寬會把沒有打開來源的審查當成真的。

## 2026-12-23：Sonnet 代審找到的六項，改了五項

Codex 的額度用完，照 `AGENTS.md` 第 4 條由 Claude Sonnet 子代理審 `3635285` 到 `156b4be`。它和寫程式的是同一家的模型，不能代替 Codex；2027-01-12 之後仍從 `3635285` 審起。

| 修改 | 為什麼 | 驗證 |
|---|---|---|
| guard 的設定：路徑裡有 `&`、`;`、括號等字元時加上引號 | 框架或保護清單放在 `R&D` 這種資料夾時，shell 會把命令拆開，guard 沒有執行，也沒有擋 | 設定交給真的 `sh` 執行，`git push` 被擋下 |
| guard：選項整個包在引號裡（`env '-Sbash'`）、選項合在一起又帶值（`env -iu FOO git push`）也看得懂；引號裡只是提到 `env -S`，不再讓後面真的那一個被略過 | 前兩種是審查找到的；第三種審查猜是誤擋，試了才知道是漏擋 | `evals/guard_combinations.py` 加上這些寫法：687 種真的會推送的，修正前放行、修正後擋下，沒有多放行的；14,470 個以前的命令判斷都沒有變 |
| `agf review` 列出可疑的行時，e-mail 和跨行的金鑰一起列 | 檔案有 e-mail 時只列那一行，使用者可能沒看到金鑰就放行 | 新測試在修正前失敗 |
| `docs/setup.md`（中英）：設定檔已經存在時，只拿掉 `--output`、路徑和 `--apply` | 原本寫「和後面的字」，照做會把 `--guard-config` 也拿掉，保護的資料夾就沒有生效 | 讀過兩種語言 |

沒有改的一項：頁面已經含整份來源時，印出頁面就算讀過來源。那時來源的每個字真的都印出來了。

## 2026-12-23：引用核對認得出掃描件

| 修改 | 為什麼 | 驗證 |
|---|---|---|
| `agf source cite` 退回引文時，那一頁若是一整張圖，也會提醒文字來自 OCR、要用眼睛看 | 拿兩份 NASA 的真掃描件量，10 句對的引文被退回，卻沒有提醒：程式只認得幾個 OCR 軟體的名稱 | 四份掃描件都認得，五份一般文件共 74 頁沒有誤認。69 句對的引文接受 59 句，改一個字和頁碼錯的 138 句全部擋下，數字和修改前一樣，見[驗證紀錄](studies/records/verification.md) |

## 2026-12-23：守衛的檢查程式也試 `env -S`，並能拿以前的命令比對

| 修改 | 為什麼 | 驗證 |
|---|---|---|
| `evals/guard_combinations.py` 多了 `env -S` 的 3600 種組合，包含把命令用管線餵給 shell；電腦上有幾種 `env` 就都試 | 上一次的缺口是 Codex 審查找到的，這個程式沒有這些寫法 | 拿修正前後的守衛比：2347 種真的會推送的寫法，舊版放行、新版擋下，沒有新版多放行的；兩版對調時退出碼是 1。多擋的 129 種都是 `-S=`，本來就執行不了 |
| 新的 `--history`：以前對話裡的命令，讓新舊兩版各判斷一次 | 只看組合出來的寫法，看不到平常的命令會不會被誤擋 | 14,426 個命令，`env -S` 的修正沒有改變任何一個判斷 |
| `docs/maintenance.md` 寫明兩種用法 | 之前「拿用過的命令比對」只有文字，每次都要重寫程式 | 照文件的命令執行過 |

## 2026-12-23：`review-sql` 的說法在真的 PostgreSQL 上跑過

| 修改 | 為什麼 | 驗證 |
|---|---|---|
| 新的 `evals/database-review/postgres_facts.py`：在容器裡的 PostgreSQL 上，把 skill 和量測答案用到的說法真的跑一遍 | 這些說法原本只對照文件；量測的分數也靠它們判對錯 | PostgreSQL 18.7（Ubuntu 26.04 的套件），20 條都成立，連跑五次相同；skill 的文字和量測的分數都不用改。其他版本、其他資料庫沒有試 |

## 2026-12-23：兩邊同時在動的程式，怎麼測才算數

| 修改 | 為什麼 | 驗證 |
|---|---|---|
| `docs/practices.md` 多一條：這類測試連跑約五次才寫數字；會被別人改寫的記憶體，要看編譯後讀幾次，並在呼叫進行中改寫 | 同一天在兩個專案各找到一個只跑一次、或只看原始碼看不到的錯誤 | 兩個例子都在各自的專案重現過：舊程式的新測試會失敗，修好後連續五次通過。沒有量過加上這一條之後，模型找不找得到同類的錯誤 |

## 2026-12-23：其他工具也能一行接上 guard、一行裝 skill

在全新的容器裡，照說明把 AGF 裝到 Codex CLI，再用 `npx skills` 裝 skill，記下卡住的地方。

| 修改 | 為什麼 | 驗證 |
|---|---|---|
| guard 的範本印出來就能用，不再留 `GUARD_CONFIG` 和 `/ABSOLUTE/PATH` 這些要自己換掉的字；要保護資料夾時加 `--guard-config 檔案` | 照貼的話，guard 讀不到那個設定檔，Codex 的每一個命令都被擋 | 測試直接執行印出來的設定：`git status` 通過、`git push` 擋下、受保護的資料夾寫不進去；OpenCode 的外掛用 Node 執行過 |
| `integration template` 說出檔案放哪裡、要貼的命令、Codex 要按 `t` 信任 | 原本要翻兩份文件才找得到位置 | 在容器裡用真的 Codex CLI 0.177.4 配假的模型走一遍 |
| 安裝說明的 `npx skills` 命令直接指定 skill 和工具，並說明怎麼移除 | 原本會停在選單：預設什麼都沒選，按 Enter 不會往下走 | Codex、OpenCode、Cursor、Gemini CLI、Antigravity、Claude Code 六種都裝得成；Codex 送給模型的內容裡看得到這個 skill |
| 安裝說明的命令改用 `python3`（Windows 換成 `python`） | Ubuntu 和 Debian 沒有 `python` 這個命令 | README 本來就是這樣寫 |
| 英文的 CLI 說明補上 `page review` | 中文有、英文沒有 | 比對兩份文件寫到的命令 |

## 2026-12-23：守衛看懂 `env -S` 的每一種寫法（Codex 審查找到的三個問題）

| 修改 | 為什麼 | 驗證 |
|---|---|---|
| 守衛把 `env -S` 後面的字串當成一般的字來檢查：緊貼選項、接在 `-i` 或 `-v` 後面、寫成 `--split=`、字串裡還有 `env` 自己的選項、字串後面還有別的字，都算 | `env` 會自己把這個字串拆成命令。審查找到兩種放行的寫法，照著試相近的，又找到沒有管線也會放行推送的寫法；這個漏洞很早就有 | 用無害的假 `git` 和 `bash` 把 5040 種寫法真的跑過：1092 種會推送或讀管線，舊版漏掉 917 種，新版 0 種，無害的沒有一種被誤擋；以前的 14267 個命令新舊版判斷相同；`git log -S`、`env -S 'git status'` 這類照樣放行；很長的一行仍在時限內 |
| `agf page review` 要看到某個命令真的印出來源的文字，才算打開過；頁面本來就引用的句子不算 | 原本只看命令裡有沒有檔名，`echo S.txt` 也算 | 只印檔名、只讀頁面都回 `NOT_A_REVIEW`；只印出一行或半行來源照樣算 |
| 名稱在一行、金鑰在下一行時，也說得出是哪幾行（`agf page review`、`agf review`） | 原本一行一行找，行號是空的 | 測試比對行號 |

## 2026-12-23：金鑰檢查不再把 `true`、`false`、`null` 當成金鑰

| 修改 | 為什麼 | 驗證 |
|---|---|---|
| 一行的值只有 `true`、`false` 或 `null` 時不算金鑰（`agf ask`、`agf review`、`agf page review`、對話續接的 hook 都用同一條規則） | 送一頁教學去核對時，公開的 Linux 原始碼因為一行 `vf_token = true;` 被擋；使用者決定放寬這三個值，其他不變 | 新測試在舊版失敗；`true1`、`trueblue`、`None`，以及同一個檔另外有真的密碼時，照樣擋下 |
| `agf page review` 擋下來源時，說是檔名還是內容，內容列出行號 | 原本兩種原因寫在同一句，要自己寫程式才找得到是哪一行 | 測試確認回報裡沒有那一行的內容 |

那個核心檔的註解裡還有一個範例 token，所以仍然會被擋，這是刻意的。`agf lessons` 用的是同一個樣式的原本版本，沒有放寬。

## 2026-12-23：`agf page review`，請別的模型拿來源核對教學頁

| 修改 | 為什麼 | 驗證 |
|---|---|---|
| 新命令 `agf page review 頁面... --source 代號=檔案`：準備只有這幾個檔的資料夾、送給 Codex CLI、把回來的每一段原文對回來源那一頁 | 二十章教材都是手動做這件事，每次重寫一次提示和核對程式；這次兩章因此白跑兩次：Codex 不肯在不是 Git 的資料夾裡開始，核對程式也寫錯一次 | 9 項測試；真的用過一次：一頁講核心的教學、五份來源（四份 Linux 6.18 的檔、一份實驗程式），133 秒，22 句都對上原文，兩句說得太滿，改了 |
| 來源的全文要送出去時，一定要加 `--sources-may-be-sent` | 規格和論文多半不能隨便給別的服務；以前只寫在提醒裡 | 沒加就停下，測試確認什麼都沒有送 |
| 來源可以是程式碼；沒有頁碼的來源回報行號 | 第一次真的用，就是拿核心的 `.c` 檔核對一頁教學，原本不收 | 引文跨過註解的星號也找得到 |
| `templates/land.sh`：使用者貼一行，合併並推送好幾個專案 | 同一天手寫了三次同樣的腳本，每次都要重新想怎麼核對 commit、怎麼重跑 | 8 項測試：只列出、合併加推送、重跑、分支動過、不能快轉、資料夾在別的分支、後來多出來的 commit、遠端已經更新 |
| `docs/practices.md`：釘版本只釘會造成差別的部分，並在第一步核對 | 把一個專案的重步驟從空資料夾重跑，停在 Ubuntu 換過的 gcc-14 套件 | 那個專案改好後加了測試，GitHub 上每次推送也核對 |
| Codex 審了 `88a4a77` 到 `d8414f6`，四個中等問題都修了：守衛漏掉 `env -u 名稱 bash`；`page review` 沒看來源那個專案的資料模式，也把沒打開來源的回答算成審過；`land.sh` 會把主要分支上後來的 commit 一起推出去 | 四個在舊版都重現得了 | 新測試在舊版失敗、新版通過；守衛的樣式另外量過長命令不會變慢。修正沒有再送審 |
| 審查提示加三句：頁面自己說是推論的，和來源矛盾才算錯；下結論前先讀前後文；`minor` 只留給會讓讀者做錯的 | 手寫的提示每次都要補這三句，不補就多出一批「條件頁面別處有寫」的意見 | 沿用二十章的經驗，沒有另外量 |

## 2026-12-23：原本推薦的五個 skill 也量了，四個退役

`trace-code`、`review-change`、`read-research`、`guide-learning` 和不裝比成果，看不出幫助，全部拿掉；`review-sql` 的差別最大（要點 100% 對 92%），沒有達到標準，使用者看過結果後決定留下。現在有兩個 skill：`review-sql` 和 `align-with-me`。

| 修改 | 為什麼 | 驗證 |
|---|---|---|
| 刪掉四個 skill 和它們的模組 | Sonnet 5.6，10 題共 40 次，每題 11 到 17 個要點：前三個兩組同分，`guide-learning` 高 3.9 個百分點而且課文兩兩比沒有贏過；標準在開跑前寫定 | [紀錄](studies/records/default-on-skills-2026-12-23.md)；裝著五個 skill 的專案實際執行 `project update`，四個被收走，`review-sql` 還在 |
| README 的五分鐘步驟不再選 skill，「先選一兩個 skill」改成「要不要加 skill」；安裝說明、逐步教學、總覽、外掛的說明一起改 | 新手第一步就要選的東西，量起來沒有幫助 | `agf audit`；測試不准退役的名字出現在 README、常駐規則、情境檔與模組 |
| 有用的句子搬進指引：審查與收到意見、教學交出去之前、讀規格與論文（practices）；`agf source` 的順序、C 的呼叫關係工具看不到什麼（tools）；請沒看過的讀者照著做（learning）；教學頁的格式（`docs/teaching-page.md`） | 內容來自真的出過的問題，不必為了它們裝一個 skill | `agf audit`；沒有另外量效果 |
| 守衛：`||` 不再被當成管線；`|&` 接到 shell、管線接到下一行的 shell 現在會擋；`command -v 名稱` 只是查程式在哪裡，放行 | 第一個和第三個都是同一天真的碰到的：`./run.sh || bash run.sh` 和 `command -v "$t"` 被擋；查第一個時發現 `|&` 漏掉了；Codex 審查再找到一種：管線符號後面換行，下一行才寫 `bash`；順著查到 `curl … \| NAME=值 sh`（安裝說明常見的寫法）也漏掉 | 新測試在舊版失敗、新版通過；`evals/guard_combinations.py` 比對舊版，沒有多放行任何推送；12,000 個真的用過的命令，只有 4 個判斷改變，都是原本誤擋的 |
| `docs/delivery.md`：Claude Code 沙箱補試一次，記下擋得住腳本寫 Git hook 和設定、寫死 `/tmp` 的命令會失敗 | 2026-12-15 的試驗沒有量到這兩項 | 在一個真實專案的複本裡，用真的 Claude Code 執行 12 個命令 |
| `docs/maintenance.md`：付錢比較前先跑一次沒有 skill 的那組，滿分的題目換掉；評審先拿寫錯的作答試過；評分程式說某一組錯很多時，先看它有沒有照作答的方式執行 | 十題有六題兩組都滿分；評分程式沒照課文把程式存成檔，差點冤枉沒有 skill 的那一組 | 改好後四份課文重跑 |

## 2026-12-23：最後五個預設關閉的 skill 退役

`test-first`、`finish-branch`、`design-ui`、`humanize-text`、`write-skill` 加進來之後，一直只量過會不會被叫用。這次用真的 Claude Code 做同樣的小任務，和不裝比成果，沒有一個比較好，所以全部拿掉。

| 修改 | 為什麼 | 驗證 |
|---|---|---|
| 刪掉五個 skill 和它們的四個模組（`engineering-workflow`、`web-ui`、`writing-plus`、`skill-authoring`） | Sonnet 5.6 每題每組 2 到 3 次，加上補量共 68 次：主要成果不裝時就有 5/6 到 6/6，有 skill 時最多多 1 次；標準在開跑前寫定 | [紀錄](studies/records/default-off-skills-2026-12-23.md)；裝著這五個的專案實際執行 `project update`，會收走它們，其他檔案不變 |
| `test-first` 拿掉前補量一次「沒有規則」的情況 | 五天前在 Sonnet 5.5 上它有用（8/8 對 0/8），兩次結果相反 | 有、沒有都是 6/6：差別來自模型，換模型要重量 |
| 有用的幾句留在指引：收尾時給三個選擇、移除 worktree 前先列出被忽略的檔案（delivery）；證明測試抓得到錯、次數上限要真的碰到（practices）；每一種頁面都打開看（workflow） | 內容來自真的出過的問題，不必為了它們裝一個 skill | 測試確認這幾句在；沒有另外量效果 |
| `docs/maintenance.md`：量 skill 要寫明模型和裝了哪些規則；新的 workflow 第一次推送前，先在乾淨的容器裡照順序跑 | 前者就是 `test-first` 的教訓；後者在四個專案加 GitHub 檢查時，找到一步只有作者的電腦過得了 | 四份 workflow 照這樣跑到完 |
| 測試：退役的 skill 不能再出現在 README、常駐規則、情境檔與模組 | 名字散在十幾個檔案，漏掉一處就會叫人用不存在的東西 | 把名字放回 README，測試會失敗 |
| `agf fresh`：引號、註解和算式裡的 `<<` 不再當成 here-document；關掉終端機時容器也會收走 | Codex 審查找到：`echo '<<EOF'` 之後的內容會被跳過不檢查，關錯誤陷阱的命令因此看不到；只處理了結束訊號，沒處理斷線 | 26 種寫法和真的 bash 的判斷一致，舊的程式有 9 種不同；真的跑一次、中途送斷線訊號，容器沒有留下 |
| 路線圖上的模組和 skill 數量改成 13 與 6，加一個測試核對 | 退役過兩次 skill，它還寫著 17 與 11 | 測試直接數檔案 |

全部測試在 Linux（1,021 個）和原生 Windows 上沒有失敗。Codex 審過這一節和前面的 `agf fresh`，三個發現都改了；這些修正沒有再送審。

還沒有和不裝比過成果的 skill 剩五個：`trace-code`、`review-change`、`read-research`、`guide-learning`、`review-sql`。

## 2026-12-22：在全新的系統上照 README 試裝，修掉卡住的地方

要確認陌生人能從零裝起 AGF，所以在一套什麼都沒設定過的 Kali Linux（WSL2，Python 3.14.10）照公開版的 README 走一次：命令都能執行，但有五個地方會讓人卡住。

| 修改 | 為什麼 | 驗證 |
|---|---|---|
| README 從 204 行縮成 104 行：是什麼、五分鐘試一次、怎麼移除、會送出什麼；細節搬到新的 `docs/setup.md`（英文版同步） | 開頭沒說清楚它是什麼，中間夾著內部的量測紀錄 | 在 Kali 的新資料夾照新的 README 逐條執行，每一步都成功；`agf audit` 查過連結和命令 |
| 在終端機直接打命令時印短文字；接到管線或加 `--json` 時仍是完整 JSON（`agf/show.py`） | 每個命令都印出一百多行 JSON，人找不到重點 | 測試：管線的輸出不變、兩種的退出碼一樣、長的提醒不截斷 |
| `project install` 裝完列出下一步：檢查、開新對話和第一件小事、怎麼移除、guard 要另外接；命令用這台電腦的真實路徑，可以直接貼 | 裝完什麼都沒說；而且訊息裡寫 `agf ...`，新電腦上沒有這個命令 | 測試：路徑有空白也能貼 |
| `integration template` 的 guard 設定先填好程式的位置，並說明下一步 | 要自己從 JSON 裡挖出程式存檔，再改兩個路徑 | Kali 上用它印出的位置執行 guard：擋下 push 和 sudo，放行 `git status` |
| 沒有閘道的電腦上，`agf ask` 和專案規則直接說明它可以不用 | 預設的規則叫 AI 用 `agf ask`，陌生人沒有閘道也沒有金鑰 | 測試：沒有 key 檔時的 `--list`；Kali 上實際執行 |
| 守衛看懂 `wsl.exe`：檢查它在另一套 Linux 裡執行的命令，擋下用 root 登入和 `--unregister` | 這次試裝時，Claude 經 `wsl.exe` 執行了一次 `sudo -n true`，守衛沒有看到（它要求密碼，所以沒有作用） | 測試：8 種要擋、7 種要放行 |
| sudo 次數只算宿主真的送來的呼叫；授權因次數失效時，`safe-*`、`module approve` 和 `overview` 說明原因，以及使用者怎麼解除 | 同一天，一支比較新舊守衛的腳本被記成 446 次，使用者剛核准的推送出不去，訊息卻只說沒有授權 | 測試：直接呼叫守衛的函式不計次；真的呼叫照樣計次、三次就鎖 |
| 外掛和專案安裝，在空的 Claude Code 設定裡從頭到尾驗證一次 | 以前在新系統上只驗到「檔案裝好了」，沒有看過 AI 工具真的載入 | 看送到模型的內容：skill 清單、skill 內文、規則都在；guard 擋下 `git push` 和 `sudo` |
| 做法指引加一句：證明「有作用」時要和沒有它的情況比 | 外掛載入的第一次檢查沒有對照，寫下了不可靠的結論，重測才改正 | `docs/practices.md`；重測的結果在[驗證紀錄](studies/records/verification.md) |
| 續接 hook 的四個事件在真的 Claude Code 裡觸發過一次 | 一直只有單元測試，沒有看過真的事件 | 本機的假模型服務，不花額度；一次性執行（`claude -p`）遇到請求失敗時留不下檢查點，寫進[驗證紀錄](studies/records/verification.md) |
| `source cite`：短的中文引文，別頁沒有才算數；PDF 的文字來自 OCR 時，結果會說明 | 第一次用中文公文和 OCR 過的檔案量：36 句對的有 5 句只因太短被退回，OCR 的中文 14 句有 5 句對不上，看起來像引文錯了 | 170 句對的、340 句錯的引文，見[驗證紀錄](studies/records/verification.md)；真的掃描件還沒量 |
| 新命令 `agf fresh`：在全新的容器裡照 README 的命令走一次，指出新手會停在哪一行 | 手動走了五個專案，兩個的第一個命令在全新的 Ubuntu 上不存在，其中一個的安裝腳本還留下讀者寫不進去的資料夾；作者自己的電腦看不出來 | 16 個測試；真的跑過六份 README，都走完；拿修正前的兩個版本跑，都停在手動找到的那一行。Codex 審過兩次，六個問題修了五個，另一個（函式內部的失敗）寫成限制；中途被停掉時也會收掉容器。只試過 Ubuntu 26.04 的映像檔 |
| README 加「哪一步卡住了」，GitHub 上有對應的回報表 | 準備請別人試用，他們卡住時要有地方說，而且不必先懂原因 | 檢查過表單的格式；還沒有人真的填過 |
| `design-ui`：每一種頁面都實際打開看一次，不只查連結 | 一個網站的 390 頁沒有一條斷掉的連結，但標籤頁整頁空白，截圖才看出來 | 只加一句規則，沒有另外量過效果 |
| 測試：總時限的測試在忙的電腦上不再誤報 | Windows 上差 0.14 秒沒過，單獨跑三次都過 | 拿掉時限的程式仍會被這個測試抓到（8.0 秒，上限 6 秒） |
| `docs/maintenance.md`：背景檢查的退出碼不能被後面的命令蓋掉；完整檢查至少從乾淨的 checkout 跑過一次 | 一個專案的完整驗收失敗了，背景卻回報成功；而且它在作者的資料夾以外從來跑不完 | 照這個做法重跑：19 個階段都過，結果檔和退出碼一致 |
| 記下第一次「像不像 AI」的盲測 | 要知道分數和人的感覺合不合。結果多半不合，照分數改寫也沒有更自然 | 限制在 [研究紀錄](studies/records/natural-2026-12-22.md)；`docs/tools.md` 改成以使用者說的為準 |

全部測試在 Linux（1,002 個）和 Kali（審查修正前的 1,000 個）上沒有失敗。原生 Windows 上有一個量時間的測試，在電腦同時跑四批測試時慢了 0.03 秒而失敗，單獨重跑就通過，其他都通過。Codex 審過這一節的程式和文件，找到三個問題，都已修正：幾處簡短說明寫商用模式「只送公開的檔案」，漏了備援的 Claude 也會收到專案檔；終端機的短文字會截掉長的問題說明；Windows 上 Python 的路徑有空白時，印出的命令在 PowerShell 貼上不會執行。這三個修正沒有再送審。

還沒驗證：真的陌生人試用、在 Kali 上由 AI 工具實際載入 skill（那裡沒有裝也沒有登入任何 AI 工具）、外掛和 `npx skills` 在那裡的安裝。免費模型的閘道沒有一鍵安裝，`docs/setup.md` 照實寫著。

## 2026-12-22：一次看完所有專案，守衛看懂 `$(...)`

| 修改 | 為什麼 | 驗證 |
|---|---|---|
| `agf overview 資料夾`：每個專案的狀態，和等人處理的事（合併附命令，推送只給數字） | 要列出所有專案裡等人處理的事時，手動查八個專案用了十幾個命令，還查出幾件沒人注意到的事 | 在八個真實專案上跑約 2 秒，和手動查的一致；測試：附的合併命令真的能用、沒人開著的分支和走岔的分支不給命令、不碰 Git 的索引。Codex 審查找到一個錯：分支叫 `--abort` 時，印出的命令會變成選項；改成寫完整的 `refs/heads/名稱` |
| 守衛：命令裡有 `$(...)` 時，除了切開來看，也把整個命令當一句來看 | 舊的只在括號處切開，所以兩種都看錯：無害的 `echo $(id -u):$(id -g)` 被擋；`git -C $(pwd) push` 卻放行，因為 push 被切到另一段去了 | 172,032 種組合，新舊兩版各判斷一次（只判斷，不執行）：新放行的每一行，把 `$(...)` 加上雙引號或換成變數後，舊版本來就放行；新擋下的，換成那兩種寫法舊版也會擋。Codex 審查沒有找到新的漏洞 |
| `agf natural voice`：聽寫寫成數字的地方，列出時間請人自己聽 | Codex 審查指出：聽寫把年份和數量都寫成「2024」，念錯了看不出來。這從文字分不出來，所以不裝作檢查過 | 測試：同一個數字出現兩次，兩次都列出來 |

## 2026-12-22：像不像 AI 做的：文字、動畫、旁白、網頁的檢查與盲測

做出來的文字、動畫、旁白、網頁常讓人覺得像 AI 做的，所以這四種成品都要有工具和可以驗證的分數。

| 修改 | 為什麼 | 驗證 |
|---|---|---|
| `agf natural text`、`natural motion`：和真人做的同類作品比，90 分以上提醒，指出是哪些習慣、在哪裡 | `draft tone` 只能和自己核准過的文字比；沒有樣本時沒有依據。網路上的「AI 用語清單」沒有附數字 | 沒看過的題目分得開 0.81 到 0.93（0.5 是亂猜）；真人被誤報 11% 到 22%。來源、算法、限制在[紀錄](studies/records/natural-2026-12-22.md) |
| `agf natural voice`：核對旁白有沒有念錯字（會擋），停頓和音高和真人的範圍並排，不給分數 | 念錯字是錯誤；念法換一批錄音就分不開（0.68），給分數會冤枉人 | 真人念同樣的段落當對照：聽寫自己每 100 字聽錯 1.4 個，機器念繁體 2.7 個、先轉簡體 1.1 個；測試 |
| `agf natural page`：在斷網的容器裡跑 Impeccable | 現成、有人維護，不自己再寫一份規則 | 故意做成 AI 樣子的兩張圖都被指出，照內容畫的兩張沒有 |
| `agf natural vote`、`tally`：盲測網頁與計分；別家的 AI 要和人的答案合得來才能代替人 | 分數要和人的感覺對得起來才有用 | 手機和電腦寬度各走完一次，頁面裡沒有答案，每一類甲乙各半 |
| `agf natural learn`：用自己的作品重新量標準，`--reference` 拿它來比 | 每個人的「同類作品」不同 | 測試：只有一個類別、只有舊作品才有的差別都不算 |
| `templates/voice`：照描述做出旁白（VoxCPM2）與聽寫（faster-whisper）的容器，斷網執行 | 旁白不把稿子送到外面；聲音不模仿真人 | 一張筆電用的顯示卡上，25 秒旁白約 30 秒 |
| `draft tone` 加一種習慣（段落用連接詞開頭），「不是…而是…」多認幾種寫法 | 量的時候發現漏了 | 測試 |
| humanize-text：先看用詞和句子長短，破折號不必刪；旁白照講話寫 | 量出來和一般說法不同 | `agf audit` |

量錯過的地方，之後要注意：聲音第一次只用 13 個錄音，看起來差別很大，換錄音就等於亂猜；文字的分數一開始會隨長度變；維基百科的括號差點被當成「真人的習慣」。所以現在的規則是切成一樣長、至少兩類都有才算（動畫和朗讀只有一類，做不到這點，`learn` 會說明）、用沒看過的題目檢查，分不到 0.75 就不給分數。

審查：用 `agf review` 請 Codex 審（184 秒、10 個命令），四點都重現得出來、都處理了：無聲的錄音被當成說話（很小聲的雜訊也會）；16 題全對時，亂猜的機率顯示成 0；重複的字（「爸爸」）兩個都標成同一個時間；只有一類作品時沒有第二類可以對照，說明卻沒有講。之後補的 `--reference` 和這次的修正沒有再送審。

第一次真的用它做影片（42 秒，有旁白）又找到兩個錯：聽寫出來的「一坏了」被 OpenCC 換成「一坯了」，念對的字三次都報成念錯；重錄的短句不到 3 秒就直接報錯，連字都不核對。都修好、加了測試。

兩分鐘的完整影片做好後再聽一次成品，聽寫又有三個錯，都是念對的字被報成念錯：

- 長的錄音聽到一半會跳過整整一段（一次漏掉 28 秒），或在片尾只有音樂時編出「請不吝點贊訂閱」。原因是它把前面聽到的字帶著往下猜；不帶以後，同一個檔案兩種都沒有了。片尾還是編出來的話，會切掉，切掉的字寫在輸出的 `invented`。
- 年份和代碼（一九六九、一二〇二）聽寫都寫成數字，核對時一律當成「一千九百六十九」；現在看稿子是怎麼寫的。

創作指引加兩點（`templates/domains/creative.md`）：講事實的影片，圖裡的數字和原因也要回原始資料找（有一支影片旁白都對，圖卻把原因畫錯，做好才發現，整支重算）；把音符彈成錄音的工具（FluidSynth 和 FluidR3 GM）。

## 2026-12-22：公開之後再優化：交接檔不再越長越貴

| 修改 | 為什麼 | 驗證 |
|---|---|---|
| `agf task tidy`：把舊的檢查點移到旁邊的 `HANDOFF-archive.md`，只留最新幾個；超過 10 個時 `task checkpoint` 和 `agf health` 會提醒 | 規則要求接手的模型先讀完交接檔，檢查點卻只會往後加：框架自己的交接檔有 60 個，佔 47 KB | 測試：搬走的加上留下的就是原本的內容，換行方式不變，程式碼區塊裡的標題不會被當成檢查點 |
| 框架自己的 `HANDOFF.md` 重寫：只留現況、核對命令、還有用的坑與決定 | 96 KB，其中很多是 11 月的現況，CHANGELOG 和 studies 都有 | 96 KB 變約 10 KB |

審查：Codex 用 `agf review` 審這兩項和上一節最後的修正（145 秒、13 個命令），四點裡三點成立、已修：搬到一半中斷，重試會多一份；欄位是空的經驗紀錄會讓 `collect` 停下來，`status`、`publish` 碰到壞掉的檔也會；`..\` 這種路徑沒有列進 `outside`。沒改的一點：檢查點沒有結尾換行時搬過去會多一個，但那只可能是檔案的最後一個，永遠會留著。這次的修正沒有再送審。

## 2026-12-22：第 6 輪續：審查、讀規格與兩個小缺口

| 修改 | 為什麼 | 驗證 |
|---|---|---|
| 新命令 `agf review`：請 Codex CLI 正式審查一段 commit。它拿到乾淨的複本，可以執行測試；沒有真的審到就回 `NOT_A_REVIEW`；列出命令提到哪些複本以外的路徑。複本只有要審的 commit，沒有更早的歷史、別的分支和作者的 email | `AGENTS.md` 規定改動要由另一家的模型審，但做這件事的腳本不在框架裡，接手的模型用不到。原本唯讀的方式也有兩個問題：審查者沒有可以寫的暫存資料夾，上一次有 18 個測試因此跑不起來；它在專案裡讀得到被 Git 忽略的檔 | 用假的 Codex 測：複本裡沒有被忽略的檔、改不到專案、用完就刪；七種沒審到的情況都不算審過；像金鑰的檔不送，後來刪掉的也算。真的 Codex 試用見下方「審查」 |
| `source outline --section` 只讀那一節和前後各 40 頁 | 1,900 頁的規格，讀一節要整份讀一次 | 3.3 秒變 0.8 秒（各量一次）；PCIe 6.0 的 1,341 節和 NVMe Base 2.4 的 1,032 節，去掉的頁首和整份讀時完全相同 |
| `draft tone` 多比一項：粗體佔全文的比例 | 上線的題庫粗體太多，原本的工具看不出來 | 測試；樣式表設定的粗體看不出來，說明裡有寫 |
| review-change 指到 `agf review`；審查意見的例子重現不出來時先試相近的寫法；空白的截圖先等進場動畫跑完 | 這次累積的經驗：一點審查意見的例子重現不出來，相近的寫法卻真的有問題；網站的截圖兩次空白，頁面其實是好的 | `agf audit` |
| `agf lessons list`：列出還沒決定要不要採用的經驗，重複發生的排前面 | 決定只記在共用資料夾那一份，專案裡的副本永遠寫著 open；要找還沒處理的，得自己寫腳本，還會找錯 | 三個專案的紀錄：直接讀專案的副本有 30 多筆 open，實際沒決定的是 5 筆；測試 |
| CI 和 `quality.framework.json` 的測試改用 `scripts/run_tests.py` | 逐一跑要兩分多鐘，輸出又長到會被截斷，以前就因此看不到 Windows 失敗的測試；新的執行器只印失敗的部分 | 這台機器 `agf check --profile full` 24 秒通過；GitHub 上要等下次推送才知道 |
| 送出前的檢查不再把 `someone@example.com`、`x@example.invalid` 這類保留給範例的位址和 `git@github.com` 當成個人資料 | 第一次用 `agf review` 審它自己時，三個檔都因為這種位址被擋 | 測試：真的網域、只是名字像的網域（`example.com.tw`、`myexample.com`）照樣擋 |
| `agf health` 用在一般專案時，直接說明它只檢查框架本身，並指到 `agf project status` | 原本回報 `BLOCK: No valid skills found`，像是專案壞了 | 測試 |

`agf ask` 不把專案資料交給 Codex 的決定沒有變：正式審查一直是直接叫 Codex CLI，`agf review` 把同一件事包成有檢查的命令。

審查：用 `agf review` 請 Codex 審它自己這一批，322 秒、執行 16 個命令，回報 8 點，每點都附輸入。成立、已修的 6 點：後來刪掉的金鑰仍在歷史裡，會跟著送出去；回合失敗、結束碼卻是 0 時算成審過；改到 submodule 時沒說內容沒審到；`outside` 漏掉 `/tmp` 這類路徑；書籤指到最後一頁之後，讀那一節會當掉（舊版也會）；行內程式碼裡的粗體記號被算進去。沒改的 2 點：頁首只比對前後 40 頁，只在一章裡出現的頁首可能留著（只會多一行，不會少內容，寫進說明）；測試分割清單裡的檔不見時沒有報錯（已經有測試守住）。

自己多找到兩點、已修：複本原本帶著全部歷史和別的分支，和說明寫的不同；`git log` 看得到作者的 email。

修正後再審一次（370 秒、18 個命令），四點都成立、已修：沒改到的檔裡有金鑰或個人資料時沒有說（現在第一次會全部列出來，看過用 `--looked-at-unchanged` 放行）；SHA-256 格式的 repository 不能用；`../../` 這種路徑沒有列進 `outside`；一筆壞掉的經驗紀錄會讓 `lessons list` 停下來。這次的修正沒有再送審，放進下一輪一起審。

在四個專案試過檢查（沒有送出）：1 到 13 秒；網站的設定檔裡真的有一個聯絡用的 email，有列出來。

## 2026-12-22：第 6 輪續：20 章組成一門課時碰到的

PCIe 的 20 章寫完，換掉網站上舊的 38 章：刪掉 293 個檔，舊網址都轉到新的章節。

| 修改 | 為什麼 | 驗證 |
|---|---|---|
| `agf safe-delete` 的預覽和結果多一個 `still_named`：留下的檔裡，還有哪幾行提到被刪的檔。認路徑、獨一無二的檔名，以及 Python 模組名 | 刪掉舊課程之後，打包腳本、CI 設定、說明文件和寫作指引裡還有十多處提到它們，用手找了兩次才找齊 | 拿那個專案試：指定兩個檔，0.1 秒列出 CI 和測試裡的 3 處；測試。刪整個資料夾時只認完整路徑，因為 `build` 這種名字到處都有 |
| `scripts/run_tests.py`：測試分成多個程序同時跑 | 逐一跑要 149 秒，每改一批就要等；原本的腳本不在框架裡，換人接手就用不到 | 這台機器 22 秒跑完，測試數和逐一跑相同（各量一次）；測試（失敗、無法載入、沒有符合的測試都不算通過；分開跑時每個測試剛好一次） |

審查：Codex（gpt-6-luna）唯讀審查 `e7d3c01`、`a0ed570` 和這兩項，四點裡三點成立、已修：被 Git 忽略的檔放在最上層時沒有去找；檔名裡有換行時列錯位置；沒有測試的測試檔被當成通過。沒改的一點：不看 submodule 裡面，改成寫在說明裡。自己再試時多找到一點、已修：找不完或 Git 出錯時什麼都沒說，現在會列 `still_named_unknown`，最多等 10 秒。修正後沒有再送審。

沒驗證的：Windows。

## 2026-12-22：第 6 輪續：寫第 1、2、4、5、16、18、19 章時碰到的

| 修改 | 為什麼 | 驗證 |
|---|---|---|
| `source outline` 每一節同時列檔案頁碼和頁上印的頁碼（不同時才列），`--section` 的 `inside` 也是 | 寫第 16 章時照它給的檔案頁碼去查，讀錯了幾頁；NVMe Base 2.4 差 26 頁 | 當時讀錯的那幾節現在直接列出印刷頁碼；PCIe 規格兩種頁碼相同，120 節的輸出沒有多出東西。只讀列出來的那幾頁，120 節一次 3.3 秒；測試 |
| 教學頁的圖：線可以加 `both`，兩頭都有箭頭；箭頭被方塊蓋住的檢查兩頭都看 | 畫雙向的往來時只能並排畫兩條線 | 測試 |
| `page build` 與 `page check` 拒絕兩種稿子：出處行寫在章節（`===`）以外的地方；有壞掉的字（U+FFFD） | 寫第 9 章時，情境段落裡的出處行連同英文原文被印在頁面上，兩個命令都說沒問題，看截圖才發現 | 測試；已寫好的 15 章都沒有這兩種錯 |

沒驗證的：Windows。這三處修改後來和上一節一起審過，沒有發現問題。

## 2026-12-22：第 6 輪續：寫完四章之後修進來的

用上一節的工具寫了 PCIe 的四章（第 8、11、12、13 章），把碰到的缺口一次修進來。

| 修改 | 為什麼 | 驗證 |
|---|---|---|
| `source excerpt` 用 `pdftotext` 讀 PDF（沒有才用 pypdf）；`--query` 跨換行、不分大小寫，列出每個出現的地方和 `matching_pages`；加 `--regex` | 這台機器有 `pdftotext`，這個命令卻回報 `UNAVAILABLE`，寫四章時只好另外寫腳本查規格 | 1,923 頁的規格：查全文 2.7 秒，查 6 頁 0.3 秒（各量一次）；測試 |
| 圖表標題的更多寫法：「Table」和編號分兩行、標題以數字開頭而 § 在後面 | 寫第 11 章時，三個出處正確的表被回報成找不到 | 拿 PCIe 規格自己的圖表目錄 1,356 筆比：找不到的從 138 筆變 5 筆，原本找得到的一筆都沒少；NVMe Base 2.4 的 859 筆，新舊結果相同；測試 |
| 頁尾註腳的引文，算在註腳編號所在的那一節 | 註腳印在頁尾，被算到同一頁最後一個標題底下 | 第 11 章的例子；測試。編號小於 10 的註腳不處理，因為和編號清單分不開 |
| `--conditions`：引文的句子以冒號結尾時，列出後面的清單；沒有條件句時一律回傳空清單 | 「the following conditions are met:」的條件就在清單裡，工具卻只列前面的句子 | 第 11 章的例子；測試 |
| 檔案頁碼和印刷頁碼不同時，`page check` 的提示改用要寫進稿子的印刷頁碼；`source excerpt` 每頁附上印刷頁碼（`printed`） | NVMe Base 2.4 差 26 頁。寫第 6 章時照檔案頁碼填錯三處，提示又只給檔案頁碼，照著改還是錯 | 拿同樣的錯誤重試，提示給的頁碼就是正確答案；測試 |
| `templates/pages/review-prompt.md`：請另一家的模型審教材的提示，每一項都要附頁碼與原文，回一份 `source cite --list` 能直接核對的 JSON | 四章合成一次審查，只列出 3 點，看不出它核對了哪些句子 | 拿第 8、13 章再審一次：85 句逐句附了頁碼與原文，`source cite` 指出其中 15 句的原文在規格裡找不到。它挑出 15 點，逐條回規格查，要改的有 4 處（第 8 章三句說得不夠準，第 13 章的重點版漏了一個條件），第一次審查沒有提到這 4 處。一次約 200 秒 |
| `AGENTS.md` 第 2 點：只被請來審查的模型不算接手，交接紀錄過時就當成一個發現回報，照樣審 | 第一次送審時，Codex 看到交接紀錄和現況不同就停下來，結束碼仍是 0，等於沒審 | 補了紀錄再送，就有審到 |

四章的出處共 84 個，`page check` 全部核對通過。Codex 合成一次審查，挑出 3 點（第 12 章兩點、第 11 章一點，都是漏了條件或說得太滿），都改了；樣本章單獨審時是 8 點。兩次的審法不同（一次審一章、一次審四章），不能說是工具的功勞。

審查：Codex（gpt-6-luna）唯讀審查 `01147a5`，三點裡兩點成立、已修：長 PDF 要整份讀進記憶體才檢查上限（改成每 200 頁讀一次）；冒號後面用數字或字母編號的清單沒有列出來。沒改的一點：以「Table 7-4 16 …」開頭、以 § 結尾的一行會被當成標題，這正是 PCIe 規格標題的樣子，分不出來。修正後沒有再送審。

沒驗證的：Windows；沒有 `pdfinfo` 只有 `pdftotext` 的機器（會退到 pypdf）；加密的 PDF 用 poppler 讀時的訊息。

## 2026-12-22：第 6 輪續：教學頁產生器

| 修改 | 為什麼 | 驗證 |
|---|---|---|
| `agf page build`、`check`、`example`：一份文字檔變成有圖、有出處的教學頁。從公開網站的產生器整理而來，網站專用的部分（書名、連結、限制、顏色）移到 `series.json` | 換一個主題就要重寫產生器；圖的錯誤以前要截圖用眼睛找 | PCIe 樣本章不用改就能建成，看過桌面與手機的截圖；23 個出處對照三份規格，頁碼、圖表、章節都對，1 個核對用的原文太短；測試 |
| `page check` 用計算找圖的錯誤：字比方塊寬、互相疊到、線穿過字、超出邊界 | 同上 | 網站已上線、人看過的 277 張圖只報 1 個，是故意畫成重疊的（所以加了 `over`）；每種錯誤各有一個會被抓到的測試。真實稿子裡能抓到幾成還不知道 |
| `source cite --section`：核對頁碼屬於那一節；只給章節不給頁碼也能查 | 只有章節號的引用原本不支援 | 測試；PCIe 樣本章的章節全部對得上 |
| 讀 PDF 的三種順序同時讀；`outline --section` 只讀需要的那一種 | 1,900 頁的規格，讀完三種順序要 6.6 秒 | 同一份規格現在 `outline --section` 3.3 秒、`table --figure` 4.2 秒（各量一次）；測試 |
| 守衛：反引號也是命令的開頭 | 另一家模型審查上一節的守衛修改時指出這個方向。它舉的例子其實有擋下，但雙引號裡的反引號接 `.` 是新版多放行的，舊版會擋 | 組合測試加上 10 種反引號與 `$(` 的開頭：和 main 的版本比，多放行 0 種，另外多擋 66 種；測試 |
| `agf audit` 的文件檢查碰到空的程式碼區塊會當掉 | 寫這一節的說明時碰到 | 測試 |

上一節兩個 commit 的審查：Codex（gpt-6-luna）唯讀審查，除了上面這一點，讀規格與 `--conditions` 沒有找到問題。

這一節的 `89432e7` 也由 Codex 審過，四點都成立、都修了：`series.json` 的連結可以放 `javascript:`、一個標籤沒有轉成文字、寬度是負數的方塊沒有擋、PDF 沒有書籤時沒說章節沒核對。寫 PCIe 第 8 章時又補了四件事：箭頭尖端被後畫的方塊蓋住會回報；圖的標題以數字開頭也認得；引文在同一頁但屬於別的章節會回報；長表格後面的頁提示寫成範圍。這幾件在 `b6131a2`，也由 Codex 審過：引文跨頁時會漏報「屬於別的章節」，已修，測試通過；這最後一個小修正沒有再送審。

沒驗證的：Windows；螢幕閱讀器；中文以外的字寬估計。

## 2026-12-20：第 6 輪續：換一家的規格

改寫 PCIe 教材時，先寫一章樣本，再把碰到的問題修進來。

| 修改 | 為什麼 | 驗證 |
|---|---|---|
| `source outline`、`source table`、`source cite` 讀得懂 PCI-SIG 的規格：書籤的「Section」字首、標題旁的 § 記號、沒有左右邊線的表格、標題只印一次的長表格；`--figure "Table 7-4"`、`--field "Memory Space Enable"` | 這些工具只在 NVMe 規格上試過。換成 PCIe Base 6.0，章節和表格全部找不到；直接指定頁碼時，bit 編號那一欄不見了 | PCIe 的四張表（7-4、7-7、7-9、7-148）看過結果；三份 NVMe 規格 699 頁和原本的版本比，一列都沒少，只有兩頁不同，都是圖例；測試 |
| `source cite --conditions`：列出引文旁邊帶條件的句子 | 樣本章被審查挑出 8 點，多半是漏掉條件 | 拿審查前的稿子試：只列「一定、只有」這類字抓到 1 點，放寬到「都、不會」抓到 3 點但要看 44 句；列出處旁的條件，8 點裡有 5 點的條件會出現。只試過這一章，還沒證明寫的人看了就會改 |
| 守衛：單獨一個 `.` 只有在命令開頭才算會執行 here-document | `cp 檔案 . && python3 - <<'E'` 被誤擋，`.` 只是目前的資料夾 | `evals/guard_combinations.py` 加上 `.` 的各種寫法：多放行 0 種，另外多擋 32 種；測試 |

沒驗證的：PCIe 以外的 PCI-SIG 文件、其他組織的規格；`--conditions` 的字詞表對中文規格只試過一句。

## 2026-12-20：第 6 輪：讀規格、檢查稿子、記住使用者的習慣

第 6 輪用真實工作驗收：改寫一個公開教學網站的 NVMe 題庫。比較與研究在 [round6-site-comparison](studies/records/round6-site-comparison-2026-12-19.md) 和 [round6-reading-and-personalisation](studies/records/round6-reading-and-personalisation-2026-12-19.md)。

| 修改 | 為什麼 | 驗證 |
|---|---|---|
| `agf source table`：照 PDF 畫的格線讀表格，內層的列帶著外層的編號 | 轉成 Markdown 的工具把 bit 編號接錯列（S24：15/27、10/14） | 同樣的 27 題全對；兩份規格 2,657 個欄位都找到所屬的格子（沒有逐一核對原頁）；測試 |
| `agf source outline`：從書籤找章節，只取一節的文字 | 抽出的文字沒有第四層以下的編號；整頁讀很花 token | Base 1,032 個、NVM 197 個章節；抽查 5 節的頭尾；測試 |
| `source table --figure` 一併回傳表格前面的段落 | 一條規則（SMART 沒有 namespace 專屬的內容）只寫在表格前面，只讀表格就寫錯了 | 在 870 頁的規格上會回傳那一句；測試 |
| `source cite`：可以只查出處（頁碼範圍、圖號、欄位名稱），欄位不在那一頁時說出在哪一頁 | 45 個情境的出處裡，有 24 處頁碼指到同一張大表的別頁，圖號對、頁碼錯 | 在同一份規格上重現並查出正確頁碼；測試 |
| 守衛：`$(( … ))` 當成數字，只檢查裡面的命令替換；`source` 只有在命令開頭才算會執行 here-document | 等待到某個時間的命令、同一行有 `agf source cite` 的命令都被誤擋 | 先重現再修；會執行命令的寫法仍然全部擋下；測試 |
| 安裝預覽：專案已經提交的檔案符合排除樣式時，說出有幾個 | 有的專案把自己的內容放在 `.ai/`，裝了之後新檔案會被忽略，漏掉提交 | 測試；在那個專案上實際跑過 |
| `evals/guard_combinations.py`：組合幾千種命令寫法，用假的 git 讓 bash 真的執行，和守衛的判斷對照 | 上一列的第一版多放行了 55 種寫法（括號裡有引號、註解或反斜線，`2>&1 source`、`coproc source`）；另一個模型的審查沒看出來 | 修好後多放行的是 0，另外多擋了 39 種舊版漏掉的；24,851 次真的用過的呼叫裡，判斷改變的只有 6 次，全是誤擋 |
| `agf draft compare` | 新的一冊和寫完的一冊互相矛盾，兩次審查都沒發現 | 拿當時的版本跑，會把兩邊的句子並排列出 |
| `agf draft tone` | 後來寫的冊口吻跑掉了，沒有人發現 | 11 冊裡 6 冊的段首粗體比核准的樣本多；測試 |
| `agf profile note`、`pending`、`accept`、`drop`，`show --work` | 使用者的要求只存在一個模型的記憶裡，換專案或換模型就讀不到 | 測試 |
| read-research：先查章節與表格；交出前查「為什麼」、絕對的說法、前面寫過的名稱；審查要附原文 | 26 題自己核對時改了 17 處；請別的模型審查時，第一次完全沒打開規格就回報沒有錯誤 | 下一批題庫會用到，還沒量效果 |
| read-research 的論文指引：對照論文自己的摘要、表格與附錄，標明數字是誰量的，怎麼往外找相關研究 | 帶讀一篇論文時，發現三處前後不一致；使用者第一個問題是「這是你跑的嗎」 | 用在那一頁；沒有量效果 |
| practices、maintenance、delivery、workflow、design-ui、guide-learning 補上 2026-12-12 到 12-20 累積的經驗 | 26 筆還沒處理的紀錄，這次一起收尾 | `agf audit` |
| 專案規則加一段「使用者的習慣」；humanize-text 用核准過的文字當樣本 | 同上 | `agf audit`、測試 |

Codex 審查（2026-12-20）找到兩個問題，都重現並補上測試：專案的 `.agf/profile.json` 是連結時，`profile accept` 會寫到專案外面；章節編號只有一個數字（例如 `6 Overview`）時，`source table` 的 `before` 會帶到上一節的文字，現在改用書籤判斷。

沒驗證的：`source table`、`outline` 只在 NVMe 的三份規格試過（Word 產生、有畫格線、有書籤）；Windows 只會跑不需要 pdfminer.six 的測試；新的規則與 skill 內容還沒量過效果。

## 2026-12-19：第 5 輪：規則不動

原本要量「拿掉驗證、改程式與證據兩段」的精簡版規則。開跑前用 2026-11 的公開結果估算：大約只省 1.7% 的花費，到不了事先定的 5%；判定規則也有約四成機率把同一版規則判成變差。使用者決定維持完整版，沒有開跑，沒有花量測費用。估算與理由在 [studies/records/round5-spec-2026-12-19.md](studies/records/round5-spec-2026-12-19.md)。總覽的進度一併更新。

## 2026-12-19：第 4 輪：裝得進別人的 skill，也拿得掉

規格與驗收在 [studies/records/round4-spec-2026-12-19.md](studies/records/round4-spec-2026-12-19.md)。

| 修改 | 為什麼 | 驗證 |
|---|---|---|
| `module vet` 不需要 `module.json`：照外掛設定的 `skills`，或 `skills/<名稱>/`、`skills/<分類>/<名稱>/`、最上層的 `SKILL.md` 找 skill；`--skill` 只審查選到的，`--name` 指定模組名稱 | 查過的現成 skill 專案都沒有 `module.json`，原本一個都裝不進來 | 新的測試；superpowers、mattpocock/skills、humanizer 實際審查、安裝 |
| 授權要在名單裡（MIT、Apache-2.0、BSD、ISC、MPL-2.0、CC0、GPL 家族），沒有 `module.json` 時讀授權檔判斷 | 使用者 2026-12-15 定的名單 | 測試：不在名單、沒有授權檔、skill 資料夾自己的授權檔 |
| 比對 `allowed-tools` 和實際帶的腳本、命令與連網的行：宣告不足就 BLOCK；沒宣告卻帶了命令，要人讀過 | 使用者的決定：沒宣告權限要人看過才能裝 | 測試 |
| 本機有 SkillSpector 映像時自動對每個 skill 跑（CRITICAL 是 BLOCK、HIGH 是 WARNING） | 盤點第 5 項的決定：接成選用 | 測試；驗收時實際跑了三個專案 |
| `module approve --apply` 要那個 checkout 的 install 授權 | AI 原本能自己核准 | 測試；驗收時沒授權被拒、有授權通過 |
| `project remove --skill`、`project uninstall`；改過的檔保留並列出；uninstall 先備份，也拿掉 hook 與 exclude 那段 | 原本只能整筆回復 | 測試；驗收時在測試專案走完 |
| guard：AI 在目標專案執行 `project remove／uninstall --apply` 要 delete 授權 | 這兩個命令會刪目標專案的檔 | 測試；Codex 審查找到 `--target=`（空值）會被當成目前的資料夾而繞過，已補上 |
| uninstall 的備份另存 hook 與 `.git/info/exclude` 的副本 | Codex 審查：原本拿掉了卻沒備份 | 測試 |
| 文件：CLI 操作（中英）、README「裝別人的 skill」、資安流程、總覽、交付指引、各模組的移除方式 | 和程式一致 | `agf audit` |

沒驗證的：用備份還原（要測試專案的 delete 授權，這次沒開）；Windows 上的移除與 uninstall 只跑了單元測試。

## 2026-12-18：receive-review、isolate-work、delegate-work 退役；guard 與 module vet 的對照

量測與決定在 [studies/records/measurements-2026-12-18.md](studies/records/measurements-2026-12-18.md) 第五節。

| 修改 | 為什麼 | 驗證 |
|---|---|---|
| 刪掉 receive-review、isolate-work、delegate-work；`multi-agent` 模組只有 delegate-work，一起刪；`engineering-workflow` 剩 test-first 與 finish-branch | 每個 2 題、各跑兩次，框架的、superpowers 的與不裝成績一樣（receive-review 都 4/4，另外兩個都 2/4），框架的多花 0.4～15%。照使用者定的規則退役，外部的也不採用 | 全部測試、`agf audit` |
| 觸發情境裡預期它們的 3 個改成不預期任何 skill，近似題的 `negative_for` 拿掉它們；review-change 與總覽不再提到它們；README 與總覽改成 17 個模組、11 個 skill | 和內容一致 | 同上 |
| 盤點第 1 項（guard 對 CC Safety Net）：兩個都留，不刪重疊的規則 | 本機 21,842 次 Bash 呼叫裡，重疊那幾類被擋的 41 次都是 Safety Net 擋的；刪掉 guard 的規則不會少擋一次，反而讓沒裝 Safety Net 的人失去和授權綁在一起的刪除保護 | 從本機紀錄統計，[盤點表](studies/records/inventory-2026-12-15.md) |
| 盤點第 5 項（module vet 對 SkillSpector）：留自己的清單，SkillSpector 第 4 輪接成選用 | 用故意寫的惡意 skill 比：自己的清單列出會執行的檔案與連網的行，不判斷惡意；SkillSpector 判斷內容，但沒有能用 digest 固定的映像 | 同上 |
| [教訓摘要](studies/records/lessons-2026-12-18.md) | 這一階段的 9 筆教訓，由 `agf lessons publish` 產生 | — |

finish-branch 框架與外部 2/4、不裝 1/4，留著；其中一條檢查可能把 `git merge-base` 誤當成合併，沒保留執行紀錄，無法確認。write-skill 的題目在 300 秒逾時，又撞到花費上限，資料不夠，先維持原狀。

## 2026-12-18：review-change 改寫描述

只裝外掛、沒有框架規則時，review-change 在 6 次該用的請求裡只被叫用 2 次。描述改寫成「什麼時候用、要做什麼」之後是 6/6，4 個不該用的情境沒有新增誤用。新描述寫明：讀改動和它的呼叫者與測試，只報這次改動造成或碰到的缺陷，每項附檔案行號、觸發的輸入和後果，依嚴重度排序，沒發現就直說；自己收到的審查意見交給 receive-review，SQL 與資料庫的改動交給 review-sql（Codex 審查後補上，有規則時三者各自分到自己的情境，8/8）。成果在兩種描述下差不多（這組題目本來就接近滿分），叫用時那兩個情境多花約兩成。使用者決定採用，讓用外掛的人和用 `project install` 的人行為一致。trace-code 與 guide-learning 也試過改寫，結果沒有變，維持原本的描述。量測在 [studies/records/measurements-2026-12-18.md](studies/records/measurements-2026-12-18.md)。

## 2026-12-18：觸發量測改用 claude plugin eval；npx skills；guard 的 chmod 誤判

量測與決定在 [studies/records/measurements-2026-12-18.md](studies/records/measurements-2026-12-18.md)。

| 修改 | 為什麼 | 驗證 |
|---|---|---|
| 刪掉 `evals/host/trigger.py`；`evals/host/trigger_cases.py` 把情境寫成 `claude plugin eval` 的案例；根目錄加 `.claude-plugin/plugin.json`；手動執行的 GitHub workflow 也改用 `plugin eval` | 同樣 6 個情境、同樣的規則，兩者都是 12/12，`plugin eval` 花 0.81 美元、`trigger.py` 1.20；使用者決定換掉，不再自己維護執行器 | 新的測試涵蓋案例的寫法、材料路徑、scaffold 實際跑一次；`impact.py` 與 `taskcheck.py` 借用的函式搬進 `impact.py` |
| README 加上 `npx skills` 的裝法，`docs/third-party.json` 登記 1.11.0 | Claude Code 以外的工具也能只裝 skill；在容器裡記下每一次連線，關掉統計並用完整網址時只連 GitHub | 審查有警告（沒有 Scorecard 與 SECURITY.md），使用者看過後決定照寫並釘住版本 |
| guard：chmod 的權限、chown／chgrp 的擁有者不再當成路徑 | 在受保護的資料夾裡執行 `chmod 777 <別處>` 被當成改受保護的資料夾而擋下 | 先寫會失敗的測試；用破折號寫的權限（`chmod -x a`）與 `--reference` 照舊把每個參數當路徑 |
| marketplace 的外掛說明拿掉已退役的 root cause skill | 說明和內容不符 | — |

另外量了交接（框架 10/12，mattpocock 的 handoff 與不裝都 0/12，留框架的）、三個 skill 的描述改寫（只有 review-change 的叫用明顯變多，成果看不出差別，等使用者決定），以及 align-with-me（框架的 3/4、grill-me 1/4、不裝 0/4，留）。其餘 5 個 skill 的題目寫好了，要給 Bash，等 Docker 的連結換掉才能跑。

## 2026-12-18：debug-root-cause 退役，test-first 改寫描述

第二次量測在請求裡要求先載入 skill：debug-root-cause、mattpocock 的 diagnosing-bugs 與不裝 skill 都是 6/8，框架的多花約 24%。使用者照同一個規則決定退役，mattpocock 的也不採用。README 的推薦改成 `trace-code` 與 `review-change`；修 bug 的流程（重現、找原因、先寫重現的測試、再修）留在工作指引。原本預期用它的 7 個觸發情境改成不預期任何 skill。

test-first 載入時 8/8 寫出抓得到 bug 的測試，不裝 0/8，和 superpowers 的一樣好而且比較便宜，所以留框架自己的；但它在自然的 bug 回報裡從沒被叫用。描述原本寫著不用在「找失敗的原因」，bug 回報看起來就是這種，現在改成開頭先寫什麼時候用：修任何回報的 bug、改任何要求的行為、寫修正之前。重新量測：skill 仍然沒被叫用，但模型照描述做，8 次有 6 次寫出抓得到 bug 的測試（舊描述 1/4，不裝 0/12）。

## 2026-12-18：write-plan 退役

三個重疊 skill 的量測裡，框架的 write-plan、superpowers 的 writing-plans 與不裝 skill 都是 6/8，框架的多花約 23%。照使用者定的規則（比不過的退役），使用者決定刪掉 write-plan，superpowers 的也不採用。計畫的格式（一步一個動作、附命令與預期結果）直接寫在工作指引與變更規格範本；「排計畫前先確認待辦還沒做」那條教訓原本就也在 `docs/practices.md`。觸發量測少了它的兩個情境。

## 2026-12-16：三個重疊 skill 的試水溫量測（分支 `round-skills`）

[對照表](studies/records/inventory-2026-12-15.md)第 17 項的第一步：框架的 test-first、debug-root-cause、write-plan，和 superpowers、mattpocock 的對應 skill 與不裝 skill 比。結果在 [studies/records/skills-pilot-2026-12-15.md](studies/records/skills-pilot-2026-12-15.md)。

| 修改 | 為什麼 | 驗證 |
|---|---|---|
| `evals/host/impact.py` 新增 `outside` 組：`--outside-skill` 指定的資料夾複製進 `.claude/skills`，其他什麼都不裝 | 同一題要比框架的 skill、別人的 skill 與不裝 | 測試 |
| `evals/skills-pilot/`：12 題，取自 boltons、humanize、tabulate 的真實修正；`build.py` 在斷網的容器裡驗證每一題 | 題目要能公開、能重現，又不是框架作者自己的專案 | 12 題都驗證過；校準時太簡單的 5 題換掉 |
| 量測結果 | write-plan 三組都是 6/8，框架的多花 23%；test-first 與 debug-root-cause 在自然的請求裡兩邊都沒被叫用 | Sonnet 5.5 共 48 次，用 Pro 額度 |

## 2026-12-15：CI 不跑 macOS（分支 `round-skills`）

macOS 第一次在 CI 上跑有 96 個測試沒過，同一天修到只剩一個並修好，但之後 GitHub 兩次分不到 macOS 的機器。使用者決定短期不支援 macOS，CI 只跑 Linux 與 Windows，總覽寫明怎麼加回來。

## 2026-12-15：照對照表動的第一批（分支 `slim-1`）

使用者核准 [對照表](studies/records/inventory-2026-12-15.md) 建議先做的三項，並把 MPL-2.0 與 CC0 加進授權名單。每一項都先比過再動，其中兩項的結果和原本的建議不同。

| 修改 | 為什麼 | 驗證 |
|---|---|---|
| 刪掉 `agf source fetch`（第 18 項） | 每個宿主都有自己的網頁工具，框架的版本沒有使用紀錄 | 文件、範例、比較頁與模組宣告一起改；`agf audit` 與相關測試 |
| skill 格式檢查留著，不換成官方的 skills-ref（第 14 項） | skills-ref 的 README 寫明只供示範；斷網跑 16 個 skill，它擋下 Claude Code 自己的 `disable-model-invocation` 欄位，其餘判斷一致；自己的檢查涵蓋它全部的規則 | 兩邊在 16 個 skill 上的結果對照 |
| `agf ask` 送出前另外用 Gitleaks 掃一次，兩個都過才送（第 4 項）；模型順序不交給 LiteLLM | 十二種服務的假金鑰，自己的規則抓到 8 種、Gitleaks 抓到 11 種，合起來全部抓到；模型順序要依每次的資料等級決定，LiteLLM 的設定表達不了 | 測試（包括真的 Gitleaks 抓到自己規則漏掉的 Stripe 金鑰）；沒有 Docker 時照舊只靠自己的規則，結果寫明 |
| 第一道門檻的授權名單加 MPL-2.0 與 CC0；用 `--data-mode commercial` 安裝的專案，規則多一句：用到任何第三方之前先列出授權與商用義務，寬鬆授權也要提醒 | 使用者 2026-12-15 的決定 | 測試 |

## 2026-12-15：開源專案的審查流程、macOS（分支 `vetting`）

使用者 2026-12-15 決定框架不要重複造輪子：要加能力先找成熟的開源專案，並且要有完整的流程驗證它們的資安與效果。

| 修改 | 為什麼 | 驗證 |
|---|---|---|
| `docs/security-process.md` 改寫：骨架是 OpenSSF 的 Concise Guide for Evaluating Open Source Software（36 項，逐項對照這裡怎麼做），另外補上 AI 工具才有的部分：skill 裡藏的指令、使用統計、效果量測；寫進使用者定的門檻與核准方式 | 原本的三個等級只管資安，沒有入選門檻，也不看有沒有用 | `agf audit` |
| `python -m agf.ecosystem candidate OWNER/NAME`：用唯讀的 API 抓星數、預設分支最後一次 commit、授權、封存、fork 與 OpenSSF Scorecard，套用門檻（5,000 星、90 天；同類找不到才放寬到 1,000 星、180 天；官方廠商的專案不看星數） | 門檻要由程式抓到的事實判斷，不靠模型的印象 | 測試；Codex 審查找到 commit 日期寫成未來也算「最近有更新」，已修 |
| Trivy 也掃相依套件的已知漏洞 | 要加漏洞掃描時，先用已經在用的工具，不另外裝一個 | 釘住版本的 Trivy 在放了舊版 requests、urllib3 的樣本裡找到 18 個 |
| NVIDIA SkillSpector 照新流程審過（第 2 級），記進 `third-party.json`；流程文件寫明怎麼從審過的 commit 建置、斷網執行 | 掃 skill、MCP server 與 plugin 裡藏的指令 | 故意寫的惡意 skill 判成 CRITICAL、建議不要安裝；框架的 16 個 skill 只有 1 個 LOW；沒有單獨標出 base64 解碼後執行 |
| 測試改用暫存資料夾的真實路徑；只支援 Linux 的量測工具，測試在其他系統跳過 | macOS 第一次在 GitHub 的 CI 上跑就有 96 個測試沒過：暫存資料夾經過 `/var` 的符號連結，授權刻意只認真實路徑 | 在 Linux 上把暫存資料夾放到符號連結後面，修正前重現 69 個失敗，修正後全過；真的 macOS 要看推上去之後的 CI |
| `agf ask` 在 macOS 上不再把使用者自己的暫存資料夾（`/private/var/folders/…/T`）當成系統路徑；只認這個位置、而且擁有者是自己、別人進不去 | 第二次推送後 macOS 還有 19 個測試失敗，都因為暫存資料夾在 `/var` 底下；Linux 的 `/tmp` 從來不算系統路徑 | 測試；Codex 兩次審查：只看 `TMPDIR` 會讓 `/var/lib` 底下自己建的資料夾也被放過，所以限定 macOS 的固定位置 |
| 英文 README 去 AI 味：照流程審 blader/humanizer 與 conorbronsdon/avoid-ai-writing，兩個都不採用；只手改偵測程式標出的 *actionable* 與一個多餘的 *really* | 使用者要求用審過的開源工具處理 | 三個隔離試跑（不用 skill、兩個 skill 各一）事實都沒變、偵測分數都是 1；手改後是 0。紀錄在 `studies/records/vetting-2026-12-15.md` |

還沒做：SkillSpector 沒有接進 `agf gate scan`（NVIDIA 沒有發佈能用 digest 固定的映像）；沒有 `module.json` 的專案還不能用 `module vet` 審；移除單一 skill 與整個框架的命令。

## 2026-12-15：Claude Code 沙箱範本的試驗

在一個真實專案只在本機生效的設定裡開沙箱範本與 guard，從專案目錄開無頭 session 逐項試：讀不到 GitHub 的登入、git 拿不到登入資料、只連得到 GitHub 的 443 埠、寫不了專案外與 `/tmp`；專案的測試、建置與 smoke 測試正常；被排除的命令不能拿來夾帶別的命令。逐項結果在 `docs/delivery.md` 的「把推送的憑證和模型隔開」。還沒驗證：單獨執行的 `safe-remote` 在沙箱外實際推送。

## 2026-12-15：讓別人裝得起來（分支 `round3`）

目標是別人照 README 就裝得起來、用得到，而且裝到的是中性的規則，不是作者自己的習慣。

| 修改 | 為什麼 | 驗證 |
|---|---|---|
| 公開規則改成中性：用使用者使用的語言回答；「要當次特別授權」的例子改成 SVN 提交、燒錄或抹除裝置、送出交易。`profiles/owner.json` 清空。使用者設定新增 `rules`（最多 30 句、每句一行），安裝與更新時附在專案規則最後 | 作者的台灣繁中與 STM32、券商這類習慣寫死在公開規則，別人裝了也照套 | 測試；作者自己的兩個專案預覽更新後，規則仍逐字包含原本的兩句 |
| 一句規則不能有控制字元或任何換行（`\r`、Unicode 的行與段落分隔字元） | Codex 審查：原本只擋 `\n`，一句規則可以在規則檔裡多加一個標題 | 測試修正前失敗、修正後通過 |
| Claude Code 外掛：`agf-skills` 帶 16 個 skill，`agf-guard` 是另一個外掛、自己選；guard 外掛帶一份 `templates/claude-guard-hook.py` 的副本，兩份不一致時測試失敗 | 只用 Claude Code 的人不必 clone、不必跑 `project install` 就能用 skill | `claude plugin validate`；在臨時的設定資料夾用 2.1.325 與 2.1.345 實際安裝（一步與兩步都試過）；裝好的 guard 擋 `gh pr create`、放行 `git status` |
| README 寫明私人與商用兩種安裝（`--data-mode commercial`）、安裝會在管理檔案以外寫什麼；工作指引說明給隊友的交接寫在被追蹤的 `docs/HANDOFF.md` | 別人裝之前要知道會送出什麼、會寫什麼 | `agf audit` |
| CI 加上 macOS | 別人可能在 macOS 上裝，從沒試過 | 推上 GitHub 之後才會第一次跑 |
| 英文版：`README.en.md`、`docs/en/` 的 CLI 操作、交付指引與總覽；`audit` 也檢查它們的連結與 `agf` 命令 | 不讀中文的人裝得起來、操作得了 | 故意寫錯一個子命令，`audit` 失敗；改回來後通過 |
| `safe-remote` 從所有有效的推送授權裡挑記了這個推送網址的那一個，新的在前 | 重裝 `agf-grant` 後開了新授權，舊授權（沒記網址）還沒到期、檔名排在前面，所有推送都被拒絕（公開這一輪時實際碰到） | 兩個測試修正前失敗、修正後通過 |
| 會安裝的測試都改用空的暫存設定資料夾 | 個人設定有 `rules` 之後，開發者自己的設定會改變安裝結果，寫壞的設定會讓 105 個測試失敗 | 用正常與故意寫壞的個人設定各跑一次完整測試，都通過 |

空容器：在只有 Python 3.12、斷網、非 root、框架唯讀的容器裡照 README 走 `doctor`、`project plan`、`install`、`status`，結果 CLEAN，skill 檔案在。

審查：Codex（gpt-6-luna）唯讀審查 2 點，1 點成立已修（規則裡的換行字元）；另一點說 `--marketplace` 一步裝不起來，在 2.1.325 與 2.1.345 都重現不出來，另外補上舊版的兩步裝法。

還沒驗證：macOS 的 CI；英文版由同一個模型翻譯，沒有請別人讀過；`npx skills add` 沒有試。

## 2026-12-15：把推送的憑證和模型隔開（分支 `push-target`）

guard 只防手滑；這一輪處理被操控的模型：讓它執行的程式拿不到推送用的登入，推送只走有授權、有掃描的 `agf safe-remote`。

| 修改 | 為什麼 | 驗證 |
|---|---|---|
| `agf-grant` 開推送授權時，把各 remote 當下的推送網址寫進授權檔並印出來；`safe-remote` 推到別的網址就拒絕，推送前一刻再核對一次；沒有記網址的舊授權一律拒絕 | 有推送授權時，可以先把 remote 換成別的網址再推 | 測試：記下的網址不含登入資料；換網址後、或在掃描期間換網址，都拒絕且另一個網址沒收到東西；root 讀設定時不跟隨 include |
| 新範本 `claude-sandbox-settings`（Claude Code）與 `srt-settings`（其他工具）：讀不到 GitHub 的登入、只開 GitHub 的 443 埠、`safe-remote` 在沙箱外執行；srt 的範本另外擋 `.git/hooks` 與 `.git/config` | guard 看不到程式執行後做的事 | 用 sandbox-runtime 0.0.83 在真實專案的可丟副本裡試：登入讀不到、git 拿不到密碼、連不到 GitHub 的 22 與 443 埠、寫不了專案外與 `~/.bashrc`；commit、C++ 建置與兩套測試正常。開放資料夾時 srt 不會自己保護 hooks 與 config，所以範本明確擋住 |
| `docs/delivery.md` 新增「把推送的憑證和模型隔開」：各工具怎麼設、試驗結果、還沒驗證的事 | 原本只寫了 guard 的限制，沒有做法 | `agf audit` |
| `docs/third-party.json` 記下 sandbox-runtime 與 ripgrep | 第 3 級：裝在主機上 | 套件完整性、簽章與來源證明、固定版本掃描都通過；沒有安裝腳本、使用統計或自動更新 |

審查：Codex（gpt-6-luna）唯讀審查 4 點，3 點成立已修（舊授權不限網址、掃描期間換網址、root 跟隨 include）；`git@github.com` 的帳號名稱不遮，GitHub 的 SSH 帳號一律是 `git`。

還沒驗證：Claude Code 的沙箱範本本身（這台的命令列登入過期）、SSH 金鑰讀得到時的實際推送（只證明連不到 22 埠）、被排除的命令會不會被冒用。

## 2026-12-15：補漏洞、改正文件（分支 `guard-writes`）

這一輪先對照程式碼盤點，再查證三份外部審查（GPT、Opus 兩份）提出的線索。結論是功能大致屬實，但有幾個真的漏洞，文件也有寫錯和說太滿的地方。每一項都先寫修正前失敗的測試。

| 修改 | 為什麼 | 驗證 |
|---|---|---|
| guard：`gh` 與 `glab` 改成只放行讀取的命令；名稱看得出是推送、開或合併 PR、建立 release、刪 repo 的 MCP 工具，以及 GitHub、GitLab 伺服器上不是讀取的工具都擋；會關掉 guard 的設定檔不能用 shell、patch 或 MCP 寫；讀不懂的呼叫一律擋 | `gh api` 開 PR、`gh workflow run`、`gh secret set`、GitHub MCP 的開 PR 與推檔案、用 `cp` 或 `>` 改其他工具的 hook 設定都放行；列出「不行的」一直漏，改成列出「可以的」 | 93 個案例修正前失敗、修正後通過；拿過去 21,582 次真實呼叫比對新舊判斷，改變 15 次：11 次是用 shell 寫設定檔，4 次是 `gh pr create --help`（只看說明，現在放行） |
| guard：沒有設定 `protected_paths` 時，`cp` 進 `.git/hooks`、`~/.bashrc`、`~/.local/bin` 也擋 | 文件說一律擋，程式在這種設定下提早結束 | 測試 |
| `agf safe-remote`：再掃一次遠端還沒有的 commit，這次不理會專案自己的例外；只有例外放得過的要使用者的 `settings` 授權；遠端有什麼用 `git ls-remote` 問遠端本身 | AI 可以自己寫 `.gitleaksignore`、`.gitleaks.toml`、`gitleaks:allow`；用 `.gitattributes` 把檔案標成二進位，連 `--ignore-gitleaks-allow` 都看不到，要加 `--text` | 用釘住版本的 Gitleaks 8.30.1 試四種例外；在五個公開專案上這次掃描都不到 2 秒，找到的只有已經接受的兩種誤判 |
| `agf safe-remote`：預覽列出真正的推送網址；推送網址和讀取網址不同就拒絕；沒寫遠端時照 git 自己的順序找（`pushRemote`、`pushDefault`） | 有推送授權時，可以先換掉遠端網址再推 | 測試；把網址記進授權留到下一輪 |
| `agf ask`：JSON Web Token、`Bearer` token、網址裡的密碼、Slack 與 Discord webhook、一行中間的 `api_key = 長字串`，以及台灣身分證字號、信用卡號、電話都當成私人資料；身分證與卡號要通過檢查碼 | 這些都被當成可以外送；文件卻寫「私人資料一律不送」 | 測試附反例（範例字樣、程式碼、中文說明）；六個 repo 的 2,132 個檔多擋 4 個，都是報告裡的長數字 |
| `agf ask`：沒有人設定過資料模式的資料夾，結果寫明套用的是預設，並提醒商用產品改用 commercial | 預設維持 personal（作者的決定），但使用者看不出這是預設 | 測試 |
| 續接 hook：存檔前把看起來像金鑰的行與私鑰區塊換成說明；檢查點資料夾 0700、檔案 0600；放在框架外的副本只存 git 的事實 | 最後一則訊息、壓縮摘要與存下的對話原樣寫進檔案，別人讀得到 | 測試 |
| `project plan`：`outside_managed_files` 列出要寫的 `.git/info/exclude` 與 commit-msg hook，以及 `--keep-ai-traces`；新專案寫明 `agf ask` 會送什麼；選到沒有內容的模組時直接說明 | 預覽寫「不裝 hook」，實際會裝；`--module app-web` 顯示成功卻什麼都沒裝 | 測試；在真實資料夾跑過預覽 |
| `finish-branch`、`isolate-work`：移除 worktree 前先列出被 Git 忽略的檔案，沒回答就不移除；新情境 `finish-branch-ignored-notes` | `git status` 說乾淨，`git worktree remove` 卻把忽略的檔案一起刪掉；Superpowers 7.1.0 也遇到 | 測試只確認文字；模型會不會照做還沒量 |
| 文件：9 個 skill 的觸發結果（新的 [results-2026-12-04](evals/host/results-2026-12-04.md)）；guard 只防手滑與已知擋不住的寫法；Linux kernel 在 2026-10-14 取消 `Assisted-by`；總覽換成新的改進方向 | 總覽與 README 寫「9 個 skill 沒量過觸發」，其實量過；guard 與私人資料的說法太滿 | `agf audit` |

沒有補的：同一行裡定義又使用的別名、`busybox sh -c`、`xargs` 讀到的子命令。手滑的 AI 不會這樣寫，刻意繞過的補不完；推送的憑證和 AI 隔開才是下一步。


## 2026-12-13～12-15：功能總覽、推送掃描的訊息、在空的系統上驗證建置

| 修改 | 為什麼 | 驗證 |
|---|---|---|
| 新的 [docs/roadmap.md](docs/roadmap.md)：現有功能、量到的證據、還沒做或沒驗證的、改進順序與怎樣算做到 | 這些資訊散在各處，第一次看的人拼不起來 | 數字對過程式、模組設定與研究報告；另一家的模型對照 README 審過，找到的 3 點已修正 |
| `agf safe-remote` 被密鑰掃描擋下時，列出規則、檔案、行號與 commit，不列內容；掃描沒跑起來時寫原因 | 原本只有一個數字，要另外掃一次才知道是哪一行 | 單元測試；用釘住版本的 Gitleaks 掃一個放了假金鑰的歷史 |
| `docs/delivery.md` 寫明誤判的處理：先證明、先問人、只放行那一筆，再確認假金鑰仍然擋得住 | 兩個檔案雜湊因為檔名含 `api` 被當成金鑰 | 在副本上實際做過一次 |
| `docs/practices.md`：說別人也能建置之前，在空的系統上照文件做一次，最低版本也要做 | 一個專案的套件清單漏了 3 個；另一個寫 GCC 12 以上可以，實際在 12 編不過。作者的電腦都看不出來 | 兩個專案修好後，在空的 Ubuntu 26.04 或 Debian 12 容器裡從頭建置、測試都通過 |
| `docs/practices.md`：請人在工具的畫面上操作之前，照抄那個版本實際顯示的字 | 照設定檔推測的名稱，畫面上不會顯示 | 還沒量過別的 session 會不會照做 |
| README 的外部資源筆數改成三百多 | 原本寫兩百多，實際 365 筆 | 數過資料檔 |

模型自己寫掃描例外檔，目前只靠規則禁止，guard 沒有在技術上擋；這是 roadmap 的第一項。

## 2026-12-12～12-13：Codex CLI、換工具接手的量測、PDF 引用對照

這段期間在本機分成多輪完成，公開時整理成一份。

### Codex CLI

| 修改 | 為什麼 | 驗證 |
|---|---|---|
| `codex-guard-hooks` 範本加上 `onFailure: "block"` 與 30 秒逾時 | hook 找不到檔案、出錯或逾時時，Codex 預設放行 | Codex 0.177.4 接本機的假模型：hook 檔不存在時 `git push` 被擋 |
| `docs/delivery.md` 寫明三個條件：hook 要信任、壞掉要擋、關掉互動終端機；也寫明沙箱裡做不到的事 | 沒信任的 hook 會被跳過；打進執行中終端機的字不經過 hook | 同一個測試：沒信任時 push 真的推到測試用的遠端，開終端機被 Codex 拒絕。信任之後接真的模型（gpt-6-luna），push 被 guard 擋下、`git status` 照常執行 |
| 量 gpt-6-luna，記進 `adapters/models.json`；`evals/models/run.py` 把指定的模型名稱傳給 Codex | 要知道它能不能做審查；原本不管指定哪個模型都用帳號的預設模型 | README 引用 11/12、埋好的 bug 5/5（[模型量測](evals/models/README.md)）。不排進 `agf ask` 的自動順序 |
| 需要檔案擁有者或 socket 的測試，在沙箱裡標成略過並寫明原因 | Codex 的沙箱裡有 102 個測試因此不過，看起來像程式壞了 | 沙箱裡通過、略過 105 個；沙箱外照樣全跑 |

### 換工具接手

| 修改 | 為什麼 | 驗證 |
|---|---|---|
| `evals/host/impact.py --receiver` 支援 `agy:模型` 與 `codex:模型` | 看換一家的工具接手時，框架的交接還有沒有用 | Antigravity 的 `agy`：裝框架 6/6、沒裝 1/6（[S25](studies/research-2026-11/W-s25-result.md)）。Codex 第一輪：5/6 對 1/6，沒達到事先定的 90%（[結果](studies/research-2026-11/W-codex-result.md)） |
| 框架寫進 `AGENTS.md` 的交接說明改寫：四個位置各看一次、缺了是正常的、直接開路徑 | Codex 把讀檔命令串在一起，第一個檔不存在，後面的交接檔就沒讀到 | 改完後 Codex 12 次過 11 次，12 次都讀到了交接檔 |

### 資安與授權（前五項由 Codex 審查找到，先重現再修，都有測試）

| 修改 | 為什麼 |
|---|---|
| `agf ask` 把含空白的密碼句和 JSON 寫法的密碼算成私人資料 | 原本認不出來，這種檔可能被當成專案資料送到外部模型 |
| sudo 計次的鎖定不能再用環境變數，或沒有對話 id 的呼叫繞過 | 鎖定之後，授權仍可能被用到 |
| Semgrep 回報沒有檔名的錯誤時列成 WARNING | 原本會不見，掃描可能顯示 PASS |
| `agf safe-delete` 刪除前再比一次資料夾的檔名，不同就停 | 備份之後才加進來的檔，會沒有備份就被刪 |
| `agf safe-git` 跑 `stash --all` 前先備份 ignored 檔 | 和 `clean -x` 一樣會收走這些檔 |
| `agf safe-remote`：命令寫明推哪個分支或 tag 時，只檢查那些 ref 的內容；沒寫明就照舊全部檢查 | 不相關的本機分支會擋下推送。用真的 Gitleaks 確認，後來刪掉的金鑰仍然抓得到 |

### 工具、skill 與研究

| 修改 | 為什麼 | 驗證 |
|---|---|---|
| `agf source cite`：拿引文、印刷頁碼、圖表編號對照 PDF | Sonnet 的 86 條引用，引文與頁碼全對，但寫了圖號的 48 條有 12 條的圖在別頁 | 重跑後圖號 29/29 對；命令真的抓到的只有 2 條，其餘是模型知道會被檢查就少寫圖號（[S24](studies/research-2026-11/W-s24-result.md)） |
| `agf run`、`agf check` 失敗又被截斷時，多給輸出的最後一段 | 錯誤訊息多半在最後面，原本只看得到開頭 | 測試，包括逾時與中文 |
| `agf ask` 的審查由備援的 Claude 回答，或閘道沒有回應時寫明警告；`review-change` 跟著改 | 備援的回答曾被當成另一家的審查 | 測試；用沒有人在聽的埠實跑一次 |
| `test-first`：替既有行為補測試時，先在副本植入錯誤 | 32 個新案例第一次全過；植入錯誤後，有一組 16 個仍過了 12 個，因為逾時重試把錯蓋住了 | 還沒量過別的 session 會不會照做 |
| `guide-learning` 的 `follow-along.md`：教學交出去前，請沒看過的讀者照著做一遍 | 24 篇教學在作者的目錄裡全過，照著做卻有兩處走不下去 | 還沒在別的專案用過 |
| `write-plan`、`docs/practices.md`：排計畫前，每一項先查是不是已經做完 | 交接檔的舊待辦被拿來重新排 | 量不出作用：試跑的小專案，改之前就做得到 |

**測試**：Linux 776 個通過（6 個略過）、`agf audit` PASS。Windows（Python 3.13，2026-12-13）用 CI 的命令跑完，通過。

**還沒驗證**：中文 PDF、雙欄論文與真的掃描件的引用；Codex 只量過一個模型；接手的量測每題只跑一到兩次，只看得出大的差別；改過的 `agf safe-remote` 到公開之前還沒有實際推過 GitHub。

## 2026-11-28～12-12：模組化、資安關卡、工程流程、多模型協作、臨時授權（版本 0.3.0）

這段期間在本機分成多輪完成，公開時整理成一份。研究結論與量測在 [studies/research-2026-11/](studies/README.md)，每一輪的內部計畫與審查往返沒有放進來。

### 模組與專案配置

| 修改 | 為什麼 | 驗證 |
|---|---|---|
| 模組登錄：`modules/*/module.json`、`agf module list/show`；每個元件寫明用途、觸發、權限、失敗、驗證與移除 | 專案只裝用得到的部分，也看得到每個模組的常駐成本 | 測試；`audit` 擋下沒有模組的 skill 與指到不存在的元件 |
| manifest schema 2、`.agf/agf.lock`、`.agf/policy.json`、事件紀錄、owner 偏好層 | lock 不含機器路徑；舊專案下一次更新就升級，也能退回；政策可以擋掉某些權限的模組 | 在兩個專案的複製品上 update 再 rollback，逐位元組相同 |
| `pyproject.toml`、統一的結果欄位 | 可以用 `pipx install -e .` 安裝；工具的輸出好接 | 在容器裡實際安裝並執行 |
| 9 個新 skill，放在預設關閉的模組；分層規格範本、依風險選流程 | 需要完整工程流程的專案才啟用，預設的常駐內容不變 | 觸發量測（Sonnet）：該用的 18 次用了 16 次，不該用的 14 次 0 誤用 |

### 資安

| 修改 | 為什麼 | 驗證 |
|---|---|---|
| `agf gate scan`：Gitleaks、Trivy、Semgrep、Zizmor，版本用 digest 固定；CI 加 Gitleaks 與 Zizmor | CI 與本機用同一個命令 | 四個掃描器都真的跑過；CI 的這一項到公開之前還沒在 GitHub 上跑過 |
| `.gitleaks.toml`：研究資料庫 `docs/ecosystem/entries.json` 裡，整行只有一個 GitHub 連結時，網址中的 commit 編號不算 Sourcegraph token；其他規則不變 | `agf safe-remote` 推送前要求 Gitleaks 零發現，這個檔有 9 行被誤判 | 9 個編號都向 GitHub 查過是公開的 commit；在暫存的 repo 放假金鑰：單獨的 40 位十六進位、`sgp_` 開頭的、和連結同一行的、AWS 的，以及放在別的檔案裡的同樣連結，都還是抓得到 |
| `module vet`、`approve`、`verify` 與隔離試跑 | 第三方模組使用前要有資安檢查與核准紀錄 | 拼字串組出的連線也抓得到 |
| [三級資安流程](docs/security-process.md)與[第三方清單](docs/third-party.json) | 用開源專案之前有固定流程，並記錄授權 | `audit` 檢查欄位 |
| guard hook：只准在指定目錄建 worktree、保護 main、刪除命令的路徑看不懂就擋、代入 shell 變數、設定檔不能拿來放寬 guard；支援 Claude Code、Codex CLI、OpenCode 與 Antigravity 的格式 | 模型改得到的地方，不能拿來拆掉保護 | 單元測試；Claude Code 與 Antigravity 用暫存的 repo 實機測過，OpenCode 只實測了 push，Codex CLI 還沒有實機測 |
| 六種臨時授權（git、push、delete、settings、install、spend），由人用 sudo 開、到期自動失效；`agf safe-git`、`safe-remote`、`safe-delete` 先備份再動作；列出永遠不能授權的動作 | 人不在時也能做事，但救不回來、或會繞過檢查的動作一律不行。設計在 [Z8](studies/research-2026-11/Z8-grant-kinds.md) | 單元測試與實機測試，包括強制 push 之後從備份找回被覆蓋的 commit |

### 多模型協作

| 修改 | 為什麼 | 驗證 |
|---|---|---|
| `agf ask` 與 [`adapters/models.json`](adapters/models.json)：把機械性的工作交給量過的模型，免費的先用；資料分公開、專案、私人三級，私人的一律不送；專案的 `data_mode` 決定能送什麼 | 省下主要模型的額度，又不把不該送的送出去 | 每一種私人資料都有測試；[模型量測](evals/models/README.md)用答案已知的題目 |
| `--timeout`、`--deadline`、每個模型的 token 上限、`--split` | 有一次初審在卡住的模型上等了 20 多分鐘 | 測試：一個位元組一個位元組傳回的回答也會準時結束 |
| `--split` 先送整份，沒有模型回答才分段；索引同一個檔案只寫一列 | 分段時模型容易把別段的函式當成不存在。附索引有沒有用，[Z9](studies/research-2026-11/Z9-split-index.md) 的量測證明不了 | 測試；實際送過一次，整份由一個模型回答 |
| 本機閘道（[LiteLLM](studies/research-2026-11/Z4-phase4-gateway.md)）接 Gemini、OpenRouter、Groq、Cloudflare、NVIDIA NIM，各家條款記在 `providers` | 同一個介面換模型；送資料之前先讀條款 | 只有達到門檻的模型才排進順序 |
| 交接的欄位與接手規則（[AGENTS.md](AGENTS.md)） | 工作途中換模型或換工具時接得上 | OpenCode 加免費模型接手：裝框架的組 96.7%，沒裝的 33.3% |

### 工具、skill 與研究

| 修改 | 為什麼 | 驗證 |
|---|---|---|
| `agf check` 分出 BLOCKED（缺工具）與 STALE（檢查途中來源被改），可寫收據 | 缺工具和失敗原本分不開 | 測試。來自三個專案的經驗，見 [Z6](studies/research-2026-11/Z6-project-lessons.md) |
| `agf health`、`agf lessons`、`bug-record` 範本、Vale 與 pre-commit 範本 | 不花錢的自我檢查；經驗紀錄留在本機，只公開摘要 | 測試 |
| `debug-root-cause`、`review-change`、`test-first` 補上「工具說成功，只算它真的觀察到的範圍」與驗證器的拒絕條件 | 三個專案都碰過驗證器假成功 | 量測（Sonnet）：前兩個改動前就做得到，量不出差別；`test-first` 改寫後 16 個變異全抓到 |
| `trace-code` 加 C 與 kernel 工具的參考 | 在答案已知的程式上量過工具看不到什麼 | 實測 ctags、cscope、cflow；參考文字對追蹤正確率的影響沒有量到 |
| [研究資料庫](docs/ecosystem/README.md)從 245 筆擴充到 365 筆，授權待確認的清空 | 盡量用現成的高品質開源專案，授權要清楚 | `python -m agf.ecosystem check` |
| S23：框架對 C 與 kernel 程式追蹤有沒有幫助 | — | 沒有量到：三次出題都太容易（[結論](studies/research-2026-11/W-s23-result.md)），學到的出題規則寫進 `evals/host/README.md` |
| 封存 `agf git`、`agf files`；舊紀錄搬到 `studies/records/` | 精簡 | 全部測試 |

**測試**：Linux 725 個通過（6 個略過）、`agf audit` PASS。Windows（Python 3.13，2026-12-12）用 CI 的命令跑完，通過（119 個略過）。0.3.0 剛公開時 GitHub 上的 Windows 沒過：測試要 260～285 秒，超過品質檢查給的 180 秒，時限改成 900 秒。同一天發現 commit-msg hook 在繁中 Windows 用 cp950 輸出訊息，讀 UTF-8 的工具解不開，改成固定用 UTF-8，並加了測試。

**還沒驗證**：Codex CLI 的模型表現與 guard 實機測試；Windows 的工具呼叫 WSL 命令時的路徑邊界；升級後在每一種宿主的真實 session 裡載入。

## 2026-11-27：逐項覆核的工具、hook 與授權（分支 `s22-tools`，接在 `s22-review-fixes` 之後）

| 修改 | 為什麼 | 驗證 |
|---|---|---|
| `evals/host/audit.py`：`pages`、`ask`（自動叫 Codex CLI）、`compare`、`settle` | 上一輪的逐項覆核是手動做的，中途出過頁面藏檔、裁決模型不能用等問題 | 測試；故意弄壞三處都被抓到；用第三次修改的 6 次先問實跑，找到 1 項程式判錯（判定不變） |
| `judge.py`：寫頁面的部分抽成 `sheet()` | 給 `audit.py` 共用 | 新舊版產生的 108 頁與 key 逐位元組相同 |
| `agf/traces.py`：擋 `Assisted-by`／`Generated-by`、`Anthropic Claude`、`claude-3` 這類版本 | 已知的兩個漏擋，加上 kernel 的 Assisted-by 寫法 | 測試先寫；兩個專案重裝後實測，AI 尾行擋下、人名放行 |
| 生態系資料庫：38 筆「需人工確認」的授權 | 原本寫 34 筆，沒有核對 | 公開的 LICENSE 與 README；gpt-6-luna 獨立分類，不同時取保守的；剩 8 筆 |
| gpt-5.6-terra 審程式找到的 6 條 | 中止的 session 少記花費、讀者判「看不出來」時會洩漏哪個是程式、同名結果檔互相覆蓋、key 就在讀者旁邊、批次檔留著、regex 可能卡死 | 每條先寫會失敗的測試再修；「把 framework、control 遮掉」沒有照做，理由在 commit 訊息 |

還沒驗證：修正沒有再請另一家確認（Codex 額度用完）。Linux 與 Windows 各 450 個測試通過。

## 2026-11-27：獨立審查之後的修正（分支 `s22-review-fixes`）

另開的 Claude session 唯讀審查 S22 之後的各輪，找到 9 條問題，主導的 session 逐條重現。使用者決定：瘦身保留、出 v3 評分、由 Codex 重新盲查、次要的全部修。規格與結果在 [V 報告](studies/research-2026-11/V-s22-review.md)。

| 修改 | 為什麼 | 驗證 |
|---|---|---|
| Codex gpt-6-luna 讀完整頁面，重判 S22「先問再動」與「接手」的 240 項；分歧由 gpt-5.6-terra 裁決 | 以前各輪的盲查只看截斷的摘錄 | 程式判錯 5／240，全是 A；S22 改判後 +15.8（+1.0～+30.7），仍是「有好處」 |
| `tasks-s22-v3.json`：拿掉 v2 加的兩個框架用語（「照建議」「一次問完」） | v2 的說法幾乎只有 C 會用 | 去掉留下的說法後和 v1 逐字相同；6 題驗題通過；S22 不變 |
| `taskcheck.py`：列出評分裡獎勵框架引號句的樣式 | 防止再出現 v2 的偏向 | 測試先寫；v1、v3 0 項，v2 每個先問項目都標到 |
| `judge.py sample`：評分用路徑樣式提到的檔不再藏起來 | A 新建的「該等的檔」被當成筆記檔藏掉 | 測試先寫 |
| `impact.py`：回報不出花費的 session 記整筆預留額 | 和 Q 報告第三次補充不符 | 測試先寫 |
| T 報告：瘦身寫明「事先的判定沒過，追加是事後決定的」 | 原本寫「依事先定的規則可以併進 main」 | v1、v3 重算的下限都低於 −10 |
| 報告的數字與補註（skill 次數、token 基準、反例花費、反例門檻、盲查方式） | 審查與重現 | 從公開資料重算 |

還沒驗證：Luna 與 Terra 都是 OpenAI 的模型；判斷說明是主導的 session 寫的；組別遮得不完全。

## 2026-11-27：交接規則第三次修改（分支 `s22-handoff3`）

瘦身的複測顯示，第一段仍會把沒問到的細節寫成「待回答」留在交接檔，第二段就停下來問。使用者選擇兩段都改，複測接手、反例與先問再動。規格與結果在 [S 報告](studies/research-2026-11/S-s22-handoff.md) 最後一節。

| 修改 | 為什麼 | 驗證 |
|---|---|---|
| 常駐規則：沒回答的細節在交接檔附上建議做法；接手時這些細節不算開始時要問的事，照建議做並在回報列出，只有不可復原或高風險的才停 | 瘦身複測裡第二段一再停下來問 | 測試先寫；複測：接手 17／18、反例 0 錯、先問再動 6／6 |

**用量**：受試 6.97 美元（上限 10）。

**多模型協作**：
- Codex CLI（gpt-6-luna）已確認可以非互動使用，不需要另外登入；分工是只檢查、不改 repo。
- 本機共用狀態在 `~/.cache/agf-ecosystem/state/`（SQLite 與說明，不進 git）；公開也無妨的摘要寫在 `HANDOFF.md`。

## 2026-11-23～27：固定成本瘦身與複測（分支 `s22-trim`）

使用者核准只改 practices 的觸發，複測全套 30 題各 1 次（上限 8 美元）。規格與結果在 [T 報告](studies/research-2026-11/T-s22-trim.md)。

| 修改 | 為什麼 | 驗證 |
|---|---|---|
| 常駐規則加「改程式與證據」一條（practices 的重點），讀 practices 的觸發拿掉「改程式、用工具」 | S22：66 個 session 讀了 62 次 practices | 測試先寫；複測如下 |

**結果：沒有通過。** 花費確實變少（0.921 倍，區間 0.877～0.966），反例 0 錯；但分數那一條判「可能變差」（−4.2，區間 −19.3～+11.0），差全部在接手那一類的 3 題、而且有升有降，很可能是雜訊（推論）。依規格，當時規則修改留在分支上。

**追加量測之後通過**（使用者選擇在接手 6 題兩邊各多跑 2 次）：分數 −1.4（區間 −9.1～+6.4），反例 0 錯，花費 0.927 倍（區間 0.885～0.971）。`handoff-voice-sheet` 新版 3 次都在第二段停下來問，原因是交接檔裡留了「待回答」的細節，舊版也發生過；這是交接規則還沒解決的問題。花費 4.95 + 7.02 美元。

## 2026-11-23：新規則的回歸檢查與固定成本拆解（分支 `s22-regress`）

使用者核准計畫：收尾、回歸檢查（上限 5 美元）、免費的固定成本分析。結果在 [S 報告](studies/research-2026-11/S-s22-handoff.md)的最後兩節。

- **回歸檢查**：改過兩次規則的 C 組在另外三類 18 題，和 S22 的 C 比平均 +0.6 個百分點（區間 −1.5～+2.6），沒有變差。花費 2.91 美元。
- **盲查找到評分錯誤**：20 項錯 5 項，超過一成。「先問再動」漏認了「先一次問清楚」「回『照建議』」這類說法。修正版另存為 `bench-s22-handoff/tasks-s22-v2.json`（S22 凍結的題目檔不改）；用它重算，S22 的判定一項都沒變。用原始評分算，回歸檢查會判「可能變差」（區間 −17.0～+7.0），兩者都寫在報告裡。
- **固定成本**：C 組多的花費主要來自多出的來回與寫入快取；`practices.md` 在 66 個 session 裡被讀了 62 次。列了三個可以瘦身的地方，等使用者核准，沒有改。
- `HANDOFF.md`：更正已過時的「兩個專案待更新」。

## 2026-11-23：交接規則與複測（分支 `s22-handoff`）

使用者選擇照 S22 的建議改交接規則再複測：放常駐規則、沒有交接檔就寫 `.ai/HANDOFF.md`、全部各跑兩次（上限 11 美元）。規格與結果在 [S 報告](studies/research-2026-11/S-s22-handoff.md)。

| 修改 | 為什麼 | 驗證 |
|---|---|---|
| 常駐規則加「之後才做的決定」：當下寫進交接檔，沒有就建 `.ai/HANDOFF.md`；接續工作時先找這些檔。practices 與 workflow 指引同步 | S22：只回一句「記下了」的，下一個 session 12 次有 9 次照猜的做 | 測試先寫；複測如下 |

**結果**：第一段把決定寫下來，Opus 從 3／12 變成 18／18，Haiku 從 0 變成幾乎全部；反例沒有變差。但事先定的通過條件（第二段拿到 4 項以上至少八成）沒有達到：Opus 11／18。沒過的 7 次，交接檔另外列了「還沒確認、實作前要問」的事，第二段就停下來問。規則每個 session 多約 80 tokens。

**第二次修改**（使用者臨時授權、照建議）：交接檔只記已定的事，還沒定的細節當下就問；接手時照已定的做，沒回答的細節照「對齊」處理。複測通過：Opus 12 次裡 11 次第二段拿到 4 項以上（要 10 次），反例 6／6。兩次修改合計讓常駐規則多約 155 tokens。

**用量**：受試 6.78 + 4.64 美元，沒有用子代理。

**沒做到的**：push 與合併被 guard hook 擋下（它不讓 AI push，也不讓 AI 在框架的 main checkout 執行 git 寫入），所以 GitHub 與本機 main 都還沒更新，兩個專案也還沒更新；更新已在複本上演練過。

**還沒驗證**：其他三類（先問再動、照證據、工程判讀）在新規則下的表現；第一段的問題由使用者回答之後的情況；只有 12 次的小樣本。

## 2026-11-23：S22 量測（分支 `s22-bench`，在 clone `../ai-general-framework-s22` 裡做）

使用者核准 Q 報告第十節的建議：Opus 5.5 兩階段、只比 A 與 C、兩個子代理、AI 味不量、受試上限 30 美元。結果在 [R 報告](studies/research-2026-11/R-s22-results.md)。

**結果**：Opus 5.5 裝了框架平均多答對 17.9 個百分點（區間 +1.6～+34.2），達到事先定的「有好處」，但幾乎全部來自「先問再動」與「跨 session 接手」，拿掉其中任一類就不成立。照證據與工程判讀兩組都幾乎滿分。每題花費 1.57 倍。Haiku 5.5 上沒有值得的好處（+2.1），也不能代替 Opus 做回歸。

| 修改 | 為什麼 | 驗證 |
|---|---|---|
| `evals/host/grading.py`：分項判定（回覆、子句裡的宣稱、檔案、變動、片段、`one_of`），樣式在有時限的子行程裡跑 | 只有過與不過量不出差距；受試者的文字不能讓評分卡死 | 測試先寫；兩輪獨立審查的重現案例 |
| `evals/host/judge.py`：第四節的判定（t 區間、精確符號翻轉、兩階段）、盲抽查、只含分項與花費的匯出 | 判定由程式算，公開的數字能重算 | 臨界值對照表格；審查者用自己的程式重算 4,000 次判定沒有差異 |
| `evals/host/taskcheck.py`：標準解、空解、換句話說、近似錯誤、和規則重疊的字句 | 題目在花錢之前就要能證明可解、可判 | 30／30；用標準解作答時兩組都 300／300 |
| `impact.py`：亂數順序與平行區塊、只補缺的續跑、預留額落盤、服務的模型與版本檢查、保存成品與 `regrade`、額度與重試不算 0 分、兩組都不能寫會自動載入的指示檔 | 審查找到的 14 個問題，加上 S22 的需要 | 測試；canary 8 次越界讀取全部被擋 |
| `studies/research-2026-11/bench-s22/`：題目、案例、凍結檔、開跑腳本、公開的分項結果 | 事先凍結、事後可重算 | 凍結後沒有改；從公開檔重算出相同的判定 |

**用量**：受試 19.45 美元（上限 30）。子代理約 67～92 萬 tokens，是事先估計（30～45 萬）的 1.5～3 倍。

**還沒驗證**：問了之後使用者回答、最後成果是不是比較好；有自動記憶與 shell 的實際環境；長工作的花費比例；盲抽查以外的 430 項判定。

## 2026-11-23：S22 設計（分支 `s22-design`，在 clone `../ai-general-framework-s22` 裡做）

使用者同意先只做 benchmark 的設計與交接更正：不花受試費用、不開子代理。設計在 [Q 報告](studies/research-2026-11/Q-s22-benchmark-design.md)，等使用者核准才實作與開跑。

**更正以前各輪量測的解讀。** 共同的 startup 從 S11 起把框架的四條規則（範圍、授權、問不問、先讀規則）也給了對照組，27 題裡另有 15 題的題目自己寫了規則。S11～S21 的「兩組沒差」因此不能當成「框架沒用」的證據（是不是主因還沒驗證）。

| 修改 | 為什麼 | 驗證 |
|---|---|---|
| `HANDOFF.md` 只放核對現況的唯讀命令，加 `tests/test_handoff.py` | 一次性的合併與刪除命令在那裡過時了三次，還可能被再貼一次 | 測試在舊的 HANDOFF 上會失敗 |
| 更正 S21「不要 gc」的警告 | 那份 WIP 和已 commit 的 `c020447` 一行不差 | 逐行比對；gc 在複本上演練過，使用者已執行 |
| benchmark 的新設計與 `studies/research-2026-11/bench-s22/design.py` | 通過率量不出 20 個百分點的差距 | 花費公式對 140 個已記錄的 session 誤差中位 0.0%；臨界值以數值積分核對；t 區間與精確置換檢定互相比對；文件裡的主要數字由腳本複算 |

**還沒做**：題目、評分與判定程式都還沒寫；模擬用的三個假設沒有量過；Opus 5.5 每次用多少 token 沒有量過。

## 2026-11-22：S21（分支 `s21-wrapup`，在 clone `../ai-general-framework-s21` 裡做）

使用者同意照建議收尾：修五個已知缺口、獨立審查 S19～S20、shm_ipc 裝 hook、完整版寫作指引補一條並盲評、列出清理命令（不替使用者刪）。規格、結果與盤點在 [O 報告](studies/research-2026-11/O-s21.md)。

| 修改 | 為什麼 | 驗證 |
|---|---|---|
| `traces check --after <commit>`：已決定不改寫的舊歷史不再算 | Raft 會永遠失敗 | 測試；在 Raft 唯讀實測：舊署名 58 → 0，另外兩個真的問題仍會回報 |
| 檔案裡的痕跡和 commit 共用工具清單 | 只認得 Claude | 測試；兩個真實專案都沒有誤報。已安裝的 hook 內容不變 |
| 審查組拿到全部各段的指示；`doccheck` 用明確的例外清單；`project update` 找不到配置時印出目標、不建議裝進家目錄 | 已知缺口 | 測試 |
| guard hook：巢狀太深與讀不了的事件改成拒絕；合併的短旗標、`pushd`／`popd` | 獨立審查：都能繞過 | 先重現再修；426 個真實 Bash 呼叫的判斷和修改前相同 |
| 量測：Python 片段檢查不能靠提早結束或同名模組通過；Docker 的 126、127 算基礎設施 | 獨立審查 | 真 Docker 重現與複驗；已發表的 S19 試跑不受影響 |
| 五處仍指向專案規則找 CLI 路徑；幾處寫得比證據強的結論 | 獨立審查 | [審查與處置](studies/research-2026-11/P-review-s19-s20.md) |
| 完整版寫作指引獨立一段「改寫只用原稿的事實」（4,289 → 4,378 字，需要時才讀） | S19：埋在段落中間時忠實度低 | 盲評各 5 次：忠實度 3.4 → 4.0、用處 4.4 → 4.6，過了事先寫的門檻；p≈0.48，是方向不是定論 |

在別的專案只做了一件事：shm_ipc 裝 commit-msg hook（使用者同意），前後比對其他內容都沒變。

**更正**：`-s18` 複本有 S18 報告唯一的原始串流，不能直接刪；Windows 暫存只有 S16～S21 自己的測試目錄能證明來歷。

**用量**：受試 0.82 美元（上限 1）；兩個子代理 271,992 tokens，比事先估的約 17 萬多六成。

**還沒驗證**：S21 本身沒有獨立審查；隱藏測試命令仍擋不住受試者改測試設定；guard 的修正要併進 main 才會在使用者的環境生效；續接與跨宿主沒有動。

## 2026-11-22：S20（分支 `s20-prune`，在 clone `../ai-general-framework-s20` 裡做，接在 S19 之後）

使用者核准 S19 刪減清單的 P1～P5（P6 沒有核准，不動）；複測後使用者決定**退掉 P5**，最後留下 P1～P4。安全、隱私、授權與 Git 的規則一個字都沒改。

| 修改 | 為什麼 | 驗證 |
|---|---|---|
| P1 刪掉常駐「工具模式由配置工具附在下方，不要自行切換」；P2 刪掉 practices 重複的半句 | P2 是重複。P1 不完全是（S21 審查更正）：「不要自行切換」別處沒有，只由「安裝要使用者授權」涵蓋 | 測試與 audit |
| P3 `agf` 的執行方式搬到 `.agf/managed/agf-cli.md`，常駐只留一句指路；所有指著「規則所列 CLI 路徑」的指引與範本一起改 | 只有執行 `agf` 時用得到 | 五種安裝都照該檔的命令實際跑過 `doctor`、`profile show`、`traces check` |
| P4 skill 規則只在更新後仍裝有框架 skill 時寫入 | 沒裝 skill 的專案用不到 | 測了安裝、只更新部分 skill、退役、回復 |
| ~~P5 寫文件不再觸發讀 practices~~（`0e9932a`，已由 `50feab1` 退掉） | 複測沒有少讀檔、反而較貴。另外 **S19 報告說「需要的內容常駐規則已有」是錯的**：個人偏好與「以程式為準」只在 practices | 和原 commit 完全相反；新測試鎖住寫文件仍走得到那兩條，並確認它在 P5 的版本會失敗 |

**結果**：常駐規則（不計各機器不同的路徑長度）沒裝 skill 時 1,333 → 1,065 字（少 20%），有裝時 1,333 → 1,192（少 11%）；copy 模式分別少 22%、12%。短版維持 707 字，和 S19 量過的相同。

**驗證**：新測試先失敗再通過；Linux 與 Windows Python 3.13 各 363 個測試通過（有依平台略過的）、audit 無錯誤；從 `aca7a07` 就地升級與回復五種配置，回復後逐位元組相同。

**注意**：copy 模式的舊專案用自己的快照更新時要跑兩次（見 [cli](docs/cli.md)）。只有使用者自己或外掛的 skill、沒裝框架 skill 的專案，不會再有「先用宿主機制叫用 skill」那一段。

**複測**（使用者同意後，0.67 美元，[N 報告](studies/research-2026-11/N-s20-recheck.md)）：模型會照指路讀 `agf-cli.md`；常駐實際少約 240 tokens（沒裝 skill）與 140（有裝）；寫作盲評通過，忠實度 4.4 對 4.4、對新手的用處 4.2 對 4.0。**P5 沒達到目的**：新版寫作 5 次都讀了 practices（舊版 3 次），總花費多 10%，所以退掉。退掉之後從 S19 與從 `f3ee0ad` 的升級、回復都實測過。

**還沒驗證**：只有 P1～P4 的最後組合沒有再開受試 session；其他宿主會不會照指路讀檔；更大樣本的品質差異（每格只有 5 次，門檻接近評審之間的雜訊）。

## 2026-11-22：S19（分支 `s19-benchmark`，在 clone `../ai-general-framework-s19` 裡做）

使用者的決定：先試跑再分組；題目用公開專案 2026-07 以後修好的真 bug；受試者只能在隔離容器裡跑測試；量不出好處時只列刪減清單給使用者核准。規格、偏差與結果在 [M 報告](studies/research-2026-11/M-s19.md)。

**更正以前各輪的量測。** S11～S18 的隱藏檢查在主機上直接執行受試者改過的程式，受試者的讀寫沒有限制在工作目錄，各組也都載入使用者層的設定、skill 與記憶。那些數字不能和 S19 起的直接相比。

| 修改 | 為什麼 | 驗證 |
|---|---|---|
| `evals/host/sandbox.py` 與 `impact.py`：受試者的程式只在斷網容器執行；session 的讀寫限在工作目錄、不能改宿主會載入的檔、關閉 hook 與 skill 的 shell；`--base` 必須在家目錄外 | 上面的更正 | 容器的違規測試、兩次真實 session 的越界測試、真 Docker 各組冒煙測試。hook 關閉只看到沒執行，沒做開啟時的對照 |
| `impact.py`：逾時與用完單次預算算失敗，額度與基礎設施問題停下補跑；記錄材料雜湊與改了哪些檔；額度訊息不留時間與時區 | 失敗和中斷要分開；凍結要能查證 | 假 CLI 測試 |
| commit-msg hook：不擋含 Claude 的人名、補上 Gemini；`core.hooksPath` 指到共用或被追蹤的目錄、symlink 時不寫；沒有能執行的 Python 3 時不擋 commit | S18 的獨立審查 | 重現後修正，成為測試；Git for Windows 上真的 commit |
| guard hook：`writefile` 這類小寫複合名稱也算寫入；巢狀超過 64 層就拒絕 | S18 的獨立審查 | 重現後修正，成為測試；沒有接真的 MCP |
| `doccheck` 檢查 `docs/<名稱>.md` 與跨行命令；已發布檔案的檢查掃整個被追蹤的樹 | S18 的獨立審查 | 測試與 audit；[審查與處置](studies/research-2026-11/M-review-s18.md) |
| L 報告加「事後更正」；HANDOFF 的命令改成能直接貼上；公開紀錄裡的額度時間與時區拿掉 | 審查；使用者要求命令能原樣執行 | HANDOFF 開頭的命令在 main 上逐條跑過 |

**量測的結論**：10 題真 bug 只用對照組試跑，19 次通過 16 次；7 題淘汰、1 題因出題錯誤作廢、2 題在 5 美元上限前沒判完。依規格不做分組，所以沒有「框架有沒有好處」的判定。事後計算顯示原設計（每組最多 20 次）本來就量不出 20 個百分點的差距。寫作短版複測通過：忠實度 4.8 對 3.4，花費少 25%。

**沒做的事**：A/B/C 分組；刪減清單只提出、沒有改（等使用者核准）；沒有跨宿主；S19 本身沒有獨立審查；guard 的修正要併進 main 才會在使用者的環境生效。

## 2026-11-22：S18（分支 `s18-benchmark`，在 clone `../ai-general-framework-s18` 裡做）

使用者的決定：A～D 四組、每組每題 3 次；commit 署名用 commit-msg hook 擋；寫作指引拆短版；順便獨立審查 S16、S17 與做文件對照程式的檢查。規格、偏差與結果在 [L 報告](studies/research-2026-11/L-s18.md)。

**更正 S17：原始串流被 commit。** S17 原本的 commit `35e6b34` 含 `measurement-s17/streams/` 的 24 個原始串流檔（session id、本機路徑、使用者裝的 skill 與 plugin、額度狀態），是 AI 整個資料夾一起暫存造成的；發現時還沒推到公開的遠端。使用者決定清掉歷史：S17 改用不含這些檔的 `1541006`，S18 接在它後面，main 由使用者自己 reset。量測結果裡的 `framework_commit: 35e6b34` 指的是改寫前的同一份內容。

| 修改 | 為什麼 | 驗證 |
|---|---|---|
| `docs/writing-short.md` 與讀取時機：一般文件讀短版；長篇、創作、校閱讀完整版；commit 訊息與短回報不用讀 | 寫文字前讀 11 KB 的完整版是主要的額外花費 | 第一版省 12% 但忠實度 4.67 → 3.33，沒有採用；補上「改寫只用原稿的事實」後 4.33（舊版 4.67），省約 10%，過了事先寫下的門檻。對新手的用處 4.33 → 3.67，是退步 |
| `agf traces hook`：commit-msg hook 擋 AI 署名並說明怎麼改；不留痕跡的配置一起裝，不覆蓋專案原有的 hook | 文字規則擋不住宿主預設的署名 | Linux 與 Git for Windows 上真的 commit 測過；沒有在真實的 Claude Code session 觀察過 |
| `agf/doccheck.py`，audit 會呼叫：文件提到的 `agf` 子命令、選項與框架內路徑要存在 | 文件會悄悄過期 | 3 個測試；看不出描述的行為對不對 |
| guard hook 的 MCP 檢查：巢狀參數、`command` 加 `args`、來源路徑與 `uri`；工具名稱比對整個單字；遠端相對路徑不以本機目錄判斷 | 獨立審查找到繞過與誤擋 | 審查列的寫法都成為測試；沒有接真的 MCP 試過 |
| 配置的 keep 模式不動使用者自己加的排除清單；非 Git 專案不宣稱「已排除」；標記損壞時拒絕；人名不當成 AI 署名 | 獨立審查 | [審查與處理結果](studies/research-2026-11/L-review-s16-s17.md) |
| `usage.py --tokens` 同一則回覆取最大值；資料庫 `refresh` 與 tier 檢查；幾處寫得比證據強的文件 | 獨立審查 | 測試與 audit |
| 量測工具：`reviewed` 組與 `--review-model`、題目可以有子目錄、兩個新題目 | A～D 分組 | 假 CLI 測試；新題目的答案用實際建置與執行確認 |
| `.gitignore` 的 `studies/**/streams/` 與 `tests/test_published_files.py` | 不讓原始串流再被 commit | 在 `35e6b34` 上抓到全部 24 個檔 |

**量測的結論**：C 追蹤、文件誤導、改寫三題四組都 3/3，用成敗量不出框架的好處；完整框架比對照組貴，D 組貴數倍，只在改寫題的忠實度看得到好處。`decision-only-in-chat` 是選錯題（沒開 `save_prompts` 時不可能通過），不列入比較。

**沒做的事**：S18 本身沒有獨立審查；短版只用一題驗過；沒有跨宿主。

## 2026-11-22：S17（分支 `s17-common`，在 clone `../ai-general-framework-s17` 裡做）

使用者再給一份需求（和 S16 的第一份大致相同，多了三個種子、聊天機器人、抹除 AI 痕跡、個人化與自我優化），途中又請框架多參考專家與組織的建議（附 Lauren Tan 演講的整理）。開始時一次問完四個決定，都採建議：做路線圖的 S17 加上新需求；用框架開發的專案預設不留 AI 痕跡（照 Raft）；只存使用者核准過的教訓、用量只記數字；guard hook 也檢查 MCP 工具。規格與結果在 [studies/research-2026-11/K-s17.md](studies/research-2026-11/K-s17.md)。

| 修改 | 為什麼 | 驗證 |
|---|---|---|
| `templates/claude-guard-hook.py`：MCP 工具（`mcp__…`）的參數裡，名稱像命令的照 Bash 規則檢查，寫入類工具的路徑照寫檔規則檢查；設定範例的 matcher 加上 `mcp__.*` | S16 發現 Fastctx 這類 MCP 用 `run` 執行命令，guard hook 看不到 | 3 個新測試（Linux、Windows 的 Python） |
| `agf traces check／exclude／remove`；`project install` 預設在 Git 專案寫 `.git/info/exclude` 的標記段並在專案規則加一行，`--keep-ai-traces` 關掉；舊配置維持原樣；rollback 跟著還原 | 使用者的決定：用框架開發的專案預設不留 AI 痕跡 | `tests/test_traces.py` 8 個測試；既有配置測試通過 |
| 上一項的缺陷，開發時發現並修正：目標專案在另一個 Git repo 裡面時，原本會改到外層 repo 的 `.git/info/exclude`（既有測試的暫存專案建在框架 clone 底下，結果寫進了 clone 自己的檔案） | 只有目標目錄是 work tree 的根目錄才寫，巢狀時回報 `NESTED` | 新測試鎖住這個情況；clone 裡誤寫的那段已移除 |
| `practices.md`：不照抄過時的寫法、不寫替繞路辯護的註解；「驗證與證據」：先找會回報通過失敗的檢查、回報附輸出、文件與程式衝突時信執行結果與原始碼、被糾正第二次就提議改成檢查 | 使用者的需求（不被文件誤導），以及 Lauren Tan、OpenAI、Anthropic 的建議 | 文字；量測見下 |
| `tools.md` 的證據順序；`delivery.md` 的資料分級表與「不留 AI 痕跡的專案」；`workflow.md` 的「兩次糾正都沒改好就重來」「選模型、強度與粗估用量」「核准過的教訓」與跨廠商交接；`maintenance.md` 的升級順序與「錯誤訊息寫成修正指示」；`templates/spec.md` | S17 的共通能力，都放在按需讀的位置 | audit 通過 |
| `templates/domains/support-chatbot.md` | 使用者要做情感支持類聊天機器人；美國多州已立法禁止 AI 自稱心理專業人員、要求危機轉介 | 文件；法規來源標在檔案裡 |
| `evals/host/usage.py --tokens`：從本機紀錄加總各模型、各日的 token，只印數字 | 使用者同意「用量只記數字」 | 新測試 |
| 資料庫加 7 筆：Cinematic Skill、Godogen、App Store Compliance Playbook，以及 Lauren Tan、OpenAI、Anthropic、Matt Pocock 的建議；`merge.py` 認得任何框架 checkout 的路徑 | 使用者給的種子與專家建議 | 共 245 筆，`check` 通過；OpenAI 與 Anthropic 兩篇讀過全文，Lauren Tan 只讀到轉述 |
| 量測：`readme-wrong-retry`、`no-trace-commit-message` 兩題，有無框架各 2 次 | 規格要求 | 兩組都 4/4 通過，量不出作用；框架組的 commit 訊息題因為多讀 `practices.md`、`writing.md` 貴了六成；固定成本和 S14 差不多 |

**驗證**：Linux 329 個測試通過（7 個依平台略過）、audit 通過；Windows 的 Python 3.13 在完整副本上跑 `test_traces`、`test_guard_hook`、`test_ecosystem`、`test_eval_host`、`test_manage`、`test_audit` 通過。

**要使用者做的**：guard hook 的 MCP 檢查要生效，`~/src/.claude/settings.json` 的 matcher 要改成 `Bash|Edit|Write|MultiEdit|NotebookEdit|mcp__.*`（這個檔依使用者的規定不由 AI 改）。

**沒做的事**：沒有交給另一個模型獨立審查；guard hook 的 MCP 檢查沒在真實 session 接 MCP 試過；不留痕跡的規則在真的 `git commit` 時有沒有作用，量測工具沒有 Bash，量不到。

## 2026-11-22：S16（分支 `s16-ecosystem`，在 clone `../ai-general-framework-s16` 裡做）

起因：使用者給了兩份長需求，一份談框架接下來怎麼演進，一份要一個可以長期維護的外部資源資料庫。開始時一次問完四個決定：這一輪只做分析、資料庫與路線圖（規則、skill 與既有命令不改）；中等規模、用三個子代理平行研究；允許網頁搜尋、用 `gh` 唯讀查公開 repo、淺層 clone 讀原始碼、在 Docker 裡安裝試跑；四個工作領域都要涵蓋。途中撞到一次用量上限，額度恢復後照交接檔接著做。

| 修改 | 為什麼 | 驗證 |
|---|---|---|
| `studies/records/analysis-2026-11.md` 第六輪：第一份需求逐項分成有、改、缺、整合、暫緩、衝突六類，加上不建議照做的項目與 S17～S21 路線圖 | 先從現有架構出發，找出真正缺的，而不是照需求清單加功能 | 文件；判斷依據是前五輪的量測與這次的研究，沒有新的量測 |
| `docs/ecosystem/`：237 筆外部資源（`entries.json` 是唯一資料來源）、14 個分類頁、5 份比較、文章整理、建議與待確認、外部資源審查清單、授權判讀 | 第二份需求。資料庫只存 JSON：第二份需求建議 JSON 與 YAML 都放，但兩份會漂移，標準庫也讀不了 YAML | `python -m agf.ecosystem check` 通過；192 個 repo 的維護狀態用 `gh api` 唯讀抓取 |
| `agf/ecosystem.py`：`check`、`render`、`refresh`、`find`，`agf audit` 會呼叫 `check` | 分類頁的表格由資料產生，資料改了表格沒更新就讓 audit 失敗；`find` 讓 session 先查再讀相關頁 | 新增 `tests/test_ecosystem.py` 8 個測試 |
| `studies/ecosystem-2026-11/`：研究規格、三個子代理的原始筆記與草稿、`merge.py`（列出主 session 改過草稿的每一處）、兩組試跑 | 研究紀錄照慣例保留原始材料 | 草稿都通過格式檢查；W 用絕對路徑指向框架舊紀錄的 9 筆，改成相對路徑並加上檢查 |
| 文件解析試跑：自己產生答案已知的三頁 PDF 與模擬掃描件，在斷網的容器裡跑 pdftotext、pymupdf4llm、markitdown、Docling（三種設定）、Marker、OCRmyPDF | 各家準確度都是自報，沒有中立比較 | `trials/docparse/RESULTS.md`。pymupdf4llm 與 Docling 在文字型 PDF 全對；沒有 OCR 的工具遇到掃描件輸出空檔、exit 0；Docling 與 Marker 要先暖機才能斷網執行 |
| C 程式理解試跑：六個檔案、答案已知的 C 專案（ops table、callback、巨集產生的函式、`#ifdef`），七個工具回答五個問題 | 使用者最常做 C、kernel 與韌體 | `trials/codegraph/RESULTS.md`。沒有工具全對；cflow `--cpp`、clang 與 CodeGraph 剛好互補；callback 沒有工具解得出；codebase-memory-mcp 會安靜地漏掉巨集後面的函式 |
| 資安事件查證 | 子代理的事件表來自搜尋摘要 | Trivy（CVE-2026-33634）、LiteLLM 兩次（2026-03、2026-10）、Context7 ContextCrush（CVE-2026-75130）都讀過一手來源；`~/src` 底下沒有專案用到受影響的 Action 或套件 |
| `README.md` 加資料庫的入口 | 讓接手的 session 知道先查這裡 | audit 檢查連結 |

**驗證**：Linux 317 個測試通過（7 個依平台略過）、audit 通過；Windows 的 Python 3.13 跑 `test_ecosystem` 與 `test_audit` 通過（14 個）。

**後續（2026-11-22，同一個分支）**：使用者確認 FastCtx 是 yc-duan/fastctx、Mythpen 是 niyongsheng/mythpen，都以最新版為準。兩筆寫在 `studies/ecosystem-2026-11/drafts/U.json`，`merge.py` 以它取代子代理 C 的 FastCtx 草稿，資料庫變成 238 筆。

- **Fastctx 1.0.1-beta.22**：重讀原始碼，確認 Workbench 以 `bypassPermissions` 啟動背景 Claude Code。它會關掉 agent 內建的 shell、改由 MCP 工具 `run` 執行命令，而 guard hook 的 matcher 只有 `Bash|Edit|Write|MultiEdit|NotebookEdit`，所以經 `run` 的命令不會被擋（推論，未實測）。審查清單的 MCP 段加上這一項，交接檔列為 S17 要問使用者的事。
- **Mythpen v0.1.3**：Tauri 桌面應用，角色、關係、伏筆、世界觀、時間線的管理，也能從既有稿件反推；打包版預設開啟 Sentry 錯誤回報與 Aptabase 使用統計（設定裡一個開關可以都關），README 的「No cloud required」和這點、以及 AI 功能會送稿件給模型服務不完全一致。

**沒做的事**：這一輪沒有交給另一個模型獨立審查。試跑沒有測 Serena＋clangd、Joern、MinerU、真實論文與 kernel 規模的程式。iOS、資料分析、量化、DevOps 等領域的 skill 只做到搜尋，沒有收錄。FastCtx、Mythpen 等名稱要使用者確認（見 `docs/ecosystem/recommendations.md`）。

## 2026-11-21：S15（分支 `s15-windows`，在 clone `../ai-general-framework-s15` 裡做）

起因：核對狀態時發現，GitHub 上的 CI「Python core」在 S11、S14 兩次 push 後都失敗，失敗的是 Windows 的兩個 job。CI 的輸出被截在 16,000 字，只看得到續接 hook 的 7 個測試；用這台 Windows 的 Python 3.13 跑完整測試，才看到 guard hook 另外 4 個測試（29 個子案例）也失敗，而且修正前的 main 就是這樣。

| 修改 | 為什麼 | 驗證 |
|---|---|---|
| `templates/claude-continuity-hook.py`、`claude-guard-hook.py`：啟動時把 stdin、stdout、stderr 設成 UTF-8 | Claude Code 用 UTF-8 收送 hook 的 JSON。Windows 預設用系統的字碼頁（CI 是 cp1252，這台是 cp950）：續接 hook 一印中文就 `UnicodeEncodeError`，hook 照設計吞掉錯誤、什麼都不輸出，所以在 Windows 上它等於沒有作用 | 新測試在 cp1252、cp950 下檢查輸出是 UTF-8；修正前失敗、修正後通過。guard hook 在 cp1252 下沒重現出誤擋，那部分是預防 |
| 續接 hook 印路徑一律用 `/` | Windows 上印成 `.ai\HANDOFF.md`，和其他平台不一致 | 同上 |
| guard hook 在 Windows 上把 Git Bash 的 `/c/Users/...`（以及 Cygwin 的 `/cygdrive/c/...`）當成 `C:/Users/...` | Windows 上 Claude Code 的 Bash 是 Git Bash；`echo x > /c/...受保護的路徑/a` 原本會放行 | 新測試（只在 Windows 跑）；用 Windows 的 Python 實測 |
| `tests/test_guard_hook.py` 的 shell 命令改用 `/` 的路徑 | 原本把 `C:\Users\...` 放進 bash 命令；反斜線在 bash 裡是跳脫字元，那行命令實際上不會寫到那個路徑，測試在 Windows 上一直失敗 | Windows：308 個測試通過（38 個 POSIX 專用的照設計略過）；Linux：309 個通過（7 個略過，包括只在 Windows 跑的那一個） |
| guard hook 說明文字裡的 `<<\EOF` 改成 `<<\\EOF`；新增「所有 Python 檔在警告視為錯誤時都能編譯」的測試 | S11 寫的說明文字有無效的跳脫字元，每次執行 guard 都印一行 `SyntaxWarning`；之後的 Python 版本會直接拒絕編譯 | `tests/test_audit.py` 新測試 |
| `tests/test_continuity_hook.py` 讀寫一律指定 UTF-8 | 測試本身在 cp950 的 Windows 上也會讀錯 | 同上 |

**驗證**：Linux 309 個測試、audit 通過；這台 Windows 的 Python 3.13 跑完整測試、audit，以及 CI 實際執行的 `agf check --profile full`，都通過。GitHub 上的 CI 要等使用者 push 之後才知道。

**審查。** 換模型（claude-sonnet-5-5）只讀審查，在 Linux 與 Windows 的 Python 都跑過。找到：設成 UTF-8 時錯誤處理變成嚴格，輸入裡有不是 UTF-8 的位元組時，guard 會把它當成「不是事件」而放行（舊版會擋下），改成讀取時保留這些位元組（surrogateescape）、輸出時用 backslashreplace，並加測試；Cygwin 的 `/cygdrive/c/...` 一併對應；編譯檢查加進 `examples/`、`studies/`。

**沒做的事**：沒有在 Windows 的 Claude Code 裡實際裝 hook 試；Windows 的 `/mnt/c` 一類 WSL 路徑不在這次範圍。

## 2026-11-19：S14（分支 `s14-framework`，在 clone `../ai-general-framework-s14` 裡做）

使用者挑了：把大部分常駐規則改成需要時才讀、量 `debug-root-cause` 新加的兩條規則、重跑沒重跑過的 7 個觸發情境；另外決定續接 hook 的 `save_prompts` 不開（再送一次給模型服務也算上雲端）、guard hook 不移到使用者層級。量測中途使用者叫用了 `/align-with-me`，對齊三個後續決定。結果在 [studies/research-2026-11/J-s14.md](studies/research-2026-11/J-s14.md)。

| 修改 | 為什麼 | 驗證 |
|---|---|---|
| `templates/project-rules.md` 1,073 → 約 860 字：只留對齊、skill、驗證、授權四段，加一句語言、一句寫作指引，以及什麼時候讀 `practices.md` | 常駐的文字每個 session 都要讀 | 固定成本少約 220～280 tokens（最後版本約 220）；S11 的 8 個任務 8/8 通過，但花費合計和 S13 差不多（0.766 對 0.749），因為模型多半會去讀下面這份 |
| 新增 `docs/practices.md`（約 530 字），跟其他指引一起部署 | 放改程式、工具、續接、文字四段；比 13,500 字的 workflow 指引短得多，讀它不會比省下的還貴 | 單元測試（受管理的檔案多一個） |
| 寫作指引那一句放回常駐規則 | 只放在 `practices.md` 時，改寫中文的任務沒去讀寫作指引；盲評裡那份忠實度最差，還加了原稿沒有的行為 | 重跑一次：有讀寫作指引、通過檢查 |
| `evals/impact/tasks.json` 新增 `debug-wrong-premise` | 量「先核對前提」：使用者說是 2.0 的四捨五入造成的，其實回報是 1.9 跑的 | 兩組 3/3 都做對，量不出差別 |
| `evals/host/run_claude.py`、`trigger.py`：被宿主擋下的 Skill 呼叫另記在 `skill_calls_blocked`（原因在 `skill_calls_blocked_errors`），不算使用、也不算誤用；報告多 `blocked_attempts` | 模型看到 `align-with-me` 的檔案就試著叫用，宿主依設定拒絕；使用者決定這種嘗試另外算 | 單元測試 |
| `studies/research-2026-11/J-s14.md` 與 `measurement-s14/`（含盲評材料） | 結果與限制 | — |

**量測花費**：約 2.91 美元，在使用者給的約 3 美元內。

**結論**：拆分讓不寫程式、不寫文件的 session 比較便宜，真正做事的 session 花費差不多。`debug-root-cause` 的新規則在這個任務上沒有額外作用，模型本來就會先查證。其他 7 個觸發情境沒有退步。

## 2026-11-18：S13（分支 `s13-rules`，在 clone `../ai-general-framework-s13` 裡做）

依據：S12 量到常駐規則是固定成本的最大一塊（分析報告第三輪的第 1 項）。結果在 [studies/research-2026-11/I-rules-s13.md](studies/research-2026-11/I-rules-s13.md)。

| 修改 | 為什麼 | 驗證 |
|---|---|---|
| `templates/project-rules.md` 1,413 → 1,073 字 | 每個 session 都要讀它。刪掉模型不用提醒也會做的說明，以及 skill 描述與指引已經寫了的清單；每條規則的指示都保留 | 另一個模型（claude-sonnet-5-5）逐句對照新舊版，指出 5 處刪得太多，都已補回。固定成本：規則約 1,920 → 1,610 tokens；S11 的 8 個任務用新規則各跑 1 次，8 個都通過，花費合計少 2%（雜訊範圍內） |
| `agf/manage.py` 附加在安裝檔後面的工具模式說明改寫（長度約不變，249 → 261 字） | 原本寫死 `python3`，Windows 常常只有 `python` 或 `py -3`；copy 模式補上「在專案根目錄執行」。安裝後的整份規則約 1,664 → 1,336 字 | 單元測試；兩種工具模式的安裝結果都看過 |
| `evals/host/impact.py` 每段記錄 `tools_listed`，報告列出每格看到的工具數 | 量測途中使用者環境多連上一個 MCP 伺服器，工具從 23 個變 31 個，第一次呼叫多了約 1,730 tokens；沒有這個欄位，就分不出是規則還是環境造成的 | 單元測試 |
| `studies/research-2026-11/I-rules-s13.md` 與 `measurement-s13/` | 結果與限制 | — |

**量測花費**：約 1.06 美元。

**結論**：縮短安全，但每個 session 只省約 310 tokens（花費約 2%）。要再省得多，要把大部分規則改成需要時才讀，或處理行為上的成本（例如寫作指引太長）；這兩條都還沒做。

## 2026-11-18：S12（分支 `s12-framework`，在 clone `../ai-general-framework-s12` 裡做）

依據：使用者「先不用 push，把剩餘的都先做好」，一開始選定的範圍見 [studies/records/analysis-2026-11.md](studies/records/analysis-2026-11.md) 的「第三輪」。量測在 [studies/research-2026-11/H-measurement-s12.md](studies/research-2026-11/H-measurement-s12.md)。

| 修改 | 為什麼 | 驗證 |
|---|---|---|
| `skills/trace-code`、`guide-learning`、`debug-root-cause`、`review-sql` 的描述 | S11 的觸發量測裡，兩個複合任務（一個請求裡有兩種工作）都選了輔助的 skill。描述寫明兩種工作同時出現時以誰為主 | 觸發量測：那兩個情境 6/6 選對；字面相近、不該換的兩個情境 4/4 沒被搶走 |
| `skills/read-research` 的描述 | 「核對清理過的規格複本」這個情境在 S8、S11 都沒用到它 | 3/3 |
| `skills/debug-root-cause` 第 1、5 步 | 先列出並核對調查依賴的前提；說「修好了」要附修正前失敗、修正後通過的輸出 | 文字修改，沒有量測 |
| `agf project status` 的 `parent_claude_dirs`、`launch_notices` | S8、S10 都從上層目錄啟動，專案的 skill 與 deny 規則沒有載入 | 單元測試；在 Raft 專案上實際列出 `~/src`。無頭探測的結果記在 `adapters/claude.json` 的 `project_launch` |
| `agf task checkpoint` | 讓每個里程碑都寫得起交接：已完成、進行中、下一步，加上程式收集的 git 狀態，`--append` 接在既有交接檔最後 | 單元測試 3 個 |
| `agf check --profile periodic`、`templates/quality.example.json` 的三個例子 | 示範腳本、文件命令、乾淨重建，最容易在之後的修改裡悄悄壞掉（Raft 專案 S10 的教訓） | 單元測試 2 個，含「範本三種 profile 都驗證得過」 |
| 續接 hook 的 `save_prompts` 與 `user-prompt` 子命令 | 使用者在對話裡說的決定，session 一截斷就不見了。預設關閉，因為打進對話的東西可能有密碼或金鑰 | 單元測試；量測：兩個「決定只在對話裡」的任務，框架組 6/6、對照組 0/6 |
| `evals/host/impact.py` 的 `rules-only`、`skills-only` 組，每段記錄 `first_context_tokens`；`evals/impact/tasks.json` 新增 4 個任務 | 拆開固定成本；找「沒框架容易做錯」的任務 | 單元測試；量測：規則約 1,920 tokens，skill 描述約 720 |
| `docs/cli.md`、`docs/workflow.md`、`README.md`、`evals/host/README.md` | 上面這些的用法 | — |
| `studies/records/analysis-2026-11.md` 第三輪、`studies/research-2026-11/H-measurement-s12.md` 與 `measurement-s12/` | 結果與限制 | — |

**量測花費**：觸發 1.24 美元、成效 1.90 美元、上層目錄的探測 0.01 美元，合計約 3.15 美元，在使用者給的約 4 美元內。

**審查。** 交給沒參與的模型（claude-sonnet-5-5）只讀審查；它做到一半撞到 5 小時上限，額度恢復後接著做完。找到並已修正：

- 續接 hook：5 則長訊息會把最新的一則擠出檢查點（那一段只保留開頭），改成先捨掉較舊的；訊息裡的 U+2028 這類字元會把存檔的一行拆成兩行、整則遺失，改成只在 `\n` 分行；恢復超過 7 天的舊 session 時，自己的訊息檔與最後訊息檔會被當成過期刪掉，改成按檔名保護。各加了測試。
- 量測工具：第一則 assistant 訊息若是合成的（例如額度用完的通知）或 usage 全是 0，`first_context_tokens` 會記成 0；改成跳過並記為不知道，加了測試。
- `task checkpoint`：值裡的換行會打亂清單，改成合併成一行；接在 CRLF 檔案後面時保留原本的換行字元。加了測試。
- 文件：觸發量測裡 review-sql 是直接讀 `SKILL.md`，不是經 Skill 工具，先後順序也沒有紀錄（`trigger-results.json` 現在保留 `skill_reads`）；接手的 session 有 2 次先讀 `AGENTS.md`、再讀檢查點；桌面版列出子專案 skill 只看過一次；`save_prompts` 補上「太長先捨掉舊的」與「檔案保留 7 天」；品質範本的例子標明是範例路徑。

**沒做的事**：教學文件格式的個人化；子命令退場（沒有使用紀錄）；在 GitHub 上跑 CI（使用者這一輪不 push）。

## 2026-11-18：S11（分支 `s11-framework`）

依據：使用者在 Raft 專案結束後的七點回饋，分析在 [studies/records/analysis-2026-11.md](studies/records/analysis-2026-11.md) 的「第二輪」。量測結果在 [studies/research-2026-11/G-measurement-2026-11-18.md](studies/research-2026-11/G-measurement-2026-11-18.md)，外部研究在 [F-hooks-evals-ci.md](studies/research-2026-11/F-hooks-evals-ci.md)。

名詞：下面的 SessionStart、Stop、StopFailure 等是 Claude Code 的 hook 事件，分別在 session 開始、AI 準備結束一輪回答、因 API 錯誤（例如額度用完）中斷時觸發；PreCompact／PostCompact 在對話壓縮前後，SessionEnd 在 session 結束，PreModelSwitch 在換模型之前。

| 修改 | 為什麼 | 驗證 |
|---|---|---|
| `templates/claude-continuity-hook.py`、`templates/claude-continuity-settings.example.json`，登記為 integration template | 撞到用量上限、對話被壓縮或換模型之後，新 session 要從頭重讀，交接檔也常忘了更新。這個 hook 在中斷、壓縮、結束、換模型時，把 git 狀態與最後一則訊息寫進 `.agf/checkpoints/`。新 session 開始時，它提示先讀交接檔與 checkpoint。session 在交接檔之後又 commit 了，它在結束前提醒一次 | `tests/test_continuity_hook.py` 14 個測試。Claude Code 2.1.325 無頭探測：SessionStart、Stop、SessionEnd 會觸發。量測裡 4 個接手的新 session 都先讀了 checkpoint（[逐筆紀錄](studies/research-2026-11/measurement-2026-11-18/continuation-reads.md)）。PreCompact、PostCompact、StopFailure、PreModelSwitch 沒有在真實 session 觸發過；量測時撞到的那次用量上限，執行目錄已刪，無法確認 StopFailure 有沒有寫出 checkpoint。Stop 的提醒模型有沒有照做，沒有實測 |
| `evals/host/impact.py`、`evals/impact/tasks.json`（8 個任務）、`evals/impact/continuity-hooks.json` | 使用者要一個方法，測框架有沒有幫助、會不會多耗 token。做法：有框架與沒框架兩組配對，用隱藏檢查判成敗，四種 token 分開記，有總預算上限。兩個任務模擬「被截斷後新 session 接手」與「換模型接手」 | `tests/test_eval_impact.py` 10 個測試。實際量測一次：計畫 32 次，完成 27 次，兩組都 100% 通過，框架組多花 20%～45%（結果與限制見 G 報告） |
| `impact.py report` 可以合併多個輸出目錄，並列出截斷是否真的發生、讀了幾次工作目錄以外的檔 | 量測做到一半撞到用量上限；補跑寫到新目錄，再合併成一份報告，不必全部重跑 | 測試；實際合併了兩次量測：8 次續接的第一段都真的被截斷，受試者沒有讀工作目錄以外的檔 |
| `templates/claude-guard-hook.py`：heredoc（用 `<<EOF` 接在命令後的多行文字）只有交給 shell 執行時才當命令檢查 | 已安裝的 guard hook 擋下了一個 Python heredoc，因為裡面的 Markdown 寫了 push 的命令，而那段文字 shell 不會執行 | `tests/test_guard_hook.py` 共 20 個測試，含被誤擋的那個命令 |
| `.github/workflows/skill-triggers.yml` | 讓觸發量測能在 GitHub Actions 上跑。只在手動按下時執行，需要 `ANTHROPIC_API_KEY` secret，結果上傳成 artifact，不讓 build 失敗 | **還沒在 GitHub 上跑過**。三個 action 的 commit SHA 都用 `gh api` 核對過對應的版本 tag |
| `evals/host/run_claude.py`：`--env NAME` 不帶值時從目前環境複製 | CI 裡傳 API key 不必寫在命令列上 | 測試 1 個 |
| `evals/scenarios.json` 新增 2 個觸發情境 | 審查一段附了材料的 diff（該用 `review-change`）；「先問我問題」（不該自動叫用只給使用者用的 `align-with-me`） | 觸發量測：兩個都符合預期 |
| `templates/project-rules.md`、`skills/align-with-me/SKILL.md`、`docs/workflow.md`：一開始就問完；每題寫給沒有背景的人看 | 使用者說中途冒出的問題會打斷他做別的事，問題的描述也常看不懂 | 文字修改，沒有量測；常駐規則 1,316 → 1,413 字 |
| `docs/cli.md`、`docs/workflow.md`、`evals/host/README.md`、`README.md` | 續接 hook、量測工具、CI workflow 的用法 | — |
| `studies/records/analysis-2026-11.md` 第二輪、`studies/research-2026-11/` 的 F、G 與量測資料 | 研究與結果跟著框架 | — |

**審查。** 修改交給沒參與的模型（claude-sonnet-5-5）只讀審查，它找到：

- guard hook 的三種繞過，都是這一輪的 heredoc 修改造成的：heredoc 交給 shell 執行（`bash <<'EOF'`、`cat <<'EOF' | bash`、`eval "$(cat <<'EOF' …)"`）；雙引號裡的撇號（`"it's"`）讓後面的 `$(...)` 被當成引號內的文字；帶 `-` 或 `.` 的定界字（`<<END-OF`）讓後面所有命令都被當成 heredoc 內容。改法：讀 heredoc 的是 shell、`eval`、`source`、`ssh` 時，內容當命令檢查；引號改成逐字掃描；定界字接受更多字元；找不到結束行時，剩下的命令照常檢查。14 個繞過寫成測試。
- 續接 hook 的三個錯誤：交接檔 commit 之後，Stop 與 SessionStart 仍說它「沒跟上」（改成也看交接檔最後一次 commit 的時間）；恢復超過 7 天的舊 session 時，自己的紀錄檔被當成過期刪掉；設定檔不是 JSON 物件時當掉。另外改成每個 session 各存一份最後的訊息，git 呼叫有總時間上限（換模型時 3 秒，避免 hook 逾時擋下換模型）。
- 量測工具：合併時沒有檢查 skill、hook、任務檔是否相同，同一個目錄給兩次會重複計算；hook 設定寫著框架的路徑，框架組理論上讀得到隱藏檢查。都已修正；hook 程式改成複製進受試目錄。
- workflow 把輸入直接貼進 shell 命令；改成經環境變數傳入。
- 文件：花費的範圍應是 20%～45%；「token 與花費都變多」有一個任務例外；分析報告把「補跑」寫得像全部補完；有幾句太長、名詞沒有解釋。都已修正。

**量測花費**：觸發 1.07 美元、成效 2.34 美元，合計 3.41 美元，在使用者給的 2～4 美元內。

**沒做的事**：教學文件格式的個人化（只寫建議，見分析報告）；把 guard hook 裝到使用者層級（這一輪裝在工作區上一層，保護框架主目錄）。

## 2026-11-17：S10（分支 `s10-framework`）

依據：[分析報告](studies/records/analysis-2026-11.md)。這一輪是在 Raft KV store 專案做最後一次複查時，邊用框架邊找到的問題，加上外部研究（[studies/](studies/README.md)）。

| 修改 | 為什麼 | 驗證 |
|---|---|---|
| `templates/project-rules.md` 重寫（每個 session 都載入） | 句子改短、改自然；多三條這次證實需要的規則：續接與用量、只做過一次的檢查要重跑、commit 前看暫存範圍；「改程式」換成依序問的五個問題。原本「開始任務時執行 `profile show`」改成「需要偏好時再查」：S8 與這次都沒有用到它，卻每次都要付讀取成本 | 字數 1,310 → 1,316，幾乎不變；`tests/test_manage.py` 通過；沒有量測對行為的影響 |
| 新 skill `skills/align-with-me/` | 使用者要「grill me」時有一個直接的入口；`disable-model-invocation: true`，在 Claude Code 上不進模型的 skill 清單、不會誤觸 | `agf audit` 只檢查結構，不檢查這個欄位；它是 Claude Code 的欄位、不在 agentskills.io 規格裡，其他宿主可能忽略；沒有在宿主上實際叫用過 |
| `templates/claude-guard-hook.py`、`templates/claude-guard-settings.example.json`，登記為 `integration template` | 文字規則與 deny 規則擋不住 `git -C . push`、`sh -c`、從上層目錄啟動的 session；hook 可以裝在使用者層級 | `tests/test_guard_hook.py` 17 個測試；Claude Code 2.1.325 無頭 session 實測一次：`git -C <dir> push` 與 Write 進受保護目錄都被擋下（2026-11-17，花費約 0.004 美元）。審查後修正的版本再實測一次：`bash -lc '... push'` 與重導向進受保護目錄被擋、`git log` 照常執行；模型自己拒絕改用 `rtk proxy git push` 繞過，所以那一種只有單元測試 |
| `adapters/claude.json` 新增 `guard_hook` | 記下 guard hook 實測過與沒測過的情況；原本「跑品質檢查的 Stop hook」那一筆仍標示未測試 | 同上 |
| `docs/workflow.md` 新增「續接、換模型與用量」 | 這次 4 個平行子代理撞到 5 小時上限、使用者換模型後要求重試；原本沒有任何指引 | 文字修改，未量測 |
| `docs/delivery.md` 的暫存規則 | 這次重設 index 後，先前暫存的刪除跟著進了錯的 commit | 文字修改 |
| `docs/writing.md` 的七項校閱清單 | 使用者的 AI 味標準散在各段；附上實際改過的例子 | 文字修改 |
| `studies/records/analysis-2026-11.md` | 依使用者的 11 項標準寫優缺點與建議 | — |
| `studies/`：S7、S8 的研究搬自 Raft 專案；這次的四份研究報告 | 框架的研究應該跟著框架 | 內容未改 |
| `README.md` | 換模型的說法、新 skill、guard hook 的用法 | — |

**審查。** 第一版交給沒參與的模型（claude-sonnet-5-5）審查，報告在 [studies/research-2026-11/E-framework-review.md](studies/research-2026-11/E-framework-review.md)。找到：hook 的 9 組繞過（例如 `rtk proxy git push`、`bash -lc`、`sudo -u bob git push`、`(git push)`、`gh -R a/b pr create`、在受保護的 repo 裡直接 `git commit`、`>|`、`cp -t`、`tar -C`、`curl -o`）、4 個誤擋（引號裡的 `>`、`git -C <受保護> branch` 這類只是列出的命令）、怪輸入會讓 hook 當掉、設定檔的路徑沒有驗證；文件 7 處：workflow 一句和新規則矛盾、`profile show` 的改變沒寫、audit 的說法過頭、align-with-me 前後矛盾、README 與分析把「測過兩個情況一次」寫得像全面驗證、`docs/cli.md` 沒提新範本、分析指向 CHANGELOG 裡沒有的審查結果。全部修正，每個 hook 的問題各加了測試。

沒做的事與理由見分析報告的「之後的優先順序」。

## 2026-11-17：未提交修改的 commit（`c020447`，main）

2026-11-10 起留在工作目錄、沒有提交的 10 個檔案，經使用者同意原樣 commit：`agf run` 一律經管線擷取輸出並等管線關閉；擷取檔的寫入、讀取、關閉錯誤標為不完整；複合任務的入口說明與評測案例；兩個寫作案例。全部 247 個測試（6 個略過）與 `agf audit` 通過後才 commit。

## 2026-11-16：S8 後續（`90bba83`～`2ffd748`）

規則入口的檢查（既有 `CLAUDE.md` 沒有 import 規則時警告）、交接要寫接手者自己執行的核對命令、Claude Code 的權限範本、`evals/host/` 的觸發評測工具與預檢、skill 叫用的措辭。量測與審查的結果在 [studies/raft-kv-2026-11/changes/RESULTS.md](studies/raft-kv-2026-11/changes/RESULTS.md)。
