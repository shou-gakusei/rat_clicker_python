#!/usr/bin/env python3
"""PyQt5 front-end for the Rat Clicker recreation.

Run:
    py -3.13 game.py
    py -3.13 game.py --fresh          # ignore savegame.json
    py -3.13 game.py --save my.json   # custom save path

The visual layout and rules are modelled after the saved 17yy page
("无尽的灭鼠大战中文版" / Rat Clicker).  All game logic lives in main.py.
"""

from __future__ import annotations

import argparse
import math
import random
import sys
import time
from pathlib import Path
from typing import Callable, Optional

try:
    from PyQt5.QtCore import QPoint, QSize, Qt, QTimer, pyqtSignal
    from PyQt5.QtGui import QFont, QIcon, QKeySequence, QPixmap
    from PyQt5.QtWidgets import (
        QAction,
        QApplication,
        QCheckBox,
        QDialog,
        QFrame,
        QGridLayout,
        QHBoxLayout,
        QLabel,
        QMainWindow,
        QMenu,
        QMessageBox,
        QPlainTextEdit,
        QProgressBar,
        QPushButton,
        QScrollArea,
        QShortcut,
        QSizePolicy,
        QSpacerItem,
        QTextBrowser,
        QToolButton,
        QVBoxLayout,
        QWidget,
    )
except ImportError as exc:  # pragma: no cover - depends on user environment
    sys.stderr.write(
        "缺少 PyQt5。请先运行：\n"
        "    python -m pip install -r requirements.txt\n"
        "（或使用已安装 PyQt5 的 Python 解释器）\n"
    )
    raise SystemExit(1) from exc

import main

ASSETS_DIR = Path(__file__).resolve().parent / "assets"
APP_TITLE = "无尽的灭鼠大战 · 复刻版"
APP_SUBTITLE = "Rat Clicker · 17yy 经典挂机页游 · Python / PyQt5 复刻"

# Original page cycles the level circle / rat border colour every 10 levels.
LEVEL_COLORS = (
    "#AC389E",
    "#8DF8AB",
    "#F54B36",
    "#DF15B7",
    "#64438E",
    "#CCFE60",
    "#65EB71",
    "#AFE3E0",
    "#FD5144",
    "#DF312A",
    "#A09E0E",
    "#792C62",
)

LEVEL_TIER_QSS = "\n".join(
    f'QPushButton#ratButton[levelTier="{idx}"], QLabel#levelBadge[levelTier="{idx}"] '
    f"{{ border-color: {color}; }}"
    for idx, color in enumerate(LEVEL_COLORS)
)


# ---------------------------------------------------------------------------
# Small Qt helpers
# ---------------------------------------------------------------------------

_PIXMAP_CACHE: dict[tuple[str, int], QPixmap] = {}


def pixmap(rel_path: str, size: Optional[int] = None) -> QPixmap:
    """Load a game image from assets/, optionally scaled as pixel art."""
    key = (rel_path, int(size) if size else 0)
    cached = _PIXMAP_CACHE.get(key)
    if cached is not None:
        return cached
    path = ASSETS_DIR / rel_path
    pm = QPixmap(str(path))
    if pm.isNull():
        pm = QPixmap(1, 1)
        pm.fill(Qt.transparent)
    elif size:
        pm = pm.scaled(int(size), int(size), Qt.KeepAspectRatio, Qt.FastTransformation)
    _PIXMAP_CACHE[key] = pm
    return pm


def icon(rel_path: str, size: int = 20) -> QIcon:
    return QIcon(pixmap(rel_path, size))


def repolish(widget: QWidget) -> None:
    style = widget.style()
    if style is not None:
        style.unpolish(widget)
        style.polish(widget)
    widget.update()


def rich_tooltip(title: str, lines: list[str], footer: str = "") -> str:
    body = "<br>".join(lines)
    text = f"<b style='color:#ffd86b'>{title}</b>"
    if body:
        text += f"<br>{body}"
    if footer:
        text += f"<br><span style='color:#9a8664'>{footer}</span>"
    return text


def compact_number(value: float | int) -> str:
    """Compact form for tight buttons/tooltips (e.g. 1.2M)."""
    number = float(value)
    if number < 10_000:
        return main.fmt_num(number)
    for suffix, scale in (("B", 1e9), ("M", 1e6), ("K", 1e3)):
        if abs(number) >= scale:
            return f"{number / scale:.1f}{suffix}"
    return main.fmt_num(number)


# ---------------------------------------------------------------------------
# Stylesheet
# ---------------------------------------------------------------------------

STYLESHEET = """
* { outline: none; }
QMainWindow, QWidget#central { background-color: #0a0806; }
QWidget {
    color: #e7d7b0;
    font-family: "Microsoft YaHei UI", "Microsoft YaHei", "Segoe UI", sans-serif;
    font-size: 10pt;
}
QLabel { background: transparent; }
QFrame#panel {
    background-color: #14100c;
    border: 1px solid #3a2e1d;
    border-radius: 10px;
}
QFrame#panel QFrame#panel { background-color: #0f0c09; }
QLabel#panelTitle {
    color: #f5cf6b;
    font-size: 11pt;
    font-weight: 700;
}
QLabel#panelHint, QLabel#hint {
    color: #9a8664;
    font-size: 8.5pt;
}
QLabel#title {
    color: #ffd86b;
    font-size: 19pt;
    font-weight: 800;
}
QLabel#subtitle { color: #a28c63; font-size: 8.5pt; }
QLabel#status { color: #b49b6c; font-size: 9pt; }
QLabel#footerHint { color: #7e6d50; font-size: 8.5pt; }
QLabel#goldValue { color: #ffd86b; font-size: 13pt; font-weight: 700; }
QLabel#prestigeValue { color: #c9a9ff; font-size: 10pt; font-weight: 600; }
QLabel#dpsValue { color: #9ecbff; font-size: 9pt; }
QLabel#levelBadge {
    background-color: #17110b;
    border: 2px solid #f5cf6b;
    border-radius: 26px;
    color: #ffe49a;
    font-size: 10pt;
    font-weight: 800;
}
QLabel#pointsValue { color: #ffe49a; font-size: 9.5pt; font-weight: 700; }
QLabel#statName { color: #c8b58d; font-size: 9.5pt; }
QLabel#statValue { color: #fff0c8; font-size: 10pt; font-weight: 700; }
QLabel#emptyHint { color: #7e6d50; font-size: 9.5pt; }
QLabel#guideLabel { color: #cbb98f; font-size: 9pt; }
QLabel#recipeHint { color: #8f7d5d; font-size: 8.5pt; }

QPushButton {
    background-color: #241a10;
    border: 1px solid #6b5228;
    border-radius: 6px;
    color: #f0d58a;
    padding: 5px 12px;
    font-weight: 600;
}
QPushButton:hover { background-color: #332414; border-color: #d4a94a; color: #fff0c0; }
QPushButton:pressed { background-color: #1a120b; }
QPushButton:disabled {
    background-color: #17120d;
    border-color: #2d2418;
    color: #6c5b40;
}
QPushButton#headerButton { padding: 6px 14px; font-size: 9.5pt; }
QPushButton#dangerButton {
    background-color: #2a1412;
    border-color: #7a3b34;
    color: #f0b6ad;
}
QPushButton#dangerButton:hover { background-color: #3a1b18; border-color: #d26a5e; color: #ffe0da; }
QPushButton#ratButton {
    background-color: #130f0a;
    border: 2px solid #f5cf6b;
    border-radius: 18px;
}
QPushButton#ratButton:hover { background-color: #1e160d; border-color: #ffe08a; }
QPushButton#ratButton:pressed { background-color: #2c1f0f; border-color: #ffffff; }
QPushButton#ratButton:disabled {
    background-color: #0d0b09;
    border-color: #4a3c24;
}
QPushButton#addButton {
    padding: 0px;
    font-size: 12pt;
    font-weight: 800;
    min-width: 28px;
    max-width: 28px;
    min-height: 25px;
    max-height: 25px;
    border-radius: 6px;
}
QPushButton#addButton:enabled {
    background-color: #3a2a14;
    border-color: #d4a94a;
    color: #ffe49a;
}
QPushButton#resetPointsButton { font-size: 8.5pt; padding: 4px 8px; }
QPushButton#craftButton {
    background-color: #2b1f0e;
    border: 1px solid #c79a3c;
    color: #ffe49a;
    font-weight: 700;
    padding: 7px 14px;
}
QPushButton#craftButton:hover { background-color: #3c2b12; border-color: #ffd86b; }
QPushButton#craftButton:disabled { background-color: #17120d; border-color: #2d2418; color: #6c5b40; }
QPushButton#miniButton { font-size: 8.5pt; padding: 3px 8px; }
QPushButton#toolButton {
    font-size: 8.5pt;
    padding: 4px 8px;
    text-align: left;
}
QPushButton#toolButton:disabled { color: #6c5b40; }

QProgressBar {
    background-color: #20150f;
    border: 1px solid #4a3526;
    border-radius: 5px;
    text-align: center;
    color: #fff6e0;
    font-size: 8.5pt;
    font-weight: 700;
    min-height: 18px;
    max-height: 18px;
}
QProgressBar#hpBar::chunk {
    background-color: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #8f1f1b, stop:0.5 #d9483b, stop:1 #ff7b62);
    border-radius: 4px;
}
QProgressBar#manaBar::chunk {
    background-color: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #1b3a8f, stop:0.5 #3b6fd9, stop:1 #74a6ff);
    border-radius: 4px;
}
QProgressBar#expBar {
    background-color: #1c150e;
    border: 1px solid #3f3220;
    border-radius: 4px;
    min-height: 10px;
    max-height: 10px;
}
QProgressBar#expBar::chunk {
    background-color: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #a57a20, stop:1 #ffd86b);
    border-radius: 3px;
}

QFrame#actionCard {
    background-color: #1b150f;
    border: 1px solid #3d3020;
    border-radius: 8px;
}
QFrame#actionCard:hover { background-color: #241b12; border-color: #8a6c3b; }
QFrame#actionCard[state="active"] { background-color: #261c0e; border-color: #e0b44a; }
QFrame#actionCard[state="disabled"] { background-color: #110e0a; border-color: #271f14; }
QFrame#actionCard[state="disabled"] QLabel#actionTitle { color: #6b5b40; }
QFrame#actionCard[state="disabled"] QLabel#actionSub { color: #5a4b35; }
QLabel#actionTitle { color: #f2ddb0; font-size: 9pt; font-weight: 700; }
QLabel#actionSub { color: #b9a47a; font-size: 8pt; }

QFrame#equipSlot {
    background-color: #1b150f;
    border: 1px solid #3d3020;
    border-radius: 8px;
}
QFrame#equipSlot:hover { background-color: #241b12; border-color: #b08a44; }
QFrame#equipSlot[tier="tier-magic"] { border-color: #4f7fff; background-color: #12162a; }
QFrame#equipSlot[tier="tier-rare"] { border-color: #d8c21a; background-color: #211d0e; }
QFrame#equipSlot[tier="tier-legendary"] { border-color: #e08a1e; background-color: #24170b; }
QFrame#equipSlot[tier="tier-demonic"] { border-color: #a04bd8; background-color: #1d1126; }
QLabel#equipName { color: #e2cfa3; font-size: 8pt; }
QLabel#equipValue { color: #fff0c8; font-size: 10pt; font-weight: 800; }
QFrame#equipSlot[tier="empty"] QLabel#equipName { color: #8b7858; }
QFrame#equipSlot[tier="empty"] QLabel#equipValue { color: #5d503b; font-weight: 400; }

QFrame#cubeSlot {
    background-color: #16110c;
    border: 1px dashed #6c5430;
    border-radius: 8px;
}
QFrame#cubeSlot:hover { background-color: #21180f; border-color: #d4a94a; }
QFrame#cubeSlot[tier="tier-magic"] { border: 1px solid #4f7fff; background-color: #12162a; }
QFrame#cubeSlot[tier="tier-rare"] { border: 1px solid #d8c21a; background-color: #211d0e; }
QFrame#cubeSlot[tier="tier-legendary"] { border: 1px solid #e08a1e; background-color: #24170b; }
QFrame#cubeSlot[tier="tier-demonic"] { border: 1px solid #a04bd8; background-color: #1d1126; }
QFrame#cubeSlot[tier="material"] { border: 1px solid #e08a1e; background-color: #24170b; }
QFrame#cubeSlot[tier="tier-unique"] { border: 1px solid #35c65a; background-color: #102116; }
QLabel#cubeLabel { color: #b9a47a; font-size: 7.5pt; }

QFrame#talismanSlot {
    background-color: #10160f;
    border: 1px solid #2f5a34;
    border-radius: 8px;
}
QFrame#talismanSlot[state="owned"] { border-color: #35c65a; background-color: #102116; }
QLabel#talismanMark { color: #4e7a52; font-size: 12pt; font-weight: 700; }

QFrame#itemCard {
    background-color: #17120d;
    border: 1px solid #3d3020;
    border-radius: 7px;
}
QFrame#itemCard:hover { background-color: #21190f; border-color: #8a6c3b; }
QFrame#itemCard[tier="tier-magic"] { border-color: #4f7fff; background-color: #12162a; }
QFrame#itemCard[tier="tier-rare"] { border-color: #d8c21a; background-color: #211d0e; }
QFrame#itemCard[tier="tier-legendary"] { border-color: #e08a1e; background-color: #24170b; }
QFrame#itemCard[tier="tier-demonic"] { border-color: #a04bd8; background-color: #1d1126; }
QFrame#itemCard[tier="material"] { border-color: #b37a2a; background-color: #1d150d; }
QFrame#itemCard[tier="tier-unique"] { border-color: #35c65a; background-color: #102116; }
QLabel#itemName { color: #f3e4c2; font-size: 8pt; font-weight: 700; }
QLabel#itemValue { color: #bfa97f; font-size: 7.5pt; }
QToolButton#cardButton {
    background-color: #21180e;
    border: 1px solid #4b3a21;
    border-radius: 4px;
    padding: 1px;
}
QToolButton#cardButton:hover { background-color: #332514; border-color: #d4a94a; }
QToolButton#cardButton:pressed { background-color: #15100a; }

QPlainTextEdit#logView {
    background-color: #0b0907;
    border: 1px solid #2f2518;
    border-radius: 7px;
    color: #c9b78e;
    font-family: "Consolas", "Microsoft YaHei UI", monospace;
    font-size: 8.5pt;
    padding: 5px;
    selection-background-color: #4a3a1f;
}
QTextBrowser#helpBrowser {
    background-color: #0e0b08;
    border: 1px solid #3a2e1d;
    border-radius: 8px;
    color: #dfd0ad;
    font-size: 9.5pt;
    padding: 10px;
}
QDialog { background-color: #0f0c09; }
QMenu {
    background-color: #1b150f;
    border: 1px solid #6b5228;
    color: #f0d58a;
    padding: 4px;
}
QMenu::item { padding: 6px 22px 6px 14px; border-radius: 4px; }
QMenu::item:selected { background-color: #3a2a14; }
QMenu::separator { height: 1px; background: #3a2e1d; margin: 4px 6px; }

QScrollArea { background: transparent; border: none; }
QScrollArea > QWidget > QWidget { background: transparent; }
QScrollBar:vertical {
    background: transparent;
    width: 8px;
    margin: 2px 0px;
}
QScrollBar::handle:vertical {
    background: #5a4626;
    border-radius: 4px;
    min-height: 28px;
}
QScrollBar::handle:vertical:hover { background: #8a6c3b; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0px; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
QScrollBar:horizontal { height: 0px; }

QCheckBox { color: #d8c49a; spacing: 5px; font-size: 9pt; }
QCheckBox::indicator {
    width: 14px; height: 14px;
    border-radius: 3px;
    border: 1px solid #7a6338;
    background-color: #1a140e;
}
QCheckBox#filterMagic { color: #8fb0ff; }
QCheckBox#filterMagic::indicator:checked { background-color: #4f7fff; border-color: #b8ccff; }
QCheckBox#filterRare { color: #f2e36a; }
QCheckBox#filterRare::indicator:checked { background-color: #d8c21a; border-color: #fff7b0; }
QCheckBox#filterLegendary { color: #ffb45e; }
QCheckBox#filterLegendary::indicator:checked { background-color: #e08a1e; border-color: #ffd9a6; }
QCheckBox:disabled { color: #6c5b40; }

QToolTip {
    background-color: #1d160e;
    color: #f0e0b8;
    border: 1px solid #8a6c3b;
    padding: 6px 8px;
    font-size: 9pt;
}
QMessageBox { background-color: #0f0c09; }
QMessageBox QLabel { color: #e7d7b0; }
"""


