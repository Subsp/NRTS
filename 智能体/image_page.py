"""Decode and orient a single still image exactly as the evidence reader does."""
import io
import sys
from PIL import Image, ImageOps
from native_input import read_input

with Image.open(io.BytesIO(read_input())) as src:
    img=ImageOps.exif_transpose(src).convert("RGB")
    if sys.argv[1]=="check":
        print(f"{img.width} {img.height}")
    else:
        img.thumbnail((4096,4096))
        img.save(sys.stdout.buffer,format="PNG")

