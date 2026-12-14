"""Handle-driven flattening plus a gentle lighting pass."""
import cv2
import numpy as np

STRAIGHT_TOL = 0.005  # edge midpoint may deviate this fraction of the edge length and still count as straight

TARGET_WHITE = 245.0  # lightness the paper white is nudged toward
MAX_GAIN = 1.15       # never brighten by more than this

# fraction of the full correction applied
INTENSITY = {"off": 0.0, "low": 0.3, "medium": 0.55, "high": 0.8}


def _edge_curves(handles: np.ndarray):
    """Quadratic curves (start, control, end) for top, right, bottom, left, each passing through its midpoint."""
    tl, tr, br, bl, t, r, b, l = np.asarray(handles, dtype=np.float64)
    def curve(a, m, c):
        return a, 2 * m - (a + c) / 2, c
    return curve(tl, t, tr), curve(tr, r, br), curve(bl, b, br), curve(tl, l, bl)


def _is_straight(handles: np.ndarray) -> bool:
    for (a, _, c), m in zip(_edge_curves(handles), handles[4:]):
        mid_dev = np.linalg.norm(m - (a + c) / 2)
        if mid_dev > STRAIGHT_TOL * np.linalg.norm(c - a):
            return False
    return True


def output_size(handles: np.ndarray) -> tuple[int, int]:
    """(width, height) from the longer of each pair of opposite edges, measured along the curves."""
    def length(curve):
        a, ctrl, c = curve
        t = np.linspace(0, 1, 33)[:, None]
        pts = (1 - t) ** 2 * a + 2 * (1 - t) * t * ctrl + t**2 * c
        return np.linalg.norm(np.diff(pts, axis=0), axis=1).sum()
    top, right, bottom, left = map(length, _edge_curves(handles))
    return round(max(top, bottom)), round(max(left, right))


def _coons_maps(handles: np.ndarray, width: int, height: int) -> tuple[np.ndarray, np.ndarray]:
    """Source x/y for every output pixel using a Coons patch bounded by the four curved edges."""
    top, right, bottom, left = _edge_curves(handles)
    tl, tr, br, bl = np.asarray(handles[:4], dtype=np.float32)
    u = np.linspace(0, 1, width, dtype=np.float32)[None, :, None]
    v = np.linspace(0, 1, height, dtype=np.float32)[:, None, None]
    def q(curve, t):
        a, ctrl, c = (np.float32(p) for p in curve)
        return (1 - t) ** 2 * a + 2 * (1 - t) * t * ctrl + t**2 * c
    surf = ((1 - v) * q(top, u) + v * q(bottom, u) + (1 - u) * q(left, v) + u * q(right, v)
            - ((1 - u) * (1 - v) * tl + u * (1 - v) * tr + (1 - u) * v * bl + u * v * br))
    return surf[..., 0], surf[..., 1]


def rectify(img_rgb: np.ndarray, handles: np.ndarray) -> np.ndarray:
    """Flatten the card. Straight edges use a perspective homography, bent edges a curved grid warp."""
    width, height = output_size(handles)
    if width < 2 or height < 2:
        raise ValueError(f"Degenerate handles give output size {width}x{height}")
    if _is_straight(handles):
        dst = np.array([[0, 0], [width, 0], [width, height], [0, height]], dtype=np.float32)
        m = cv2.getPerspectiveTransform(np.asarray(handles[:4], dtype=np.float32), dst)
        return cv2.warpPerspective(img_rgb, m, (width, height), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
    map_x, map_y = _coons_maps(handles, width, height)
    return cv2.remap(img_rgb, map_x, map_y, cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)


def gentle_light(img_rgb: np.ndarray, level: str) -> np.ndarray:
    """Level uneven illumination on lightness only (colour kept) and trim the white point slightly."""
    strength = INTENSITY[level]
    if strength == 0:
        return img_rgb
    lab = cv2.cvtColor(img_rgb, cv2.COLOR_RGB2LAB).astype(np.float32)
    lum = lab[..., 0]
    h, w = lum.shape
    small = cv2.resize(lum, (max(1, w // 8), max(1, h // 8)), interpolation=cv2.INTER_AREA)
    sigma = max(small.shape) / 4  # very large kernel: only slow falloff survives
    bg = cv2.resize(cv2.GaussianBlur(small, (0, 0), sigma), (w, h), interpolation=cv2.INTER_LINEAR)
    leveled = lum * (bg.mean() / np.maximum(bg, 1.0))
    white = np.percentile(leveled, 99.5)
    trimmed = leveled * min(TARGET_WHITE / max(white, 1.0), MAX_GAIN)
    lab[..., 0] = np.clip(lum + strength * (trimmed - lum), 0, 255)
    return cv2.cvtColor(lab.astype(np.uint8), cv2.COLOR_LAB2RGB)
