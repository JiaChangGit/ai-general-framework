# 許可和守衛的細節

哪些事 AI 會先問你，在[這一頁](../delivery.md)。這裡放怎麼開許可、守衛擋什麼、推送被擋下來怎麼辦。每一條是試出來的還是照文件寫的，完整的經過在[紀錄](../../studies/records/permissions-and-guard-2026-12.md)。

## 開一張許可

你要出門，又想讓 AI 繼續做，就先開許可。在**自己的終端機**貼，一行只管一個資料夾、一種事：

```console
/usr/bin/sudo /usr/local/sbin/agf-grant add ~/src/my-project git 2h; /usr/bin/sudo -k
/usr/bin/sudo /usr/local/sbin/agf-grant add ~/src/my-project push 2h; /usr/bin/sudo -k
/usr/bin/sudo /usr/local/sbin/agf-grant add ~/src/my-project delete 1h; /usr/bin/sudo -k
/usr/bin/sudo /usr/local/sbin/agf-grant add ~/src settings 30m; /usr/bin/sudo -k
/usr/bin/sudo /usr/local/sbin/agf-grant add ~/.local/opt install 1h; /usr/bin/sudo -k
/usr/bin/sudo /usr/local/sbin/agf-grant add ~/src/my-project spend 6h 30; /usr/bin/sudo -k
```

最後一行的 `30` 是最多花 30 美元。看有哪些許可、全部收回：

```console
/usr/local/sbin/agf-grant list
/usr/bin/sudo /usr/local/sbin/agf-grant revoke all; /usr/bin/sudo -k
```

- 路徑照抄，不要縮短。AI 可能在別的地方放一個同名的假程式，騙你打密碼。
- 最後的 `sudo -k` 讓電腦忘掉剛才的密碼，別的程式就借不走。
- 最長 48 小時，時間到自動失效。許可檔只有管理員寫得到，AI 假造不了。
- 第一次用以前要先裝 `agf-grant`，命令在 `templates/agf-grant` 的開頭。

### 工具有嚴重漏洞時

`agf check alerts` 說某個工具有嚴重漏洞、而且有修好的版本時，AI 不用先問就可以更新。要同時符合：

- 工具登記在 [third-party.json](../third-party.json)，裝在你的家目錄，不用管理員密碼。
- 只換成同一個工具、`agf check alerts` 指名的那個版本。

照這個順序做：

1. 讀那則公告，確認說的是你在用的版本。
2. 下載新版，核對發行者的簽章或 SHA-256，用 `agf safe scan` 掃描。有一項沒過就不換。
3. 舊版和它的設定改名留在旁邊。
4. 換上新版，跑一次 `--version` 確認能動。不能動就退回。
5. 馬上告訴你換了什麼、為什麼、退回的命令，再用 `agf start step` 記一筆。

被人放了惡意程式的版本，先停用，只換到發布滿 7 天的版本；它讀得到的金鑰當成已經外洩，請你換掉。一般的更新、裝新的工具、要管理員密碼的，照舊先問。沒有修好的版本時，換成別的工具要過這幾項，有一項沒過就先問：超過 1,000 顆星、半年內有人維護、授權可以用、掃描沒有重大問題、確定是官方的那一份。

### 誰可以答應

你人在電腦前時，安裝、花錢和一般設定在對話裡答應就好。改 main、推送、刪檔和守衛自己的設定，一定要有許可，因為守衛分不出對話裡是不是你。

## AI 有許可時怎麼做

| 種類 | 用什麼命令 | 先備份什麼 |
|---|---|---|
| `git` | 會丟東西的用 `agf safe git --repo R --apply -- <git 參數>`，其他照平常 | 所有分支、還沒提交的改動、還沒追蹤的檔 |
| `push` | `agf safe push --repo R --apply -- git push ...`，開 PR 和發布也用它 | 遠端和本機的所有分支。推之前先掃秘密 |
| `delete` | `agf safe delete PATH... --apply`。它也會列出還有哪些檔提到被刪的東西 | 原檔 |
| `settings` | 用 Edit 或 Write 改，不能用 shell | 守衛每次都先複製原檔 |
| `install` | 照[檢查的順序](security-process.md)，再記進 [third-party.json](../third-party.json) | 被換掉的舊版 |
| `spend` | `agf ask` 的每日上限會提高到許可裡的金額 | 不用 |

備份放在 `~/.local/share/agf/backups/`。`agf safe backups` 列出來，`agf safe restore <備份> --apply` 還原，`agf safe prune --apply` 刪掉超過 30 天的。每次用到許可，都記在 `~/.local/state/agf/grant-use.jsonl`。

推送的許可會記下當時的網址，之後推到別的網址一律拒絕。

## 有許可也不行的

- 用管理員權限執行。AI 試一次就擋一次、記一次，同一個對話滿三次，許可全部失效，要開新的對話。
- 跳過檢查，像是 `--no-verify`、`[skip ci]`、關掉 workflow。
- 刪掉整個 repository、把它改成公開、發布到 npm 或 PyPI。
- 燒錄或抹除硬體。
- 拿掉守衛，或把它放寬。

守衛認不出所有下單到券商的寫法，那一項只靠規則。CI 的設定可以改，但是要告訴你改了哪些檢查，刪掉或放寬以前先問你。

## 推送被掃描擋下來

結果是 `SCAN_FAILED` 時，`findings` 會列出哪個檔、第幾行、哪一次提交，不會印出內容。

1. 是真的密碼或金鑰，先作廢換新的，再來談怎麼從歷史裡清掉。
2. 懷疑是誤判，AI 要先證明那個值是什麼，例如重算檔案的指紋來比對，把證據給你看，再問你要不要放行。
3. 你答應了，在專案最上層的 `.gitleaksignore` 寫一行 `commit:檔案:規則:行號`。只放行那一筆，不放行整個檔案或規則。
4. 你開這個專案的 `settings` 許可，AI 再推一次。沒有許可，會得到 `EXCEPTION_NEEDS_USER`。
5. 推之前在副本裡放一個假金鑰，確認掃描還是會擋。

