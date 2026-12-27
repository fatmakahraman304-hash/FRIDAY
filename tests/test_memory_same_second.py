"""Two changes of one fact within a second: the later words must win when the devices are brought together."""
import unittest

from core import sync_hub
from memory import memory_manager as mm


class SameSecond(unittest.TestCase):
    def test_the_later_words_win_the_merge(self):
        first, second = {}, {}
        mm._recursive_update(first, {"notes": {"yapılacak: süt": {"value": "açık"}}})
        second = {"notes": {k: dict(v) for k, v in first["notes"].items()}}
        mm._recursive_update(second, {"notes": {"yapılacak: süt": {"value": "açık; önemli"}}})
        self.assertGreater(second["notes"]["yapılacak: süt"]["updated"], first["notes"]["yapılacak: süt"]["updated"])
        for a, b in ((first, second), (second, first)):
            self.assertEqual(sync_hub.merge_memory(a, b)["notes"]["yapılacak: süt"]["value"], "açık; önemli")


if __name__ == "__main__":
    unittest.main()
