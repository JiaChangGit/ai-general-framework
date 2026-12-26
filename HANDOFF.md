# 接手文件

更新日期：2026-12-25。給下一個要改這個框架、或要拿它到別的專案測試的人或模型。它描述寫下時的狀態；接手時先跑下面的命令核對，**以看到的為準**。

任何模型接手前，先讀 [AGENTS.md](AGENTS.md) 的「Taking over and handing off」。

> 這份文件只放核對狀態的命令，不放會改動東西的一次性命令（合併、推送、更新、刪除）：那些留在這裡只會過時又被貼第二次（`tests/test_handoff.py` 會擋）。

## 一開始先做什麼

在框架的根目錄執行。預期沒有輸出：

```bash
git status --short
```

預期最上面是 CHANGELOG 最新一節的內容，或之後的新 commit：

```bash
git log --oneline -5
```

預期 `"errors": []`、`"warnings": []`：

```bash
python3 -B scripts/agf.py check package
```

預期 OK（有幾個依平台略過）：

```bash
python3 -B scripts/run_tests.py
```

## 目前的位置

- 版本 0.3.0。功能、證據、缺口與改進順序的總覽在 [docs/details/roadmap.md](docs/details/roadmap.md)；改了什麼、為什麼、怎麼驗證在 [CHANGELOG.md](CHANGELOG.md)；研究與量測在 [studies/](studies/README.md)；外部資源資料庫在 [docs/ecosystem/](docs/ecosystem/README.md)。
- **量得到好處的地方**：S22 benchmark（Opus 5.5）裝了框架多答對 17.9 個百分點，由另一家的模型逐項覆核之後是 15.8（區間 +1.0～+30.7）。好處集中在「先問再動」與「跨 session 接手」兩類；短任務的花費是 1.57 倍，Haiku 5.5 上沒有好處（[R](studies/research-2026-11/R-s22-results.md)、[V](studies/research-2026-11/V-s22-review.md)）。
- **換工具接手**：Claude Code 做到一半、換 Antigravity 的 `agy` 或 Codex CLI 接手，裝了框架的多半接得上（6/6；Codex 第一輪 5/6，修正後 11/12），沒裝的都是 1/6（[S25](studies/research-2026-11/W-s25-result.md)、[Codex](studies/research-2026-11/W-codex-result.md)）。樣本小，只當方向。
- **量不到的地方**：C 與 kernel 的程式追蹤（[S23 結論](studies/research-2026-11/W-s23-result.md)）、分段審查附索引（[Z9](studies/research-2026-11/Z9-split-index.md)）。

## 拿框架到別的專案測試

1. **配置。** 在目標專案執行 `project plan`，看過再 `project install`（README「各專案只帶需要的內容」）。既有的 `CLAUDE.md` 不會被改寫，要自己加一行 `@.agf/managed/project-rules.md`，再用 `project status` 確認沒有 `warnings`，也看一下 `launch_notices`。
2. **從專案目錄啟動新的 session。** 從上一層目錄啟動時，專案的 `.claude/settings.json`（權限與 hook）不會載入；無頭模式連 skill 也看不到。
3. **續接 hook 的 `save_prompts` 預設關閉。** 打開之後，存下的訊息會在下一個 session 再送給模型服務一次；開之前先想清楚能不能接受。
4. **要觀察的事**，每一項都記下宿主版本、模型、日期與實際看到的輸出：
   - 該用 skill 時有沒有用；不該用時有沒有誤觸。
   - 一開始有沒有把問題問完，問題寫得讓人看得懂嗎。
   - 撞到用量上限或換模型後，新 session 有沒有先讀交接檔。
   - guard hook 有沒有誤擋一般的工作。
5. **量測。** 用 `evals/host/impact.py`，固定模型、任務與 CLI 版本，設 `--total-budget`。出題之前先讀 [`evals/host/README.md`](evals/host/README.md) 的「出整套題之前」。
6. **把結果寫回框架。** 放在 `studies/<專案名>-<年月>/`：先寫規格與要量的東西，再跑，最後寫結果與限制。

## 還沒做的事

完整的清單與建議順序在 [docs/details/roadmap.md](docs/details/roadmap.md)。接手時特別要知道的：