## 兩個守衛各擋什麼

除了 AGF 的守衛，也建議裝開源的 [CC Safety Net](https://github.com/kenryu42/cc-safety-net)。兩個同時看，任何一個說不行就不執行。

| 危險 | 誰擋得住 |
|---|---|
| 一般推送 | 只有 AGF |
| 強制推送、丟掉還沒存的工作 | 兩個都擋得住大部分 |
| 刪專案裡的檔 | 主要是 AGF |
| 刪專案外面的檔 | CC Safety Net 全部，AGF 約六成 |
| 從網路抓腳本直接執行 | 兩個都擋得住大部分 |
| 清掉整顆磁碟、讀密碼和金鑰 | 只有 CC Safety Net |

這是 2026-12-25 拿 864 種寫法讓兩邊各判斷一次的結果，每一種的數字在[紀錄](../../studies/records/permissions-and-guard-2026-12.md)。更新任何一個守衛以後，用 `python3 -B evals/guard_side_by_side.py cc-safety-net的資料夾` 再比一次。

CC Safety Net 不認得 AGF 放金鑰的資料夾。`agf install template cc-safety-net-policy` 會印出一份設定，把那個資料夾也列為不能讀，由你在終端機套用。

## 守衛擋不到什麼

- **程式執行以後做的事。** 它只看命令的文字。AI 寫一個腳本，腳本裡面推送，它看不到。
- **沒有接上的工具。** Windows 桌面版的 Codex 和 Antigravity 沒有接。
- **你沒有列出來的資料夾。** 「改 main 要許可」只管 AGF 自己，其他專案要寫進設定的 `main_protected_paths`。

每個工具還有自己的狀況：

| 工具 | 要注意什麼 |
|---|---|
| Claude Code | 它自己的拒絕規則排在守衛後面，守衛放行也解不開。改 `.claude/settings.json` 時還會問坐在電腦前的人，所以你不在時改不了 |
| Codex | 要你按 `t` 信任過 hook 才會執行，改過要重新信任。在 `~/.codex/config.toml` 的 `[features]` 加 `unified_exec_tty = false`，不然它開一個終端機打字，守衛看不到 |
| Antigravity 的 `agy` | 守衛自己壞掉時，它會照常執行命令。在它的設定裡把 `command(git push)` 這類也列進 `permissions.deny`，多一層保險 |
| Codex 和 `agy` 的沙箱 | 沙箱裡看不到許可，`agf safe` 的命令都會回 `NO_GRANT`。推送留給你或 Claude Code |
| Windows 的 PowerShell | 看得懂常用的寫檔和刪檔命令，看不懂 .NET 的寫法和 `.ps1` 檔裡面的內容 |

想知道守衛有沒有真的擋，要看到「agf guard refused this call」，而且專案沒有變。只看到錯誤不算，AI 工具自己也會拒絕。

## 真的不想讓 AI 推得出去

守衛防手滑，擋不住被惡意網頁操控的 AI。要真的擋住，就讓 AI 執行的程式拿不到 GitHub 的登入：

1. **關進沙箱。** 沙箱是作業系統隔出來的一塊，裡面的程式讀不到登入檔，也連不到別的地方。推送走 `agf safe push`，它在沙箱外面執行。
2. **把 `gh` 登入的權限縮到最小。**
3. **在 GitHub 上保護 main**，不准強制推送和刪除。

| 工具 | 沙箱怎麼開 |
|---|---|
| Claude Code | 把 `agf install template claude-sandbox-settings` 印出來的內容併進設定檔。需要 bubblewrap 和 socat，Windows 要在 WSL2 裡 |
| Codex | 自己的沙箱預設就不能連網，不用另外開 |
| OpenCode | 用 sandbox-runtime 包住：`srt -s ~/.srt-settings.json opencode`，設定用 `agf install template srt-settings` 印出來 |

2026-12-15 和 12-23 在真的專案上試過。登入檔讀不到，直接連 GitHub 推送走不通，`.git/hooks` 寫不進去，建置和測試照常。寫死 `/tmp` 的程式和 Docker 在裡面不能用。2026-12-27 在 WSL 上用假檔案再試：寫到外面、連網、用 Docker、從 Linux 叫 Windows 程式都失敗。**沒有列在 `denyRead` 的檔都讀得到**：範本列了常見的登入檔和 Windows 的使用者資料夾，你有別的就自己加。專案放在 Windows 的使用者資料夾裡時，Claude Code 會連專案都讀不到：在專案自己的 `.claude/settings.json` 的 `sandbox.filesystem` 加 `"allowRead": ["."]`（個人設定裡的 `.` 指的是 `~/.claude`，寫在那裡沒有用）；`srt` 的範本已經有了。以前用過範本的人，設定不會自己更新，要再印一次。

## 只能由你自己做的

除非你點名那一件，給了特別權限，AI 只準備到前一步。你說「全部都可以」不包含這些：

- 寫入 SVN 的版本庫。
- 燒錄或抹除 STM32 這類裝置，包括從除錯器間接寫進去。
- 連線到券商，或送出委託。

## 不留 AI 的痕跡

裝了 AGF 的 Git 專案，預設不讓 AI 工具的檔案進到版本裡，提交訊息也不能加 AI 的署名。`agf check traces --target <專案>` 會列出已經進去的，它不會改你的歷史。

學校、公司、期刊或開源專案要求說明用了 AI，就照他們的規定寫。Linux kernel 要寫在 cover letter 裡。
