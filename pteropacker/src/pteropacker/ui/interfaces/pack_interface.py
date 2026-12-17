"""Pack builder interface for configuring and exporting a profile to `.ppack`."""

from __future__ import annotations

import os
import sys
from pathlib import Path

from PyQt6.QtCore import Qt, QUrl, pyqtSignal
from PyQt6.QtGui import QColor, QDesktopServices, QFont
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)
from qfluentwidgets import (
    BodyLabel,
    CaptionLabel,
    CardWidget,
    FluentIcon,
    InfoBar,
    InfoBarPosition,
    LineEdit,
    PrimaryPushButton,
    ProgressBar,
    PushButton,
    SmoothScrollArea,
    SpinBox,
    StrongBodyLabel,
    SubtitleLabel,
    SwitchButton,
    TableWidget,
)

from pteropacker.core.config import load_config
from pteropacker.core.models import (
    CurseForgeProfile,
    PackOptions,
    PackProgress,
    PackResult,
    TopLevelPreviewItem,
)
from pteropacker.core.scanner import preview_profile_contents
from pteropacker.core.validation import slugify_pack_name
from pteropacker.ui.theme import (
    bytes_to_rounded_pixmap,
    create_fallback_profile_pixmap,
    format_bytes,
)
from pteropacker.ui.workers import IconBatchWorker, PackWorker


def _open_folder_in_explorer(folder_path: Path) -> None:
    """Open a local directory in the system file manager."""
    target = folder_path if folder_path.exists() else folder_path.parent
    if not target.exists():
        return
    if sys.platform.startswith("win"):
        try:
            os.startfile(str(target))  # type: ignore[attr-defined]
            return
        except OSError:
            pass
    QDesktopServices.openUrl(QUrl.fromLocalFile(str(target)))