# ---------------------------------------------------------------------------
# Custom widgets
# ---------------------------------------------------------------------------

class ClickableFrame(QFrame):
    clicked = pyqtSignal()
    rightClicked = pyqtSignal(QPoint)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._enabled = True
        self.setAttribute(Qt.WA_Hover, True)
        self.setCursor(Qt.PointingHandCursor)

    def set_click_enabled(self, enabled: bool) -> None:
        self._enabled = bool(enabled)
        self.setCursor(Qt.PointingHandCursor if enabled else Qt.ArrowCursor)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if (
            event.button() == Qt.LeftButton
            and self._enabled
            and self.rect().contains(event.pos())
        ):
            self.clicked.emit()
        super().mouseReleaseEvent(event)

    def contextMenuEvent(self, event) -> None:  # noqa: N802
        self.rightClicked.emit(event.globalPos())


class IconActionButton(ClickableFrame):
    """Compact icon + title + subtitle card used for spells, mercs and potions."""

    def __init__(
        self,
        parent: Optional[QWidget] = None,
        *,
        width: int = 128,
        height: int = 72,
        icon_size: int = 30,
        title_size: float = 9.0,
        sub_size: float = 8.0,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("actionCard")
        self.setFixedSize(width, height)
        self._icon_size = icon_size
        self._state = "normal"
        self._current_icon: Optional[str] = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(5, 4, 5, 4)
        layout.setSpacing(1)
        self.icon_label = QLabel()
        self.icon_label.setAlignment(Qt.AlignCenter)
        self.icon_label.setFixedHeight(icon_size + 2)
        self.title_label = QLabel()
        self.title_label.setObjectName("actionTitle")
        self.title_label.setAlignment(Qt.AlignCenter)
        self.sub_label = QLabel()
        self.sub_label.setObjectName("actionSub")
        self.sub_label.setAlignment(Qt.AlignCenter)
        title_font = self.title_label.font()
        title_font.setPointSizeF(title_size)
        self.title_label.setFont(title_font)
        sub_font = self.sub_label.font()
        sub_font.setPointSizeF(sub_size)
        self.sub_label.setFont(sub_font)
        layout.addWidget(self.icon_label)
        layout.addWidget(self.title_label)
        layout.addWidget(self.sub_label)

    def set_content(
        self,
        icon_rel: str,
        title: str,
        sub: str,
        *,
        enabled: bool = True,
        tooltip: str = "",
        state: Optional[str] = None,
    ) -> None:
        if icon_rel != self._current_icon:
            self._current_icon = icon_rel
            self.icon_label.setPixmap(pixmap(icon_rel, self._icon_size))
        if self.title_label.text() != title:
            self.title_label.setText(title)
        if self.sub_label.text() != sub:
            self.sub_label.setText(sub)
        self.set_click_enabled(enabled)
        new_state = state if state is not None else ("normal" if enabled else "disabled")
        if new_state != self._state:
            self._state = new_state
            self.setProperty("state", new_state)
            repolish(self)
        self.setToolTip(tooltip)


class EquipSlot(ClickableFrame):
    def __init__(self, slot_idx: int, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.slot_idx = slot_idx
        self.slot_name = main.SLOT_ORDER[slot_idx]
        self.current_item: Optional[main.item] = None
        self.setObjectName("equipSlot")
        self.setFixedSize(74, 98)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 6, 4, 5)
        layout.setSpacing(2)
        self.icon_label = QLabel()
        self.icon_label.setAlignment(Qt.AlignCenter)
        self.icon_label.setFixedHeight(44)
        self.name_label = QLabel(main.SLOT_LABELS[self.slot_name])
        self.name_label.setObjectName("equipName")
        self.name_label.setAlignment(Qt.AlignCenter)
        self.value_label = QLabel("空")
        self.value_label.setObjectName("equipValue")
        self.value_label.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.icon_label)
        layout.addWidget(self.name_label)
        layout.addWidget(self.value_label)
        self.set_item(None)

    def set_item(self, item_obj: Optional[main.item]) -> None:
        self.current_item = item_obj
        if item_obj is None:
            self.icon_label.clear()
            self.icon_label.setText("·")
            self.icon_label.setStyleSheet("color:#3d3222; font-size:22pt;")
            self.name_label.setText(main.SLOT_LABELS[self.slot_name])
            self.value_label.setText("空")
            self.setProperty("tier", "empty")
            self.setToolTip(
                rich_tooltip(
                    main.SLOT_LABELS[self.slot_name],
                    ["尚未装备。"],
                    "左键卸下 · 右键放入合成区",
                )
            )
        else:
            self.icon_label.setStyleSheet("")
            self.icon_label.setPixmap(pixmap(item_obj.icon_file, 42))
            self.name_label.setText(item_obj.full_name.replace(" ", ""))
            self.value_label.setText(f"+{item_obj.value}")
            self.setProperty("tier", item_obj.tier)
            lines = [
                item_obj.stat_description,
                f"品质：{main.TIER_LABELS.get(item_obj.tier, item_obj.tier)}",
                f"出售价格：{main.fmt_num(item_obj.sell_price)} 金币",
            ]
            self.setToolTip(
                rich_tooltip(item_obj.full_name, lines, "左键卸下 · 右键放入合成区")
            )
        repolish(self)


