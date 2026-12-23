"""The small conversation panel that pops out when the user clicks Mochi."""
from PySide6.QtCore import QPoint, Qt, QTimer, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QFrame, QGraphicsDropShadowEffect, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QScrollArea, QSizePolicy, QVBoxLayout, QWidget,
)

from mochi import config
from mochi.core.state import STATUS_TEXT, MochiState

STYLE = f"""
#card {{
    background: #FFFBFA;
    border: 1px solid #F3DCD7;
    border-radius: 18px;
}}
#title {{ font: 600 14px "Segoe UI"; color: #3B2F3A; }}
#status {{ font: 11px "Segoe UI"; color: #9A8F99; }}
#close {{
    border: none; background: transparent; color: #B7A9B4; font: 15px "Segoe UI";
}}
#close:hover {{ color: {config.ACCENT_COLOR}; }}
QScrollArea, #messages {{ background: transparent; border: none; }}
QScrollBar:vertical {{ width: 6px; background: transparent; }}
QScrollBar::handle:vertical {{ background: #EBD6D2; border-radius: 3px; min-height: 20px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}
#bubbleMochi {{
    background: #FFFFFF; border: 1px solid #F3DCD7; border-radius: 14px;
    border-top-left-radius: 4px; padding: 8px 11px; color: #3B2F3A; font: 13px "Segoe UI";
}}
#bubbleUser {{
    background: {config.ACCENT_COLOR}; border-radius: 14px; border-top-right-radius: 4px;
    padding: 8px 11px; color: white; font: 13px "Segoe UI";
}}
#input {{
    background: #FFFFFF; border: 1px solid #F0D4CF; border-radius: 17px;
    padding: 7px 12px; font: 13px "Segoe UI"; color: #3B2F3A;
}}
#input:focus {{ border-color: {config.ACCENT_COLOR}; }}
#round {{
    border: none; border-radius: 17px; min-width: 34px; max-width: 34px;
    min-height: 34px; max-height: 34px; font: 15px "Segoe UI Emoji";
    background: #FBEAE7; color: #3B2F3A;
}}
#round:hover {{ background: #F6D9D4; }}
#round[active="true"] {{ background: {config.ERROR_COLOR}; color: white; }}
#send {{
    border: none; border-radius: 17px; min-width: 34px; max-width: 34px;
    min-height: 34px; max-height: 34px; font: bold 15px "Segoe UI";
    background: {config.ACCENT_COLOR}; color: white;
}}
#send:hover {{ background: #FF5E8E; }}
#stop {{
    border: none; border-radius: 12px; padding: 4px 10px; font: 600 12px "Segoe UI";
    background: {config.ERROR_COLOR}; color: white;
}}
#stop:hover {{ background: #F04848; }}
#step {{ color: #9A8F99; font: italic 12px "Segoe UI"; padding: 0 4px; }}
#permCard {{
    background: #FFF7E8; border: 1px solid #F6D9A6; border-radius: 14px;
}}
#permTitle {{ font: 600 13px "Segoe UI"; color: #3B2F3A; }}
#permPlan {{ font: 12px "Segoe UI"; color: #3B2F3A; }}
#allow {{
    border: none; border-radius: 12px; padding: 6px 14px; font: 600 12px "Segoe UI";
    background: {config.SUCCESS_COLOR}; color: white;
}}
#deny {{
    border: none; border-radius: 12px; padding: 6px 14px; font: 600 12px "Segoe UI";
    background: #EFE4E2; color: #3B2F3A;
}}
#permDone {{ font: italic 12px "Segoe UI"; color: #9A8F99; }}
"""


