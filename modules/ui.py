"""UI file"""
import datetime
import os
import subprocess
import sys
from pathlib import Path
from typing import Callable, Optional

import qtawesome as qta
from PyQt6.QtCore import QSize, Qt, QUrl
from PyQt6.QtGui import QAction, QColor, QDesktopServices
from PyQt6.QtWidgets import (QAbstractItemView, QApplication, QCheckBox,
                             QComboBox, QDialog, QDialogButtonBox, QFileDialog,
                             QFormLayout, QGridLayout, QGroupBox, QHBoxLayout,
                             QHeaderView, QLabel, QLineEdit, QListWidget,
                             QMainWindow, QMenu, QMessageBox, QProgressBar,
                             QPushButton, QSizePolicy, QSplitter, QStatusBar,
                             QTableWidget, QTableWidgetItem, QTabWidget,
                             QTextBrowser, QTextEdit, QToolBar, QTreeWidget,
                             QVBoxLayout, QWidget)

import modules.consts as consts
from modules.core import (colorize, extract_magnet_name, find_common_root,
                          folder_remove, get_free_disk_space, human_rate,
                          human_size, new_root_if_necessary,
                          smart_folder_creating)
from modules.models import TorrentModel
from modules.settings_manager import SettingManager
from modules.themes import THEMES
from modules.torrent import DuplicateTorrentError, TorrentFile, TorrentState
from modules.torrent_engine import TorrentEngine
from modules.validator import (validate_magnet, validate_save_path,
                               validate_torrent_file)
from modules.widgets import *


class OkCancelMixin(QDialog):
    """Mixin that generate two buttons - Accept and Cancel"""
    def __init__(self, title: str, size_w: int, size_h: int, parent=None):
        """class initialization"""
        super().__init__(parent)

        self.setMinimumSize(size_w, size_h)
        self.setWindowTitle(title)

    def _create_buttons(self) -> QDialogButtonBox:
        """
        create buttons Accept and Cancel and put that in QDialogButtonBox
        """
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok
            | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.button(QDialogButtonBox.StandardButton.Ok
                       ).setText("Accept")
        buttons.button(QDialogButtonBox.StandardButton.Cancel
                       ).setText("Cancel")

        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

        return buttons


class CloseBtnMixin(QDialog):
    """Mixin that generate one button - close"""
    def __init__(self, title: str, size_w: int, size_h: int, parent=None):
        """class initialization"""
        super().__init__(parent)
        self.setWindowTitle(title)
        self.resize(size_w, size_h)
        self._build_ui()

    def _create_close_btn(self) -> QPushButton:
        """create close button"""
        btn_close = QPushButton("Close")
        btn_close.clicked.connect(self.accept)
        return btn_close

    def _build_ui(self):
        """Build the window UI"""
        ...


class RemoveTorrent(OkCancelMixin):
    """Remove torrent window"""
    def __init__(self, parent):
        """class initialization"""
        super().__init__("Remove torrent", 200, 100, parent)

        self._build_ui()

    def _build_ui(self):
        """create class ui"""
        remove_torrent_layout = QVBoxLayout()
        self.setLayout(remove_torrent_layout)

        confirm_label = QLabel(
            "Do you really want to delete these torrents")
        self._delete_file_checkbox = QCheckBox(
            "Also delete the uploaded files?")

        remove_torrent_layout.addWidget(confirm_label)
        remove_torrent_layout.addWidget(self._delete_file_checkbox)
        remove_torrent_layout.addWidget(self._create_buttons())

    @property
    def is_remove_files(self) -> bool:
        """return user decision"""
        return self._delete_file_checkbox.isChecked()


class AddMagnetWindow(OkCancelMixin):
    """Add magnet link window"""
    def __init__(self, parent):
        """class initialization"""
        super().__init__(
            "Add torrent by magnet link", 300, 200, parent)

        self._build_ui()

    def _build_ui(self):
        """Create window UI"""
        magnet_main_layout = QVBoxLayout()
        self.setLayout(magnet_main_layout)

        self._link_field = QTextEdit()
        self._link_field.clear()
        self._link_field.setPlaceholderText("magnet:?xt=urn:btih:...")

        magnet_main_layout.addWidget(self._link_field)
        magnet_main_layout.addWidget(self._create_buttons())

    @property
    def magnet_link(self):
        """Return magnet link from form"""
        print(self._link_field.toPlainText().strip())
        return self._link_field.toPlainText().strip()


class StaticWindow(CloseBtnMixin):
    """Statistic window"""
    def __init__(self, db, parent=None):
        """class initialization"""
        self.db = db
        super().__init__("Statistic", 300, 200, parent)

    def _build_ui(self):
        """Create window UI"""
        layout = QVBoxLayout(self)

        total_download, total_upload = self.db.total_traffic()

        labels = [
            ("User statistic: ", ""),
            ("Total upload: ", human_size(total_upload)),
            ("Total download: ", human_size(total_download)),
            (
                "Upload/Download ration: ", round(
                    total_upload / total_download if
                    total_download != 0 else 0, 2)),
            ("Total remove: ", self.db.total_remove),
            ("Total records: ", self.db.total_records)
        ]

        for base_text, text in labels:
            if isinstance(text, (int, float)):
                text = str(text)

            label = QLabel(base_text + text)
            layout.addWidget(label)

        layout.addWidget(self._create_close_btn())


