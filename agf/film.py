"""Plan a film with its owner and check the finished file. Drawing, voices and cutting are the work of other programs.

`film start` writes film.json, one page of decisions, and lists what the owner still has to say.
`film check` compares the finished film with that page: length, size, sound, captions, facts, licences, private data."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

from .common import AgfError, json_text, read_json, within, write_text

PLAN = "film.json"
# What to ask, in this order, and why it is asked before any work. Only these are for the owner; the rest is craft.
QUESTIONS = {
    "why": "看完之後，觀眾會知道什麼，或有什麼感覺？（決定要講哪些、不講哪些）",
    "viewer": "給誰看？他已經知道什麼？（決定名詞要解釋到哪裡）",
    "place": "會放在哪裡？公開還是自己看？（決定橫的直的，和素材的授權要多嚴）",
    "seconds": "多長？寫成 [最短秒數, 最長秒數]",
    "size": "畫面大小？橫的 [1920, 1080]，直的 [1080, 1920]",
    "look": "要什麼樣子？最好附一支喜歡的影片，說喜歡它的哪一點",
    "voice": "誰在講話？真人、電腦的聲音，還是只有字幕？",
    "captions": "字幕用什麼語言？第一個是畫面上的，其他的另外附檔，例如 [\"zh-Hant\", \"en\"]",
    "not_in_it": "這支影片不做什麼？至少寫一項（以後有人想加東西，先看這一項）",
}
LISTS = {
    "beats": "一段一段發生什麼：{\"seconds\": [起, 訖], \"happens\": 誰做了什麼, \"so\": 因此有什麼不一樣（人物的處境，或觀眾多知道的事）, \"moves\": 畫面裡什麼東西自己在動}。so 寫不出來，那一段就沒有內容",
    "facts": "影片說到的數字、年代、原因：{\"say\": 影片裡的說法, \"source\": 網址或檔案, \"quote\": 出處裡的原句（一字不差，`film check --open-sources` 會打開來找）, \"kind\": \"source\"｜\"computed\"｜\"invented\"（只給編的故事用；查不到的說法不算，拿掉它）}",
    "people": "出現的真人：{\"name\": 名字, \"living\": true 或 false, \"shown\": \"photo\"｜\"drawing\"｜\"name only\", \"permission\": 誰同意的}",
    "materials": "每一個圖、影片、音樂、聲音、字型：{\"file\": 檔名, \"by\": 誰做的, \"licence\": 授權, \"source\": 網址；自己做的寫 own，電腦做的寫 generated 和工具名稱}。過了保護期的老歌再加 \"words\"、\"tune\"、\"recording\"：寫詞、作曲、錄音各是誰、哪一年，為什麼可以用",
    "outputs": "成品：{\"film\": 檔名, \"captions\": [字幕檔], \"credits\": 出處說明檔}",
}
FREE = re.compile(r"^(cc0|public domain|公有領域|公共領域|公共財|pd\b|cc[ -]by[ -]?\d|cc[ -]by$|mit\b|apache|bsd|isc\b|(sil )?ofl|sil open|own$|generated)", re.I)
# "Public domain" on a song may be true of its tune and not of its words or its recording.
EXPIRED = re.compile(r"^(public domain|公有領域|公共領域|公共財|pd\b)", re.I)
SOUND = {".mp3", ".wav", ".m4a", ".ogg", ".oga", ".opus", ".flac", ".aac"}
SAME = re.compile(r"\b(sa|share ?alike|gpl|lgpl|agpl)", re.I)
CLOSED = re.compile(r"\b(nc|nd|non-?commercial|no-?deriv\w*|all rights reserved)\b", re.I)
# Reading speed and line length follow Netflix's timed text guides: 9 characters a second and 16 a line for Chinese, 20 and 42 for English.
LIMITS = {"zh": (9, 16), "en": (20, 42)}
PRIVATE = re.compile(r"/home/|/Users/|[A-Z]:\\Users\\|[\w.+-]+@[\w-]+\.\w+")
# A camera that moves over a still picture is not something that happens in it.
CAMERA = re.compile(r"鏡頭|畫面|慢慢|推近|推進|拉近|拉遠|平移|縮放|放大|縮小|淡入|淡出|搖晃|晃動|zoom|pan|fade|camera|slow|[\s、，,。.和與的]", re.I)
WATCH = "blackdetect=d=0.4:pix_th=0.06,freezedetect=n=0.0005:d=3"
LISTEN = "silencedetect=n=-50dB:d=2.5,ebur128=peak=true"


def _finding(level: str, rule: str, message: str, path: str | None = None) -> dict:
    return {"level": level, "rule": rule, "message": message, "path": path}


def _open(plan: dict) -> list[dict]:
    def empty(value) -> bool:
        return value in (None, "", [], {}) or (isinstance(value, list) and all(empty(item) for item in value))
    return [{"field": name, "ask": text} for name, text in QUESTIONS.items() if empty(plan.get(name))]


def start(args) -> dict:
    target = Path(args.folder) / PLAN
    if target.exists():
        plan = _plan(Path(args.folder))
    else:
        plan = {"title": args.title or "", **{name: [] if name in ("seconds", "size", "captions", "not_in_it") else "" for name in QUESTIONS}, **{name: [] for name in LISTS}}
        write_text(target, json_text(plan))
    waiting = _open(plan)
    return {"status": "OPEN" if waiting else "READY", "summary": f"還有 {len(waiting)} 題要問使用者。" if waiting else "計畫都填好了，可以開始找資料和畫分鏡。",
            "still_open": waiting, "fill_in_while_working": LISTS, "paths": {"plan": str(target)},
            "next_steps": ["一次把還沒回答的題目問完，每題附你的建議和它會影響什麼；答案寫進 film.json" if waiting else "先查事實寫進 facts，再把故事寫進 beats，然後才畫分鏡；每用一個素材就記一筆 materials"]}


def _plan(folder: Path) -> dict:
    plan = read_json(folder / PLAN)
    if not isinstance(plan, dict):
        raise AgfError(f"{folder / PLAN} must hold one JSON object")
    for name in LISTS:
        rows = plan.get(name, [])
        if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
            raise AgfError(f'{folder / PLAN}: "{name}" must be a list of objects. {LISTS[name]}')
    for name in ("seconds", "size"):
        value = plan.get(name)
        if value and not (isinstance(value, list) and len(value) == 2 and all(isinstance(item, (int, float)) for item in value)):
            raise AgfError(f'{folder / PLAN}: "{name}" must be two numbers')
    return plan


def _beats(plan: dict) -> list[dict]:
    """A film can pass every other check and still leave people asking what it was about: each part has to change something."""
    rows, found = plan.get("beats", []), []
    if len(rows) < 3:
        return [_finding("BLOCK", "no-story", f"beats 只有 {len(rows)} 段。至少寫三段：開頭是誰、在哪裡、要什麼；中間出了什麼事；最後有什麼不一樣。", PLAN)]
    empty = [str(number) for number, row in enumerate(rows, 1) if not str(row.get("happens") or "").strip() or not str(row.get("so") or "").strip()]
    if empty:
        found.append(_finding("BLOCK", "nothing-changes", f"第 {'、'.join(empty)} 段沒寫發生什麼，或沒寫因此有什麼不一樣。寫不出來就刪掉那一段，或換一個故事。", PLAN))
    still = [str(number) for number, row in enumerate(rows, 1) if not CAMERA.sub("", str(row.get("moves") or ""))]
    if still:
        found.append(_finding("WARN", "only-the-camera-moves", f"第 {'、'.join(still)} 段只有鏡頭在動，看起來像投影片。讓人、動物或東西自己動，或把那一段縮短。", PLAN))
    return found


def _materials(plan: dict, folder: Path) -> list[dict]:
    found, listed = [], set()
    pages = [within(folder, folder / str(row["credits"])) for row in plan.get("outputs", []) if row.get("credits")]
    credits = "\n".join(page.read_text(encoding="utf-8") for page in pages if page.is_file())
    for row in plan.get("materials", []):
        name, licence, source, maker = (str(row.get(key) or "").strip() for key in ("file", "licence", "source", "by"))
        listed.add(name)
        if not licence or not source:
            found.append(_finding("BLOCK", "material-without-licence", "沒有寫授權或出處。找不到授權的素材不能用，換一個。", name))
        elif CLOSED.search(licence):
            found.append(_finding("BLOCK", "material-closed-licence", f"{licence} 不准營利或不准修改。換一個素材，或先問過作者。", name))
        elif SAME.search(licence):
            found.append(_finding("WARN", "material-share-alike", f"{licence}：用了它，整支影片可能也要用同樣的授權公開。不想這樣就換一個。", name))
        elif not FREE.search(licence):
            found.append(_finding("WARN", "material-unknown-licence", f"不認得「{licence}」。讀過條款，確認可以修改和公開，再把結論寫進出處。", name))
        if EXPIRED.search(licence) and Path(name).suffix.lower() in SOUND and (missing := [word for key, word in (("words", "詞"), ("tune", "曲"), ("recording", "錄音")) if not str(row.get(key) or "").strip()]):
            found.append(_finding("WARN", "old-song-three-rights", f"過了保護期的是哪一個？詞、曲、錄音是三個權利，要分開查。還沒寫：{'、'.join(missing)}。沒有歌詞或不是歌，就寫 none。", name))
        if re.match(r"cc[ -]by\b", licence, re.I) and (not maker or maker not in credits):
            found.append(_finding("BLOCK", "maker-not-named", f"{licence} 要寫出作者。「{maker or '還沒寫是誰'}」沒有出現在出處說明檔裡。", name))
    here = folder / "materials"
    for path in sorted(here.rglob("*")) if here.is_dir() else []:
        if path.is_file() and path.relative_to(folder).as_posix() not in listed and path.name not in listed:
            found.append(_finding("BLOCK", "material-not-listed", "這個檔案沒有記在 materials 裡。", path.relative_to(folder).as_posix()))
    for person in plan.get("people", []):
        if person.get("living") is not False and person.get("shown") != "name only" and not person.get("permission"):
            found.append(_finding("BLOCK", "living-person-without-permission", f"{person.get('name')}：在世的人（或沒寫是不是在世）要有本人同意，才能放照片、畫像或聲音。", PLAN))
    return found


def captions(text: str) -> tuple[list[dict], list[str]]:
    """The rows of an .srt file (start, end, words), and the blocks that a player could not read."""
    clock = r"(\d+):(\d\d):(\d\d)[,.](\d{3})"
    rows, broken = [], []
    for block in re.split(r"\n\s*\n", text.replace("\r\n", "\n").lstrip("\ufeff").strip()):
        lines = block.split("\n")
        at = next((index for index, line in enumerate(lines[:2]) if "-->" in line), None)
        times = re.match(rf"\s*{clock}\s*-->\s*{clock}", lines[at]) if at is not None else None
        if not times:
            broken.append(" ".join(lines[:2])[:60])
            continue
        part = [int(value) for value in times.groups()]
        rows.append({"start": part[0] * 3600 + part[1] * 60 + part[2] + part[3] / 1000, "end": part[4] * 3600 + part[5] * 60 + part[6] + part[7] / 1000,
                     "lines": [re.sub(r"<[^>]+>", "", line).strip() for line in lines[at + 1:]]})
    return rows, broken


def _captions(rows: list[dict], name: str, seconds: float | None, traditional: bool) -> list[dict]:
    """One finding for each kind of problem, with the numbers of the rows: a long file must not fill the reader's context."""
    found, before = [], 0.0
    words = "".join(line for row in rows for line in row["lines"])
    chinese = len(re.findall(r"[\u3400-\u9fff]", words)) > len(re.findall(r"[A-Za-z]", words)) / 4
    speed, width = LIMITS["zh" if chinese else "en"]
    clash, fast, long = [], [], []
    for number, row in enumerate(rows, 1):
        length, shown = row["end"] - row["start"], sum(len(re.sub(r"\s", "", line) if chinese else line) for line in row["lines"])
        if length <= 0 or row["start"] < before - 0.001:
            clash.append(str(number))
        elif shown / length > speed:
            fast.append(f"{number}（{shown / length:.0f} 字）")
        if any(len(line) > width for line in row["lines"]):
            long.append(str(number))
        before = row["end"]
    if clash:
        found.append(_finding("BLOCK", "caption-time", f"時間倒過來，或和前一句重疊：第 {'、'.join(clash)} 句。", name))
    if fast:
        found.append(_finding("WARN", "caption-too-fast", f"每秒超過 {speed} 個字，多數人讀不完：第 {'、'.join(fast)} 句。縮短文字，或讓它留久一點。", name))
    if long:
        found.append(_finding("WARN", "caption-too-long", f"有一行超過 {width} 個字，手機上會太小：第 {'、'.join(long)} 句。拆成兩行。", name))
    if seconds and rows and rows[-1]["end"] > seconds + 0.05:
        found.append(_finding("BLOCK", "caption-after-the-end", f"最後一句到 {rows[-1]['end']:.1f} 秒，影片只有 {seconds:.1f} 秒。", name))
    if traditional and chinese:
        odd = sorted({sign for sign in re.findall(r"[\u3400-\u9fff]", words) if not _big5(sign)})
        if odd:
            found.append(_finding("WARN", "caption-not-traditional", f"這些字不在繁體常用的 Big5 字集裡，看看是不是簡體：{''.join(odd[:20])}", name))
    return found