class PackInterface(QWidget):
    """Configure metadata, exclusions, and build a `.ppack` archive."""

    back_requested = pyqtSignal()
    inspect_requested = pyqtSignal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("packInterface")

        cfg = load_config()
        self._default_output_dir = Path(cfg.output_dir)
        self._default_embed_icon = bool(cfg.embed_icon)

        self._profile: CurseForgeProfile | None = None
        self._default_included_map: dict[str, bool] = {}
        self._user_excluded: set[str] = set()
        self._user_forced: set[str] = set()
        self._preview_items: list[TopLevelPreviewItem] = []
        self._updating_table = False

        self._pack_worker: PackWorker | None = None
        self._icon_worker: IconBatchWorker | None = None
        self._last_output_path: str | None = None

        self._init_ui()
        self._show_empty_state(True)

    def _init_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 20)
        root.setSpacing(14)

        # Empty-state placeholder when no profile has been selected yet
        self.empty_card = CardWidget(self)
        empty_layout = QVBoxLayout(self.empty_card)
        empty_layout.setContentsMargins(32, 40, 32, 40)
        empty_layout.setSpacing(12)
        empty_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        empty_title = SubtitleLabel("No Profile Selected", self.empty_card)
        empty_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        empty_layout.addWidget(empty_title)

        empty_desc = BodyLabel(
            "Select a CurseForge modpack on the Profiles page and click \"Pack to .ppack\" to configure and build an archive.",
            self.empty_card,
        )
        empty_desc.setWordWrap(True)
        empty_desc.setAlignment(Qt.AlignmentFlag.AlignCenter)
        empty_layout.addWidget(empty_desc)

        choose_btn = PrimaryPushButton(FluentIcon.GAME, "Go to Profiles", self.empty_card)
        choose_btn.clicked.connect(self.back_requested.emit)
        empty_layout.addWidget(choose_btn, 0, Qt.AlignmentFlag.AlignCenter)

        root.addWidget(self.empty_card)

        # Main pack workspace
        self.workspace = QWidget(self)
        ws_layout = QVBoxLayout(self.workspace)
        ws_layout.setContentsMargins(0, 0, 0, 0)
        ws_layout.setSpacing(14)

        # Header card
        header_card = CardWidget(self.workspace)
        header_layout = QHBoxLayout(header_card)
        header_layout.setContentsMargins(16, 12, 16, 12)
        header_layout.setSpacing(14)

        self.back_btn = PushButton(FluentIcon.RETURN, "Back to Profiles", header_card)
        self.back_btn.clicked.connect(self.back_requested.emit)
        header_layout.addWidget(self.back_btn)

        self.icon_label = QLabel(header_card)
        self.icon_label.setFixedSize(56, 56)
        self.icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        header_layout.addWidget(self.icon_label)

        title_col = QVBoxLayout()
        title_col.setSpacing(2)
        self.title_label = SubtitleLabel("", header_card)
        self.runtime_label = CaptionLabel("", header_card)
        self.runtime_label.setWordWrap(True)
        title_col.addWidget(self.title_label)
        title_col.addWidget(self.runtime_label)
        header_layout.addLayout(title_col, 1)

        ws_layout.addWidget(header_card)

        # Scrollable cards body
        self.scroll_area = SmoothScrollArea(self.workspace)
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.enableTransparentBackground()

        scroll_content = QWidget(self.scroll_area)
        scroll_content.setStyleSheet("background: transparent;")
        body_layout = QVBoxLayout(scroll_content)
        body_layout.setContentsMargins(0, 0, 6, 0)
        body_layout.setSpacing(14)

        # 1. Metadata card
        meta_card = CardWidget(scroll_content)
        meta_layout = QVBoxLayout(meta_card)
        meta_layout.setContentsMargins(18, 16, 18, 16)
        meta_layout.setSpacing(12)
        meta_layout.addWidget(StrongBodyLabel("Pack Metadata", meta_card))

        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        form.setHorizontalSpacing(18)
        form.setVerticalSpacing(10)

        self.name_edit = LineEdit(meta_card)
        self.version_edit = LineEdit(meta_card)
        self.author_edit = LineEdit(meta_card)
        self.description_edit = LineEdit(meta_card)
        self.description_edit.setPlaceholderText("Optional pack description...")

        self.ram_spin = SpinBox(meta_card)
        self.ram_spin.setRange(512, 65536)
        self.ram_spin.setSingleStep(512)
        self.ram_spin.setSuffix(" MB")
        self.ram_spin.setValue(4096)

        self.embed_icon_switch = SwitchButton(meta_card)
        self.embed_icon_switch.setOnText("Embed pack icon")
        self.embed_icon_switch.setOffText("Do not embed icon")
        self.embed_icon_switch.setChecked(self._default_embed_icon)

        form.addRow(BodyLabel("Pack Name", meta_card), self.name_edit)
        form.addRow(BodyLabel("Version", meta_card), self.version_edit)
        form.addRow(BodyLabel("Author", meta_card), self.author_edit)
        form.addRow(BodyLabel("Description", meta_card), self.description_edit)
        form.addRow(BodyLabel("Recommended RAM", meta_card), self.ram_spin)
        form.addRow(BodyLabel("Embed Icon", meta_card), self.embed_icon_switch)
        meta_layout.addLayout(form)
        body_layout.addWidget(meta_card)

        # 2. Contents & Exclusions card
        contents_card = CardWidget(scroll_content)
        contents_layout = QVBoxLayout(contents_card)
        contents_layout.setContentsMargins(18, 16, 18, 16)
        contents_layout.setSpacing(10)

        contents_header = QHBoxLayout()
        contents_header.addWidget(StrongBodyLabel("Contents & Exclusions", contents_card))
        contents_header.addStretch(1)
        self.preview_summary_label = CaptionLabel("", contents_card)
        contents_header.addWidget(self.preview_summary_label)
        self.refresh_preview_btn = PushButton(FluentIcon.SYNC, "Refresh Preview", contents_card)
        self.refresh_preview_btn.clicked.connect(self._refresh_preview)
        contents_header.addWidget(self.refresh_preview_btn)
        contents_layout.addLayout(contents_header)

        self.contents_table = TableWidget(contents_card)
        self.contents_table.setColumnCount(5)
        self.contents_table.setHorizontalHeaderLabels(
            ["Include", "Name", "Size", "Category", "Reason"]
        )
        self.contents_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.contents_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.contents_table.verticalHeader().setVisible(False)
        self.contents_table.setMinimumHeight(230)
        self.contents_table.setBorderVisible(True)
        self.contents_table.setBorderRadius(8)

        tbl_header = self.contents_table.horizontalHeader()
        tbl_header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        tbl_header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        tbl_header.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        tbl_header.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        tbl_header.setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        self.contents_table.itemChanged.connect(self._on_table_item_changed)
        contents_layout.addWidget(self.contents_table)

        globs_row = QHBoxLayout()
        globs_row.setSpacing(10)
        globs_row.addWidget(BodyLabel("Custom Exclusion Globs", contents_card))
        self.custom_excludes_edit = LineEdit(contents_card)
        self.custom_excludes_edit.setPlaceholderText("e.g. resourcepacks/**, *.bak")
        self.custom_excludes_edit.returnPressed.connect(self._refresh_preview)
        globs_row.addWidget(self.custom_excludes_edit, 1)
        contents_layout.addLayout(globs_row)

        body_layout.addWidget(contents_card)

        # 3. Output & Build card
        output_card = CardWidget(scroll_content)
        output_layout = QVBoxLayout(output_card)
        output_layout.setContentsMargins(18, 16, 18, 16)
        output_layout.setSpacing(12)
        output_layout.addWidget(StrongBodyLabel("Output & Build", output_card))

        out_path_row = QHBoxLayout()
        out_path_row.setSpacing(8)
        self.output_path_edit = LineEdit(output_card)
        self.output_path_edit.setPlaceholderText("Select destination .ppack file path...")
        out_path_row.addWidget(self.output_path_edit, 1)

        self.browse_output_btn = PushButton(FluentIcon.SAVE_AS, "Browse...", output_card)
        self.browse_output_btn.clicked.connect(self._on_browse_output)
        out_path_row.addWidget(self.browse_output_btn)
        output_layout.addLayout(out_path_row)

        self.progress_bar = ProgressBar(output_card)
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        output_layout.addWidget(self.progress_bar)

        self.status_label = CaptionLabel("Ready to build .ppack archive.", output_card)
        self.status_label.setWordWrap(True)
        output_layout.addWidget(self.status_label)

        actions_row = QHBoxLayout()
        actions_row.setSpacing(10)

        self.build_btn = PrimaryPushButton(FluentIcon.PLAY, "Build .ppack", output_card)
        self.build_btn.clicked.connect(self._start_pack)
        actions_row.addWidget(self.build_btn)

        self.cancel_btn = PushButton(FluentIcon.CANCEL, "Cancel", output_card)
        self.cancel_btn.setEnabled(False)
        self.cancel_btn.clicked.connect(self._cancel_pack)
        actions_row.addWidget(self.cancel_btn)

        actions_row.addStretch(1)

        self.inspect_result_btn = PushButton(FluentIcon.SEARCH, "Inspect Result", output_card)
        self.inspect_result_btn.setEnabled(False)
        self.inspect_result_btn.clicked.connect(self._on_inspect_result)
        actions_row.addWidget(self.inspect_result_btn)

        self.open_folder_btn = PushButton(FluentIcon.FOLDER, "Open Output Folder", output_card)
        self.open_folder_btn.clicked.connect(self._on_open_output_folder)
        actions_row.addWidget(self.open_folder_btn)

        output_layout.addLayout(actions_row)
        body_layout.addWidget(output_card)
        body_layout.addStretch(1)

        self.scroll_area.setWidget(scroll_content)
        ws_layout.addWidget(self.scroll_area, 1)
        root.addWidget(self.workspace, 1)

    def _show_empty_state(self, empty: bool) -> None:
        self.empty_card.setVisible(empty)
        self.workspace.setVisible(not empty)

    def set_default_output_dir(self, dir_path: str | Path) -> None:
        """Update the default output directory used for newly selected profiles."""
        self._default_output_dir = Path(dir_path)

    def set_default_embed_icon(self, enabled: bool) -> None:
        """Update the default embed-icon setting."""
        self._default_embed_icon = bool(enabled)
        if self._profile is None:
            self.embed_icon_switch.setChecked(self._default_embed_icon)

    def set_profile(
        self,
        profile: CurseForgeProfile,
        icon_bytes: bytes | None = None,
    ) -> None:
        """Populate the pack builder with a CurseForge profile."""
        self._stop_icon_worker()
        self._profile = profile
        self._last_output_path = None
        self.inspect_result_btn.setEnabled(False)
        self._show_empty_state(False)

        # Header
        self.title_label.setText(profile.name)
        loader_type = (profile.mod_loader.type or "vanilla").capitalize()
        if (profile.mod_loader.type or "").lower() == "neoforge":
            loader_type = "NeoForge"
        loader_ver = f" {profile.mod_loader.version}" if profile.mod_loader.version else ""
        self.runtime_label.setText(
            f"Minecraft {profile.minecraft_version or '?'}  •  "
            f"{loader_type}{loader_ver}  •  "
            f"Java {profile.recommended_java_major_version}  •  "
            f"{profile.mod_count} mods"
        )

        if icon_bytes:
            pix = bytes_to_rounded_pixmap(icon_bytes, size=56, radius=10)
            if pix is not None:
                self.icon_label.setPixmap(pix)
            else:
                self.icon_label.setPixmap(
                    create_fallback_profile_pixmap(profile.name, profile.mod_loader.type, size=56)
                )
        else:
            self.icon_label.setPixmap(
                create_fallback_profile_pixmap(profile.name, profile.mod_loader.type, size=56)
            )
            self._fetch_profile_icon(profile)

        # Metadata
        cfg = load_config()
        self._default_output_dir = Path(cfg.output_dir)
        self._default_embed_icon = bool(cfg.embed_icon)

        self.name_edit.setText(profile.name)
        self.version_edit.setText(profile.version or "1.0.0")
        self.author_edit.setText(profile.author or "")
        self.description_edit.setText("")
        self.ram_spin.setValue(profile.recommended_mb or 4096)
        self.embed_icon_switch.setChecked(self._default_embed_icon)

        # Output path
        slug = slugify_pack_name(profile.name) or "modpack"
        ver = (profile.version or "").strip()
        filename = f"{slug}-{ver}.ppack" if ver else f"{slug}.ppack"
        self.output_path_edit.setText(str(self._default_output_dir / filename))

        # Reset exclusions and preview
        self.custom_excludes_edit.clear()
        self._user_excluded.clear()
        self._user_forced.clear()
        self._default_included_map.clear()

        baseline = preview_profile_contents(profile)
        for item in baseline:
            self._default_included_map[item.name] = item.included

        self._populate_preview_table(baseline)

        self.progress_bar.setValue(0)
        self.status_label.setText("Ready to build .ppack archive.")

    def _fetch_profile_icon(self, profile: CurseForgeProfile) -> None:
        worker = IconBatchWorker([profile], self)
        self._icon_worker = worker
        worker.icon_loaded.connect(self._on_profile_icon_loaded)
        worker.finished.connect(worker.deleteLater)
        worker.start()

    def _on_profile_icon_loaded(self, profile_id: str, data: bytes) -> None:
        if self._profile is None or self._profile.id != profile_id:
            return
        pix = bytes_to_rounded_pixmap(data, size=56, radius=10)
        if pix is not None:
            self.icon_label.setPixmap(pix)

    def _stop_icon_worker(self) -> None:
        if self._icon_worker is not None:
            worker = self._icon_worker
            self._icon_worker = None
            worker.cancel()
            try:
                worker.icon_loaded.disconnect()
            except TypeError:
                pass
            if worker.isRunning():
                worker.wait(400)

    def _parse_custom_globs(self) -> list[str]:
        raw = self.custom_excludes_edit.text()
        return [part.strip() for part in raw.split(",") if part.strip()]

    def _build_exclusion_lists(self) -> tuple[list[str], list[str]]:
        extra_excludes = self._parse_custom_globs()
        for name in sorted(self._user_excluded):
            extra_excludes.append(name)

        force_include = sorted(self._user_forced)
        return extra_excludes, force_include

    def _refresh_preview(self) -> None:
        if self._profile is None:
            return
        extra_excludes, force_include = self._build_exclusion_lists()
        items = preview_profile_contents(
            self._profile,
            extra_excludes=extra_excludes,
            force_include=force_include,
        )
        self._populate_preview_table(items)

    def _populate_preview_table(self, items: list[TopLevelPreviewItem]) -> None:
        self._preview_items = list(items)
        self._updating_table = True
        try:
            self.contents_table.setRowCount(len(items))
            included_count = 0
            included_bytes = 0

            muted_color = QColor("#94a3b8")
            italic_font = QFont()
            italic_font.setItalic(True)

            for row, item in enumerate(items):
                if item.included and not item.locked:
                    included_count += 1
                    included_bytes += max(0, item.size_bytes)

                check_item = QTableWidgetItem()
                check_item.setData(Qt.ItemDataRole.UserRole, item.name)
                if item.locked:
                    check_item.setCheckState(Qt.CheckState.Unchecked)
                    check_item.setFlags(
                        Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable
                    )
                    check_item.setText("Locked")
                    check_item.setToolTip("Locked: server software is always excluded")
                else:
                    check_item.setCheckState(
                        Qt.CheckState.Checked if item.included else Qt.CheckState.Unchecked
                    )
                    check_item.setFlags(
                        Qt.ItemFlag.ItemIsEnabled
                        | Qt.ItemFlag.ItemIsSelectable
                        | Qt.ItemFlag.ItemIsUserCheckable
                    )

                name_text = f"{item.name}/" if item.is_dir else item.name
                name_item = QTableWidgetItem(name_text)
                size_item = QTableWidgetItem(format_bytes(item.size_bytes))
                size_item.setTextAlignment(
                    Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
                )
                cat_item = QTableWidgetItem(item.category)
                reason_item = QTableWidgetItem(item.reason)

                row_items = [check_item, name_item, size_item, cat_item, reason_item]
                for col, cell in enumerate(row_items):
                    if item.locked:
                        cell.setForeground(muted_color)
                        cell.setFont(italic_font)
                        if col > 0:
                            cell.setToolTip("Locked: server software cannot be included")
                    self.contents_table.setItem(row, col, cell)

            self.preview_summary_label.setText(
                f"{included_count} of {len(items)} top-level entries included "
                f"({format_bytes(included_bytes)})"
            )
        finally:
            self._updating_table = False

    def _on_table_item_changed(self, changed_item: QTableWidgetItem) -> None:
        if self._updating_table or changed_item.column() != 0:
            return
        name = changed_item.data(Qt.ItemDataRole.UserRole)
        if not name:
            return

        # Guard against locked items
        preview_match = next((it for it in self._preview_items if it.name == name), None)
        if preview_match is not None and preview_match.locked:
            self._updating_table = True
            changed_item.setCheckState(Qt.CheckState.Unchecked)
            self._updating_table = False
            return

        is_checked = changed_item.checkState() == Qt.CheckState.Checked
        default_included = self._default_included_map.get(name, True)

        if is_checked:
            self._user_excluded.discard(name)
            if not default_included:
                self._user_forced.add(name)
        else:
            self._user_forced.discard(name)
            if default_included:
                self._user_excluded.add(name)

        self._refresh_preview()

    def _on_browse_output(self) -> None:
        current = self.output_path_edit.text().strip() or str(self._default_output_dir)
        selected, _ = QFileDialog.getSaveFileName(
            self,
            "Save .ppack Archive",
            current,
            "Pteropack Archive (*.ppack);;All Files (*)",
        )
        if selected:
            if not selected.lower().endswith(".ppack"):
                selected += ".ppack"
            self.output_path_edit.setText(selected)

    def _on_open_output_folder(self) -> None:
        raw = self.output_path_edit.text().strip()
        target = Path(raw).parent if raw else self._default_output_dir
        _open_folder_in_explorer(target)

    def _on_inspect_result(self) -> None:
        if self._last_output_path:
            self.inspect_requested.emit(self._last_output_path)

    def _set_building_state(self, building: bool) -> None:
        self.build_btn.setEnabled(not building)
        self.cancel_btn.setEnabled(building)
        self.back_btn.setEnabled(not building)
        self.browse_output_btn.setEnabled(not building)
        self.refresh_preview_btn.setEnabled(not building)

    def _start_pack(self) -> None:
        if self._profile is None:
            return
        if self._pack_worker is not None and self._pack_worker.isRunning():
            return

        output_path = self.output_path_edit.text().strip()
        if not output_path:
            InfoBar.warning(
                title="Missing Output Path",
                content="Please choose a destination .ppack file path.",
                orient=Qt.Orientation.Horizontal,
                isClosable=True,
                duration=3000,
                position=InfoBarPosition.TOP_RIGHT,
                parent=self,
            )
            return

        extra_excludes, force_include = self._build_exclusion_lists()
        options = PackOptions(
            output_path=output_path,
            pack_name=self.name_edit.text().strip() or self._profile.name,
            pack_version=self.version_edit.text().strip() or self._profile.version,
            author=self.author_edit.text().strip() or None,
            description=self.description_edit.text().strip() or None,
            recommended_mb=int(self.ram_spin.value()),
            extra_excludes=extra_excludes,
            force_include=force_include,
            embed_icon=self.embed_icon_switch.isChecked(),
        )

        self._set_building_state(True)
        self.inspect_result_btn.setEnabled(False)
        self.progress_bar.setValue(0)
        self.status_label.setText("Starting pack build...")

        worker = PackWorker(self._profile, options, self)
        self._pack_worker = worker
        worker.pack_progress.connect(self._on_pack_progress)
        worker.pack_finished.connect(self._on_pack_finished)
        worker.pack_failed.connect(self._on_pack_failed)
        worker.pack_cancelled.connect(self._on_pack_cancelled)
        worker.finished.connect(worker.deleteLater)
        worker.start()

    def _cancel_pack(self) -> None:
        if self._pack_worker is not None and self._pack_worker.isRunning():
            self.cancel_btn.setEnabled(False)
            self.status_label.setText("Cancelling build...")
            self._pack_worker.cancel()

    def _on_pack_progress(self, progress: PackProgress) -> None:
        pct = 0
        if progress.total_bytes > 0:
            pct = min(100, int(progress.processed_bytes * 100 / progress.total_bytes))
        elif progress.total_files > 0:
            pct = min(100, int(progress.processed_files * 100 / progress.total_files))
        self.progress_bar.setValue(pct)

        file_part = f" — {progress.current_file}" if progress.current_file else ""
        self.status_label.setText(
            f"[{progress.phase}] {progress.processed_files}/{progress.total_files} files "
            f"({format_bytes(progress.processed_bytes)} / {format_bytes(progress.total_bytes)})"
            f"{file_part}"
        )

    def _on_pack_finished(self, result: PackResult) -> None:
        self._pack_worker = None
        self._set_building_state(False)
        self.progress_bar.setValue(100)
        self._last_output_path = result.output_path
        self.inspect_result_btn.setEnabled(True)

        size_str = format_bytes(result.archive_bytes)
        self.status_label.setText(f"Built {result.output_path} ({size_str}).")
        InfoBar.success(
            title="Pack Complete",
            content=f"Created {Path(result.output_path).name} ({size_str})",
            orient=Qt.Orientation.Horizontal,
            isClosable=True,
            duration=5000,
            position=InfoBarPosition.TOP_RIGHT,
            parent=self,
        )

    def _on_pack_failed(self, error_msg: str) -> None:
        self._pack_worker = None
        self._set_building_state(False)
        self.status_label.setText(f"Build failed: {error_msg}")
        InfoBar.error(
            title="Pack Failed",
            content=error_msg,
            orient=Qt.Orientation.Horizontal,
            isClosable=True,
            duration=6000,
            position=InfoBarPosition.TOP_RIGHT,
            parent=self,
        )

    def _on_pack_cancelled(self) -> None:
        self._pack_worker = None
        self._set_building_state(False)
        self.progress_bar.setValue(0)
        self.status_label.setText("Build cancelled.")
        InfoBar.warning(
            title="Pack Cancelled",
            content="The .ppack build was cancelled.",
            orient=Qt.Orientation.Horizontal,
            isClosable=True,
            duration=3500,
            position=InfoBarPosition.TOP_RIGHT,
            parent=self,
        )

    def cleanup(self) -> None:
        """Cancel any active pack or icon workers during shutdown."""
        self._stop_icon_worker()
        if self._pack_worker is not None and self._pack_worker.isRunning():
            self._pack_worker.cancel()
            self._pack_worker.wait(1500)
