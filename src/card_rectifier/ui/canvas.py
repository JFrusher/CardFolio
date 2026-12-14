"""Zoom/pan view with a card outline and 8 draggable handles."""
import numpy as np
from PySide6.QtCore import QPointF, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QImage, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (QGraphicsEllipseItem, QGraphicsItem, QGraphicsPathItem, QGraphicsScene,
                               QGraphicsView)

from .. import detect

HANDLE_RADIUS = 7
NUDGE = 1.0
NUDGE_FAST = 10.0
ZOOM_STEP = 1.25


class Handle(QGraphicsEllipseItem):
    def __init__(self, index: int, corner: bool, canvas: "Canvas"):
        r = HANDLE_RADIUS
        super().__init__(-r, -r, 2 * r, 2 * r)
        self.index, self.canvas = index, canvas
        self.setBrush(QBrush(QColor("#ffcc00" if corner else "#33ccff")))
        self.setPen(QPen(Qt.black, 1))
        self.setFlags(QGraphicsItem.ItemIsMovable | QGraphicsItem.ItemIsSelectable
                      | QGraphicsItem.ItemSendsGeometryChanges | QGraphicsItem.ItemIgnoresTransformations)
        self.setZValue(2)

    def itemChange(self, change, value):
        if change == QGraphicsItem.ItemPositionHasChanged:
            self.canvas.handle_moved(self.index)
        return super().itemChange(change, value)


class Canvas(QGraphicsView):
    handles_changed = Signal()

    def __init__(self):
        self._scene = QGraphicsScene()  # Python must own it or Qt drops it
        super().__init__(self._scene)
        self.setDragMode(QGraphicsView.ScrollHandDrag)
        self.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)
        self.setBackgroundBrush(QColor("#202020"))
        self._pixmap = self.scene().addPixmap(QPixmap())
        self._outline = QGraphicsPathItem()
        self._outline.setPen(QPen(QColor("#ffcc00"), 0))  # width 0: stays 1px at any zoom
        self._outline.setZValue(1)
        self.scene().addItem(self._outline)
        self._handles = [Handle(i, i < 4, self) for i in range(8)]
        for h in self._handles:
            self.scene().addItem(h)
        self._updating = False
        self._last = None  # handle positions before the current drag step
        self._image_data = None  # keeps the QImage buffer alive

    def set_image(self, img_rgb: np.ndarray) -> None:
        h, w = img_rgb.shape[:2]
        self._image_data = np.ascontiguousarray(img_rgb)
        self._pixmap.setPixmap(QPixmap.fromImage(QImage(self._image_data.data, w, h, 3 * w, QImage.Format_RGB888)))
        self.scene().setSceneRect(self._pixmap.boundingRect())
        self.fitInView(self.sceneRect(), Qt.KeepAspectRatio)

    def set_handles(self, handles: np.ndarray) -> None:
        self._updating = True
        for item, (x, y) in zip(self._handles, handles):
            item.setPos(x, y)
        self._updating = False
        self._last = self.handles()
        self._redraw_outline()

    def handles(self) -> np.ndarray:
        return np.array([[h.pos().x(), h.pos().y()] for h in self._handles])

    def handle_moved(self, index: int) -> None:
        if self._updating:
            return
        if index < 4:  # a corner moved: carry its edge handles along proportionately
            carried = detect.follow_corner(self._last, self.handles())
            self._updating = True
            for item, (x, y) in zip(self._handles[4:], carried[4:]):
                item.setPos(x, y)
            self._updating = False
        self._last = self.handles()
        self._redraw_outline()
        self.handles_changed.emit()

    def _redraw_outline(self) -> None:
        tl, tr, br, bl, t, r, b, l = (QPointF(*p) for p in self.handles())
        def quad(path, ctrl_through, end):
            # control point so the curve passes through the handle (matches warp.py)
            start = path.currentPosition()
            path.quadTo(2 * ctrl_through - (start + end) / 2, end)
        path = QPainterPath(tl)
        quad(path, t, tr)
        quad(path, r, br)
        quad(path, b, bl)
        quad(path, l, tl)
        self._outline.setPath(path)

    def wheelEvent(self, event):
        factor = ZOOM_STEP if event.angleDelta().y() > 0 else 1 / ZOOM_STEP
        self.scale(factor, factor)

    def keyPressEvent(self, event):
        arrows = {Qt.Key_Left: (-1, 0), Qt.Key_Right: (1, 0), Qt.Key_Up: (0, -1), Qt.Key_Down: (0, 1)}
        selected = self.scene().selectedItems()
        if event.key() in arrows and selected:
            step = NUDGE_FAST if event.modifiers() & Qt.ShiftModifier else NUDGE
            dx, dy = arrows[event.key()]
            selected[0].moveBy(dx * step, dy * step)
        else:
            super().keyPressEvent(event)
