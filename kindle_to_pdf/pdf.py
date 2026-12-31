"""撮影した PNG を 1 つの PDF にまとめる。"""
import tempfile
from pathlib import Path

import img2pdf
from PIL import Image, ImageChops


def page_files(folder):
    return sorted(Path(folder).glob("page_*.png"))


def content_box(files, tolerance=16):
    """全ページの本文を含む矩形を返す (左上の色を余白の色とみなす)。"""
    boxes = []
    for path in files:
        with Image.open(path) as im:
            rgb = im.convert("RGB")
        background = Image.new("RGB", rgb.size, rgb.getpixel((0, 0)))
        diff = ImageChops.difference(rgb, background).convert("L")
        box = diff.point(lambda v: 255 if v > tolerance else 0).getbbox()
        if box:
            boxes.append(box)
    if not boxes:
        return None
    left, top, right, bottom = zip(*boxes)
    return min(left), min(top), max(right), max(bottom)


def build_pdf(folder, output, *, trim=False, grayscale=False, jpeg_quality=None):
    files = page_files(folder)
    if not files:
        raise RuntimeError(f"画像がありません: {folder}")
    box = content_box(files) if trim else None
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory() as tmp:
        sources = files
        if box or grayscale or jpeg_quality:
            sources = []
            for path in files:
                with Image.open(path) as im:
                    page = im.convert("L" if grayscale else "RGB")
                if box:
                    page = page.crop(box)
                if jpeg_quality:
                    target = Path(tmp) / f"{path.stem}.jpg"
                    page.save(target, quality=jpeg_quality)
                else:
                    target = Path(tmp) / path.name
                    page.save(target)
                sources.append(target)
        data = img2pdf.convert([str(p) for p in sources])

    output.write_bytes(data)
    return len(files)