class HistoryWindow(CloseBtnMixin):
    """History Window"""
    def __init__(self, db, parent=None):
        """class initialization"""
        self.db = db
        super().__init__("Torrent history", 900, 500, parent)

    def _build_ui(self):
        """Create window UI"""
        layout = QVBoxLayout(self)

        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(
            ["Name", "Size", "Save Path", "Added At", "Status"]
        )
        self.table.horizontalHeader().setSectionResizeMode(
            0, QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(
            2, QHeaderView.ResizeMode.Stretch)
        for i in [1, 3, 4]:
            self.table.horizontalHeader().setSectionResizeMode(
                i, QHeaderView.ResizeMode.ResizeToContents)

        self.table.verticalHeader().setVisible(False)
        self.table.setShowGrid(False)
        self.table.setAlternatingRowColors(True)
        self.table.setEditTriggers(
            QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows)

        layout.addWidget(self.table)

        btn_layout = QHBoxLayout()
        btn_clear = QPushButton("Clear All History")
        btn_clear.setIcon(
            qta.icon("fa5s.trash-alt", color=consts.AppColors.RED.value))
        btn_clear.clicked.connect(self._clear_history)

        btn_layout.addWidget(btn_clear)
        btn_layout.addStretch()
        btn_layout.addWidget(self._create_close_btn())
        layout.addLayout(btn_layout)

        self._load_history()

    def _load_history(self):
        """load history from database and display in table"""
        records = self.db.get_history()
        self.table.setRowCount(0)
        for record in records:
            (torrent_id, name, size, path, added,
             status, finished, removed, error) = record

            row = self.table.rowCount()
            self.table.insertRow(row)

            date_str = added[:16].replace("T", " ") if added else "-"

            self.table.setItem(row, 0, QTableWidgetItem(name))
            self.table.setItem(row, 1, QTableWidgetItem(human_size(size)))
            self.table.setItem(row, 2, QTableWidgetItem(path))
            self.table.setItem(row, 3, QTableWidgetItem(date_str))

            status_item = QTableWidgetItem(status.upper())
            if status == "completed":
                status_item.setForeground(QColor(consts.AppColors.GREEN.value))
            elif status == "removed":
                status_item.setForeground(QColor(consts.AppColors.RED.value))
            elif status == "error":
                status_item.setForeground(
                    QColor(consts.AppColors.YELLOW.value))
            self.table.setItem(row, 4, status_item)

    def _clear_history(self):
        """clear history from database after user confirmation"""
        if QMessageBox.question(
            self, "Clear History", "Delete all history records?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        ) == QMessageBox.StandardButton.Yes:
            self.db.clear_history()
            self._load_history()


class GroupsListMixin:
    """Mixin that generate list of groups with checkboxes"""
    def __init__(self, groups: list, *args, **kwargs):
        """class initialization"""
        super().__init__(*args, **kwargs)
        self._groups = groups or []
        self.group_checkboxes: dict[str, QCheckBox] = {}

    def _create_table(self) -> QGroupBox:
        """Create table with groups and checkboxes"""
        groups_group = QGroupBox("Groups")
        gg = QVBoxLayout(groups_group)
        gg.setSpacing(4)

        self.groups_table = QTableWidget(0, 2)
        self.groups_table.setHorizontalHeaderLabels(["Group", "Add"])
        self.groups_table.verticalHeader().setVisible(False)
        self.groups_table.setShowGrid(False)
        self.groups_table.setAlternatingRowColors(True)
        self.groups_table.setSelectionMode(
            QAbstractItemView.SelectionMode.NoSelection)
        self.groups_table.setEditTriggers(
            QAbstractItemView.EditTrigger.NoEditTriggers)
        self.groups_table.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.groups_table.setMinimumHeight(90)

        header = self.groups_table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)

        for group_name in self._groups:
            self._add_group_row(group_name)

        gg.addWidget(self.groups_table)
        return groups_group

    def _add_group_row(self, group_name: str):
        """Create row in table with group name and checkbox"""
        row = self.groups_table.rowCount()
        self.groups_table.insertRow(row)

        name_item = QTableWidgetItem(str(group_name))
        self.groups_table.setItem(row, 0, name_item)

        cb = QCheckBox()
        wrap = QWidget()
        wl = QHBoxLayout(wrap)
        wl.setContentsMargins(0, 0, 0, 0)
        wl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        wl.addWidget(cb)
        self.groups_table.setCellWidget(row, 1, wrap)

        self.group_checkboxes[group_name] = cb

    @property
    def groups(self) -> list:
        """List of selected groups"""
        return [
            name for name, cb in self.group_checkboxes.items()
            if cb.isChecked()
        ]


class FilesTreeMixin:
    """Mixin that generate tree of files and folders with sizes"""
    def __init__(self, *args, **kwargs):
        """class initialization"""
        super().__init__(*args, **kwargs)

    def _create_tree(self) -> QVBoxLayout:
        """Create tree of files and folders with sizes"""
        panel = QVBoxLayout()
        panel.setSpacing(10)

        files_group = QGroupBox("Files:")
        fg = QVBoxLayout(files_group)

        self.files_tree = QTreeWidget()
        self.files_tree.setHeaderLabels(["Name", "Size"])
        self.files_tree.setColumnCount(2)
        self.files_tree.setAlternatingRowColors(True)
        self.files_tree.setRootIsDecorated(True)
        self.files_tree.setUniformRowHeights(True)
        self.files_tree.setSelectionMode(
            QAbstractItemView.SelectionMode.NoSelection
        )
        self.files_tree.setEditTriggers(
            QAbstractItemView.EditTrigger.NoEditTriggers
        )

        header = self.files_tree.header()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)

        fg.addWidget(self.files_tree)

        self.files_status = QLabel("-")
        self.files_status.setStyleSheet(
            f"color: {consts.AppColors.GRAY.value}; font-size: 11px;")
        fg.addWidget(self.files_status)

        panel.addWidget(files_group, 1)

        return panel

    def _populate_files_tree(self, info):
        """Create tree of files and folders with sizes from lt.torrent_info"""
        self.files_tree.clear()
        self.files_tree.setSortingEnabled(True)
        self.files_tree.sortByColumn(0, Qt.SortOrder.AscendingOrder)

        storage = info.files()
        n = storage.num_files()

        folder_icon = qta.icon(
            consts.AppIcons.FOLDER.value, color=consts.AppColors.YELLOW.value)
        file_icon = qta.icon(consts.AppIcons.FILE.value,
                             color=consts.AppColors.GRAY.value)

        self._paths = []
        for i in range(n):
            full_path = storage.file_path(i).replace("\\", "/")
            self._paths.append((full_path, storage.file_size(i)))

        common_root = find_common_root([p for p, _ in self._paths])

        def strip_root(p: str) -> str:
            """Strip the root directory from a path"""
            if not common_root:
                return p

            prefix = common_root + "/"
            return p[len(prefix):] if p.startswith(prefix) else p

        folder_nodes = {}

        for full_path, size in self._paths:
            rel_path = strip_root(full_path)
            parts = rel_path.split("/")

            parent_item = None
            current_path = ""

            for part in parts[:-1]:
                current_path = (f"{current_path}/{part}"
                                if current_path else part)

                if current_path not in folder_nodes:
                    node = TorrentFileTreeItem([part, ""], True)
                    node.setIcon(0, folder_icon)
                    node.setData(
                        0, Qt.ItemDataRole.UserRole, {"type": "folder"})

                    if parent_item is None:
                        self.files_tree.addTopLevelItem(node)
                    else:
                        parent_item.addChild(node)

                    folder_nodes[current_path] = node

                parent_item = folder_nodes[current_path]

            file_name = parts[-1]
            file_node = TorrentFileTreeItem(
                [file_name, human_size(size)], False)
            file_node.setIcon(0, file_icon)
            file_node.setData(
                0, Qt.ItemDataRole.UserRole,
                {"type": "file", "size": size}
            )
            file_node.setTextAlignment(
                1, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
            )

            if parent_item is None:
                self.files_tree.addTopLevelItem(file_node)
            else:
                parent_item.addChild(file_node)

        self._accumulate_folder_sizes(self.files_tree.invisibleRootItem())

        self.files_status.setText(
            f"Файлов: {n}, всего: {human_size(info.total_size())}"
        )

        self.files_tree.setSortingEnabled(True)
        self.files_tree.sortByColumn(1, Qt.SortOrder.DescendingOrder)

    def _accumulate_folder_sizes(self, item) -> int:
        """
        Recursively calculate the total size of
        files in a folder and its subfolders
        """
        total = 0

        for i in range(item.childCount()):
            child = item.child(i)
            data = child.data(0, Qt.ItemDataRole.UserRole) or {}

            if data.get("type") == "folder":
                size = self._accumulate_folder_sizes(child)
                child.setText(1, human_size(size))
                child.setTextAlignment(
                    1,
                    Qt.AlignmentFlag.AlignRight |
                    Qt.AlignmentFlag.AlignVCenter,
                )
                total += size
            else:
                total += data.get("size", 0)

        return total


class AddTorrentWindow(FilesTreeMixin, GroupsListMixin, OkCancelMixin):
    """
    Window for adding a torrent, either from a .torrent file or a magnet link
    """
    def __init__(
            self, default_save_path: str, parent, groups: list, torrent: str,
            torrent_info=None, is_magnet: bool = False):
        """class initialization"""
        super().__init__(groups, "Add torrent", 820, 560, parent)
        self.torrent = torrent

        self._default_save_path = default_save_path
        self._is_magnet = is_magnet

        if not self._is_magnet:
            self._torrent_info = torrent_info
            self.build_ui()
            self._apply_torrent_info(self._torrent_info)
            self._update_free_space()
        else:
            self._torrent_info = None
            self.build_ui()
            self._display_free_space()

    def build_ui(self):
        """Create window UI"""
        root = QVBoxLayout(self)
        root.setContentsMargins(16, 16, 16, 16)
        root.setSpacing(12)

        top = QHBoxLayout()
        top.setSpacing(12)

        top.addLayout(self._build_left_panel(), 1)
        top.addLayout(self._create_tree(), 1)

        root.addLayout(top, 1)

        root.addWidget(self._build_bottom_panel())

        self.buttons = self._create_buttons()

        root.addWidget(self.buttons)

        self._button_box = self.buttons

    def _build_left_panel(self):
        """Create left panel with save path, free space, and options"""
        panel = QVBoxLayout()
        panel.setSpacing(10)

        save_group = QGroupBox("Save folder")
        svg = QVBoxLayout(save_group)

        row = QHBoxLayout()
        row.setSpacing(6)

        self.path_edit = QLineEdit(self._default_save_path)
        self.path_edit.textChanged.connect(self._update_free_space)
        self.path_edit.textEdited.connect(self._update_free_space)
        row.addWidget(self.path_edit, 1)

        browse_dir_btn = QPushButton(
            qta.icon("fa5s.folder-open", color=consts.AppColors.GRAY.value), ""
        )
        browse_dir_btn.setFixedWidth(34)
        browse_dir_btn.clicked.connect(self._on_browse_dir)
        row.addWidget(browse_dir_btn)

        svg.addLayout(row)

        self.free_space_label = QLabel("Free disc-space: -")
        self.free_space_label.setStyleSheet(
            f"color: {consts.AppColors.GRAY.value}; font-size: 11px;")
        svg.addWidget(self.free_space_label)

        panel.addWidget(save_group)

        panel.addWidget(self._create_table())

        self.start_now_cb = QCheckBox("Start downloading right now")
        self.start_now_cb.setChecked(True)
        panel.addWidget(self.start_now_cb)

        self.create_folder_cb = QCheckBox("Create folder for torrent")

        if not self._is_magnet:
            try:
                storage = self._torrent_info.files()
                n = storage.num_files()

                paths = []
                for i in range(n):
                    paths.append(
                        storage.file_path(i).replace("\\", "/"))

                common_root = find_common_root(paths)
                self.create_folder_cb.setChecked(
                    True if not (common_root or len(paths) == 1) else False)
            except Exception:
                pass

        panel.addWidget(self.create_folder_cb)

        panel.addStretch(1)

        return panel

    def _build_bottom_panel(self):
        """Create bottom panel with torrent information"""
        box = QGroupBox("Torrent information")
        grid = QGridLayout(box)
        grid.setHorizontalSpacing(20)
        grid.setVerticalSpacing(6)
        grid.setContentsMargins(12, 12, 12, 12)

        def add_row(r, label, value_widget):
            """Add a labeled value row"""
            lbl = QLabel(f"{label}:")
            lbl.setStyleSheet(f"color: {consts.AppColors.GRAY.value};")
            grid.addWidget(lbl, r, 0, Qt.AlignmentFlag.AlignRight)
            grid.addWidget(value_widget, r, 1, 1, 3)

        self.info_name = QLabel("-")
        add_row(0, "Name", self.info_name)

        self.info_size = QLabel("-")
        self.info_date = QLabel("-")
        row1 = QHBoxLayout()
        row1.setSpacing(24)
        row1.addWidget(QLabel("Size:"))
        row1.addWidget(self.info_size)
        row1.addSpacing(20)
        row1.addWidget(QLabel("Date of creation:"))
        row1.addWidget(self.info_date)
        row1.addStretch(1)
        grid.addLayout(row1, 1, 1, 1, 3)

        self.info_comment = QLabel("-")
        self.info_comment.setWordWrap(True)
        add_row(2, "Comment:", self.info_comment)

        return box

    def _on_browse_dir(self):
        """
        Open a dialog to select a directory and update the
        path_edit field with the selected path
        """
        path = QFileDialog.getExistingDirectory(
            self,
            "Choose save folder:",
            self.path_edit.text() or self._default_save_path,
        )
        if path:
            self.path_edit.setText(path)

    def _display_free_space(self) -> int:
        """
        Display the free disk space for the selected
        save path and update the label accordingly
        """
        path = self.path_edit.text().strip()

        if not path:
            self.free_space_label.setText("Free disc space: -")
            return

        if not os.path.exists(path) or not os.path.isdir(path):
            self.free_space_label.setText(
                colorize(
                    f"Path doesn't exists: {path}", consts.AppColors.RED.value)
            )
            self._change_apply_btn_status(False)
            return

        free = get_free_disk_space(path)
        if free > 0:
            self.free_space_label.setText(
                f"Free disc space: {human_size(free)}"
            )
        else:
            self.free_space_label.setText("Free disc space: -")
            self._change_apply_btn_status(False)

        self._change_apply_btn_status(True)
        return free

    def _update_free_space(self):
        """
        Update the free disk space display and check if
        it's sufficient for the torrent size
        """
        free = self._display_free_space()

        if free is None or self._torrent_info is None:
            return

        if free < self._torrent_info.total_size():
            self._change_apply_btn_status(False)
            return

        self._change_apply_btn_status(True)

    def _change_apply_btn_status(self, status):
        """
        Change the enabled status of the accept
        button based on the provided status
        """
        accept_btn = self.buttons.button(QDialogButtonBox.StandardButton.Ok)
        if status:
            accept_btn.setEnabled(True)
            return

        accept_btn.setEnabled(False)

    def _apply_torrent_info(self, info):
        """Apply torrent information to the UI elements"""
        self.info_name.setText(info.name() or "-")
        self.info_size.setText(human_size(info.total_size()))

        created = info.creation_date()
        if created and created > 0:
            self.info_date.setText(
                datetime.datetime.fromtimestamp(created
                                                ).strftime("%d.%m.%Y %H:%M")
            )
        else:
            self.info_date.setText("-")

        comment = info.comment() if hasattr(info, "comment") else ""
        self.info_comment.setText(comment or "-")

        self._populate_files_tree(info)

    @property
    def save_path(self) -> str:
        """Return save path"""
        return self.path_edit.text().strip()

    @property
    def is_start_now(self) -> bool:
        """Return whether the user wants to start downloading immediately"""
        return self.start_now_cb.isChecked()

    @property
    def is_create_folder(self) -> bool:
        """Return whether the user wants to create a folder for the torrent"""
        return self.create_folder_cb.isChecked()

    @property
    def torrent_name(self) -> str:
        """Return the name of the torrent"""
        if self._torrent_info is None:
            return None

        return self.get_torrent_info.name()

    @property
    def paths(self) -> list[str]:
        """Return the list of file paths in the torrent"""
        if self._torrent_info is None:
            return None

        return self._paths

    @property
    def get_torrent_info(self):
        """Return the torrent info object"""
        return self._torrent_info