def _big5(sign: str) -> bool:
    try:
        return bool(sign.encode("big5"))
    except UnicodeEncodeError:
        return False


def _facts(plan: dict, words: str) -> list[dict]:
    """Every number the captions say needs a fact that says it, and every fact a source."""
    found, said = [], " ".join(str(row.get("say", "")) for row in plan.get("facts", []))
    for row in plan.get("facts", []):
        if row.get("kind") != "invented" and not str(row.get("source") or "").strip():
            found.append(_finding("BLOCK", "fact-without-source", f"沒有出處：{str(row.get('say'))[:60]}。查不到就不要說，或改成說清楚是編的。", PLAN))
        if row.get("kind") == "invented" and re.search(r"\d|[一二三四五六七八九十百千萬兩]+ ?(?:公里|公尺|公斤|歲|年|倍|隻|個小時|%)", str(row.get("say"))):
            found.append(_finding("WARN", "invented-number", f"標成編的，卻像真的數字：{str(row.get('say'))[:60]}。查不到出處就拿掉；真的是故事，影片裡要說清楚。", PLAN))
        real = [name for person in plan.get("people", []) if (name := str(person.get("name") or "").strip()) and name in str(row.get("say"))]
        if row.get("kind") == "invented" and real:
            found.append(_finding("WARN", "invented-about-a-real-person", f"說的是真人（{'、'.join(real)}），卻標成編的：{str(row.get('say'))[:60]}。評價一個人也要有出處；真的是編的情節，影片裡要說清楚。", PLAN))
    known = set(re.findall(r"\d+(?:\.\d+)?", said.replace(",", "")))
    alone = sorted(set(re.findall(r"\d+(?:\.\d+)?", words.replace(",", ""))) - known, key=float)
    if alone:
        found.append(_finding("WARN", "number-without-fact", f"字幕說到這些數字，facts 裡沒有：{'、'.join(alone)}。", PLAN))
    return found


