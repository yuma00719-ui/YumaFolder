"""Kindle for PC の本を自動で撮影して PDF にする。"""
import argparse
import re
import sys
import time
from pathlib import Path

from capture import capture_book
from pdf import build_pdf, page_files

BASE_DIR = Path(__file__).resolve().parent


class Stopped(Exception):
    pass


def safe_name(title):
    name = re.sub(r'[\\/:*?"<>|\x00-\x1f]', "_", title).strip(" .")
    return name or "book"


def parse_crop(text):
    try:
        values = tuple(int(v) for v in text.split(","))
    except ValueError:
        values = ()
    if len(values) != 4 or min(values) < 0:
        raise argparse.ArgumentTypeError("左,上,右,下 の4つの数値で指定してください (例: 0,60,0,40)")
    return values


def parse_args(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("title", nargs="?", help="PDF のファイル名 (省略すると対話入力)")
    p.add_argument("-d", "--direction", choices=["left", "right"],
                   help="ページ送りの矢印キー。漫画・縦書き=left / 横書き=right")
    p.add_argument("-o", "--output-dir", type=Path, default=BASE_DIR / "output")
    p.add_argument("--crop", type=parse_crop, default=(0, 0, 0, 0),
                   metavar="左,上,右,下", help="撮影時に切り落とすピクセル数")
    p.add_argument("--trim", action="store_true", help="PDF化の際に余白を自動で切り取る")
    p.add_argument("--grayscale", action="store_true", help="白黒にする (容量削減)")
    p.add_argument("--jpeg", type=int, metavar="品質", help="JPEG圧縮する (1-95, 推奨85)")
    p.add_argument("--max-pages", type=int, default=2000)
    p.add_argument("--timeout", type=float, default=5.0,
                   help="ページが変わるのを待つ秒数 (読み込みが遅いときは増やす)")
    p.add_argument("--settle", type=float, default=0.5,
                   help="画面がこの秒数変化しなければ読み込み完了とみなす")
    p.add_argument("--build-only", action="store_true", help="撮影済みの画像から PDF だけ作り直す")
    p.add_argument("--window", help="Kindle が見つからない場合に、ウィンドウ名の一部で指定")
    p.add_argument("--list-windows", action="store_true", help="ウィンドウ一覧を表示")
    return p.parse_args(argv)


def find_kindle(winapi, keyword=None):
    windows = winapi.list_windows()
    if keyword:
        matches = [w for w in windows if keyword.lower() in w[2].lower()]
    else:
        matches = [w for w in windows if w[1].lower() == "kindle.exe"]
    if not matches:
        raise RuntimeError(
            "Kindle のウィンドウが見つかりません。起動して本を開いてください。\n"
            "起動している場合は --list-windows で名前を確認し、--window で指定してください。")
    return matches[0][0]


def bring_to_front(winapi, hwnd, timeout=30):
    """Kindle が最前面になるまで待つ。自動で切り替わらなければ手動クリックを促す。"""
    winapi.focus(hwnd)
    time.sleep(1)
    if not winapi.is_foreground(hwnd):
        print(f"{timeout}秒以内に Kindle のウィンドウをクリックしてください...")
        deadline = time.monotonic() + timeout
        while not winapi.is_foreground(hwnd):
            if time.monotonic() > deadline:
                raise Stopped("Kindle が最前面にならないため中止しました。")
            time.sleep(0.2)
        time.sleep(1)


def run_capture(args, folder):
    import mss
    from PIL import Image
    import winapi

    winapi.set_dpi_aware()
    hwnd = find_kindle(winapi, args.window)

    input("Kindleで最初のページを開き、Enterを押してください (中止は Esc キー長押し) ...")
    bring_to_front(winapi, hwnd)

    def check():
        if winapi.key_pressed(winapi.VK_ESCAPE):
            raise Stopped("Esc キーで中止しました。")
        if not winapi.is_foreground(hwnd):
            raise Stopped("Kindle が最前面でなくなったため中止しました。")

    with mss.mss() as screen:
        def grab():
            check()
            left, top, width, height = winapi.client_rect(hwnd)
            cl, ct, cr, cb = args.crop
            width, height = width - cl - cr, height - ct - cb
            if width <= 0 or height <= 0:
                raise RuntimeError("--crop の値が大きすぎます。")
            shot = screen.grab(
                {"left": left + cl, "top": top + ct, "width": width, "height": height})
            return Image.frombytes("RGB", shot.size, shot.bgra, "raw", "BGRX")

        key = winapi.VK_LEFT if args.direction == "left" else winapi.VK_RIGHT

        def turn_page():
            check()
            winapi.press_key(key)

        def save(number, image):
            image.save(folder / f"page_{number:04d}.png")
            print(f"\r{number} ページ撮影", end="", flush=True)

        # マウスがページ送りボタンやツールバーを表示させないよう、右下隅へ退避
        left, top, width, height = winapi.client_rect(hwnd)
        winapi.move_cursor(left + width - 2, top + height - 2)

        count = capture_book(grab, turn_page, save, max_pages=args.max_pages,
                             timeout=args.timeout, settle=args.settle)
    print(f"\n撮影完了: {count} ページ")


def main(argv=None):
    args = parse_args(argv)

    if args.list_windows:
        import winapi
        for _, process, title in winapi.list_windows():
            print(f"{process}: {title}")
        return 0

    title = safe_name(args.title or input("本のタイトル (PDFのファイル名): "))
    folder = args.output_dir / title
    output = args.output_dir / f"{title}.pdf"
    status = 0

    if not args.build_only:
        if sys.platform != "win32":
            raise RuntimeError("撮影は Windows でのみ実行できます。")
        if page_files(folder):
            raise RuntimeError(
                f"撮影済みの画像があります: {folder}\n"
                "撮り直すなら削除してください。PDF化だけなら --build-only を付けてください。")
        while args.direction is None:
            answer = input("ページ送り [l: 左へ(漫画・縦書き) / r: 右へ(横書き)]: ").strip().lower()
            args.direction = {"l": "left", "r": "right"}.get(answer)
        folder.mkdir(parents=True, exist_ok=True)
        try:
            run_capture(args, folder)
        except (Stopped, KeyboardInterrupt) as e:
            # 途中までの分も PDF にする
            print(f"\n{e or '中止しました。'}")
            status = 1

    count = build_pdf(folder, output, trim=args.trim,
                      grayscale=args.grayscale, jpeg_quality=args.jpeg)
    print(f"PDFを作成しました ({count} ページ): {output}")
    return status


if __name__ == "__main__":
    try:
        sys.exit(main())
    except RuntimeError as e:
        print(f"エラー: {e}", file=sys.stderr)
        sys.exit(1)
