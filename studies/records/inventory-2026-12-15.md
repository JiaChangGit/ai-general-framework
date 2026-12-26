# 自製元件與開源專案的對照（2026-12-15）

使用者 2026-12-15 決定：框架自己寫的元件逐項和開源專案比，換得掉的就換、換掉的就刪；先列表，使用者核准哪幾項才動。這份是那張表。門檻結果來自 `python -m agf.ecosystem candidate`（5,000 星、90 天內有 commit；同類沒有合格的才放寬到 1,000 星、180 天；授權只收 MIT、Apache-2.0、BSD、ISC 與 GPL 類）。還沒有任何一項做過效果量測，所以「換」也要先照 [docs/security-process.md](../../docs/details/security-process.md) 走完資安與效果兩步。

## 建議的分類

- **換**：有通過門檻的專案做同一件事，自己的版本沒有獨有的價值。
- **量了再決定**：重疊很大，但框架的版本可能有量得到的好處，要配對量測。
- **留**：沒有合格的對應，或換了反而要多裝相依。
- **刪**：宿主本身已經有，自己的版本沒有使用紀錄。

## 對照表

| # | 自製元件 | 做什麼 | 開源候選（門檻） | 建議 |
|---|---|---|---|---|
| 1 | guard hook | 擋 AI 手滑：推送、改 GitHub、sudo、略過檢查、刪檔、改設定檔 | kenryu42/cc-safety-net（RELAXED，2,236 星，本機已裝）；Dicklesworthstone/destructive_command_guard（NEEDS_REVIEW，MIT 加了附加條款）；trailofbits/claude-code-config（FAIL，沒有授權）；Claude Code 原生的沙箱與權限 | **留**。候選只擋危險命令，沒有臨時授權、推送前掃描與設定檔保護。和 cc-safety-net 重疊的部分（`rm -rf`、`git reset --hard`）之後可以刪，但要先量兩者一起用時的誤擋。**2026-12-18 比過：兩個都留，不刪重疊的規則**。本機 Claude Code 的紀錄共 21,842 次 Bash 呼叫，guard 擋了 100 次，CC Safety Net 擋了 58 次（合計 0.7%）。重疊的那幾類（`rm -rf`、`git reset --hard`、`checkout --`、`git rm -f`、`restore`、`merge --abort`）共 41 次，全是 Safety Net 擋的；其中 24 次是刪目前目錄以外的暫存副本，多數（Windows 暫存資料夾、量測工作目錄）不在 guard 管的目標專案裡。所以一起用時多出來的誤擋來自 Safety Net，刪掉 guard 的規則不會少擋一次，反而讓沒裝 Safety Net 的人失去和授權綁在一起的刪除保護。有授權的刪除走 `agf safe-delete`，暫存副本由使用者自己刪 |
| 2 | agf-grant、safe-git、safe-remote、safe-delete、backup | 臨時授權，做之前先備份 | 沒找到做同一件事的專案 | **留** |
| 3 | 續接 hook、`task checkpoint`、交接規則 | 換模型、換對話也接得下去 | mattpocock/skills 的 handoff（PASS，347,762 星）；Claude Code 內建的壓縮 | **量了再決定**：「跨對話接手」是框架量得到好處的兩類之一（裝與不裝差 23.3 個百分點），用接手的 6 題比框架、mattpocock 的 handoff 與不裝。2026-12-18 量過（S22 的 6 題，Sonnet 5.5，各兩次，`impact.py`）：框架 12 次過 10 次（1.94 美元），不裝 0/12（0.72），mattpocock 的 handoff 0/12（0.72）。它要使用者叫用，模型自己不會用，第一段交代的「之後才做的決定」照樣沒寫進檔案；框架的常駐規則才讓它當下寫進交接檔。**留**，不採用 |
| 4 | `agf ask` | 把小工作交給免費模型；送出前分級 | BerriAI/litellm（已在用，NEEDS_REVIEW 是因為 `enterprise/` 另有授權，主體 MIT）；musistudio/claude-code-router（PASS，用途不同：替 Claude Code 換供應商） | **原本建議部分換；2026-12-15 做過之後**：模型順序與換下一個**不換**：每次呼叫要依資料等級、模型收不收專案資料、輸入上限與總期限決定，LiteLLM 的 fallback 設定表達不了，而且順序會從公開的 `adapters/models.json` 搬進每個人自己的閘道設定。金鑰偵測**加上** Gitleaks 而不是換掉：十二種服務的假金鑰，自己的規則抓到 8 種、Gitleaks 抓到 11 種，合起來全部抓到；自己的規則留給續接 hook 與沒有 Docker 的電腦 |
| 5 | `agf gate scan`、`agf module vet` | 第三方內容的資安關卡 | 本身就是包 Gitleaks、Trivy、Semgrep、Zizmor；NVIDIA/SkillSpector（PASS，已審過） | **留外殼並加 SkillSpector**。自己寫的「列出會執行的東西」和 SkillSpector 用同一組已知答案的樣本比過，再決定刪不刪。**2026-12-18 比過：留，不刪**。用審查時故意寫的惡意 skill 比，它有 5 個已知答案：叫模型忽略先前的指示、讀金鑰檔、用 curl 外送、base64 解碼後 `eval`、寫進 `~/.bashrc`。自己的 `gate.inventory()` 列出會執行的 `setup.sh`（安裝程式、有 `#!` 行）和 2 行網路連線，不判斷惡意，也看不出編碼過的 `eval`；SkillSpector 判 CRITICAL、建議不要安裝（11 項），同樣沒有單獨標出 base64 解碼後執行。兩者用途不同：`inventory()` 約 60 行、沒有相依，告訴人要看哪些檔；SkillSpector 判斷內容，但 NVIDIA 沒有發佈能用 digest 固定的映像，要自己建約 775 MB 的映像。SkillSpector 留到第 4 輪接成選用：本機建好映像時才跑 |
| 6 | `agf project install/update/rollback`（`agf/manage.py`，1,322 行） | 裝規則、指引與 skill；drift 與回復 | Claude Code 外掛（已提供）；vercel-labs/skills 的 `npx skills add`（PASS，43,761 星，預設有使用統計） | **量了再決定**：skill 的安裝改用 `npx skills` 是否可行（使用統計能不能關掉、各宿主的位置對不對）；規則、指引與回復留。2026-12-18 量過：1.11.0 斷網從本機資料夾或框架根目錄安裝都正確（裝給 Claude Code、Codex、OpenCode，內容和來源相同）；在容器裡記下每一次連線，`DISABLE_TELEMETRY=1` 會停掉使用統計與稽核查詢，但只寫 `owner/repo` 時 skill 內容仍從 skills.sh 下載，寫成完整網址加 `/tree/main` 才只連 GitHub。審查有警告（沒有 Scorecard 與 SECURITY.md，它自己的 CI 沒釘 Action）。使用者決定寫進 README，給 Claude Code 以外的工具用，命令裡就關掉統計並釘住 1.11.0；`project install` 不換（還要裝規則、指引與回復，框架核心也不加 Node） |
| 7 | `agf traces`（不留 AI 痕跡） | exclude 清單與 commit-msg hook | pre-commit/pre-commit、conventional-changelog/commitlint（都 PASS） | **留**：自己的 hook 不需要任何相依；換了反而要在每個專案裝 Python 或 Node 套件 |
| 8 | `agf context` | 有限制的搜尋與摘錄 | ripgrep（已在用）；yamadashy/repomix（PASS，用途不同：把整個 repo 打包給模型） | **留**：只是 ripgrep 外面的一層限制 |
| 9 | `agf source cite`、`excerpt` | 核對 PDF 的引文、頁碼與圖號 | docling-project/docling（PASS，71,995 星，版面與表格比 pdftotext 好）；ocrmypdf/OCRmyPDF（授權 MPL-2.0 不在名單）；pymupdf/pymupdf4llm（RELAXED，AGPL-3.0） | **量了再決定**：第 6 輪「論文與規格」用中文 PDF 與雙欄論文比 Docling 和現在的 pdftotext；核對引文的邏輯沒有對應，留 |
| 10 | `agf diagram create`（JSON 轉 Mermaid） | 產生圖源 | mermaid-js/mermaid-cli（PASS，已在用） | **留**：手寫的圖照指引直接寫 Mermaid，但 `diagram transitions`（從表格算狀態轉移）的結果要靠 `diagram create` 畫出來（`docs/cli.md`、`examples/diagrams/`），所以不能刪（Codex 審查指出） |
| 11 | `agf binary` | bytes、bit 欄位、hex dump | 系統的 xxd、od | **留**：只有 117 行，補了位元欄位與端序；沒有使用紀錄，之後再看 |
| 12 | `agf run`、`agf check` | 有限制地執行命令、品質檢查 | go-task/task（PASS）；casey/just（授權 CC0 不在名單）；pre-commit（PASS） | **留**：CI 與 Git hook 都用 `check`；換成 go-task 要每台機器多裝一個執行檔 |
| 13 | `agf lessons` | 經驗紀錄 | 沒找到 | **留** |
| 14 | `agf audit` 的 skill 格式檢查（`agf/skillspec.py`） | 檢查 `SKILL.md` 的欄位 | agentskills/agentskills 的 skills-ref（PASS，官方規格）；`claude plugin validate`（已在用） | **留**（2026-12-15 比過）：skills-ref 的 README 寫明只供示範、不要用在正式環境，要另裝 click 與 strictyaml；斷網跑 16 個 skill，15 個通過，`align-with-me` 因為 Claude Code 自己的 `disable-model-invocation` 欄位被擋。自己的檢查涵蓋它的全部規則，另外認得宿主的欄位與 500 行上限，只用標準函式庫 |
| 15 | `agf audit` 的連結檢查 | 文件裡的相對連結 | lycheeverse/lychee（RELAXED）；tcort/markdown-link-check（FAIL） | **留**：只查本機的相對連結，十幾行；lychee 只過放寬的門檻 |
| 16 | `evals/host/trigger.py`、`impact.py` | 量 skill 會不會被用到、有無框架的差別 | Claude Code 的 `claude plugin eval`（官方）；promptfoo/promptfoo（PASS）；UKGovernmentBEIS/inspect_ai（RELAXED） | **量了再決定**：`trigger.py` 和 `claude plugin eval` 做同一件事，用同一組題目比；`impact.py` 的配對量測與隱藏檢查，promptfoo 不一定做得到，比過再說。2026-12-18 量過：同樣 6 個情境、同樣的規則，兩者都是 12 次裡 12 次符合預期，`trigger.py` 1.20 美元、`plugin eval` 0.81 美元。第一次 `plugin eval` 全部沒叫用 skill，原因是根目錄沒有 `.claude-plugin/plugin.json`、外掛沒載入，以及沒有框架規則（規則裡那句「任務符合 skill 就叫用」）。使用者決定換掉：`trigger.py` 已刪，改由 `evals/host/trigger_cases.py` 把情境寫成 `plugin eval` 的案例；`impact.py` 留（`plugin eval` 不能跑隱藏測試） |
| 17 | 16 個 skill | 工程、研究、學習 | obra/superpowers（PASS，338,181 星）；mattpocock/skills（PASS，347,762 星）；anthropics/skills（整個 repo 沒有授權檔，各 skill 另標） | **量了再決定**：和 superpowers、mattpocock 重疊的（test-first、write-plan、finish-branch、isolate-work、receive-review、debug-root-cause、align-with-me、write-skill、delegate-work）做配對量測，比不過的退役；trace-code、read-research、guide-learning、review-sql 沒有明顯的對應。2026-12-16 先量了 3 個（[結果](skills-pilot-2026-12-15.md)）：write-plan 框架的、對手的與不裝一樣 6/8，框架的多花 23%，使用者 2026-12-18 決定退役（已刪）；test-first 與 debug-root-cause 在自然的請求裡兩邊都沒被叫用，量不到內容，改成指定要用 skill 再量：test-first 載入時 8/8 對不裝 0/8，和 superpowers 一樣好而且比較便宜；debug-root-cause 三組都 6/8，沒有幫助，使用者決定退役（已刪）；test-first 改寫描述後，自然的請求裡 6/8 寫出抓得到 bug 的測試。2026-12-18 量其餘 6 個（[結果](measurements-2026-12-18.md)）：align-with-me 框架的 3/4、mattpocock 的 grill-me 1/4、不裝 0/4，**留**；當天晚上量完其餘 5 個：receive-review（三組 4/4）、isolate-work、delegate-work（三組都 2/4）**退役**（已刪，multi-agent 模組只有 delegate-work，一起刪）；finish-branch 框架與外部 2/4、不裝 1/4，**留**；write-skill 逾時又撞到花費上限，資料不夠，先維持原狀 |
| 18 | `agf source fetch` | 抓靜態網頁 | 各宿主自己的網頁工具 | **已刪**（2026-12-15）：每個宿主都有，自己的版本沒有使用紀錄。要一起改的：`docs/cli.md` 與英文版的說明、`examples/research/web-fetch.md`、`docs/ecosystem/comparisons/web-research.md`、它的測試 |
| 19 | 偏好設定、外部資源資料庫、範本 | 設定與資料 | — | **留** |

## 需要使用者決定的

1. 核准哪幾項：建議先做 14、18（換或刪，不用量測）與 4（部分換）。使用者 2026-12-15 核准這三項：18 已刪；14 比過之後留著；4 見那一列。同一天使用者也把 MPL-2.0 與 CC0 加進授權名單，並要求商用產品用到任何授權都要提醒。
2. 要量測的 3、6、16、17：每輪 30 美元內，第 17 項的題目最多，建議先做。
3. ~~授權名單要不要加 MPL-2.0 與 CC0~~：使用者 2026-12-15 決定加入，OCRmyPDF 與 just 因此重新符合門檻的授權條件。
