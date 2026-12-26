# agf safe

[Back to the 8 commands](../cli.md) · Chinese original: [safe.md](../../cli/safe.md)

Push, delete, Git commands that discard work: back up first, then do it.

```console
python scripts/agf.py safe scan --root ../some-checkout --third-party
```

<!-- agf commands: start (written by `python -m agf.commands`; do not edit) -->

## Commands and options

### `agf safe push`

Scan for secrets, back up the remote, then push, open a PR or release

`agf safe push -- COMMAND`

| Option | What it does |
|---|---|
| `--repo REPO` | The Git project (default: this folder) |
| `--apply` | Do it; without this it only shows what would happen |
| `-- COMMAND` | After --: git push, gh pr create, gh pr merge or gh release create |

### `agf safe git`

Back up, then run a Git command that discards work

`agf safe git -- COMMAND`

| Option | What it does |
|---|---|
| `--repo REPO` | The Git project (default: this folder) |
| `--apply` | Do it; without this it only shows what would happen |
| `-- COMMAND` | After --: the Git command that discards work |

### `agf safe delete`

Back up, then delete files of a project

`agf safe delete PATHS ...`

| Option | What it does |
|---|---|
| `PATHS` | What to delete |
| `--apply` | Do it; without this it only shows what would happen |

### `agf safe backups`

List the backups

`agf safe backups`

### `agf safe restore`

Put a backup back

`agf safe restore BACKUP`

| Option | What it does |
|---|---|
| `BACKUP` | The backup, as agf safe backups shows it |
| `--apply` | Do it; without this it only shows what would happen |

### `agf safe prune`

Remove backups that are too old

`agf safe prune`

| Option | What it does |
|---|---|
| `--apply` | Do it; without this it only shows what would happen |

### `agf safe scan`

Check a folder with scanners of fixed versions

`agf safe scan`

| Option | What it does |
|---|---|
| `--root ROOT` | The folder to scan |
| `--tool {gitleaks,trivy,semgrep,zizmor}` | Repeatable; defaults to all that apply |
| `--third-party` | Treat a scanner that did not run as BLOCK |
| `--history` | Gitleaks reads the Git history instead of the files |
| `--pull` | Fetch a missing pinned image (network) |

<!-- agf commands: end -->

## Details and known pitfalls

### Scans and third-party modules

Which level of checking applies when, and how grants are judged, is in the [security process](../../details/security-process.md) (Chinese); this section covers the commands only.

`agf safe scan` runs the scanners listed in `adapters/scanners.json` in Docker: Gitleaks (secrets; `--history` reads the Git history instead), Trivy (secrets, misconfiguration and known vulnerabilities in dependencies; HIGH and above are WARNINGs), Semgrep (code patterns; it lists files it could not parse and so did not scan), Zizmor (GitHub Actions). Images are pinned by digest; when missing locally they do not run, and only `--pull` downloads them. Trivy and Semgrep go online for rules but never send the scanned files; Gitleaks and Zizmor run offline. Results are PASS, INFO (a note only), WARNING (an acceptable risk that must be recorded) or BLOCK (a serious risk, not installable); BLOCK exits 1, and an uncertain serious risk is never PASS. When a scanner did not run, it is a BLOCK with `--third-party` and a WARNING otherwise (the framework's own content). Every result carries `where` (`ci`, `tests-examples-docs`, `shipped`), and `groups` counts by location; with `--third-party`, a BLOCK outside shipped code becomes a WARNING, with the original level kept in `original_level`. `agf install module vet` decides whether a file is shipped code by whether the install would copy it. CI's `security` job runs Gitleaks and Zizmor with this command.