def _opened(plan: dict, folder: Path) -> list[dict]:
    """Whether the words stand at the source. A page named from memory often does not say it (2026-12-24)."""
    from . import web
    from .page_review import _bare
    from .quotes import differs_from
    found, pages = [], {}
    for row in plan.get("facts", []):
        source, words, said = (str(row.get(key) or "").strip() for key in ("source", "quote", "say"))
        if row.get("kind") in ("invented", "computed") or not source or source == "own":
            continue
        if source not in pages:
            pages[source] = web.text_at(source, folder)
        text, why = pages[source]
        if text is None:
            found.append(_finding("WARN", "source-not-opened", f"打不開（{why}），要自己看：{said[:60]}", source))
        elif not _bare(words):
            found.append(_finding("WARN", "source-without-quote", f"沒有抄出處的原句，所以沒辦法核對：{said[:60]}。把那一句抄進 quote。", source))
        elif _bare(words) not in _bare(text):
            rest = differs_from(words, _bare(text))
            found.append(_finding("BLOCK", "quote-not-at-source", f"出處裡找不到這一句：「{words[:80]}」" + (f"，前面有，從「{rest}」開始和原文不同" if rest else "") + f"。換成真的寫了這件事的頁面，或拿掉「{said[:40]}」。", source))
    return found


