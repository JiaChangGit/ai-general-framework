# 免費模型的本機閘道：LiteLLM（2026-11-29）

Gateway（閘道：一個本機服務，把請求轉給各家模型供應商）。這份記錄選了什麼、實際做了哪些步驟，以及還沒驗證的部分。

## 為什麼要裝

OpenCode Zen 的免費額度在 2026-11-29 用完。之後 OpenCode 的 log 一直回 `Free usage limit reached`，`opencode run` 卡到 timeout 才結束。框架的免費模型工作只靠這一個來源，它停了，工作就全部停住。

## 選擇（2026-11-29）

- 只裝 LiteLLM，不裝 OmniRoute。
- 供應商：Cloudflare Workers AI、OpenRouter、Google AI Studio、Groq，以 Gemini 與 OpenRouter 為主。
- 閘道的 master key 存成權限 600 的檔案，由腳本讀取，不印出來。
- 閘道還沒好之前，原本給免費模型的工作改用 Claude Haiku 5.5 做完。

## 共同原則

- 只在 Docker 容器裡跑，port 只綁 `127.0.0.1`，不裝到主機。
- 不接 Anthropic 供應商。這個 Claude Code session 不經過閘道（不設 `ANTHROPIC_BASE_URL`）。
- 映像固定 digest，並用 cosign 驗過簽章。容器拿掉所有 capability，加 `no-new-privileges`，根目錄唯讀，用使用者自己的 uid 跑，限制記憶體與程序數。
- 供應商金鑰由使用者用會提示輸入的命令寫進自己的檔案，我不讀、不印。這個檔案以唯讀方式掛進容器，在容器裡才載入成環境變數，所以 `docker inspect` 看不到金鑰。
- 免費供應商會拿到送去的內容。只送公開資料，或沒有隱私、資安疑慮的專案資料；商用專案只送公開資料。每家的資料條款在第一次使用前核對，寫進研究資料庫。
- 移除：`docker rm -f agf-litellm`。主機上只留下使用者自己的金鑰檔與映像。

## 做了什麼

1. 版本：選 v1.110.2（2026-11-20 發布）。它是當天已經發布滿 7 天的穩定版裡版本最新的一個。LiteLLM 幾乎每天發版。
   - 這版有一個已知的 high 漏洞 GHSA-w5h5-479w-p5hx：JWT 與 SSO 登入時，會用使用者自己能改的 email 對到別人的帳號，1.111.0 修好。
   - 這裡不用 JWT，也不用 SSO，所以不受影響。
   - 其他 high 或 critical 的漏洞，都是 1.106.9 以前就修好的。
2. 映像：`ghcr.io/berriai/litellm-non_root@sha256:c3b5e373cb990e361b0e4934f77f075a9459d5e7f1a8d0e80c7d9199111ef688`，2.9 GB，以 uid 65534 執行，port 4000。
3. 簽章：用 cosign v3.1.4 驗過（`ghcr.io/sigstore/cosign/cosign@sha256:0f06154836d2de34f887a5c273506d52ca43edaa1d9e53e6510fa78a48f69c2d`，在用完就丟的容器裡跑）。
   - 簽章者是 `BerriAI/project-releaser` 的 release workflow，main 分支，commit ff73547，由 workflow_dispatch 觸發。
   - transparency log 也查過。
4. Trivy 0.76.2（`adapters/scanners.json` 固定的版本）掃了映像：wolfi 系統套件、Node 套件與 Python 套件都沒有 HIGH 或 CRITICAL，也沒有 secret。
   - 但 Trivy 沒有報出上面那個 GHSA-w5h5。這表示它查不到 litellm 這個套件本身的漏洞，只能當作其他相依套件的檢查。
5. 讀了映像裡的程式（斷網、唯讀）：
   - `STORE_PROMPTS_IN_SPEND_LOGS` 與 `store_prompts_in_spend_logs` 都要明確設成 true，才會把 prompt 存進 spend log。這裡沒有資料庫，所以根本沒有 spend log。
   - telemetry 只送 `LITELLM_TELEMETRY_GROUPS` 列出來的群組，沒有設就什麼都不送。
   - 啟動時預設會從 GitHub 下載價格表，用 `LITELLM_LOCAL_MODEL_COST_MAP=True` 關掉。
