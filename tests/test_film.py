import json
import tempfile
import unittest
from argparse import Namespace
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from agf import film
from agf.common import AgfError

PROBE = {"streams": [{"codec_type": "video", "codec_name": "h264", "width": 1080, "height": 1920, "avg_frame_rate": "30/1", "pix_fmt": "yuv420p"}, {"codec_type": "audio", "codec_name": "aac"}],
         "format": {"duration": "24.0", "size": "9000000", "tags": {"encoder": "Lavf61"}}}
LOG = """[blackdetect @ 0x1] black_start:10 black_end:12.5 black_duration:2.5
[freezedetect @ 0x2] lavfi.freezedetect.freeze_start: 1.5
[freezedetect @ 0x2] lavfi.freezedetect.freeze_end: 7
[silencedetect @ 0x3] silence_start: -0.01
[silencedetect @ 0x3] silence_end: 3.2 | silence_duration: 3.21
[Parsed_ebur128_1 @ 0x4] Summary:
  Integrated loudness:
    I:         -15.2 LUFS
  True peak:
    Peak:       -2.1 dBFS
"""
PLAN = {"title": "讓路", "why": "笑一下", "viewer": "大家", "place": "公開", "seconds": [20, 26], "size": [1080, 1920], "look": "老動畫", "voice": "電腦的聲音", "captions": ["zh-Hant", "en"], "not_in_it": ["不教爬山"],
        "beats": [{"seconds": [0, 8], "happens": "黑熊和石虎在窄路上碰到", "so": "誰都過不去", "moves": "石虎弓起背"}, {"seconds": [8, 16], "happens": "兩邊都不讓", "so": "路過的山羌被卡住", "moves": "黑熊站起來"},
                  {"seconds": [16, 24], "happens": "山羌從底下鑽過去", "so": "他們發現路夠寬", "moves": "山羌跑過去，鏡頭跟著"}],
        "facts": [{"say": "石虎 3～6 公斤", "source": "https://example.org/cat", "kind": "source"}], "people": [],
        "materials": [{"file": "hiss.wav", "by": "Zabuhailo", "licence": "CC0", "source": "https://example.org/hiss"}], "outputs": [{"film": "a.mp4", "captions": ["a.srt"], "credits": "credits.txt"}]}
ROWS = "1\n00:00:01,000 --> 00:00:03,000\n石虎 6 公斤\n\n2\n00:00:03,000 --> 00:00:05,500\n沒有啦，天氣這麼好！\n"


def runner(probe=PROBE, log=LOG):
    return lambda program, *words: SimpleNamespace(stdout=json.dumps(probe) if program == "ffprobe" else "", stderr=log if program == "ffmpeg" else "", returncode=0)


