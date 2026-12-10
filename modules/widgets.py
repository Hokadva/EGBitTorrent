"""File that include custom widgets for UI"""
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (QComboBox, QDoubleSpinBox, QHBoxLayout,
                             QTableWidget, QTableWidgetItem, QTreeWidgetItem,
                             QWidget)

from modules.consts import MAX_KBPS, UNITS
from modules.core import approximate_byte_size


class TorrentFileTreeItem(QTreeWidgetItem):
    """
    Class that contain params of item in torrent file tree
    """
    def __init__(self, texts, is_folder: bool = False):
        """class initialization"""
        super().__init__(texts)
        self._is_folder = is_folder

    def __lt__(self, other):
        """lt magic func, compare two files by their params"""
        tree = self.treeWidget()
        if tree is None:
            return super().__lt__(other)

        column = tree.sortColumn()
        order = tree.header().sortIndicatorOrder()
        ascending = (order == Qt.SortOrder.AscendingOrder)

        other_is_folder = getattr(other, "_is_folder", False)

        if self._is_folder != other_is_folder:
            if ascending:
                return self._is_folder
            else:
                return not self._is_folder

        if column == 0:
            return self.text(0).lower() < other.text(0).lower()

        elif column == 1:
            return approximate_byte_size(
                self.text(1)) < approximate_byte_size(other.text(1))

        elif column == 2:
            return getattr(self, "_progress", 0) < getattr(
                other, "_progress", 0)

        return super().__lt__(other)


class TorrentFileItem(QTableWidgetItem):
    """Torrent tree item widget, keeps it in itself torrent params"""
    def __init__(self, text: str, sort_value):
        """class initialization"""
        super().__init__(text)
        if hasattr(sort_value, "value"):
            self._sort_value = sort_value.value
        else:
            self._sort_value = sort_value

    def __lt__(self, other):
        """
        custon lt magic func, compare torrents by their params
        """
        table = self.tableWidget()
        if table is None:
            return super().__lt__(other)

        that = self._sort_value
        other = other._sort_value

        column = table.horizontalHeader().sortIndicatorSection()

        if column in (1, 2, 4, 5, 6, 7):
            try:
                return float(that) < float(other)
            except Exception:
                return True

        try:
            return that.text().lower() < other.text().lower()
        except Exception:
            try:
                return that.lower() < other.lower()
            except Exception:
                return str(that).lower() < str(other).lower()


class SpeedInput(QWidget):
    """
    Numeric field + unit selection (KB/s, MB/s, GB/s)
    It stores the value in KB/s inside. 0 = no limit
    """

    def __init__(self, parent=None):
        """class initialization"""
        super().__init__(parent)

        self._spin = QDoubleSpinBox()
        self._spin.setDecimals(2)
        self._spin.setRange(0, MAX_KBPS)
        self._spin.setSingleStep(1)
        self._spin.setSpecialValueText("0  (unlimited)")
        self._spin.setAlignment(Qt.AlignmentFlag.AlignRight)
        self._spin.setMinimumWidth(140)

        self._unit = QComboBox()
        for name, _ in UNITS:
            self._unit.addItem(name)
        self._unit.setCurrentIndex(1)

        self._unit.currentIndexChanged.connect(self._on_unit_changed)

        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(self._spin)
        row.addWidget(self._unit)

        self._last_unit_index = self._unit.currentIndex()

    def _unit_factor(self) -> int:
        """
        return value of the measurement value field
        """
        return UNITS[self._unit.currentIndex()][1]

    def _on_unit_changed(self, new_index: int):
        """
        Recalculation: the value in KB/s remains the same, the display changes
        """
        kbps = self._spin.value() * UNITS[self._last_unit_index][1]
        factor = UNITS[new_index][1]
        self._last_unit_index = new_index
        self._spin.blockSignals(True)
        self._spin.setRange(0, MAX_KBPS / factor)
        self._spin.setValue(kbps / factor)
        self._spin.blockSignals(False)

    def value_bps(self) -> int:
        """Value in B/s (canonical unit for storage)"""
        return int(round(self._spin.value() * self._unit_factor())) * 1024

    def set_value_bps(self, bps: float):
        """Set the value from B/s by choosing a convenient unit"""
        kbps = max(0.0, float(bps)) / 1024
        idx = 0
        for i in range(len(UNITS) - 1, -1, -1):
            if kbps >= UNITS[i][1]:
                idx = i
                break
        self._unit.blockSignals(True)
        self._unit.setCurrentIndex(idx)
        self._unit.blockSignals(False)
        self._last_unit_index = idx
        factor = UNITS[idx][1]
        self._spin.setRange(0, MAX_KBPS / factor)
        self._spin.setValue(kbps / factor)


class HotkeyRemoveWidget(QTableWidget):
    """custom QTableWidget with necessary hotkeys"""
    delete_requested = pyqtSignal()

    def keyPressEvent(self, e):
        """keyPressEvent"""
        if e.key() in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace):
            self.delete_requested.emit()
            e.accept()
            return

        return super().keyPressEvent(e)

    def mousePressEvent(self, event):
        """mousePressEvent"""
        index = self.indexAt(event.pos())
        if not index.isValid():
            self.clearSelection()
            self.setCurrentIndex(self.model().index(-1, -1))

        super().mousePressEvent(event)
