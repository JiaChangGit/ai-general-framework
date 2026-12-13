# 免費模型的已知答案量測

`agf ask` 只用量過的模型。新模型要先用這裡的兩組題目量過，結果寫進 `adapters/models.json` 的 `measured`，才能排進某一類工作的順序。

## 兩組題目

- **README 逐字引用**（`tasks.json` 的 `readme_quotes`）：四份公開 repo 的 README，固定在 2026-11-29 的 commit。模型要回答三件事：預設有沒有 telemetry、附一句 README 原文佐證、怎麼關掉。三件事各 1 分，滿分 12。引文要逐字出現在 README 裡才算，比對時忽略空白、引號與 Markdown 標記。門檻 10 分。
- **埋好的 bug**（`planted_bugs`）：`planted_bugs.py` 裡埋了 5 個錯誤，行號差 2 以內算找到。門檻 3 個。第 30 行「到上限就停」是設計上的取捨，算有爭議，不算誤報。

## 怎麼跑

```console
python3 -B evals/models/run.py --model openrouter/particle-ai/particle-1:free --out result.json
python3 -B evals/models/run.py --model claude-haiku-5-5 --backend claude --only planted_bugs
```

- README 用 `gh api` 抓一次，放在系統暫存目錄的 `agf-model-evals/`。
- 閘道上的模型要先啟動本機的 LiteLLM 容器（見 `studies/research-2026-11/Z4-phase4-gateway.md`）。
- OpenRouter 只量 `:free` 的模型。

## 2026-11-29 的結果

| 模型 | README 12 題 | 埋好的 bug |
|---|---|---|
| openrouter/nvidia/nemotron-3-ultra-550b-a55b:free | 11 | 5，沒有多報 |
| openrouter/particle-ai/particle-1:free | 11 | 5，多報第 30 行 |
| openrouter/nvidia/nemotron-3.5-super-vl:free | 10 | 5 |
| openrouter/recursive/flint-v1.0:free | 8 | 5，多報第 30 行 |
| openrouter/nvidia/nemotron-3.5-lightning:free | 7（1 題逾時） | 4 |
| gemini/gemini-flash-lite-latest | 7（引文都沒逐字） | 3 |
| OpenCode Zen deepseek-v4.1-flash-free | 11 | 沒量到（額度用完） |
| claude-haiku-5-5 | 沒量 | 5，沒有多報 |

2026-12-04 用 `run.py` 重量（Gemini 那天大多過載，只量得到有回應的）：

| 模型 | README 12 題 | 埋好的 bug | 結果 |
|---|---|---|---|
| openrouter/baidu/ernie-5.5-flash-preview:free | 11 | 5，多報第 30 行 | 排進順序，但只收公開資料：OpenRouter 說 preview 模型會記錄提示文字 |
| gemini/gemini-3.5-flash | 11 | 3 | 排在每個順序的最後，因為慢，一題 17～35 秒 |
| gemini/gemini-3-flash-preview | 9 | 3 | 引文沒達標 |
| gemini/gemma-4-31b-it | 3 | 0 | 量到一半一直被限速（429），不算數 |
| claude-haiku-5-5（真的叫一次備援） | — | 5 | 0.0015 美元 |

2026-12-04 晚上量 Cloudflare Workers AI（使用者的免費方案，每天 10,000 neurons）：

| 模型 | README 12 題 | 埋好的 bug | 結果 |
|---|---|---|---|
| cloudflare/@cf/openai/gpt-oss-120b | 11 | 5，沒有多報 | 排在 review 第一、其他三類第二；一題 3～6 秒 |
| cloudflare/@cf/qwen/qwen3.8-27b | 11 | 0（80 秒後空白） | 不排；第一輪還碰到 Cloudflare 自己的 120 秒逾時 |
| cloudflare/@cf/deepseek-ai/deepseek-v4.1-flash-1017 | — | — | 免費方案不能用（403） |
| cloudflare/@cf/zai-org/glm-5.3 | — | — | 免費方案不能用（403） |

gpt-oss-120b 第一輪全部是空白答案：Workers AI 沒指定 `max_tokens` 時一次只回 256 個 token，這個模型先推理，額度在寫答案前就用完了。`agf ask` 現在對 `cloudflare/` 的模型送 `max_tokens` 4096，第二輪才是上表的結果。review 讓它排第一，是因為初審會送專案資料，而 Cloudflare 的資料使用頁寫明一般推論不保留內容、不拿來訓練；其他三類多半是公開資料，排第二，把每天的額度留給初審。