class InfoWindow(CloseBtnMixin):
    """Information window"""
    def __init__(self, parent=None):
        """class initialization"""
        super().__init__("Info", 500, 500, parent)

    def _build_ui(self):
        """Create window UI"""
        layout = QVBoxLayout()
        tab = QTabWidget()
        tab.setTabPosition(QTabWidget.TabPosition.North)

        first_tab = QWidget()
        first_layout = QVBoxLayout()
        text_browser1 = QTextBrowser()
        text_browser1.setReadOnly(True)
        text_browser1.setHtml("""
        <h2>EGBitTorrent</h2>
        <p><b>Version:</b> 1.0<br>
        <b>Developer:</b> Hokadva<br>

        <h3>About</h3>
        <p>EGBitTorrent is a learning project developed as part of
         a lab effort.
        The program is a desktop torrent client with a graphical interface
        that supports working with magnet links and .torrent files, managing
        the download queue, viewing detailed statistics
        and download history.</p>

        <h3>Еechnology stack</h3>
        <ul>
            <li><b>Python 3</b> — the main programming language.</li>
            <li><b>PyQt6</b> — graphic user interface (GUI).</li>
            <li><b>libtorrent</b> — an engine for working with the BitTorrent
            protocol.</li>
            <li><b>SQLite</b> — a database for storing the history.</li>
            <li><b>QtAwesome</b> — a library for working with icons.</li>
        </ul>

        <h3>Thanks</h3>
        <p>The interface uses free icons from the set <b>Font Awesome Free</b>
        (available under CC BY 4.0 / SIL OFL 1.1 license)
        via the QtAwesome library.</p>""")

        first_layout.addWidget(text_browser1)
        first_tab.setLayout(first_layout)

        second_tab = QWidget()
        second_layout = QVBoxLayout()
        text_browser2 = QTextBrowser()
        text_browser2.setReadOnly(True)
        text_browser2.setHtml(f"""
             <h3>Terms of use</h3>
             <p style="color: {consts.AppColors.RED.value};"><b>Warning:</b>
             This software is provided by exclusively
             for <b>educational purposes</b>.
             The developer is not responsible for how you use this program.</p>
             <p>Please use EGBitTorrent only for download and distribution.
             <b>legal content</b> (Linux distributions, free software, and
             open media files). <b>It is absolutelly not recommended</b>
             use the app for pirated content. You are solely responsible
             for compliance with the law.</p>

            <h3>License</h3>
            <p>The source code of this project is distributed under
            a free license <b>GNU General Public License v3.0 (GPLv3)</b>.
             You can study, change
             and distribute the code, provided that the derivative works will
             also be distributed under the GPLv3 license.</p>
        """)
        second_layout.addWidget(text_browser2)
        second_tab.setLayout(second_layout)

        tab.addTab(first_tab, "About")
        tab.addTab(second_tab, "Terms of Use and Disclaimer")
        tab.tabBar().setDocumentMode(True)
        layout.addWidget(tab)
        self.setLayout(layout)
        layout.addWidget(self._create_close_btn())


class AddGroupWindow(OkCancelMixin):
    """Window for adding a new group"""
    def __init__(self, parent=None):
        """class initialization"""
        super().__init__("Create group", 300, 100, parent)
        self._build_ui()

    def _build_ui(self):
        """Create window UI"""
        layout = QVBoxLayout()
        text_edit_layout = QHBoxLayout()
        self.name = QLineEdit()
        self.name.setPlaceholderText("group name")
        text = QLabel("Enter a group name: ")
        text_edit_layout.addWidget(text)
        text_edit_layout.addWidget(self.name)
        layout.addLayout(text_edit_layout)
        layout.addWidget(self._create_buttons())

        self.setLayout(layout)

    @property
    def group_name(self) -> Optional[str]:
        """Return the name of the group entered by the user"""
        return self.name.text()


class SettingsWindow(OkCancelMixin):
    """Settings window"""
    def __init__(self, parent, settings: dict):
        """class initialization"""
        super().__init__("Settings", 500, 400, parent)
        self._settings: dict = dict(settings)
        self._fields: dict[consts.SettingsParametrs, callable] = {}
        self._build_ui()

    def _build_ui(self):
        """Create window UI"""
        layout = QVBoxLayout()

        self._tabs = QTabWidget()

        general = QWidget()
        general_form = QFormLayout(general)
        SP = consts.SettingsParametrs

        for param, label, values in (
            # (SP.LANGUAGE.value, "Language", consts.LANGUAGES),
            (SP.THEME.value, "Theme", list(THEMES.keys())),
        ):
            combo_box = QComboBox()
            combo_box.addItems(values)
            combo_box.setCurrentText(self._settings.get(param))
            general_form.addRow(f"{label}:", combo_box)
            self._register(param, combo_box.currentText)

        storage = QWidget()
        storage_form = QFormLayout(storage)

        path_row = QHBoxLayout()
        self._save_path = QLineEdit()
        self._save_path.setText(
            self._settings.get(SP.BASE_SAVE_PATH.value))
        self._register(
            SP.BASE_SAVE_PATH.value, lambda: self._save_path.text().strip())
        browse = QPushButton("Browse...")
        browse.clicked.connect(self._choose_save_path)
        path_row.addWidget(self._save_path)
        path_row.addWidget(browse)
        storage_form.addRow("Default save path:", path_row)

        limits = QWidget()
        limits_form = QFormLayout(limits)

        self._downloads_limit = QDoubleSpinBox()
        self._downloads_limit.setDecimals(0)
        self._downloads_limit.setRange(0, 10000)
        self._downloads_limit.setSpecialValueText("0  (unlimited)")
        self._downloads_limit.setValue(
            int(self._settings.get(SP.DOWNLOADS_LIMIT.value))
        )
        limits_form.addRow("Downloads limit:", self._downloads_limit)
        self._register(
            SP.DOWNLOADS_LIMIT.value,
            lambda: int(self._downloads_limit.value()))

        textes = ("Download speed limit:", "Upload speed limit:")
        vals = (SP.DOWNLOAD_SPEED_LIMIT.value, SP.UPLOAD_SPEED_LIMIT.value)
        for text, name in zip(textes, vals):
            inpt = SpeedInput()
            limits_form.addRow(text, inpt)
            inpt.set_value_bps(self._settings.get(name))
            self._register(name, inpt.value_bps)

        self._tabs.addTab(general, "General")
        self._tabs.addTab(storage, "Storage")
        self._tabs.addTab(limits, "Limits")

        layout.addWidget(self._tabs)
        layout.addWidget(self._create_buttons())

        self.setLayout(layout)

    def _choose_save_path(self):
        """
        choose a default save path using a
        directory dialog and update the text field
        """
        folder = QFileDialog.getExistingDirectory(
            self, "Choose default save folder", self._save_path.text() or ""
        )
        if folder:
            self._save_path.setText(folder)

    def _register(self, param: str, getter: Callable):
        """set getter function for a specific parameter"""
        self._fields[param] = getter

    @property
    def settings(self):
        """return a dictionary of settings with their current values"""
        return {param: getter() for param, getter in self._fields.items()}

    def return_settings(self):
        """return a dictionary of settings with their current values"""
        return {param: getter() for param, getter in self._fields.items()}


