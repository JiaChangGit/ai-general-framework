# CI/CD、資安與授權工具

CI/CD、秘密掃描、相依漏洞、SBOM、GitHub Actions 的安全檢查、授權掃描，以及掃描 MCP 與 skill 的工具。先看[審查清單](../security.md)的近期事件：2026 年 Trivy 的 GitHub Action 與 LiteLLM 都被植入竊密程式，掃描工具本身也要固定版本。框架的 CI 已用 commit SHA 引用 Action。

對個人框架最划算的是 zizmor（掃 GitHub workflow 的安全問題）、actionlint、gitleaks 與 osv-scanner；授權掃描（ScanCode、REUSE）等要引入外部程式碼時再用。

<!-- ecosystem:table security-devops -->
| 名稱 | 類型 | Tier | 授權 | 最後更新 | 證據 | 說明 |
|---|---|---|---|---|---|---|
| [CC Safety Net](https://github.com/kenryu42/cc-safety-net) | CLI | 1 | 可使用（MIT） | 2026-12-03 | 讀原始碼 | PreToolUse／BeforeTool hook：解析指令實際會做什麼（含 bash -c、python -c 內嵌），擋 git reset --hard、force push、危險 rm -rf、curl\|bash，以及讀 SSH key、.env、~/.aws 與各 CLI 憑證。支援 Claude Code、Codex、Gemini CLI、OpenCode、Cursor、Copilot CLI 等 16 個宿主；Standard／Strict／Paranoid 三種預設，規則可用 rulebook 與 .cc-safety-net/ 進 git 共享，可由 Node library 呼叫 checkCommand，有 GUI 調政策。 |
| [Codex CLI](https://github.com/openai/codex) | CLI | 1 | 可使用（Apache-2.0） | 2026-12-04 | 讀原始碼 | OpenAI 的 coding agent CLI（Rust）。原生有 PreToolUse／PermissionRequest／PostToolUse 等 command hook（stdin JSON，exit 2 或 permissionDecision allow/deny/ask 擋下，可改寫 updatedInput），Starlark execpolicy（prefix_rule，decision allow／prompt／forbidden，附 match／not_match 範例當測試），sandbox 模式 read-only／workspace-write／danger-full-access，approval policy untrusted／on-request／on-failure／never／granular，管理員可用 allow_managed_hooks_only 只留受管 hook。 |
| [Gemini CLI](https://github.com/google-gemini/gemini-cli) | CLI | 1 | 可使用（Apache-2.0） | 2026-12-04 | 讀原始碼 | Google 的 coding agent CLI。原生 hook：BeforeTool（可擋或改寫 tool_input）、BeforeModel、AfterTool 等，只支援 type command，stdin JSON、exit 2 擋下、stdout 必須是純 JSON；policy engine 用 ~/.gemini/policies/*.toml（toolName、commandPrefix、decision、priority）；approval mode default／auto_edit／yolo／plan；sandbox 可用 docker／podman／macOS seatbelt。 |
| [pre-commit](https://github.com/pre-commit/pre-commit) | CLI | 1 | 可使用（MIT） | 2026-11-09 | 讀原始碼 | 管理 git hook 的框架，用 .pre-commit-config.yaml 指定各 repo 的 hook 與版本。 |
| [zizmor](https://github.com/zizmorcore/zizmor) | CLI | 1 | 可使用（MIT） | 2026-11-26 | 讀文件 | GitHub Actions、Dependabot 與 pre-commit 設定的安全靜態分析：模板注入、憑證殘留、過寬權限、冒名 commit 與可混淆的 git 參照。 |
| [actionlint](https://github.com/rhysd/actionlint) | CLI | 2 | 可使用（MIT） | 2026-07-16 | 只有搜尋摘要 | workflow 語法與型別 linter；本次確認 4459 星、MIT、最新版 v1.7.12，最後 push 2026-07-16（近五個月）。 |
| [AI-Infra-Guard（Tencent）](https://github.com/Tencent/AI-Infra-Guard) | 應用 | 2 | 可使用（Apache-2.0） | — | 讀文件 | 騰訊朱雀實驗室開源的全端 AI red teaming 平台（A.I.G / AI-Infra-Guard），涵蓋 OpenClaw 安全檢查、Agent scan、Skill/MCP scan、AI Infra 弱點掃描與 LLM jailbreak 評估等功能。 |
| [Anthropic Sandbox Runtime (srt)](https://github.com/anthropics/sandbox-runtime) | CLI | 2 | 可使用（Apache-2.0） | 2026-12-02 | 實際執行 | 用 OS 原生機制（Linux bubblewrap、macOS sandbox-exec）加本機 proxy 做網路 allowlist，限制任意行程可讀寫的路徑與可連的網域；可當 CLI（`srt <cmd>`）或 library，Claude Code 的沙箱即由它而來。設定在 ~/.srt-settings.json（denyRead／allowRead／allowWrite／denyWrite、網域 allow／deny）。Beta research preview。 |
| [bumblebee（Perplexity）](https://github.com/perplexityai/bumblebee) | CLI | 2 | 可使用（Apache-2.0） | 2026-12-22 | 讀文件 | 只讀地列出一台 macOS 或 Linux 電腦上有哪些套件、編輯器外掛和 MCP 設定，可以對照一份有問題的套件清單。 |
| [GitHub Actions](https://docs.github.com/en/actions) | 服務 | 2 | 可使用 | — | 只有搜尋摘要 | GitHub 的 CI／CD 服務，以 YAML workflow 與可重用 Action 組成。 |
| [Gitleaks](https://github.com/gitleaks/gitleaks) | CLI | 2 | 可使用（MIT） | 2026-11-25 | 只有搜尋摘要 | 掃描 git 歷史與檔案中的祕密（API key、token），可當 pre-commit hook。 |
| [Lefthook](https://github.com/evilmartians/lefthook) | CLI | 2 | 可使用（MIT） | 2026-12-04 | 讀原始碼 | Go 單一執行檔的 git hook 管理器：lefthook.yml 宣告 commands／scripts，可平行、依 glob 與 staged 檔過濾、stage_fixed、本機覆蓋檔、remotes 共享設定。beta 的 `ai:` 區塊在 install 時為 Claude Code、Codex、Cursor、Copilot 產生 hook 設定檔並保留使用者項目。 |
| [OSV-Scanner](https://github.com/google/osv-scanner) | CLI | 2 | 可使用（Apache-2.0） | 2026-11-27 | 實際執行 | 用 OSV.dev 資料庫比對鎖檔與 SBOM 中的相依漏洞。 |
| [OWASP Top 10 for LLM Applications 2026](https://genai.owasp.org/top-10-for-llm-applications-2026/) | 文章 | 2 | 可使用（CC-BY-SA-4.0） | — | 讀文件 | OWASP 社群整理的 LLM 應用十大資安風險 2026 版：LLM01 Prompt Injection、LLM02 Sensitive Information Disclosure、LLM03 Excessive Agency、LLM04 Supply Chain、LLM05 Data and Model Poisoning、LLM06 Unbounded Consumption、LLM07 Misinformation、LLM08 Hidden Context Exposure、LLM09 Vector and Embedding Weaknesses、LLM10 Improper Output Handling。 |
| [pinact](https://github.com/suzuki-shunsuke/pinact) | CLI | 2 | 可使用（MIT） | — | 讀原始碼 | 把 GitHub Actions 與 reusable workflow 釘成 commit SHA、可更新並驗證版本註解；Go 單檔，本機執行，連 GitHub API 解析 tag，無遙測。 |
| [Prompt injection 防護（實務與工具）](https://owasp.org/www-project-top-10-for-large-language-model-applications/) | 文章 | 2 | 可使用 | — | 只有搜尋摘要 | OWASP 的 LLM 應用 Top 10 把 prompt injection 列為首位風險；防護核心是權限最小化、把外部內容當資料、人工確認高風險動作。 |
| [ScanCode Toolkit](https://github.com/aboutcode-org/scancode-toolkit) | CLI | 2 | 可使用（Apache-2.0） | 2026-11-25 | 只有搜尋摘要 | 掃描原始碼找出授權、著作權聲明與相依套件，輸出 JSON／SPDX／CycloneDX；AboutCode 專案（原 nexB）。 |
| [Skill Scanner（Cisco AI Defense）](https://github.com/cisco-ai-defense/skill-scanner) | CLI | 2 | 可使用（Apache-2.0） | — | 讀文件 | 掃描 Agent Skills（遵循 agentskills.io 規格）的安全掃描器：YAML＋YARA-X 規則、AST 與資料流、選用 LLM 判官、CEL 決策層，另可接 VirusTotal 與 Cisco AI Defense 雲端；輸出 summary、json、markdown、table、sarif、html。 |
| [SkillSpector（NVIDIA）](https://github.com/NVIDIA/SkillSpector) | CLI | 2 | 可使用（Apache-2.0） | — | 讀文件 | 安裝前掃描 agent skill 的安全掃描器：71 個 pattern、17 類（prompt injection、資料外洩、供應鏈、MCP tool poisoning 等），靜態分析（regex、Python AST、YARA）加 LLM 語意評估：預設開啟，沒指定 provider 時用 `nv_build`（build.nvidia.com），會把被掃的內容送過去；`--no-llm` 才關掉，輸出 0–100 風險分數與 SAFE／CAUTION／DO NOT INSTALL。 |
| [Snyk Agent Scan（原 mcp-scan）](https://github.com/snyk/agent-scan) | CLI | 2 | 有條件（Apache-2.0） | 2026-11-27 | 讀文件 | 發現本機的 agent 元件（harness、MCP server、skill）並掃描 prompt injection、敏感資料處理與惡意負載。 |
| [Trivy](https://github.com/aquasecurity/trivy) | CLI | 2 | 有條件（Apache-2.0） | 2026-11-27 | 只有搜尋摘要 | 容器映像、檔案系統、IaC 與 SBOM 的漏洞、設定、祕密掃描器。 |
| [act](https://github.com/nektos/act) | CLI | 3 | 可使用（MIT） | 2026-11-27 | 讀原始碼 | 本次深查（commit 9ae6f10002）：MIT；掃描 BLOCK 31（皆上游 CI 與測資）；Docker 執行，映像取自 catthehacker，從 github.com 拉 action；未見遙測；最新版 v0.2.99。 |
| [Biome](https://github.com/biomejs/biome) | CLI | 3 | 可使用（MIT OR Apache-2.0） | 2026-12-23 | 讀文件 | 網頁專案的排版和檢查合成一個工具：JavaScript、TypeScript、JSON、CSS、HTML 等，用 Rust 寫。 |
| [Cisco MCP Scanner](https://github.com/cisco-ai-defense/mcp-scanner) | CLI | 3 | 可使用（Apache-2.0） | 2026-11-25 | 讀文件 | 掃描 MCP server 與工具的 CLI／REST：YARA 規則、LLM 分析、Cisco AI Defense API 三引擎，可離線靜態掃描 JSON。 |
| [Claude-BugHunter（elementalsouls）](https://github.com/elementalsouls/Claude-BugHunter) | skill 集 | 3 | 可使用（MIT） | — | 讀文件 | 這是一個 Claude Code skill 套件，提供 bug hunting 與外部 red-team 的 85 個 skills、16 個 slash commands，以及 681 筆披露報告模式，用於 web app、SaaS 與企業平台的弱點測試。 |
| [commitlint](https://github.com/conventional-changelog/commitlint) | CLI | 3 | 可使用（MIT） | 2026-12-03 | 只有搜尋摘要 | 檢查 commit 訊息是否符合 Conventional Commits 或自訂規則的 Node 工具，常掛在 husky／lefthook／pre-commit 的 commit-msg 階段。 |
| [Dependabot](https://docs.github.com/en/code-security/dependabot) | 服務 | 3 | 可使用 | — | 只有搜尋摘要 | GitHub 內建的相依更新與漏洞警示，設定檔 .github/dependabot.yml。 |
| [From alerts to action: How AI agents are reshaping network operations at Microsoft](https://www.microsoft.com/insidetrack/blog/from-alerts-to-action-how-ai-agents-are-reshaping-network-operations-at-microsoft/) | 文章 | 3 | 可使用 | — | 讀文件 | 微軟 Microsoft Digital 團隊使用 agentic AI 建置一組網路營運代理（Falcon Agent、Smart Bonding Agent、Network Outage Insights Agent），處理內部網路故障的診斷、跨系統交接與停機通報。文章指出 Falcon 已能處理約 60% 的事件量，並提出從重複性工作開始、保留人工審核與分離資訊／執行權限等實務建議。 |
| [GitLab CI／CD](https://docs.gitlab.com/ee/ci/) | 服務 | 3 | 有條件（MIT（GitLab CE）；ee/ 目錄另有授權） | — | 只有搜尋摘要 | GitLab 內建的 .gitlab-ci.yml 管線，可自架 runner。 |
| [licensee（GitHub 的授權偵測 gem）](https://github.com/licensee/licensee) | CLI | 3 | 可使用（MIT） | 2026-11-23 | 只有搜尋摘要 | Ruby 函式庫：比對 LICENSE 檔案與已知授權範本，GitHub 授權欄位背後的偵測引擎。 |
| [OpenCodeReview（阿里巴巴）](https://github.com/alibaba/open-code-review) | CLI | 3 | 可使用（Apache-2.0） | 2026-12-27 | 實際執行 | 先用固定的程式挑出要看的檔案和規則，再讓語言模型審查，最後把意見放到正確的行號。 |
| [opensre（Tracer-Cloud）](https://github.com/Tracer-Cloud/opensre) | CLI | 3 | 可使用（Apache-2.0） | — | 讀文件 | OpenSRE 是一個開源的 CI/CD reliability agent（CLI），會讀取失敗的 CI run、追蹤原因，並推送修正供審查，可自架並使用自有模型。 |
| [OSS Review Toolkit（ORT）](https://github.com/oss-review-toolkit/ort) | CLI | 3 | 可使用（Apache-2.0） | 2026-11-28 | 只有搜尋摘要 | Kotlin／JVM 的供應鏈合規流水線：分析相依（analyzer）→ 掃描授權（scanner，可接 ScanCode）→ 評估規則（evaluator）→ 報告（reporter）。 |
| [OWASP Dependency-Check](https://github.com/dependency-check/DependencyCheck) | CLI | 3 | 可使用（Apache-2.0） | 2026-11-28 | 只有搜尋摘要 | 以 CPE 比對相依與 NVD 漏洞，Java 生態成熟。 |
| [Renovate](https://github.com/renovatebot/renovate) | 服務 | 3 | 有條件（AGPL-3.0） | 2026-11-28 | 只有搜尋摘要 | 自動開 PR 更新相依與 GitHub Actions 的 SHA；可自架或用 Mend 託管 app。 |
| [REUSE（fsfe/reuse-tool）](https://github.com/fsfe/reuse-tool) | CLI | 3 | 有條件（GPL-3.0-or-later） | 2026-11-28 | 只有搜尋摘要 | FSFE 的 REUSE 規範工具：檢查每個檔案都有 SPDX-License-Identifier 與著作權標頭，lint 並產生 SPDX 物料清單。 |
| [Semgrep（CE）](https://github.com/semgrep/semgrep) | CLI | 3 | 有條件（LGPL-2.1） | 2026-11-27 | 只有搜尋摘要 | 以語法樹模式比對的靜態分析，規則用 YAML 寫，支援多語言。 |
| [strix（usestrix）](https://github.com/usestrix/strix) | CLI | 3 | 可使用（Apache-2.0） | — | 讀文件 | Strix 是開源的 AI penetration testing 工具，由多個自主 AI agent 進行 reconnaissance、exploitation 與 validation，找出並驗證應用程式的 vulnerabilities，並可產生 auto-fix 與報告。 |
| [Syft 與 Grype（Anchore）](https://github.com/anchore/syft) | CLI | 3 | 可使用（Apache-2.0） | 2026-11-27 | 只有搜尋摘要 | Syft 產生 SBOM（SPDX、CycloneDX）；Grype 用 SBOM 或映像找漏洞。 |
| [〈你知道嗎：vibe coding 做的 app，資安要從哪裡顧起？〉（人蔘 Try Catch ep091）](https://ginseng.dnplus.dev/blog/ep091) | 文章 | 3 | 可使用 | — | 讀文件 | 用永豐銀行、91APP、幣安三起 2026 事件講資安三段（事前、事中、事後）與三個 A（認證、授權、稽核）；示範每講一個名詞就跑一次 pstack 的 teach，讓 AI 用自己的專案（PA Cafe）舉例。 |
| [Decepticon](https://github.com/BitterSecurity/Decepticon) | 應用 | 4 | 不建議（Apache-2.0） | 2026-12-23 | 讀文件 | 自動做滲透測試（攻擊演練）的 agent 系統。 |
| [destructive_command_guard (dcg)](https://github.com/Dicklesworthstone/destructive_command_guard) | CLI | 4 | 不建議（NOASSERTION） | 2026-12-03 | 讀文件 | Rust 寫的危險指令 hook，擋 git reset --hard、rm -rf 等；以 gh api 讀 LICENSE：MIT 文字加一段 OpenAI／Anthropic rider，對 OpenAI、Anthropic 及其關係人與代表者不授與任何權利，連「執行、測試、納入評測流程」都算 use。 |
| [FOSSology](https://github.com/fossology/fossology) | 服務 | 4 | 可使用（GPL-2.0） | 2026-11-27 | 只有搜尋摘要 | 授權合規 Web 服務：上傳原始碼、掃描授權與著作權、人工確認、產生報告（SPDX、ReadMe_OSS）。 |
| [Harden-Runner](https://github.com/step-security/harden-runner) | 服務 | 4 | 有條件（Apache-2.0） | — | 只有搜尋摘要 | 在 GitHub Actions runner 上監看並限制對外網路的 Action；Apache-2.0，1314 星，最新 v2.24.0。只查 gh api；完整功能依賴 StepSecurity 雲端，會外送 runner 活動，AGF 需先確認資料條款。 |
<!-- /ecosystem -->
