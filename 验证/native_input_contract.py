"""Actual helper process checks: binary file input is independent of stdin encoding."""
import io
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]


class NativeInputTests(unittest.TestCase):
    def test_png_check_and_render_use_exact_snapshot_bytes(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "private-input.bin"
            Image.new("RGB", (60, 48), "red").save(source, format="PNG")
            script = ROOT / "智能体/image_page.py"
            base = [sys.executable, "-B", str(script)]
            # .NET Framework's text stdin can emit a BOM. The new native-file
            # path deliberately never consumes or strips bytes from that pipe.
            checked = subprocess.run([*base, "check", "--input-file", str(source)], input=b"\xef\xbb\xbfnot-an-image",
                                     capture_output=True, check=True, timeout=20)
            self.assertEqual(checked.stdout.decode().strip(), "60 48")
            rendered = subprocess.run([*base, "render", "--input-file", str(source)], input=b"\xff\xfe",
                                      capture_output=True, check=True, timeout=20)
            with Image.open(io.BytesIO(rendered.stdout)) as result:
                self.assertEqual(result.size, (60, 48))
                self.assertEqual(result.getpixel((0, 0)), (255, 0, 0))
            legacy = subprocess.run([*base, "check"], input=source.read_bytes(), capture_output=True, check=True, timeout=20)
            self.assertEqual(legacy.stdout.decode().strip(), "60 48")


if __name__ == "__main__":
    unittest.main()
