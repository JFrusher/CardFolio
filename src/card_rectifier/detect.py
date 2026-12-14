"""Light card on dark table: find the card and estimate 8 handles.

Handles are an (8, 2) float array of full-resolution pixel coordinates, ordered
TL, TR, BR, BL (corners) then top, right, bottom, left (edge midpoints).
"""
import cv2
import numpy as np

WORK_SIZE = 800          # longest side of the detection working copy
MIN_AREA_FRACTION = 0.10  # card must cover at least this much of the frame
MAX_AREA_FRACTION = 0.95  # a "card" spanning the whole frame means nothing was separated
MIN_FILL = 0.85           # contour area / fitted quad area
INSET = 0.1              # fallback box margin


def order_corners(pts: np.ndarray) -> np.ndarray:
    """Order 4 points TL, TR, BR, BL."""
    pts = np.asarray(pts, dtype=np.float32).reshape(4, 2)
    s, d = pts.sum(axis=1), pts[:, 0] - pts[:, 1]
    return np.array([pts[s.argmin()], pts[d.argmax()], pts[s.argmax()], pts[d.argmin()]], dtype=np.float32)


def handles_from_corners(corners: np.ndarray) -> np.ndarray:
    """Corners plus straight-line edge midpoints."""
    c = np.asarray(corners, dtype=np.float64)
    mids = (c + np.roll(c, -1, axis=0)) / 2  # TL-TR, TR-BR, BR-BL, BL-TL
    return np.vstack([c, mids])


def follow_corner(old: np.ndarray, new: np.ndarray) -> np.ndarray:
    """Return `new` with the edge handles of any moved corner carried along.

    Each adjacent edge handle keeps its position (and bend) relative to the edge's corner-to-corner chord,
    via a similarity transform from the old chord to the new one.
    """
    out = np.array(new, dtype=np.float64)
    moved = [c for c in range(4) if not np.array_equal(old[c], new[c])]
    for k in {k for c in moved for k in (c, (c - 1) % 4)}:  # edge k joins corners k and k+1
        a_old, b_old = (complex(*old[i]) for i in (k, (k + 1) % 4))
        a_new, b_new = (complex(*new[i]) for i in (k, (k + 1) % 4))
        if a_old == b_old:
            continue
        e = a_new + (complex(*old[4 + k]) - a_old) * (b_new - a_new) / (b_old - a_old)
        out[4 + k] = (e.real, e.imag)
    return out


def inset_box(width: int, height: int) -> np.ndarray:
    x0, y0, x1, y1 = width * INSET, height * INSET, width * (1 - INSET), height * (1 - INSET)
    return handles_from_corners(np.array([[x0, y0], [x1, y0], [x1, y1], [x0, y1]]))


def detect(img_rgb: np.ndarray) -> np.ndarray:
    h, w = img_rgb.shape[:2]
    scale = WORK_SIZE / max(h, w)
    small = cv2.resize(img_rgb, (round(w * scale), round(h * scale)), interpolation=cv2.INTER_AREA)
    gray = cv2.GaussianBlur(cv2.cvtColor(small, cv2.COLOR_RGB2GRAY), (0, 0), 3)
    _, mask = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (15, 15))
    mask = cv2.morphologyEx(cv2.morphologyEx(mask, cv2.MORPH_CLOSE, k), cv2.MORPH_OPEN, k)

    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not contours:
        return inset_box(w, h)
    cnt = max(contours, key=cv2.contourArea)
    quad = cv2.boxPoints(cv2.minAreaRect(cnt))
    approx = cv2.approxPolyDP(cnt, 0.02 * cv2.arcLength(cnt, True), True)
    if len(approx) == 4:
        quad = approx.reshape(4, 2)

    area = cv2.contourArea(cnt)
    quad_area = cv2.contourArea(quad.astype(np.float32))
    if not MIN_AREA_FRACTION * gray.size <= area <= MAX_AREA_FRACTION * gray.size or quad_area == 0 or area / quad_area < MIN_FILL:
        return inset_box(w, h)
    return handles_from_corners(order_corners(quad) / scale)
