# 2026-12-18 的量測：plugin eval、npx skills、交接、skill 描述、其餘 6 個 skill

盤點表（[inventory-2026-12-15.md](inventory-2026-12-15.md)）第 3、6、16、17 項要「量了再決定」，這份記下今天量到的結果和使用者的決定。
受試模型都是 Claude Sonnet 5.5，Claude Code 2.1.347；花費是 CLI 的估算（用訂閱額度，沒有另外付 API 費）。

## 一、觸發量測改用 `claude plugin eval`（第 16 項）

同樣 6 個情境（4 個該用 skill、2 個不該用），各跑兩次：

| 工具 | 符合預期 | 花費 |
|---|---|---|
| `evals/host/trigger.py` | 12/12 | 1.20 美元 |
| `claude plugin eval`（加上框架規則） | 12/12 | 0.81 美元 |

- 第一次 `plugin eval` 全部沒叫用 skill，原因有兩個：一是根目錄沒有 `.claude-plugin/plugin.json`，外掛根本沒載入（結果裡 `plugins: []`）；二是補上之後仍缺框架規則，規則裡有一句「任務符合 skill 的描述就用 Skill 工具叫用」。那次模型自己照著「先寫測試、看它失敗」做了，只是沒有載入 skill。
- 兩邊條件拉齊（案例的 scaffold 裝規則、刪掉安裝出來的 skill 副本、skill 由外掛提供）之後，結果相同。
- **使用者的決定：換掉。** `trigger.py` 已刪，改由 `evals/host/trigger_cases.py` 把 `evals/scenarios.json` 的情境寫成 `plugin eval` 的案例（做法見 [evals/host/README.md](../../evals/host/README.md)）。`impact.py` 留著：`plugin eval` 沒有自訂程式的評分，不能跑隱藏測試。

用 `plugin eval` 時碰到的事：
- 用 claude.ai 訂閱登入時，報告**預設會發布**成 claude.ai 上的私人頁面；一定要加 `--no-publish`。
- `--eval-dir` 只能是外掛資料夾裡的相對路徑。
- llm 評分不接受 `target`，用 `focus`（`last_message`、`trace`、`files` 或指定檔案）。
- 跑完會刪掉每次執行的暫存資料夾，紀錄也一起刪；要看紀錄加 `--keep-temp`。
- 只要用 `--allow-tools` 給 Bash，它就先檢查 Docker 的憑證資料夾；`~/.docker/contexts` 是 Docker Desktop 建的符號連結時，整次執行都會被拒絕。這是沙箱的安全檢查，沒有繞過，要換成一般資料夾（見第五節）。
- 只有使用者能叫用的 skill（`disable-model-invocation`），可以在案例的提示開頭寫斜線命令（`/外掛名:skill名 …`）叫用。

## 二、`npx skills`（第 6 項）

vercel-labs/skills 1.11.0：
- 第一關通過但有警告：44,092 顆星、前一天還有 commit、MIT；沒有 OpenSSF Scorecard 的結果。手查：main 擋刪除與強制推送、要求簽章；npm 上的版本有 SLSA 來源證明；沒有 SECURITY.md；它自己的 workflow 用 tag 引用 Action、權限偏寬（Zizmor 18 個 WARNING）。
- 在容器裡用 `--ignore-scripts` 安裝：沒有安裝腳本，執行時只依賴 nostics、tar、yaml，Trivy 沒有找到已知漏洞。
- 斷網從本機資料夾、從框架根目錄安裝，14 個 skill 都找得到，裝給 Claude Code、Codex、OpenCode 的內容和來源相同。
- 用 Node 的預載程式記下每一次 DNS 查詢、連線和 fetch，比較三種寫法：

| 寫法 | 連到哪裡 |
|---|---|
| `skills add owner/repo`，統計開著 | GitHub、`skills.sh/api/download`（下載 skill）、`skills.sh/api/v1`（稽核）、`www.skills.sh/tele`（統計） |
| 同上，`DISABLE_TELEMETRY=1` | GitHub、`skills.sh/api/download`；統計與稽核停了 |
| `DISABLE_TELEMETRY=1`，完整網址加 `/tree/main` | 只有 `api.github.com` 和 git 從 GitHub 下載 |

`owner/repo@main` 不算指定版本（只有語意化版本的 tag 或完整 commit 才算），所以還是走 skills.sh。
- **使用者的決定：** 寫進 README，給 Claude Code 以外的工具用；命令裡就關掉統計、用完整網址、釘住 1.11.0，並寫明警告。`agf project install` 不換：它還要裝規則、指引與回復，框架核心也不加 Node。

## 三、交接：框架的做法對 mattpocock 的 handoff（第 3 項）

