"""S24, part one: convert the specifications with each tool, offline in its container; record time, memory and empty pages.

    python3 -B tools.py WORK_DIR {pymupdf4llm,docling,scan} [...]

WORK_DIR/src holds the PDFs. Outputs go to WORK_DIR/tools/ and stay local (the documents may not be redistributed).
"""
import json
from pathlib import Path
import subprocess
import sys
import time

SCAN_PAGES = {"base-2.4.pdf": [248, 372, 375, 411], "nvm-1.3.pdf": [88, 98]}  # pages the questions ask about


def contained(work: Path, image: str, command: str, root: bool = False) -> dict:
    out = work / "tools"
    out.mkdir(exist_ok=True)
    started = time.monotonic()
    identity = [] if root else ["--user", "1000:1000", "-e", "HOME=/tmp"]
    done = subprocess.run(["docker", "run", "--rm", "--network", "none", "--memory", "6g", *identity, "-v", f"{work / 'src'}:/in:ro", "-v", f"{out}:/out",
                           image, "sh", "-c", f"{command}; code=$?; cat /sys/fs/cgroup/memory.peak > /out/.peak; chown -R 1000:1000 /out 2>/dev/null; exit $code"],
                          capture_output=True, text=True, timeout=7200)
    peak = (out / ".peak").read_text().strip()
    return {"exit": done.returncode, "seconds": round(time.monotonic() - started, 1), "peak_mb": round(int(peak) / 2**20) if peak.isdigit() else None,
            "stderr": done.stderr.strip()[-300:] if done.returncode else ""}


def main() -> None:
    work = Path(sys.argv[1]).resolve()
    for tool in sys.argv[2:]:
        for name, pages in SCAN_PAGES.items():
            stem = name[:-4]
            if tool == "pymupdf4llm":
                code = ("import json,sys,pymupdf4llm; chunks=pymupdf4llm.to_markdown(sys.argv[1],page_chunks=True); "
                        "json.dump([c['text'] for c in chunks],open(sys.argv[2],'w'),ensure_ascii=False)")
                result = contained(work, "agf-docparse-light:s24", f'python -c "{code}" /in/{name} /out/{stem}.pymupdf4llm.json')
                if result["exit"] == 0:
                    texts = json.loads((work / "tools" / f"{stem}.pymupdf4llm.json").read_text(encoding="utf-8"))
                    result.update(pages=len(texts), nearly_empty=[index + 1 for index, text in enumerate(texts) if len(text.split()) < 20])
            elif tool == "docling":
                if stem != "nvm-1.3":  # 870 pages would take hours on this CPU
                    continue
                result = contained(work, "agf-docparse-docling:s24", f"HF_HUB_OFFLINE=1 docling /in/{name} --to md --to json --no-ocr "
                                   "--artifacts-path /root/.cache/docling/models --output /out", root=True)
            else:
                images = work / "tools" / "scan"
                images.mkdir(parents=True, exist_ok=True)
                for page in pages:
                    subprocess.run(["pdftoppm", "-gray", "-r", "150", "-f", str(page), "-l", str(page), "-singlefile", "-png",
                                    str(work / "src" / name), str(images / f"{stem}-{page:04d}")], check=True)
                result = contained(work, "agf-docparse-ocrmypdf:s24", f"for f in /out/scan/{stem}-????.png; do "
                                   "ocrmypdf -q -l eng --image-dpi 150 \"$f\" \"${f%.png}.pdf\" && pdftotext -layout \"${f%.png}.pdf\" \"${f%.png}.txt\" || exit 1; done")
            record = {"tool": tool, "input": name, **result}
            print(json.dumps(record, ensure_ascii=False), flush=True)
            with (work / "tools" / "results.jsonl").open("a", encoding="utf-8") as stream:
                stream.write(json.dumps(record, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