1. **研究文件**：英文的長篇規格量過了（[S24](studies/research-2026-11/W-s24-result.md)），雙欄論文、中文公文和 OCR 過的檔案也量過（[驗證紀錄](studies/records/verification.md)）；真的掃描件還沒有。
2. **已經配置過的專案**：交接那句話改過，`AGENTS.md` 裡的舊句子要更新專案或手動換。
3. **Windows 工具呼叫 WSL 的命令邊界**：用 `wsl.exe -e` 直接執行、不經過 bash，轉換路徑；`agf check tools` 分開回報「PATH 上找不到」與「沒有檢查」。
4. 其他領域各用一個真實任務驗收，一次一個。規格與教材這一類做過了（第 6 輪，改寫一個教學網站的 NVMe 題庫和 20 章 PCIe 教材，studies/records/round6-site-comparison-2026-12-19.md）；雙欄論文只帶讀過一篇，其他領域還沒開始。第 5 輪（常駐規則瘦身）估算後沒有開跑，規則不動（studies/records/round5-spec-2026-12-19.md）。
5. **推送的憑證和 AI 隔開**：推送授權記下網址、兩份沙箱範本已經做了（2026-12-15）；兩份都在真實專案的複本裡試過。見 [docs/details/delivery.md](docs/details/delivery.md) 的「把推送的憑證和模型隔開」。
6. **別人裝得起來**：Claude Code 外掛、英文版文件、macOS 的 CI 已經加上（2026-12-15）；macOS 還不支援，CI 只跑 Linux 與 Windows（見 docs/details/roadmap.md）。英文版沒有請別人讀過。改 guard 或四份主要文件時要同步的副本，見 [docs/details/maintenance.md](docs/details/maintenance.md)。
7. **用開源專案，不重複造輪子**：流程在 [docs/details/security-process.md](docs/details/security-process.md)，第一道門檻用 `python -m agf.ecosystem candidate OWNER/NAME`。框架自己的元件和開源專案的對照在 [studies/records/inventory-2026-12-15.md](studies/records/inventory-2026-12-15.md)，第一批（第 4、14、18 項）做完了；第 17 項先量了 3 個 skill（studies/records/skills-pilot-2026-12-15.md）：write-plan 與 debug-root-cause 比不過不裝而退役，test-first 當時留下；2026-12-23 換新的模型重量，它和其他四個預設關閉的 skill 也都退役（studies/records/default-off-skills-2026-12-23.md）；同一天也量了原本推薦的五個，只留 review-sql（studies/records/default-on-skills-2026-12-23.md）。2026-12-18（studies/records/measurements-2026-12-18.md）：觸發量測改用 `claude plugin eval`（第 16 項）；README 加上 `npx skills` 的裝法（第 6 項）；交接留框架的做法（第 3 項）；align-with-me 留。第 17 項其餘 5 個也量完：receive-review、isolate-work、delegate-work 和不裝一樣而退役，finish-branch 留，write-skill 的題目逾時、資料不夠，先維持原狀；review-change 的描述已改寫（使用者採用）。盤點第 1 項（guard 對 CC Safety Net）與第 5 項（module vet 對 SkillSpector）比過，都留。第 4 輪（2026-12-19，studies/records/round4-spec-2026-12-19.md）做完：沒有 `module.json` 的 skill 專案也能審查與安裝，核准要使用者的 install 授權，也有移除單一 skill（`project remove`）與整個框架（`project uninstall`）的命令。

續接 hook 的 PreCompact、PostCompact、StopFailure、PreModelSwitch 在真的 Claude Code 裡各觸發過一次（2026-12-23，手動壓縮）；自動壓縮沒有看過。`skill-triggers.yml` 沒有在 GitHub 上跑過（會花錢、要 API key）。

## 踩過的坑

- **不要把量測資料夾整個 `git add`。** 原始串流有 session id、本機路徑與安裝的工具清單，這個 repo 是公開的。有忽略規則與 `tests/test_published_files.py`，commit 前還是要看暫存的檔案清單。
- **量測途中不要改會部署的檔案，也不要移動 HEAD。** 要試修改時複製一份框架，用 `--framework` 指過去。
- **假的 CLI 與假的 Docker 測不出隔離。** 改了量測的隔離，先用真的 Docker 與便宜的模型各組跑一次。
- **實機測試要認得是誰擋的。** 拒絕只算 guard 自己的訊息，成功只算退出碼 0；不然宿主自己的限制會被誤算成 guard 有效。
- **盲評分數不能跨輪比。** 舊版一定要和新版混在同一批重跑、重評。
- **對照組不能拿到處理。** 「只改必要的地方」「怎麼驗證」「不推送」都是框架的規則，寫進題目就等於兩組都裝了。
- **花錢之前先算樣本數。** 每組 20 次時，20 個百分點的真實差距只有約 15% 的機率達到 p<0.05。
- **題目先試跑，敘述也要拿標準答案的來源核對。** 對照組全過的題目，量幾次都沒有用。
- **試跑工具時，答案檔不要放在被分析的資料夾裡。** 索引工具會把答案一起收進去。
- **「本機執行」的工具要斷網跑一次才算數。** 有的工具下載過模型之後，第一次斷網執行仍然失敗。
- **給人的命令要帶真實路徑**，不要用 `<名稱>` 這種佔位字：bash 會把 `<` 當成讀檔。
- **在受保護的目錄裡跑命令，路徑寫完整。** guard 看不懂的路徑會擋下；仍被擋就問人，不要換寫法繞。
- **CI 的輸出會被截斷。** Windows 的問題要在本機的 Windows Python 跑完整測試才看得全。
- **hook 要自己設定 UTF-8。** Windows 預設用系統字碼頁，印中文會失敗。
- **無頭模式撞到用量上限時**，result 的 `subtype` 仍是 `success`，但 `is_error` 是 true。長時間的工作要能分段續跑。

## 操作範圍

- 推送、建立 PR、部署都要先得到明確的授權，規則在 [AGENTS.md](AGENTS.md) 與 [docs/details/delivery.md](docs/details/delivery.md)。
- 改完寫進 CHANGELOG，並更新這份文件。
- 與框架有關的經驗，在使用它的專案裡當下記錄，不要事後憑印象補寫。