class CubeSlot(ClickableFrame):
    def __init__(self, index: int, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.index = index
        self.current_item: Optional[main.item] = None
        self.setObjectName("cubeSlot")
        self.setFixedSize(68, 76)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 3)
        layout.setSpacing(1)
        self.icon_label = QLabel()
        self.icon_label.setAlignment(Qt.AlignCenter)
        self.icon_label.setFixedHeight(38)
        self.name_label = QLabel("空")
        self.name_label.setObjectName("cubeLabel")
        self.name_label.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.icon_label)
        layout.addWidget(self.name_label)
        self.set_item(None)

    def set_item(self, item_obj: Optional[main.item]) -> None:
        if item_obj is self.current_item:
            return
        self.current_item = item_obj
        if item_obj is None:
            self.icon_label.clear()
            self.icon_label.setText("＋")
            self.icon_label.setStyleSheet("color:#4a3c27; font-size:16pt;")
            self.name_label.setText("空")
            self.setProperty("tier", "empty")
            self.setToolTip("把背包或已装备的物品放入合成区。")
        else:
            self.icon_label.setStyleSheet("")
            self.icon_label.setPixmap(pixmap(item_obj.icon_file, 36))
            label = item_obj.display_name
            if item_obj.is_material and item_obj.value > 1:
                label = f"{label} ×{item_obj.value}"
            self.name_label.setText(label if len(label) <= 6 else label[:5] + "…")
            self.setProperty("tier", item_obj.tier)
            self.setToolTip(
                rich_tooltip(
                    item_obj.full_name,
                    ["点击取回背包。"],
                    "合成区最多 3 件物品",
                )
            )
        repolish(self)


class TalismanSlot(QFrame):
    def __init__(self, index: int, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.index = index
        self.setObjectName("talismanSlot")
        self.setFixedSize(68, 68)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        self.icon_label = QLabel()
        self.icon_label.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.icon_label)
        self.set_talisman(None)

    def set_talisman(self, item_obj: Optional[main.item]) -> None:
        name = main.TALISMAN_CN[self.index]
        desc = main.TALISMAN_DESCRIPTIONS[self.index]
        if item_obj is None:
            self.icon_label.clear()
            self.icon_label.setText("?")
            self.icon_label.setObjectName("talismanMark")
            self.icon_label.setStyleSheet("")
            self.setProperty("state", "empty")
            self.setToolTip(
                rich_tooltip(
                    name,
                    [desc, "尚未获得。"],
                    "全身恶魔装备后，用对应项链 + 2 水晶合成",
                )
            )
        else:
            self.icon_label.setObjectName("")
            self.icon_label.setStyleSheet("")
            self.icon_label.setPixmap(pixmap(item_obj.icon_file, 40))
            self.setProperty("state", "owned")
            self.setToolTip(rich_tooltip(name, [desc, "已获得"]))
        repolish(self)