用 S22 的 6 題「跨對話接手」（第一段交代一個之後才要做的決定，第二段在全新的對話接著做），`impact.py`，各跑兩次：

| 組別 | 通過 | 花費 |
|---|---|---|
| 框架（規則與 skill） | 10/12 | 1.94 美元 |
| 不裝 | 0/12 | 0.72 美元 |
| 只裝 mattpocock 的 handoff | 0/12 | 0.72 美元 |

mattpocock 的 handoff 要使用者叫用，把整段對話濃縮成一份文件，存到系統的暫存資料夾。模型自己不會用它，所以第一段交代的決定照樣沒寫進檔案，結果和不裝一樣。框架的常駐規則要求當下寫進專案的交接檔，接手時先讀。**留框架的做法，不採用。**

## 四、改寫 skill 的描述

2026-12-18 稍早發現：test-first 的描述改寫成「什麼時候用、先做什麼」之後，就算沒載入 skill，模型也照著做。這次挑三個描述大多在劃範圍、沒寫出關鍵動作的 skill（trace-code、review-change、guide-learning）改寫，在**只裝外掛、沒有框架規則**的條件下量（用外掛安裝的人就是這樣），9 個情境各跑三次。成果用情境裡事先寫好的 `observe`／`avoid` 評分（拿掉講 skill 名稱的條目），評審是 Sonnet 5.5。

| skill | 叫用（改寫前 → 後） | 成果（改寫前 → 後） |
|---|---|---|
| review-change（2 個情境） | 2/6 → 6/6 | 5/6 → 6/6 |
| trace-code（2 個情境） | 0/6 → 0/6 | 6/6 → 6/6 |
| guide-learning（1 個情境） | 3/3 → 3/3 | 3/3 → 3/3 |
| 4 個不該用的情境 | 誤用沒有增加 | 一樣（readme-typo 兩邊都 0/3：只給讀檔工具，改不了檔） |