def _runner(folder: Path, image: str | None):
    """How to start ffmpeg: the installed one, or the one of a container that has no network and reads only."""
    if not image and shutil.which("ffmpeg") and shutil.which("ffprobe"):
        return lambda program, *words: subprocess.run([program, *words], cwd=folder, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900)
    if image and shutil.which("docker"):
        return lambda program, *words: subprocess.run(["docker", "run", "--rm", "--init", "--pull", "never", "--network", "none", "--read-only", "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
                                                       "--memory", "1500m", "--memory-swap", "1500m", "--cpus", "2", "-v", f"{folder}:/film:ro", "-w", "/film", "--entrypoint", program, image, *words],
                                                      capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900)
    return None


def measure(name: str, run) -> dict:
    """What the file itself says: ffprobe for the shape, ffmpeg for black, frozen and silent parts and for the loudness."""
    probe = run("ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", name)
    try:
        data = json.loads(probe.stdout)
        picture = next(stream for stream in data["streams"] if stream["codec_type"] == "video")
    except (ValueError, KeyError, StopIteration) as exc:
        raise AgfError(f"ffprobe cannot read {name}: {probe.stderr.strip()[-300:]}") from exc
    sound = next((stream for stream in data["streams"] if stream["codec_type"] == "audio"), None)
    log = run("ffmpeg", "-hide_banner", "-nostats", "-i", name, "-vf", WATCH, *(["-af", LISTEN] if sound else []), "-f", "null", "-").stderr
    top, bottom = (int(value) for value in picture["avg_frame_rate"].split("/"))
    tags = {**data["format"].get("tags", {}), **{f"{stream['codec_type']}:{key}": value for stream in data["streams"] for key, value in stream.get("tags", {}).items()}}
    loud, peak = re.findall(r"^\s+I:\s+(-?[\d.]+) LUFS", log, re.M), re.findall(r"^\s+Peak:\s+(-?[\d.]+|-inf) dBFS", log, re.M)
    pair = lambda one, two: [[float(a), float(b)] for a, b in zip(re.findall(one, log), re.findall(two, log))]  # noqa: E731
    return {"seconds": float(data["format"]["duration"]), "size": [picture["width"], picture["height"]], "frames_a_second": round(top / bottom, 3) if bottom else None,
            "picture": picture["codec_name"], "pixels": picture.get("pix_fmt"), "sound": sound and sound["codec_name"], "megabytes": round(int(data["format"]["size"]) / 1e6, 1),
            "loudness": float(loud[-1]) if loud else None, "peak": float(peak[-1]) if peak and peak[-1] != "-inf" else None,
            "black": pair(r"black_start:([\d.]+)", r"black_end:([\d.]+)"), "still": pair(r"freeze_start: ([\d.]+)", r"freeze_end: ([\d.]+)"),
            "silent": pair(r"silence_start: (-?[\d.]+)", r"silence_end: ([\d.]+)"), "tags": tags}


