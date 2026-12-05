from PyQt6.QtWidgets import (
    QTreeWidgetItem, QTableWidgetItem, QDoubleSpinBox, QComboBox, QHBoxLayout, QWidget)
from modules.consts import UNITS, MAX_KBPS
from PyQt6.QtCore import Qt
from modules.core import (
    approximate_byte_size
)


class TorrentFileTreeItem(QTreeWidgetItem):
    def __init__(self, texts, is_folder: bool = False):
        super().__init__(texts)
        self._is_folder = is_folder

    def __lt__(self, other):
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
            return getattr(self, "_progress", 0) < getattr(other, "_progress", 0)

        return super().__lt__(other)


class TorrentFileItem(QTableWidgetItem):
    def __init__(self, text: str, sort_value):
        super().__init__(text)
        if hasattr(sort_value, "value"):
            self._sort_value = sort_value.value
        else:
            self._sort_value = sort_value

    def __lt__(self, other):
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
    Числовое поле + выбор единиц (КБ/с, МБ/с, ГБ/с).
    Внутри хранит значение в КБ/с. 0 = без лимита.
    """

    def __init__(self, parent=None):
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
        return UNITS[self._unit.currentIndex()][1]

    def _on_unit_changed(self, new_index: int):
        """Пересчёт: значение в КБ/с остаётся тем же, меняется отображение."""
        kbps = self._spin.value() * UNITS[self._last_unit_index][1]
        factor = UNITS[new_index][1]
        self._last_unit_index = new_index
        self._spin.blockSignals(True)
        self._spin.setRange(0, MAX_KBPS / factor)
        self._spin.setValue(kbps / factor)
        self._spin.blockSignals(False)

    def value_bps(self) -> int:
        """Значение в Б/с (каноническая единица для хранения)."""
        return int(round(self._spin.value() * self._unit_factor())) * 1024

    def set_value_bps(self, bps: float):
        """Установить значение из Б/с, подобрав удобную единицу."""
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
