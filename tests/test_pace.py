"""core/pace.py and web/pace.js: the end of a sentence is told at once, and not in the middle of one."""
import asyncio
import json
from pathlib import Path
import shutil
import subprocess
import types
import unittest
from unittest import mock

import numpy as np

from core import pace
from tests._main_import import load_main

ROOT = Path(__file__).resolve().parents[1]
B = 1024 / 16000                                  # one block of the microphone
WHOLE = ["Salonu büyüt.", "Evet", "Bugün hava nasıl?", "Projeyi aç", "kitap"]
HALF = ["Önce müziği durdur…", "Işığı kapat ve", "Blender'ı açıp", "eve gelirken", "ÖNCE", "şey", "Ahmet'i ara,", "planı bitirince"]


def talk(p, plan, at=0.0):
    """plan: (level, blocks) pairs; the block numbers at which the sentence was ended."""
    ends, n = [], 0
    for level, blocks in plan:
        for _ in range(blocks):
            if p.block(level, B, at + n * B):
                ends.append(n)
            n += 1
    return ends


class Sentence(unittest.TestCase):
    def test_ended_half_a_second_after_the_last_word(self):
        self.assertEqual(talk(pace.Pace(), [(20, 20), (900, 15), (20, 40)]), [35 + 7])       # 8 blocks = 0.51 s

    def test_silence_a_click_and_a_loud_room_end_nothing(self):
        for plan in ([(20, 200)], [(20, 20), (3000, 2), (20, 60)], [(700, 60), (900, 20), (700, 60)]):
            self.assertEqual(talk(pace.Pace(), plan), [], plan)

    def test_a_breath_is_not_the_end(self):
        self.assertEqual(talk(pace.Pace(), [(20, 20), (900, 15), (20, 6), (900, 10), (20, 30)]), [58])

    def test_words_that_lead_on_leave_it_to_the_server(self):
        for text in HALF:
            self.assertTrue(pace.unfinished(text), text)
        for text in WHOLE + ["", "?"]:
            self.assertFalse(pace.unfinished(text), text)
        p = pace.Pace()
        talk(p, [(20, 20), (900, 15)])
        p.words("Işığı kapat ve")
        self.assertEqual(talk(p, [(20, 40)]), [])

    def test_the_words_of_the_last_sentence_do_not_hold_up_this_one(self):
        p = pace.Pace()
        talk(p, [(20, 20), (900, 15)])
        p.words("kapat ve")
        p.answered(5)
        self.assertEqual(len(talk(p, [(20, 20), (900, 15), (20, 20)], 10)), 1)

    def test_learns_to_wait_for_a_slow_speaker_and_forgets_it_slowly(self):
        p = pace.Pace()
        talk(p, [(20, 20), (900, 15), (20, 12), (900, 10)])
        self.assertEqual((p.pause, p.changed), (0.6, True))
        for _ in range(9):
            talk(p, [(20, 20), (900, 15), (20, 12), (900, 10)])
        self.assertEqual(p.pause, pace.MOST_S)
        for n in range(60):
            talk(p, [(20, 20), (900, 15), (20, 20)], n * 100)
            p.answered(n * 100 + 3)
        self.assertEqual(p.pause, pace.PAUSE_S)

    def test_a_new_sentence_later_is_not_a_cut_one(self):
        p = pace.Pace()
        talk(p, [(20, 20), (900, 15), (20, 40), (900, 10)])
        self.assertEqual(p.pause, pace.PAUSE_S)

    def test_the_time_of_an_answer(self):
        p = pace.Pace()
        self.assertIsNone(p.answered(1))                          # nobody had spoken
        for n in range(3):
            talk(p, [(20, 20), (900, 15), (20, 20)], n * 100)
            self.assertAlmostEqual(p.answered(n * 100 + 34 * B + 0.9), 0.9)
            self.assertIsNone(p.answered(n * 100 + 5))            # only her first sound
        talk(p, [(20, 20), (900, 15), (20, 20)], 900)
        p.worked()
        self.assertIsNone(p.answered(910))                        # a tool's time is not hers
        self.assertIn("0,9 saniyede", p.line())

    def test_a_kept_pause_is_only_ever_a_sane_one(self):
        self.assertEqual([pace.Pace(v).pause for v in (None, "x", 0.1, 0.65, 9)], [0.5, 0.5, 0.5, 0.65, 0.8])


