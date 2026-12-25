"""agf make natural: it points at places in texts, animations and narrations, and gives no score (2026-12-25)."""
import argparse
from array import array
import importlib.util
import json
import math
from pathlib import Path
import random
import sys
import tempfile
import unittest
from unittest import mock
import wave

from agf import natural, natural_voice, natural_vote
from agf.common import AgfError

class TextTests(unittest.TestCase):
    def test_only_running_text_is_read(self):
        page = "<html><head><title>標題</title><style>a{}</style></head><body><nav>選單</nav><h1>大標</h1><p>第一段在這裡。</p><ul><li>一項。</li><li>兩項。</li></ul><table><tr><td>表</td></tr></table><script>var a='字'</script></body></html>"
        self.assertEqual(natural.clean(page).split("\n"), ["第一段在這裡。", "一項。", "兩項。"])
        self.assertEqual(natural.clean("---\ntitle: x\n---\n# 標題\n- **粗體**的一句。\n```\n程式\n```\n| 表 | 格 |\n"), "粗體的一句。")

    def run_on(self, text):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "text.md"
            path.write_text(text, encoding="utf-8")
            result = natural.text(argparse.Namespace(files=[str(path)], limit=12))
        return result, result["files"][str(path)]

    def test_a_text_gets_places_and_no_score(self):
        result, found = self.run_on("這不是結束，而是開始。我們需要效率、品質、創新與信任。他說「你好」。電池怕熱。這是一種「態度」。")
        self.assertEqual({habit: item["count"] for habit, item in found["habits"].items()}, {"不是…而是…": 1, "三項以上並列": 1, "引號強調": 2})
        self.assertEqual(found["habits"]["不是…而是…"]["places"], ["這不是結束，而是開始。"])
        self.assertEqual((result["status"], "_exit_code" in result, "score" in json.dumps(result)), ("OK", False, False), "a habit never blocks and is no mark")
        self.assertEqual(self.run_on("電池怕熱。沒電的時候，先把手機拿到涼一點的地方。")[1], {"habits": {}})

    def test_half_width_marks_between_chinese_characters(self):
        result, found = self.run_on("他站起來,走到窗邊。「誰?」她問。版本 1,024 和 a,b 不算,時間 10:30 也不算。她說,“好”,就讀《山海經》,一直讀。")
        self.assertEqual((result["status"], found["half_width_marks"]["count"]), ("WARN", 6))
        self.assertIn("起來,走到", found["half_width_marks"]["places"][0])
        self.assertNotIn("half_width_marks", self.run_on("他站起來，走到窗邊。")[1])

class MotionTests(unittest.TestCase):
    @staticmethod
    def moves(starts, lengths):
        return [{"element": str(number), "start": start, "duration": length, "easing": [0.4, 0, 0.2, 1]} for number, (start, length) in enumerate(zip(starts, lengths))]

    def run_on(self, data):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "moves.json"
            path.write_text(json.dumps(data), encoding="utf-8")
            return natural.motion(argparse.Namespace(file=str(path)))

    def test_the_length_and_the_pause_used_most_are_named(self):
        even = self.run_on({"moves": self.moves([number * 0.2 for number in range(12)], [0.6] * 12)})
        self.assertEqual((even["repeated"]["length"]["times"], even["repeated"]["length"]["seconds"], even["repeated"]["gap"]["seconds"], even["starts_together"]), (12, 0.6, 0.2, []))
        varied = self.run_on({"moves": self.moves([0, 0, 0.1, 0.9, 0.9, 1.0, 2.6, 2.6, 2.7, 4.1, 4.1, 4.3], [0.2, 1.4, 0.3, 0.15, 0.9, 0.5, 2.0, 0.25, 0.4, 1.1, 0.2, 0.7])})
        self.assertEqual((varied["repeated"]["length"]["times"], [item["at"] for item in varied["starts_together"]]), (2, [0.0, 0.9, 2.6, 4.1]))
        self.assertNotIn("score", even)

    def test_lottie_keyframes_become_moves(self):
        ease = {"o": {"x": [0.3], "y": [0]}, "i": {"x": [0.7], "y": [1]}}
        keys = [{"t": 0, "s": [0], **ease}, {"t": 30, "s": [100], **ease}, {"t": 45, "s": [100], **ease}, {"t": 60, "s": [0]}]
        moves = natural.from_lottie({"fr": 30, "layers": [{"ty": 4, "ks": {"o": {"a": 1, "k": keys}}}]})
        self.assertEqual([(move["start"], move["duration"], tuple(move["easing"])) for move in moves], [(0.0, 1.0, (0.3, 0.0, 0.7, 1.0)), (1.5, 0.5, (0.3, 0.0, 0.7, 1.0))], "a pause is not a move")

    def test_wrong_or_too_few_moves_are_refused(self):
        for data in ([{"start": 0}] * 9, [{"start": 0, "duration": 1, "easing": [1, 2]}] * 9, {"moves": []}, {"other": 1}, ["text"] * 9):
            with self.subTest(data=str(data)[:40]), self.assertRaises(AgfError):
                self.run_on(data)


