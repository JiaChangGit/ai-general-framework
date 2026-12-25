# 韌體與系統程式

寫開機程式、驅動、kernel、RTOS、模擬器，或要讀二進位檔、照規格做事時讀。範本都在框架根目錄（位置寫在 `.agf/managed/agf-cli.md`）。

| 要做的事 | 用什麼 |
|---|---|
| 核對某個 byte、bit 欄位 | `agf read`（下面一節） |
| 從規格找一個欄位、一條規則 | [spec-reading.md](spec-reading.md) |
| 用 GDB 看 QEMU 裡的程式 | `templates/qemu-gdb.md`、`templates/gdb.commands` |
| 記下一個錯和它的原因 | `templates/bug-record.md`：重現、症狀、定位、根因、修正、回歸 |
| 畫狀態、時序、位址範圍 | tools 指引的「圖解」；位置本身有意義的圖用 `agf make page` 的 `draw` |
| 編譯大型程式 | 先看 `agf limits`，再用 `agf limits run --need 大小 -- 命令` |

模擬器裡通過，不等於真的板子也通過：回報時寫清楚是在哪裡跑的。燒錄和抹除裝置要使用者當次明確的「特別權限」。

## 找呼叫關係、找卡住的地方

| 遇到的問題 | 可選的方法與工具 | 要保留的判斷 |
|---|---|---|
| C 或 kernel 的呼叫關係、符號定義與引用 | `ctags`、`cscope`、`cflow --cpp`；有 `compile_commands.json` 時用 `clangd` | 經由 function pointer 與巨集參數的呼叫，`cscope` 和 `cflow` 都列不出來（2026-11-29 在答案已知的小程式上試過）。用 `cscope -d -L0 名稱` 找到 ops table 的初始化，再找誰呼叫那個成員；巨集用 `cflow --cpp` 展開。結果隨 `CONFIG_*` 改變，寫明是哪一份設定；結論回到原始碼核對 |
| 程式卡住、變慢或系統呼叫失敗 | `gdb`、`strace`；量效能用 `perf` 或專案 benchmark | 先能重現；追蹤工具會改變時序，不能單獨證明 race 不存在 |

## 二進位：用固定讀取器核對 byte 與 bit

要求從已儲存的二進位檔讀某個 offset（檔案起點算起的位移）、擷取 bit field（由數個位元組成的欄位）或 hex dump（十六進位逐列檢視）時，用既有 `binary bytes|bits|dump`，不每次重寫讀檔程式。入口依 `.agf/managed/agf-cli.md` 所列 CLI 路徑，參數查對應 `--help`。讀取只限一般檔案，不讀即時裝置、pipe 或硬體暫存器；副檔名不限 `.bin`。

`bytes` 預設 unsigned little-endian（無號、低位元組在前），明確為 big-endian 的格式才加 `--endian big`；預設不代表已確認檔案格式。`bits` 固定 little-endian、LSB-first：第一個 byte 的最低位元是 bit 0，讀滿該 byte 後接下一個 byte 的低位元。big-endian 多 byte 欄位、MSB 編號（最高位元編為 0）或 signed（有號）數值，先釐清規格對照，不能直接套用此 bit 命令。`dump` 呈現原始排列，沒有端序轉換。

數值同時回報 hex、十進位與所用順序，保留實際原始 bytes；十進位在 JSON 中是字串，避免工具解析大整數時丟失精度。只給欄位／暫存器名稱時，先找既有 spec、結構或檔案 layout（配置）對照；未知且影響結果才問，不猜 offset。STM32 的 CPU／Flash 位址與檔案位移不同，需先確認檔案基底與映射，也不因本工具唯讀就取得連接硬體的權限。

不要讓讀取量隨檔案大小成長：單次數值最多 64 bytes、dump 最多 4096 bytes；需要更多就指定相關切片。短讀或 `PARTIAL` 表示要求未完整滿足，不能當成功；`range_sha256` 只識別實際讀出的片段，不代表整檔或原子快照。多欄可在一次工具呼叫安排數個獨立命令並逐一核對，不將不可信路徑拼成 shell 字串。沒有 `python` 時找已安裝的 `python3`／`py -3`；不自動用 `uv run` 下載環境。結果可能含私人二進位內容，依授權保存與分享。