2026-12-05 量 Groq（免費方案）：

| 模型 | README 12 題 | 埋好的 bug | 結果 |
|---|---|---|---|
| groq/openai/gpt-oss-120b | 只答到 1 題（3 題被拒） | 5，沒有多報 | 排在 review 第二；一題 1～2 秒 |
| groq/qwen/qwen3.8-27b | 0（全部被拒） | 5，沒有多報 | 不排，Groq 留一個就夠 |
| groq/openai/gpt-oss-20b | 只答到 1 題 | 0（空白） | 不排 |

免費方案每分鐘的 token 有上限，單次請求超過就直接回 429，README 這種長輸入一律被拒，所以 Groq 只排進輸入短的初審。被拒時 `agf ask` 會換下一個模型。2026-12-06 起，gpt-oss-120b 的上限（每分鐘 8,000，閘道紀錄裡看到的）記在 models.json 的 `limit`，估計超過的輸入直接跳過、不送；改動太大時用 `agf ask --split` 分段。另外兩個 Groq 模型的上限沒看過確切數字，沒有記。Groq 的資料條款：不拿輸入輸出訓練；預設不保留推論資料，但排查問題或調查濫用時，最多可記錄 30 天，可以在 Data Controls 關掉；Zero Data Retention 要自己開。

2026-11-29 那次用的是 `~/.cache` 裡的同一套題目。claude-mem 的 README 用的是比這裡固定的 commit 早一點的版本（差 217 bytes），題目的答案相同。每個模型只量一次，題目也少，只當方向。

2026-12-12 逐一試過閘道上的每個模型（只送一句「回 OK」）：

- OpenRouter 的 particle-1 與 ernie-5.5-flash-preview 回 404，已經不再免費，從每個順序拿掉。models.json 裡留著它們的量測紀錄，加上 `unavailable` 說明原因。
- Cloudflare 的兩個模型這次回「Authentication error」，沒有量到；認證失敗會馬上結束、跳到下一個模型。
- 其他模型都有回應：兩個 Nemotron、三個 Gemini、三個 Groq。

2026-12-12 加上 NVIDIA NIM（build.nvidia.com 的免費 API）。閘道用 `nvidia_nim/*` 一條規則轉送；NVIDIA 列出 33 個模型，挑大的文字模型量：

| 模型 | README 12 題 | 埋好的 bug | 每題秒數 | 結果 |
|---|---|---|---|---|
| nvidia_nim/nvidia/nemotron-3-ultra-550b-a55b | 11 | 5，沒有多報 | 8～27 | 排進順序 |
| nvidia_nim/minimaxai/minimax-m3.1-flash | 11 | 5，沒有多報 | 6～33 | 排進順序 |
| nvidia_nim/z-ai/glm-5.3-flash | 11 | 5，沒有多報 | 6～59 | 排進順序 |
| nvidia_nim/nvidia/nemotron-3.5-super-vl-120b-a12b | 10 | 5，沒有多報 | 9～36 | 不排：和 OpenRouter 那個是同一個模型 |
| nvidia_nim/stepfun-ai/step-5-preview | 11 | 5，多報第 30 行 | 31～159 | 不排：preview 模型，也最慢 |
| nvidia_nim/mistralai/mistral-large-4-1t-a52b | 2 | 0 | 一直等滿 240 秒 | 不加 |
| nvidia_nim/moonshotai/kimi-k3.1-pro | — | — | 一句 OK 等 90 秒沒回 | 沒量 |

- 資料比照 Gemini 的免費額度：personal 模式可以送專案資料，commercial 模式只送公開資料。試用條款說，送出的內容會去識別後用來改進 NVIDIA 的模型，不准送個人或機密資料；私人檔案（金鑰、`.env`、e-mail 等）本來就一律不送。
- 一開始標成只收公開資料，但每次呼叫都帶指示文字，指示文字算專案資料，所以實際上一次都用不到，才改成比照 Gemini。
- 排在 Cloudflare、Groq 之後、OpenRouter 之前。OpenRouter 的免費模型每天有次數上限，這天兩個 Nemotron 也各等滿 300 秒沒回完。

2026-12-13 量 Codex CLI 0.177.4（用 ChatGPT 帳號登入）：

| 模型 | README 12 題 | 埋好的 bug | 結果 |
|---|---|---|---|
| gpt-6-luna（`--backend codex`） | 11 | 5，多報第 30 行 | 兩個門檻都過，但不排進自動順序，額度留給正式審查；經 `agf ask` 也只能收公開資料 |