class AddTorrentToGroupWindow(GroupsListMixin, OkCancelMixin):
    """Window for adding a torrent to one or more groups"""
    def __init__(self, groups: list, selected_groups: list, parent=None):
        """class initialization"""
        super().__init__(groups, "Select groups", 400, 500, parent)
        layout = QVBoxLayout()
        self._selected_groups = selected_groups

        layout.addWidget(self._create_table())
        layout.addWidget(self._create_buttons())

        self.setLayout(layout)

    def _create_table(self):
        """
        create a table with groups and checkboxes,
        pre-selecting the ones in _selected_groups
        """
        group_box = super()._create_table()
        for idx in range(self.groups_table.rowCount()):
            self.groups_table.cellWidget(
                idx, 1).findChild(QCheckBox).setChecked(
                    self.groups_table.item(idx, 0).text()
                    in self._selected_groups)

        return group_box


class ShowFilesWindow(FilesTreeMixin, OkCancelMixin):
    """Show files window for a torrent, displaying the file tree and sizes"""
    def __init__(self, parent, torrent_info):
        """class initialization"""
        super().__init__("Files", 400, 500, parent)

        if torrent_info is None:
            err_layout = QVBoxLayout()
            err_layout.addWidget(QLabel("Has not metadata"))
            err_layout.addLayout(self._create_tree())
            self.setLayout(err_layout)
            return

        self.setLayout(self._create_tree())
        self._populate_files_tree(torrent_info)