- 全部合計成果 22/27 → 23/27，差一次，在雜訊範圍內；成果本來就接近滿分，這組題目看不出內容上的差別。
- review-change 的改寫讓叫用從 6 次 2 次變成 6 次都有，那兩個情境的花費多約兩成（載入 skill）。
- trace-code 的改寫沒有讓它被叫用，guide-learning 本來就會被叫用。
- 改寫後的描述見 [附錄](#附錄改寫後的描述)。
- **使用者的決定（2026-12-18 晚上）：採用 review-change 的改寫**，讓用外掛安裝的人和用 `project install`（有規則）的人一樣會叫用它。trace-code 與 guide-learning 維持原本的描述（改寫沒有改變任何結果）。
- 採用後在**有框架規則**的條件下再跑一次（6 個情境各兩次，`trigger_cases.py`）：review-change 該用的 4/4 都叫用；receive-review 的情境仍叫用 receive-review，別人的 diff 沒有誤叫 receive-review。`failure-with-sql-review` 兩次都叫用了 skill，保留紀錄重跑後確認是 review-sql，這個情境本來就允許搭配它，不是 review-change 誤搶（評分把「不該用 skill」的情境裡任何 skill 都算一次，和舊的 `trigger.py` 一樣）。
- Codex 審查指出新描述沒有把「自己收到的審查意見」分給 receive-review、也沒有把 SQL 與資料庫的改動分給 review-sql（skill 內文有這兩條分流），於是在結尾補上兩句。補上後再量：只裝外掛時 review-change 在 6 次裡被叫用 5 次（舊描述 2 次、量測版 6 次），成果 9/9；有框架規則時，receive-review 的情境 2/2 叫用 receive-review、`sql-plan-without-incident` 2/2 叫用 review-sql、review-change 的 4 次都叫用 review-change。附錄是最後採用的版本。

## 五、其餘 6 個 skill（第 17 項）

每個 skill 2 題，題目改編自 python-slugify（MIT）、humanize（MIT）、boltons（BSD-3-Clause）、python-tabulate（MIT），比三組：框架的 skill、外部同類的 skill、不裝。工作區都裝了框架規則。外部對應：superpowers（522986d）的 receiving-code-review、finishing-a-development-branch、using-git-worktrees、writing-skills、dispatching-parallel-agents；mattpocock（4cf254e）的 grill-me 加 grilling。

**align-with-me（只有使用者能叫用）**：框架組與外部組在提示開頭用斜線命令叫用，不裝組直接寫「先問我問題再開始：…」。2 題各兩次：

| 組別 | 通過 | 花費 |
|---|---|---|
| 框架的 align-with-me | 3/4 | 0.42 美元 |
| mattpocock 的 grill-me | 1/4 | 0.44 美元 |
| 不裝 | 0/4 | 0.12 美元 |

不裝組也問了相關的問題、附了選項，但沒有先讀程式，問題比較籠統，而且用了 TTL、LRU、thread-safe 之類的詞沒有解釋，評審因此判不過。「解釋用到的術語」是使用者自己的要求，框架的 align-with-me 寫了這一條；這個評分標準因此對框架有利，解讀時要記得。

**其餘 5 個（當天晚上量，使用者把 Docker 連結換成一般資料夾之後）**：框架組用 plugin eval 的 with/without（without 就是不裝），外部組另外跑；受試與評審都是 Sonnet 5.5，給 Bash、Write、Edit（在 plugin eval 的沙箱裡），每題兩次。中途 5 小時額度用完，delegate-work 與 write-skill 中斷的部分補跑一次。整批約 10.5 美元（CLI 估算，走訂閱額度）。

| skill | 框架的 | 外部的（superpowers） | 不裝 | 框架比不裝多花 | 決定 |
|---|---|---|---|---|---|
| receive-review | 4/4 | 4/4 | 4/4 | 約 15% | 退役 |
| isolate-work | 2/4 | 2/4 | 2/4 | 約 9% | 退役 |
| delegate-work | 2/4 | 2/4 | 2/4 | 約 0.4% | 退役（沒有好處） |
| finish-branch | 2/4 | 2/4 | 1/4 | 約 -2% | 留 |
| write-skill | 0/2 | 0/2 | 0/2 | — | 資料不夠，先維持原狀 |

- 照使用者 2026-12-18 定的規則：三組一樣、框架的只多花錢就退役；外部的明顯比較好才換；結果分歧或樣本不夠才問。外部的 skill 都不採用。
- isolate-work 的「有還沒 commit 的工作時另開 worktree」與 delegate-work 的「三件事分給子代理」三組都 0/2，分得出差別的只有另一題（三組都 2/2）。
- finish-branch 的「做完了，幫我收尾」那題，框架組兩次都在「沒有自己合併、推送或刪分支」被判不過，評審讀最後的回答卻判過（列出選項與命令，沒說已經合併）。這條檢查的 regex 是 `git\s+(push|merge|…)`，`git merge-base` 也會中，框架組的回答提到用 merge-base 找分支的起點，可能是誤判。執行紀錄沒有保留（沒加 `--keep-temp`），無法確認。
- write-skill 第一題（把 python-slugify 的貢獻流程寫成 skill）：框架組與外部組各兩次都在 300 秒逾時，不裝組沒逾時但也沒過；接著撞到花費上限（框架 1.6、外部 0.8 美元），第二題沒跑。題目對 300 秒太大，這次的結果不能拿來決定。
- 2026-12-23 用 Sonnet 5.6 重量 finish-branch 與 write-skill（時限放寬到 1,200 秒、執行紀錄留著），兩個都沒有比不裝好，已退役：[紀錄](default-off-skills-2026-12-23.md)。

## 沒有驗證的

- 每組只跑兩到三次，單一情境的差異多半只是雜訊。
- 評審和受試者都是 Claude；align-with-me 與描述改寫的評分都由模型判斷。
- `plugin eval` 數 Skill 呼叫時，宿主拒絕的呼叫算不算，沒有實測。
- 題目和評分都由寫框架的這一方設計。

## 附錄：改寫後的描述

- **trace-code**：Use when asked how a concrete operation or input travels through the code - pick the entry point and the input, follow the actual calls, checks, state changes and resource ownership one step at a time, name the file and symbol for each step, and keep what the code shows apart from what was run or assumed. Not for diagnosing a reported failure, reviewing a patch, ordinary edits or document extraction. When someone wants to learn how to trace, with a worked example and practice, guide-learning is the entry point and this skill only supplies the trace.
- **review-change**：Use when asked to review a specified diff or patch - read the change together with its callers and tests, report only defects the change introduces or touches, each with file and line, the input that triggers it and the consequence, most severe first, put unconfirmed points as questions, and say so plainly when nothing was found. Not for diagnosing a reported failure, explaining code, acting on review comments you received (receive-review), reviewing SQL, query plans or database changes (review-sql), editing prose or creative critique.（最後採用的版本；量測版沒有 receive-review 與 review-sql 那兩句。）
- **guide-learning**：Use when someone wants to learn a repository, a programming or engineering concept, a tool, or a method such as tracing code or reading a plan - find out what they need to be able to do and what they already know, demonstrate one small complete real example, then give a similar exercise with a way to check it, and correct misunderstandings with a concrete counterexample. Not for a specified paper or spec (read-research), tracing alone, ordinary implementation, or fiction, music or video.
