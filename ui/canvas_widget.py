from __future__ import annotations

import math
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QPolygonF,
    QWheelEvent,
)
from PySide6.QtWidgets import (
    QGraphicsItem,
    QGraphicsObject,
    QGraphicsScene,
    QGraphicsView,
    QStyleOptionGraphicsItem,
    QWidget,
)
from shiboken6 import isValid

from core.path_player import PointUV
from models.fixture import Fixture
from models.venue import FixturePlacement, VenueConfig

PX_PER_M = 80.0


class FixtureItem(QGraphicsObject):
    moved = Signal(str, float, float)

    def __init__(self, placement: FixturePlacement, venue: VenueConfig) -> None:
        super().__init__()
        self.placement = placement
        self.venue = venue
        self._updating_pos = False
        self.setFlags(
            QGraphicsItem.GraphicsItemFlag.ItemIsSelectable
            | QGraphicsItem.GraphicsItemFlag.ItemIsMovable
            | QGraphicsItem.GraphicsItemFlag.ItemSendsGeometryChanges
        )
        self.setZValue(10.0)
        self.sync_from_model()

    def sync_from_model(self) -> None:
        self._updating_pos = True
        self.setPos(self.placement.x_m * PX_PER_M, self.placement.y_m * PX_PER_M)
        self._updating_pos = False
        self.update()

    def boundingRect(self) -> QRectF:
        return QRectF(-28, -22, 56, 48)

    def paint(self, painter: QPainter, option: QStyleOptionGraphicsItem, widget: QWidget | None = None) -> None:
        selected = self.isSelected()
        is_floor = self.placement.mount == "floor"
        base_ring = QColor("#2fb675") if is_floor else QColor("#479ffa")
        ring_color = QColor("#e8effc") if selected else base_ring
        fill_color = QColor(self.placement.beam_hex)
        fill_color.setAlpha(210)

        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(ring_color, 2.4 if selected else 1.5))
        painter.setBrush(QBrush(QColor("#1c212c")))
        if is_floor:
            painter.drawRoundedRect(QRectF(-13, -13, 26, 26), 4, 4)
        else:
            painter.drawEllipse(QPointF(0, 0), 14, 14)

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(fill_color))
        painter.drawEllipse(QPointF(0, 0), 6.5, 6.5)

        painter.setPen(QColor("#e5e9f0"))
        font = QFont("Sans Serif", 8)
        font.setBold(selected)
        painter.setFont(font)
        prefix = "⬇" if is_floor else "⬆"
        label = f"{prefix}{self.placement.name}\n@{self.placement.start_address}"
        painter.drawText(QRectF(-38, 14, 76, 28), Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop, label)

    def itemChange(self, change: QGraphicsItem.GraphicsItemChange, value: object) -> object:
        if change == QGraphicsItem.GraphicsItemChange.ItemPositionChange and not self._updating_pos:
            pt = value
            if isinstance(pt, QPointF):
                max_x = self.venue.width_m * PX_PER_M
                max_y = self.venue.depth_m * PX_PER_M
                cx = max(0.0, min(max_x, pt.x()))
                cy = max(0.0, min(max_y, pt.y()))
                self.placement.x_m = round(cx / PX_PER_M, 3)
                self.placement.y_m = round(cy / PX_PER_M, 3)
                self.moved.emit(self.placement.id, self.placement.x_m, self.placement.y_m)
                return QPointF(cx, cy)
        return super().itemChange(change, value)


