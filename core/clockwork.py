"""One step that is taken again and again, on a thread of its own: every few seconds, and at once when somebody rings.

The background tasks (core/tasks/engine.py) and the routines (core/routines/engine.py) both live by one.
"""
import threading
import traceback


class Clockwork:
    def __init__(self, name: str, step, every: float):
        self._step, self._every, self._bell, self.ended = step, every, threading.Event(), False
        self._thread = threading.Thread(target=self._run, name=name, daemon=True)

    def begin(self) -> None:
        """A second call changes nothing."""
        if self._thread.ident is None:
            self._thread.start()

    def ring(self) -> None:
        """Take the next step now, without waiting for its time."""
        self._bell.set()

    def end(self) -> None:
        """No step after the one that is being taken."""
        self.ended = True
        self._bell.set()

    def gone(self, within: float = 0.0) -> bool:
        """Has it stopped, or does it within so many seconds?"""
        if self._thread.ident is not None:
            self._thread.join(max(within, 0.0))
        return not self._thread.is_alive()

    def _run(self) -> None:
        while not self.ended:
            self._bell.clear()                   # before the step: who rings while it is taken is not forgotten
            try:
                self._step()
            except Exception:                    # noqa: BLE001 - one bad step; the next one may be good
                traceback.print_exc()
            if not self.ended:
                self._bell.wait(self._every)
