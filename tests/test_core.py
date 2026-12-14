import cv2
import numpy as np
import pytest
from PIL import Image

from card_rectifier import detect, export, ingest, pairing, warp


def table_with_card(corners, size=(1200, 900), card=(225, 215, 195), table=(25, 25, 30)):
    img = np.full((size[1], size[0], 3), table, np.uint8)
    cv2.fillPoly(img, [np.array(corners, np.int32)], card)
    return img


def test_detect_finds_skewed_card():
    corners = [(250, 150), (950, 200), (900, 750), (200, 700)]
    h = detect.detect(table_with_card(corners))
    assert np.abs(h[:4] - np.array(corners)).max() < 15
    assert np.abs(h[4] - (h[0] + h[1]) / 2).max() < 1e-6  # top midpoint


def test_detect_falls_back_to_inset_on_blank_table():
    h = detect.detect(np.full((900, 1200, 3), 30, np.uint8))
    assert np.allclose(h, detect.inset_box(1200, 900))


def test_rectify_straight_edges_recovers_card():
    corners = [(250, 150), (950, 200), (900, 750), (200, 700)]
    img = table_with_card(corners)
    out = warp.rectify(img, detect.handles_from_corners(np.array(corners, float)))
    assert out.shape[0] > 500 and out.shape[1] > 600
    inner = out[10:-10, 10:-10]
    assert np.abs(inner.astype(int) - (225, 215, 195)).max() < 6  # no table leaking in


def test_rectify_bent_edge_uses_curved_warp():
    corners = np.array([(100, 100), (700, 100), (700, 500), (100, 500)], float)
    h = detect.handles_from_corners(corners)
    h[4] += (0, -30)  # pull top edge up
    assert not warp._is_straight(h)
    img = np.zeros((600, 800, 3), np.uint8)
    # card boundary follows the quadratic top edge so it fills the output exactly
    pts = [(x, 100 - 30 * 2 * t * (1 - t) * 2) for t, x in zip(np.linspace(0, 1, 50), np.linspace(100, 700, 50))]
    cv2.fillPoly(img, [np.array(pts + [(700, 500), (100, 500)], np.int32)], (200, 200, 200))
    out = warp.rectify(img, h)
    assert out[5:-5, 5:-5].min() > 190


def test_gentle_light_levels_gradient_and_keeps_hue():
    base = np.empty((400, 600, 3), np.uint8)
    base[:] = (220, 200, 170)
    ramp = np.linspace(0.6, 1.0, 600)[None, :, None]
    shaded = (base * ramp).astype(np.uint8)
    out = warp.gentle_light(shaded, "medium")
    spread = lambda a: a[:, -50:].mean() - a[:, :50].mean()
    assert spread(out.astype(float)) < spread(shaded.astype(float))
    r, g, b = out.reshape(-1, 3).mean(axis=0)
    assert r > g > b  # warm tone preserved
    assert np.array_equal(warp.gentle_light(shaded, "off"), shaded)


def test_pairing_sequence():
    seq, prev = [], None
    for _ in range(4):
        prev = pairing.suggest_next(prev)
        seq.append(prev)
    assert seq == [(1, "cover"), (1, "inside"), (2, "cover"), (2, "inside")]
    assert pairing.output_name(2, "inside") == "002_inside.png"
    with pytest.raises(ValueError):
        pairing.output_name(1, "back")


def test_scan_and_load_heic_rotation(tmp_path):
    for name in ("b.HEIC", "a.heic", "c.jpg"):
        (tmp_path / name).touch()
    assert [p.name for p in ingest.scan_folder(tmp_path)] == ["a.heic", "b.HEIC"]
    im = Image.new("RGB", (40, 20), (255, 0, 0))
    exif = Image.Exif()
    exif[0x0112] = 6  # rotate 90 CW on display
    im.save(tmp_path / "a.heic", exif=exif.tobytes())
    assert ingest.load_image(tmp_path / "a.heic").shape[:2] == (40, 20)  # (h, w) after the 90 degree turn