6. 設定檔（`config.yaml`）：
   - Gemini、Groq、Cloudflare 用 provider wildcard，由呼叫端指定模型。
   - OpenRouter 只列 2026-11-29 價格為 0 的 10 個 `:free` 模型，不用 wildcard，免得叫到要付錢的模型。
   - 不重試、不 fallback、不記訊息內容。
   - Gemini 與 Groq 只在帳號沒有開帳單時才是免費的。
7. 用一把用完就丟的 key 試開容器：
   - 只聽 `127.0.0.1:4000`。
   - 沒帶 key 回 401，key 錯了回 400。
   - 執行中沒有任何對外連線。
   - `docker inspect` 看不到 key。
   - 記憶體約 630 MB。
   - 試完已刪掉這個容器。

## 接上供應商之後（2026-11-29）

使用者輸入了金鑰。容器用 `start.sh` 啟動之後：
- 只聽 `127.0.0.1:4000`，沒帶 key 回 401。
- `docker inspect` 看不到任何金鑰。

### 每家能不能用

每個模型先送一題「回 ok」：

| 供應商 | 結果 |
|---|---|
| OpenRouter | 10 個 `:free` 模型有 7 個能用；另外 3 個是上游的速率限制（429） |
| Gemini | 只有 `gemini-flash-lite-latest` 穩定能用。3.7-flash、3.8-flash、flash-latest、gemma-4-31b 回「目前過載」（503）或逾時；pro 回 429（免費層沒有額度）；2.5-flash 回 404 |
| Groq | `Invalid API Key`：金鑰有送出去，對方不認得 |
| Cloudflare | 認證錯誤（code 10000）：API token 或 account ID 不對 |

Groq 與 Cloudflare 要使用者重新產生或核對金鑰。我沒有讀金鑰檔，所以不知道是哪一項打錯了。

### 品質（量到的）

用 OpenCode Zen 那次的同一組題目：

- **README 12 題**：4 份 README，答案要逐字引用原文。
- **埋好的 bug**：5 個，達標的門檻是「找到一半以上」。

| 模型 | README 12 題 | 埋好的 bug | 每題秒數 |
|---|---|---|---|
| openrouter/nvidia/nemotron-3-ultra-550b-a55b:free | 11 | 5，沒有多報 | 15～20 |
| openrouter/particle-ai/particle-1:free | 11 | 5，多報 1 | 2～7 |
| openrouter/nvidia/nemotron-3.5-super-vl:free | 10 | 5，沒有多報 | 11～34 |
| openrouter/recursive/flint-v1.0:free | 8 | 5，多報 1 | 34～168 |
| openrouter/nvidia/nemotron-3.5-lightning:free | 7（1 題逾時） | 4 | 33～79 |
| gemini/gemini-flash-lite-latest | 7（引文都沒逐字） | 3 | 1 |

對照：
- OpenCode Zen 的 deepseek-v4.1-flash-free 是 11 題。
- Haiku 5.5 是 5 個 bug、沒有多報。
- 多報的那一行（「找到的數量到上限就停」）是設計上的取捨，可能藏住後面的失敗，算有爭議，不算誤報。

結論：
- nemotron-3-ultra 與 particle-1 和 Zen 最好的模型同級，第二意見的初審也達標。
- Gemini 的免費層這一天大多過載，flash-lite 的品質不夠。
- 只量一次、題目少，只當方向。

### 資料條款（2026-11-29 讀官方原文）

