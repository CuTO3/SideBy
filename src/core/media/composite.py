"""窗口组合与帧间平滑，只处理已选中的画面。"""

import cv2
import numpy as np


def fit(image: np.ndarray, width: int, height: int) -> np.ndarray:
    """保持纵横比，生成适合 YUV420 的偶数尺寸。"""
    h, w = image.shape[:2]
    scale = min(1, width / w, height / h)
    size = max(2, int(w * scale) // 2 * 2), max(2, int(h * scale) // 2 * 2)
    return image if size == (w, h) else cv2.resize(image, size, interpolation=cv2.INTER_LINEAR)


def compose(images: list[np.ndarray], height: int, layout) -> np.ndarray:
    """在黑底上按真实桌面位置裁剪并叠放授权窗口。"""
    (left, top, right, bottom), layers = layout
    scale = min(1.0, height / (bottom - top), height * 16 / 9 / (right - left))
    h, w = (max(2, int(length * scale) // 2 * 2) for length in (bottom - top, right - left))
    canvas = np.zeros((h, w, 4), np.uint8)
    for index, (x, y, r, b) in layers:
        image = images[index]
        if r <= x or b <= y or image is None:
            continue
        x0, y0 = max(left, x), max(top, y)
        x1, y1 = min(right, r), min(bottom, b)
        if x1 <= x0 or y1 <= y0:
            continue
        ih, iw = image.shape[:2]
        crop = image[
            int((y0 - y) * ih / (b - y)) : round((y1 - y) * ih / (b - y)),
            int((x0 - x) * iw / (r - x)) : round((x1 - x) * iw / (r - x)),
        ]
        dx, ex = (round((v - left) * w / (right - left)) for v in (x0, x1))
        dy, ey = (round((v - top) * h / (bottom - top)) for v in (y0, y1))
        if ex > dx and ey > dy and crop.size:
            dst = canvas[dy:ey, dx:ex]
            layer = cv2.resize(crop, (ex - dx, ey - dy), interpolation=cv2.INTER_AREA)
            # WGC 的 BGRA 已预乘透明度。透明歌词、圆角等应透出已授权的下层窗口。
            if index == layers[0][0]:
                dst[:] = layer
                continue
            alpha = cv2.extractChannel(layer, 3)
            if cv2.countNonZero(cv2.bitwise_not(alpha)) == 0:
                dst[:] = layer
            else:
                inv = cv2.bitwise_not(alpha)
                cv2.multiply(dst, cv2.merge((inv,) * 4), dst=dst, scale=1 / 255)
                cv2.add(dst, layer, dst=dst)
    return canvas


class Smooth:
    """低帧率输入按相邻两帧取中点，下一次时钟再显示新帧，不额外增加发包数。"""

    def __init__(self):
        self.previous = None
        self.last = None

    def apply(self, current: np.ndarray, now: float, fps: int) -> np.ndarray:
        if current is self.previous:
            return current
        old = self.previous
        gap = now - self.last if self.last is not None else 0
        self.last = now
        self.previous = current
        if old is not None and old.shape == current.shape and 1.6 / fps < gap < 0.16:
            return cv2.addWeighted(old, 0.5, current, 0.5, 0)
        return current