class PermissionCard(QFrame):
    """'Can I do this?' card with the plan and Allow / Not now buttons."""
    answered = Signal(bool)

    def __init__(self, plan: list, title: str = "Okay if I do this?", yes: str = "Allow",
                 no: str = "Not now"):
        super().__init__(objectName="permCard")
        self.yes_label, self.no_label = yes, no
        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 10, 12, 10)
        lay.setSpacing(6)
        lay.addWidget(QLabel(title, objectName="permTitle"))
        text = "\n".join(f"{i}. {p}" for i, p in enumerate(plan, 1)) if len(plan) > 1 else plan[0]
        body = QLabel(text, objectName="permPlan", wordWrap=True)
        body.setTextFormat(Qt.PlainText)
        lay.addWidget(body)
        self.buttons = QWidget()
        bl = QHBoxLayout(self.buttons)
        bl.setContentsMargins(0, 2, 0, 0)
        allow = QPushButton(yes, objectName="allow", cursor=Qt.PointingHandCursor)
        deny = QPushButton(no, objectName="deny", cursor=Qt.PointingHandCursor)
        allow.clicked.connect(lambda: self.resolve(True))
        deny.clicked.connect(lambda: self.resolve(False))
        bl.addWidget(allow)
        bl.addWidget(deny)
        bl.addStretch()
        lay.addWidget(self.buttons)
        self.done = False

    def resolve(self, allowed: bool, by_user: bool = True):
        if self.done:
            return
        self.done = True
        self.buttons.hide()
        if self.yes_label == "Allow":
            note = "Allowed ✓" if allowed else ("Not done" if by_user else "Stopped")
        else:
            note = (self.yes_label + " ✓") if allowed else ("Okay, not now" if by_user else "Skipped")
        self.layout().addWidget(QLabel(note, objectName="permDone"))
        if by_user:
            self.answered.emit(allowed)


