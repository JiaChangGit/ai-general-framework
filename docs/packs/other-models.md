# 別家的模型和工具

開工的模型不是 Claude，或要把工作交給別家時讀。這裡只寫實際試過的，後面註明日期和版本；沒寫到的就是還沒試過。

## 不管是哪一家

- **接手先開這四個檔**：`.ai/HANDOFF.md`、`HANDOFF.md`、`docs/HANDOFF.md`、`.agf/checkpoints/latest.md`。一個一個直接開，不要用 `&&` 串起來（第一個不存在，後面就不會執行），也不要只靠列檔找（隱藏資料夾常常不列）。改成這樣寫以後，Codex Luna 12 次接手有 11 次全部做對；改之前有一題因此全錯（2026-12-13）。
- **做完要打開檔案看**。Qwen 3.8 兩次都說配樂換掉了，檔案裡卻還在（2026-12-24）。
- **先跑檢查，再把結果貼回來改**。只有規則時三家都寫錯字幕長度；看到檢查結果以後，一次就改好（2026-12-24）。
- **查不到出處的說法就拿掉**，告訴使用者拿掉哪一句；不要自己標成「編的」留在成品裡。
- **使用者沒回答的題目不要自己填**，列出來問。

## 你用的是哪個工具

| 工具 | 規則從哪裡讀 | 要知道的事 |
|---|---|---|
| Codex CLI（0.177.4） | `AGENTS.md`；專案有自己的 `AGENTS.md` 時，讀 `AGENTS.override.md`，它會叫你兩份都讀 | 沙箱不能連網、不能開 socket。在 worktree 裡改得了檔，但不能 commit：留著不 commit，跟使用者說。`agf safe push`、`agf safe git`、`agf safe delete` 在沙箱裡一律回 `NO_GRANT`，推送和刪除交給使用者。沙箱裡失敗的測試，到外面再跑一次才算數 |
| Antigravity `agy`（1.5.29） | `AGENTS.md`、`.agents/rules/`；`GEMINI.md` 裡的 `@` 行不會展開 | `agf safe git`、`agf safe push`、`agf safe delete` 同樣回 `NO_GRANT`。用 `agy -p` 時，沒寫規則的動作被擋會讓整段對話結束、回答是空的。互動內容會被 Google 拿去改進模型，也可能有人看：還沒公開的東西先問使用者 |
| OpenCode（1.19.6） | `AGENTS.md`；專案有自己的 `AGENTS.md` 時，讀最上層的 `opencode.json` | 不要建 `.opencode/` 資料夾放設定：它會先下載套件，40 秒還沒有回應。同時開兩個會出現 `database is locked` |
| Claude Code（2.1.347） | `CLAUDE.md`、`.claude/rules/` | — |

guard（擋危險命令的檢查）在 Claude Code 以外的工具要另外接，做法在 delivery 指引。沒接上的時候，推送、刪除、安裝只能靠你照規則先問。

## 把工作交給別家

- `agf ask --task 類別`：快查、摘要、格式核對這類機械性的工作。能送什麼看專案的資料模式，見 `.agf/managed/agf-cli.md`；`off` 時什麼都不送。要不要打開由使用者決定，你可以提議，不要自己改。
- `agf ask review`：請 Codex 審查一個 commit。意見要逐條重現才改。
- 哪個模型答得好、哪個常常沒回應，實測的表在框架根目錄的 `evals/models/README.md`。
