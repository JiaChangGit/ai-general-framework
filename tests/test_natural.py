"""agf natural: what is counted in texts, animations and narrations, and what the numbers are worth (round 6)."""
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

from agf import natural, natural_motion, natural_score, natural_text, natural_voice, natural_vote
from agf.common import AgfError

EVEN = "首先說明這個方法的用途，接著介紹它的核心步驟。隨後分析常見的錯誤情形，最後整理適合的使用時機。"


class ScoreTests(unittest.TestCase):
    def test_delta_goes_from_one_side_to_the_other(self):
        self.assertEqual(natural_score.delta([3, 4], [1, 2]), 1.0)
        self.assertEqual(natural_score.delta([1, 2], [3, 4]), -1.0)
        self.assertEqual(natural_score.delta([1, 1], [1, 1]), 0.0)
        self.assertEqual(natural_score.separation([3, 1], [1, 3]), 0.5)

    def test_the_score_is_the_share_of_people_who_show_less(self):
        people = [[{"habit": float(value)}] for value in range(100)]
        learned = natural_score.learn(people, [[{"habit": 90.0}], [{"habit": 95.0}]], ["habit"])
        self.assertEqual([natural_score.score([{"habit": value}], learned) for value in (-1.0, 200.0)], [0, 100])
        self.assertAlmostEqual(natural_score.score([{"habit": 50.0}], learned), 50, delta=6)
        self.assertEqual(natural_score.reasons([{"habit": 5.0}], learned), [])
        self.assertEqual(natural_score.reasons([{"habit": 99.0}], learned)[0]["habit"], "habit")

    def test_a_habit_people_have_more_counts_the_other_way(self):
        learned = natural_score.learn([[{"rest": float(value)}] for value in range(50, 100)], [[{"rest": 1.0}], [{"rest": 2.0}]], ["rest"])
        self.assertEqual(natural_score.score([{"rest": 0.0}], learned), 100)
        self.assertEqual(natural_score.score([{"rest": 99.5}], learned), 0)


class TextTests(unittest.TestCase):
    def test_only_running_text_is_read(self):
        page = "<html><head><title>標題</title><style>a{}</style></head><body><nav>選單</nav><h1>大標</h1><p>第一段在這裡。</p><ul><li>一項。</li><li>兩項。</li></ul><table><tr><td>表</td></tr></table><script>var a='字'</script></body></html>"
        self.assertEqual(natural_text.clean(page).split("\n"), ["第一段在這裡。", "一項。", "兩項。"])
        self.assertEqual(natural_text.clean("---\ntitle: x\n---\n# 標題\n- **粗體**的一句。\n```\n程式\n```\n| 表 | 格 |\n"), "粗體的一句。")

    def test_the_numbers_do_not_depend_on_the_length(self):
        """Counted on whole texts, a longer text looked less varied and so more like a person's."""
        random.seed(4)
        signs = [chr(0x4E00 + number) for number in range(400)]
        text = "".join("".join(random.choices(signs, k=random.randint(8, 30))) + "。" for _ in range(200))
        short, long = natural_text.measure(text[:700]), natural_text.measure(text)
        self.assertGreater(len(long), 8)
        self.assertAlmostEqual(short[0]["用詞不重複"], sum(piece["用詞不重複"] for piece in long) / len(long), delta=0.03)

    def test_pieces_end_at_sentences_and_lose_only_a_short_rest(self):
        parts = natural_text.pieces(EVEN * 20)
        self.assertTrue(all(part.rstrip().endswith("。") for part in parts))
        self.assertTrue(all(natural_text.size(part) >= natural_text.LEAST for part in parts))
        self.assertLess(natural_text.size(EVEN * 20) - sum(map(natural_text.size, parts)), natural_text.LEAST)
        self.assertEqual(natural_text.pieces("短。"), ["短。"])

    def run_on(self, text, kind="explain"):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "text.md"
            path.write_text(text, encoding="utf-8")
            result = natural.text(argparse.Namespace(files=[str(path)], kind=kind, limit=12, reference=None))
        return result, result["files"][str(path)]

    def test_a_machine_like_text_warns_and_does_not_fail(self):
        text = ("這不僅是一項技術，更是一種「態度」。它結合了效率、品質、創新與信任，帶來截然新穎的體驗。" + EVEN + "真正的價值並非終點，而是起點。"
                "團隊透過溝通、協作、學習與反思，逐步累積能量，持續朝向目標前進。每個細節都值得「用心」對待，每次嘗試都蘊藏嶄新契機。面對複雜環境，我們需要彈性思維，也需要穩健策略。"
                "唯有兼顧速度、深度、廣度與溫度，才能打造長久優勢。未來的道路或許充滿挑戰，然而堅定信念將指引方向。讓夥伴攜手並肩，共創美好篇章，迎接無限可能。")
        result, found = self.run_on(text)
        self.assertEqual(result["status"], "WARN")
        self.assertNotIn("_exit_code", result, "taste never blocks")
        self.assertIn("不是…而是…", {place["habit"] for place in found["places"]})
        self.assertIn("people_at_90", result["checked"])

    def test_plain_repeating_text_scores_lower(self):
        plain = ("電池怕熱。在大太陽底下充電，電池會老得比較快，放在車子裡也是。所以電池沒電的時候，先把手機拿到涼一點的地方，再充電。\n"
                 "電池用久了，存的電會變少。這是正常的。電池裡的東西每充一次電就少一點點，少到最後，手機用半天就沒電，那時候就該換電池了，換了就好。\n") * 3
        _, found = self.run_on(plain)
        self.assertLess(found["score"], 60)

    def test_a_short_text_gets_places_but_no_score(self):
        _, found = self.run_on("這不是結束，而是開始。")
        self.assertIsNone(found["score"])
        self.assertEqual(found["places"][0]["habit"], "不是…而是…")

    def test_half_width_marks_between_chinese_characters(self):
        result, found = self.run_on("他站起來,走到窗邊。「誰?」她問。版本 1,024 和 a,b 不算,時間 10:30 也不算。她說,“好”,就讀《山海經》,一直讀。")
        self.assertEqual((result["status"], found["half_width_marks"]["count"]), ("WARN", 6))
        self.assertIn("起來,走到", found["half_width_marks"]["places"][0])
        self.assertNotIn("half_width_marks", self.run_on("他站起來，走到窗邊。")[1])

    def test_an_unknown_kind_names_the_known_ones(self):
        with self.assertRaisesRegex(AgfError, "news"):
            self.run_on(EVEN * 10, kind="poem")


