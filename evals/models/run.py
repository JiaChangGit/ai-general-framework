#!/usr/bin/env python3
"""Measure a model on the known-answer tasks before it goes into adapters/models.json.

    python3 -B evals/models/run.py --model openrouter/particle-ai/particle-1:free
    python3 -B evals/models/run.py --model claude-haiku-5-5 --backend claude --only planted_bugs

READMEs are fetched once with `gh api` at the pinned commits (public data) into a
cache folder. The model is called through the same backends as agf ask, so a gateway
model needs the local LiteLLM container and its key file. Prints one JSON line per
item and a summary line; --out writes all of it to a file.
"""

from __future__ import annotations

import argparse
import base64
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from agf import ask  # noqa: E402


def norm(text: str | None) -> str:
    return re.sub(r"[\s*`_\"'“”]+", " ", text or "").strip().lower()


def readme(repo: str, commit: str, cache: Path) -> str:
    path = cache / f"{repo.replace('/', '_')}-{commit[:12]}.md"
    if not path.is_file():
        raw = subprocess.run(["gh", "api", f"repos/{repo}/readme?ref={commit}", "--jq", ".content"], capture_output=True, text=True,
                             timeout=60, check=True).stdout
        path.write_text(base64.b64decode(raw).decode("utf-8", "replace"), encoding="utf-8")
    return path.read_text(encoding="utf-8")


def call(model: str, backend: str, prompt: str, timeout: int) -> dict:
    started = time.time()
    if backend == "claude":
        result = ask.call_claude_capped(model, prompt, timeout, float((ask.load_models().get("fallback") or {}).get("daily_usd", 1.0)))
    elif backend == "codex":
        result = ask.call_codex(prompt, timeout, None if model == "codex" else model)  # "codex": the account's default model
    else:
        result = ask.call_gateway(model, prompt, ask.load_models()["gateway"], timeout)
    result["seconds"] = round(time.time() - started, 1)
    return result


def readme_quotes(model: str, backend: str, tasks: dict, cache: Path, timeout: int) -> tuple[list, int, int]:
    rows, score = [], 0
    for item in tasks["items"]:
        text = readme(item["repo"], item["commit"], cache)[:60000]
        answer = call(model, backend, tasks["prompt"].replace("{readme}", text), timeout)
        row = {"task": "readme_quotes", "repo": item["repo"], "ok": answer.get("ok"), "seconds": answer["seconds"], "error": answer.get("error")}
        match = re.search(r"\{.*\}", answer.get("text") or "", re.S)
        try:
            data = json.loads(match.group(0)) if match else None
        except ValueError:
            data = None
        if isinstance(data, dict):
            off = data.get("how_to_turn_off")
            row.update(telemetry=data.get("telemetry_on_by_default") is item["telemetry_on"],
                       quote_verbatim=bool(data.get("telemetry_quote")) and norm(data["telemetry_quote"])[:120] in norm(text),
                       turn_off=(item["turn_off"] is None and not off) or (item["turn_off"] is not None and item["turn_off"].lower() in norm(str(off))))
        else:
            row.update(telemetry=False, quote_verbatim=False, turn_off=False)
        score += row["telemetry"] + row["quote_verbatim"] + row["turn_off"]
        rows.append(row)
    return rows, score, 3 * len(tasks["items"])


def planted_bugs(model: str, backend: str, tasks: dict, timeout: int) -> tuple[list, int, int]:
    code = (HERE / tasks["file"]).read_text(encoding="utf-8")
    numbered = "\n".join(f"{n:3d}  {line}" for n, line in enumerate(code.splitlines(), 1))
    answer = call(model, backend, tasks["prompt"].replace("{code}", numbered), timeout)
    match = re.search(r"\[.*\]", answer.get("text") or "", re.S)
    try:
        items = json.loads(match.group(0)) if match else []
    except ValueError:
        items = []
    lines = [item.get("line") for item in items if isinstance(item, dict) and isinstance(item.get("line"), int)]
    near = lambda line, where: any(abs(line - w) <= tasks["tolerance_lines"] for w in where)
    found = [bug for bug, where in tasks["bugs"].items() if any(near(line, where) for line in lines)]
    extra = [line for line in lines if not any(near(line, where) for where in tasks["bugs"].values())]
    row = {"task": "planted_bugs", "found": found, "extra_lines": extra, "debatable": [line for line in extra if str(line) in tasks["debatable"]],
           "ok": answer.get("ok"), "seconds": answer["seconds"], "error": answer.get("error")}
    return [row], len(found), len(tasks["bugs"])


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--model", required=True)
    parser.add_argument("--backend", choices=("gateway", "claude", "codex"), help="Default: from models.json, else gateway")
    parser.add_argument("--only", choices=("readme_quotes", "planted_bugs"))
    parser.add_argument("--timeout", type=int, default=240)
    parser.add_argument("--out")
    args = parser.parse_args()
    tasks = json.loads((HERE / "tasks.json").read_text(encoding="utf-8"))
    listed = ask.load_models()["models"].get(args.model, {})
    backend = args.backend or listed.get("backend") or "gateway"
    if backend == "gateway" and args.model.startswith("openrouter/") and not args.model.endswith(":free"):
        raise SystemExit("only :free OpenRouter models are measured; credit is never spent")
    cache = Path(tempfile.mkdtemp(prefix="agf-model-evals-"))  # private to this run; READMEs are fetched again
    rows, summary = [], {"model": args.model, "backend": backend, "date": time.strftime("%Y-%m-%d")}
    if args.only in (None, "readme_quotes"):
        found, score, total = readme_quotes(args.model, backend, tasks["readme_quotes"], cache, args.timeout)
        rows += found
        summary["readme_quotes"] = f"{score}/{total}"
    if args.only in (None, "planted_bugs"):
        found, score, total = planted_bugs(args.model, backend, tasks["planted_bugs"], args.timeout)
        rows += found
        summary["planted_bugs"] = f"{score}/{total}"
    for row in rows:
        print(json.dumps(row, ensure_ascii=False))
    print(json.dumps({"summary": summary}, ensure_ascii=False))
    if args.out:
        Path(args.out).write_text(json.dumps({"summary": summary, "rows": rows}, ensure_ascii=False, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
