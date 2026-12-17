"""Inspect interface for validating and viewing `.ppack` archives."""

from __future__ import annotations

import json
from pathlib import Path

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QDragEnterEvent, QDropEvent
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QListWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)
from qfluentwidgets import (
    BodyLabel,
    CaptionLabel,
    CardWidget,
    FluentIcon,
    IndeterminateProgressRing,
    InfoBar,
    InfoBarPosition,
    PrimaryPushButton,
    SmoothScrollArea,
    StrongBodyLabel,
    SubtitleLabel,
    TableWidget,
)

from pteropacker.core.models import InspectResult
from pteropacker.ui.theme import (
    bytes_to_rounded_pixmap,
    create_fallback_profile_pixmap,
    format_bytes,
)
from pteropacker.ui.workers import InspectWorker


class InspectInterface(QWidget):
    """Open, drag-and-drop, validate, and inspect `.ppack` archives."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("inspectInterface")
        self.setAcceptDrops(True)

        self._inspect_worker: InspectWorker | None = None
        self._init_ui()
        self._show_placeholder(True)

    def _init_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 20)
        root.setSpacing(14)

        # Header
        header_row = QHBoxLayout()
        title_col = QVBoxLayout()
        title_col.setSpacing(2)
        title_col.addWidget(SubtitleLabel("Inspect .ppack Archive", self))
        title_col.addWidget(
            CaptionLabel(
                "Drag and drop a .ppack file anywhere on this page or browse to validate its manifest and contents.",
                self,
            )
        )
        header_row.addLayout(title_col, 1)

        self.progress_ring = IndeterminateProgressRing(self)
        self.progress_ring.setFixedSize(22, 22)
        self.progress_ring.setStrokeWidth(3)
        self.progress_ring.hide()
        header_row.addWidget(self.progress_ring)

        self.open_btn = PrimaryPushButton(FluentIcon.FOLDER, "Open .ppack File...", self)
        self.open_btn.clicked.connect(self._on_open_clicked)
        header_row.addWidget(self.open_btn)
        root.addLayout(header_row)

        # Drop zone / placeholder card
        self.drop_card = CardWidget(self)
        drop_layout = QVBoxLayout(self.drop_card)
        drop_layout.setContentsMargins(28, 36, 28, 36)
        drop_layout.setSpacing(10)
        drop_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        drop_title = StrongBodyLabel("Drop a .ppack File Here", self.drop_card)
        drop_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        drop_layout.addWidget(drop_title)

        drop_hint = BodyLabel(
            "Validates manifest.json schema, checks embedded pack icon, and lists modpack/* contents.",
            self.drop_card,
        )
        drop_hint.setWordWrap(True)
        drop_hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        drop_layout.addWidget(drop_hint)

        drop_btn = PrimaryPushButton(FluentIcon.DOCUMENT, "Browse .ppack Archive...", self.drop_card)
        drop_btn.clicked.connect(self._on_open_clicked)
        drop_layout.addWidget(drop_btn, 0, Qt.AlignmentFlag.AlignCenter)

        root.addWidget(self.drop_card)

        # Results scroll area
        self.scroll_area = SmoothScrollArea(self)
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.enableTransparentBackground()

        content = QWidget(self.scroll_area)
        content.setStyleSheet("background: transparent;")
        self.content_layout = QVBoxLayout(content)
        self.content_layout.setContentsMargins(0, 0, 6, 0)
        self.content_layout.setSpacing(14)

        # Status & Icon summary card
        summary_card = CardWidget(content)
        summary_layout = QHBoxLayout(summary_card)
        summary_layout.setContentsMargins(18, 16, 18, 16)
        summary_layout.setSpacing(16)

        self.icon_label = QLabel(summary_card)
        self.icon_label.setFixedSize(64, 64)
        self.icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        summary_layout.addWidget(self.icon_label, 0, Qt.AlignmentFlag.AlignTop)

        summary_col = QVBoxLayout()
        summary_col.setSpacing(6)

        title_badge_row = QHBoxLayout()
        title_badge_row.setSpacing(10)
        self.pack_title_label = SubtitleLabel("", summary_card)
        title_badge_row.addWidget(self.pack_title_label)

        self.status_pill = QLabel("", summary_card)
        self.status_pill.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title_badge_row.addWidget(self.status_pill)
        title_badge_row.addStretch(1)
        summary_col.addLayout(title_badge_row)

        self.file_path_label = CaptionLabel("", summary_card)
        self.file_path_label.setWordWrap(True)
        summary_col.addWidget(self.file_path_label)

        self.counts_label = CaptionLabel("", summary_card)
        summary_col.addWidget(self.counts_label)

        summary_layout.addLayout(summary_col, 1)
        self.content_layout.addWidget(summary_card)

        # Validation diagnostics card (errors & warnings)
        self.diagnostics_card = CardWidget(content)
        diag_layout = QVBoxLayout(self.diagnostics_card)
        diag_layout.setContentsMargins(18, 14, 18, 14)
        diag_layout.setSpacing(8)
        diag_layout.addWidget(StrongBodyLabel("Validation Diagnostics", self.diagnostics_card))

        self.diagnostics_list = QListWidget(self.diagnostics_card)
        self.diagnostics_list.setMaximumHeight(140)
        self.diagnostics_list.setStyleSheet(
            "QListWidget { background: transparent; border: 1px solid rgba(128, 128, 128, 0.25); border-radius: 6px; padding: 4px; }"
        )
        diag_layout.addWidget(self.diagnostics_list)
        self.content_layout.addWidget(self.diagnostics_card)

        # Manifest metadata card
        self.manifest_card = CardWidget(content)
        manifest_layout = QVBoxLayout(self.manifest_card)
        manifest_layout.setContentsMargins(18, 16, 18, 16)
        manifest_layout.setSpacing(10)
        manifest_layout.addWidget(StrongBodyLabel("Manifest Metadata", self.manifest_card))

        self.manifest_form = QFormLayout()
        self.manifest_form.setLabelAlignment(
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        )
        self.manifest_form.setHorizontalSpacing(20)
        self.manifest_form.setVerticalSpacing(6)
        manifest_layout.addLayout(self.manifest_form)
        self.content_layout.addWidget(self.manifest_card)

        # Top-level modpack/* entries card
        entries_card = CardWidget(content)
        entries_layout = QVBoxLayout(entries_card)
        entries_layout.setContentsMargins(18, 16, 18, 16)
        entries_layout.setSpacing(10)
        entries_layout.addWidget(
            StrongBodyLabel("Archive Top-Level Contents (modpack/*)", entries_card)
        )

        self.entries_table = TableWidget(entries_card)
        self.entries_table.setColumnCount(2)
        self.entries_table.setHorizontalHeaderLabels(["#", "Top-Level Entry"])
        self.entries_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.entries_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.entries_table.verticalHeader().setVisible(False)
        self.entries_table.setMinimumHeight(200)
        self.entries_table.setBorderVisible(True)
        self.entries_table.setBorderRadius(8)

        hdr = self.entries_table.horizontalHeader()
        hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        entries_layout.addWidget(self.entries_table)
        self.content_layout.addWidget(entries_card)
        self.content_layout.addStretch(1)

        self.scroll_area.setWidget(content)
        root.addWidget(self.scroll_area, 1)

    def _show_placeholder(self, show: bool) -> None:
        self.drop_card.setVisible(show)
        self.scroll_area.setVisible(not show)

    def _on_open_clicked(self) -> None:
        selected, _ = QFileDialog.getOpenFileName(
            self,
            "Open .ppack Archive",
            "",
            "Pteropack Archive (*.ppack);;Zip Files (*.zip);;All Files (*)",
        )
        if selected:
            self.inspect_file(selected)

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        mime = event.mimeData()
        if mime and mime.hasUrls():
            for url in mime.urls():
                if url.isLocalFile() and url.toLocalFile().lower().endswith(".ppack"):
                    event.acceptProposedAction()
                    return
        event.ignore()

    def dropEvent(self, event: QDropEvent) -> None:
        mime = event.mimeData()
        if not mime or not mime.hasUrls():
            return
        for url in mime.urls():
            if url.isLocalFile():
                local_path = url.toLocalFile()
                if local_path.lower().endswith(".ppack"):
                    event.acceptProposedAction()
                    self.inspect_file(local_path)
                    return

    def inspect_file(self, ppack_path: str | Path) -> None:
        """Load and validate a `.ppack` archive asynchronously."""
        if self._inspect_worker is not None and self._inspect_worker.isRunning():
            self._inspect_worker.requestInterruption()
            try:
                self._inspect_worker.inspect_finished.disconnect()
                self._inspect_worker.inspect_failed.disconnect()
            except TypeError:
                pass

        self.progress_ring.show()
        self.open_btn.setEnabled(False)

        worker = InspectWorker(ppack_path, self)
        self._inspect_worker = worker
        worker.inspect_finished.connect(self._on_inspect_finished)
        worker.inspect_failed.connect(self._on_inspect_failed)
        worker.finished.connect(worker.deleteLater)
        worker.start()

    def _on_inspect_finished(self, result: InspectResult) -> None:
        self._inspect_worker = None
        self.progress_ring.hide()
        self.open_btn.setEnabled(True)
        self._show_placeholder(False)

        manifest = result.manifest or {}
        pack_info = manifest.get("pack") if isinstance(manifest.get("pack"), dict) else manifest
        runtime_info = (
            manifest.get("runtime") if isinstance(manifest.get("runtime"), dict) else {}
        )
        pack_name = (
            pack_info.get("name")
            or manifest.get("name")
            or Path(result.file_path).stem
        )
        loader_info = (
            runtime_info.get("modLoader")
            or manifest.get("modLoader")
            or manifest.get("mod_loader")
            or {}
        )
        loader_type = (
            loader_info.get("type", "vanilla")
            if isinstance(loader_info, dict)
            else str(loader_info or "vanilla")
        )

        # Icon
        pix = None
        if result.has_icon and result.icon_bytes:
            pix = bytes_to_rounded_pixmap(result.icon_bytes, size=64, radius=12)
        if pix is None:
            pix = create_fallback_profile_pixmap(str(pack_name), str(loader_type), size=64)
        self.icon_label.setPixmap(pix)

        self.pack_title_label.setText(str(pack_name))
        self.file_path_label.setText(result.file_path)
        icon_note = "Icon embedded" if result.has_icon else "No embedded icon"
        self.counts_label.setText(
            f"{result.entry_count} archive entries  •  "
            f"{len(result.top_level_entries)} top-level modpack entries  •  {icon_note}"
        )

        if result.valid:
            self.status_pill.setText("VALID .PPACK")
            self.status_pill.setStyleSheet(
                "background-color: #059669; color: #ffffff; font-size: 11px; "
                "font-weight: 700; border-radius: 6px; padding: 3px 10px;"
            )
            InfoBar.success(
                title="Archive Valid",
                content=f"{Path(result.file_path).name} passed manifest and structure validation.",
                orient=Qt.Orientation.Horizontal,
                isClosable=True,
                duration=3500,
                position=InfoBarPosition.TOP_RIGHT,
                parent=self,
            )
        else:
            self.status_pill.setText("INVALID .PPACK")
            self.status_pill.setStyleSheet(
                "background-color: #dc2626; color: #ffffff; font-size: 11px; "
                "font-weight: 700; border-radius: 6px; padding: 3px 10px;"
            )
            InfoBar.error(
                title="Validation Failed",
                content=f"{len(result.errors)} error(s) found in {Path(result.file_path).name}.",
                orient=Qt.Orientation.Horizontal,
                isClosable=True,
                duration=5000,
                position=InfoBarPosition.TOP_RIGHT,
                parent=self,
            )

        # Diagnostics
        self.diagnostics_list.clear()
        for err in result.errors:
            self.diagnostics_list.addItem(f"[ERROR] {err}")
        for warn in result.warnings:
            self.diagnostics_list.addItem(f"[WARNING] {warn}")
        self.diagnostics_card.setVisible(bool(result.errors or result.warnings))

        # Manifest metadata rows
        while self.manifest_form.rowCount() > 0:
            self.manifest_form.removeRow(0)

        if manifest:
            rows = self._extract_manifest_rows(manifest)
            for key, val in rows:
                val_label = BodyLabel(val, self.manifest_card)
                val_label.setWordWrap(True)
                val_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
                self.manifest_form.addRow(CaptionLabel(key, self.manifest_card), val_label)
            self.manifest_card.show()
        else:
            self.manifest_card.hide()

        # Top-level entries table
        self.entries_table.setRowCount(len(result.top_level_entries))
        for idx, entry in enumerate(result.top_level_entries):
            idx_item = QTableWidgetItem(str(idx + 1))
            idx_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            name_item = QTableWidgetItem(entry)
            self.entries_table.setItem(idx, 0, idx_item)
            self.entries_table.setItem(idx, 1, name_item)

    def _extract_manifest_rows(self, manifest: dict) -> list[tuple[str, str]]:
        """Extract readable key/value pairs from a `.ppack` manifest dict."""
        rows: list[tuple[str, str]] = []
        pack = manifest.get("pack") if isinstance(manifest.get("pack"), dict) else {}
        runtime = manifest.get("runtime") if isinstance(manifest.get("runtime"), dict) else {}
        mc = manifest.get("minecraft") if isinstance(manifest.get("minecraft"), dict) else {}
        loader = (
            runtime.get("modLoader")
            or manifest.get("modLoader")
            or manifest.get("mod_loader")
            or mc.get("modLoader")
            or {}
        )
        java = (
            runtime.get("java")
            if isinstance(runtime.get("java"), dict)
            else (manifest.get("java") if isinstance(manifest.get("java"), dict) else {})
        )
        memory = (
            runtime.get("memory")
            if isinstance(runtime.get("memory"), dict)
            else (
                manifest.get("resources")
                if isinstance(manifest.get("resources"), dict)
                else {}
            )
        )
        source = (
            pack.get("source")
            if isinstance(pack.get("source"), dict)
            else (manifest.get("source") if isinstance(manifest.get("source"), dict) else {})
        )
        contents = manifest.get("contents") if isinstance(manifest.get("contents"), dict) else {}

        def _add(label: str, value: object) -> None:
            if value is not None and str(value).strip() != "":
                rows.append((label, str(value)))

        _add("Format Version", manifest.get("formatVersion") or manifest.get("schemaVersion") or manifest.get("version"))
        _add("Pack Name", pack.get("name") or manifest.get("name"))
        _add("Pack Slug", pack.get("slug"))
        _add("Pack Version", pack.get("version") or manifest.get("packVersion"))
        _add("Author", pack.get("author") or manifest.get("author"))
        _add("Description", pack.get("description") or manifest.get("description"))
        _add("Minecraft Version", runtime.get("minecraftVersion") or mc.get("version") or manifest.get("minecraftVersion"))
        if isinstance(loader, dict):
            ltype = loader.get("type") or loader.get("id")
            lver = loader.get("version")
            _add("Mod Loader", f"{ltype} {lver}".strip() if ltype else None)
        _add("Java Major Version", java.get("recommendedMajorVersion") or java.get("majorVersion") or manifest.get("recommendedJavaMajorVersion"))
        _add("Recommended RAM", f"{memory.get('recommendedMb')} MB" if memory.get("recommendedMb") else None)
        if contents:
            if contents.get("modCount") is not None:
                _add("Mod Count", contents.get("modCount"))
            if contents.get("fileCount") is not None:
                _add("Content Files", contents.get("fileCount"))
            if contents.get("totalBytes") is not None:
                _add("Uncompressed Size", format_bytes(int(contents["totalBytes"])))
        if source:
            _add("Source Launcher", source.get("launcher"))
        _add("Created At", manifest.get("createdAt"))

        if not rows:
            for k, v in manifest.items():
                if isinstance(v, (dict, list)):
                    _add(str(k), json.dumps(v, ensure_ascii=False))
                else:
                    _add(str(k), v)
        return rows

    def _on_inspect_failed(self, error_msg: str) -> None:
        self._inspect_worker = None
        self.progress_ring.hide()
        self.open_btn.setEnabled(True)
        InfoBar.error(
            title="Inspect Error",
            content=error_msg,
            orient=Qt.Orientation.Horizontal,
            isClosable=True,
            duration=5000,
            position=InfoBarPosition.TOP_RIGHT,
            parent=self,
        )

    def cleanup(self) -> None:
        """Stop any running inspect worker cleanly."""
        if self._inspect_worker is not None and self._inspect_worker.isRunning():
            self._inspect_worker.requestInterruption()
            self._inspect_worker.wait(1000)
