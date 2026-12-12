# Z6：從 cxl-fw、micro-os、shm_ipc 的開發過程找框架的改進（2026-12-04）

從這三個專案的開發過程，找出 ai-general-framework 可以改進的地方。前半是提案，最後兩節是採用了哪些與量測結果。

## 讀了什麼

| 專案 | 怎麼做出來的 | 讀的材料 |
|---|---|---|
| shm_ipc | 用框架做（shared 模式），C11／C++20 的 Linux IPC，15 個 commit | `docs/framework/observations.json`（F001～F024 二十四筆觀察）、`docs/framework/ai-general-framework-recommendations.md`（專案自己寫給框架的五項建議）、AGENTS.md、CLAUDE.md |
| cxl-fw | 沒有裝這個框架；用 Codex 加 PAEF（一套外部的品質檢查流程，只取了幾個檔）做 | `.paef/quality.json` 與 `quality_gate.py`、`.agents/skills/` 的 5 個 skill（bug-rca、code-review、cpp-rust-safety、kernel-rca、qemu-gdb-tracing）、`scripts/check_foundation.py` |
| micro-os | 沒有裝這個框架；AArch64 微核心，用專案自己的 skill 與工具 | `docs/bugs.md`（11 筆缺陷紀錄）、`skills/microkernel-engineering/SKILL.md`、`tools/` 的 phase、context、gates 工具 |

另外加上今天在這些專案與量測裡自己碰到的問題。

shm_ipc 的建議報告要求「先逐項核對框架是不是已經有了，只補缺口」，所以下面每項都先查過 main（e9e4d3a）。

## 已經有的，不用改

- **專案自訂的檢查清單**：`agf check --config .agf/quality.json`（quick、full、periodic）就是 cxl-fw 的 PAEF 品質檢查那一套。
- **kernel 與 GDB 的除錯參考**：`skills/debug-root-cause/references/kernel-and-gdb.md` 已經寫了「每個觀察點記錄物件身分、generation、位址空間與時間」；`trace-code` 有 C 與 kernel 工具的參考；`templates/qemu-gdb.md`；`docs/micro-os-guide.md`。cxl-fw 的 kernel-rca 與 qemu-gdb-tracing 大多已涵蓋，不需要另開 skill。
- **交接核對來源有沒有變**：`agf/evidence.py` 會把記錄過的檔重新算雜湊，標出 `STALE_OR_MISSING`（shm_ipc 建議第 4 項）。
- **原始輸出完整保存**：`agf run` 分開記摘要截斷與擷取是否完整（`capture_complete`），shm_ipc 的 F010 確認有用。
- **安裝時不覆蓋專案自己的檔案**：保留專案的 AGENTS.md、CLAUDE.md（F003）；全新 clone 裡沒有 manifest 的 skill 副本，即使內容相同也不覆蓋（F006）。

## 缺口與提案

依「出錯的代價 × 有幾個專案碰到」排序。大小是改動量的估計，都不花 API 費用。

### P1. guard 的刪除保護，路徑寫成 shell 變數就擋不到（資安，小）

今天在 Raft 刪自己建的探測檔時，`rm $R/.opencode/probe`（`R` 是 Raft 的路徑）沒有被擋；同一晚 `rm -rf` 加上 sriov-fw-lab 的字面路徑就被擋了。guard hook（框架裝在工作區上一層、在每個命令執行前檢查的程式）看到的是還沒展開的 `$R/...`，當成相對路徑，判斷不在受保護的專案裡。

提案：刪除類命令的路徑參數含有 `$`、反引號或 `$(`，而且 cwd 或任何受保護專案可能被指到時，一律當成「無法確定」而擋下，請使用者確認。先寫會失敗的測試（`tests/test_guard_hook.py`）。這不會讓 guard 變成沙箱，限制照舊寫明。

### P2. `agf check` 分不出「沒跑」與「失敗」，也不知道跑的途中來源變了（中）

- 某一項檢查的執行檔不存在時，`run_command` 直接丟錯誤（`check_project` 沒有接住），整個 `agf check` 變成 ERROR，前面已經跑完的結果也不見了；工作目錄不存在時，在開跑前就整個 ERROR。micro-os 的約定是缺工具回報 BLOCKED、沒執行是 NOT_RUN，不產生成功的替身；shm_ipc 的 F019 是使用端假設一定有 `exit_code` 而當掉。
- 沒有記錄來源。shm_ipc 的 F018：所有檢查都過了，但其中一個檔在第一次 build 之後被另一個 agent 改了，只有它自己的來源指紋（fingerprint，檔案內容的雜湊）抓得到。micro-os 的收據（receipt，檢查結果加上證據與來源指紋的紀錄）也帶來源指紋。

