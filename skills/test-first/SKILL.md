---
name: test-first
description: Change behavior test-first - write a test that states the expected behavior, watch it fail for the expected reason, then make the smallest change that passes. Use when implementing a feature or fixing a bug in code that has or can have automated tests; not for exploratory spikes, documentation or configuration-only edits, or finding the root cause of a failure (debug-root-cause).
---

# 先寫會失敗的測試

## 順序

1. **先寫測試**：用專案既有的測試框架與風格，寫一個只說明「這次要的行為」的測試。名字寫成行為的描述，例如 `test_rollback_refuses_a_disabled_module`。
2. **看它失敗**：跑這一個測試，確認它失敗，而且失敗的原因正是「功能還沒做」或「bug 還在」。如果它通過了，表示測試沒抓到要的東西，改測試，不要往下走（替既有行為補測試是例外，見「判斷」的植入錯誤那一條）。如果是因為拼字、import 之類的原因失敗，先修好測試本身。
3. **最小的實作**：只寫讓這個測試通過所需的程式，不順便加之後「可能會用到」的功能。
4. **再跑一次**：這個測試通過，再跑相關的整組測試，確認沒有弄壞別的。
5. **整理**：需要時再整理結構，每次整理後都重跑測試。

## 判斷

- 一次只加一個行為。一個測試失敗的原因說不清楚，就是一次做太多了。
- Bug fix（修正錯誤）：先寫能重現這個 bug 的測試，確認它失敗，修好後它變成回歸測試。
- 改的是驗證器或 checker（判定 PASS 的程式）時，除了這次要修的那一種，也替它其他應該拒絕的輸入各寫一個測試：空的、缺欄位、只有部分結果、非零退出。這些測試對現有程式第一次就會通過，用途是把既有的拒絕條件固定下來，不違反第 2 步；回報時和這次先失敗的那個測試分開列。
- 替已經存在的行為補測試或驗收（整合、互通、端到端）時，第一次就會通過，看不到它失敗。這時在副本（複製到專案外的暫存目錄，不要直接改工作目錄）裡植入至少一個真的可能發生的錯誤，確認它會失敗，再把通過當成證據；植入後仍然通過，就是判定有漏，先補判定。系統有自動補救的路徑（重試、逾時、備援）時，另外檢查補救的次數：結果正確，不代表走的是原本的路。植入的錯誤不進版本庫，回報寫明植入了什麼、哪些測試抓到。
- 測試難寫，通常表示程式的介面不好測；先想介面，不要用 mock 把整段邏輯蓋掉。
- 現有測試框架做不到的（例如要真硬體或外部服務），寫明這一步怎麼驗證、哪些沒驗證，不假裝有測試。

## 不適用

探索性的試做（spike）、只改文件或設定、找不出原因的失敗（先用 debug-root-cause 找原因）。試做留下來要變成正式程式時，補回先失敗的測試。

## 回報

每個行為列出：測試名稱、第一次失敗的訊息（證明它真的抓到問題）、通過後的結果。