class MotionTests(unittest.TestCase):
    @staticmethod
    def moves(starts, lengths):
        return [{"element": str(number), "start": start, "duration": length, "easing": [0.4, 0, 0.2, 1]} for number, (start, length) in enumerate(zip(starts, lengths))]

    def run_on(self, data):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "moves.json"
            path.write_text(json.dumps(data), encoding="utf-8")
            return natural.motion(argparse.Namespace(file=str(path), kind="vector", reference=None))

    def test_even_timing_scores_above_varied_timing(self):
        even = self.run_on({"moves": self.moves([number * 0.2 for number in range(12)], [0.6] * 12)})
        varied = self.run_on({"moves": self.moves([0, 0, 0.1, 0.9, 0.9, 1.0, 2.6, 2.6, 2.7, 4.1, 4.1, 4.3], [0.2, 1.4, 0.3, 0.15, 0.9, 0.5, 2.0, 0.25, 0.4, 1.1, 0.2, 0.7])})
        self.assertGreater(even["score"], varied["score"] + 30)
        self.assertEqual((even["repeated"]["length"]["times"], even["repeated"]["length"]["seconds"]), (12, 0.6))
        self.assertNotIn("同一條快慢曲線的比例", [entry["habit"] for entry in even["why"]], "the curve depends on the tool")

    def test_lottie_keyframes_become_moves(self):
        ease = {"o": {"x": [0.3], "y": [0]}, "i": {"x": [0.7], "y": [1]}}
        keys = [{"t": 0, "s": [0], **ease}, {"t": 30, "s": [100], **ease}, {"t": 45, "s": [100], **ease}, {"t": 60, "s": [0]}]
        moves = natural_motion.from_lottie({"fr": 30, "layers": [{"ty": 4, "ks": {"o": {"a": 1, "k": keys}}}]})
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

    def test_pitch_is_heard_without_octave_mistakes(self):
        for hertz in (80, 110, 200, 330, 420):
            samples = [value for value in tone((hertz, 0.05), rate=8000)]
            with self.subTest(hertz=hertz):
                self.assertAlmostEqual(55 * 2 ** (natural_voice._pitch(samples, 0) / 12), hertz, delta=hertz * 0.02)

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

    def test_the_command_blocks_a_misread_word_and_only_warns_about_habits(self):
        with tempfile.TemporaryDirectory() as folder:
            even = [part for _ in range(12) for part in ((200, 1.0), (0, 0.3))]
            path, heard = self.write(folder, *even), Path(folder) / "heard.json"
            args = argparse.Namespace(file=str(path), script=None, heard=None, limit=20, kind="narration", reference=None)
            found = natural.voice(args)
            self.assertEqual((found["_exit_code"], found["words_checked"]), (0, False))
            self.assertIn(found["status"], ("OK", "WARN"))
            heard.write_text(json.dumps({"script": [{"text": "行", "sound": "hang2"}], "heard": [{"text": "形", "sound": "xing2", "at": 1.0}]}), encoding="utf-8")
            args.heard = str(heard)
            found = natural.voice(args)
            self.assertEqual((found["status"], found["_exit_code"], len(found["misread"])), ("MISREAD", 1, 1))
            self.assertFalse(set(natural_voice.TOOL) & set(natural.reference("voice", "narration")["features"]), "loudness belongs to the recording")

    def test_a_short_sentence_is_still_checked_for_its_words(self):
        with tempfile.TemporaryDirectory() as folder:
            sound, heard = Path(folder) / "s.wav", Path(folder) / "h.json"
            with wave.open(str(sound), "wb") as target:
                target.setnchannels(1), target.setsampwidth(2), target.setframerate(8000)
                target.writeframes(array("h", [3000, -3000] * 8000).tobytes())
            said = {"script": [{"text": "訂", "sound": "ding4"}], "heard": [{"text": "听", "sound": "ting1", "at": 0.1}]}
            for spoken, status in ((said, "MISREAD"), ({**said, "heard": said["script"]}, "OK")):
                heard.write_text(json.dumps(spoken), encoding="utf-8")
                args = argparse.Namespace(file=str(sound), script=None, heard=str(heard), limit=5, kind="narration", reference=None)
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
        pairs = [{"id": f"q{number}", "kind": "text" if number % 2 else "motion", "people": {"text": f"真人{number}", "score": 20}, "machine": {"text": f"機器{number}</script>", "score": 95}} for number in range(count)]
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

    def test_the_tally_knows_guessing_agreement_and_the_score(self):
        with tempfile.TemporaryDirectory() as folder:
            _, key, path = self.make(folder)
            right = "".join(str(item["machine"]) for item in key["questions"])
            wrong = "".join(str(3 - item["machine"]) for item in key["questions"])
            result = natural_vote.tally(argparse.Namespace(key=path, answers=[f"user={key['name']}-{right}", f"other={key['name']}-{right[:15]}0", f"third={key['name']}-{wrong}"]))
            self.assertEqual((result["voters"]["user"]["found_the_machine"], result["voters"]["user"]["by_guessing"]), (16, 1.5e-05))
            self.assertEqual(result["voters"]["other"]["agrees_with_user"], {"same": 15, "of": 15, "counts": True})
            self.assertFalse(result["voters"]["third"]["agrees_with_user"]["counts"])
            self.assertEqual(result["score_agrees_with"]["user"]["same"], 16)
            for bad in (f"user=0000-{right}", f"user={key['name']}-{right[:3]}", "user"):
                with self.subTest(bad=bad), self.assertRaises(AgfError):
                    natural_vote.tally(argparse.Namespace(key=path, answers=[bad]))


