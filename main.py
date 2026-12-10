import sys

import libtorrent as lt  # Don't touch if we will import lb after
# PyQT6 we will catch Segmentation fault, why?
# idk that very stupid, but that all what i can do
from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import QApplication

from modules.consts import DATABASE_PATH
from modules.consts import SettingsParametrs as SP
from modules.core import get_default_save_path
from modules.models import TorrentModel
from modules.settings_manager import SettingManager
from modules.torrent_engine import TorrentEngine
from modules.ui import UI


def main():
    application = QApplication(sys.argv)

    db = TorrentModel(DATABASE_PATH)
    settings_manager = SettingManager(db)

    torrent_engine = TorrentEngine(
        default_save_path=get_default_save_path(),
        max_active=3, db=db
    )
    torrent_engine.restore()
    torrent_engine.set_download_limit(
        settings_manager.get_setting(SP.DOWNLOAD_SPEED_LIMIT.value))
    torrent_engine.set_upload_limit(
        settings_manager.get_setting(SP.UPLOAD_SPEED_LIMIT.value))

    main_window = UI(torrent_engine, db, settings_manager=settings_manager)

    timer = QTimer()
    timer.timeout.connect(torrent_engine.update)
    timer.timeout.connect(main_window.refresh)
    timer.start(1000)

    main_window.show()
    application.aboutToQuit.connect(torrent_engine.shutdown)

    sys.exit(application.exec())


if __name__ == "__main__":
    main()