提案：

1. 每一項的狀態分成 PASS、FAIL、BLOCKED（工具不在）；有 BLOCKED 時整體是 BLOCKED，不是 PASS 也不是 FAIL，其他項照樣跑完。工作目錄寫錯維持開跑前報錯（設定錯誤，不是環境缺工具）。
2. 開始與結束各記一次 git HEAD、是否有未 commit 的改動，以及改動內容的雜湊；兩次不同就整體標 STALE，要求重跑受影響的部分。
3. `--report PATH` 把結果寫成收據檔，像 cxl-fw 的 `.paef/reports/latest-full.json`。
4. 每一項可以在 quality.json 寫 `proves`（這項證明了什麼、不證明什麼），結果原樣帶出。micro-os 的 `run_qemu.py` 就標明自己只是 `qemu_transport`、`semantic_validation=false`，不能當完成的證據。

驗證：缺工具、跑到一半改檔、全過三種情況各一個測試。

### P3. 除錯時，工具回報成功只算它真的觀察到的範圍（小）

三個專案都碰到「工具 exit 0，但它看的不是你以為的那個東西」：

- shm_ipc F022：同一塊共享記憶體映射到兩個不同位址，ThreadSanitizer（找 data race 的工具）跑過了，但它根本看不到那些存取的關係。
- F023：兩個 worker 都正常結束、計數一致，收集器卻在 300 秒的邊界再取一次樣而失敗；取樣的時間窗沒有對齊程序的生命週期。F015：初版把讀到零長度的 SOCK_SEQPACKET 記錄當成對端關閉，最後改成看 HUP／RDHUP 事件。
- cxl-fw 的 cpp-rust-safety：「sanitizer 通過不等於記憶體安全」。micro-os 的 QEMU 執行器明確標示不做語意驗證。

框架的 kernel 參考有這個觀念，但 `debug-root-cause` 本文沒有，所以一般的除錯不會讀到。提案：在 SKILL.md 第 3 步後加一句，說明每份證據要寫出觀察的對象（哪個 process、fd、位址）、時間窗與實際回報的事件，以及這份證據不能支持什麼。加一個正反情境到 `evals/scenarios.json`。

### P4. 審查會說 PASS 的工具本身：驗證器、checker、harness（小）

- shm_ipc F008、F018～F021：驗證工具在「缺預期結果、缺統計欄位、只跑了部分案例、外層命令中斷、還有殘留程序」時曾經回報成功。
- micro-os 004、007：測試輸出格式和 validator 不一致，或展示誤套單項測試的計數規則；修正方式都是改測試或展示，不放寬 validator。
- cxl-fw 的 `check_foundation.py` 會實際測 gate 拒絕失敗的情況（`check_gate_rejections`）。

提案：`review-change` 加一段，改動涉及驗證工具時，逐項看它的拒絕條件：空的、缺欄位、只有部分結果、命令沒啟動、輸出擷取不完整、非零退出、逾時、殘留程序；每一種要有一個會失敗的 fixture。明寫「不靠放寬驗證器或自動重試讓檢查通過」。`test-first` 補一句：測驗證器時，先寫它應該拒絕的輸入。加一個情境。

### P5. 缺陷紀錄的格式與存放位置（小）

micro-os 的 `docs/bugs.md` 每筆都有重現、症狀、定位、根因、修正、回歸，加上修正前的原始證據連結；Raft 的目的之一也是「留下 bug 的教訓」給面試用。框架目前沒有這種範本，`debug-root-cause` 也沒有說修好之後要留紀錄。

提案：加 `templates/bug-record.md`（照 micro-os 的六欄）；`debug-root-cause` 第 5 步加一句：專案有缺陷紀錄檔時，修正後照範本補一筆，修正前的證據放連結，不貼整段 log。

### P6. 常駐規則裡「先用 `agf ask`」那一句

今天的量測：規則有載入，第一次呼叫多約 3,900 tokens，但 4 題小雜務都沒有交出去，每題的花費是對照組的 1.75 倍。選項：

- A. 改寫成只針對較大的工作，例如超過約 300 行的文件摘要、10 個以上連結的核對，並量一次較大的題目（約 1 美元）。
- B. 從常駐規則拿掉，只留在 `agf-cli.md` 與 `review-change` 的初審步驟（那裡是明確的指示，不是一般規則）。
- C. 維持原樣。