class LearnTests(unittest.TestCase):
    """The reference is only as good as its checks: scored works must be unseen, and one source must not decide."""

    def rows(self, kinds=("news", "explain")):
        generator, rows = random.Random(3), []
        signs = [chr(0x4E00 + number) for number in range(600)]
        for kind in kinds:
            for subject in range(14):
                few = generator.sample(signs, 60)
                people = "".join("".join(generator.choices(few, k=generator.randint(3, 26))) + generator.choice("，，。") for _ in range(60)) + "。"
                models = "".join("".join(generator.choices(signs, k=12)) + generator.choice("，，。") for _ in range(60)) + "。"
                rows += [{"kind": kind, "by": by, "pair": f"{kind}{subject}", "text": text} for by, text in (("people", people), (f"lab/model-{subject % 2}", models))]
        return rows

    def run_on(self, rows, old=()):
        with tempfile.TemporaryDirectory() as folder:
            source, output = Path(folder) / "works.jsonl", Path(folder) / "out.json"
            source.write_text("\n".join(json.dumps(row, ensure_ascii=False) for row in rows), encoding="utf-8")
            result = natural.learn(argparse.Namespace(works=str(source), old=list(old), output=str(output), overwrite=False))
            return result, json.loads(output.read_text(encoding="utf-8"))

    def test_real_differences_are_found_and_checked_on_unseen_works(self):
        result, learned = self.run_on(self.rows())
        self.assertIn("用詞不重複", learned["news"]["features"])
        self.assertGreater(learned["news"]["checked"]["unseen_subjects"], 0.9)
        self.assertEqual(set(learned["news"]["checked"]["unseen_models"]), {"model-0", "model-1"})
        self.assertEqual(result["kinds"]["explain"]["people"], 14)

    def test_what_was_learned_can_be_used(self):
        with tempfile.TemporaryDirectory() as folder:
            works, own, text = (Path(folder) / name for name in ("works.jsonl", "own.json", "text.md"))
            rows = self.rows()
            works.write_text("\n".join(json.dumps(row, ensure_ascii=False) for row in rows), encoding="utf-8")
            natural.learn(argparse.Namespace(works=str(works), old=[], output=str(own), overwrite=False))
            marks = []
            for own_work in (True, False):
                text.write_text(next(row["text"] for row in rows if (row["by"] == "people") == own_work and row["kind"] == "news"), encoding="utf-8")
                marks.append(natural.text(argparse.Namespace(files=[str(text)], kind="news", limit=5, reference=str(own)))["files"][str(text)]["score"])
            self.assertLess(marks[0], marks[1])
            own.write_text('{"news": {}}', encoding="utf-8")
            with self.assertRaisesRegex(AgfError, "agf make natural learn"):
                natural.reference("text", "news", str(own))

    def test_a_difference_of_one_kind_only_does_not_count(self):
        rows = self.rows()
        for row in rows:
            if row["kind"] == "news" and row["by"] == "people":
                row["text"] = row["text"].replace("，", "呢，")
        _, learned = self.run_on(rows)
        self.assertLess(learned["news"]["not_counted"]["語氣詞（了、呢、吧）"], -0.9)
        self.assertNotIn("語氣詞（了、呢、吧）", learned["news"]["features"])

    def test_a_single_kind_says_that_nothing_confirms_it(self):
        self.assertIn("note", self.run_on([row for row in self.rows() if row["kind"] == "news"])[0])
        self.assertNotIn("note", self.run_on(self.rows())[0])

    def test_a_difference_only_old_works_show_does_not_count(self):
        self.assertIn("用詞不重複", self.run_on(self.rows(), old=["news"])[1]["news"]["features"])
        self.assertEqual(self.run_on(self.rows(), old=["news", "explain"])[1]["news"]["features"], {})

    def test_too_few_or_broken_rows_are_refused(self):
        for rows in (self.rows()[:12], [{"kind": "news"}], [{"kind": "news", "by": "people", "pair": "x"}], []):
            with self.subTest(rows=len(rows)), self.assertRaises(AgfError):
                self.run_on(rows)


class ReferenceTests(unittest.TestCase):
    def test_the_shipped_reference_holds_numbers_and_no_works(self):
        data = natural.read_json(natural.REFERENCE)
        for part in data.values():
            for kind, learned in part.items():
                with self.subTest(kind=kind):
                    self.assertGreaterEqual(min(learned["people"], learned["models"]), natural.LEAST)
                    self.assertTrue(learned["features"])
                    apart = learned["checked"]["unseen_subjects"]
                    self.assertGreater(apart, 0.5 if kind == "narration" else natural.TRUST, "readings differ too much from reader to reader for a score")
                    piece = {name: usual[2] for name, usual in learned["usual"].items()}
                    self.assertEqual(natural._judge([piece], learned)["score"] is None, apart < natural.TRUST, "no score from a reference that is close to guessing")
        longest = max((len(value) for value in _strings(data)), default=0)
        self.assertLess(longest, 60, "names of habits and models only")


def _strings(value):
    if isinstance(value, dict):
        for key, item in value.items():
            yield key
            yield from _strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from _strings(item)
    elif isinstance(value, str):
        yield value


if __name__ == "__main__":
    unittest.main()
