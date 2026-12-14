"""HEIC decoding, folder scan and manifest I/O."""
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps
from pillow_heif import register_heif_opener

register_heif_opener()

MANIFEST_NAME = "session_manifest.json"


def scan_folder(folder: Path) -> list[Path]:
    """All .heic files (any case), sorted by filename."""
    return sorted(p for p in Path(folder).iterdir() if p.is_file() and p.suffix.lower() == ".heic")


def load_image(path: Path) -> np.ndarray:
    """Upright RGB uint8 array (EXIF rotation applied)."""
    with Image.open(path) as im:
        return np.asarray(ImageOps.exif_transpose(im).convert("RGB"))


def load_manifest(out_dir: Path) -> dict:
    """Manifest is {"items": {source_filename: {card, side, handles, output}}}."""
    path = Path(out_dir) / MANIFEST_NAME
    if not path.exists():
        return {"items": {}}
    return json.loads(path.read_text(encoding="utf-8"))


def save_manifest(out_dir: Path, manifest: dict) -> None:
    (Path(out_dir) / MANIFEST_NAME).write_text(json.dumps(manifest, indent=2), encoding="utf-8")
