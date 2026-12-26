# 韌體與系統程式

寫開機程式、驅動、kernel、RTOS、模擬器，或要讀二進位檔、照規格做事時讀。範本都在框架根目錄（位置寫在 `.agf/managed/agf-cli.md`）。

| 要做的事 | 用什麼 |
|---|---|
| 核對某個 byte、bit 欄位 | `agf read`（下面一節） |
| 從規格找一個欄位、一條規則 | [spec-reading.md](spec-reading.md) |
| 用 GDB 看 QEMU 裡的程式 | `templates/qemu-gdb.md`、`templates/gdb.commands` |
| 記下一個錯和它的原因 | `templates/bug-record.md`：重現、症狀、定位、根因、修正、回歸 |
| 畫狀態、時序、位址範圍 | tools 指引的「圖解」；位址範圍和欄位用 D2 的格子（`grid-columns`） |
| 編譯大型程式 | 先看 `agf limits`，再用 `agf limits run --need 大小 -- 命令` |

模擬器裡通過，不等於真的板子也通過：回報時寫清楚是在哪裡跑的。燒錄和抹除裝置要使用者當次明確的「特別權限」。

## 找呼叫關係、找卡住的地方

| 遇到的問題 | 可選的方法與工具 | 要保留的判斷 |
|---|---|---|
| C 或 kernel 的呼叫關係、符號定義與引用 | `ctags`、`cscope`、`cflow --cpp`；有 `compile_commands.json` 時用 `clangd` | 經由 function pointer 與巨集參數的呼叫，`cscope` 和 `cflow` 都列不出來（2026-11-29 在答案已知的小程式上試過）。用 `cscope -d -L0 名稱` 找到 ops table 的初始化，再找誰呼叫那個成員；巨集用 `cflow --cpp` 展開。結果隨 `CONFIG_*` 改變，寫明是哪一份設定；結論回到原始碼核對 |
| 程式卡住、變慢或系統呼叫失敗 | `gdb`、`strace`；量效能用 `perf` 或專案 benchmark | 先能重現；追蹤工具會改變時序，不能單獨證明 race 不存在 |

## 二進位：核對 byte 與 bit

用現成的工具：`xxd -s 0x10 -l 64 檔案` 看某一段的位元組，`xxd -b` 看 bit，`readelf`、`objdump` 看執行檔。先從規格或結構定義確認三件事，再把數字當成答案：位元組的順序（低位在前或在後）、bit 0 是最低還是最高位、有沒有正負號。只給欄位或暫存器名稱時，先找它的配置，不猜位移。STM32 的 CPU／Flash 位址與檔案位移不同，要先確認檔案從哪個位址開始。

