# Card Rectifier

Windows desktop tool that flattens iPhone `.heic` wedding card photos and exports `NNN_cover.png` / `NNN_inside.png`.

## Install and run

```
py -3.11 -m venv .venv
.venv\Scripts\activate
pip install -e .
card-rectifier
```

## How to use

The screenshots use synthetic card photos.

### 1. Open your folders
Click **Input…** (the folder of `.heic` photos, sorted by filename) and **Output…** (where PNGs and `session_manifest.json` go). Reopening the same output folder resumes at the first photo not yet exported.

### 2. Check the detected card
The card is found automatically. Yellow dots are the corners, blue dots are the edge midpoints. The right-hand pane previews the flattened, lit result.

![Detected card](docs/screenshots/1-detected.png)

### 3. Adjust the handles
- Drag a corner to move it; its two neighbouring blue handles follow proportionately, so you can place all four corners first and only then bend edges.
- Drag a blue edge handle to bend that edge. Straight edges are flattened with a perspective warp, bent ones with a curved warp.
- Click a handle, then use the arrow keys to nudge it (Shift = 10 px).
- Mouse wheel zooms, drag the background to pan.
- **Reset (R)** goes back to auto-detect.

![Bent edge](docs/screenshots/2-bent-edge.png)

### 4. Rotate if the photo is sideways
If a card comes out sideways, press **Rotate ⟳ (T)**. The photo turns 90° clockwise and the handles turn with it; press again for 180° or 270°. The rotation is saved with the photo.

![Sideways photo](docs/screenshots/3-sideways-photo.png)

![After rotating](docs/screenshots/4-rotated.png)

### 5. Set card number, side and light
Card number and side are suggested as cover, inside, then the next card's cover. Change either before saving; **Flip side (F)** swaps cover/inside. **Light** sets the lighting touch-up: off, low, medium or high.

### 6. Save
**Save & next (Enter)** writes `NNN_cover.png` / `NNN_inside.png` at full resolution and moves on. Saving under a name already used by a different photo is refused. Re-saving a photo with a new number or side replaces its old PNG. **PgUp** steps back to a saved photo with its saved handles, rotation, number and side, so you can fix it and save again.

| Key | Action |
|---|---|
| Enter | Save & next |
| PgUp / PgDn | Previous / next |
| T | Rotate 90° clockwise |
| R | Reset auto-detect |
| F | Flip cover/inside |
| Arrows | Nudge selected handle |

## Layout and tests

Non-GUI modules (`ingest`, `detect`, `warp`, `pairing`, `export`) are covered by `pytest` using synthetic images: `pip install -e .[test] && pytest`.

Detection falls back to a centred inset box when no plausible card is found. Edges that stay straight use a perspective homography; bent edges use a Coons-patch grid warp through the edge handles.
