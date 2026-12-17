"""Settings interface for configuring paths, theme, and packing defaults."""

from __future__ import annotations

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import QFileDialog, QVBoxLayout, QWidget
from qfluentwidgets import (
    CaptionLabel,
    ComboBox,
    FluentIcon,
    InfoBar,
    InfoBarPosition,
    PushButton,
    PushSettingCard,
    SettingCard,
    SettingCardGroup,
    SmoothScrollArea,
    SubtitleLabel,
    SwitchButton,
    ToolButton,
)

from pteropacker.core.config import (
    get_default_curseforge_dir,
    get_default_output_dir,
    load_config,
    save_config,
)
from pteropacker.ui.theme import apply_app_theme

_THEME_OPTIONS: list[tuple[str, str]] = [
    ("Dark", "dark"),
    ("Light", "light"),
    ("System", "auto"),
]


class SettingsInterface(QWidget):
    """Application preferences persisted via AppConfig."""

    curseforge_dir_changed = pyqtSignal(str)
    output_dir_changed = pyqtSignal(str)
    embed_icon_changed = pyqtSignal(bool)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("settingsInterface")
        self._config = load_config()
        self._init_ui()

    def _init_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 20)
        root.setSpacing(14)

        root.addWidget(SubtitleLabel("Settings", self))
        root.addWidget(
            CaptionLabel(
                "Configure default directories, theme appearance, and .ppack export preferences.",
                self,
            )
        )

        scroll_area = SmoothScrollArea(self)
        scroll_area.setWidgetResizable(True)
        scroll_area.enableTransparentBackground()

        container = QWidget(scroll_area)
        container.setStyleSheet("background: transparent;")
        layout = QVBoxLayout(container)
        layout.setContentsMargins(0, 0, 6, 0)
        layout.setSpacing(18)

        # Paths group
        paths_group = SettingCardGroup("Directories", container)

        # CurseForge Install Directory card (Browse + Reset)
        self.cf_dir_card = SettingCard(
            FluentIcon.FOLDER,
            "CurseForge Install Directory",
            self._config.curseforge_dir,
            paths_group,
        )
        self.cf_reset_btn = ToolButton(FluentIcon.RETURN, self.cf_dir_card)
        self.cf_reset_btn.setToolTip("Reset to default CurseForge directory")
        self.cf_reset_btn.clicked.connect(self._on_reset_cf_dir)

        self.cf_browse_btn = PushButton("Browse...", self.cf_dir_card)
        self.cf_browse_btn.clicked.connect(self._on_browse_cf_dir)

        self.cf_dir_card.hBoxLayout.addWidget(self.cf_reset_btn, 0, Qt.AlignmentFlag.AlignRight)
        self.cf_dir_card.hBoxLayout.addSpacing(8)
        self.cf_dir_card.hBoxLayout.addWidget(self.cf_browse_btn, 0, Qt.AlignmentFlag.AlignRight)
        self.cf_dir_card.hBoxLayout.addSpacing(16)
        paths_group.addSettingCard(self.cf_dir_card)

        # Default Output Directory card
        self.output_dir_card = PushSettingCard(
            "Browse...",
            FluentIcon.FOLDER_ADD,
            "Default Output Directory",
            self._config.output_dir,
            paths_group,
        )
        self.output_dir_card.clicked.connect(self._on_browse_output_dir)
        paths_group.addSettingCard(self.output_dir_card)

        layout.addWidget(paths_group)

        # Appearance & Packing Defaults group
        prefs_group = SettingCardGroup("Appearance & Export Defaults", container)

        # Theme selector card
        self.theme_card = SettingCard(
            FluentIcon.PALETTE,
            "Theme",
            "Switch between Dark, Light, or System theme",
            prefs_group,
        )
        self.theme_combo = ComboBox(self.theme_card)
        self.theme_combo.setMinimumWidth(140)
        for label, value in _THEME_OPTIONS:
            self.theme_combo.addItem(label, userData=value)
        current_theme = (self._config.theme or "dark").strip().lower()
        if current_theme == "system":
            current_theme = "auto"
        for idx, (_label, value) in enumerate(_THEME_OPTIONS):
            if value == current_theme:
                self.theme_combo.setCurrentIndex(idx)
                break
        self.theme_combo.currentIndexChanged.connect(self._on_theme_changed)

        self.theme_card.hBoxLayout.addWidget(self.theme_combo, 0, Qt.AlignmentFlag.AlignRight)
        self.theme_card.hBoxLayout.addSpacing(16)
        prefs_group.addSettingCard(self.theme_card)

        # Default Embed Icon card
        self.embed_icon_card = SettingCard(
            FluentIcon.PHOTO,
            "Default Embed Icon",
            "Embed the modpack icon inside newly generated .ppack archives",
            prefs_group,
        )
        self.embed_icon_switch = SwitchButton(self.embed_icon_card)
        self.embed_icon_switch.setOnText("On")
        self.embed_icon_switch.setOffText("Off")
        self.embed_icon_switch.setChecked(bool(self._config.embed_icon))
        self.embed_icon_switch.checkedChanged.connect(self._on_embed_icon_changed)

        self.embed_icon_card.hBoxLayout.addWidget(
            self.embed_icon_switch, 0, Qt.AlignmentFlag.AlignRight
        )
        self.embed_icon_card.hBoxLayout.addSpacing(16)
        prefs_group.addSettingCard(self.embed_icon_card)

        layout.addWidget(prefs_group)
        layout.addStretch(1)

        scroll_area.setWidget(container)
        root.addWidget(scroll_area, 1)

    def sync_curseforge_dir(self, dir_path: str) -> None:
        """Reflect external updates (e.g. from Profiles page) in the UI."""
        self._config = load_config()
        self.cf_dir_card.setContent(dir_path)

    def _on_browse_cf_dir(self) -> None:
        current = self._config.curseforge_dir or str(get_default_curseforge_dir())
        chosen = QFileDialog.getExistingDirectory(
            self,
            "Select CurseForge Directory or Instances Folder",
            current,
        )
        if chosen:
            self._save_cf_dir(chosen)

    def _on_reset_cf_dir(self) -> None:
        default_dir = str(get_default_curseforge_dir())
        self._save_cf_dir(default_dir)
        InfoBar.success(
            title="Directory Reset",
            content=f"CurseForge directory reset to {default_dir}",
            orient=Qt.Orientation.Horizontal,
            isClosable=True,
            duration=2500,
            position=InfoBarPosition.TOP_RIGHT,
            parent=self,
        )

    def _save_cf_dir(self, path_str: str) -> None:
        self._config = load_config()
        self._config.curseforge_dir = path_str
        save_config(self._config)
        self.cf_dir_card.setContent(path_str)
        self.curseforge_dir_changed.emit(path_str)

    def _on_browse_output_dir(self) -> None:
        current = self._config.output_dir or str(get_default_output_dir())
        chosen = QFileDialog.getExistingDirectory(
            self,
            "Select Default Output Directory",
            current,
        )
        if chosen:
            self._config = load_config()
            self._config.output_dir = chosen
            save_config(self._config)
            self.output_dir_card.setContent(chosen)
            self.output_dir_changed.emit(chosen)

    def _on_theme_changed(self) -> None:
        theme_value = self.theme_combo.currentData() or "dark"
        apply_app_theme(theme_value)
        self._config = load_config()
        self._config.theme = theme_value
        save_config(self._config)

    def _on_embed_icon_changed(self, checked: bool) -> None:
        self._config = load_config()
        self._config.embed_icon = bool(checked)
        save_config(self._config)
        self.embed_icon_changed.emit(bool(checked))