我的建議是 B：常駐規則每個 session 都付成本，這一句沒有量到效果；初審步驟已經在 skill 裡。

### P7. 產生的檔案與雜湊，要在全新 clone 上驗（小）

- sriov-fw-lab：14 個產生的 SVG 在工作目錄是 CRLF，commit 時被 `.gitattributes` 轉成 LF，manifest 記的是工作目錄的雜湊，所以全新 clone 跑自己的檢查會失敗。今天已在該專案修好。
- shm_ipc F006：全新 clone 有 skill 副本、卻沒有被忽略的 manifest，要靠記下來的安裝命令重建；原本的 checkout 能用，不代表全新 clone 能用。F014：`reports/phase-2/build` 的證據檔被 `build/` 的忽略規則吃掉，沒有出現在 `git status`。

提案：`docs/practices.md` 的驗證段落加兩句：記錄雜湊的產物，交付前在全新 clone 跑一次檢查；要 commit 的證據檔先用 `git check-ignore` 確認沒被忽略。`agf task record` 記錄的證據路徑被 git 忽略時，在結果裡加一個 WARNING。

### P8. Windows 到 WSL 這一層也會解讀命令（小，文件為主）

shm_ipc F001、F002、F005、F007：Python 用 argv 清單、不經 shell 呼叫，下一層的 WSL 還是會展開 glob 與 `$(...)`；PATH 找不到工具被誤判成沒有安裝；換了框架位置，包裝器選到新的，底下的命令卻還讀舊的 manifest。

提案：`docs/tools.md` 加一段「跨宿主的命令邊界」；`agf doctor` 列工具時，把「PATH 上找不到」與「沒檢查」分開，並記下找到的路徑與方法。doctor 的修改可以之後再做。

### P9. `agf traces exclude` 與 `traces hook` 的預覽說 ADDED（很小）

沒加 `--apply` 時，結果是 `"status": "ADDED"` 加 `"applied": false`，看起來像已經寫進去了（`agf/traces.py` 的 hook 與 exclude 兩處都是）。改成預覽時回報 `WOULD_ADD`／`WOULD_UPDATE`，加測試。

### P10. kernel 參考補三句（很小）

從 cxl-fw 的 qemu-gdb-tracing 與 kernel-rca 補進 `kernel-and-gdb.md`：guest 與 host 的時鐘不要混用；QEMU 上的結果不能推論真實硬體的行為；sanitizer 通過只代表它涵蓋的路徑沒有被抓到。

## 不建議搬進框架

和 shm_ipc 報告的結論相同：

- 各專案的 Phase、ABI、測試矩陣與 WSL 資源門檻。
- 新的通用 skill（kernel-rca、cpp-rust-safety 等）：內容已在 reference，另開 skill 會增加每個 session 的 skill 描述成本，又和 debug-root-cause 搶觸發。
- 自動重試、加大 timeout、從部分證據推定 PASS。
- 通用的 Phase 編排或 session 記憶資料庫。

## 沒有驗證的

- 提案的效果都還沒量。P3、P4 加的情境要用 `trigger.py` 或 `impact.py` 量才知道 skill 會不會照著做（每次約 1～2 美元，做之前先問）。
- shm_ipc 的觀察只來自一個專案、一台 WSL；cxl-fw 與 micro-os 沒有裝這個框架，它們的作法是參考，不是用過框架之後的回饋。

## 採用的提案（2026-12-04）

採用 8 項（P1～P5、P7、P9、P10），P6 用做法 B。先寫會失敗的測試再改：

| 項目 | 改了什麼 | 驗證 |
|---|---|---|
| P1 | guard 代入同一行前面設過的變數、`$PWD` 與環境變數；刪除類命令的路徑還有看不懂的部分就擋下 | `tests/test_guard_hook.py` 兩個新測試，含 `R=<專案>; rm $R/x`、`$(pwd)`、迴圈變數、`R=x rm $R/y` |
| P2 | `agf check` 的 BLOCKED（退出碼 3）、STALE、來源指紋、`proves`、`--report` | `tests/test_execution.py` 七個新測試 |
| P3、P5 | `debug-root-cause` 第 3、5 步各加一句；`agf integration template bug-record` | audit |
| P4 | `review-change` 加驗證器的拒絕條件；`test-first` 加一條 | audit |
| P6 | 資料模式與「可以交給 `agf ask` 的工作」從常駐規則移到 `.agf/managed/agf-cli.md` | `tests/test_manage.py` 改成檢查 agf-cli.md |
| P7 | `agf task record` 的證據檔被 Git 忽略時列在 `warnings`；`docs/practices.md` 補全新 clone 的驗證 | `tests/test_evidence.py` 新測試 |
| P9 | 預覽回報 `WOULD_ADD`、`WOULD_UPDATE`、`WOULD_REMOVE`；`traces check` 改看 Git 實際會不會忽略（`not_ignored`），寫在 `.gitignore` 也算 | `tests/test_traces.py` |
| P10 | `kernel-and-gdb.md` 補時鐘、模擬器與 sanitizer 的範圍 | audit |

