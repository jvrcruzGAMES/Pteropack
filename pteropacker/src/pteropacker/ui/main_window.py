"""Main FluentWindow hosting all Pteropacker sub-interfaces."""

from __future__ import annotations

from PyQt6.QtGui import QCloseEvent
from PyQt6.QtWidgets import QWidget
from qfluentwidgets import FluentIcon, FluentWindow, NavigationItemPosition

from pteropacker.core.config import load_config
from pteropacker.core.models import CurseForgeProfile
from pteropacker.ui.interfaces.inspect_interface import InspectInterface
from pteropacker.ui.interfaces.pack_interface import PackInterface
from pteropacker.ui.interfaces.profiles_interface import ProfilesInterface
from pteropacker.ui.interfaces.settings_interface import SettingsInterface
from pteropacker.ui.theme import apply_app_theme, create_app_icon


class MainWindow(FluentWindow):
    """Top-level desktop window for Pteropacker."""

    def __init__(self, auto_scan: bool = True, parent: QWidget | None = None) -> None:
        super().__init__(parent)

        config = load_config()
        apply_app_theme(config.theme)

        self.setWindowTitle("Pteropacker — CurseForge to .ppack Builder")
        self.setWindowIcon(create_app_icon())
        self.resize(1120, 740)
        self.setMinimumSize(900, 600)

        self.profiles_interface = ProfilesInterface(
            initial_dir=config.curseforge_dir,
            auto_scan=auto_scan,
            parent=self,
        )
        self.pack_interface = PackInterface(parent=self)
        self.inspect_interface = InspectInterface(parent=self)
        self.settings_interface = SettingsInterface(parent=self)

        self._init_navigation()
        self._connect_signals()

    def _init_navigation(self) -> None:
        self.addSubInterface(
            self.profiles_interface,
            FluentIcon.GAME,
            "Profiles",
            position=NavigationItemPosition.TOP,
        )
        self.addSubInterface(
            self.pack_interface,
            FluentIcon.ZIP_FOLDER,
            "Pack",
            position=NavigationItemPosition.TOP,
        )
        self.addSubInterface(
            self.inspect_interface,
            FluentIcon.SEARCH,
            "Inspect",
            position=NavigationItemPosition.TOP,
        )
        self.addSubInterface(
            self.settings_interface,
            FluentIcon.SETTING,
            "Settings",
            position=NavigationItemPosition.BOTTOM,
        )

    def _connect_signals(self) -> None:
        self.profiles_interface.pack_requested.connect(self._on_pack_requested)
        self.profiles_interface.directory_changed.connect(
            self.settings_interface.sync_curseforge_dir
        )

        self.pack_interface.back_requested.connect(
            lambda: self.switchTo(self.profiles_interface)
        )
        self.pack_interface.inspect_requested.connect(self._on_inspect_requested)

        self.settings_interface.curseforge_dir_changed.connect(
            lambda path: self.profiles_interface.set_directory(path, scan=True)
        )
        self.settings_interface.output_dir_changed.connect(
            self.pack_interface.set_default_output_dir
        )
        self.settings_interface.embed_icon_changed.connect(
            self.pack_interface.set_default_embed_icon
        )

    def _on_pack_requested(
        self,
        profile: CurseForgeProfile,
        icon_bytes: bytes | None,
    ) -> None:
        self.pack_interface.set_profile(profile, icon_bytes)
        self.switchTo(self.pack_interface)

    def _on_inspect_requested(self, ppack_path: str) -> None:
        self.inspect_interface.inspect_file(ppack_path)
        self.switchTo(self.inspect_interface)

    def interface_names(self) -> list[str]:
        """Return the registered sub-interface object names."""
        return [
            self.profiles_interface.objectName(),
            self.pack_interface.objectName(),
            self.inspect_interface.objectName(),
            self.settings_interface.objectName(),
        ]

    def closeEvent(self, event: QCloseEvent) -> None:
        self.profiles_interface.cleanup()
        self.pack_interface.cleanup()
        self.inspect_interface.cleanup()
        super().closeEvent(event)
