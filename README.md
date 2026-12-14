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
Click **Input…** (the folder of `.heic` photos, sorted by filename, e.g. `20261211_154127575_iOS`, never by file time) and **Output…** (where PNGs and `session_manifest.json` go). Reopening the same output folder resumes at the first photo not yet exported.

### 2. Check the detected card
The card is found automatically. Yellow dots are the corners, blue dots are the edge midpoints. The right-hand pane previews the flattened, lit result.

![Detected card](docs/screenshots/1-detected.png)

### 3. Adjust the handles
- Drag a corner to move it; its two neighbouring blue handles follow proportionately, so you can place all four corners first and only then bend edges.
- Drag a blue edge handle to bend that edge. Straight edges are flattened with a perspective warp, bent ones with a curved warp.
- Click a handle, then use the arrow keys to nudge it (Shift = 10 px).
- Mouse wheel zooms, drag the background to pan.
- While you drag or nudge a handle, a magnifier bubble floats above it (below if there is no room) showing 4x of what is under the point, with a crosshair, so you can place it precisely.
- **Reset (R)** goes back to auto-detect.

![Bent edge](docs/screenshots/2-bent-edge.png)

![Magnifier bubble](docs/screenshots/6-loupe.png)

### 4. Rotate if the photo is sideways
If a card comes out sideways, press **Rotate ⟳ (T)**. The photo turns 90° clockwise and the handles turn with it; press again for 180° or 270°. The rotation is saved with the photo.

![Sideways photo](docs/screenshots/3-sideways-photo.png)

![After rotating](docs/screenshots/4-rotated.png)

### 5. Set card number, side and light
The **Pairing** panel on the right holds the **Assign this photo** box: card number, Cover/Inside, **From** (who sent the card, optional) and the **Light** level (off, low, medium, high). The suggestion runs cover, inside, then the next card's cover; change either before saving (**F** flips the side). The sender is appended to the filename, e.g. `001_cover_Aunt Jo.png`; an inside photo is pre-filled with the sender of its cover. A line under the controls shows the exact filename it will save as. If another photo already holds that card and side (whatever the sender), or the sender has characters Windows does not allow in filenames, it says so in red and **Save & next** is disabled.

### 6. Track progress and pairing
The **Photos** list on the left shows every photo with a thumbnail of its export, its card, side and sender, and green for done, grey for pending. Click any photo to open it. The progress bar shows how many are exported, and the **Cards** table shows each card's cover and inside (sender name, or the photo name when there is none; hover for the filename). A side with no photo is flagged orange, so a missed or mis-numbered photo is easy to spot; click a filled cell to jump to that photo.

![Photos list, pairing panel and card table](docs/screenshots/5-pairing-panel.png)

### 7. Save
**Save & next (Enter)** or the button in the panel writes `NNN_cover[_sender].png` / `NNN_inside[_sender].png` at full resolution and moves on. Saving under a name already used by a different photo is refused. Re-saving a photo with a new number or side replaces its old PNG. **PgUp** steps back to a saved photo with its saved handles, rotation, number and side, so you can fix it and save again.

| Key | Action |
|---|---|
| Enter | Save & next |
| Skip button / PgDn | Next photo without saving |
| PgUp / PgDn | Previous / next |
| T | Rotate 90° clockwise |
| R | Reset auto-detect |
| F | Flip cover/inside |
| Arrows | Nudge selected handle |

## Layout and tests

Non-GUI modules (`ingest`, `detect`, `warp`, `pairing`, `export`) are covered by `pytest` using synthetic images: `pip install -e .[test] && pytest`.

Detection falls back to a centred inset box when no plausible card is found. Edges that stay straight use a perspective homography; bent edges use a Coons-patch grid warp through the edge handles.
