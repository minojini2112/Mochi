"""Mochi's body: a soft, squishy character drawn live with QPainter.

Everything is procedural (no image files), so each state can blend smoothly
and the character never looks like a looping GIF.
"""
import math
import random

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal, QElapsedTimer
from PySide6.QtGui import (
    QBrush, QColor, QCursor, QPainter, QPainterPath, QPen, QRadialGradient,
)
from PySide6.QtWidgets import QWidget

from mochi import config
from mochi.core.state import MochiState

FPS_MS = 16


def _c(hex_color: str, alpha: int = 255) -> QColor:
    color = QColor(hex_color)
    color.setAlpha(alpha)
    return color


def _lerp(a: float, b: float, k: float) -> float:
    return a + (b - a) * k


class CharacterWidget(QWidget):
    """Paints Mochi and handles click / drag / right-click on the body."""

    clicked = Signal()
    menu_requested = Signal(object)  # global QPoint
    drag_finished = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        size = config.CHARACTER_SIZE + 2 * config.WINDOW_MARGIN
        self.setFixedSize(size, size)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setMouseTracking(True)
        self.setCursor(Qt.PointingHandCursor)

        self.state = MochiState.IDLE
        self.mic_active = False

        self._clock = QElapsedTimer()
        self._clock.start()
        self._state_started = 0.0
        self._next_blink = 2.0
        self._blink_until = 0.0
        self._hover = 0.0          # 0..1 eased hover amount
        self._hovering = False
        self._look = QPointF(0, 0)  # eased eye offset
        self._eye_open = 1.0        # eased eye openness
        self._sparkles = []

        self._press_pos = None
        self._window_start = None
        self._dragging = False

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(FPS_MS)

    # ------------------------------------------------------------------ state
    @property
    def t(self) -> float:
        return self._clock.elapsed() / 1000.0

    @property
    def state_age(self) -> float:
        return self.t - self._state_started

    def set_state(self, state: MochiState) -> None:
        self.state = state
        self._state_started = self.t
        if state == MochiState.SUCCESS:
            self._sparkles = [
                (random.uniform(0, 2 * math.pi), random.uniform(0.75, 1.1), random.uniform(0, 0.4))
                for _ in range(9)
            ]
        self.update()

    def set_mic_active(self, active: bool) -> None:
        self.mic_active = active
        self.update()

    # ---------------------------------------------------------------- ticking
    def _tick(self) -> None:
        t = self.t
        if t > self._next_blink and self.state in (MochiState.IDLE, MochiState.LISTENING,
                                                    MochiState.SPEAKING, MochiState.THINKING):
            self._blink_until = t + 0.13
            self._next_blink = t + random.uniform(2.2, 5.5)
            if random.random() < 0.2:  # occasional double blink
                self._next_blink = t + 0.3

        self._hover = _lerp(self._hover, 1.0 if self._hovering else 0.0, 0.15)

        target = self._look_target()
        self._look = QPointF(_lerp(self._look.x(), target.x(), 0.12),
                             _lerp(self._look.y(), target.y(), 0.12))
        open_target = 0.08 if t < self._blink_until else 1.0
        self._eye_open = _lerp(self._eye_open, open_target, 0.45)
        self.update()

    def _look_target(self) -> QPointF:
        if self.state == MochiState.THINKING:
            return QPointF(5 * math.sin(self.t * 0.9), -5)
        if self.state == MochiState.WORKING:
            return QPointF(3 * math.sin(self.t * 3), 3)
        if self.state in (MochiState.SUCCESS, MochiState.ERROR):
            return QPointF(0, 0)
        # Follow the cursor so Mochi feels aware of the user.
        local = self.mapFromGlobal(QCursor.pos())
        center = QPointF(self.width() / 2, self.height() / 2)
        dx, dy = local.x() - center.x(), local.y() - center.y()
        dist = math.hypot(dx, dy) or 1
        reach = min(1.0, dist / 300.0)
        return QPointF(dx / dist * 5 * reach, dy / dist * 4 * reach)

    # ------------------------------------------------------------------ mouse
    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._press_pos = e.globalPosition().toPoint()
            self._window_start = self.window().pos()
            self._dragging = False
        elif e.button() == Qt.RightButton:
            self.menu_requested.emit(e.globalPosition().toPoint())

    def mouseMoveEvent(self, e):
        if self._press_pos is None:
            return
        delta = e.globalPosition().toPoint() - self._press_pos
        if not self._dragging and delta.manhattanLength() > 5:
            self._dragging = True
            self.setCursor(Qt.ClosedHandCursor)
        if self._dragging:
            self.window().move(self._window_start + delta)

    def mouseReleaseEvent(self, e):
        if e.button() != Qt.LeftButton or self._press_pos is None:
            return
        if self._dragging:
            self.drag_finished.emit()
        else:
            self.clicked.emit()
        self._press_pos = None
        self._dragging = False
        self.setCursor(Qt.PointingHandCursor)

    def enterEvent(self, e):
        self._hovering = True

    def leaveEvent(self, e):
        self._hovering = False

    # ---------------------------------------------------------------- drawing
    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        t, age, s = self.t, self.state_age, self.state

        size = config.CHARACTER_SIZE
        cx = self.width() / 2
        base_y = self.height() / 2 + size * 0.42  # where the body sits

        # Body motion per state: squash/stretch (sx, sy), hop and shake.
        sx = sy = 1.0
        hop = 0.0
        shake = 0.0
        tilt = 0.0
        breathe = math.sin(t * 2.1)
        if s == MochiState.IDLE:
            sy = 1 + 0.03 * breathe
            sx = 1 - 0.02 * breathe
            tilt = 2 * math.sin(t * 0.7)
        elif s == MochiState.LISTENING:
            sy = 1.04 + 0.015 * math.sin(t * 4)
            sx = 0.98
            tilt = -6
        elif s == MochiState.THINKING:
            sy = 1 + 0.02 * breathe
            tilt = 6 * math.sin(t * 1.2)
        elif s == MochiState.SPEAKING:
            b = abs(math.sin(t * 7))
            sy = 1 + 0.035 * b
            sx = 1 - 0.02 * b
            hop = 2 * b
        elif s == MochiState.WORKING:
            b = abs(math.sin(t * 10))
            hop = 4 * b
            sy = 1 - 0.04 * (1 - b)
            sx = 1 + 0.04 * (1 - b)
        elif s == MochiState.SUCCESS:
            phase = (age * 2.4) % 1.0
            hop = 26 * math.sin(phase * math.pi) if age < 1.3 else 3 * abs(math.sin(t * 4))
            squash = max(0.0, 1 - phase * 5) if age < 1.3 else 0
            sy = 1 - 0.12 * squash + 0.05 * math.sin(phase * math.pi)
            sx = 1 + 0.10 * squash
        elif s == MochiState.ERROR:
            decay = max(0.0, 1 - age / 0.9)
            shake = 7 * math.sin(age * 45) * decay
            sy = 0.94
            sx = 1.05

        hover_squish = 0.03 * self._hover
        sx += hover_squish
        sy -= hover_squish * 0.6

        w = size * 0.95 * sx
        h = size * 0.80 * sy
        body = QRectF(cx - w / 2 + shake, base_y - h - hop, w, h)

        self._draw_aura(p, body, t, s)
        self._draw_shadow(p, cx + shake, base_y, w, hop)

        p.save()
        p.translate(body.center().x(), body.bottom())
        p.rotate(tilt * 0.6)
        p.translate(-body.center().x(), -body.bottom())
        self._draw_sprout(p, body, t, s)
        self._draw_body(p, body, s)
        self._draw_face(p, body, t, age, s)
        p.restore()

        self._draw_effects(p, body, t, age, s)
        self._draw_mic_badge(p, t)
        p.end()

    def _draw_shadow(self, p, cx, base_y, w, hop):
        k = max(0.45, 1 - hop / 50)
        p.setPen(Qt.NoPen)
        p.setBrush(_c("#000000", int(38 * k)))
        p.drawEllipse(QPointF(cx, base_y + 3), w * 0.42 * k, 7 * k)

    def _draw_aura(self, p, body, t, s):
        color = {
            MochiState.LISTENING: config.LISTEN_COLOR,
            MochiState.THINKING: config.THINK_COLOR,
            MochiState.WORKING: config.WORK_COLOR,
            MochiState.SUCCESS: config.SUCCESS_COLOR,
            MochiState.ERROR: config.ERROR_COLOR,
        }.get(s)
        if not color:
            return
        pulse = 0.5 + 0.5 * math.sin(t * 3)
        r = max(body.width(), body.height()) * (0.68 + 0.04 * pulse)
        g = QRadialGradient(body.center(), r)
        g.setColorAt(0.55, _c(color, int(70 + 40 * pulse)))
        g.setColorAt(1.0, _c(color, 0))
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(g))
        p.drawEllipse(body.center(), r, r)

    def _body_path(self, r: QRectF) -> QPainterPath:
        """A mochi shape: round dome on top, soft wide bottom."""
        path = QPainterPath()
        l, rt, top, bot = r.left(), r.right(), r.top(), r.bottom()
        cx, w, h = r.center().x(), r.width(), r.height()
        path.moveTo(cx, top)
        path.cubicTo(cx + w * 0.42, top, rt, top + h * 0.38, rt, top + h * 0.68)
        path.cubicTo(rt, bot - h * 0.02, rt - w * 0.18, bot, cx, bot)
        path.cubicTo(l + w * 0.18, bot, l, bot - h * 0.02, l, top + h * 0.68)
        path.cubicTo(l, top + h * 0.38, cx - w * 0.42, top, cx, top)
        return path

    def _draw_body(self, p, r, s):
        path = self._body_path(r)
        g = QRadialGradient(QPointF(r.center().x() - r.width() * 0.18, r.top() + r.height() * 0.3),
                            r.width() * 0.85)
        g.setColorAt(0.0, _c("#FFFFFF"))
        g.setColorAt(0.55, _c(config.BODY_COLOR))
        g.setColorAt(1.0, _c(config.BODY_SHADE))
        p.setBrush(QBrush(g))
        p.setPen(QPen(_c(config.OUTLINE_COLOR), 2.2))
        p.drawPath(path)
        if s == MochiState.ERROR:
            p.setPen(Qt.NoPen)
            p.setBrush(_c(config.ERROR_COLOR, 28))
            p.drawPath(path)
        # glossy highlight
        p.setPen(Qt.NoPen)
        p.setBrush(_c("#FFFFFF", 170))
        p.drawEllipse(QRectF(r.left() + r.width() * 0.2, r.top() + r.height() * 0.12,
                             r.width() * 0.2, r.height() * 0.12))

    def _draw_sprout(self, p, r, t, s):
        """A little leaf on Mochi's head that wiggles with mood."""
        base = QPointF(r.center().x() + r.width() * 0.05, r.top() + 3)
        speed = {MochiState.WORKING: 9, MochiState.SPEAKING: 6, MochiState.SUCCESS: 10}.get(s, 2)
        droop = 25 if s == MochiState.ERROR else 0
        angle = 12 * math.sin(t * speed) + droop
        p.save()
        p.translate(base)
        p.rotate(angle)
        p.setPen(QPen(_c("#6DBE7A"), 2.4, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(0, 0), QPointF(0, -14))
        leaf = QPainterPath()
        leaf.moveTo(0, -12)
        leaf.cubicTo(6, -24, 18, -20, 18, -12)
        leaf.cubicTo(12, -8, 4, -8, 0, -12)
        p.setPen(QPen(_c("#5AAE68"), 1.2))
        p.setBrush(_c("#8FE09C"))
        p.drawPath(leaf)
        p.restore()

    def _draw_face(self, p, r, t, age, s):
        cx = r.center().x()
        eye_y = r.top() + r.height() * 0.50
        gap = r.width() * 0.19
        look = self._look
        eye_r = r.width() * 0.062
        if s == MochiState.LISTENING:
            eye_r *= 1.18
        left = QPointF(cx - gap + look.x(), eye_y + look.y())
        right = QPointF(cx + gap + look.x(), eye_y + look.y())

        # cheeks
        p.setPen(Qt.NoPen)
        blush_alpha = 150 if s in (MochiState.SUCCESS, MochiState.SPEAKING) else 105
        blush_alpha += int(60 * self._hover)
        p.setBrush(_c(config.BLUSH_COLOR, min(255, blush_alpha)))
        for side in (-1, 1):
            p.drawEllipse(QPointF(cx + side * gap * 1.55, eye_y + r.height() * 0.13),
                          r.width() * 0.075, r.height() * 0.045)

        eye_pen = QPen(_c(config.EYE_COLOR), 3.2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        if s == MochiState.SUCCESS or (s == MochiState.IDLE and self._hover > 0.6):
            # happy ^ ^ eyes
            p.setPen(eye_pen)
            p.setBrush(Qt.NoBrush)
            for e in (left, right):
                path = QPainterPath()
                path.moveTo(e.x() - eye_r * 1.1, e.y() + eye_r * 0.4)
                path.quadTo(e.x(), e.y() - eye_r * 1.4, e.x() + eye_r * 1.1, e.y() + eye_r * 0.4)
                p.drawPath(path)
        elif s == MochiState.ERROR:
            # dizzy x x eyes
            p.setPen(eye_pen)
            k = eye_r * 0.85
            for e in (left, right):
                p.drawLine(QPointF(e.x() - k, e.y() - k), QPointF(e.x() + k, e.y() + k))
                p.drawLine(QPointF(e.x() - k, e.y() + k), QPointF(e.x() + k, e.y() - k))
        elif s == MochiState.WORKING:
            # focused > < eyes
            p.setPen(eye_pen)
            k = eye_r * 0.9
            p.drawPolyline([QPointF(left.x() - k, left.y() - k), QPointF(left.x() + k, left.y()),
                            QPointF(left.x() - k, left.y() + k)])
            p.drawPolyline([QPointF(right.x() + k, right.y() - k), QPointF(right.x() - k, right.y()),
                            QPointF(right.x() + k, right.y() + k)])
        else:
            openness = self._eye_open
            if openness < 0.25:
                p.setPen(eye_pen)
                for e in (left, right):
                    p.drawLine(QPointF(e.x() - eye_r, e.y()), QPointF(e.x() + eye_r, e.y()))
            else:
                p.setPen(Qt.NoPen)
                p.setBrush(_c(config.EYE_COLOR))
                for e in (left, right):
                    p.drawEllipse(e, eye_r, eye_r * 1.18 * openness)
                p.setBrush(_c("#FFFFFF"))
                for e in (left, right):
                    p.drawEllipse(QPointF(e.x() + eye_r * 0.35, e.y() - eye_r * 0.45 * openness),
                                  eye_r * 0.36, eye_r * 0.36 * openness)
                    p.drawEllipse(QPointF(e.x() - eye_r * 0.35, e.y() + eye_r * 0.4 * openness),
                                  eye_r * 0.16, eye_r * 0.16 * openness)

        # mouth
        mouth_y = eye_y + r.height() * 0.15
        mx = cx + look.x() * 0.5
        mpen = QPen(_c(config.EYE_COLOR), 2.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        mw = r.width() * 0.07
        if s == MochiState.SPEAKING:
            talk = abs(math.sin(t * 11)) * 0.7 + abs(math.sin(t * 5.3)) * 0.3
            p.setPen(mpen)
            p.setBrush(_c("#C9506E"))
            p.drawEllipse(QPointF(mx, mouth_y + 2), mw * 0.8, 2 + talk * mw * 0.9)
        elif s == MochiState.SUCCESS:
            p.setPen(mpen)
            p.setBrush(_c("#C9506E"))
            path = QPainterPath()
            path.moveTo(mx - mw * 1.2, mouth_y - 1)
            path.quadTo(mx, mouth_y + mw * 2.0, mx + mw * 1.2, mouth_y - 1)
            path.closeSubpath()
            p.drawPath(path)
        elif s == MochiState.ERROR:
            p.setPen(mpen)
            p.setBrush(Qt.NoBrush)
            path = QPainterPath()
            path.moveTo(mx - mw * 1.2, mouth_y + 3)
            for i in range(1, 5):
                path.lineTo(mx - mw * 1.2 + i * mw * 0.6, mouth_y + (3 if i % 2 == 0 else -1))
            p.drawPath(path)
        elif s == MochiState.THINKING:
            p.setPen(mpen)
            p.setBrush(Qt.NoBrush)
            p.drawLine(QPointF(mx - mw * 0.4, mouth_y + 2), QPointF(mx + mw * 0.6, mouth_y + 1))
        elif s == MochiState.LISTENING:
            p.setPen(mpen)
            p.setBrush(_c("#C9506E"))
            p.drawEllipse(QPointF(mx, mouth_y + 2), mw * 0.45, mw * 0.5)
        else:
            # soft "w" cat smile
            p.setPen(mpen)
            p.setBrush(Qt.NoBrush)
            path = QPainterPath()
            path.moveTo(mx - mw, mouth_y)
            path.quadTo(mx - mw * 0.5, mouth_y + mw * 0.9, mx, mouth_y)
            path.quadTo(mx + mw * 0.5, mouth_y + mw * 0.9, mx + mw, mouth_y)
            p.drawPath(path)

    def _draw_effects(self, p, r, t, age, s):
        if s == MochiState.LISTENING:
            # sound rings flowing in toward Mochi
            for i in range(3):
                k = ((t * 0.8) + i / 3) % 1.0
                radius = r.width() * (0.8 - 0.25 * k)
                p.setPen(QPen(_c(config.LISTEN_COLOR, int(200 * k)), 2))
                p.setBrush(Qt.NoBrush)
                p.drawArc(QRectF(r.center().x() - radius, r.center().y() - radius,
                                 radius * 2, radius * 2), 20 * 16, 50 * 16)
                p.drawArc(QRectF(r.center().x() - radius, r.center().y() - radius,
                                 radius * 2, radius * 2), 110 * 16, 50 * 16)
        elif s == MochiState.THINKING:
            # thought bubble with bouncing dots
            bx, by = r.right() - 4, r.top() - 18
            p.setPen(QPen(_c(config.THINK_COLOR), 1.5))
            p.setBrush(_c("#FFFFFF", 235))
            p.drawEllipse(QPointF(r.right() - 14, r.top() + 4), 3, 3)
            p.drawEllipse(QPointF(r.right() - 8, r.top() - 5), 4.5, 4.5)
            p.drawRoundedRect(QRectF(bx - 8, by - 22, 46, 24), 12, 12)
            p.setPen(Qt.NoPen)
            p.setBrush(_c(config.THINK_COLOR))
            for i in range(3):
                bounce = max(0.0, math.sin(t * 6 - i * 0.8)) * 4
                p.drawEllipse(QPointF(bx + 4 + i * 11, by - 10 - bounce), 3.2, 3.2)
        elif s == MochiState.WORKING:
            self._draw_gear(p, QPointF(r.right() + 4, r.top() - 4), 12, t * 220, config.WORK_COLOR)
            self._draw_gear(p, QPointF(r.right() + 20, r.top() + 12), 8, -t * 330, "#FFCF80")
            # sweat drop
            dy = (t * 0.9 % 1.0) * 10
            p.setPen(Qt.NoPen)
            p.setBrush(_c(config.LISTEN_COLOR, int(220 * (1 - dy / 12))))
            drop = QPainterPath()
            x0, y0 = r.left() + r.width() * 0.12, r.top() + r.height() * 0.3 + dy
            drop.moveTo(x0, y0 - 6)
            drop.quadTo(x0 + 5, y0 + 2, x0, y0 + 4)
            drop.quadTo(x0 - 5, y0 + 2, x0, y0 - 6)
            p.drawPath(drop)
        elif s == MochiState.SUCCESS:
            for ang, dist, delay in self._sparkles:
                k = max(0.0, min(1.0, (age - delay) / 1.2))
                if k <= 0 or k >= 1:
                    continue
                rad = r.width() * (0.45 + 0.35 * k) * dist
                pos = QPointF(r.center().x() + math.cos(ang) * rad, r.center().y() + math.sin(ang) * rad)
                self._draw_star(p, pos, 7 * (1 - k * 0.5), _c("#FFD54F", int(255 * (1 - k))), t * 4)
            # check mark bubble
            if age > 0.3:
                c = QPointF(r.right() + 6, r.top() - 2)
                p.setPen(Qt.NoPen)
                p.setBrush(_c(config.SUCCESS_COLOR))
                p.drawEllipse(c, 12, 12)
                p.setPen(QPen(_c("#FFFFFF"), 3, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
                p.drawPolyline([QPointF(c.x() - 5, c.y()), QPointF(c.x() - 1, c.y() + 4),
                                QPointF(c.x() + 6, c.y() - 4)])
        elif s == MochiState.ERROR:
            c = QPointF(r.right() + 6, r.top() - 2)
            p.setPen(Qt.NoPen)
            p.setBrush(_c(config.ERROR_COLOR))
            p.drawEllipse(c, 12, 12)
            p.setPen(QPen(_c("#FFFFFF"), 3, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(QPointF(c.x(), c.y() - 6), QPointF(c.x(), c.y() + 1))
            p.drawPoint(QPointF(c.x(), c.y() + 6))
            # swirl above head
            p.setPen(QPen(_c(config.ERROR_COLOR, 180), 1.8))
            p.setBrush(Qt.NoBrush)
            for i in range(3):
                a = t * 4 + i * 2.1
                pos = QPointF(r.center().x() + math.cos(a) * r.width() * 0.3,
                              r.top() - 6 + math.sin(a) * 5)
                self._draw_star(p, pos, 4, _c("#FFB4B4"), t)

    def _draw_gear(self, p, c, radius, angle, color):
        p.save()
        p.translate(c)
        p.rotate(angle)
        p.setPen(Qt.NoPen)
        p.setBrush(_c(color))
        for i in range(8):
            p.save()
            p.rotate(i * 45)
            p.drawRoundedRect(QRectF(-radius * 0.18, -radius * 1.15, radius * 0.36, radius * 0.5), 1.5, 1.5)
            p.restore()
        p.drawEllipse(QPointF(0, 0), radius * 0.8, radius * 0.8)
        p.setBrush(_c("#FFFFFF"))
        p.drawEllipse(QPointF(0, 0), radius * 0.32, radius * 0.32)
        p.restore()

    def _draw_star(self, p, c, size, color, spin):
        p.save()
        p.translate(c)
        p.rotate(math.degrees(spin) % 360)
        path = QPainterPath()
        for i in range(8):
            rad = size if i % 2 == 0 else size * 0.38
            a = i * math.pi / 4
            pt = QPointF(math.cos(a) * rad, math.sin(a) * rad)
            path.moveTo(pt) if i == 0 else path.lineTo(pt)
        path.closeSubpath()
        p.setPen(Qt.NoPen)
        p.setBrush(color)
        p.drawPath(path)
        p.restore()

    def _draw_mic_badge(self, p, t):
        """Small badge at Mochi's side: grey when the mic is off, glowing when on."""
        size = config.CHARACTER_SIZE
        c = QPointF(self.width() / 2 - size * 0.48, self.height() / 2 + size * 0.34)
        if self.mic_active:
            pulse = 0.5 + 0.5 * math.sin(t * 6)
            p.setPen(Qt.NoPen)
            p.setBrush(_c(config.ERROR_COLOR, int(60 + 80 * pulse)))
            p.drawEllipse(c, 13 + 4 * pulse, 13 + 4 * pulse)
            fill, glyph = _c(config.ERROR_COLOR), _c("#FFFFFF")
        else:
            if self._hover < 0.05:
                return  # keep the desktop clean when idle
            fill = _c("#FFFFFF", int(230 * self._hover))
            glyph = _c("#9A8F99", int(255 * self._hover))
        p.setPen(Qt.NoPen)
        p.setBrush(fill)
        p.drawEllipse(c, 12, 12)
        p.setBrush(glyph)
        p.drawRoundedRect(QRectF(c.x() - 3, c.y() - 7, 6, 10), 3, 3)
        p.setPen(QPen(glyph, 1.6, Qt.SolidLine, Qt.RoundCap))
        p.setBrush(Qt.NoBrush)
        p.drawArc(QRectF(c.x() - 5.5, c.y() - 5, 11, 10), 200 * 16, 140 * 16)
        p.drawLine(QPointF(c.x(), c.y() + 5), QPointF(c.x(), c.y() + 8))
