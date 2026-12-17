"""Profiles discovery interface for browsing CurseForge modpack instances."""

from __future__ import annotations

from pathlib import Path

from PyQt6.QtCore import Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QResizeEvent
from PyQt6.QtWidgets import (
    QFileDialog,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QVBoxLayout,
    QWidget,
)
from qfluentwidgets import (
    BodyLabel,
    CaptionLabel,
    CardWidget,
    ComboBox,
    FluentIcon,
    IndeterminateProgressRing,
    InfoBar,
    InfoBarPosition,
    LineEdit,
    PrimaryPushButton,
    PushButton,
    SearchLineEdit,
    SmoothScrollArea,
    StrongBodyLabel,
    SubtitleLabel,
    ToolButton,
)

from pteropacker.core.config import (
    get_default_curseforge_dir,
    load_config,
    save_config,
)
from pteropacker.core.models import CurseForgeProfile
from pteropacker.ui.widgets.profile_card import ProfileCard
from pteropacker.ui.workers import IconBatchWorker, ScanWorker

_LOADER_FILTERS: list[tuple[str, str]] = [
    ("All Loaders", "all"),
    ("NeoForge", "neoforge"),
    ("Forge", "forge"),
    ("Fabric", "fabric"),
    ("Quilt", "quilt"),
    ("Vanilla", "vanilla"),
]