| 供應商 | 讀到的 | 這裡的用法 |
|---|---|---|
| Gemini API 免費額度（[條款](https://aistudio.google.com/docs/terms)，2026-03-23 生效） | 屬於 Unpaid Services：送出的內容與回覆會用來改進 Google 的產品，人工審閱者可能閱讀；條款要使用者不要送敏感、機密或個人資料。只有在 EEA、瑞士、英國，才照付費的規則處理 | 只送公開資料 |
| OpenRouter（[FAQ](https://openrouter.ai/docs/faq)、[價格頁](https://openrouter.ai/pricing)） | OpenRouter 自己只記 metadata，不記 prompt，也不拿來訓練。會記錄或政策不明的供應商，要在隱私設定打開訓練開關才會被選到，但免費方案沒有「依資料政策選供應商」。免費模型每分鐘 20 次、每天 50 次，失敗的也算；買過 10 美元額度後每天 1,000 次 | 只送公開資料：免費模型背後的供應商各自的政策沒有確認 |
| Groq（[Your Data](https://console.groq.com/docs/your-data)，搜尋摘要） | 預設不保留推論的輸入輸出，不拿來訓練；排查或防濫用時最多保留 30 天，可以開 Zero Data Retention | 沒有隱私疑慮的專案資料可以送（金鑰修好之後） |
| Cloudflare Workers AI（[Data usage](https://developers.cloudflare.com/workers-ai/platform/data-usage/)，搜尋摘要） | 不拿客戶內容訓練模型；處理完就不保留，只留 metadata | 沒有隱私疑慮的專案資料可以送（金鑰修好之後） |

Groq 與 Cloudflare 這兩列只讀了搜尋摘要，第一次真的送專案資料之前，要再讀一次原文。
OpenRouter 的免費額度一天只有 50 次，這一輪的探測與量測就用掉了 40 次左右，所以不適合當大批工作的主力。

## 升到 v1.111.0（2026-12-04）

- **為什麼**：v1.111.0 修了 GHSA-w5h5（JWT 與 SSO 登入可以冒用別人）。這裡沒用到 JWT 與 SSO，但它是當天已發布滿 7 天的最新穩定版。
- **映像**：
  - 這一版沒有 `litellm-non_root` 的 tag，改用主映像 `ghcr.io/berriai/litellm@sha256:ce00096d012719d58c52cecfa373f7c6256dd1b0ff08f6fa607e10e9628f1f46`。
  - 這個映像本身就以 uid 65532 執行；啟動時照樣用 `--user` 指定主機上的一般使用者，根目錄唯讀、拿掉所有 capability。
  - 啟動腳本換成映像裡的 `/app/docker-entrypoint.sh proxy`。
- **簽章**：用 cosign v3.1.4 驗過，簽章者同樣是 `BerriAI/project-releaser` 的 release workflow。
- **不連出去**：
  - 新版有一個給管理介面用的「查新版」，會連到 GitHub。
  - 讀映像裡的程式之後，加上 `LITELLM_OFFLINE_MODE=true`：LiteLLM 自己會去抓的模型清單、版本檢查與 tokenizer 都改用內建的版本。
  - 另外也加上 `LITELLM_DISABLE_LATEST_RELEASE_CHECK=true`。
- **Trivy**（同一天、同一份漏洞資料庫）：
  - v1.111.0 與舊的 v1.110.2 都是 7 個 HIGH：6 個在映像的 openssl（4.0.4-r0 修好），1 個在 Python 的 semver 套件（3.1.3 修好）。
  - 舊版 11-29 掃出 0 個，是因為那時的資料庫還沒有這些漏洞。
  - 換版沒有比較差，還多修了 GHSA-w5h5。
- **實測**：
  - 換版後只聽 127.0.0.1，沒帶 key 回 401，`docker inspect` 看不到金鑰，記憶體約 950 MB（舊版約 630 MB）。
  - `agf ask --task review` 經 nemotron-3-ultra 找到 5 個埋好的 bug；gemini-3.5-flash 與 flint-v1.1 也都能叫。
- **OpenRouter 的免費名單**：改成 2026-12-04 的 11 個。flint 從 v1.0 換成 v1.1，多了 scaledown/toolcall；不放 `~recursive/flint-latest` 這種會跟著換版的別名。
- **備份**：舊的啟動腳本與設定都留在本機。

## 不在這一階段

這些留到下一階段（多模型三條路徑）：

- Claude 依 `models.json` 自動挑模型。
- 每個專案的資料等級設定。
- 把閘道接進框架的命令。
