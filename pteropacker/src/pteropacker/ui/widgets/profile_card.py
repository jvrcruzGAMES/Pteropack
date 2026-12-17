"""Modpack profile card widget for the Profiles grid."""

from __future__ import annotations

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout, QWidget
from qfluentwidgets import (
    CaptionLabel,
    ElevatedCardWidget,
    FluentIcon,
    PrimaryPushButton,
    StrongBodyLabel,
)

from pteropacker.core.models import CurseForgeProfile
from pteropacker.ui.theme import (
    bytes_to_rounded_pixmap,
    create_fallback_profile_pixmap,
    format_bytes,
    get_loader_color,
)


def _make_pill(text: str, bg_color: str | None = None) -> QLabel:
    """Create a compact rounded pill badge."""
    pill = QLabel(text)
    pill.setAlignment(Qt.AlignmentFlag.AlignCenter)
    pill.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
    if bg_color:
        pill.setStyleSheet(
            f"background-color: {bg_color};"
            "color: #ffffff;"
            "font-size: 11px;"
            "font-weight: 600;"
            "border-radius: 6px;"
            "padding: 2px 8px;"
        )
    else:
        pill.setStyleSheet(
            "background-color: rgba(128, 128, 128, 0.16);"
            "border: 1px solid rgba(128, 128, 128, 0.25);"
            "font-size: 11px;"
            "border-radius: 6px;"
            "padding: 2px 8px;"
        )
    return pill


class ProfileCard(ElevatedCardWidget):
    """Card displaying a detected CurseForge modpack instance."""

    pack_clicked = pyqtSignal(object)

    def __init__(
        self,
        profile: CurseForgeProfile,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.profile = profile
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setMinimumWidth(290)
        self._init_ui()

    def _init_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(16, 14, 16, 14)
        root.setSpacing(12)

        # Header row: 56x56 icon + name/version/author
        header = QHBoxLayout()
        header.setSpacing(12)

        self.icon_label = QLabel(self)
        self.icon_label.setFixedSize(56, 56)
        self.icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.icon_label.setPixmap(
            create_fallback_profile_pixmap(
                self.profile.name,
                self.profile.mod_loader.type,
                size=56,
            )
        )
        header.addWidget(self.icon_label, 0, Qt.AlignmentFlag.AlignTop)

        title_col = QVBoxLayout()
        title_col.setSpacing(4)

        self.name_label = StrongBodyLabel(self.profile.name, self)
        self.name_label.setWordWrap(True)
        self.name_label.setToolTip(self.profile.name)
        title_col.addWidget(self.name_label)

        ver_text = f"v{self.profile.version}" if self.profile.version else "v1.0.0"
        if self.profile.author:
            subtitle_text = f"{ver_text}  •  by {self.profile.author}"
        else:
            subtitle_text = ver_text
        self.subtitle_label = CaptionLabel(subtitle_text, self)
        self.subtitle_label.setWordWrap(True)
        title_col.addWidget(self.subtitle_label)
        title_col.addStretch(1)

        header.addLayout(title_col, 1)
        root.addLayout(header)

        # Metadata pills split across two clean rows so narrow cards never clip
        loader_type = (self.profile.mod_loader.type or "vanilla").lower()
        loader_display = loader_type.capitalize()
        if loader_type == "neoforge":
            loader_display = "NeoForge"
        if self.profile.mod_loader.version:
            loader_label = f"{loader_display} {self.profile.mod_loader.version}"
        else:
            loader_label = loader_display

        pills_row_1 = QHBoxLayout()
        pills_row_1.setSpacing(6)
        pills_row_1.addWidget(_make_pill(loader_label, get_loader_color(loader_type)))
        pills_row_1.addWidget(_make_pill(f"MC {self.profile.minecraft_version or '?'}"))
        pills_row_1.addWidget(_make_pill(f"Java {self.profile.recommended_java_major_version}"))
        pills_row_1.addStretch(1)
        root.addLayout(pills_row_1)

        pills_row_2 = QHBoxLayout()
        pills_row_2.setSpacing(6)
        mod_word = "mod" if self.profile.mod_count == 1 else "mods"
        pills_row_2.addWidget(_make_pill(f"{self.profile.mod_count} {mod_word}"))
        pills_row_2.addWidget(_make_pill(format_bytes(self.profile.estimated_pack_bytes)))
        pills_row_2.addStretch(1)
        root.addLayout(pills_row_2)

        # Action footer
        footer = QHBoxLayout()
        footer.addStretch(1)
        self.pack_button = PrimaryPushButton(FluentIcon.ZIP_FOLDER, "Pack to .ppack", self)
        self.pack_button.clicked.connect(lambda: self.pack_clicked.emit(self.profile))
        footer.addWidget(self.pack_button)
        root.addLayout(footer)

    def set_icon_bytes(self, data: bytes) -> None:
        """Update the card icon from raw image bytes."""
        pixmap = bytes_to_rounded_pixmap(data, size=56, radius=10)
        if pixmap is not None:
            self.icon_label.setPixmap(pixmap)
