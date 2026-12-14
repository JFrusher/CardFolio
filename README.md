# Card Rectifier

Windows desktop tool that flattens iPhone `.heic` wedding card photos and exports `NNN_cover.png` / `NNN_inside.png`.

## Install and run

```
py -3.11 -m venv .venv
.venv\Scripts\activate
pip install -e .
card-rectifier
```

## Use

1. **Input…** (HEIC folder, sorted by filename) and **Output…**. Reopening the same output folder resumes: it jumps to the first photo not yet in `session_manifest.json`.
2. The card is auto-detected. Drag the yellow corner handles and blue edge handles (an edge handle bends that edge). Select a handle and use the arrow keys to nudge it (Shift = 10 px). Mouse wheel zooms, drag the background to pan.
3. Check the rectified preview, the Card number, the Side and the Light level (off/low/medium/high).
4. **Enter** saves and advances. Suggestions run cover, inside, then the next card's cover; change either field before saving.

| Key | Action |
|---|---|
| Enter | Save & next |
| PgUp / PgDn | Previous / next (stepping back shows the saved values for re-export) |
| R | Reset auto-detect |
| F | Flip cover/inside |
| Arrows | Nudge selected handle |

Saving a photo under a name already used by a different photo is refused. Re-saving a photo with a new number or side replaces its old PNG.

## Layout and tests

Non-GUI modules (`ingest`, `detect`, `warp`, `pairing`, `export`) are covered by `pytest` using synthetic images: `pip install -e .[test] && pytest`.

Detection falls back to a centred inset box when no plausible card is found. Edges that stay straight use a perspective homography; bent edges use a Coons-patch grid warp through the edge handles.