def test_export_updates_manifest_and_replaces_renamed_output(tmp_path):
    manifest = ingest.load_manifest(tmp_path)
    assert manifest == {"items": {}}
    img = np.full((10, 20, 3), 128, np.uint8)
    handles = detect.inset_box(100, 100)
    export.export_item(manifest, tmp_path, "a.heic", img, 1, "cover", "", handles, 0)
    export.export_item(manifest, tmp_path, "a.heic", img, 1, "inside", "", handles, 0)
    assert not (tmp_path / "001_cover.png").exists() and (tmp_path / "001_inside.png").exists()
    assert ingest.load_manifest(tmp_path)["items"]["a.heic"]["output"] == "001_inside.png"
    with pytest.raises(ValueError, match="already taken"):
        export.export_item(manifest, tmp_path, "b.heic", img, 1, "inside", "", handles, 0)


def test_rotate_handles_keep_order_and_follow_image():
    img = np.zeros((20, 40, 3), np.uint8)
    h = detect.inset_box(40, 20)
    r = ingest.rotate_handles_cw(h, 20)
    c = r[:4]
    assert ingest.rotate_image_cw(img, 1).shape[:2] == (40, 20)
    assert (c[0] < c[2]).all() and c[1][0] > c[0][0] and c[1][1] == c[0][1] and c[3][0] == c[0][0]  # still TL,TR,BR,BL
    assert np.allclose(r[4], (c[0] + c[1]) / 2) and np.allclose(r[7], (c[0] + c[3]) / 2)  # top, left edge mids
    # old top edge is now the right edge
    assert np.allclose(r[5], [20 - h[4][1], h[4][0]])


def test_follow_corner_keeps_edge_handles_proportional():
    old = detect.handles_from_corners(np.array([(0, 0), (100, 0), (100, 50), (0, 50)], float))
    old[4] += (0, -10)  # bent top edge
    new = old.copy()
    new[1] = (200, 0)  # drag TR right: chord doubles in length
    out = detect.follow_corner(old, new)
    assert np.allclose(out[4], (100, -20))  # top handle slides to the new middle and the bend scales
    assert np.allclose(out[5], ((200 + 100) / 2, 25))  # right edge handle stays mid-edge
    assert np.array_equal(out[6:], old[6:])  # untouched edges stay put
    assert np.array_equal(detect.follow_corner(old, old.copy()), old)


def test_loupe_crop_is_centred_on_the_point():
    from card_rectifier.ui.loupe import crop_zoom
    img = np.zeros((100, 100, 3), np.uint8)
    img[48:52, 48:52] = (0, 255, 0)  # 4 px green square at (50, 50)
    out = crop_zoom(img, 50, 50, side=20, size=200)
    assert out.shape == (200, 200, 3)
    assert tuple(out[105, 105]) == (0, 255, 0)  # inside the zoomed square, off the crosshair axes
    far = crop_zoom(img, 0, 0, side=20, size=200)  # near the image edge: padded, no crash
    assert far.shape == (200, 200, 3)


def test_sender_is_appended_to_filename_and_validated():
    assert pairing.output_name(2, "cover", "Aunt Jo") == "002_cover_Aunt Jo.png"
    assert pairing.output_name(2, "cover") == "002_cover.png"
    for bad in ("a/b", 'x"y', "trail.", " lead", "q?"):
        with pytest.raises(ValueError):
            pairing.output_name(1, "cover", bad)


def test_export_with_sender_renames_and_blocks_same_slot(tmp_path):
    manifest = ingest.load_manifest(tmp_path)
    img, handles = np.full((10, 20, 3), 128, np.uint8), detect.inset_box(100, 100)
    export.export_item(manifest, tmp_path, "a.heic", img, 1, "cover", "", handles, 0)
    export.export_item(manifest, tmp_path, "a.heic", img, 1, "cover", "Sam", handles, 0)  # re-save with a sender
    assert [p.name for p in tmp_path.glob("*.png")] == ["001_cover_Sam.png"]
    assert manifest["items"]["a.heic"]["sender"] == "Sam"
    with pytest.raises(ValueError, match="already taken"):  # same slot, different sender still clashes
        export.export_item(manifest, tmp_path, "b.heic", img, 1, "cover", "Kim", handles, 0)


def test_scan_sorts_by_filename_not_file_time(tmp_path):
    import os
    names = ["20261211_154127575_iOS.HEIC", "20261211_090000000_iOS.HEIC", "20261210_235959999_iOS.heic"]
    for i, n in enumerate(names):
        f = tmp_path / n
        f.touch()
        os.utime(f, (1000 - i, 1000 - i))  # file times run opposite to the names
    assert [p.name for p in ingest.scan_folder(tmp_path)] == sorted(names, key=str.lower)
    assert ingest.scan_folder(tmp_path)[0].name == "20261210_235959999_iOS.heic"