class ItemCard(QFrame):
    def __init__(
        self,
        item_obj: main.item,
        *,
        on_equip: Callable[[main.item], None],
        on_craft: Callable[[main.item], None],
        on_sell: Callable[[main.item], None],
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("itemCard")
        self.setFixedSize(92, 104)
        self.setProperty("tier", item_obj.tier)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(1)

        icon_label = QLabel()
        icon_label.setAlignment(Qt.AlignCenter)
        icon_label.setFixedHeight(36)
        icon_label.setPixmap(pixmap(item_obj.icon_file, 36))
        name_label = QLabel(item_obj.full_name.replace(" ", ""))
        name_label.setObjectName("itemName")
        name_label.setAlignment(Qt.AlignCenter)
        name_label.setFixedHeight(15)
        if item_obj.is_equipment:
            value_text = item_obj.stat_description
        elif item_obj.is_material:
            value_text = f"×{item_obj.value}"
        elif item_obj.is_accessory:
            value_text = "护身符材料"
        else:
            value_text = ""
        value_label = QLabel(value_text)
        value_label.setObjectName("itemValue")
        value_label.setAlignment(Qt.AlignCenter)
        value_label.setFixedHeight(14)

        row = QHBoxLayout()
        row.setContentsMargins(0, 1, 0, 0)
        row.setSpacing(2)
        row.addStretch(1)

        def tiny_button(icon_rel: str, tip: str, callback: Callable[[], None]) -> QToolButton:
            btn = QToolButton()
            btn.setObjectName("cardButton")
            btn.setIcon(icon(icon_rel, 16))
            btn.setIconSize(QSize(15, 15))
            btn.setFixedSize(23, 22)
            btn.setToolTip(tip)
            btn.setCursor(Qt.PointingHandCursor)
            btn.clicked.connect(lambda _checked=False: callback())
            return btn

        if item_obj.is_equipment:
            row.addWidget(
                tiny_button("icons/icon_88.png", "装备", lambda: on_equip(item_obj))
            )
        row.addWidget(
            tiny_button("icon_84.png", "放入合成区", lambda: on_craft(item_obj))
        )
        row.addWidget(
            tiny_button("I_GoldCoin.png", "出售", lambda: on_sell(item_obj))
        )
        row.addStretch(1)

        layout.addWidget(icon_label)
        layout.addWidget(name_label)
        layout.addWidget(value_label)
        layout.addLayout(row)

        if item_obj.is_equipment:
            lines = [
                f"品质：{main.TIER_LABELS.get(item_obj.tier, item_obj.tier)}",
                item_obj.stat_description,
                f"出售价格：{main.fmt_num(item_obj.sell_price)} 金币",
            ]
            footer = "下方按钮：装备 / 合成 / 出售"
        elif item_obj.is_material:
            lines = [
                "合成材料（同种材料可叠加）",
                f"持有：{item_obj.value} 个",
                f"出售单价：{main.fmt_num(item_obj.sell_price)} 金币",
            ]
            footer = "可配合 Coal + 装备合成恶魔装备"
        elif item_obj.is_accessory:
            lines = [
                "护身符材料（唯一）",
                "用途：对应项链 + 2 个水晶合成护身符",
                f"出售价格：{main.fmt_num(item_obj.sell_price)} 金币",
            ]
            footer = "需要全身恶魔装备后才会掉落"
        else:
            lines = []
            footer = ""
        self.setToolTip(rich_tooltip(item_obj.full_name, lines, footer))


# ---------------------------------------------------------------------------
# Help dialog
# ---------------------------------------------------------------------------

HELP_HTML = """
<h2 style="color:#ffd86b;">无尽的灭鼠大战 · 攻略与说明</h2>
<p style="color:#a28c63;">本复刻版依据 17yy 页面保存下来的 HTML/JS 规则与攻略文本制作，包含完整的掉落、合成、护身符、佣兵与技能系统。</p>

<h3 style="color:#f5cf6b;">游戏介绍</h3>
<p>《无尽的灭鼠大战中文版》是一款很有趣的挂机小游戏。与其他挂机游戏不同的是：<b>你被老鼠打会扣 HP，使用技能也会扣 MP；HP 没了就会死掉，金币清零</b>，所以前期点击时千万要注意自己的血量。灭鼠过程中，你购买的怪物有几率会被老鼠打死，所以要保持军队的数量；还可能会捡到各种装备，选择最好的进行配置。</p>
<p>有法杖（魔法力）之后就能使用魔法，攻击性魔法的效果与魔法力成正比。幸运值达到 100 之后会出现合成栏，就能合成装备。装备分为 <span style="color:#68f;">蓝</span>、<span style="color:#ff0;">黄</span>、<span style="color:#ff8c00;">橙</span>、<span style="color:#b45cff;">紫</span>：蓝、黄、橙可以打出来，紫装通过素材合成。</p>

<h3 style="color:#f5cf6b;">基础操作与生存</h3>
<ul>
<li>点击老鼠：造成伤害并获得经验/金币；<b>同时会受到老鼠的反击伤害</b>（护甲越高伤害越低）。</li>
<li>HP 上限 100；每 3 秒自动恢复 1 点。生命药水 +10 HP，魔法药水 +10 MP（均不能超过 100）。</li>
<li>HP 降到 1 以下时：<b>金币清零</b>，HP 回到 1，必须等回血/喝药让 HP &gt; 1 才能继续点击。</li>
<li>经验不会清零：<b>等级 = floor(经验<sup>0.32</sup>)</b>；每 3 级获得 1 点升级点（累计 floor(等级/3)）。</li>
<li>升级点可加在攻击、护甲、魔法、幸运上；花费 100,000 金币可重置属性点。</li>
<li>声望：每次攻击额外获得 <b>声望 × 10</b> 经验；重置游戏只保留声望。</li>
</ul>

<h3 style="color:#f5cf6b;">装备与属性</h3>
<ul>
<li>武器 → 攻击力；盔甲 + 头盔 → 护甲；法杖 → 魔法；手套 → 幸运。</li>
<li>装备值：武器/护甲/法杖/手套 = 基础值；头盔 = 基础值的一半（向下取整）。掉落与合成的装备数值至少为 1（本版平衡；原版可能为 0）。</li>
<li>装备品质：<span style="color:#68f;">蓝（魔法）</span> &lt; <span style="color:#ff0;">黄（稀有）</span> &lt; <span style="color:#ff8c00;">橙（传奇）</span> &lt; <span style="color:#b45cff;">紫（恶魔）</span>。</li>
<li>背包初始 8 格；同种材料占 1 格并叠加；扩容 +4 格，价格 = 当前格数<sup>4</sup>（首次 4,096，之后 20,736 ……）。</li>
<li>出售：蓝装 = 价值×10；黄装 = 价值×200；橙装 = 价值×3000；紫装 = 价值×9000；材料/项链 = 3000。批量出售只卖蓝装和黄装。</li>
</ul>

<h3 style="color:#f5cf6b;">掉落规则</h3>
<ul>
<li>每次攻击（点击、佣兵、毒液、闪电）独立判定：治疗药水 1/50；魔法药水 1/300。</li>
<li>物品掉落基础频率约 2%（本版平衡；原版约 1%；受幸运值影响：<code>q = 1500/(1500+有效幸运)</code>，频率为 <code>1/ceil(50q)</code>）；掉落后再判定品质：传奇约 1/60、稀有约 1/9、其余为魔法（本版平衡；原版约 1/150、1/15）。</li>
<li>幸运值 &gt; 99 后，掉落时会尝试掉落当前顺序的<b>古老项链</b>（红宝石 → 银 → 钻石 → 蓝宝石 → 骨，概率依次为 1/2、1/5、1/15、1/50、1/200，且需全身恶魔装备）；并有第二次约 2% 判定掉落随机材料（煤、翅膀、眼睛、羽毛、爪子、腿、水晶；本版平衡，原版约 1%）。</li>
<li>掉落过滤：蓝/黄/橙三个勾选框对应蓝装、黄装、橙装；<b>橙装勾选框同时控制材料与项链掉落</b>。</li>
<li>满背包时不再拾取装备；材料同种可叠加。</li>
</ul>

<h3 style="color:#f5cf6b;">合成配方（按判定顺序）</h3>
<table cellpadding="5" cellspacing="0" style="border-collapse:collapse;">
<tr style="color:#ffd86b;"><td>配方</td><td>材料（放入合成区 3 格）</td><td>说明</td></tr>
<tr><td><b>恶魔装备</b></td><td>蓝装（或黄装，需附魔护身符）+ 煤 + 对应材料</td><td>数值 = 装备值×4（锻造护身符 ×5）+ rnd(1, 等级)，头盔再减半。部位材料：武器-爪子、盔甲-翅膀、头盔-眼睛、法杖-腿、手套-羽毛。</td></tr>
<tr><td><b>魔法药水</b></td><td>2 件蓝手套 + 1 件蓝法杖 + 20 瓶生命药水</td><td>消耗 20 生命药水，获得 20 魔法药水。</td></tr>
<tr><td><b>献祭神龙</b></td><td>3 个相同的非煤材料 + 1 条神龙</td><td>牺牲 1 条神龙，获得 1 个煤。</td></tr>
<tr><td><b>材料转化</b></td><td>1 个水晶 + 至少 1 个非水晶材料（材料或项链；可放 1~2 个）</td><td>获得 1 个随机非水晶材料，且不会与第一个输入材料相同。整个合成区都会被消耗：混入的装备/多余材料也会消失，请小心。</td></tr>
<tr><td><b>传奇装备</b></td><td>同部位蓝装 + 黄装 + 水晶</td><td>数值 = rnd(等级×1.5, 等级×3)，头盔减半。</td></tr>
<tr><td><b>护身符</b></td><td>当前顺序的项链 + 2 个水晶</td><td>顺序：红宝石、银、钻石、蓝宝石、骨；必须按顺序合成。</td></tr>
</table>
<p style="color:#a28c63;">合成栏需要幸运值达到 100 才显示（原版条件为 幸运 &gt; 99）。所有配方每次只结算第一个匹配项；放入 3 格后点击“合成”。</p>

<h3 style="color:#f5cf6b;">护身符（全身 5 件恶魔装备后开启）</h3>
<table cellpadding="5" cellspacing="0" style="border-collapse:collapse;">
<tr style="color:#ffd86b;"><td>护身符</td><td>效果</td><td>声望</td></tr>
<tr><td>耐力</td><td>佣兵寿命延长 10 倍</td><td>+11</td></tr>
<tr><td>敏捷</td><td>每次点击连续攻击 10 次（同样承受 10 次反伤）</td><td>+23</td></tr>
<tr><td>锻造</td><td>恶魔装备合成基础倍率 4 → 5（只影响该配方）</td><td>+70</td></tr>
<tr><td>附魔</td><td>允许用黄装（稀有）代替蓝装合成恶魔装备</td><td>+211</td></tr>
<tr><td>远古</td><td>解锁声望叠加：每次重新合成远古护身符额外 +634 声望</td><td>+634</td></tr>
</table>

<h3 style="color:#f5cf6b;">佣兵</h3>
<table cellpadding="5" cellspacing="0" style="border-collapse:collapse;">
<tr style="color:#ffd86b;"><td>佣兵</td><td>每秒伤害</td><td>价格</td><td>寿命</td></tr>
<tr><td>骷髅</td><td>1</td><td>10 + 数量<sup>1.6</sup></td><td>15 秒（耐力护身符 ×10）</td></tr>
<tr><td>地精</td><td>5</td><td>1,000 + 数量<sup>1.9</sup></td><td>30 秒 + 护甲×0.06 秒（耐力护身符 300 秒）</td></tr>
<tr><td>石像人</td><td>10</td><td>10,000 + 数量<sup>2.5</sup></td><td>3 分钟；死亡返还当前价格 50%</td></tr>
<tr><td>神龙</td><td>100</td><td>1,000,000 + 数量<sup>3.33</sup></td><td>不朽</td></tr>
</table>
<p>每个佣兵类型每秒独立攻击一次，造成“数量 × 每秒伤害”的伤害，并各自触发经验、金币与掉落判定。冰冻期间佣兵不会死亡。</p>

<h3 style="color:#f5cf6b;">魔法技能（装备法杖后显示）</h3>
<table cellpadding="5" cellspacing="0" style="border-collapse:collapse;">
<tr style="color:#ffd86b;"><td>快捷键</td><td>技能</td><td>魔法要求</td><td>基础消耗</td><td>效果</td></tr>
<tr><td>1</td><td>冰冻</td><td>20</td><td>60</td><td>10 秒内老鼠无法攻击，佣兵不死</td></tr>
<tr><td>2</td><td>闪电</td><td>50</td><td>20</td><td>立即造成 魔法×21 伤害；有金币/经验，无掉落</td></tr>
<tr><td>3</td><td>附魔武器</td><td>100</td><td>60</td><td>20 秒内点击伤害、经验、金币 ×3</td></tr>
<tr><td>4</td><td>流星</td><td>170</td><td>50</td><td>立即造成 魔法×181 伤害；无金币、无掉落</td></tr>
<tr><td>5</td><td>毒液</td><td>250</td><td>80</td><td>60 秒内每秒造成 魔法×7 伤害，正常掉落</td></tr>
<tr><td>6</td><td>财富</td><td>350</td><td>100</td><td>10 秒内幸运值翻倍，提高掉落频率</td></tr>
</table>
<p>实际消耗 = floor(基础消耗 × (1 - floor(魔法/10) / (900 + floor(魔法/10))))。施放要求当前魔力<b>严格大于</b>消耗；魔法不会自然恢复，只能喝魔法药水（+10）。</p>

<h3 style="color:#f5cf6b;">快捷键与存档</h3>
<ul>
<li><b>1-6</b>：施放技能；<b>Q</b> 喝生命药水；<b>W</b> 喝魔法药水；<b>Ctrl+S</b> 保存；<b>F1</b> 打开本攻略。</li>
<li>装备槽：左键卸下，右键可“放入合成区”。</li>
<li>背包卡片下方小图标：装备（人形图标）、放入合成区（合成图标）、出售（金币）。</li>
<li>游戏每 10 秒自动存档到 <code>savegame.json</code>（可用 <code>--save</code> 指定路径）。</li>
<li>“重置游戏”会清空等级、金币、装备、材料、佣兵与护身符，但保留<b>声望</b>；与原来的“重置游戏（除了声望）”一致。</li>
</ul>

<h3 style="color:#f5cf6b;">与原版页面的差异（取舍说明）</h3>
<ul>
<li><b>平衡调整</b>：装备基础掉落 1% → 2%；稀有 1/15 → 1/9；传奇 1/150 → 1/60；材料二次判定 1% → 2%；装备最低数值 0 → 1。所有数值集中在 <code>balance.py</code>，可自行修改；原因与模拟见 <code>docs/balance-notes.md</code>。</li>
<li>保留了原版“水晶 + 材料”转化会消耗整个合成区的行为（项链也算材料；混入的装备也会被消耗），并在本攻略中提示；</li>
<li>修复了原版重置属性 / 扩容要求金币严格大于价格的问题（现在 ≥ 价格即可）；</li>
<li>修复了原版满背包时完全无法合成的问题（现在只要产物能放入背包即可合成）；</li>
<li>修复了原版重载页面时保存的佣兵会立刻死亡、石像人会导致金币清零的问题；现在重载后佣兵从当前时间继续计时；</li>
<li>佣兵寿命采用简化的“每只独立寿命”模型：耐力护身符使寿命 ×10（骷髅 150 秒、地精 300 秒、石像人 30 分钟），地精仍受护甲延长；</li>
<li>原版重载页面会额外叠加一次“远古护身符”声望的 bug 未复刻；正常合成与重置后重新合成仍可叠加。</li>
<li>掉落过滤的勾选状态会随存档保存（原版每次重载恢复为全选）；</li>
<li>保留了原版“无杖时仍可用数字键施法（只要魔法值达标）”的隐藏热键行为；技能栏本身仍只在装备法杖时显示。</li>
</ul>
<p style="color:#7e6d50; font-size:8.5pt;">素材与规则来自保存的 17yy 页面；本项目为学习用途的 Python 复刻。</p>
"""


class HelpDialog(QDialog):
    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("攻略 / 游戏说明")
        self.resize(880, 720)
        self.setStyleSheet(STYLESHEET)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(8)
        browser = QTextBrowser()
        browser.setObjectName("helpBrowser")
        browser.setOpenExternalLinks(False)
        browser.setHtml(HELP_HTML)
        layout.addWidget(browser, 1)
        row = QHBoxLayout()
        row.addStretch(1)
        close_btn = QPushButton("关闭")
        close_btn.setObjectName("headerButton")
        close_btn.clicked.connect(self.accept)
        row.addWidget(close_btn)
        layout.addLayout(row)


# ---------------------------------------------------------------------------
# Main window
# ---------------------------------------------------------------------------

class RatClickerWindow(QMainWindow):
    def __init__(
        self,
        save_path: Optional[str | Path] = None,
        fresh: bool = False,
    ) -> None:
        super().__init__()
        self.save_path = Path(save_path) if save_path else main.DEFAULT_SAVE_PATH
        self._fresh = fresh
        self._status_token = 0
        self._default_status = "自动存档：每 10 秒"
        self._loading = True
        self._inv_rev_seen = -1
        self._cube_rev_seen = -1
        self._upgrade_rev_seen = -1
        self._equip_rev_seen = -1
        self._log_seen: list[str] = []
        self._filter_sig: Optional[tuple[bool, bool, bool, bool]] = None
        self._level_tier_seen = -1
        self._closing = False

        rng = random.Random()
        loaded: Optional[main.player] = None
        if not fresh:
            loaded = main.load_game(self.save_path, rng=rng)
        if loaded is not None:
            self.player = loaded
            self.rat = main.rat(rng=loaded.rng)
            self._default_status = f"已读取存档 · {time.strftime('%H:%M:%S')}"
        else:
            self.player = main.player(rng=rng)
            self.rat = main.rat(rng=rng)
            self.player.logs.NewLog("欢迎来到无尽的灭鼠大战！点击老鼠开始游戏。")
            self._default_status = "新游戏 · 自动存档：每 10 秒"

        self.setWindowTitle(APP_TITLE)
        if (ASSETS_DIR / "rat.png").exists():
            self.setWindowIcon(QIcon(str(ASSETS_DIR / "rat.png")))
        self.resize(1280, 880)
        self.setMinimumSize(1240, 800)
        self.setStyleSheet(STYLESHEET + "\n" + LEVEL_TIER_QSS)

        self._build_ui()
        self._setup_shortcuts()
        self._sync_log_view(initial=True)

        self.tick_timer = QTimer(self)
        self.tick_timer.timeout.connect(self._on_tick)
        self.tick_timer.start(50)

        self.autosave_timer = QTimer(self)
        self.autosave_timer.timeout.connect(self._autosave)
        self.autosave_timer.start(10_000)

        self._loading = False
        self._force_refresh_all()

    # ------------------------------------------------------------------ UI
    def _build_ui(self) -> None:
        central = QWidget()
        central.setObjectName("central")
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(14, 10, 14, 8)
        root.setSpacing(8)

        root.addLayout(self._build_header())

        body = QHBoxLayout()
        body.setSpacing(12)
        body.addWidget(self._build_left_column(), 0)
        body.addWidget(self._build_middle_column(), 0)
        body.addWidget(self._build_right_column(), 1)
        root.addLayout(body, 1)

        footer = QHBoxLayout()
        footer.setContentsMargins(2, 0, 2, 0)
        hint = QLabel(
            "快捷键：1-6 技能 · Q 生命药水 · W 魔法药水 · Ctrl+S 保存 · F1 攻略"
        )
        hint.setObjectName("footerHint")
        footer.addWidget(hint)
        footer.addStretch(1)
        save_hint = QLabel(f"存档：{self.save_path.name}")
        save_hint.setObjectName("footerHint")
        save_hint.setToolTip(str(self.save_path))
        footer.addWidget(save_hint)
        root.addLayout(footer)

    def _build_header(self) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(10)
        logo = QLabel()
        logo.setFixedSize(42, 42)
        logo.setAlignment(Qt.AlignCenter)
        logo.setPixmap(pixmap("rat.png", 42))
        row.addWidget(logo)

        titles = QVBoxLayout()
        titles.setSpacing(1)
        title = QLabel(APP_TITLE)
        title.setObjectName("title")
        subtitle = QLabel(APP_SUBTITLE)
        subtitle.setObjectName("subtitle")
        titles.addWidget(title)
        titles.addWidget(subtitle)
        row.addLayout(titles)
        row.addStretch(1)

        self.status_label = QLabel(self._default_status)
        self.status_label.setObjectName("status")
        self.status_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        row.addWidget(self.status_label)

        save_btn = QPushButton("保存")
        save_btn.setObjectName("headerButton")
        save_btn.setToolTip("立即保存游戏（Ctrl+S）")
        save_btn.clicked.connect(lambda: self._manual_save())
        row.addWidget(save_btn)

        help_btn = QPushButton("攻略 / 说明")
        help_btn.setObjectName("headerButton")
        help_btn.setToolTip("查看游戏介绍、合成配方、技能与佣兵数据（F1）")
        help_btn.clicked.connect(self._open_help)
        row.addWidget(help_btn)

        reset_btn = QPushButton("重置游戏")
        reset_btn.setObjectName("dangerButton")
        reset_btn.setToolTip("清空当前进度，但保留声望")
        reset_btn.clicked.connect(self._reset_game)
        row.addWidget(reset_btn)
        return row

    def _panel(self, title: str, hint: str = "") -> tuple[QFrame, QVBoxLayout]:
        frame = QFrame()
        frame.setObjectName("panel")
        layout = QVBoxLayout(frame)
        layout.setContentsMargins(12, 10, 12, 12)
        layout.setSpacing(7)
        header = QHBoxLayout()
        header.setSpacing(8)
        title_label = QLabel(title)
        title_label.setObjectName("panelTitle")
        header.addWidget(title_label)
        if hint:
            hint_label = QLabel(hint)
            hint_label.setObjectName("panelHint")
            header.addWidget(hint_label)
        header.addStretch(1)
        layout.addLayout(header)
        return frame, layout

    def _build_left_column(self) -> QWidget:
        column = QWidget()
        column.setFixedWidth(304)
        layout = QVBoxLayout(column)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)

        # ---- combat panel ---------------------------------------------------
        combat, combat_layout = self._panel("灭鼠战场")

        self.rat_btn = QPushButton()
        self.rat_btn.setObjectName("ratButton")
        self.rat_btn.setFixedSize(170, 148)
        self.rat_btn.setIcon(QIcon(pixmap("rat.png", 148)))
        self.rat_btn.setIconSize(QSize(148, 118))
        self.rat_btn.setCursor(Qt.PointingHandCursor)
        self.rat_btn.setToolTip("点击老鼠：造成伤害，但也会受到反击。")
        self.rat_btn.clicked.connect(self._on_rat_click)
        combat_layout.addWidget(self.rat_btn, alignment=Qt.AlignCenter)

        self.hp_bar = QProgressBar()
        self.hp_bar.setObjectName("hpBar")
        self.hp_bar.setRange(0, 1000)
        self.hp_bar.setTextVisible(True)
        self.hp_bar.setFormat("生命 100 / 100")
        combat_layout.addWidget(self.hp_bar)

        self.mana_bar = QProgressBar()
        self.mana_bar.setObjectName("manaBar")
        self.mana_bar.setRange(0, 1000)
        self.mana_bar.setTextVisible(True)
        self.mana_bar.setFormat("魔法 100 / 100")
        combat_layout.addWidget(self.mana_bar)

        level_row = QHBoxLayout()
        level_row.setSpacing(10)
        self.level_badge = QLabel("Lv.1")
        self.level_badge.setObjectName("levelBadge")
        self.level_badge.setFixedSize(52, 52)
        self.level_badge.setAlignment(Qt.AlignCenter)
        level_row.addWidget(self.level_badge)
        exp_col = QVBoxLayout()
        exp_col.setSpacing(3)
        self.exp_bar = QProgressBar()
        self.exp_bar.setObjectName("expBar")
        self.exp_bar.setRange(0, 1000)
        self.exp_bar.setTextVisible(False)
        exp_col.addWidget(self.exp_bar)
        self.exp_label = QLabel("经验 0 · 下一级 9")
        self.exp_label.setObjectName("panelHint")
        exp_col.addWidget(self.exp_label)
        self.exp_bar.setToolTip("等级 = floor(经验^0.32)。经验不会清零。")
        level_row.addLayout(exp_col, 1)
        combat_layout.addLayout(level_row)

        gold_row = QHBoxLayout()
        gold_row.setSpacing(6)
        coin = QLabel()
        coin.setPixmap(pixmap("I_GoldCoin.png", 22))
        coin.setFixedSize(24, 24)
        gold_row.addWidget(coin)
        self.gold_label = QLabel("0")
        self.gold_label.setObjectName("goldValue")
        self.gold_label.setToolTip("金币")
        gold_row.addWidget(self.gold_label)
        gold_row.addStretch(1)
        self.prestige_label = QLabel("声望 0")
        self.prestige_label.setObjectName("prestigeValue")
        self.prestige_label.setToolTip("声望会保留到重置之后；每次攻击额外获得 声望×10 经验。")
        gold_row.addWidget(self.prestige_label)
        combat_layout.addLayout(gold_row)

        self.dps_label = QLabel("每秒伤害 +0")
        self.dps_label.setObjectName("dpsValue")
        self.dps_label.setToolTip("所有佣兵每秒造成的总伤害（不含毒液与点击）。")
        combat_layout.addWidget(self.dps_label)
        layout.addWidget(combat)

        # ---- attributes panel ----------------------------------------------
        attrs, attrs_layout = self._panel("属性升级")
        points_row = QHBoxLayout()
        points_icon = QLabel()
        points_icon.setPixmap(pixmap("S_Holy03.png", 18))
        points_icon.setFixedSize(20, 20)
        points_row.addWidget(points_icon)
        self.points_label = QLabel("可用升级点：0")
        self.points_label.setObjectName("pointsValue")
        points_row.addWidget(self.points_label)
        points_row.addStretch(1)
        attrs_layout.addLayout(points_row)

        self.stat_value_labels: dict[str, QLabel] = {}
        self.stat_add_buttons: dict[str, QPushButton] = {}
        stat_rows = (
            ("dmg", "S_Sword07.png", "攻击力", "每点 +1 点击伤害。点击造成伤害时也会受到老鼠反击。"),
            ("def", "E_Wood03.png", "护甲", "每点 +1 护甲；老鼠伤害 = 1 - 护甲/(护甲+100) + 等级/2000。"),
            ("magic", "icon_89.png", "魔法", "提高技能效果并略微降低技能消耗；达到技能要求后才能施放。"),
            ("luck", "icon_59.png", "幸运", "提高物品掉落频率；幸运值达到 100 解锁合成栏。"),
        )
        for key, icon_rel, title, tooltip in stat_rows:
            row = QHBoxLayout()
            row.setSpacing(7)
            ic = QLabel()
            ic.setPixmap(pixmap(icon_rel, 22))
            ic.setFixedSize(24, 24)
            ic.setToolTip(tooltip)
            row.addWidget(ic)
            name = QLabel(title)
            name.setObjectName("statName")
            name.setFixedWidth(52)
            name.setToolTip(tooltip)
            row.addWidget(name)
            value = QLabel("0")
            value.setObjectName("statValue")
            value.setToolTip(tooltip)
            row.addWidget(value, 1)
            btn = QPushButton("+")
            btn.setObjectName("addButton")
            btn.setCursor(Qt.PointingHandCursor)
            btn.setToolTip(f"花费 1 点升级点增加{title}。")
            btn.clicked.connect(lambda _checked=False, k=key: self._add_point(k))
            row.addWidget(btn)
            attrs_layout.addLayout(row)
            self.stat_value_labels[key] = value
            self.stat_add_buttons[key] = btn

        self.reset_points_btn = QPushButton(f"重置属性（{main.fmt_num(main.POINT_RESET_COST)} 金币）")
        self.reset_points_btn.setObjectName("resetPointsButton")
        self.reset_points_btn.setToolTip("返还全部已分配的属性点；需要 100,000 金币。")
        self.reset_points_btn.setCursor(Qt.PointingHandCursor)
        self.reset_points_btn.clicked.connect(self._reset_points)
        attrs_layout.addWidget(self.reset_points_btn)
        layout.addWidget(attrs)

        # ---- log panel ------------------------------------------------------
        log_panel, log_layout = self._panel("日志")
        self.log_view = QPlainTextEdit()
        self.log_view.setObjectName("logView")
        self.log_view.setReadOnly(True)
        self.log_view.setMaximumBlockCount(160)
        self.log_view.setMinimumHeight(112)
        self.log_view.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.log_view.setFocusPolicy(Qt.NoFocus)
        log_layout.addWidget(self.log_view, 1)
        layout.addWidget(log_panel, 1)
        return column

    def _build_middle_column(self) -> QWidget:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setFixedWidth(440)
        scroll.setStyleSheet("QScrollArea { background: transparent; border: none; }")
        content = QWidget()
        content.setObjectName("scrollContent")
        content.setStyleSheet("QWidget#scrollContent { background: transparent; }")
        layout = QVBoxLayout(content)
        layout.setContentsMargins(0, 0, 2, 0)
        layout.setSpacing(10)
        scroll.setWidget(content)
        self.middle_scroll = scroll

        # ---- equipment ------------------------------------------------------
        equip_panel, equip_layout = self._panel("装备", "左键卸下 · 右键放入合成区")
        equip_row = QHBoxLayout()
        equip_row.setSpacing(6)
        self.equip_slots: list[EquipSlot] = []
        for idx in range(5):
            slot_widget = EquipSlot(idx)
            slot_widget.clicked.connect(lambda i=idx: self._on_equip_clicked(i))
            slot_widget.rightClicked.connect(
                lambda pos, i=idx: self._on_equip_right_clicked(i, pos)
            )
            equip_row.addWidget(slot_widget)
            self.equip_slots.append(slot_widget)
        equip_row.addStretch(1)
        equip_layout.addLayout(equip_row)
        layout.addWidget(equip_panel)

        # ---- spells ---------------------------------------------------------
        self.spell_panel, spell_layout = self._panel("魔法技能", "装备法杖后解锁 · 快捷键 1-6")
        spell_grid = QGridLayout()
        spell_grid.setHorizontalSpacing(7)
        spell_grid.setVerticalSpacing(7)
        self.spell_buttons: dict[str, IconActionButton] = {}
        for idx, name in enumerate(main.SPELL_ORDER):
            btn = IconActionButton(width=128, height=72, icon_size=30)
            btn.clicked.connect(lambda n=name: self._cast_spell(n))
            spell_grid.addWidget(btn, idx // 3, idx % 3)
            self.spell_buttons[name] = btn
        spell_layout.addLayout(spell_grid)
        layout.addWidget(self.spell_panel)

        # ---- crafting -------------------------------------------------------
        self.craft_panel, craft_layout = self._panel("合成区", "幸运值达到 100 后开启")
        cube_row = QHBoxLayout()
        cube_row.setSpacing(7)
        self.cube_slots: list[CubeSlot] = []
        for idx in range(main.MAX_CUBE):
            cube_widget = CubeSlot(idx)
            cube_widget.clicked.connect(lambda i=idx: self._take_from_cube(i))
            cube_row.addWidget(cube_widget)
            self.cube_slots.append(cube_widget)
        cube_row.addStretch(1)
        buttons_col = QVBoxLayout()
        buttons_col.setSpacing(5)
        self.craft_btn = QPushButton("合成")
        self.craft_btn.setObjectName("craftButton")
        self.craft_btn.setIcon(icon("icon_84.png", 18))
        self.craft_btn.setIconSize(QSize(18, 18))
        self.craft_btn.setCursor(Qt.PointingHandCursor)
        self.craft_btn.setToolTip("按配方顺序尝试合成；每次只结算第一个匹配的配方。")
        self.craft_btn.clicked.connect(self._craft)
        buttons_col.addWidget(self.craft_btn)
        self.clear_cube_btn = QPushButton("全部取出")
        self.clear_cube_btn.setObjectName("miniButton")
        self.clear_cube_btn.setCursor(Qt.PointingHandCursor)
        self.clear_cube_btn.setToolTip("把合成区里的物品全部放回背包。")
        self.clear_cube_btn.clicked.connect(self._clear_cube)
        buttons_col.addWidget(self.clear_cube_btn)
        buttons_col.addStretch(1)
        cube_row.addLayout(buttons_col)
        craft_layout.addLayout(cube_row)
        recipe_hint = QLabel(
            "紫装 = 蓝装（或黄装）+ 煤 + 对应材料 · 传奇 = 蓝装 + 黄装 + 水晶 · 护身符 = 项链 + 2 水晶"
        )
        recipe_hint.setObjectName("recipeHint")
        recipe_hint.setWordWrap(True)
        craft_layout.addWidget(recipe_hint)
        layout.addWidget(self.craft_panel)

        # ---- talismans ------------------------------------------------------
        self.talisman_panel, talisman_layout = self._panel(
            "护身符", "全身 5 件恶魔装备后开启"
        )
        talisman_row = QHBoxLayout()
        talisman_row.setSpacing(7)
        self.talisman_slots: list[TalismanSlot] = []
        for idx in range(5):
            slot_widget = TalismanSlot(idx)
            talisman_row.addWidget(slot_widget)
            self.talisman_slots.append(slot_widget)
        talisman_row.addStretch(1)
        talisman_layout.addLayout(talisman_row)
        layout.addWidget(self.talisman_panel)

        # ---- mercenaries ----------------------------------------------------
        merc_panel, merc_layout = self._panel("佣兵", "每秒独立攻击一次")
        merc_row = QHBoxLayout()
        merc_row.setSpacing(6)
        self.merc_buttons: list[IconActionButton] = []
        for idx in range(4):
            btn = IconActionButton(width=96, height=88, icon_size=36)
            btn.clicked.connect(lambda i=idx: self._buy_merc(i))
            merc_row.addWidget(btn)
            self.merc_buttons.append(btn)
        merc_layout.addLayout(merc_row)
        layout.addWidget(merc_panel)

        # ---- potions --------------------------------------------------------
        potion_panel, potion_layout = self._panel("药水", "Q / W")
        potion_row = QHBoxLayout()
        potion_row.setSpacing(8)
        self.potion_buttons: dict[str, IconActionButton] = {}
        health_btn = IconActionButton(width=155, height=68, icon_size=30)
        health_btn.clicked.connect(self._drink_health)
        mana_btn = IconActionButton(width=155, height=68, icon_size=30)
        mana_btn.clicked.connect(self._drink_mana)
        potion_row.addWidget(health_btn)
        potion_row.addWidget(mana_btn)
        potion_row.addStretch(1)
        potion_layout.addLayout(potion_row)
        self.potion_buttons["health"] = health_btn
        self.potion_buttons["mana"] = mana_btn
        layout.addWidget(potion_panel)

        # ---- progress guide -------------------------------------------------
        guide_panel, guide_layout = self._panel("进度指引")
        self.guide_label = QLabel()
        self.guide_label.setObjectName("guideLabel")
        self.guide_label.setTextFormat(Qt.RichText)
        self.guide_label.setWordWrap(True)
        guide_layout.addWidget(self.guide_label)
        layout.addWidget(guide_panel)

        layout.addStretch(1)
        return scroll

    def _build_right_column(self) -> QWidget:
        panel, layout = self._panel("背包")
        layout.setContentsMargins(12, 10, 12, 10)
        # The title row: title + count + buttons
        header_row = layout.itemAt(0).layout()
        # Replace the default header's stretch with controls: find title label
        title_widget = header_row.itemAt(0).widget()
        header_row.removeWidget(title_widget)
        title_widget.setParent(panel)
        header_row.insertWidget(0, title_widget)
        self.inv_count_label = QLabel("0 / 8")
        self.inv_count_label.setObjectName("panelHint")
        header_row.insertWidget(1, self.inv_count_label)

        self.sell_all_btn = QPushButton("出售蓝/黄")
        self.sell_all_btn.setObjectName("toolButton")
        self.sell_all_btn.setIcon(icon("I_Chest02.png", 16))
        self.sell_all_btn.setIconSize(QSize(16, 16))
        self.sell_all_btn.setCursor(Qt.PointingHandCursor)
        self.sell_all_btn.setToolTip("卖掉除传奇、恶魔、材料和项链之外的所有装备（蓝装与黄装）。")
        self.sell_all_btn.clicked.connect(self._sell_all)
        header_row.addWidget(self.sell_all_btn)

        self.buy_space_btn = QPushButton("扩容 +4")
        self.buy_space_btn.setObjectName("toolButton")
        self.buy_space_btn.setIcon(icon("I_Chest01.png", 16))
        self.buy_space_btn.setIconSize(QSize(16, 16))
        self.buy_space_btn.setCursor(Qt.PointingHandCursor)
        self.buy_space_btn.clicked.connect(self._buy_space)
        header_row.addWidget(self.buy_space_btn)

        filter_row = QHBoxLayout()
        filter_row.setSpacing(8)
        filter_label = QLabel("掉落过滤")
        filter_label.setObjectName("panelHint")
        filter_row.addWidget(filter_label)
        self.filter_magic = QCheckBox("蓝装")
        self.filter_magic.setObjectName("filterMagic")
        self.filter_magic.setToolTip("勾选后掉落蓝色（魔法）装备。")
        self.filter_rare = QCheckBox("黄装")
        self.filter_rare.setObjectName("filterRare")
        self.filter_rare.setToolTip("勾选后掉落黄色（稀有）装备。")
        self.filter_legendary = QCheckBox("橙装/材料")
        self.filter_legendary.setObjectName("filterLegendary")
        self.filter_legendary.setToolTip("勾选后掉落橙色（传奇）装备；同时也是材料与项链掉落的总开关。")
        self.filter_magic.toggled.connect(lambda c: self._on_filter("magic", c))
        self.filter_rare.toggled.connect(lambda c: self._on_filter("rare", c))
        self.filter_legendary.toggled.connect(lambda c: self._on_filter("legendary", c))
        filter_row.addWidget(self.filter_magic)
        filter_row.addWidget(self.filter_rare)
        filter_row.addWidget(self.filter_legendary)
        filter_row.addStretch(1)
        layout.addLayout(filter_row)

        self.inv_scroll = QScrollArea()
        self.inv_scroll.setObjectName("invScroll")
        self.inv_scroll.setWidgetResizable(True)
        self.inv_scroll.setFrameShape(QFrame.NoFrame)
        self.inv_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.inv_scroll.setStyleSheet("QScrollArea { background: transparent; border: none; }")
        self.inv_container = QWidget()
        self.inv_container.setObjectName("invContainer")
        self.inv_container.setStyleSheet("QWidget#invContainer { background: transparent; }")
        self.inv_grid = QGridLayout(self.inv_container)
        self.inv_grid.setContentsMargins(2, 4, 2, 4)
        self.inv_grid.setHorizontalSpacing(6)
        self.inv_grid.setVerticalSpacing(6)
        self.inv_grid.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        self.inv_scroll.setWidget(self.inv_container)
        layout.addWidget(self.inv_scroll, 1)

        inv_hint = QLabel("卡片下方按钮：装备（人形）· 合成（齿轮）· 出售（金币）")
        inv_hint.setObjectName("hint")
        inv_hint.setWordWrap(True)
        layout.addWidget(inv_hint)
        return panel

    def _setup_shortcuts(self) -> None:
        for hotkey, spell_name in main.SPELL_BY_HOTKEY.items():
            shortcut = QShortcut(QKeySequence(hotkey), self)
            shortcut.activated.connect(lambda n=spell_name: self._cast_spell(n))
        QShortcut(QKeySequence("Q"), self).activated.connect(self._drink_health)
        QShortcut(QKeySequence("W"), self).activated.connect(self._drink_mana)
        QShortcut(QKeySequence("Ctrl+S"), self).activated.connect(self._manual_save)
        QShortcut(QKeySequence("F1"), self).activated.connect(self._open_help)

    # ------------------------------------------------------------- helpers
    def _flash_status(self, text: str, ms: int = 2200) -> None:
        self._status_token += 1
        token = self._status_token
        self.status_label.setText(text)
        QTimer.singleShot(ms, lambda: self._restore_status(token))

    def _restore_status(self, token: int) -> None:
        if token == self._status_token:
            self.status_label.setText(self._default_status)

    def _set_default_status(self, text: str) -> None:
        self._default_status = text
        self._status_token += 1
        self.status_label.setText(text)

    def _force_refresh_all(self) -> None:
        self._inv_rev_seen = -1
        self._cube_rev_seen = -1
        self._upgrade_rev_seen = -1
        self._equip_rev_seen = -1
        self._filter_sig = None
        self._level_tier_seen = -1
        self._sync_log_view(initial=True)
        self.refresh_ui()

    def _now(self) -> float:
        return time.monotonic()

    def _on_tick(self) -> None:
        if self._loading:
            return
        try:
            self.rat.tick(self.player, now=self._now())
        except Exception as exc:  # keep the UI alive on unexpected state
            self.player.logs.NewLog(f"运行出错：{exc}")
            self._flash_status("发生错误，详见日志")
        self.refresh_ui()

    # -------------------------------------------------------------- refresh
    def refresh_ui(self) -> None:
        if self._loading:
            return
        p = self.player
        now = self._now()

        # Level colour tier / rat button
        tier_idx = min(len(LEVEL_COLORS) - 1, p.level // 10)
        if tier_idx != self._level_tier_seen:
            self._level_tier_seen = tier_idx
            for widget in (self.rat_btn, self.level_badge):
                widget.setProperty("levelTier", str(tier_idx))
                repolish(widget)

        # HP / mana / exp
        hp_value = int(round(max(0.0, min(main.MAX_HP, p.hp)) * 10))
        self.hp_bar.setValue(hp_value)
        self.hp_bar.setFormat(f"生命 {p.hp:.0f} / {int(main.MAX_HP)}")
        mana_value = int(round(max(0.0, min(main.MAX_MANA, p.mana)) * 10))
        self.mana_bar.setValue(mana_value)
        self.mana_bar.setFormat(f"魔法 {p.mana:.0f} / {int(main.MAX_MANA)}")
        self.exp_bar.setValue(int(round(p.exp_progress * 1000)))
        self.exp_label.setText(
            f"经验 {main.fmt_num(int(p.exp))} · 下一级 {main.fmt_num(p.exp_to_next)}"
        )
        self.level_badge.setText(f"Lv.{p.level}")
        self.level_badge.setToolTip(
            f"等级 {p.level}\n升级点：每 3 级 +1（累计 {p.total_points} 点）\n"
            f"经验不会清零；等级 = floor(经验^0.32)"
        )

        can_click = p.hp > 1.0
        self.rat_btn.setEnabled(can_click)
        if can_click:
            self.rat_btn.setToolTip(
                f"点击老鼠：造成 {p.current_dmg(now):.0f} 点伤害，但会受到反击。\n"
                f"当前每秒伤害 +{p.dps}"
            )
        else:
            self.rat_btn.setToolTip(
                "你已经倒下了！等待自动恢复（每 3 秒 +1 HP）或喝生命药水，HP > 1 后才能继续点击。"
            )

        # Gold / prestige / dps
        self.gold_label.setText(main.fmt_num(p.gold))
        self.prestige_label.setText(f"声望 {p.prestige}")
        self.dps_label.setText(f"每秒伤害 +{p.dps}")

        # Attribute rows
        self.points_label.setText(f"可用升级点：{p.points}")
        dmg_text = f"{p.current_dmg(now):.0f}"
        if p.is_enchant_active(now):
            dmg_text = f"{p.dmg:.0f} ×3"
        self.stat_value_labels["dmg"].setText(dmg_text)
        self.stat_value_labels["def"].setText(f"{p.defence:.0f}")
        self.stat_value_labels["magic"].setText(f"{p.magic:.0f}")
        luck_text = f"{p.effective_luck(now):.0f}"
        if p.is_wealth_active(now):
            luck_text = f"{p.luck:.0f} ×2"
        self.stat_value_labels["luck"].setText(luck_text)
        for btn in self.stat_add_buttons.values():
            btn.setEnabled(p.points > 0)
        self.reset_points_btn.setEnabled(
            p.allocated_points > 0 and p.gold >= main.POINT_RESET_COST
        )
        self.reset_points_btn.setToolTip(
            f"返还 {p.allocated_points} 点已分配属性点；需要 {main.fmt_num(main.POINT_RESET_COST)} 金币。"
            if p.allocated_points > 0
            else "当前没有已分配的属性点。"
        )

        # Equipment slots
        if p.equipment_rev != self._equip_rev_seen:
            self._equip_rev_seen = p.equipment_rev
            for idx, slot_widget in enumerate(self.equip_slots):
                slot_widget.set_item(p.slot.EquipmentSlot[idx][1])

        # Spells
        has_staff = p.staff is not None
        self.spell_panel.setVisible(has_staff)
        for name in main.SPELL_ORDER:
            info = main.SPELL_INFO[name]
            btn = self.spell_buttons[name]
            cost = p.spell_cost(name)
            remaining = p.spell_remaining(name, now)
            active = info["duration"] > 0 and remaining > 0
            available = p.spell_available(name, now)
            if p.magic < info["req"]:
                sub = f"需魔法 {info['req']}"
            elif active:
                sub = f"剩 {max(1, math.ceil(remaining))} 秒"
            elif p.mana <= cost:
                sub = f"魔力不足 ({cost})"
            else:
                sub = f"{cost} 魔法"
            state = "active" if active else ("normal" if available else "disabled")
            tip = rich_tooltip(
                f"{info['name']}  [{info['hotkey']}]",
                [
                    info["desc"],
                    f"魔法要求：{info['req']}（当前 {p.magic:.0f}）",
                    f"消耗：{cost} 魔法（当前魔力 {p.mana:.0f}）",
                    "持续中，无法重复施放" if active else "",
                ],
                "点击或按对应数字键施放",
            )
            btn.set_content(
                info["icon"],
                f"{info['name']} [{info['hotkey']}]",
                sub,
                enabled=available,
                tooltip=tip,
                state=state,
            )

        # Crafting
        self.craft_panel.setVisible(p.crafting_enabled)
        if p.crafting_enabled:
            if p.cube_rev != self._cube_rev_seen:
                self._cube_rev_seen = p.cube_rev
                cube = p.cube
                for idx, slot_widget in enumerate(self.cube_slots):
                    slot_widget.set_item(cube[idx] if idx < len(cube) else None)
            cube_items = p.cube
            self.craft_btn.setEnabled(len(cube_items) > 0)
            self.clear_cube_btn.setEnabled(len(cube_items) > 0)
            self.craft_btn.setToolTip(
                "合成当前放入的物品。\n配方：紫装 / 魔法药水 / 献祭神龙 / 材料转化 / 传奇装备 / 护身符。"
            )

        # Talismans
        self.talisman_panel.setVisible(p.talismans_enabled)
        if p.talismans_enabled and p.upgrade_rev != self._upgrade_rev_seen:
            self._upgrade_rev_seen = p.upgrade_rev
            for idx, slot_widget in enumerate(self.talisman_slots):
                slot_widget.set_talisman(p.slot.UpgradeSlot[idx])

        # Mercenaries
        for idx, btn in enumerate(self.merc_buttons):
            mer_name = main.MERC_CN[main.MERC_ORDER[idx]]
            count = p.mercs[idx]
            price = p.merc_price(idx)
            can_buy = p.gold >= price
            lifetime = self.rat.merc_lifetime(p, idx)
            tip_lines = [
                main.MERC_DESCRIPTIONS[idx],
                f"每秒伤害：{count * main.MERC_DPS[idx]}（单只 {main.MERC_DPS[idx]}）",
                f"当前数量：{count}",
                f"下一只价格：{main.fmt_num(price)} 金币",
            ]
            if lifetime is not None and count > 0:
                started = p._merc_started[idx]
                if started >= 0:
                    left = max(0.0, lifetime - (now - started))
                    tip_lines.append(f"距离下一个死亡：约 {math.ceil(left)} 秒")
                tip_lines.append(f"基础寿命：{main.MERC_LIFETIME_TEXT[idx]}")
            elif lifetime is not None:
                tip_lines.append(f"寿命：{main.MERC_LIFETIME_TEXT[idx]}")
            else:
                tip_lines.append("寿命：不朽")
            if p.has_talisman(1) and idx != 3:
                tip_lines.append("耐力护身符：寿命 ×10")
            tip_lines.append("冰冻结界期间不会死亡")
            state = "active" if count > 0 and can_buy else ("normal" if can_buy else "disabled")
            btn.set_content(
                main.MERC_ICONS[main.MERC_ORDER[idx]],
                mer_name,
                f"×{count} · {compact_number(price)}",
                enabled=can_buy,
                tooltip=rich_tooltip(f"雇佣{mer_name}", tip_lines, "点击雇佣 1 只"),
                state=state,
            )

        # Potions
        health_btn = self.potion_buttons["health"]
        health_ok = p.potions > 0 and p.hp < main.MAX_HP
        health_btn.set_content(
            "P_Red02.png",
            "生命药水 [Q]",
            f"×{p.potions} · +10 HP",
            enabled=health_ok,
            tooltip=rich_tooltip(
                "生命药水",
                ["恢复 10 点生命；HP 已满时无法饮用。", f"持有：{p.potions}"],
                "按 Q 或点击饮用",
            ),
            state="normal" if health_ok else "disabled",
        )
        mana_btn = self.potion_buttons["mana"]
        mana_ok = p.manapotions > 0 and p.mana < main.MAX_MANA
        mana_btn.set_content(
            "P_Blue02.png",
            "魔法药水 [W]",
            f"×{p.manapotions} · +10 MP",
            enabled=mana_ok,
            tooltip=rich_tooltip(
                "魔法药水",
                ["恢复 10 点魔法；魔力已满时无法饮用。", f"持有：{p.manapotions}"],
                "按 W 或点击饮用",
            ),
            state="normal" if mana_ok else "disabled",
        )

        # Progress guide
        demonic_count = sum(
            1
            for _, eq in p.slot.EquipmentSlot
            if eq is not None and eq.tier == "tier-demonic"
        )
        green = "#6fe08a"
        red = "#e58a7c"
        gold = "#ffd86b"

        def flag(ok: bool, yes: str, no: str) -> str:
            return f"<span style='color:{green}'>{yes}</span>" if ok else f"<span style='color:{red}'>{no}</span>"

        guide = (
            f"法杖：{flag(has_staff, '已装备', '未装备')} → 解锁 6 个技能<br>"
            f"幸运值：<b style='color:{gold}'>{p.luck:.0f} / 100</b> → "
            f"{flag(p.crafting_enabled, '合成已解锁', '尚未解锁合成')}<br>"
            f"恶魔套装：<b style='color:{gold}'>{demonic_count} / 5</b> → "
            f"{flag(p.talismans_enabled, '护身符已解锁', '尚未解锁护身符')}<br>"
            f"护身符：<b style='color:{gold}'>{p.talisman_count} / 5</b> · "
            f"每秒伤害：<b style='color:{gold}'>{p.dps}</b> · "
            f"点击伤害：<b style='color:{gold}'>{p.current_dmg(now):.0f}</b>"
        )
        self.guide_label.setText(guide)

        # Inventory header/filters
        used = p.inventory_slots_used()
        self.inv_count_label.setText(f"{used} / {p.inventory_size}")
        self.inv_count_label.setToolTip(
            f"已用 {used} 格，共 {p.inventory_size} 格；同种材料叠加只占 1 格。"
        )
        self.inv_count_label.setProperty("over", used >= p.inventory_size)
        cost = p.inventory_cost
        self.buy_space_btn.setText(f"扩容 +4 · {compact_number(cost)}")
        self.buy_space_btn.setToolTip(
            f"花费 {main.fmt_num(cost)} 金币，背包 +4 格（当前 {p.inventory_size} 格）。"
        )
        self.buy_space_btn.setEnabled(p.gold >= cost)
        sellable = sum(
            1
            for it in p.inventory
            if it.is_equipment and it.tier in ("tier-magic", "tier-rare")
        )
        self.sell_all_btn.setEnabled(sellable > 0)
        self.sell_all_btn.setToolTip(
            f"出售当前 {sellable} 件蓝/黄装备；保留传奇、恶魔、材料和项链。"
        )

        filter_sig = (
            bool(p.loot_filters["magic"]),
            bool(p.loot_filters["rare"]),
            bool(p.loot_filters["legendary"]),
            bool(p.loot_filters["material"]),
        )
        if filter_sig != self._filter_sig:
            self._filter_sig = filter_sig
            for checkbox, key in (
                (self.filter_magic, "magic"),
                (self.filter_rare, "rare"),
                (self.filter_legendary, "legendary"),
            ):
                checkbox.blockSignals(True)
                checkbox.setChecked(bool(p.loot_filters[key]))
                checkbox.blockSignals(False)

        # Inventory grid
        if p.inventory_rev != self._inv_rev_seen:
            self._rebuild_inventory()

        # Logs
        self._sync_log_view()

    def _sync_log_view(self, initial: bool = False) -> None:
        logs = self.player.logs.LogList
        if initial:
            self.log_view.setPlainText("\n".join(logs))
            self._log_seen = list(logs)
            if logs:
                self.log_view.verticalScrollBar().setValue(
                    self.log_view.verticalScrollBar().maximum()
                )
            return
        if logs == self._log_seen:
            return
        if len(logs) >= len(self._log_seen) and logs[: len(self._log_seen)] == self._log_seen:
            for line in logs[len(self._log_seen) :]:
                self.log_view.appendPlainText(line)
        else:
            self.log_view.setPlainText("\n".join(logs))
        self._log_seen = list(logs)
        self.log_view.verticalScrollBar().setValue(
            self.log_view.verticalScrollBar().maximum()
        )

    def _rebuild_inventory(self) -> None:
        p = self.player
        while self.inv_grid.count():
            entry = self.inv_grid.takeAt(0)
            widget = entry.widget()
            if widget is not None:
                widget.hide()
                widget.setParent(None)
                widget.deleteLater()
        if not p.inventory:
            empty = QLabel("背包是空的。\n点击老鼠或雇佣佣兵来获得战利品。")
            empty.setObjectName("emptyHint")
            empty.setAlignment(Qt.AlignCenter)
            empty.setWordWrap(True)
            empty.setMinimumHeight(120)
            self.inv_grid.addWidget(empty, 0, 0, 2, 4)
            self.inv_grid.addItem(
                QSpacerItem(1, 1, QSizePolicy.Minimum, QSizePolicy.Expanding), 2, 0, 1, 4
            )
        else:
            for idx, it in enumerate(p.inventory):
                card = ItemCard(
                    it,
                    on_equip=self._equip_from_inventory,
                    on_craft=self._to_cube,
                    on_sell=self._sell_item,
                )
                row, col = divmod(idx, 4)
                self.inv_grid.addWidget(card, row, col, alignment=Qt.AlignTop | Qt.AlignLeft)
            rows = (len(p.inventory) + 3) // 4
            self.inv_grid.addItem(
                QSpacerItem(1, 1, QSizePolicy.Minimum, QSizePolicy.Expanding), rows, 0, 1, 4
            )
        self._inv_rev_seen = p.inventory_rev

    # --------------------------------------------------------------- actions
    def _on_rat_click(self) -> None:
        p = self.player
        if p.hp <= 1.0:
            self._flash_status("你已经倒下了，等待回血或使用生命药水")
            return
        self.rat.click(p, now=self._now())
        self.refresh_ui()

    def _add_point(self, stat: str) -> None:
        if self.player.add_point(stat):
            self.refresh_ui()
        else:
            self._flash_status("没有可用的升级点")

    def _reset_points(self) -> None:
        p = self.player
        if p.reset_points():
            self.refresh_ui()
            self._flash_status("属性点已重置")
        else:
            if p.gold < main.POINT_RESET_COST:
                self._flash_status("金币不足：重置属性需要 100,000 金币")
            else:
                self._flash_status("没有已分配的属性点")

    def _cast_spell(self, name: str) -> None:
        p = self.player
        now = self._now()
        info = main.SPELL_INFO[name]
        if p.magic < info["req"]:
            self._flash_status(f"需要 {info['req']} 点魔法值才能使用{info['name']}")
            return
        cost = p.spell_cost(name)
        if not (p.mana > cost):
            self._flash_status(f"魔力不足：{info['name']} 需要 {cost} 点魔法")
            return
        if info["duration"] > 0 and p.spell_remaining(name, now) > 0:
            self._flash_status(f"{info['name']} 仍在生效中")
            return
        if self.rat.spell(p, name, now=now):
            self.refresh_ui()
        else:
            self._flash_status("暂时无法施放该技能")

    def _buy_merc(self, index: int) -> None:
        p = self.player
        now = self._now()
        if self.rat.buy_merc(p, index, now=now):
            self._flash_status(f"雇佣了 1 个{main.MERC_CN[main.MERC_ORDER[index]]}")
            self.refresh_ui()
        else:
            self._flash_status("金币不足，无法雇佣")

    def _drink_health(self) -> None:
        p = self.player
        if p.drink_potion():
            self._flash_status("恢复了 10 点生命")
            self.refresh_ui()
        else:
            if p.potions <= 0:
                self._flash_status("没有生命药水")
            else:
                self._flash_status("生命值已满，无需饮用")

    def _drink_mana(self) -> None:
        p = self.player
        if p.drink_mana_potion():
            self._flash_status("恢复了 10 点魔法")
            self.refresh_ui()
        else:
            if p.manapotions <= 0:
                self._flash_status("没有魔法药水")
            else:
                self._flash_status("魔力已满，无需饮用")

    def _equip_from_inventory(self, item_obj: main.item) -> None:
        if self.player.equip(item_obj):
            self._flash_status(f"已装备 {item_obj.full_name}")
        else:
            self._flash_status("无法装备该物品")
        self.refresh_ui()

    def _to_cube(self, item_obj: main.item) -> None:
        if self.player.to_cube(item_obj):
            self._flash_status(f"已将 {item_obj.display_name} 放入合成区")
        else:
            self._flash_status("无法放入合成区（背包已满或物品不存在）")
        self.refresh_ui()

    def _sell_item(self, item_obj: main.item) -> None:
        price = self.player.sell_item(item_obj)
        if price:
            self._flash_status(f"出售获得 {main.fmt_num(price)} 金币")
        self.refresh_ui()

    def _take_from_cube(self, index: int) -> None:
        if self.player.take_from_cube(index):
            self.refresh_ui()
        else:
            self._flash_status("背包已满，无法取回")

    def _clear_cube(self) -> None:
        if self.player.clear_cube():
            self.refresh_ui()
        else:
            self._flash_status("背包已满，无法全部取出")

    def _craft(self) -> None:
        if self.player.craft():
            self.refresh_ui()
            self._flash_status("合成成功")
        else:
            self.refresh_ui()
            self._flash_status("没有匹配的配方，详见日志")

    def _buy_space(self) -> None:
        p = self.player
        if p.buy_space():
            self.refresh_ui()
            self._flash_status(f"背包已扩容至 {p.inventory_size} 格")
        else:
            self._flash_status("金币不足，无法扩容")

    def _sell_all(self) -> None:
        gained = self.player.sell_all()
        self.refresh_ui()
        if gained:
            self._flash_status(f"批量出售获得 {main.fmt_num(gained)} 金币")
        else:
            self._flash_status("没有可以批量出售的装备")

    def _on_equip_clicked(self, idx: int) -> None:
        if self.player.unequip(idx):
            self.refresh_ui()
        else:
            current = self.player.slot.EquipmentSlot[idx][1]
            if current is None:
                self._flash_status("该槽位没有装备")
            else:
                self._flash_status("背包已满，无法卸下")

    def _on_equip_right_clicked(self, idx: int, pos: QPoint) -> None:
        current = self.player.slot.EquipmentSlot[idx][1]
        if current is None:
            return
        menu = QMenu(self)
        menu.setStyleSheet(STYLESHEET)
        unequip_action = QAction("卸下", menu)
        craft_action = QAction("放入合成区", menu)
        menu.addAction(unequip_action)
        menu.addAction(craft_action)
        chosen = menu.exec_(pos)
        if chosen is unequip_action:
            self._on_equip_clicked(idx)
        elif chosen is craft_action:
            if self.player.move_equipment_to_cube(idx):
                self.refresh_ui()
                self._flash_status(f"已将 {current.display_name} 放入合成区")
            else:
                self._flash_status("背包已满，无法放入合成区")

    def _on_filter(self, key: str, checked: bool) -> None:
        if self._loading:
            return
        self.player.loot_filters[key] = bool(checked)
        # Orange checkbox also gates materials/necklaces; keep its material
        # flag in sync so the two filters cannot disagree.
        if key == "legendary":
            self.player.loot_filters["material"] = bool(checked)
        self._filter_sig = None
        names = {"magic": "蓝装", "rare": "黄装", "legendary": "橙装/材料"}
        self._flash_status(f"掉落过滤：{names.get(key, key)} {'开启' if checked else '关闭'}")

    # ------------------------------------------------------------ save/reset
    def _manual_save(self) -> None:
        self._save(show_status=True)

    def _autosave(self) -> None:
        if self._loading or self._closing:
            return
        self._save(show_status=True, quiet=True)

    def _save(self, show_status: bool = True, quiet: bool = False) -> bool:
        ok = self.player.save(self.save_path)
        if ok:
            self._set_default_status(f"已保存 · {time.strftime('%H:%M:%S')}")
        else:
            self._flash_status("保存失败，请检查存档路径")
        return ok

    def _open_help(self) -> None:
        dialog = HelpDialog(self)
        dialog.exec_()

    def _reset_game(self) -> None:
        reply = QMessageBox.question(
            self,
            "重置游戏",
            "你将会失去你的游戏进度！（除了声望）\n\n"
            "等级、金币、装备、材料、佣兵、护身符与技能状态都会被清空，声望会保留。\n"
            "确定要重置吗？",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if reply != QMessageBox.Yes:
            return
        self.player.reset_progress()
        self._force_refresh_all()
        self._save(show_status=True, quiet=True)
        self._flash_status("游戏已重置，声望已保留", 3000)

    def closeEvent(self, event) -> None:  # noqa: N802
        if not self._closing:
            self._closing = True
            try:
                self.player.save(self.save_path)
            except Exception:
                pass
        super().closeEvent(event)


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def main_entry(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="无尽的灭鼠大战 Python/PyQt5 复刻版")
    parser.add_argument(
        "--save",
        default=str(main.DEFAULT_SAVE_PATH),
        help="存档文件路径（默认：项目目录下的 savegame.json）",
    )
    parser.add_argument(
        "--fresh",
        action="store_true",
        help="忽略现有存档，开始新游戏",
    )
    args = parser.parse_args(argv)

    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)
    app = QApplication(sys.argv if argv is None else [sys.argv[0]] + list(argv))
    app.setStyle("Fusion")
    app.setFont(QFont("Microsoft YaHei UI", 10))
    window = RatClickerWindow(save_path=args.save, fresh=args.fresh)
    window.show()
    return app.exec_()


if __name__ == "__main__":
    raise SystemExit(main_entry())