def tone(*parts, rate=16000, channels=1):
    """Tones (Hz, seconds) with overtones; 0 Hz is silence. The bytes of a WAV recording."""
    samples = array("h")
    for hertz, seconds in parts:
        for index in range(int(rate * seconds)):
            value = int(6000 * math.sin(2 * math.pi * hertz * index / rate) + 2500 * math.sin(4 * math.pi * hertz * index / rate + 1)) if hertz else 0
            samples.extend([value] * channels)
    return samples


class VoiceTests(unittest.TestCase):
    def write(self, folder, *parts, rate=16000, channels=1):
        path = Path(folder) / "voice.wav"
        with wave.open(str(path), "wb") as target:
            target.setnchannels(channels)
            target.setsampwidth(2)
            target.setframerate(rate)
            samples = tone(*parts, rate=rate, channels=channels)
            if sys.byteorder == "big":
                samples.byteswap()
            target.writeframes(samples.tobytes())
        return path

    def test_pauses_stand_where_they_are(self):
        with tempfile.TemporaryDirectory() as folder:
            for rate, channels in ((16000, 1), (44100, 2)):
                path = self.write(folder, (200, 1), (0, 0.5), (150, 1.5), (0, 0.3), (250, 1), rate=rate, channels=channels)
                found = natural_voice.measure(natural_voice.read(path))
                with self.subTest(rate=rate):
                    self.assertEqual([(round(pause["at"], 1), round(pause["seconds"], 1)) for pause in found["pauses"]], [(1.0, 0.5), (3.0, 0.3)])
                    self.assertAlmostEqual(found["seconds"], 4.3, delta=0.05)

    def test_other_files_say_how_to_convert(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "voice.wav"
            path.write_bytes(b"ID3 not a wav file")
            with self.assertRaisesRegex(AgfError, "ffmpeg"):
                natural_voice.read(path)
            with self.assertRaisesRegex(AgfError, "three seconds"):
                natural_voice.measure(natural_voice.read(self.write(folder, (200, 1))))
            with self.assertRaisesRegex(AgfError, "No speech|three seconds"):
                natural_voice.measure([0.0] * 100)
            noise = random.Random(1)
            for silent in ([0.0] * 24000, [noise.uniform(-3, 3) for _ in range(24000)]):
                with self.assertRaisesRegex(AgfError, "silent"):
                    natural_voice.measure(silent)

    def test_the_command_blocks_a_misread_word(self):
        with tempfile.TemporaryDirectory() as folder:
            even = [part for _ in range(12) for part in ((200, 1.0), (0, 0.3))]
            path, heard = self.write(folder, *even), Path(folder) / "heard.json"
            args = argparse.Namespace(file=str(path), script=None, heard=None, limit=20)
            found = natural.voice(args)
            self.assertEqual((found["_exit_code"], found["words_checked"]), (0, False))
            self.assertEqual((found["status"], len(found["pauses"]), "score" in found), ("OK", 11, False))
            heard.write_text(json.dumps({"script": [{"text": "行", "sound": "hang2"}], "heard": [{"text": "形", "sound": "xing2", "at": 1.0}]}), encoding="utf-8")
            args.heard = str(heard)
            found = natural.voice(args)
            self.assertEqual((found["status"], found["_exit_code"], len(found["misread"])), ("MISREAD", 1, 1))

    def test_a_short_sentence_is_still_checked_for_its_words(self):
        with tempfile.TemporaryDirectory() as folder:
            sound, heard = Path(folder) / "s.wav", Path(folder) / "h.json"
            with wave.open(str(sound), "wb") as target:
                target.setnchannels(1), target.setsampwidth(2), target.setframerate(8000)
                target.writeframes(array("h", [3000, -3000] * 8000).tobytes())
            said = {"script": [{"text": "訂", "sound": "ding4"}], "heard": [{"text": "听", "sound": "ting1", "at": 0.1}]}
            for spoken, status in ((said, "MISREAD"), ({**said, "heard": said["script"]}, "OK")):
                heard.write_text(json.dumps(spoken), encoding="utf-8")
                args = argparse.Namespace(file=str(sound), script=None, heard=str(heard), limit=5)
                self.assertEqual(natural.voice(args)["status"], status)
            args.heard = None
            with self.assertRaisesRegex(AgfError, "three seconds"):
                natural.voice(args)

    def test_a_simplified_word_is_not_converted_twice(self):
        opencc = mock.MagicMock()  # what OpenCC does with this phrase: 坏 (broken) becomes 坯 (brick), which is read pi
        opencc.OpenCC.return_value.convert = lambda text: text.replace("一坏", "一坯").replace("壞", "坏")
        with mock.patch.dict(sys.modules, {"opencc": opencc}):
            spec = importlib.util.spec_from_file_location("plain", natural.ROOT / "templates/voice/plain.py")
            plain = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(plain)
        self.assertEqual([plain.simplified(text) for text in ("电脑一坏了", "電腦一壞了", "看著", "著作")], ["电脑一坏了", "電腦一坏了", "看着", "著作"])

    def test_the_listener_gives_every_word_its_own_time(self):
        class Word:
            def __init__(self, word, start):
                self.word, self.start = word, start

        said = mock.Mock(text="爸爸買3本Raft", words=[Word("爸", 0.2), Word("爸", 0.6), Word("買", 1.0), Word("3", 1.4), Word("本", 1.8), Word("Raft", 2.2)])
        stubs = {name: mock.MagicMock() for name in ("librosa", "numpy", "faster_whisper", "pypinyin", "opencc", "plain")}
        stubs["librosa"].load.return_value = ([], 16000)
        stubs["plain"].simplified = lambda text: text
        stubs["pypinyin"].lazy_pinyin = lambda text, **_: list(text)
        with tempfile.TemporaryDirectory() as folder, mock.patch.dict(sys.modules, stubs):
            spec = importlib.util.spec_from_file_location("listen", natural.ROOT / "templates/voice/listen.py")
            listen = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(listen)
            script, output = Path(folder) / "s.txt", Path(folder) / "o.json"
            script.write_text("爸爸買三本 Raft", encoding="utf-8")
            listen.main(mock.Mock(transcribe=lambda *_, **__: ([said], None)), str(script), "voice.wav", str(output))
            data = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual([(word["text"], word["at"]) for word in data["heard"]], [("爸", 0.2), ("爸", 0.6), ("買", 1.0), ("三", 1.4), ("本", 1.8), ("Raft", 2.2)])
            self.assertEqual(natural_voice.misread(data), [])
            self.assertEqual(data["digits"], [])
            said = mock.Mock(text="2024年賣2024件", words=[Word("2024", 0.5), Word("年", 1.1), Word("賣", 1.4), Word("20", 1.7), Word("24", 2.0), Word("件", 2.4)])
            script.write_text("二〇二四年賣二〇二四件", encoding="utf-8")
            listen.main(mock.Mock(transcribe=lambda *_, **__: ([said], None)), str(script), "voice.wav", str(output))
            data = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual((natural_voice.misread(data), data["digits"]), ([], [{"text": "2024", "at": 0.5}, {"text": "2024", "at": 1.7}]), "how a number was read cannot be heard from digits")
            tail = [{"text": sign} for sign in "放在說明欄請不吝點贊訂閱"]
            with mock.patch.object(listen, "simplified", lambda text: text.translate(str.maketrans("請點贊訂閱說欄謝觀", "请点赞订阅说栏谢观"))):
                self.assertEqual(listen.without_credits(tail, "放在說明欄。"), (tail[:5], "請不吝點贊訂閱"))
                self.assertEqual(listen.without_credits(tail, "放在說明欄。請不吝點贊訂閱"), (tail, ""), "the script really says it")
            year = ["".join(word["text"] for word in listen.words("1969年1202", like=script)) for script in ("一九六九年一二〇二", "一千九百六十九年", "")]
            self.assertEqual(year, ["一九六九年一二零二", "一千九百六十九年一千二百零二", "一千九百六十九年一千二百零二"])
            self.assertEqual([listen.number(digits) for digits in ("10", "12", "105", "3000", "2026", "0912", "0")], ["十", "十二", "一百零五", "三千", "二千零二十六", "零九一二", "零"])

    def test_a_word_that_sounds_different_is_misread(self):
        def words(*pairs):
            return [{"text": text, "sound": sound, "at": number / 2} for number, (text, sound) in enumerate(pairs)]
        script = words(("銀", "yin2"), ("行", "hang2"), ("在", "zai4"), ("左", "zuo3"), ("邊", "bian1"))
        same = words(("銀", "yin2"), ("航", "hang2"), ("再", "zai4"), ("左", "zuo3"), ("邊", "bian5"))
        wrong = words(("銀", "yin2"), ("形", "xing2"), ("在", "zai4"), ("左", "zuo3"), ("邊", "bian1"))
        self.assertEqual(natural_voice.misread({"script": script, "heard": same}), [], "the listener's spelling is not a mistake")
        particle = [words(("慢", "man4"), (one, sound), ("走", "zou3")) for one, sound in (("地", "di4"), ("的", "de5"))]
        self.assertEqual(natural_voice.misread({"script": particle[0], "heard": particle[1]}), [], "three characters are read de")
        found = natural_voice.misread({"script": script, "heard": wrong})
        self.assertEqual([(item["written"], item["heard"], item["after"], item["at"]) for item in found], [("行", "形", "銀", 0.5)])
        self.assertEqual([item["written"] for item in natural_voice.misread({"script": script, "heard": script[:3]})], ["左邊"])
        with self.assertRaises(AgfError):
            natural_voice.misread({"text": "x"})


class PageTests(unittest.TestCase):
    def test_findings_are_grouped_and_taste_comes_first(self):
        found = [{"antipattern": "low-contrast", "name": "Low contrast", "category": "quality", "line": 3, "description": "d"},
                 {"antipattern": "side-tab", "name": "Side tab", "category": "slop", "line": 1, "description": "d"},
                 {"antipattern": "low-contrast", "name": "Low contrast", "category": "quality", "line": 9, "description": "d"}]
        with tempfile.TemporaryDirectory() as folder:
            page = Path(folder) / "a.html"
            page.write_text("<p>x</p>", encoding="utf-8")
            with mock.patch.object(natural.subprocess, "run", return_value=mock.Mock(stdout=json.dumps(found))) as run:
                result = natural.page(argparse.Namespace(file=str(page)))
            self.assertEqual([(item["rule"], item["count"], item["lines"]) for item in result["findings"]], [("Side tab", 1, [1]), ("Low contrast", 2, [3, 9])])
            command = run.call_args[0][0]
            self.assertEqual(command[command.index("--network") + 1], "none")
            with mock.patch.object(natural.subprocess, "run", side_effect=FileNotFoundError):
                self.assertEqual(natural.page(argparse.Namespace(file=str(page)))["_exit_code"], 3)
        with self.assertRaises(AgfError):
            natural.page(argparse.Namespace(file="/no/such/page.html"))


class VoteTests(unittest.TestCase):
    def make(self, folder, count=16):
        pairs = [{"id": f"q{number}", "kind": "text" if number % 2 else "motion", "people": {"text": f"真人{number}"}, "machine": {"text": f"機器{number}</script>"}} for number in range(count)]
        source, page = Path(folder) / "pairs.json", Path(folder) / "vote.html"
        source.write_text(json.dumps(pairs, ensure_ascii=False), encoding="utf-8")
        result = natural_vote.make(argparse.Namespace(pairs=str(source), output=str(page), seed=1, overwrite=False))
        return page.read_text(encoding="utf-8"), json.loads(Path(result["key"]).read_text(encoding="utf-8")), result["key"]

    def test_the_page_does_not_hold_the_answers(self):
        with tempfile.TemporaryDirectory() as folder:
            page, key, _ = self.make(folder)
        data = json.loads(page.split("const DATA=", 1)[1].split(";\n", 1)[0])
        self.assertEqual(set(data["questions"][0]), {"ask", "hint", "sides"})
        self.assertEqual(set(data["questions"][0]["sides"][0]), {"text"})
        self.assertNotIn("機器0</script>", page, "a text cannot end the script")
        self.assertEqual({item["machine"] for item in key["questions"]}, {1, 2})
        for question, answer in zip(data["questions"], key["questions"]):
            self.assertIn("機器", question["sides"][answer["machine"] - 1]["text"])

    def test_each_side_holds_the_machine_equally_often(self):
        with tempfile.TemporaryDirectory() as folder:
            pairs = Path(folder) / "pairs.json"
            pairs.write_text(json.dumps([{"id": f"{kind}{n}", "kind": kind, "people": {"text": "a"}, "machine": {"text": "b"}} for kind in ("text", "voice") for n in range(8)]), encoding="utf-8")
            for seed in range(6):
                output = Path(folder) / f"{seed}.html"
                natural_vote.make(argparse.Namespace(pairs=str(pairs), output=str(output), seed=seed, overwrite=False))
                key = json.loads(output.with_suffix(".key.json").read_text(encoding="utf-8"))["questions"]
                for kind in ("text", "voice"):
                    with self.subTest(seed=seed, kind=kind):
                        self.assertEqual([item["machine"] for item in key if item["kind"] == kind].count(1), 4)

    def test_a_small_probability_is_not_shown_as_zero(self):
        self.assertAlmostEqual(natural_vote._chance(16, 16), 1 / 65536, delta=1e-6)
        self.assertEqual((natural_vote._chance(0, 4), natural_vote._chance(0, 0), natural_vote._chance(3, 4)), (1.0, 1.0, 0.31))

    def test_the_tally_knows_guessing_and_agreement(self):
        with tempfile.TemporaryDirectory() as folder:
            _, key, path = self.make(folder)
            right = "".join(str(item["machine"]) for item in key["questions"])
            wrong = "".join(str(3 - item["machine"]) for item in key["questions"])
            result = natural_vote.tally(argparse.Namespace(key=path, answers=[f"user={key['name']}-{right}", f"other={key['name']}-{right[:15]}0", f"third={key['name']}-{wrong}"]))
            self.assertEqual((result["voters"]["user"]["found_the_machine"], result["voters"]["user"]["by_guessing"]), (16, 1.5e-05))
            self.assertEqual(result["voters"]["other"]["agrees_with_user"], {"same": 15, "of": 15, "counts": True})
            self.assertFalse(result["voters"]["third"]["agrees_with_user"]["counts"])
            for bad in (f"user=0000-{right}", f"user={key['name']}-{right[:3]}", "user"):
                with self.subTest(bad=bad), self.assertRaises(AgfError):
                    natural_vote.tally(argparse.Namespace(key=path, answers=[bad]))


if __name__ == "__main__":
    unittest.main()