class UI(QMainWindow):
    """Main UI class for the torrent client application"""
    DETAILS_LEFT = [
        ("name", "Name"),
        ("size", "Size"),
        ("up_speed", "↑ Speed"),
        ("uploading", "Uploading"),
    ]
    DETAILS_MID = [
        ("status", "Status"),
        ("progress", "Progres"),
        ("given", "Given"),
        ("up_speed2", "↓ Speed"),
    ]
    DETAILS_RIGHT = [
        ("seeds", "Sids"),
        ("peers", "Pirs"),
        ("folder", "Folder"),
        ("added", "Add on"),
    ]

    INITIAL_VALUES = {
        "name": "-",
        "size": "-",
        "up_speed": "-",
        "uploading": "-",
        "status": "-",
        "progress": "-",
        "given": "-",
        "up_speed2": "-",
        "seeds": "-",
        "peers": "-",
        "folder": "-",
        "added": "-",
    }

    def __init__(self, torrent_engine: TorrentEngine,
                 db: TorrentModel, settings_manager: SettingManager):
        """class initialization"""
        super().__init__()

        self.torrent_engine = torrent_engine
        self.db: TorrentModel = db
        self.settings_manager: SettingManager = settings_manager
        self._current_selected_id: str = None
        self.groups: dict = self.db.get_groups_map()
        self._selected_group_name: str | None = None

        self._build_ui()

    def _build_ui(self):
        """
        create main windows
        """
        settings = self.settings_manager.get_settings()
        self.resize(900, 600)
        self.setWindowTitle(consts.APP_NAME)
        self._build_tool_bar()
        self._build_statusbar()
        self._build_central_menu()
        self.set_settings(settings)
        self._draw_groups()
        self.setAcceptDrops(True)

    def _build_tool_bar(self):
        """
        Create App toolbar
        """
        main_tool_bar = QToolBar()
        main_tool_bar.setIconSize(QSize(16, 16))
        main_tool_bar.setMovable(False)

        def tool_bar_add_action(icon_name, text, color, slot=None):
            """Add an action to the toolbar"""
            act = QAction(qta.icon(icon_name, color=color), text, self)
            if slot:
                act.triggered.connect(slot)
            main_tool_bar.addAction(act)

            return act

        self.act_add_magnet = tool_bar_add_action(
            consts.AppIcons.ADD_BY_MAGNET.value, "Add by link",
            consts.ToolBarColors.BASE.value,
            self.add_torrent_by_magnet
        )
        self.act_add_file = tool_bar_add_action(
            consts.AppIcons.ADD_BY_FILE.value, "Add by file",
            consts.ToolBarColors.BASE.value,
            self.add_torent_by_file
        )
        self.act_resume = tool_bar_add_action(
            consts.AppIcons.PLAY.value, "Run",
            consts.ToolBarColors.GREEN.value, self.run_current_torrent
        )
        self.act_pause = tool_bar_add_action(
            consts.AppIcons.PAUSE.value, "Stop",
            consts.ToolBarColors.YELLOW.value, self.pause_current_torrent
        )
        self.act_delete = tool_bar_add_action(
            consts.AppIcons.TRASH_ALT.value, "Remove torrent",
            consts.ToolBarColors.RED.value, self.remove_torrent
        )

        main_tool_bar.addSeparator()

        spacer = QWidget()
        spacer.setSizePolicy(spacer.sizePolicy().horizontalPolicy(),
                             spacer.sizePolicy().verticalPolicy())
        main_tool_bar.addWidget(spacer)

        self.act_theme = tool_bar_add_action(
            consts.AppIcons.SETTINGS.value, "Settings",
            consts.ToolBarColors.GRAY.value,
            self._show_settings
        )
        self.statistic = tool_bar_add_action(
            consts.AppIcons.STATISTIC.value, "Statistic",
            consts.ToolBarColors.BASE.value,
            self._show_statistic
        )
        self.statistic = tool_bar_add_action(
            consts.AppIcons.HISTORY.value, "History",
            consts.ToolBarColors.BASE.value,
            self._show_history
        )
        self.info = tool_bar_add_action(
            consts.AppIcons.INFO.value, "About",
            consts.ToolBarColors.BASE.value,
            self._show_info
        )

        self.addToolBar(main_tool_bar)

    def _build_central_menu(self):
        """
        The function creates a central application menu with
        a table of torrents and the bottom panel of the details
        """
        central = QWidget()
        root = QVBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        search_bar = QWidget()
        sb_layout = QHBoxLayout(search_bar)
        sb_layout.setContentsMargins(12, 8, 12, 8)
        sb_layout.setSpacing(8)

        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("Enter torrent name...")
        self.search_edit.setClearButtonEnabled(True)
        self.search_edit.textChanged.connect(self._apply_filter)
        self.search_edit.addAction(
            qta.icon("fa5s.search", color=consts.AppColors.GRAY.value),
            QLineEdit.ActionPosition.LeadingPosition
        )
        sb_layout.addWidget(self.search_edit, 1)

        self.filter_combo = QComboBox()
        self.filter_combo.addItems(
            ["All"] + [item.value.capitalize() for item in TorrentState]
        )
        self.filter_combo.currentTextChanged.connect(self._apply_filter)
        sb_layout.addWidget(self.filter_combo)

        root.addWidget(search_bar)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setHandleWidth(1)

        self.groups_panel = self._build_group_panel()
        splitter.addWidget(self.groups_panel)

        right_splitter = QSplitter(Qt.Orientation.Vertical)
        right_splitter.setHandleWidth(1)

        self._build_table()
        right_splitter.addWidget(self.table)

        self.details = self._build_details_panel()
        right_splitter.addWidget(self.details)

        right_splitter.setStretchFactor(0, 3)
        right_splitter.setStretchFactor(1, 1)
        splitter.addWidget(right_splitter)

        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([220, 1060])

        root.addWidget(splitter, 1)
        self.setCentralWidget(central)

    def _build_group_panel(self):
        """
        Create a panel with a list of groups and checkboxes
        for filtering torrents by group
        """
        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(8)

        title = QLabel("Groups")
        title.setStyleSheet(
            f"color: {consts.AppColors.DARK_GREY.value}; font-size: 11px; "
            f"font-weight: 700; letter-spacing: 1px;"
        )
        layout.addWidget(title)

        self.all_groups_cb = QCheckBox("All groups")
        self.all_groups_cb.setChecked(True)
        self.all_groups_cb.stateChanged.connect(self._on_groups_filter_changed)
        layout.addWidget(self.all_groups_cb)

        self.groups_table = HotkeyRemoveWidget(0, 2)
        self.groups_table.delete_requested.connect(self._remove_group)
        self.groups_table.setHorizontalHeaderLabels(["Group", ""])
        self.groups_table.verticalHeader().setVisible(False)
        self.groups_table.setShowGrid(False)
        self.groups_table.setAlternatingRowColors(True)
        self.groups_table.setSelectionMode(
            QAbstractItemView.SelectionMode.SingleSelection)
        self.groups_table.setEditTriggers(
            QAbstractItemView.EditTrigger.NoEditTriggers)
        self.groups_table.setMinimumHeight(120)
        self.groups_table.itemSelectionChanged.connect(self._on_group_selected)

        header = self.groups_table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)

        layout.addWidget(self.groups_table, 1)

        self._group_checkboxes: dict[str, QCheckBox] = {}

        btns_layout = QHBoxLayout()

        add_btn = QPushButton(
            qta.icon(consts.AppIcons.PLUS.value,
                     color=consts.AppColors.GRAY.value),
            "New group")
        rmv_btn = QPushButton(
            qta.icon(consts.AppIcons.MINUS.value,
                     color=consts.AppColors.RED.value),
            "Remove group")
        add_btn.clicked.connect(self.add_group)
        rmv_btn.clicked.connect(self._remove_group)
        btns_layout.addWidget(add_btn)
        btns_layout.addWidget(rmv_btn)
        layout.addLayout(btns_layout)

        return panel

    def _on_group_selected(self):
        """Handles the selection of a group in the groups table."""
        items = self.groups_table.selectedItems()
        self._selected_group_name = (
            self.groups_table.item(items[0].row(), 0).text()
            if items else None
        )

    def _build_table(self):
        """Creates the main table for displaying torrents."""
        columns = ["Name", "Size", "Progress", "Status",
                   "Sids", "Pirs", "↓ Speed", "↑ Speed"]
        self.table = HotkeyRemoveWidget(0, len(columns))
        self.table.delete_requested.connect(self.remove_torrent)
        self.table.setHorizontalHeaderLabels(columns)
        self.table.verticalHeader().setVisible(False)
        self.table.setShowGrid(False)
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(
            QAbstractItemView.SelectionMode.ExtendedSelection)
        self.table.setEditTriggers(
            QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSortingEnabled(True)
        self.table.itemSelectionChanged.connect(self._on_item_changed)
        self.table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.table.customContextMenuRequested.connect(
            self._show_table_context_menu)

        header = self.table.horizontalHeader()
        header.setStretchLastSection(False)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for i in range(1, len(columns)):
            header.setSectionResizeMode(
                i, QHeaderView.ResizeMode.ResizeToContents)

        return self.table

    def _show_table_context_menu(self, pos):
        """Creates the main table for displaying torrents"""
        index = self.table.indexAt(pos)
        if not index.isValid():
            return

        if not self.table.selectionModel().isRowSelected(
             index.row(), index.parent()):
            self.table.selectRow(index.row())

        item = self.table.item(index.row(), 0)
        torrent_id = item.data(Qt.ItemDataRole.UserRole) if item else None
        menu = QMenu(self)

        def create_action(
                icon_name: str, text: str, color: str, slot: Callable):
            """Create a contextual menu action"""
            act = QAction(qta.icon(icon_name, color=color), text, self)
            act.triggered.connect(slot)
            menu.addAction(act)
            menu.addSeparator()

        create_action(
            consts.AppIcons.PLAY.value, "Run",
            consts.ToolBarColors.GREEN.value, self.run_current_torrent)
        create_action(
            consts.AppIcons.PAUSE.value, "Stop",
            consts.ToolBarColors.YELLOW.value, self.pause_current_torrent)
        create_action(
            consts.AppIcons.TRASH_ALT.value, "Remove torrent",
            consts.ToolBarColors.RED.value, self.remove_torrent)
        create_action(
            consts.AppIcons.FORCE_START.value, "Force start",
            consts.ToolBarColors.BASE.value, self.force_start_current_torrent)
        create_action(
            consts.AppIcons.FOLDER_OPEN.value, "Open in Explorer",
            consts.AppColors.GRAY.value,
            lambda: self._open_in_explorer(torrent_id)
        )
        create_action(
            consts.AppIcons.EXPORT.value, "Export .torrent...",
            consts.AppColors.GRAY.value,
            lambda: self._export_torrent(torrent_id)
        )

        copy_menu = menu.addMenu(
            qta.icon(consts.AppIcons.COPY.value,
                     color=consts.AppColors.GRAY.value), "Copy")

        def create_copy_action(menu: QMenu, label: str, kind: str,
                               torrent_id: str, enabled: bool = True):
            """Add a copy action to the menu"""
            act = QAction(label, self)
            act.setEnabled(enabled)
            act.triggered.connect(
                lambda: self._copy_to_clipboard(
                    self._torrent_copy_value(torrent_id, kind), kind)
            )
            menu.addAction(act)

            return act

        torrent = self.torrent_engine.get(torrent_id)
        has_hash = (
            self.torrent_engine.get_metadata(torrent_id) is not None
            or bool(getattr(torrent, "infohash", ""))
        )

        create_copy_action(copy_menu, "Name", "name", torrent_id)
        create_copy_action(
            copy_menu, "Hash", "hash", torrent_id, enabled=has_hash)
        create_copy_action(copy_menu, "ID", "id", torrent_id)
        create_copy_action(
            copy_menu, "Magnet link", "magnet", torrent_id,
            enabled=bool(self._torrent_copy_value(torrent_id, "magnet")),
        )

        create_action(
            "fa5s.layer-group", "select to group",
            consts.ToolBarColors.BASE.value,
            lambda: self._select_file_to_group(torrent_id))

        create_action(
            consts.AppIcons.FOLDER.value, "show files",
            consts.ToolBarColors.YELLOW.value,
            lambda: self._show_files(torrent_id)
        )

        menu.exec(self.table.viewport().mapToGlobal(pos))

    def _open_in_explorer(self, torrent_id: str):
        """Open the folder where the torrent is saved in the file explorer"""
        torrent = self.torrent_engine.get(torrent_id)
        if not torrent:
            self._error("Torrent not found")
            return

        path = Path(torrent.save_path)
        if not path.exists():
            self._error("Folder doesn't exist", str(path))
            return

        target = path if path.is_dir() else path.parent
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(target)))

    def _reveal_in_explorer(self, path: str):
        """Open the file explorer and select the specified path"""
        if sys.platform == "win32":
            subprocess.run(["explorer", "/select,", str(path)])

        elif sys.platform == "darwin":
            subprocess.run(["open", "-R", str(path)])

        else:
            QDesktopServices.openUrl(
                QUrl.fromLocalFile(str(Path(path).parent)))

    def _export_torrent(self, torrent_id: str):
        """Export the .torrent file for the specified torrent ID"""
        info = self.torrent_engine.get_metadata(torrent_id)
        if info is None:
            self._error(
                "No metadata",
                "Torrent metadata hasn't been downloaded yet "
                "(magnet link not resolved)."
            )
            return

        torrent = self.torrent_engine.get(torrent_id)
        default_name = (f"{torrent.name}.torrent"
                        if torrent else "torrent.torrent")

        path, _ = QFileDialog.getSaveFileName(
            self, "Export .torrent", default_name,
            "Torrent files (*.torrent);;All files (*)"
        )
        if not path:
            return

        try:
            self.torrent_engine.export_torrent(info, path)

        except Exception as e:
            self._error("Export failed", str(e))

    def _copy_to_clipboard(self, text: str, label: str = ""):
        """Copy text to the clipboard with a notification in the status bar"""
        QApplication.clipboard().setText(text)
        if label:
            self.statusBar().showMessage(f"Copied: {label}", 2000)

    def _torrent_copy_value(self, torrent_id: str, kind: str) -> str:
        """
        Returns the value to be copied for a given torrent ID
        and kind (name, id, hash, magnet)
        """
        torrent = self.torrent_engine.get(torrent_id)
        if not torrent:
            return ""

        handlers = {
            "name": lambda: torrent.name,
            "id": lambda: str(torrent.id),
            "hash": lambda: self._get_torrent_hash(torrent_id, torrent),
            "magnet": lambda: self.torrent_engine.build_magnet(torrent_id),
        }
        handler = handlers.get(kind)
        return handler() if handler else ""

    def _get_torrent_hash(self, torrent_id: str, torrent) -> str:
        """
        Returns the info hash of the torrent if available,
        otherwise returns an empty string
        """
        info = self.torrent_engine.get_metadata(torrent_id)
        if info is not None:
            return str(info.info_hash().to_string())
        return getattr(torrent, "infohash", "") or ""

    def _select_file_to_group(self, torrent_id: str):
        """
        selects the groups for a given torrent ID and allows
        the user to add or remove it from groups
        """
        current_groups = [
            group for group, torrents in self.groups.items()
            if torrent_id in torrents
        ]

        window = AddTorrentToGroupWindow(
            self.groups.keys(), current_groups, self)

        if window.exec() != QDialog.DialogCode.Accepted:
            return

        new_groups = set(window.groups)
        old_groups = set(current_groups)

        added = new_groups - old_groups
        removed = old_groups - new_groups

        if added:
            self._link_torrent_to_groups(torrent_id, list(added))
        if removed:
            self._unlink_torrent_from_groups(torrent_id, list(removed))

        if added or removed:
            self._apply_filter()

    def _unlink_torrent_from_groups(self, torrent_id: str, groups: list[str]):
        """
        Unlinks a torrent from the specified groups
        in the database and updates the internal state
        """
        if not torrent_id or not groups:
            return

        for group_name in groups:
            self.db.remove_link(group_name, torrent_id)

            torrents = self.groups.get(group_name)
            if torrents and torrent_id in torrents:
                torrents.remove(torrent_id)

    def _show_files(self, torrent_id: str):
        """
        Shows the files of a given torrent
        """
        window = ShowFilesWindow(
            self, self.torrent_engine.get_metadata(torrent_id))
        window.exec()

    def _update_row(self, row: int, torrent: TorrentFile):
        """Update a torrent table row"""
        rows_to_update = [
            (0, 'name', True),
            (1, 'byte_size', True),
            (2, 'progress', False),
            (3, 'state', True),
            (4, 'seeds', True),
            (5, 'peers', True),
            (6, 'downloading_rate', True),
            (7, 'upload_rate', True),
        ]

        self._update_row_items(row, torrent, rows_to_update)
        if torrent.state == TorrentState.ERROR:
            for c in range(8):
                item = self.table.item(row, c)
                if item:
                    item.setForeground(QColor(consts.AppColors.RED.value))
        else:
            for c in range(8):
                item = self.table.item(row, c)

    def _update_row_items(self, row: int, torrent: TorrentFile, rows: list):
        """Update table cells from the configured fields"""
        text_formatters = {
            'name': lambda t: t.name,
            'byte_size': lambda t: t.size_human,
            'state': lambda t: t.state.value,
            'seeds': lambda t: self._row_seeds_element(t),
            'peers': lambda t: self._row_peers_element(t),
            'downloading_rate': lambda t: t.downloaded_rate_human,
            'upload_rate': lambda t: t.uploaded_rate_human,
        }

        for col, attr_name, update_text in rows:
            if col == 2:
                wrap = self.table.cellWidget(row, 2)
                if wrap:
                    progress_bar = wrap.findChild(QProgressBar)
                    if progress_bar:
                        progress_bar.setValue(int(torrent.progress * 100))

                item = self.table.item(row, 2)
                if isinstance(item, TorrentFileItem):
                    item._sort_value = torrent.progress
                continue

            item = self.table.item(row, col)

            if not isinstance(item, TorrentFileItem):
                item = TorrentFileItem("", 0)
                self.table.setItem(row, col, item)

            if update_text and attr_name in text_formatters:
                item.setText(text_formatters[attr_name](torrent))

            val = getattr(torrent, attr_name)
            if hasattr(val, "value"):
                val = val.value
            item._sort_value = val

            if col == 0:
                item.setData(Qt.ItemDataRole.UserRole, torrent.id)

    def _add_row(self, row: TorrentFile):
        """Add a torrent table row"""
        r = self.table.rowCount()
        self.table.insertRow(r)

        name_item = TorrentFileItem(row.name, row.name)
        name_item.setData(Qt.ItemDataRole.UserRole, row.id)
        self.table.setItem(r, 0, name_item)

        self.table.setItem(
            r, 1, TorrentFileItem(row.size_human, row.byte_size))
        self.table.setItem(r, 2, TorrentFileItem("", row.progress))

        pb = QProgressBar()
        pb.setRange(0, 100)
        pb.setValue(int(row.progress * 100))
        pb.setTextVisible(True)
        pb.setAlignment(Qt.AlignmentFlag.AlignCenter)
        pb.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

        wrap = QWidget()
        wl = QHBoxLayout(wrap)
        wl.setContentsMargins(4, 4, 4, 4)
        wl.addWidget(pb)
        self.table.setCellWidget(r, 2, wrap)
        self.table.setItem(
            r, 3, TorrentFileItem(row.state.value, row.state.value))
        self.table.setItem(
            r, 4, TorrentFileItem(self._row_seeds_element(row), row.seeds))
        self.table.setItem(
            r, 5, TorrentFileItem(self._row_peers_element(row), row.peers))
        self.table.setItem(
            r, 6, TorrentFileItem(
                row.downloaded_rate_human, row.downloading_rate))
        self.table.setItem(
            r, 7, TorrentFileItem(row.uploaded_rate_human, row.upload_rate))

    def _build_info_block(self, config, values, storage):
        """Build a details information block"""
        box = QWidget()
        vl = QVBoxLayout(box)
        vl.setContentsMargins(0, 0, 0, 0)
        vl.setSpacing(4)

        for key, label_text in config:
            value = values.get(key, "-")

            line = QLabel()
            line.setTextFormat(Qt.TextFormat.RichText)
            line.setText(f"{label_text} {value}")
            vl.addWidget(line)
            storage.append((key, label_text, line))

        return box

    def _update_details(self, torrent: TorrentFile):
        """Update the torrent details panel"""
        if not torrent or self.table.rowCount() == 0:
            new_values = self.INITIAL_VALUES

        else:
            new_values = {
                "name": torrent.name,
                "size": torrent.size_human,
                "up_speed": torrent.uploaded_rate_human,
                "uploading": human_size(torrent.upload_bytes),
                "status": torrent.state.value,
                "progress": str(int(torrent.progress * 100)),
                "given": human_size(torrent.downloading_bytes),
                "up_speed2": torrent.downloaded_rate_human,
                "seeds": self._row_seeds_element(torrent),
                "peers": self._row_peers_element(torrent),
                "folder": torrent.save_path,
                "added": datetime.datetime.fromtimestamp(
                    torrent.added_at).strftime("%d.%m.%Y %H:%M"),
            }

        for label_list in (
             self.left_labels, self.mid_labels, self.right_labels):
            for key, lable_text, label_widget in label_list:
                value = new_values.get(key, "-")
                label_widget.setText(
                    f"{lable_text} {value}"
                )

    def _build_details_panel(self):
        """Build the torrent details panel"""
        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)

        overview = QWidget()
        ov = QHBoxLayout(overview)
        ov.setContentsMargins(16, 12, 16, 12)
        ov.setSpacing(32)

        self.left_labels = []
        self.mid_labels = []
        self.right_labels = []

        left = self._build_info_block(
            self.DETAILS_LEFT, self.INITIAL_VALUES, self.left_labels)
        mid = self._build_info_block(
            self.DETAILS_MID, self.INITIAL_VALUES, self.mid_labels)
        right = self._build_info_block(
            self.DETAILS_RIGHT, self.INITIAL_VALUES, self.right_labels)

        ov.addWidget(left, 1)
        ov.addWidget(mid, 1)
        ov.addWidget(right, 1)

        self.files = QTreeWidget()
        self.files.setHeaderLabels(["Name", "Size"])
        self.files.setColumnCount(2)
        self.files.setAlternatingRowColors(True)
        self.files.setRootIsDecorated(True)
        self.files.setUniformRowHeights(True)
        self.files.setEditTriggers(
            QAbstractItemView.EditTrigger.NoEditTriggers)

        self.files.setSortingEnabled(True)
        self.files.sortByColumn(1, Qt.SortOrder.DescendingOrder)

        header = self.files.header()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)

        self.tabs.addTab(
            overview, qta.icon(
                "fa5s.info-circle", color=consts.AppColors.GRAY.value), "More")

        self.tabs.currentChanged.connect(self._status_bar_subitem)
        return self.tabs

    def _build_statusbar(self):
        """Build the status bar"""
        sb = QStatusBar()
        self.setStatusBar(sb)
        sb.showMessage("Total: 0 │ Active: 0 │ ↓ 0 MB/s | ↑ 0 MB/s │ DHT: 0")

    def _on_item_changed(self):
        """Handle selected torrent changes"""
        selected = self.table.selectedItems()
        if not selected:
            self._current_selected_id = None

            self._update_details(None)

            return

        current_item = selected[0]
        torrent_id = self.table.item(current_item.row(), 0).data(
            Qt.ItemDataRole.UserRole
        )
        self._current_selected_id = torrent_id
        if not torrent_id:
            return

        torrent = self.torrent_engine.get(torrent_id)
        if torrent:
            self._update_details(torrent)

    def _accumulate_tree_sizes(self, item) -> int:
        """Accumulate file tree item sizes"""
        total = 0
        for i in range(item.childCount()):
            child = item.child(i)
            if getattr(child, "_is_folder", False):
                size = self._accumulate_tree_sizes(child)
                child.setText(1, human_size(size))
                child._sort_size = size
                child.setTextAlignment(
                    1, Qt.AlignmentFlag.AlignRight |
                    Qt.AlignmentFlag.AlignVCenter)
                total += size
            else:
                total += getattr(child, "_sort_size", 0)
        return total

    def _status_bar_subitem(self) -> int:
        """
        Returns the selected sub-item from the items menu
        """
        return self.tabs.currentIndex()

    def _update_files_progress(self, torrent_id: str):
        """Update file progress in the torrent tree"""
        if not torrent_id:
            self.files.clear()

        if self.files.topLevelItemCount() == 0:
            return

        files_data = self.torrent_engine.get_files(torrent_id)
        if not files_data:
            return

        progress_map = {
            data["name"].replace("\\", "/"): data["progress"]
            for data in files_data
        }

        self.files.setSortingEnabled(False)

        def update_node(item):
            """Update file progress for a tree node"""
            for i in range(item.childCount()):
                child = item.child(i)

                if getattr(child, "_is_folder", False):
                    update_node(child)
                else:
                    path = child.data(0, Qt.ItemDataRole.UserRole)
                    if path in progress_map:
                        new_progress = progress_map[path]

                        progress_bar = self.files.itemWidget(child, 2)
                        if progress_bar:
                            progress_bar.setValue(int(new_progress * 100))
                        else:
                            new_progress_bar = QProgressBar()
                            new_progress_bar.setRange(0, 100)
                            new_progress_bar.setValue(int(new_progress * 100))
                            new_progress_bar.setTextVisible(True)
                            new_progress_bar.setAlignment(
                                Qt.AlignmentFlag.AlignCenter)
                            self.files.setItemWidget(
                                child, 2, new_progress_bar)

                        child._progress = new_progress

        update_node(self.files.invisibleRootItem())
        self.files.setSortingEnabled(True)

    def _get_default_savepath(self):
        """Return the default torrent save path"""
        return self.torrent_engine.default_savepath

    def _on_delete_clicked(self):
        """Handle torrent deletion"""
        torrent_id = self._get_selected_torrent_id()
        if not torrent_id:
            self._info("Select torrent.")
            return

        torrent = self.torrent_engine.get(torrent_id)
        if torrent and torrent.state == TorrentState.DOWNLOADING:
            if not self._confirm("The torrent is swinging. Stop and delete?"):
                return

        delete_files = self._confirm(
            "Should also delete the downloaded files?")

        try:
            self.torrent_engine.remove(torrent_id, delete_files=delete_files)
            self.refresh()
        except Exception as e:
            self._error("Couldn't delete", str(e))

    def _apply_filter(self):
        """Apply torrent filtering"""
        search_text = self.search_edit.text().strip().lower()
        filter_text = self.filter_combo.currentText()
        selected_groups = self._selected_groups()

        groups_filter_active = bool(
            selected_groups) and not self.all_groups_cb.isChecked()

        for row in range(self.table.rowCount()):
            item = self.table.item(row, 0)
            if not item:
                continue

            torrent_id = item.data(Qt.ItemDataRole.UserRole)
            torrent = self.torrent_engine.get(torrent_id)
            if not torrent:
                self.table.setRowHidden(row, True)
                continue

            match_search = search_text in torrent.name.lower()
            match_filter = (
                filter_text.upper() == torrent.state.value or
                filter_text == "All"
            )

            if groups_filter_active:
                in_selected = any(
                    torrent_id in self.groups.get(g, [])
                    for g in selected_groups
                )
            else:
                in_selected = True

            self.table.setRowHidden(
                row, not (match_filter and match_search and in_selected))

    def refresh(self):
        """Refresh the torrent table"""
        self.table.setSortingEnabled(False)
        torrents = self.torrent_engine.get_all_torrents()
        current_ids = {torrent.id for torrent in torrents}

        for row in range(self.table.rowCount() - 1, -1, -1):
            item = self.table.item(row, 0)
            if item is None:
                continue

            torrent_id = item.data(
                Qt.ItemDataRole.UserRole)
            if torrent_id not in current_ids:
                self.table.removeRow(row)

        exists = self._index_row_by_id()
        for torrent in torrents:
            if torrent.id in exists:
                self._update_row(exists[torrent.id], torrent)
            else:
                self._add_row(torrent)

        self._update_statusbar(torrents)
        if self._current_selected_id:
            if self._status_bar_subitem() == 1:
                self._update_files_progress(self._current_selected_id)

            else:
                torrent = self.torrent_engine.get(self._current_selected_id)
                if torrent:
                    self._update_details(torrent)
                else:
                    self._current_selected_id = None
                    self._update_details(None)
        else:
            if self._status_bar_subitem() == 1:
                self._update_files_progress(None)
            else:
                if self.table.rowCount() == 0:
                    self._update_details(None)

        new_groups = self.db.get_groups_map()
        if new_groups != self.groups:
            self.groups = new_groups
            self._draw_groups()
        self.table.setSortingEnabled(True)

    def _index_row_by_id(self):
        """Index torrent table rows by ID"""
        result = {}
        for row in range(self.table.rowCount()):
            item = self.table.item(row, 0)
            if item:
                torrent_id = item.data(Qt.ItemDataRole.UserRole)
                if torrent_id:
                    result[torrent_id] = row

        return result

    def _peers_seeds_constructor(self, attr: str, torrent: TorrentFile) -> str:
        """
        Return from seeds all seeds -> seeds (all seeds),
        contain case when all seeds = -1 (nobody share that file),
        similary for peers
        """
        total = getattr(torrent, attr + "_total")
        return f"{getattr(torrent, attr)} ({total if total > 0 else 0})"

    def _row_seeds_element(self, torrent: TorrentFile) -> str:
        """
        Return from seeds all seeds -> seeds (all seeds),
        contain case when all seeds = -1 (nobody share that file),
        """
        return self._peers_seeds_constructor("seeds", torrent)

    def _row_peers_element(self, torrent: TorrentFile) -> str:
        """
        Return from peers all peers -> peers (all peers),
        contain case when all peers = -1 (nobody share that file),
        """
        return self._peers_seeds_constructor("peers", torrent)

    def _update_statusbar(self, torrents):
        """
        Updating status bar
        """
        total = len(torrents)
        active = sum(1 for torrent in torrents if torrent.is_active)
        dlr = human_rate(sum(torrent.downloading_rate for torrent in torrents))
        ulr = human_rate(sum(torrent.upload_rate for torrent in torrents))

        self.statusBar().showMessage(
            f"Total: {total} | "
            f"Active: {active} | "
            f"↓ Downloading speed: {dlr} | "
            f"Uploading: {ulr}/s"
        )

    def _show_statistic(self):
        """Open the statistics window"""
        statistic_window = StaticWindow(self.db, self)
        statistic_window.exec()

    def _show_history(self):
        """Open the download history window"""
        history_window = HistoryWindow(self.db, self)
        history_window.exec()

    def _show_info(self):
        """Open the application information window"""
        info_window = InfoWindow(self)
        info_window.exec()

    def add_group(self):
        """Create a new torrent group"""
        create_window = AddGroupWindow(self)
        result = create_window.exec()
        if result != QDialog.DialogCode.Accepted:
            return

        group_name = create_window.group_name
        if not group_name:
            self._error("Empty group name")
            return

        if group_name in self.groups:
            self._error("Group with this name already exists")
            return

        self.db.create_group(group_name)
        self.groups.setdefault(group_name, [])
        self._draw_groups()

    def _draw_groups(self):
        """Render torrent group controls"""
        selected_group = self._selected_group_name
        prev_checked = {
            name for name, cb in self._group_checkboxes.items()
            if cb.isChecked()}
        prev_all = self.all_groups_cb.isChecked()

        self.groups_table.blockSignals(True)
        self.groups_table.setRowCount(0)
        self._group_checkboxes.clear()

        restore_row = None
        for group_name in sorted(self.groups.keys()):
            row = self.groups_table.rowCount()
            self.groups_table.insertRow(row)
            self.groups_table.setItem(row, 0, QTableWidgetItem(group_name))

            cb = QCheckBox()
            cb.setChecked(group_name in prev_checked)
            wrap = QWidget()
            wl = QHBoxLayout(wrap)
            wl.setContentsMargins(0, 0, 0, 0)
            wl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            wl.addWidget(cb)
            self.groups_table.setCellWidget(row, 1, wrap)

            cb.stateChanged.connect(self._on_groups_filter_changed)
            self._group_checkboxes[group_name] = cb

            if group_name == selected_group:
                restore_row = row

        if restore_row is not None:
            self.groups_table.selectRow(restore_row)

        self.groups_table.blockSignals(False)

        self.all_groups_cb.blockSignals(True)
        self.all_groups_cb.setChecked(prev_all)
        self.all_groups_cb.blockSignals(False)

        self._apply_filter()

    def _on_groups_filter_changed(self):
        """Handle changes to group filters"""
        sender = self.sender()
        if sender is not self.all_groups_cb and sender is not None:
            if isinstance(sender, QCheckBox) and sender.isChecked():
                self.all_groups_cb.blockSignals(True)
                self.all_groups_cb.setChecked(False)
                self.all_groups_cb.blockSignals(False)

        self._apply_filter()

    def _selected_groups(self) -> set[str]:
        """Return the selected torrent groups"""
        if self.all_groups_cb.isChecked():
            return set(self.groups.keys())
        return {
            name for name, cb in self._group_checkboxes.items()
            if cb.isChecked()}

    def _set_setting(self, key, setting):
        """Apply a setting value"""
        settings = self.settings_manager.get_settings()
        settings[key] = setting
        return self._set_settings(settings)

    def _set_settings(self, settings):
        """Apply application settings"""
        return self.settings_manager.set_settings(settings)

    def _get_setting(self, key):
        """Return a setting value"""
        return self.settings_manager.get_settings()[key]

    def _remove_group(self):
        """Remove the selected torrent group"""
        group = self._selected_group_name
        if not group:
            return

        if not self._confirm(f"Remove group '{group}'?"):
            return

        try:
            self.groups.pop(group, None)
            self.db.remove_group(group)
            self._selected_group_name = None
            self._draw_groups()
        except Exception as e:
            self._error("Error", str(e))

    def add_torrent_by_magnet(self):
        """
        Creating torrent from magnet link
        """
        magnet_window = AddMagnetWindow(self)
        result = magnet_window.exec()

        if result != QDialog.DialogCode.Accepted:
            return

        magnet_link = magnet_window.magnet_link

        validation_res = validate_magnet(magnet_link)
        if not validation_res.ok:
            self._error("Magnet link error", validation_res.error)
            return

        self._create_torrent(magnet_link, True)

    def add_torent_by_file(self):
        """
        Creating torrent from file
        """
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Select .torrent file", "",
            "Torrent files (*.torrent);;All files (*)"
        )

        if not path:
            return

        validate_res = validate_torrent_file(path)

        if not validate_res.ok:
            self._error(str(validate_res.error))
            return

        self._create_torrent(path)

    def _link_torrent_to_groups(self, torrent_id: str, groups: list[str]):
        """Link a torrent to selected groups"""
        if not torrent_id or not groups:
            return

        for group_name in groups:
            self.db.create_link(group_name, torrent_id)
            self.groups.setdefault(group_name, [])
            if torrent_id not in self.groups[group_name]:
                self.groups[group_name].append(torrent_id)

    def _create_torrent(self, path: str, is_magnet: bool = False):
        """Create a torrent from a file or magnet link"""
        add_torrent_window = AddTorrentWindow(
            default_save_path=self._get_default_savepath(),
            parent=self, groups=list(self.groups.keys()),
            torrent=path,
            torrent_info=None
            if is_magnet else self.torrent_engine.get_torrent_info(path),
            is_magnet=is_magnet
        )

        result = add_torrent_window.exec()
        if result != QDialog.DialogCode.Accepted:
            return

        save_path = add_torrent_window.save_path
        start_now = add_torrent_window.is_start_now
        create_folder = add_torrent_window.is_create_folder
        paths = ((("", 0),) if is_magnet else add_torrent_window.paths)
        torrent_name = (
            extract_magnet_name(path) if is_magnet
            else add_torrent_window.torrent_name)
        selected_groups = add_torrent_window.groups

        validate_res = validate_save_path(save_path)
        if not validate_res.ok:
            self._error(str(validate_res.error))
            return

        save_path, is_creating = new_root_if_necessary(
            paths, save_path, torrent_name, create_folder)

        try:
            if is_creating:
                save_path = smart_folder_creating(save_path)

            if is_magnet:
                torrent_id = self.torrent_engine.add_magnet(
                    path, save_path, start_now)
            else:
                torrent_id = self.torrent_engine.add_torrent_file(
                    path, save_path, start_now)

            self._link_torrent_to_groups(torrent_id, selected_groups)
            self.refresh()

        except DuplicateTorrentError as err:
            if is_creating:
                folder_remove(save_path)
            self._handle_duplicate(
                path, save_path, start_now, err.torrent_id, is_magnet)

        except Exception as e:
            if is_creating:
                folder_remove(save_path)
            self._error("Adding error", str(e))

    def _handle_duplicate(
            self, path: str, save_path: str, start_now: bool,
            torrent_id: str, is_magnet: bool):
        """
        Handles the case of duplicate torrent creation, offers
        There are three solutions to the problem for the user:
        upload to a new folder, show downloadable torrent,
        cancel adding torrent
        """
        box = QMessageBox(self)
        box.setWindowTitle("Duplicate")
        box.setText("This torrent has already been added. What do next?")
        box.setIcon(QMessageBox.Icon.Question)

        btn_open = box.addButton(
            "Show in list", QMessageBox.ButtonRole.AcceptRole)
        btn_new = box.addButton(
            "Download in new folder", QMessageBox.ButtonRole.ActionRole)
        btn_cancel = box.addButton(
            "Cancel", QMessageBox.ButtonRole.RejectRole)

        box.exec()

        if box.clickedButton() == btn_open:
            self._select_torrent_by_id(torrent_id)

        elif box.clickedButton() == btn_new:
            try:
                self.torrent_engine.remove(torrent_id, delete_files=False)
                self.refresh()
            except Exception as e:
                self._error("Error", f"Could not remove old torrent: {e}")
                return

            unique_path = smart_folder_creating(save_path)

            try:
                if is_magnet:
                    self.torrent_engine.add_magnet(
                        path, save_path, start_now
                    )
                else:
                    self.torrent_engine.add_torrent_file(
                        path, save_path=unique_path, start_now=start_now
                    )
                self.refresh()
            except Exception as e:
                self._error("Adding error", str(e))

    def _select_torrent_by_id(self, torrent_id: str):
        """
        Select torrent in list by his id
        """
        for row in range(self.table.rowCount()):
            item = self.table.item(row, 0)
            if item is None:
                continue

            if item.data(Qt.ItemDataRole.UserRole) == torrent_id:
                self.table.selectRow(row)
                self.table.scrollToItem(item)
                return

        self._info("Torrent isn't in list.")

    def _error(self, title: str, text: str = ""):
        """
        Reusable error message
        """
        if text:
            QMessageBox.critical(self, title, text)
        else:
            QMessageBox.critical(self, "Error", title)

    def _info(self, text: str):
        """
        Reusable info message
        """
        QMessageBox.information(self, "Information", text)

    def _confirm(self, text: str, title: str = "Confirm") -> bool:
        """
        Reusable confirm message
        """
        answer = QMessageBox.question(
            self, title, text,
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        return answer == QMessageBox.StandardButton.Yes

    def _manipulate_torrent(self, method: str, func: callable = None):
        """
        Constructor for these funcs: run_current_torrent,
        pause_current_torrent, remove_torrent
        """
        current_torrents = self.table.selectedItems()
        if not current_torrents:
            return

        if func:
            result, params = func()
            if not result:
                return

        for el in current_torrents:
            if el.column() != 0:
                continue

            torrent_id = el.data(Qt.ItemDataRole.UserRole)
            if not torrent_id:
                continue

            if func and params:
                getattr(self.torrent_engine, method)(torrent_id, params)
                continue

            getattr(self.torrent_engine, method)(torrent_id)

    def _show_settings(self):
        """Open the settings window"""
        settings_window = SettingsWindow(
            self, self.settings_manager.get_settings())
        result = settings_window.exec()
        if result != QDialog.DialogCode.Accepted:
            return

        settings = settings_window.return_settings()
        self.settings_manager.set_settings(settings)
        self.set_settings(settings)

    def set_settings(self, settings):
        """Update application settings"""
        SP = consts.SettingsParametrs
        self._apply_theme(settings.get(SP.THEME.value))
        self.torrent_engine.set_max_active(
            int(settings.get(SP.DOWNLOADS_LIMIT.value)))
        self.torrent_engine.set_download_limit(
            int(settings.get(SP.DOWNLOAD_SPEED_LIMIT.value)))
        self.torrent_engine.set_upload_limit(
            int(settings.get(SP.UPLOAD_SPEED_LIMIT.value)))

    def run_current_torrent(self):
        """
        run selected torrent(s) from list (table)
        """
        self._manipulate_torrent("resume")

    def pause_current_torrent(self):
        """
        pause selected torrent(s) from list (table)
        """
        self._manipulate_torrent("pause")

    def force_start_current_torrent(self):
        """
        force start selected torrent(s) from list (table)
        """
        self._manipulate_torrent("force_start")

    def remove_torrent(self):
        """
        remove selected torrent(s) from list (table)
        """
        self._manipulate_torrent(
            "remove", self._remove_torrent_window_create)

    def _remove_torrent_window_create(self) -> tuple[bool, bool]:
        """
        Create window, that ask user: 'Do you want to remove files in
        torrent(s) with that torrent(s)'
        """
        remove_window = RemoveTorrent(self)
        result = remove_window.exec()

        if result != QDialog.DialogCode.Accepted:
            return (False, 0)

        return (True, remove_window.is_remove_files)

    def _apply_theme(self, theme: str):
        """
        Apply theme in programm
        """
        self.setStyleSheet(THEMES.get(theme))

    def dragEnterEvent(self, event):
        """Accept torrent files as a drag target"""
        if event.mimeData().hasUrls():
            for url in event.mimeData().urls():
                if url.isLocalFile() and url.toLocalFile(
                ).lower().endswith(".torrent"):
                    event.acceptProposedAction()
                    return
        event.ignore()

    def dragMoveEvent(self, event):
        """Handle a drag move event"""
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event):
        """Handle dropped torrent files"""
        if not event.mimeData().hasUrls():
            event.ignore()
            return

        paths = [
            url.toLocalFile()
            for url in event.mimeData().urls()
            if url.isLocalFile() and url.toLocalFile(
            ).lower().endswith(".torrent")
        ]

        if not paths:
            event.ignore()
            return

        event.acceptProposedAction()
        for path in paths:
            self._handle_dropped_torrent(path)

    def _handle_dropped_torrent(self, path: str):
        """Validate and open a dropped torrent"""
        validate_res = validate_torrent_file(path)
        if not validate_res.ok:
            self._error(str(validate_res.error))
            return

        self._create_torrent(path)
