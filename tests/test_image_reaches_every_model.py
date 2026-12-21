"""A photo the user gives FRIDAY reaches every rung of the model ladder as a picture.

The bug: file_processor handed a PIL image to gemini.call. The REST models take PIL, but when the ladder
fell through to Live or to the user's provider (FreeLLMAPI …) the picture was dropped without a word and
the model — given only "describe this image" — answered that the photo was black."""
import base64
import io
import unittest
from unittest.mock import patch

from PIL import Image

from core import gemini
from providers.llm_openai import parts_to_openai


def photo(mode="RGB"):
    img = Image.new("RGB", (64, 48), (200, 30, 30))
    if mode == "RGBA":
        img = Image.new("RGBA", (64, 48), (200, 30, 30, 0))       # fully transparent: must not become black
    elif mode == "CMYK":
        img = img.convert("CMYK")
    elif mode == "I;16":
        img = Image.new("I;16", (64, 48), 40000)
    elif mode == "P":
        img = img.convert("P")
    return img


def decoded(part):
    data = part.inline_data.data
    return Image.open(io.BytesIO(data if isinstance(data, bytes) else base64.b64decode(data))).convert("RGB")


class EveryRung(unittest.TestCase):
    def test_openai_shaped_providers_get_the_picture(self):
        content = parts_to_openai(["Bu resmi anlat", photo()])
        self.assertIsInstance(content, list)
        self.assertTrue(any(c.get("type") == "image_url" for c in content))

    def test_live_gets_the_picture(self):
        parts = gemini._to_live_parts(["Bu resmi anlat", photo()])
        self.assertTrue(any("inline_data" in p for p in parts))

    def test_call_turns_pictures_into_parts_before_any_rung(self):
        seen = {}

        def fake_messages(contents, config):
            seen["contents"] = contents
            raise RuntimeError("stop")
        with patch.object(gemini, "_to_openai_messages", side_effect=fake_messages):
            norm = gemini.normalize_media(["anlat", photo()])
        self.assertTrue(gemini.has_image(norm))
        self.assertTrue(all(not gemini._is_pil(x) for x in norm))
        self.assertEqual(norm[0], "anlat")

    def test_awkward_images_keep_their_colours(self):
        for mode, expect in (("RGB", (200, 30, 30)), ("CMYK", (200, 30, 30)), ("P", (200, 30, 30)),
                             ("RGBA", (255, 255, 255))):
            px = decoded(gemini.image_part(photo(mode))).getpixel((32, 24))
            for got, want in zip(px, expect):
                self.assertLess(abs(got - want), 30, f"{mode}: {px}")
        grey = decoded(gemini.image_part(photo("I;16"))).getpixel((32, 24))
        self.assertIsInstance(grey, tuple)

    def test_phone_photo_is_turned_upright_and_big_photos_are_shrunk(self):
        big = Image.new("RGB", (5000, 1000), (10, 120, 200))
        out = decoded(gemini.image_part(big))
        self.assertLessEqual(max(out.size), gemini.MAX_IMAGE_SIDE)
        exif = Image.Exif()
        exif[0x0112] = 6                                       # "rotate 90°" as phones write it
        buf = io.BytesIO()
        Image.new("RGB", (80, 40), (0, 200, 0)).save(buf, "JPEG", exif=exif.tobytes())
        self.assertEqual(decoded(gemini.image_part(Image.open(io.BytesIO(buf.getvalue())))).size, (40, 80))


class FileProcessor(unittest.TestCase):
    def test_a_truly_black_photo_is_called_black_without_asking_a_model(self):
        import tempfile
        from pathlib import Path
        from actions import file_processor as fp
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "kara.jpg"
            Image.new("RGB", (300, 200), (0, 0, 0)).save(p)
            with patch.object(fp.gemini, "call", side_effect=AssertionError("no model needed")):
                out = fp.file_processor({"file_path": str(p), "action": "describe"})
            self.assertIn("gerçekten", out)

    def test_a_normal_photo_goes_to_the_model_as_a_picture(self):
        import tempfile
        from pathlib import Path
        from actions import file_processor as fp
        got = {}

        def fake_call(contents, **kw):
            got["contents"] = contents
            return gemini._Reply("Kırmızı bir kare.")
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "kirmizi.png"
            photo().save(p)
            with patch.object(fp.gemini, "call", side_effect=fake_call):
                out = fp.file_processor({"file_path": str(p), "action": "describe"})
        self.assertIn("Kırmızı", out)
        self.assertTrue(gemini.has_image(got["contents"]))

    def test_the_chat_line_is_for_people(self):
        from actions import file_processor as fp
        line = fp._friendly_line("image", "w4lxG0aJlePXz7S1FsuxcKfb3ePFEy66C-STymBswtrL_vZel0klgkj74OT3vqUgK.jpg", "describe")
        self.assertNotIn("action=", line)
        self.assertIn("fotoğrafa bakıyorum", line)
        self.assertLess(len(line), 80)


if __name__ == "__main__":
    unittest.main()
