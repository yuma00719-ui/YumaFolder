import sys
from pathlib import Path

import pytest
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from capture import capture_book, same_image
from main import main, safe_name
from pdf import build_pdf, content_box, page_files


def make_page(n, size=(200, 300)):
    im = Image.new("RGB", size, "white")
    ImageDraw.Draw(im).rectangle([20 + n * 10, 30, 60 + n * 10, 90], fill="black")
    return im


class FakeKindle:
    """ページ送り後、読み込みに delay 秒かかる画面。"""

    def __init__(self, pages, delay=0.0):
        self.pages, self.delay = pages, delay
        self.now, self.index, self.ready_at = 0.0, 0, 0.0
        self.saved = []

    def grab(self):
        if self.now < self.ready_at:
            return self.pages[self.index - 1]
        return self.pages[self.index]

    def turn(self):
        if self.index < len(self.pages) - 1:
            self.index += 1
            self.ready_at = self.now + self.delay

    def sleep(self, seconds):
        self.now += seconds

    def run(self, **kw):
        options = dict(max_pages=100, timeout=5, settle=0.5)
        options.update(kw)
        return capture_book(self.grab, self.turn,
                            lambda n, im: self.saved.append(im),
                            clock=lambda: self.now, sleep=self.sleep, **options)


@pytest.mark.parametrize("delay", [0.0, 2.0, 4.0])
def test_captures_every_page_once(delay):
    pages = [make_page(n) for n in range(4)]
    kindle = FakeKindle(pages, delay)
    assert kindle.run() == 4
    assert all(same_image(a, b) for a, b in zip(kindle.saved, pages))


def test_max_pages():
    assert FakeKindle([make_page(n) for n in range(4)]).run(max_pages=2) == 2


def test_blank_screen_is_rejected():
    with pytest.raises(RuntimeError):
        FakeKindle([Image.new("RGB", (50, 50), "black")]).run()


def test_build_pdf_with_options(tmp_path):
    folder = tmp_path / "book"
    folder.mkdir()
    for n in range(3):
        make_page(n).save(folder / f"page_{n + 1:04d}.png")
    assert content_box(page_files(folder)) == (20, 30, 81, 91)
    out = tmp_path / "book.pdf"
    assert build_pdf(folder, out, trim=True, grayscale=True, jpeg_quality=85) == 3
    assert out.read_bytes().startswith(b"%PDF")


def test_build_only_cli(tmp_path):
    folder = tmp_path / "本"
    folder.mkdir()
    make_page(0).save(folder / "page_0001.png")
    assert main(["本", "--build-only", "-o", str(tmp_path)]) == 0
    assert (tmp_path / "本.pdf").exists()


def test_safe_name():
    assert safe_name('a/b:c?"') == "a_b_c__"
    assert safe_name(" .. ") == "book"
