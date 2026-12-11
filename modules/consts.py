"""App consts"""
from enum import Enum


class ToolBarColors(Enum):
    """Enum class that include toolbar colors"""
    BASE = "#3b82f6"
    GREEN = "#22c55e"
    YELLOW = "#eab308"
    RED = "#ef4444"
    GRAY = "#9aa1ac"


class AppColors(Enum):
    """Enum class that include app colors"""
    GRAY = "#6b7280"
    RED = "#ef4444"
    WHITE = "#e6e8eb"
    GREEN = "#22c55e"
    YELLOW = "#eab308"
    DARK_GREY = "#6b7280"
    BLUE = "#4a90d9"


class SettingsParametrs(Enum):
    """Enum class that include settings parametrs"""
    LANGUAGE = "language"
    THEME = "theme"
    BASE_SAVE_PATH = "base_save_path"
    DOWNLOADS_LIMIT = "downloads_limit"
    UPLOAD_SPEED_LIMIT = "upload_speed_limit"
    DOWNLOAD_SPEED_LIMIT = "download_speed_limit"


class AppIcons(Enum):
    """Enum class that include app icons"""
    FOLDER = "fa5s.folder"
    GROUP = "fa5s.layer-group"
    COPY = "fa5s.copy"
    EXPORT = "fa5s.file-export"
    FOLDER_OPEN = "fa5s.folder-open"
    FORCE_START = "fa5s.angle-double-right"
    TRASH_ALT = "fa5s.trash-alt"
    PAUSE = "fa5s.pause"
    PLAY = "fa5s.play"
    MINUS = "fa5s.minus"
    PLUS = "fa5s.plus"
    INFO = "fa5s.info"
    HISTORY = "fa5s.book-open"
    STATISTIC = "fa5s.chart-pie"
    SETTINGS = "fa5s.cog"
    ADD_BY_FILE = "fa5s.file-import"
    ADD_BY_MAGNET = "fa5s.magnet"
    FILE = "fa5s.file"


VERSION = 1.0
DEFAULT_THEME = "maroon"
DEFAULT_LANGUAGE = "en"
APP_NAME = "EGBitTorrent"

SETTINGS_PATH = "data/settings.json"
DATABASE_PATH = "data/history.db"

LANGUAGES = ["ru", "en", "sp"]

UNITS = [
    ("KB/s", 1),
    ("MB/s", 1024),
    ("GB/s", 1024 * 1024),
]
MAX_KBPS = 10 * 1024 * 1024
