"""撮影ループ。画面取得とキー操作は引数で受け取る (OS 非依存)。"""
import time

from PIL import ImageChops

# 差がこの輝度値を超えるピクセルを「変化した」とみなす
_PIXEL_TOLERANCE = 24
# 変化ピクセルの割合がこれ以下なら同じ画面とみなす
_SAME_RATIO = 0.0001


def same_image(a, b):
    if a.size != b.size:
        return False
    diff = ImageChops.difference(a.convert("RGB"), b.convert("RGB")).convert("L")
    changed = sum(diff.histogram()[_PIXEL_TOLERANCE + 1:])
    return changed <= a.width * a.height * _SAME_RATIO


def wait_for_new_page(grab, previous, *, timeout, settle, interval=0.15,
                      clock=time.monotonic, sleep=time.sleep):
    """previous と異なる画面が settle 秒間変化しなくなるまで待って返す。

    timeout 秒たっても previous のままなら None。
    画面が変わったのに安定しない場合は最後の画面を返す。
    """
    start = clock()
    candidate = None
    stable_since = None
    while True:
        sleep(interval)
        image = grab()
        now = clock()
        if previous is not None and same_image(image, previous):
            candidate = None
        elif candidate is not None and same_image(image, candidate):
            if now - stable_since >= settle:
                return image
        else:
            candidate, stable_since = image, now
        if now - start >= timeout:
            return candidate


def capture_book(grab, turn_page, save, *, max_pages, timeout, settle,
                 retries=1, **wait_options):
    """最終ページ (ページ送りしても画面が変わらない) まで撮影し、枚数を返す。"""
    page = wait_for_new_page(grab, None, timeout=timeout, settle=settle, **wait_options)
    if len(set(page.convert("L").getextrema())) == 1:
        raise RuntimeError(
            "画面が単色です。本が表示されていないか、アプリが画面キャプチャを禁止しています。")
    count = 1
    save(count, page)
    while count < max_pages:
        following = None
        for _ in range(retries + 1):
            turn_page()
            following = wait_for_new_page(
                grab, page, timeout=timeout, settle=settle, **wait_options)
            if following is not None:
                break
        if following is None:
            break
        page = following
        count += 1
        save(count, page)
    return count