class StageScene(QGraphicsScene):
    def __init__(self, venue: VenueConfig, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.venue = venue
        self.fixtures_map: dict[str, Fixture] = {}
        self.master_dimmer = 1.0
        self.blackout = False
        self.drawn_points: list[PointUV] = []
        self.path_closed = True
        self.active_paths: list[tuple[list[PointUV], bool]] = []
        self.profile_filter: str | None = None
        self.calibration_marker: PointUV | None = None
        self._bg_pixmap: QPixmap | None = None

    def set_background(self, path: str | None, base_dir: Path) -> None:
        if not path:
            self._bg_pixmap = None
            self.update()
            return
        p = Path(path)
        if not p.is_absolute():
            p = base_dir / p
        pix = QPixmap(str(p))
        self._bg_pixmap = pix if not pix.isNull() else None
        self.update()

    def drawBackground(self, painter: QPainter, rect: QRectF) -> None:
        painter.fillRect(rect, QColor("#111318"))
        w = self.venue.width_m * PX_PER_M
        h = self.venue.depth_m * PX_PER_M
        stage_rect = QRectF(0, 0, w, h)

        painter.fillRect(stage_rect, QColor("#181c25"))
        if self._bg_pixmap is not None:
            painter.setOpacity(0.45)
            painter.drawPixmap(stage_rect.toRect(), self._bg_pixmap)
            painter.setOpacity(1.0)

        grid_pen = QPen(QColor("#232937"), 1.0)
        label_pen = QPen(QColor("#6d768a"), 1.0)
        painter.setFont(QFont("Sans Serif", 8))

        for xm in range(int(math.floor(self.venue.width_m)) + 1):
            x = xm * PX_PER_M
            painter.setPen(grid_pen)
            painter.drawLine(QPointF(x, 0), QPointF(x, h))
            painter.setPen(label_pen)
            painter.drawText(QPointF(x + 3, -6), f"{xm}m")

        for ym in range(int(math.floor(self.venue.depth_m)) + 1):
            y = ym * PX_PER_M
            painter.setPen(grid_pen)
            painter.drawLine(QPointF(0, y), QPointF(w, y))
            if ym > 0:
                painter.setPen(label_pen)
                painter.drawText(QPointF(-28, y + 4), f"{ym}m")

        painter.setPen(QPen(QColor("#395a84"), 1.6))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRect(stage_rect)

        # Canvas (0..1, 0..1) IS strictly the Dancefloor; architectural context sits around its 4 borders
        if self._bg_pixmap is None:
            zfont = QFont("Sans Serif", 11, QFont.Weight.DemiBold)
            painter.setFont(zfont)
            painter.setPen(QColor(255, 255, 255, 28))
            painter.drawText(stage_rect, Qt.AlignmentFlag.AlignCenter, "Танцпол")

            # Subtle center crosshair inside dancefloor
            cx, cy = w * 0.5, h * 0.5
            painter.setPen(QPen(QColor(150, 175, 215, 48), 1.0, Qt.PenStyle.DashLine))
            painter.drawLine(QPointF(cx - 18, cy), QPointF(cx + 18, cy))
            painter.drawLine(QPointF(cx, cy - 18), QPointF(cx, cy + 18))

        # Fixed Aziya Hall perimeter labels + operator booth marker ("Я тут")
        efont = QFont("Sans Serif", 8, QFont.Weight.DemiBold)
        painter.setFont(efont)
        for text, r, color in (
            ("Вход — Выход", QRectF(0, -28, w, 18), "#868fa2"),
            ("Лазер (10 м)", QRectF(0, h + 10, w, 18), "#7bb3ee"),
            ("Леса / Пушки", QRectF(-105, h / 2 - 20, 98, 40), "#868fa2"),
            ("Я тут (Пульт)", QRectF(-105, h - 22, 98, 22), "#6faef2"),
            ("Молодожёны", QRectF(w + 7, h / 2 - 20, 105, 40), "#d2b07c"),
        ):
            painter.setPen(QColor(color))
            painter.drawText(r, Qt.AlignmentFlag.AlignCenter, text)

    def drawForeground(self, painter: QPainter, rect: QRectF) -> None:
        w = self.venue.width_m * PX_PER_M
        h = self.venue.depth_m * PX_PER_M
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        # Independent saved/active group paths
        for pts, closed in self.active_paths:
            if len(pts) < 2:
                continue
            p = QPainterPath(QPointF(pts[0][0] * w, pts[0][1] * h))
            for u, v in pts[1:]:
                p.lineTo(u * w, v * h)
            if closed:
                p.closeSubpath()
            painter.setPen(QPen(QColor(191, 90, 242, 145), 1.8, Qt.PenStyle.DashLine))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawPath(p)

        # Drawn trajectory overlay
        if len(self.drawn_points) >= 2:
            path = QPainterPath(QPointF(self.drawn_points[0][0] * w, self.drawn_points[0][1] * h))
            for u, v in self.drawn_points[1:]:
                path.lineTo(u * w, v * h)
            if self.path_closed:
                path.closeSubpath()
            painter.setPen(QPen(QColor("#bf5af2"), 2.2, Qt.PenStyle.SolidLine))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawPath(path)

        # Calibration corner marker
        if self.calibration_marker is not None:
            cu, cv = self.calibration_marker
            cp = QPointF(cu * w, cv * h)
            painter.setPen(QPen(QColor("#ff375f"), 2.5))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawEllipse(cp, 12.0, 12.0)
            painter.drawLine(QPointF(cp.x() - 16, cp.y()), QPointF(cp.x() + 16, cp.y()))
            painter.drawLine(QPointF(cp.x(), cp.y() - 16), QPointF(cp.x(), cp.y() + 16))

        if self.blackout or self.master_dimmer <= 0.0:
            return

        for pl in self.venue.fixtures:
            if self.profile_filter and pl.profile_file != self.profile_filter:
                continue
            fx = self.fixtures_map.get(pl.id)
            if fx is not None and (
                fx.blanked
                or (
                    fx.shutter is not None
                    and fx.profile.shutter_closed != fx.profile.shutter_open
                    and fx.shutter == fx.profile.shutter_closed
                )
            ):
                continue
            dim_ratio = (fx.dimmer / 255.0) if fx is not None else 1.0
            intensity = dim_ratio * self.master_dimmer
            if intensity <= 0.01:
                continue

            src = QPointF(pl.x_m * PX_PER_M, pl.y_m * PX_PER_M)
            dst = QPointF(pl.target_u * w, pl.target_v * h)
            dx = dst.x() - src.x()
            dy = dst.y() - src.y()
            dist = math.hypot(dx, dy)

            base_color = QColor(pl.beam_hex)
            if dist > 1.0:
                nx, ny = -dy / dist, dx / dist
                spread = 18.0
                cone = QPolygonF([
                    src,
                    QPointF(dst.x() + nx * spread, dst.y() + ny * spread),
                    QPointF(dst.x() - nx * spread, dst.y() - ny * spread),
                ])
                cone_color = QColor(base_color)
                cone_color.setAlpha(int(55 * intensity))
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QBrush(cone_color))
                painter.drawPolygon(cone)

            line_color = QColor(base_color)
            line_color.setAlpha(int(190 * intensity))
            painter.setPen(QPen(line_color, 1.8, Qt.PenStyle.DashLine))
            painter.drawLine(src, dst)

            spot_color = QColor(base_color)
            spot_color.setAlpha(int(180 * intensity))
            painter.setPen(QPen(QColor("#ffffff"), 1.0))
            painter.setBrush(QBrush(spot_color))
            painter.drawEllipse(dst, 7.0, 7.0)


