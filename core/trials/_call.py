"""A pretend WhatsApp call line and a pretend live voice, for the trial and the tests."""
from __future__ import annotations

import asyncio
import queue


class FakeLine:
    def __init__(self, phase="", name="", **more):
        self.phase, self.name, self.more, self.did = phase, name, more, []
        self.sound: queue.Queue = queue.Queue()
        self.after_dial = ["dialing", "dialing", "talking"]
        self.mic = 0

    def done(self, what):
        return what in self.did

    def prepare(self, open_chrome=True):
        self.did.append("prepare")

    def open_chat(self, name, phone=""):
        self.did.append(f"open {name}")
        return name

    def read(self):
        return {"group": ""}

    def look(self):
        if self.phase == "dialing" and self.after_dial:
            self.phase = self.after_dial.pop(0)
        return {"phase": self.phase, "name": self.name, **self.more, "page": {"mic": self.mic, "sound": "running", "left": 0}}

    def press(self, what, title=""):
        self.did.append(what)
        self.title = title or getattr(self, "title", "")
        self.mic = 1
        self.phase = {"answer": "talking", "join": "talking", "dial": "dialing"}.get(what, "")
        return {"ok": True}

    def order(self, cmd, **kw):
        self.did.append(cmd)
        return [{"armed": True}]

    def leave(self):
        self.did.append("leave")

    def mute(self, on):
        self.did.append(f"mute {on}")


def voice(script):
    """A live voice that plays the script once somebody speaks to it; what it was told is in .told."""
    class Voice:
        told: list = []
        systems: list = []

        def __init__(self, system):
            self.systems.append(system)
            self.go = asyncio.Event()

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return None

        async def hear(self, pcm):
            self.told.append(("pcm", len(pcm)))

        async def tell(self, text):
            self.told.append(("text", text))
            self.go.set()

        async def answer(self, ident, name, result):
            self.told.append((name, result))

        async def events(self):
            await self.go.wait()
            for e in script:
                if callable(e):
                    e()
                    await asyncio.sleep(0.05)
                    continue
                yield e
            await asyncio.sleep(30)
    Voice.told, Voice.systems = [], []
    return Voice