class FilmTest(unittest.TestCase):
    def setUp(self):
        place = tempfile.TemporaryDirectory()
        self.addCleanup(place.cleanup)
        self.folder = Path(place.name)
        (self.folder / "a.mp4").write_bytes(b"\0\0\0\x08ftyp\0\0\0\x08moov\0\0\0\x08mdat")
        (self.folder / "a.srt").write_text(ROWS, encoding="utf-8")
        (self.folder / "credits.txt").write_text("貓的聲音：Zabuhailo\n", encoding="utf-8")

    def check(self, run=None, opened=False, **changes):
        (self.folder / film.PLAN).write_text(json.dumps({**PLAN, **changes}, ensure_ascii=False), encoding="utf-8")
        with mock.patch.object(film, "_runner", return_value=run or runner(log=LOG.split("[blackdetect")[0] + LOG[LOG.index("[Parsed"):])):
            result = film.check(Namespace(folder=str(self.folder), image=None, open_sources=opened))
        return result, [item["rule"] for item in result["findings"]]

    def test_start_asks_everything_once_and_keeps_the_answers(self):
        first = film.start(Namespace(folder=str(self.folder / "new"), title="試"))
        self.assertEqual((first["status"], [row["field"] for row in first["still_open"]]), ("OPEN", list(film.QUESTIONS)))
        path = self.folder / "new" / film.PLAN
        plan = json.loads(path.read_text(encoding="utf-8"))
        path.write_text(json.dumps({**plan, **{name: PLAN[name] for name in film.QUESTIONS if name != "voice"}}), encoding="utf-8")
        self.assertEqual([row["field"] for row in film.start(Namespace(folder=str(self.folder / "new"), title=None))["still_open"]], ["voice"])

    def test_a_good_film_passes(self):
        result, rules = self.check()
        self.assertEqual((result["status"], rules, result.get("_exit_code")), ("PASS", [], None), result["findings"])
        self.assertTrue(result["not_checked"])

    def test_the_file_is_compared_with_the_plan(self):
        result, rules = self.check(run=runner(), seconds=[5, 10], size=[1920, 1080])
        self.assertEqual(rules, ["film-length", "film-shape", "film-black", "film-still", "film-silent"])
        self.assertEqual(result["_exit_code"], 1)

    def test_files_that_do_not_play_or_carry_private_data(self):
        probe = json.loads(json.dumps(PROBE))
        probe["streams"][0]["pix_fmt"], probe["format"]["tags"]["comment"] = "yuv444p", "/home/someone/film/a.py"
        (self.folder / "a.mp4").write_bytes(b"\0\0\0\x08ftyp\0\0\0\x08mdat\0\0\0\x08moov")
        self.assertEqual(self.check(run=runner(probe, LOG.replace("-15.2", "-30.0").replace("-2.1", "0.4")))[1][:5],
                         ["film-does-not-play", "film-starts-late", "film-loudness", "film-peak", "film-black"])

    def test_a_film_in_which_nothing_happens(self):
        self.assertEqual(self.check(beats=[])[1], ["no-story"])
        rows = [{**PLAN["beats"][0], "so": " "}, {**PLAN["beats"][1], "moves": "鏡頭慢慢推近、畫面晃動"}, {**PLAN["beats"][2], "moves": ""}]
        result, rules = self.check(beats=rows)
        self.assertEqual(rules, ["nothing-changes", "only-the-camera-moves"])
        self.assertIn("第 1 段", result["findings"][0]["message"])
        self.assertIn("第 2、3 段", result["findings"][1]["message"])

    def test_licences(self):
        def rules(**row):
            return self.check(materials=[{**PLAN["materials"][0], **row}])[1]
        self.assertEqual(rules(licence=""), ["material-without-licence"])
        self.assertEqual(rules(licence="CC BY-NC 4.0"), ["material-closed-licence"])
        self.assertEqual(rules(licence="CC BY-ND 4.0"), ["material-closed-licence"])
        self.assertEqual(rules(licence="CC BY-SA 4.0"), ["material-share-alike"])
        self.assertEqual(rules(licence="free for everyone"), ["material-unknown-licence"])
        self.assertEqual(rules(licence="CC BY 4.0"), [])
        self.assertEqual(rules(licence="CC BY 4.0", by="Somebody Else"), ["maker-not-named"])
        for free in ("CC0 1.0", "Apache-2.0", "OFL-1.1", "SIL OFL 1.1", "generated: Z-Image-Turbo"):
            self.assertEqual(rules(licence=free), [], free)

    def test_an_old_song_has_three_rights(self):
        def rules(**row):
            result, found = self.check(materials=[{**PLAN["materials"][0], "licence": "Public domain", **row}])
            return found, " ".join(x["message"] for x in result["findings"])
        self.assertEqual(rules()[0], ["old-song-three-rights"])
        found, message = rules(licence="公共財", tune="鄧雨賢，1944 年過世", recording="1933 年的唱片")
        self.assertEqual(found, ["old-song-three-rights"])
        self.assertIn("還沒寫：詞。", message)
        self.assertEqual(rules(words="陳君玉，1963 年過世", tune="鄧雨賢，1944 年過世", recording="1933 年的唱片")[0], [])
        self.assertEqual(rules(words="none", tune="none", recording="stephan")[0], [])
        self.assertEqual(rules(file="scroll.jpg")[0], [])

    def test_a_file_nobody_wrote_down(self):
        (self.folder / "materials").mkdir()
        (self.folder / "materials" / "song.mp3").write_bytes(b"x")
        self.assertEqual(self.check()[1], ["material-not-listed"])

    def test_living_people_need_permission(self):
        self.assertEqual(self.check(people=[{"name": "甲", "shown": "photo"}])[1], ["living-person-without-permission"])
        self.assertEqual(self.check(people=[{"name": "甲", "living": False, "shown": "drawing"}, {"name": "乙", "living": True, "shown": "name only"}])[1], [])

    def test_captions(self):
        def rules(text):
            (self.folder / "a.srt").write_text(text, encoding="utf-8")
            return self.check()[1]
        self.assertEqual(rules(ROWS.replace("00:00:03,000 -->", "00:00:02,500 -->")), ["caption-time"])
        self.assertEqual(rules(ROWS.replace("05,500", "03,500")), ["caption-too-fast"])
        self.assertEqual(rules(ROWS.replace("05,500", "40,000")), ["caption-after-the-end"])
        self.assertEqual(rules(ROWS.replace("沒有啦，天氣這麼好！", "没有啦，天气这么好！")), ["caption-not-traditional"])
        self.assertEqual(rules("1\n00:00:01,000 --> 00:00:09,000\n" + "The slowest animal you have ever seen on this trail\n"), ["caption-too-long"])
        # 2026-12-24: a model wrote one time without its hour; the check stopped there and said nothing about the rest.
        self.assertEqual(rules(ROWS.replace("00:00:05,500", "00:05,500")), ["caption-unreadable"])

    def test_the_plan_can_be_checked_before_the_film_exists(self):
        (self.folder / "a.mp4").unlink()
        (self.folder / "a.srt").write_text(ROWS.replace("05,500", "40,000"), encoding="utf-8")
        self.assertEqual(self.check()[1], ["film-not-there", "caption-after-the-end"])

    def test_a_caption_file_that_is_not_there_is_one_finding(self):
        # 2026-12-25: the English file was not written yet; the check stopped with an error and said nothing about the rest.
        (self.folder / "a.srt").unlink()
        self.assertIn("caption-not-there", self.check()[1])

    def test_numbers_need_a_fact_and_facts_a_source(self):
        self.assertEqual(self.check(facts=[{"say": "石虎很小", "source": ""}])[1], ["fact-without-source", "number-without-fact"])
        # 2026-12-24: a model labelled a rumour from the user as invented and kept it in the narration.
        self.assertEqual(self.check(facts=[{"say": "石虎 6 公斤", "source": "own"}, {"say": "石虎一個晚上走四十公里", "kind": "invented"}])[1], ["invented-number"])
        self.assertEqual(self.check(facts=[{"say": "石虎 6 公斤", "source": "own"}, {"say": "石虎會說話", "kind": "invented"}])[1], [])
        brave = [{"say": "石虎 6 公斤", "source": "own"}, {"say": "阿明艦長很勇敢", "kind": "invented"}]
        self.assertEqual(self.check(facts=brave)[1], [])  # a person of the story
        self.assertEqual(self.check(facts=brave, people=[{"name": "阿明", "living": False, "shown": "drawing"}])[1], ["invented-about-a-real-person"])

    def test_without_ffmpeg_the_rest_is_still_checked(self):
        (self.folder / film.PLAN).write_text(json.dumps({**PLAN, "voice": ""}), encoding="utf-8")
        with mock.patch.object(film.shutil, "which", return_value=None):
            result = film.check(Namespace(folder=str(self.folder), image=None, open_sources=False))
        self.assertEqual(([item["rule"] for item in result["findings"]], result["_exit_code"], result["films"]), (["question-still-open"], 1, []))
        self.assertIn("ffmpeg", result["not_checked"][0])

    def test_a_container_gets_no_network_and_cannot_write(self):
        with mock.patch.object(film.shutil, "which", return_value="/usr/bin/docker"), mock.patch.object(film.subprocess, "run") as run:
            film._runner(self.folder, "some:1")("ffprobe", "-version")
        words = run.call_args.args[0]
        self.assertEqual(words[words.index("--network") + 1], "none")
        self.assertEqual(words[words.index("--pull") + 1], "never")
        self.assertIn(f"{self.folder}:/film:ro", words)

    def test_films_outside_the_folder_are_refused(self):
        with self.assertRaises(AgfError):
            self.check(outputs=[{"film": "../a.mp4"}])
        with self.assertRaises(AgfError):  # a page of credits elsewhere would have named the maker
            self.check(outputs=[{**PLAN["outputs"][0], "credits": "../credits.txt"}])
        with self.assertRaises(AgfError):
            self.check(facts=["not an object"])


if __name__ == "__main__":
    unittest.main()
