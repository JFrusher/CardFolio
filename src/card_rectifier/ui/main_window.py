"""Main window: queue navigation, handle editing, preview, pairing controls, export."""
from pathlib import Path

import cv2
import numpy as np
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QAction, QBrush, QColor, QIcon, QImage, QKeySequence, QPixmap
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QDockWidget, QFileDialog, QGroupBox, QHBoxLayout, QLabel,
                               QListWidget, QLineEdit, QListWidgetItem, QMainWindow, QMessageBox, QProgressBar, QPushButton,
                               QRadioButton, QSpinBox, QSplitter, QTableWidget, QTableWidgetItem, QToolBar,
                               QVBoxLayout, QWidget)

from .. import detect, export, ingest, pairing, warp
from .canvas import Canvas

PREVIEW_SIZE = 1000  # longest side of the preview source copy
THUMB_SIZE = 56
SAVED = QBrush(QColor("#d8f0d8"))
MISSING = QBrush(QColor("#ffd9a8"))


def to_pixmap(img_rgb: np.ndarray) -> QPixmap:
    img = np.ascontiguousarray(img_rgb)
    h, w = img.shape[:2]
    return QPixmap.fromImage(QImage(img.data, w, h, 3 * w, QImage.Format_RGB888).copy())


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Card Rectifier")
        self.in_dir = self.out_dir = None
        self.files: list[Path] = []
        self.index = 0
        self.manifest = {"items": {}}
        self.raw = self.image = None
        self.rotation = 0  # clockwise quarter turns applied to the loaded photo
        self.preview_scale = 1.0
        self.preview_src = None
        self.placeholder = QIcon(self._blank_thumb())
        self.thumbs: dict[str, QIcon] = {}  # source filename -> thumbnail of its exported PNG

        self.canvas = Canvas()
        self.preview = QLabel("Rectified preview")
        self.preview.setAlignment(Qt.AlignCenter)
        self.preview.setMinimumWidth(300)
        self.status = QLabel()
        split = QSplitter()
        split.addWidget(self.canvas)
        split.addWidget(self.preview)
        split.setStretchFactor(0, 3)
        split.setSizes([900, 500])
        self.setCentralWidget(split)
        self.statusBar().addWidget(self.status)

        self._build_photo_list()
        self._build_pairing_panel()
        self._build_toolbar()

        self._preview_timer = QTimer(singleShot=True, interval=120)
        self._preview_timer.timeout.connect(self.update_preview)
        self.canvas.handles_changed.connect(self._preview_timer.start)
        self.level.currentTextChanged.connect(lambda _: self.update_preview())
        self.card.valueChanged.connect(self.refresh_assignment)
        self.sender.textChanged.connect(self.refresh_assignment)
        for button in self.sides.values():
            button.toggled.connect(self.refresh_assignment)
        self.canvas.setFocus()

    def _build_photo_list(self):
        self.photo_list = QListWidget()
        self.photo_list.setIconSize(QPixmap(THUMB_SIZE, THUMB_SIZE).size())
        self.photo_list.setSelectionMode(QAbstractItemView.SingleSelection)
        self.photo_list.currentRowChanged.connect(self.jump)
        dock = QDockWidget("Photos")
        dock.setWidget(self.photo_list)
        dock.setMinimumWidth(240)
        self.addDockWidget(Qt.LeftDockWidgetArea, dock)

    def _build_pairing_panel(self):
        self.card = QSpinBox()
        self.card.setRange(1, 999)
        self.sides = {side: QRadioButton(side.capitalize()) for side in pairing.SIDES}
        self.sender = QLineEdit()
        self.sender.setPlaceholderText("who sent it (optional)")
        self.level = QComboBox()
        self.level.addItems(list(warp.INTENSITY))
        self.level.setCurrentText("medium")
        self.will_save = QLabel()
        self.will_save.setWordWrap(True)
        self.will_save.setMinimumHeight(48)  # room for the 'already used' line
        self.save_button = QPushButton("Save && next  (Enter)")
        self.save_button.clicked.connect(self.save_and_next)
        self.save_button.setShortcut(QKeySequence(Qt.Key_Return))
        skip = QPushButton("Skip  (PgDn)")
        skip.clicked.connect(lambda: self.go(1))
        self.progress = QProgressBar()

        assign = QGroupBox("Assign this photo")
        form = QVBoxLayout(assign)
        row = QHBoxLayout()
        row.addWidget(QLabel("Card"))
        row.addWidget(self.card)
        for button in self.sides.values():
            row.addWidget(button)
        form.addLayout(row)
        who = QHBoxLayout()
        who.addWidget(QLabel("From"))
        who.addWidget(self.sender)
        form.addLayout(who)
        light = QHBoxLayout()
        light.addWidget(QLabel("Light"))
        light.addWidget(self.level)
        form.addLayout(light)
        form.addWidget(self.will_save)
        buttons = QHBoxLayout()
        buttons.addWidget(self.save_button, 2)
        buttons.addWidget(skip, 1)
        form.addLayout(buttons)

        self.cards = QTableWidget(0, 2)
        self.cards.setHorizontalHeaderLabels(["Cover", "Inside"])
        self.cards.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.cards.setSelectionMode(QAbstractItemView.NoSelection)
        self.cards.horizontalHeader().setStretchLastSection(True)
        self.cards.cellClicked.connect(self._jump_to_cell)

        body = QWidget()
        layout = QVBoxLayout(body)
        layout.addWidget(self.progress)
        layout.addWidget(assign)
        layout.addWidget(QLabel("Cards (click a cell to open that photo)"))
        layout.addWidget(self.cards)
        dock = QDockWidget("Pairing")
        dock.setWidget(body)
        dock.setMinimumWidth(300)
        self.addDockWidget(Qt.RightDockWidgetArea, dock)

    @property
    def side(self) -> str:
        return next(side for side, button in self.sides.items() if button.isChecked())

    def set_side(self, side: str):
        self.sides[side].setChecked(True)

    def _slot_owner(self) -> str | None:
        """Source filename of another photo already saved as this card and side, if any."""
        slot = (self.card.value(), self.side)
        current = self.files[self.index].name
        return next((src for src, e in self.manifest["items"].items() if src != current and (e["card"], e["side"]) == slot), None)

    def refresh_assignment(self):
        """Show the name the photo will be saved under and block it if another photo already holds this card and side."""
        if self.image is None:
            return
        owner = self._slot_owner()
        try:
            name = pairing.output_name(self.card.value(), self.side, self.sender.text())
        except ValueError as e:
            self.will_save.setText(f"<span style='color:#c00'>{e}</span>")
            self.save_button.setEnabled(False)
            return
        self.will_save.setText(f"Will save as <b>{name}</b>" + (f"<br><span style='color:#c00'>Already taken by {owner}</span>" if owner else ""))
        self.save_button.setEnabled(owner is None)

    def refresh_lists(self):
        """Rebuild the photo list, the progress bar and the card/pairing table from the manifest."""
        items = self.manifest["items"]
        self.photo_list.blockSignals(True)
        self.photo_list.clear()
        for f in self.files:
            entry = items.get(f.name)
            row = QListWidgetItem(f"{f.name}\n" + (f"{entry['card']:03d} {entry['side']}" + (f" · {entry['sender']}" if entry["sender"] else "") + "  ✓" if entry else "pending"))
            row.setIcon(self._thumb(f.name, entry["output"]) if entry else self.placeholder)
            if entry:
                row.setBackground(SAVED)
            self.photo_list.addItem(row)
        self.photo_list.setCurrentRow(self.index)
        self.photo_list.blockSignals(False)

        done = sum(f.name in items for f in self.files)
        self.progress.setRange(0, len(self.files))
        self.progress.setValue(done)
        self.progress.setFormat(f"{done} of {len(self.files)} exported")

        slots = {(e["card"], e["side"]): (src, e["sender"]) for src, e in items.items()}
        last = max((c for c, _ in slots), default=0)
        self.cards.setRowCount(last)
        self.cards.setVerticalHeaderLabels([f"{n:03d}" for n in range(1, last + 1)])
        for n in range(1, last + 1):
            for col, side in enumerate(pairing.SIDES):
                src, sender = slots.get((n, side), (None, ""))
                cell = QTableWidgetItem((sender or Path(src).stem) if src else "— missing")  # long timestamp names don't fit
                if src:
                    cell.setToolTip(src)
                else:
                    cell.setBackground(MISSING)
                self.cards.setItem(n - 1, col, cell)

    @staticmethod
    def _blank_thumb() -> QPixmap:
        pix = QPixmap(THUMB_SIZE, THUMB_SIZE)
        pix.fill(QColor("#e4e4e4"))
        return pix

    def _thumb(self, source: str, output: str) -> QIcon:
        if source not in self.thumbs:
            pix = QPixmap(str(self.out_dir / output))
            self.thumbs[source] = QIcon(pix.scaled(THUMB_SIZE, THUMB_SIZE, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        return self.thumbs[source]

    def jump(self, row: int):
        if row >= 0 and row != self.index:
            self.index = row
            self.load_current()

    def _jump_to_cell(self, row: int, col: int):
        src = {(e["card"], e["side"]): s for s, e in self.manifest["items"].items()}.get((row + 1, pairing.SIDES[col]))
        if src:
            self.jump(next(i for i, f in enumerate(self.files) if f.name == src))

    def _build_toolbar(self):
        bar = QToolBar()
        self.addToolBar(bar)
        def act(text, slot, key):
            a = QAction(text, self)
            a.setShortcut(QKeySequence(key))
            a.triggered.connect(slot)
            bar.addAction(a)
        act("Input…", self.choose_input, "Ctrl+O")
        act("Output…", self.choose_output, "Ctrl+Shift+O")
        bar.addSeparator()
        act("◀ Prev (PgUp)", lambda: self.go(-1), "PgUp")
        act("Next ▶ (PgDn)", lambda: self.go(1), "PgDn")
        act("Reset (R)", self.reset_detect, "R")
        act("Rotate ⟳ (T)", self.rotate, "T")
        act("Flip side (F)", self.flip_side, "F")

    # --- folder / queue ---
    def choose_input(self):
        path = QFileDialog.getExistingDirectory(self, "Input folder")
        if path:
            self.in_dir = Path(path)
            self.files = ingest.scan_folder(self.in_dir)
            self._try_start()

    def choose_output(self):
        path = QFileDialog.getExistingDirectory(self, "Output folder")
        if path:
            self.out_dir = Path(path)
            self.manifest = ingest.load_manifest(self.out_dir)
            self._try_start()

    def _try_start(self):
        if self.in_dir and self.out_dir and self.files:
            self.index = next((i for i, f in enumerate(self.files) if f.name not in self.manifest["items"]), 0)
            self.load_current()

    def go(self, step: int):
        if not self.files:
            return
        self.index = min(max(self.index + step, 0), len(self.files) - 1)
        self.load_current()

    def load_current(self):
        path = self.files[self.index]
        self.raw = ingest.load_image(path)
        saved = self.manifest["items"].get(path.name)
        self.rotation = saved["rotation"] if saved else 0
        self._set_image(ingest.rotate_image_cw(self.raw, self.rotation))
        if saved:
            handles, number, side, sender = np.array(saved["handles"]), saved["card"], saved["side"], saved["sender"]
        else:
            handles = detect.detect(self.image)
            previous = self._previous_saved()
            number, side = pairing.suggest_next((previous["card"], previous["side"]) if previous else None)
            sender = previous["sender"] if previous and previous["card"] == number else ""  # inside photo: same sender as its cover
        self.canvas.set_handles(handles)
        self.card.setValue(number)
        self.set_side(side)
        self.sender.setText(sender)
        self.update_preview()
        self.refresh_lists()
        self.refresh_assignment()
        self.status.setText(f"{path.name}  [{self.index + 1}/{len(self.files)}]"
                            + ("  (already exported)" if saved else ""))

    def _set_image(self, image: np.ndarray):
        self.image = image
        self.canvas.set_image(image)
        self.preview_scale = min(1.0, PREVIEW_SIZE / max(image.shape[:2]))
        self.preview_src = self._scaled(image, self.preview_scale)

    def rotate(self):
        """Turn the photo 90 degrees clockwise; the handles turn with it."""
        if self.image is None:
            return
        handles = ingest.rotate_handles_cw(self.canvas.handles(), self.image.shape[0])
        self.rotation = (self.rotation + 1) % 4
        self._set_image(ingest.rotate_image_cw(self.raw, self.rotation))
        self.canvas.set_handles(handles)
        self.update_preview()

    def _previous_saved(self):
        """Manifest entry of the nearest exported item before the current one."""
        for f in reversed(self.files[:self.index]):
            entry = self.manifest["items"].get(f.name)
            if entry:
                return entry
        return None

    @staticmethod
    def _scaled(img: np.ndarray, scale: float) -> np.ndarray:
        if scale == 1.0:
            return img
        return cv2.resize(img, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)

    # --- editing ---
    def reset_detect(self):
        if self.image is not None:
            self.canvas.set_handles(detect.detect(self.image))
            self.update_preview()

    def flip_side(self):
        self.set_side(pairing.flip(self.side))

    def update_preview(self):
        if self.image is None:
            return
        small = warp.rectify(self.preview_src, self.canvas.handles() * self.preview_scale)
        out = warp.gentle_light(small, self.level.currentText())
        self.preview.setPixmap(to_pixmap(out).scaled(self.preview.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation))

    def save_and_next(self):
        if self.image is None or self.out_dir is None:
            return
        handles = self.canvas.handles()
        out = warp.gentle_light(warp.rectify(self.image, handles), self.level.currentText())
        try:
            export.export_item(self.manifest, self.out_dir, self.files[self.index].name, out,
                               self.card.value(), self.side, self.sender.text(), handles, self.rotation)
        except ValueError as e:
            QMessageBox.warning(self, "Cannot save", str(e))
            return
        self.thumbs.pop(self.files[self.index].name, None)  # re-saved photos get a fresh thumbnail
        self.go(1)