class ChatWindow(QWidget):
    message_sent = Signal(str)
    mic_toggled = Signal(bool)
    stop_clicked = Signal()

    WIDTH, HEIGHT = 330, 430

    def __init__(self):
        super().__init__(None, Qt.FramelessWindowHint | Qt.Tool | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setFixedSize(self.WIDTH + 24, self.HEIGHT + 24)
        self.setStyleSheet(STYLE)
        self._drag_from = None

        outer = QVBoxLayout(self)
        outer.setContentsMargins(12, 12, 12, 12)
        card = QFrame(objectName="card")
        shadow = QGraphicsDropShadowEffect(card, blurRadius=24, offset=QPoint(0, 4))
        shadow.setColor(QColor(120, 60, 70, 60))
        card.setGraphicsEffect(shadow)
        outer.addWidget(card)

        lay = QVBoxLayout(card)
        lay.setContentsMargins(14, 10, 10, 12)
        lay.setSpacing(8)

        # header (also the drag handle)
        self.header = QWidget()
        hl = QHBoxLayout(self.header)
        hl.setContentsMargins(4, 0, 0, 0)
        names = QVBoxLayout()
        names.setSpacing(0)
        names.addWidget(QLabel(config.ASSISTANT_NAME, objectName="title"))
        self.status = QLabel(STATUS_TEXT[MochiState.IDLE], objectName="status")
        names.addWidget(self.status)
        hl.addLayout(names)
        hl.addStretch()
        self.stop_btn = QPushButton("■ Stop", objectName="stop", cursor=Qt.PointingHandCursor,
                                    toolTip="Mochi, stop! (Ctrl+Alt+S)")
        self.stop_btn.clicked.connect(self.stop_clicked.emit)
        self.stop_btn.hide()
        hl.addWidget(self.stop_btn)
        close = QPushButton("✕", objectName="close", cursor=Qt.PointingHandCursor)
        close.clicked.connect(self.hide)
        hl.addWidget(close)
        lay.addWidget(self.header)

        # messages
        self.scroll = QScrollArea(widgetResizable=True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        holder = QWidget(objectName="messages")
        self.messages = QVBoxLayout(holder)
        self.messages.setContentsMargins(0, 0, 6, 0)
        self.messages.setSpacing(8)
        self.messages.addStretch()
        self.scroll.setWidget(holder)
        lay.addWidget(self.scroll, 1)

        # input row
        row = QHBoxLayout()
        row.setSpacing(6)
        self.mic = QPushButton("🎙", objectName="round", cursor=Qt.PointingHandCursor,
                               toolTip="Talk to Mochi")
        self.mic.setCheckable(True)
        self.mic.toggled.connect(self._on_mic)
        self.input = QLineEdit(objectName="input", placeholderText=f"Ask me anything, {config.name()}...")
        self.input.returnPressed.connect(self._send)
        send = QPushButton("➤", objectName="send", cursor=Qt.PointingHandCursor)
        send.clicked.connect(self._send)
        row.addWidget(self.mic)
        row.addWidget(self.input, 1)
        row.addWidget(send)
        lay.addLayout(row)

    # ---------------------------------------------------------------- public
    def add_message(self, text: str, from_user: bool) -> QLabel:
        bubble = QLabel(text, objectName="bubbleUser" if from_user else "bubbleMochi")
        bubble.setTextFormat(Qt.PlainText)
        bubble.setWordWrap(True)
        bubble.setTextInteractionFlags(Qt.TextSelectableByMouse)
        bubble.setMaximumWidth(int(self.WIDTH * 0.78))
        bubble.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Preferred)
        row = QHBoxLayout()
        if from_user:
            row.addStretch()
            row.addWidget(bubble)
        else:
            row.addWidget(bubble)
            row.addStretch()
        self.messages.addLayout(row)
        QTimer.singleShot(30, self._scroll_to_end)
        return bubble

    def add_step(self, text: str) -> QLabel:
        """A small grey note showing what Mochi is doing right now."""
        label = QLabel("• " + text, objectName="step", wordWrap=True)
        label.setTextFormat(Qt.PlainText)
        self.messages.addWidget(label)
        QTimer.singleShot(30, self._scroll_to_end)
        return label

    def add_permission_card(self, plan: list, **labels) -> PermissionCard:
        """Allow / Not now card. ``labels`` (title, yes, no) turn it into an offer card."""
        card = PermissionCard(plan, **labels)
        card.setMaximumWidth(int(self.WIDTH * 0.9))
        row = QHBoxLayout()
        row.addWidget(card)
        row.addStretch()
        self.messages.addLayout(row)
        QTimer.singleShot(30, self._scroll_to_end)
        return card

    def set_busy(self, busy: bool) -> None:
        self.stop_btn.setVisible(busy)

    def set_status_text(self, text: str) -> None:
        self.status.setText(text)

    def clear_messages(self) -> None:
        while self.messages.count() > 1:  # keep the top stretch
            item = self.messages.takeAt(1)
            if item.widget():
                item.widget().deleteLater()
                continue
            row = item.layout()
            while row is not None and row.count():
                w = row.takeAt(0).widget()
                if w:
                    w.deleteLater()
            if row is not None:
                row.deleteLater()

    def set_state(self, state: MochiState) -> None:
        self.status.setText(STATUS_TEXT[state])

    def set_mic_checked(self, on: bool) -> None:
        self.mic.blockSignals(True)
        self.mic.setChecked(on)
        self.mic.blockSignals(False)
        self._style_mic(on)

    def place_near(self, anchor) -> None:
        """Open beside the character, on whichever side has room."""
        screen = anchor.screen().availableGeometry()
        a = anchor.frameGeometry()
        x = a.left() - self.width() + 30
        if x < screen.left():
            x = a.right() - 30
        y = a.center().y() - self.height() // 2
        y = max(screen.top(), min(y, screen.bottom() - self.height()))
        x = max(screen.left(), min(x, screen.right() - self.width()))
        self.move(x, y)

    def scroll_to_end(self) -> None:
        self._scroll_to_end()

    # --------------------------------------------------------------- private
    def _send(self):
        text = self.input.text().strip()
        if text:
            self.input.clear()
            self.add_message(text, from_user=True)
            self.message_sent.emit(text)

    def _on_mic(self, on: bool):
        self._style_mic(on)
        self.mic_toggled.emit(on)

    def _style_mic(self, on: bool):
        self.mic.setProperty("active", "true" if on else "false")
        self.mic.style().unpolish(self.mic)
        self.mic.style().polish(self.mic)

    def _scroll_to_end(self):
        bar = self.scroll.verticalScrollBar()
        bar.setValue(bar.maximum())

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self.hide()
        else:
            super().keyPressEvent(e)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton and self.header.geometry().contains(
                self.header.parentWidget().mapFrom(self, e.position().toPoint())):
            self._drag_from = e.globalPosition().toPoint() - self.pos()

    def mouseMoveEvent(self, e):
        if self._drag_from is not None:
            self.move(e.globalPosition().toPoint() - self._drag_from)

    def mouseReleaseEvent(self, e):
        self._drag_from = None
