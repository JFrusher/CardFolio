"""HEIC decoding, folder scan and manifest I/O."""
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps
from pillow_heif import register_heif_opener

register_heif_opener()

MANIFEST_NAME = "session_manifest.json"


def scan_folder(folder: Path) -> list[Path]:
    """All .heic files (any case), sorted by filename (e.g. 20261211_154127575_iOS), not by file time."""
    return sorted((p for p in Path(folder).iterdir() if p.is_file() and p.suffix.lower() == ".heic"),
                  key=lambda p: p.name.lower())


def load_image(path: Path) -> np.ndarray:
    """Upright RGB uint8 array (EXIF rotation applied)."""
    with Image.open(path) as im:
        return np.asarray(ImageOps.exif_transpose(im).convert("RGB"))


def rotate_image_cw(img: np.ndarray, quarter_turns: int) -> np.ndarray:
    return np.rot90(img, -quarter_turns)


# After a clockwise turn the old BL/TL/TR/BR corners sit at the new TL/TR/BR/BL, and the old left/top/right/bottom edges at the new top/right/bottom/left.
_ROTATED_ORDER = [3, 0, 1, 2, 7, 4, 5, 6]


def rotate_handles_cw(handles: np.ndarray, height: int) -> np.ndarray:
    """Turn (8, 2) handles 90 degrees clockwise with an image of the given pre-rotation height, keeping TL,TR,BR,BL,T,R,B,L order."""
    turned = np.stack([height - handles[:, 1], handles[:, 0]], axis=1)
    return turned[_ROTATED_ORDER]


def load_manifest(out_dir: Path) -> dict:
    """Manifest is {"items": {source_filename: {card, side, handles, output}}}."""
    path = Path(out_dir) / MANIFEST_NAME
    if not path.exists():
        return {"items": {}}
    return json.loads(path.read_text(encoding="utf-8"))


def save_manifest(out_dir: Path, manifest: dict) -> None:
    (Path(out_dir) / MANIFEST_NAME).write_text(json.dumps(manifest, indent=2), encoding="utf-8")