class StageCanvasWidget(QGraphicsView):
    aimChanged = Signal(float, float)
    pathDrawn = Signal(list)
    selectionChangedIds = Signal(list)
    fixtureMoved = Signal(str, float, float)

    def __init__(self, venue: VenueConfig, base_dir: Path, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.stage_scene = StageScene(venue, self)
        self.setScene(self.stage_scene)
        self.venue = venue
        self.base_dir = base_dir
        self.tool_mode = "setup"  # "setup" | "spot" | "draw"
        self._dragging_canvas = False
        self._user_zoomed = False
        self._stroke: list[PointUV] = []
        self._items: dict[str, FixtureItem] = {}

        self.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        self.setViewportUpdateMode(QGraphicsView.ViewportUpdateMode.FullViewportUpdate)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setDragMode(QGraphicsView.DragMode.RubberBandDrag)
        self.setRubberBandSelectionMode(Qt.ItemSelectionMode.IntersectsItemShape)
        self.stage_scene.selectionChanged.connect(self._on_selection_changed)
        self.rebuild_venue()

    @property
    def setup_mode(self) -> bool:
        return self.tool_mode == "setup"

    def set_tool_mode(self, mode: str) -> None:
        self.tool_mode = mode
        movable = mode == "setup"
        for item in self._items.values():
            item.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsMovable, movable)
        self.setDragMode(
            QGraphicsView.DragMode.RubberBandDrag if movable else QGraphicsView.DragMode.NoDrag
        )

    def set_mode(self, setup_mode: bool) -> None:
        self.set_tool_mode("setup" if setup_mode else "spot")

    def set_profile_filter(self, profile_file: str | None) -> None:
        self.stage_scene.profile_filter = profile_file
        for pl in self.venue.fixtures:
            item = self._items.get(pl.id)
            if item is None:
                continue
            visible = (profile_file is None) or (pl.profile_file == profile_file)
            item.setVisible(visible)
            if not visible and item.isSelected():
                item.setSelected(False)
        self.stage_scene.update()

    def rebuild_venue(self) -> None:
        self._items.clear()
        self.stage_scene.blockSignals(True)
        self.stage_scene.clear()
        self.stage_scene.blockSignals(False)
        w = self.venue.width_m * PX_PER_M
        h = self.venue.depth_m * PX_PER_M
        self.stage_scene.setSceneRect(QRectF(-95, -34, w + 190, h + 68))
        self.stage_scene.set_background(self.venue.background_image, self.base_dir)

        pf = self.stage_scene.profile_filter
        for pl in self.venue.fixtures:
            item = FixtureItem(pl, self.venue)
            item.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsMovable, self.setup_mode)
            item.setVisible((pf is None) or (pl.profile_file == pf))
            item.moved.connect(self._on_item_moved)
            self.stage_scene.addItem(item)
            self._items[pl.id] = item
        self.stage_scene.update()
        self._user_zoomed = False
        QTimer.singleShot(0, self.fit_stage)

    def fit_stage(self) -> None:
        if not isValid(self) or not isValid(self.stage_scene):
            return
        w = self.venue.width_m * PX_PER_M
        h = self.venue.depth_m * PX_PER_M
        self.fitInView(QRectF(-112, -36, w + 228, h + 72), Qt.AspectRatioMode.KeepAspectRatio)

    def zoom_by(self, factor: float) -> None:
        cur_scale = self.transform().m11()
        if 0.2 <= cur_scale * factor <= 8.0:
            self._user_zoomed = True
            self.scale(factor, factor)

    def showEvent(self, event) -> None:  # type: ignore[override]
        super().showEvent(event)
        QTimer.singleShot(0, self.fit_stage)

    def resizeEvent(self, event) -> None:  # type: ignore[override]
        super().resizeEvent(event)
        if not self._user_zoomed:
            self.fit_stage()

    def select_fixture_id(self, fixture_id: str | None) -> None:
        self.stage_scene.blockSignals(True)
        for fid, item in self._items.items():
            item.setSelected(fid == fixture_id)
        self.stage_scene.blockSignals(False)
        self.stage_scene.update()

    def selected_ids(self) -> list[str]:
        if not isValid(self.stage_scene):
            return []
        selected = set(self.stage_scene.selectedItems())
        return [fid for fid, item in self._items.items() if item in selected]

    def refresh_items(self) -> None:
        for item in self._items.values():
            item.sync_from_model()
        self.stage_scene.update()

    def _on_item_moved(self, fid: str, xm: float, ym: float) -> None:
        self.stage_scene.update()
        self.fixtureMoved.emit(fid, xm, ym)

    def _on_selection_changed(self) -> None:
        self.selectionChangedIds.emit(self.selected_ids())

    def _view_to_uv(self, view_pos: QPointF) -> PointUV:
        pt = self.mapToScene(view_pos.toPoint())
        w = max(1.0, self.venue.width_m * PX_PER_M)
        h = max(1.0, self.venue.depth_m * PX_PER_M)
        return (max(0.0, min(1.0, pt.x() / w)), max(0.0, min(1.0, pt.y() / h)))

    def mousePressEvent(self, event) -> None:  # type: ignore[override]
        shift_select = bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier)
        if not self.setup_mode and event.button() == Qt.MouseButton.LeftButton:
            if shift_select:
                self.setDragMode(QGraphicsView.DragMode.RubberBandDrag)
                super().mousePressEvent(event)
                return
            item = self.itemAt(event.position().toPoint())
            if not isinstance(item, FixtureItem):
                self._dragging_canvas = True
                u, v = self._view_to_uv(event.position())
                if self.tool_mode == "spot":
                    self.aimChanged.emit(u, v)
                elif self.tool_mode == "draw":
                    self._stroke = [(u, v)]
                    self.stage_scene.drawn_points = list(self._stroke)
                self.stage_scene.update()
                event.accept()
                return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:  # type: ignore[override]
        if self._dragging_canvas and not self.setup_mode:
            u, v = self._view_to_uv(event.position())
            if self.tool_mode == "spot":
                self.aimChanged.emit(u, v)
            elif self.tool_mode == "draw":
                if not self._stroke or math.hypot(u - self._stroke[-1][0], v - self._stroke[-1][1]) >= 0.015:
                    self._stroke.append((u, v))
                    self.stage_scene.drawn_points = list(self._stroke)
            self.stage_scene.update()
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # type: ignore[override]
        if event.button() == Qt.MouseButton.LeftButton and self._dragging_canvas:
            self._dragging_canvas = False
            if self.tool_mode == "draw" and len(self._stroke) >= 2:
                self.pathDrawn.emit(list(self._stroke))
            event.accept()
            return
        super().mouseReleaseEvent(event)
        if not self.setup_mode and self.dragMode() == QGraphicsView.DragMode.RubberBandDrag:
            self.setDragMode(QGraphicsView.DragMode.NoDrag)

    def wheelEvent(self, event: QWheelEvent) -> None:
        factor = 1.2 if event.angleDelta().y() > 0 else 1.0 / 1.2
        self.zoom_by(factor)