def _film(data: dict, plan: dict, name: str, path: Path) -> list[dict]:
    found, seconds = [], data["seconds"]
    say = lambda level, rule, message: found.append(_finding(level, rule, message, name))  # noqa: E731
    if plan.get("seconds") and not plan["seconds"][0] - 0.5 <= seconds <= plan["seconds"][1] + 0.5:
        say("BLOCK", "film-length", f"影片 {seconds:.1f} 秒，計畫是 {plan['seconds'][0]} 到 {plan['seconds'][1]} 秒。改影片，或先問過使用者再改計畫。")
    if plan.get("size"):
        wide, high = plan["size"]
        if data["size"][0] * high != data["size"][1] * wide:
            say("BLOCK", "film-shape", f"畫面是 {data['size'][0]}x{data['size'][1]}，和計畫的 {wide}x{high} 比例不同。")
    if data["pixels"] != "yuv420p" or data["picture"] not in ("h264", "hevc", "av1", "vp9"):
        say("BLOCK", "film-does-not-play", f"{data['picture']}、{data['pixels']}：很多手機和瀏覽器放不出來。用 H.264 加 yuv420p 重新輸出。")
    if path.suffix == ".mp4" and not _starts_at_once(path):
        say("WARN", "film-starts-late", "目錄放在檔案最後面，網路上要整個下載完才會開始放。輸出時加 -movflags +faststart。")
    if not data["sound"]:
        say("WARN", "film-without-sound", "沒有聲音。如果是故意的，寫進 not_in_it。")
    if data["loudness"] is not None and not -18 <= data["loudness"] <= -13:
        say("WARN", "film-loudness", f"平均音量 {data['loudness']} LUFS。網路影片大多在 -16 到 -14，差太多時觀眾要自己調音量。")
    if data["peak"] is not None and data["peak"] > -1:
        say("WARN", "film-peak", f"最大聲的地方 {data['peak']} dBFS，壓縮後可能會破音。留在 -1 以下。")
    for first, last in data["black"]:
        if last - first > 1 and last < seconds - 0.2:
            say("WARN", "film-black", f"{first:.1f} 到 {last:.1f} 秒是黑的。")
    for first, last in data["still"]:
        if last - first > 4:
            say("WARN", "film-still", f"{first:.1f} 到 {last:.1f} 秒畫面完全不動。是當掉還是故意的？")
    for first, last in data["silent"]:
        say("WARN", "film-silent", f"{max(0, first):.1f} 到 {last:.1f} 秒沒有聲音。")
    leaks = [f"{key}={value}"[:80] for key, value in data["tags"].items() if PRIVATE.search(str(value))]
    if leaks:
        say("BLOCK", "film-private-data", f"檔案的說明欄有本機路徑或電子郵件：{'；'.join(leaks)}。輸出時加 -map_metadata -1。")
    return found


