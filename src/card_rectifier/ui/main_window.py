"""Main window: queue navigation, handle editing, preview, pairing controls, export."""
from pathlib import Path

import cv2
import numpy as np
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QAction, QImage, QKeySequence, QPixmap
from PySide6.QtWidgets import (QComboBox, QFileDialog, QHBoxLayout, QLabel, QMainWindow, QMessageBox,
                               QPushButton, QSpinBox, QSplitter, QToolBar, QWidget)

from .. import detect, export, ingest, pairing, warp
from .canvas import Canvas

PREVIEW_SIZE = 1000  # longest side of the preview source copy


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
        self.image = None
        self.preview_scale = 1.0
        self.preview_src = None

        self.canvas = Canvas()
        self.preview = QLabel("Rectified preview")
        self.preview.setAlignment(Qt.AlignCenter)
        self.preview.setMinimumWidth(300)
        self.status = QLabel()
        split = QSplitter()
        split.addWidget(self.canvas)
        split.addWidget(self.preview)
        split.setStretchFactor(0, 3)
        split.setStretchFactor(1, 2)
        self.setCentralWidget(split)
        self.statusBar().addWidget(self.status)

        self.card = QSpinBox()
        self.card.setRange(1, 999)
        self.side = QPushButton()
        self.side.clicked.connect(self.flip_side)
        self.level = QComboBox()
        self.level.addItems(list(warp.INTENSITY))
        self.level.setCurrentText("medium")
        self._build_toolbar()

        self._preview_timer = QTimer(singleShot=True, interval=120)
        self._preview_timer.timeout.connect(self.update_preview)
        self.canvas.handles_changed.connect(self._preview_timer.start)
        self.level.currentTextChanged.connect(lambda _: self.update_preview())
        self.canvas.setFocus()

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
        act("Save & next (Enter)", self.save_and_next, "Return")
        bar.addSeparator()
        bar.addWidget(QLabel(" Card "))
        bar.addWidget(self.card)
        bar.addWidget(QLabel(" Side (F) "))
        bar.addWidget(self.side)
        act("Flip side", self.flip_side, "F")
        bar.addWidget(QLabel(" Light "))
        bar.addWidget(self.level)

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
        self.image = ingest.load_image(path)
        self.canvas.set_image(self.image)
        h, w = self.image.shape[:2]
        self.preview_scale = min(1.0, PREVIEW_SIZE / max(h, w))
        self.preview_src = self._scaled(self.image, self.preview_scale)

        saved = self.manifest["items"].get(path.name)
        if saved:
            handles, number, side = np.array(saved["handles"]), saved["card"], saved["side"]
        else:
            handles = detect.detect(self.image)
            number, side = pairing.suggest_next(self._previous_saved())
        self.canvas.set_handles(handles)
        self.card.setValue(number)
        self.side.setText(side)
        self.update_preview()
        done = sum(f.name in self.manifest["items"] for f in self.files)
        self.status.setText(f"{path.name}  [{self.index + 1}/{len(self.files)}]  exported {done}"
                            + ("  (already exported)" if saved else ""))

    def _previous_saved(self):
        """(card, side) of the nearest exported item before the current one."""
        for f in reversed(self.files[:self.index]):
            entry = self.manifest["items"].get(f.name)
            if entry:
                return entry["card"], entry["side"]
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
        self.side.setText(pairing.flip(self.side.text()))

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
                               self.card.value(), self.side.text(), handles)
        except ValueError as e:
            QMessageBox.warning(self, "Cannot save", str(e))
            return
        self.go(1)
