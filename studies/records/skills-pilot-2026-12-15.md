# 三個重疊 skill 的試水溫量測（2026-12-15～16）

[對照表](inventory-2026-12-15.md)第 17 項的第一步：框架的 skill、別人的對應 skill、不裝 skill，三組用同一批題目比。使用者選的方式：Sonnet 5.5、題目取自別人的開源專案、先量 3 個。

## 比什麼

| 框架的 skill | 對手（照 [資安流程](../../docs/security-process.md) 審過） | 為什麼挑它 |
|---|---|---|
| test-first | obra/superpowers 的 `test-driven-development`（commit `522986da`） | 不依賴同一套的其他 skill；框架的版本原本就參考它 |
| debug-root-cause | mattpocock/skills 的 `diagnosing-bugs`（commit `4cf254eb`） | superpowers 的那個會叫用另外兩個 skill，單獨拿出來不完整 |
| write-plan | obra/superpowers 的 `writing-plans`（commit `522986da`） | 用途最接近；它引用的其他 skill 只在計畫寫完之後的執行階段用到 |

三組：`skills-only`（只裝框架的那個 skill，沒有規則）、`outside`（只裝對手，`impact.py` 新加的組）、`control`（什麼都不裝）。受試 session 不能用命令列，只能用 `run_tests` 跑測試。

## 題目

12 題，取自 boltons（BSD-3）、humanize（MIT）、tabulate（MIT）這一年的真實修正，材料是修正之前的檔，隱藏檢查改寫自原作者隨修正加的測試（[evals/skills-pilot](../../evals/skills-pilot/SOURCES.md)）。`build.py` 在斷網的容器裡驗證每一題：原本的程式過不了、原作者的修正會過、給受試者的測試不會洩漏 bug。

- **debug**：只給症狀，要修好而且原本的行為不能壞。
- **test-first**：修改要求；除了修對，受試者寫的測試要在原本的程式上失敗（也就是抓得到這個 bug）。
- **write-plan**：第一段只寫 PLAN.md，第二段是新的 Haiku session，只照計畫實作。

**先校準**（S23 的教訓）：Haiku 不裝 skill 跑一次。第一組題目答對 9/12，debug 4/4，太簡單；換掉 5 題之後，debug 仍然 3/4、計畫題 2/4。不再一題一題加難，額度改成：計畫題每組 2 次，test-first 與 debug 每組 1 次，主要看是不是都滿分、誰比較省。

## 結果

| | 框架的 skill | 對手 | 不裝 | skill 實際被叫用 |
|---|---|---|---|---|
| write-plan（4 題 × 2 次） | 6/8，成本中位數 0.156 | 6/8，0.149 | 6/8，0.127 | 框架 8/8，對手 6/8 |
| test-first（4 題 × 1 次） | 1/4 | 0/4 | 0/4 | 0，0 |
| debug（4 題 × 1 次） | 3/4 | 3/4 | 3/4 | 0，0 |

成本是 CLI 回報的等值美元（用的是 Pro 額度，沒有實際扣款）；三次量測合計約 4.7 美元。

- **write-plan**：兩個 skill 都有被用到，但三組做對的比例一樣，失敗的是同一題（tableutils：計畫寫了，Haiku 照著做仍漏掉空表格的情況）。框架的 skill 比不裝多花約 23%。
- **test-first**：12 次裡 skill 一次都沒被叫用。三組都把原始碼修對了，但幾乎都沒寫測試：只有 1 次動了測試檔，就是框架組通過的那一次；只有一次，看不出是不是 skill 的影響。
- **debug**：12 次裡 skill 一次都沒被叫用；三組都卡在同一題（`fractional(0)` 該回「0」）。
- 校準時 Haiku 不裝 skill，test-first 4 題有 3 題寫出抓得到 bug 的測試；Sonnet 三組合計 12 次只有 1 次。

## 解讀與限制

- write-plan 在這 4 題上，框架的與對手的都沒有比不裝好，框架的還比較貴。照使用者定的規則（比不過的退役），框架的 write-plan 應退役，對手也不採用。
- test-first 與 debug-root-cause：在「使用者回報 bug、要求修改」這種自然的請求裡，兩邊的 skill 都沒被叫用，所以這次量不到它們的內容好不好，只量到「放著不會被用」。2026-12-04 的觸發量測（請求直接對應 skill 用途）有用到，這次的請求比較像真實的回報。
- 樣本小：計畫題每組 8 次，其他每組 4 次；題目是小型函式庫裡規格清楚的 bug，現在的模型不靠 skill 就修得好。結論只適用於這類任務。
- 受試 session 沒有命令列，也沒有框架的常駐規則；和平常的使用情境不同。
