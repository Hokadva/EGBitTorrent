"""Settings manager file"""
from modules.consts import SettingsParametrs, DEFAULT_THEME, DEFAULT_LANGUAGE
from modules.core import get_default_save_path

BASE_SETTINGS = {
    SettingsParametrs.LANGUAGE.value: DEFAULT_LANGUAGE,
    SettingsParametrs.THEME.value: DEFAULT_THEME,
    SettingsParametrs.BASE_SAVE_PATH.value: get_default_save_path(),
    SettingsParametrs.DOWNLOADS_LIMIT.value: 3,
    SettingsParametrs.UPLOAD_SPEED_LIMIT.value: 0,
    SettingsParametrs.DOWNLOAD_SPEED_LIMIT.value: 0
}


class SettingManager:
    """Wrap on TorrentModels, work with settings parametrs"""
    def __init__(self, model):
        """class initialization"""
        self._model = model
        for setting_key in BASE_SETTINGS.keys():
            if self._model.get_setting(setting_key) is None:
                self._model.set_setting(
                    setting_key, BASE_SETTINGS[setting_key])

    def get_settings(self) -> dict:
        """return all setings, create if that not exists"""
        try:
            settings = self._model.get_all_settings()
            if (not settings or not isinstance(settings, dict) or
                    any(key not in settings.keys()
                        for key in BASE_SETTINGS.keys())):
                raise ValueError

            return settings

        except Exception:
            print("Settings error")
            self._model.set_settings(BASE_SETTINGS)

            return self.get_settings()

    def get_setting(self, key: str):
        """retturn setting by key"""
        return self._model.get_setting(key)

    def set_settings(self, new_settings: dict):
        """set setting"""
        self._model.set_settings(new_settings)