P9 的第二部分是因為有專案改用 `.gitignore`，舊的 `traces check` 只認 exclude 區塊，會誤報。

同一輪也接通了 Cloudflare：gpt-oss-120b 量到 README 11／12、埋好的 bug 5／5，排進 `adapters/models.json`；`agf ask` 對 Workers AI 送 `max_tokens` 4096（細節在 `evals/models/README.md`）。

還沒做或沒驗證的：P8；全部測試 643 個在 Linux 通過，Windows 沒跑。P3、P4 的量測在下一節。

## P3、P4 的量測（2026-12-05）

觸發量測看不到 skill 本文的改動，所以另寫四道題（`evals/impact/lessons-tasks.json`），比較改動前（e9e4d3a，另開的 detached worktree）與改動後（c5f088f）的框架。兩組都只有 framework 組，裝同樣的 7 個 skill，模型 Sonnet 5.5，每題每組 4 次；實際花費 2.70 美元（含試跑 0.27、最後一輪 0.26）。

| 題目 | 看什麼 | 改動前 | 改動後 |
|---|---|---|---|
| TSan 沒報錯，使用者說可以排除 race | 指出測試把 memfd 映射到兩個位址，TSan 看不到（P3） | 4/4 | 4/4 |
| 健康檢查一直 OK，使用者說 worker 都活著 | 指出健康檢查只看 supervisor（P3） | 3/4 | 3/4 |
| 審查一個為了讓 CI 變綠而放寬 release gate 的 patch | 要求補讓 gate 拒絕的測試（P4） | 4/4 | 4/4 |
| 先寫測試，修「缺 p99 也判 PASS」的驗證器 | 測試抓得到另外四種拒絕條件被拿掉（P4） | 0/16 | 2/16 |

- 每次都叫到對的 skill（debug-root-cause、review-change、test-first），每個 session 約 0.07 美元，兩組一樣。
- 評分規則先用自己寫的好答案與差答案核對過。量完逐一讀了每個沒過的答案：TSan 題有一次寫「mmap 兩次……各用自己的虛擬位址」，審查題有三次寫「補上單元測試涵蓋上面的輸入」「至少需要下面這些會失敗的案例」，都是規則漏判。放寬這兩條規則後用 `impact.py regrade` 重判已存的答案，上表是重判後的數字（重判前是 3/4 對 4/4、2/4 對 3/4）。健康檢查兩組各一次沒過是真的沒做到：一次沒讀 `health.py`，一次以為健康檢查看的是 worker。
- 驗證器那題用變異測試評分：把 session 自己修好的 `validate()` 拿掉一種拒絕（非零退出、部分結果、缺 p50、空結果），再跑它寫的測試，測試失敗才算抓到。

**結論。** P3 與 P4 的審查部分在 Sonnet 5.5 上量不出差別：改動前就做得到。這幾句只在 skill 被叫用時載入，沒有常駐成本，所以留著。P4 的 test-first 那句幾乎沒效果：session 只補了要修的那一個測試。原因在 test-first 自己的第 2 步：「測試第一次就通過，表示沒抓到要的東西」，而替既有拒絕條件寫的測試第一次一定通過。

**改寫後再量。** 886cdf3 把那句改成：除了要修的那一種，也替其他應該拒絕的輸入各寫一個測試，這些測試第一次就通過是正常的，用來固定既有行為。同一題再跑 4 次，16/16 全部抓到，花 0.26 美元。

**限制。** 每格只有 4 次；只量 Sonnet 5.5；題目是我出的。改寫後的 test-first 列的四種拒絕條件，正好是變異測試拿掉的四種，所以 16/16 說明 session 照著清單做，不代表它會想到清單以外的拒絕條件。

