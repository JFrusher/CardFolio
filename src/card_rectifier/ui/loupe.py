"""Magnifier bubble shown above a handle while it is being placed."""
import cv2
import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QPixmap, QRegion
from PySide6.QtWidgets import QLabel

SIZE = 200  # bubble diameter in screen pixels
MAGNIFICATION = 4  # relative to what the canvas currently shows


def crop_zoom(img_rgb: np.ndarray, x: float, y: float, side: float, size: int = SIZE) -> np.ndarray:
    """`side` x `side` source pixels centred on (x, y), scaled to `size`, with a ring and a crosshair that leaves the centre clear."""
    s = size / side
    m = np.array([[s, 0, size / 2 - s * x], [0, s, size / 2 - s * y]], dtype=np.float32)
    out = cv2.warpAffine(img_rgb, m, (size, size), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=(60, 60, 60))
    c, gap = size // 2, 8
    for p0, p1 in (((0, c), (c - gap, c)), ((c + gap, c), (size, c)), ((c, 0), (c, c - gap)), ((c, c + gap), (c, size))):
        cv2.line(out, p0, p1, (255, 0, 0), 1)
    cv2.circle(out, (c, c), size // 2 - 1, (255, 255, 255), 3)
    cv2.circle(out, (c, c), size // 2 - 3, (0, 0, 0), 1)
    return out


class Loupe(QLabel):
    def __init__(self, parent):
        super().__init__(parent)
        self.setFixedSize(SIZE, SIZE)
        self.setMask(QRegion(0, 0, SIZE, SIZE, QRegion.Ellipse))
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.hide()

    def show_crop(self, crop: np.ndarray, left: int, top: int) -> None:
        crop = np.ascontiguousarray(crop)
        self.setPixmap(QPixmap.fromImage(QImage(crop.data, SIZE, SIZE, 3 * SIZE, QImage.Format_RGB888).copy()))
        self.move(left, top)
        self.show()
        self.raise_()