@unittest.skipUnless(shutil.which("node"), "needs node")
class Phone(unittest.TestCase):
    def test_the_phone_judges_alike(self):
        rng = np.random.default_rng(4)
        plan = []
        for _ in range(60):
            plan += [(float(rng.integers(10, 60)), int(rng.integers(3, 30))), (float(rng.integers(300, 3000)), int(rng.integers(1, 25)))]
        js = ("require(process.argv[1]); const {Pace, unfinished} = globalThis.FridayPace; const d = JSON.parse(require('fs').readFileSync(0, 'utf8'));"
              "const p = new Pace(); const ends = []; let n = 0; for (const [l, k] of d.plan) for (let i = 0; i < k; i++) { if (p.block(l, d.b)) ends.push(n); if (n % 97 === 0) p.answered(); n++; }"
              "console.log(JSON.stringify([ends, p.pause, d.texts.map(unfinished)]));")
        r = subprocess.run([shutil.which("node"), "-e", js, str(ROOT / "web/pace.js")], input=json.dumps({"plan": plan, "b": B, "texts": WHOLE + HALF}),
                           capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        p, ends, n = pace.Pace(), [], 0
        for level, blocks in plan:
            for _ in range(blocks):
                if p.block(level, B, n * B):
                    ends.append(n)
                if n % 97 == 0:
                    p.answered(n * B)
                n += 1
        self.assertGreater(len(ends), 5)
        self.assertEqual(json.loads(r.stdout), [ends, p.pause, [False] * len(WHOLE) + [True] * len(HALF)])

    def test_the_page_loads_it_before_the_app(self):
        page = (ROOT / "web/index.html").read_text(encoding="utf-8")
        self.assertLess(page.index("pace.js"), page.index("vault.js"))
        for name in ("sw.js", "denetim.html"):
            self.assertIn("'pace'", (ROOT / "web" / name).read_text(encoding="utf-8"))


class Sending(unittest.TestCase):
    """main.py's way out to the server."""

    def sent(self, plan, quick=True, writing=False, wait=0.05, **state):
        main, out = load_main(), []
        live = main.FridayLive.__new__(main.FridayLive)
        main.types.Blob(data=b'', mime_type='audio/pcm')              # loaded before the clock runs

        async def send(audio=None, audio_stream_end=None):
            out.append("end" if audio_stream_end else "sound")

        async def go():
            live.__dict__.update(dict(_awake=True, _ptt_enabled=False, _ptt_held=False, out_queue=asyncio.Queue(),
                                      session=types.SimpleNamespace(send_realtime_input=send)), **state)
            for level, blocks in plan:
                for _ in range(blocks):
                    live.out_queue.put_nowait({"data": np.full(1024, level, np.int16).tobytes(), "mime_type": "audio/pcm"})
            task = asyncio.create_task(live._send_realtime())
            await asyncio.sleep(wait)
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
        with mock.patch.object(pace, "_one", pace.Pace()), mock.patch.object(main, "get_quick_reply_enabled", lambda: quick), \
                mock.patch.object(main.dictation, "on", lambda: writing):
            asyncio.run(go())
        return out

    TALK = [(20, 20), (900, 15), (20, 20)]

    def test_says_it_right_after_the_block_that_ended_the_sentence(self):
        out = self.sent(self.TALK)
        self.assertEqual((out.count("end"), out.index("end"), out.count("sound")), (1, 43, 55))

    def test_not_when_switched_off_or_only_writing_down(self):
        self.assertNotIn("end", self.sent(self.TALK, quick=False))
        self.assertNotIn("end", self.sent(self.TALK, writing=True))

    def test_letting_go_of_the_key_ends_the_sentence(self):
        said = [(20, 20), (900, 15)]
        self.assertEqual(self.sent(said, wait=0.4, _ptt_enabled=True)[-1], "end")
        self.assertNotIn("end", self.sent(said, wait=0.3))            # a hiccup of the microphone is not
        self.assertEqual(self.sent(said, wait=0.9).count("end"), 1)   # muted
        self.assertNotIn("end", self.sent(said, wait=0.9, _awake=False))


class MicrophoneBuffer(unittest.TestCase):
    def test_never_a_longer_way_than_before(self):
        from core import audio_devices
        import sounddevice as sd
        for low, high, want in ((0.09, 0.18, 0.1), (0.12, 0.24, 0.12), (0.003, 0.01, "high")):
            with mock.patch.object(sd, "query_devices", lambda *_a, low=low, high=high: {"default_low_input_latency": low, "default_high_input_latency": high}, create=True):
                self.assertEqual(audio_devices.mic_latency(None), want)


if __name__ == "__main__":
    unittest.main()
