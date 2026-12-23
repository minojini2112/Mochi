"""The floating, frameless, always-on-top window that holds Mochi."""
from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QAction, QGuiApplication
from PySide6.QtWidgets import QMenu, QVBoxLayout, QWidget

from mochi import config
from mochi.ui.character import CharacterWidget

MENU_STYLE = f"""
QMenu {{ background: #FFFBFA; border: 1px solid #F3DCD7; border-radius: 10px; padding: 6px;
         font: 13px "Segoe UI"; color: #3B2F3A; }}
QMenu::item {{ padding: 6px 18px; border-radius: 6px; }}
QMenu::item:selected {{ background: #FBEAE7; }}
QMenu::separator {{ height: 1px; background: #F3DCD7; margin: 4px 8px; }}
"""


class CompanionWindow(QWidget):
    def __init__(self):
        super().__init__(None, Qt.FramelessWindowHint | Qt.Tool | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.character = CharacterWidget(self)
        lay.addWidget(self.character)
        self.adjustSize()
        self.character.drag_finished.connect(self.save_position)
        self._restore_position()

    # ----------------------------------------------------------- always on top
    def set_always_on_top(self, on: bool) -> None:
        visible = self.isVisible()
        self.setWindowFlag(Qt.WindowStaysOnTopHint, on)
        if visible:
            self.show()  # changing flags hides the window on Windows
        config.settings().setValue("always_on_top", on)

    def is_always_on_top(self) -> bool:
        return bool(self.windowFlags() & Qt.WindowStaysOnTopHint)

    # --------------------------------------------------------------- position
    def save_position(self) -> None:
        config.settings().setValue("pos", self.pos())

    def reset_position(self) -> None:
        """Bring Mochi back to the bottom-right corner of the main screen."""
        screen = QGuiApplication.primaryScreen().availableGeometry()
        self.move(screen.right() - self.width() - 30, screen.bottom() - self.height() - 10)
        self.show()
        self.raise_()
        self.save_position()

    def _restore_position(self) -> None:
        s = config.settings()
        pos = s.value("pos")
        screen = QGuiApplication.primaryScreen().availableGeometry()
        if isinstance(pos, QPoint) and any(
                sc.availableGeometry().contains(pos + QPoint(self.width() // 2, self.height() // 2))
                for sc in QGuiApplication.screens()):
            self.move(pos)
        else:  # default: bottom-right corner, above the taskbar
            self.move(screen.right() - self.width() - 30, screen.bottom() - self.height() - 10)
        if s.value("always_on_top", True, type=bool) is False:
            self.setWindowFlag(Qt.WindowStaysOnTopHint, False)

    # ------------------------------------------------------------------- menu
    def build_menu(self, actions: list) -> QMenu:
        menu = QMenu(self)
        menu.setStyleSheet(MENU_STYLE)
        for a in actions:
            if a is None:
                menu.addSeparator()
            else:
                menu.addAction(a)
        return menu
