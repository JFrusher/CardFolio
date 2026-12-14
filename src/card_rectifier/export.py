"""PNG writer and manifest updates."""
from pathlib import Path

import numpy as np
from PIL import Image

from .ingest import save_manifest
from .pairing import output_name


def export_item(manifest: dict, out_dir: Path, source: str, rectified_rgb: np.ndarray,
                number: int, side: str, sender: str, handles: np.ndarray, rotation: int) -> Path:
    """Write the PNG and record it. Re-exporting a source replaces its previous output."""
    out_dir = Path(out_dir)
    name = output_name(number, side, sender)
    for other, entry in manifest["items"].items():
        if other != source and (entry["card"], entry["side"]) == (number, side):
            raise ValueError(f"Card {number:03d} {side} is already taken by {other}")
    previous = manifest["items"].get(source)
    out_path = out_dir / name
    Image.fromarray(rectified_rgb).save(out_path)
    if previous and previous["output"] != name:
        (out_dir / previous["output"]).unlink(missing_ok=True)
    manifest["items"][source] = {
        "card": number, "side": side, "sender": sender, "rotation": rotation, "handles": np.asarray(handles).round(2).tolist(), "output": name,
    }
    save_manifest(out_dir, manifest)
    return out_path
