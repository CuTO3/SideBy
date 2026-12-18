"""窗口组合与帧间平滑，只处理已选中的画面。"""

import cv2
import numpy as np


def fit(image: np.ndarray, width: int, height: int) -> np.ndarray:
    """保持纵横比，生成适合 YUV420 的偶数尺寸。"""
    h, w = image.shape[:2]
    scale = min(1, width / w, height / h)
    size = max(2, int(w * scale) // 2 * 2), max(2, int(h * scale) // 2 * 2)
    return image if size == (w, h) else cv2.resize(image, size, interpolation=cv2.INTER_LINEAR)


def compose(images: list[np.ndarray], height: int) -> np.ndarray:
    """两路采用左右或上下布局，三到四路采用两行布局。"""
    width = int(height * 16 / 9) // 2 * 2
    if len(images) == 1:
        return fit(images[0], width, height)
    h = height // 2 * 2
    canvas = np.zeros((h, width, 4), np.uint8)
    stacked = len(images) == 2 and all(im.shape[1] > im.shape[0] * 16 / 9 for im in images)
    cols = 1 if stacked else 2
    rows = (len(images) + cols - 1) // cols
    cell_h, cell_w = h // rows, width // cols
    for i, image in enumerate(images):
        row, col = divmod(i, cols)
        tile = fit(image, cell_w, cell_h)
        th, tw = tile.shape[:2]
        x = col * cell_w + (cell_w - tw) // 2
        if len(images) == 3 and i == 2:
            x = (width - tw) // 2
        y = row * cell_h + (cell_h - th) // 2
        canvas[y : y + th, x : x + tw] = tile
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
