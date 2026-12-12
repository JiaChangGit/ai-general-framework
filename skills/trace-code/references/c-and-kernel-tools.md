# 追 C 與 kernel 程式時的確定性工具

先用工具列出「可能的」呼叫與引用，再回到原始碼確認；工具的輸出是線索，不是呼叫圖本身。

## 工具與它們看不到的東西

2026-11-29 在一個答案已知的小 C 程式上實測（`main` → `run`，`run` 經由 `o->open`、`o->close` 呼叫 `real_open`、`real_close`，經由巨集 `CALL_TWICE(helper)` 呼叫 `helper` 兩次）：

| 工具 | 看到的 | 看不到的 |
|---|---|---|
| `ctags`（Universal Ctags 5.9.0） | 函式、struct 成員的定義位置 | 任何呼叫關係 |
| `cscope`（15.9） | `run` 呼叫了 `open`、`close` 這兩個成員名稱與 `CALL_TWICE`；文字搜尋找得到 `.open = real_open` 這行 ops table | `real_open`、`helper` 的呼叫者（一個是 function pointer，一個在巨集參數裡） |
| `cflow`（1.7，沒有前處理） | `main → run → helper`、`CALL_TWICE` | 經由 function pointer 的 `real_open`、`real_close` |
| `cflow --cpp` | 巨集展開後的呼叫 | 需要系統標頭與正確的 include 路徑才跑得起來；kernel 要用它自己的 config 與 include |
| `clangd`＋`compile_commands.json` | 依實際編譯參數解析的定義與引用 | 這次沒測；kernel 要先用 kernel 原始碼樹裡 clang-tools 目錄下的 gen_compile_commands.py 產生 `compile_commands.json` |

所以：

- **function pointer 與 ops table**：用 cscope 的文字引用（`cscope -d -L0 名稱`）找到 ops table 的初始化，記下「成員 → 函式」的對應，再找誰呼叫那個成員（`-L0 open` 或 `o->open`）。kernel 的 `file_operations`、`*_ops` 都是這樣。
- **巨集**：讀巨集定義；要展開時用 `cflow --cpp` 或 `clangd`，並寫明用的 config。
- **條件編譯**：結果依 `CONFIG_*` 而定，寫明是哪一份 `.config`；沒指定時兩條路都列出來。

## 沒有安裝時

本機沒有這些工具時，在用完就丟的容器裡跑，不裝到主機（裝到主機要先問使用者）。原始碼用唯讀掛載，索引寫在容器裡：

```console
docker run --rm -v "$PWD":/src:ro python:3.12-slim sh -c 'apt-get update -qq && apt-get install -y -qq --no-install-recommends universal-ctags cscope cflow cpp >/dev/null && mkdir /w && cd /w && cp -r /src/目錄 . && cscope -b -k -q -R && cscope -d -L3 函式名稱'
```

要固定版本時，把映像檔換成 `adapters/scanners.json` 裡 runtime 那個 digest；套件版本以容器裡 `--version` 印出來的為準，寫進追蹤紀錄。

## 規模

整個 kernel 的索引很大、很慢；先限定子系統或目錄（例如 `drivers/net/ethernet/某廠商/`），codebase-memory 這類圖工具也只在子系統上當候選清單用，記憶體 12 GB 的機器不要對整個 kernel 建圖。
