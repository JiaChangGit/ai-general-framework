# X：Phase 0 資安基線（2026-11-28）

**狀態：完成。** 用五個掃描器唯讀掃框架 repo 自己（main `f054206` 的內容與 git 歷史），沒有改任何檔。

## 怎麼跑的

- 都在 Docker 裡跑，映像檔用 digest 固定，主機上沒有安裝任何東西。
- 掃的是 `git archive` 匯出的內容，不含本機的材料，例如 S23 的 kernel 原始碼。Gitleaks 要看 git 歷史，所以另外唯讀掛載整個 repo，並開啟遮蔽，找到的祕密不會出現在輸出裡。
- Semgrep 與 Trivy 會上網下載規則與漏洞資料庫，不會送出程式碼。Semgrep 另外關掉了使用統計。

| 工具 | 版本 | 授權 | 映像檔 digest（前 12 碼） | 掃什麼 |
|---|---|---|---|---|
| Semgrep | 1.186.0（最新 1.187.0） | LGPL-2.1 | `6e1b04340e60` | 規則 `p/python`、`p/secrets` |
| OSV-Scanner | 2.7.1 | Apache-2.0 | `a70ffffc2bfd` | 相依套件的已知漏洞 |
| Trivy | 0.76.2 | Apache-2.0 | `8f6bb947dbc5` | 漏洞、祕密、設定錯誤 |
| Zizmor | 1.33.1 | MIT | `ecd3ffe6158d` | GitHub Actions（離線模式） |
| Gitleaks | 8.30.1 | MIT | `c00b6bd0aeb3` | git 歷史裡的祕密 |

授權、維護狀態與最新版本，是 2026-11-28 用 `gh api` 查的。五個都還在維護，最近一次推送都在 11-25 到 11-27 之間。

## 結果

| 工具 | 判定 | 內容 |
|---|---|---|
| Gitleaks | **PASS** | 142 個 commit，沒有找到祕密 |
| OSV-Scanner | 不適用 | 框架只用標準函式庫，沒有相依套件的清單可以掃 |
| Semgrep | **WARN（低）** | 1 項：`studies/raft-kv-2026-11/analysis/experiments/run_session.py:41`，`subprocess.run` 收到來自環境的參數。它傳的是參數清單、沒有經過 shell，不會被注入命令，而且只是研究用的腳本，不會安裝到專案。另有 1 個工具本身的錯誤，見下面 |
| Trivy | **WARN（低）** | 研究試跑用的 8 個 Dockerfile（`studies/ecosystem-2026-11/trials/`）用 root 執行（標為 HIGH），也都沒有 HEALTHCHECK。會給專案用的 `templates/Dockerfile` 沒有 root 的問題，只有沒 HEALTHCHECK（LOW）；`templates/k8s-job.yml` 用預設 namespace（LOW） |
| Zizmor | **WARN（低）** | `skill-triggers.yml` 用 `npm install -g` 臨時安裝 Claude Code（版本有固定）。這個 workflow 只在手動觸發時跑，從沒在 GitHub 上跑過 |

**沒有 FAIL。** 會安裝到專案的部分（`templates/`、`skills/`、`agf/`）沒有中高風險的發現。

## 掃描器本身的限制（這一輪實際遇到的）

- **Semgrep 讀不了一個合法的 YAML**：`skills/review-sql/agents/openai.yaml` 第 2 行是一般的中文字串，Semgrep 回報「did not find expected hexdecimal number」。
  - 檔案裡沒有反斜線、沒有控制字元，是合法的 UTF-8。
  - 在用完就丟的容器裡用 PyYAML 6.0.2 解析得了。
  - 所以這是 Semgrep 解析器的問題。它讓這個檔沒被掃到，用它當關卡時要知道會漏。
- **OSV-Scanner 在沒有相依套件的 repo 上什麼都不做**。對框架本身沒有用；裝到有 `requirements.txt`、`package-lock.json` 的專案上才有用。
- **Trivy 的 HIGH 不等於高風險**：研究用、不會發給別人的映像檔用 root，影響小。關卡要分開「會安裝到專案的」和「只在本機研究用的」。
- **Gitleaks 只看到 git 裡的東西**：沒進 git 的本機檔不在範圍內。

## 給 Phase 1 的建議（推論，還沒驗證）

- 適合當預設關卡的：
  - **Gitleaks**：快、離線、誤報少；
  - **Zizmor**：只看 workflow；
  - **Trivy 的設定與祕密掃描**：只掃會安裝到專案的檔。
- **Semgrep** 規則多，但會漏掉它解析不了的檔，也要上網下載規則；適合放在「完整檢查」，不當每次都跑的關卡。
- **OSV-Scanner** 留給有相依套件的專案。
- **SkillSpector**（Apache-2.0，2.13.7）與 **Cisco skill-scanner**（授權欄位是 NOASSERTION，要看 LICENSE 原文），這一輪只查了 repo 的狀態，還沒讀原始碼或試跑，留到研究那一步。
- Cloudflare 的 security-audit-skill 是 MIT，沒有正式 release，最後推送是 2026-09-14。