class ProfilesInterface(QWidget):
    """Browse, search, and select CurseForge profiles to pack."""

    pack_requested = pyqtSignal(object, object)  # (CurseForgeProfile, bytes | None)
    directory_changed = pyqtSignal(str)

    def __init__(
        self,
        initial_dir: str | Path | None = None,
        auto_scan: bool = True,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("profilesInterface")

        self._profiles: list[CurseForgeProfile] = []
        self._cards: list[ProfileCard] = []
        self._card_by_id: dict[str, ProfileCard] = {}
        self._icon_cache: dict[str, bytes] = {}
        self._current_columns: int = 2
        self._scan_generation: int = 0
        self._scan_worker: ScanWorker | None = None
        self._icon_worker: IconBatchWorker | None = None
        self._last_scan_error: str | None = None

        resolved_initial = str(initial_dir or load_config().curseforge_dir)
        self._init_ui(resolved_initial)

        if auto_scan:
            QTimer.singleShot(50, self.start_scan)

    def _init_ui(self, initial_dir: str) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 20)
        root.setSpacing(14)

        # Page title
        header_row = QHBoxLayout()
        title_col = QVBoxLayout()
        title_col.setSpacing(2)
        title_col.addWidget(SubtitleLabel("CurseForge Profiles", self))
        title_col.addWidget(
            CaptionLabel(
                "Discover local CurseForge modpack instances and export them to .ppack archives.",
                self,
            )
        )
        header_row.addLayout(title_col, 1)
        root.addLayout(header_row)

        # Directory selector card
        dir_card = CardWidget(self)
        dir_layout = QVBoxLayout(dir_card)
        dir_layout.setContentsMargins(16, 12, 16, 12)
        dir_layout.setSpacing(8)

        dir_controls = QHBoxLayout()
        dir_controls.setSpacing(8)

        self.dir_edit = LineEdit(dir_card)
        self.dir_edit.setText(initial_dir)
        self.dir_edit.setPlaceholderText("Path to CurseForge folder or Instances directory...")
        self.dir_edit.returnPressed.connect(self._on_dir_submitted)
        dir_controls.addWidget(self.dir_edit, 1)

        self.browse_btn = PushButton(FluentIcon.FOLDER, "Browse...", dir_card)
        self.browse_btn.clicked.connect(self._on_browse_clicked)
        dir_controls.addWidget(self.browse_btn)

        self.rescan_btn = PrimaryPushButton(FluentIcon.SYNC, "Rescan", dir_card)
        self.rescan_btn.clicked.connect(self.start_scan)
        dir_controls.addWidget(self.rescan_btn)

        self.reset_btn = ToolButton(FluentIcon.RETURN, dir_card)
        self.reset_btn.setToolTip("Reset to default CurseForge directory")
        self.reset_btn.clicked.connect(self._on_reset_clicked)
        dir_controls.addWidget(self.reset_btn)

        dir_layout.addLayout(dir_controls)

        self.resolved_status_label = CaptionLabel("Ready to scan CurseForge directory.", dir_card)
        self.resolved_status_label.setWordWrap(True)
        dir_layout.addWidget(self.resolved_status_label)
        root.addWidget(dir_card)

        # Filter bar
        filter_row = QHBoxLayout()
        filter_row.setSpacing(10)

        self.search_edit = SearchLineEdit(self)
        self.search_edit.setPlaceholderText("Search by pack name, author, or MC version...")
        self.search_edit.setClearButtonEnabled(True)
        self.search_edit.textChanged.connect(self._apply_filters)
        filter_row.addWidget(self.search_edit, 1)

        self.loader_combo = ComboBox(self)
        self.loader_combo.setMinimumWidth(150)
        for label, value in _LOADER_FILTERS:
            self.loader_combo.addItem(label, userData=value)
        self.loader_combo.currentIndexChanged.connect(self._apply_filters)
        filter_row.addWidget(self.loader_combo)

        self.count_badge = QLabel("0 profiles", self)
        self.count_badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.count_badge.setStyleSheet(
            "background-color: rgba(16, 185, 129, 0.16);"
            "border: 1px solid rgba(16, 185, 129, 0.35);"
            "color: #10b981;"
            "font-size: 12px;"
            "font-weight: 600;"
            "border-radius: 8px;"
            "padding: 4px 10px;"
        )
        filter_row.addWidget(self.count_badge)

        self.progress_ring = IndeterminateProgressRing(self)
        self.progress_ring.setFixedSize(22, 22)
        self.progress_ring.setStrokeWidth(3)
        self.progress_ring.hide()
        filter_row.addWidget(self.progress_ring)

        root.addLayout(filter_row)

        # Scrollable grid area
        self.scroll_area = SmoothScrollArea(self)
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.enableTransparentBackground()

        self.grid_container = QWidget(self.scroll_area)
        self.grid_container.setStyleSheet("background: transparent;")
        self.container_layout = QVBoxLayout(self.grid_container)
        self.container_layout.setContentsMargins(0, 0, 6, 0)
        self.container_layout.setSpacing(12)

        self.grid_widget = QWidget(self.grid_container)
        self.grid_widget.setStyleSheet("background: transparent;")
        self.grid_layout = QGridLayout(self.grid_widget)
        self.grid_layout.setContentsMargins(0, 0, 0, 0)
        self.grid_layout.setSpacing(14)
        self.container_layout.addWidget(self.grid_widget)

        # Helpful empty-state card
        self.empty_card = CardWidget(self.grid_container)
        empty_layout = QVBoxLayout(self.empty_card)
        empty_layout.setContentsMargins(28, 32, 28, 32)
        empty_layout.setSpacing(10)
        empty_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.empty_title = StrongBodyLabel("No Modpack Profiles Found", self.empty_card)
        self.empty_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        empty_layout.addWidget(self.empty_title)

        self.empty_subtitle = BodyLabel(
            "Select your CurseForge directory or Instances folder above and click Rescan.",
            self.empty_card,
        )
        self.empty_subtitle.setWordWrap(True)
        self.empty_subtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)
        empty_layout.addWidget(self.empty_subtitle)

        empty_actions = QHBoxLayout()
        empty_actions.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty_browse_btn = PushButton(FluentIcon.FOLDER, "Choose Folder...", self.empty_card)
        self.empty_browse_btn.clicked.connect(self._on_browse_clicked)
        empty_actions.addWidget(self.empty_browse_btn)

        self.empty_clear_btn = PushButton(FluentIcon.CLOSE, "Clear Filters", self.empty_card)
        self.empty_clear_btn.clicked.connect(self._clear_filters)
        self.empty_clear_btn.hide()
        empty_actions.addWidget(self.empty_clear_btn)
        empty_layout.addLayout(empty_actions)

        self.empty_card.hide()
        self.container_layout.addWidget(self.empty_card)
        self.container_layout.addStretch(1)

        self.scroll_area.setWidget(self.grid_container)
        root.addWidget(self.scroll_area, 1)

    def set_directory(self, dir_path: str | Path, scan: bool = True) -> None:
        """Update the directory field and optionally trigger a rescan."""
        path_str = str(dir_path)
        if self.dir_edit.text().strip() != path_str:
            self.dir_edit.setText(path_str)
        if scan:
            self.start_scan()

    def _persist_curseforge_dir(self, path_str: str) -> None:
        cfg = load_config()
        if cfg.curseforge_dir != path_str:
            cfg.curseforge_dir = path_str
            save_config(cfg)
            self.directory_changed.emit(path_str)

    def _on_dir_submitted(self) -> None:
        path_str = self.dir_edit.text().strip()
        if path_str:
            self._persist_curseforge_dir(path_str)
            self.start_scan()

    def _on_browse_clicked(self) -> None:
        current = self.dir_edit.text().strip() or str(get_default_curseforge_dir())
        chosen = QFileDialog.getExistingDirectory(
            self,
            "Select CurseForge Directory or Instances Folder",
            current,
        )
        if chosen:
            self.dir_edit.setText(chosen)
            self._persist_curseforge_dir(chosen)
            self.start_scan()

    def _on_reset_clicked(self) -> None:
        default_dir = str(get_default_curseforge_dir())
        self.dir_edit.setText(default_dir)
        self._persist_curseforge_dir(default_dir)
        self.start_scan()

    def _clear_filters(self) -> None:
        self.search_edit.clear()
        self.loader_combo.setCurrentIndex(0)

    def _cancel_icon_worker(self) -> None:
        if self._icon_worker is not None:
            worker = self._icon_worker
            self._icon_worker = None
            worker.cancel()
            try:
                worker.icon_loaded.disconnect()
            except TypeError:
                pass
            if worker.isRunning():
                worker.wait(500)

    def start_scan(self) -> None:
        """Start an asynchronous scan of the configured directory."""
        raw_dir = self.dir_edit.text().strip()
        if not raw_dir:
            raw_dir = str(get_default_curseforge_dir())
            self.dir_edit.setText(raw_dir)

        self._persist_curseforge_dir(raw_dir)
        self._cancel_icon_worker()

        if self._scan_worker is not None and self._scan_worker.isRunning():
            self._scan_worker.requestInterruption()
            try:
                self._scan_worker.scan_finished.disconnect()
                self._scan_worker.scan_failed.disconnect()
            except TypeError:
                pass

        self._scan_generation += 1
        gen = self._scan_generation
        self._last_scan_error = None

        self.progress_ring.show()
        self.rescan_btn.setEnabled(False)
        self.resolved_status_label.setText(f"Scanning {raw_dir}...")

        worker = ScanWorker(raw_dir, self)
        self._scan_worker = worker
        worker.scan_finished.connect(
            lambda resolved, profiles, g=gen: self._on_scan_finished(g, resolved, profiles)
        )
        worker.scan_failed.connect(
            lambda err, g=gen: self._on_scan_failed(g, err)
        )
        worker.finished.connect(worker.deleteLater)
        worker.start()

    def _on_scan_finished(
        self,
        generation: int,
        resolved_dir: str,
        profiles: list[CurseForgeProfile],
    ) -> None:
        if generation != self._scan_generation:
            return

        self.progress_ring.hide()
        self.rescan_btn.setEnabled(True)
        self._profiles = list(profiles)
        self._last_scan_error = None
        self.resolved_status_label.setText(f"Resolved Instances path: {resolved_dir}")

        self._rebuild_cards()
        self._apply_filters()
        self._start_icon_batch(generation)

    def _on_scan_failed(self, generation: int, error_msg: str) -> None:
        if generation != self._scan_generation:
            return

        self.progress_ring.hide()
        self.rescan_btn.setEnabled(True)
        self._profiles = []
        self._last_scan_error = error_msg
        self.resolved_status_label.setText(f"Scan issue: {error_msg}")
        self._rebuild_cards()
        self._apply_filters()

        InfoBar.warning(
            title="CurseForge Scan Issue",
            content=error_msg,
            orient=Qt.Orientation.Horizontal,
            isClosable=True,
            duration=4000,
            position=InfoBarPosition.TOP_RIGHT,
            parent=self,
        )

    def _rebuild_cards(self) -> None:
        self._clear_grid_layout()
        for card in self._cards:
            card.setParent(None)
            card.deleteLater()
        self._cards.clear()
        self._card_by_id.clear()

        for profile in self._profiles:
            card = ProfileCard(profile, self.grid_widget)
            if profile.id in self._icon_cache:
                card.set_icon_bytes(self._icon_cache[profile.id])
            card.pack_clicked.connect(self._on_card_pack_clicked)
            self._cards.append(card)
            self._card_by_id[profile.id] = card

    def _start_icon_batch(self, generation: int) -> None:
        self._cancel_icon_worker()
        if not self._profiles:
            return

        worker = IconBatchWorker(self._profiles, self)
        self._icon_worker = worker
        worker.icon_loaded.connect(
            lambda pid, data, g=generation: self._on_icon_loaded(g, pid, data)
        )
        worker.finished.connect(worker.deleteLater)
        worker.start()

    def _on_icon_loaded(self, generation: int, profile_id: str, data: bytes) -> None:
        if generation != self._scan_generation:
            return
        self._icon_cache[profile_id] = data
        card = self._card_by_id.get(profile_id)
        if card is not None:
            card.set_icon_bytes(data)

    def _on_card_pack_clicked(self, profile: CurseForgeProfile) -> None:
        icon_bytes = self._icon_cache.get(profile.id)
        self.pack_requested.emit(profile, icon_bytes)

    def _clear_grid_layout(self) -> None:
        while self.grid_layout.count():
            item = self.grid_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.hide()

    def _matching_cards(self) -> list[ProfileCard]:
        query = self.search_edit.text().strip().lower()
        loader_filter = self.loader_combo.currentData() or "all"

        matches: list[ProfileCard] = []
        for card in self._cards:
            p = card.profile
            p_loader = (p.mod_loader.type or "vanilla").lower()
            if loader_filter != "all" and p_loader != loader_filter:
                continue
            if query:
                haystack = " ".join(
                    [
                        p.name or "",
                        p.author or "",
                        p.minecraft_version or "",
                        p_loader,
                        p.version or "",
                    ]
                ).lower()
                if query not in haystack:
                    continue
            matches.append(card)
        return matches

    def _compute_columns(self) -> int:
        width = self.scroll_area.viewport().width()
        if width <= 0:
            width = self.width()
        if width >= 1020:
            return 3
        if width >= 660:
            return 2
        return 1

    def _apply_filters(self) -> None:
        visible_cards = self._matching_cards()
        total = len(self._profiles)
        shown = len(visible_cards)

        if total == shown:
            noun = "profile" if total == 1 else "profiles"
            self.count_badge.setText(f"{total} {noun}")
        else:
            self.count_badge.setText(f"{shown} of {total} profiles")

        self._reflow_grid(visible_cards)

        if shown == 0:
            self.grid_widget.hide()
            self.empty_card.show()
            if total > 0:
                self.empty_title.setText("No Profiles Match Your Filter")
                self.empty_subtitle.setText(
                    "Try clearing your search query or switching the mod loader filter."
                )
                self.empty_browse_btn.hide()
                self.empty_clear_btn.show()
            else:
                self.empty_title.setText("No Modpack Profiles Found")
                if self._last_scan_error:
                    self.empty_subtitle.setText(
                        f"{self._last_scan_error}\n\n"
                        "Choose a valid CurseForge directory or Instances folder to scan."
                    )
                else:
                    self.empty_subtitle.setText(
                        "No valid CurseForge modpack instances were found in this directory. "
                        "Choose your CurseForge folder (or its Instances subfolder) and click Rescan."
                    )
                self.empty_browse_btn.show()
                self.empty_clear_btn.hide()
        else:
            self.empty_card.hide()
            self.grid_widget.show()

    def _reflow_grid(self, visible_cards: list[ProfileCard] | None = None) -> None:
        if visible_cards is None:
            visible_cards = self._matching_cards()

        cols = self._compute_columns()
        self._current_columns = cols
        self._clear_grid_layout()

        for col in range(4):
            self.grid_layout.setColumnStretch(col, 1 if col < cols else 0)

        for idx, card in enumerate(visible_cards):
            row = idx // cols
            col = idx % cols
            card.show()
            self.grid_layout.addWidget(card, row, col)

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        new_cols = self._compute_columns()
        if new_cols != self._current_columns and self._cards:
            self._reflow_grid()

    def cleanup(self) -> None:
        """Stop any active background workers cleanly on shutdown."""
        self._cancel_icon_worker()
        if self._scan_worker is not None and self._scan_worker.isRunning():
            self._scan_worker.requestInterruption()
            self._scan_worker.wait(1000)