def _starts_at_once(path: Path) -> bool:
    """Whether the index (moov) stands before the pictures (mdat) in an MP4 file."""
    with path.open("rb") as stream:
        while head := stream.read(8):
            size, kind = int.from_bytes(head[:4], "big"), head[4:]
            if kind in (b"moov", b"mdat") or len(head) < 8:
                return kind == b"moov"
            step = int.from_bytes(stream.read(8), "big") - 16 if size == 1 else size - 8
            if size == 0 or step < 0:
                return False
            stream.seek(step, 1)
    return False


def check(args) -> dict:
    folder = Path(args.folder).resolve()
    plan = _plan(folder)
    waiting, found, films = _open(plan), _beats(plan) + _materials(plan, folder), []
    found += [_finding("BLOCK", "question-still-open", f"計畫裡還沒寫：{row['ask']}", PLAN) for row in waiting]
    run, words = _runner(folder, args.image), ""
    for row in plan["outputs"]:
        name = str(row.get("film", ""))
        path = within(folder, folder / name)
        if not path.is_file():
            found.append(_finding("BLOCK", "film-not-there", "還沒有這個影片檔，或檔名不對。計畫、字幕和素材照樣檢查；開始畫圖之前可以先這樣查一次。", name))
        data = measure(name if not name.startswith("-") else f"./{name}", run) if run and path.is_file() else None
        if data:
            found += _film(data, plan, name, path)
            films.append({"film": name, **{key: value for key, value in data.items() if key != "tags"}})
        for file in row.get("captions", []):
            place = within(folder, folder / file)
            if not place.is_file():
                found.append(_finding("BLOCK", "caption-not-there", "還沒有這個字幕檔，或檔名不對。其他的照樣檢查。", file))
                continue
            rows, broken = captions(place.read_text(encoding="utf-8"))
            if broken:
                found.append(_finding("BLOCK", "caption-unreadable", f"播放器讀不懂這幾段，時間要寫成 00:00:01,000 --> 00:00:03,000：{'；'.join(broken[:3])}", file))
            words += " ".join(line for item in rows for line in item["lines"]) + " "
            found += _captions(rows, file, data["seconds"] if data else (plan.get("seconds") or [None])[-1], "zh-Hant" in (plan.get("captions") or []))
    found += _facts(plan, words) + (_opened(plan, folder) if args.open_sources else [])
    blocks = sum(item["level"] == "BLOCK" for item in found)
    result = {"status": "BLOCK" if blocks else "WARN" if found else "PASS", "findings": found, "films": films, "still_open": waiting,
              "summary": f"{blocks} 個要改的問題，{len(found) - blocks} 個提醒。" if found else "沒有找到問題。",
              "not_checked": ["畫面好不好看、旁白自不自然：要人看過", "故事好不好懂：把字幕和分鏡給沒看過計畫的人（或另一家模型），請他用一句話說發生了什麼事；說不出來就回去改 beats", "出處有那一句，不代表影片的說法和它同一個意思：自己讀一次前後文" if args.open_sources else "出處寫的內容是不是真的：加 --open-sources 會打開每個出處，找 quote 那一句"]}
    if plan["outputs"] and not run:
        result["not_checked"].insert(0, "影片檔本身：這台電腦沒有 ffmpeg。安裝它，或用 --image 指定一個有 ffmpeg 的容器映像")
        result["_exit_code"] = 1 if blocks else 3
    elif not plan["outputs"]:
        result["not_checked"].insert(0, "影片檔：outputs 還是空的")
    if blocks:
        result["_exit_code"] = 1
    return result


def register(subparsers) -> None:
    group = subparsers.add_parser("film", help="Plan a film with its owner, and check the finished file, its captions, facts and licences")
    commands = group.add_subparsers(dest="film_operation", required=True)
    item = commands.add_parser("start", help="Write film.json and list what the owner still has to decide")
    item.add_argument("folder")
    item.add_argument("--title")
    item.set_defaults(func=start)
    item = commands.add_parser("check", help="Compare the finished film with film.json; exit 1 when something has to change")
    item.add_argument("folder")
    item.add_argument("--image", help="A container image with ffmpeg, when it is not installed; it runs without network and is never downloaded")
    item.add_argument("--open-sources", action="store_true", help="Open the source of every fact (this uses the network) and look for its quote")
    item.set_defaults(func=check)