class MiniStage2DWidget(QGraphicsView):
    """Компактное живое 2D-превью зала для вкладки «Сцены» (разделяет StageScene без дублирования)."""

    def __init__(self, venue: VenueConfig, stage_scene: StageScene, parent: QWidget | None = None) -> None:
        super().__init__(stage_scene, parent)
        self.venue = venue
        self.stage_scene = stage_scene
        self.setInteractive(False)
        self.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.setViewportUpdateMode(QGraphicsView.ViewportUpdateMode.FullViewportUpdate)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setFrameShape(QGraphicsView.Shape.NoFrame)
        self.setMinimumSize(200, 140)
        self.setBackgroundBrush(QBrush(QColor("#0f1219")))

    def fit_stage(self) -> None:
        if not isValid(self) or not isValid(self.stage_scene):
            return
        w = self.venue.width_m * PX_PER_M
        h = self.venue.depth_m * PX_PER_M
        self.fitInView(QRectF(-112, -36, w + 228, h + 72), Qt.AspectRatioMode.KeepAspectRatio)

    def showEvent(self, event) -> None:  # type: ignore[override]
        super().showEvent(event)
        QTimer.singleShot(0, self.fit_stage)

    def resizeEvent(self, event) -> None:  # type: ignore[override]
        super().resizeEvent(event)
        self.fit_stage()
