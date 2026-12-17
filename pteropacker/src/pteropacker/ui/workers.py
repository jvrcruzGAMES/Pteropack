"""Background QThread workers for scanning, icon loading, packing, and inspecting."""

from __future__ import annotations

import threading
from pathlib import Path

from PyQt6.QtCore import QObject, QThread, pyqtSignal

from pteropacker.core.icons import load_icon_bytes
from pteropacker.core.inspector import inspect_ppack
from pteropacker.core.models import CurseForgeProfile, PackOptions, PackProgress
from pteropacker.core.packer import pack_profile
from pteropacker.core.scanner import scan_curseforge_directory


class ScanWorker(QThread):
    """Scan a CurseForge installation or Instances directory in the background."""

    scan_finished = pyqtSignal(str, list)
    scan_failed = pyqtSignal(str)

    def __init__(self, dir_path: str | Path, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.dir_path = Path(dir_path)

    def run(self) -> None:
        try:
            resolved_dir, profiles = scan_curseforge_directory(self.dir_path)
            if not self.isInterruptionRequested():
                self.scan_finished.emit(str(resolved_dir), profiles)
        except Exception as exc:
            if not self.isInterruptionRequested():
                self.scan_failed.emit(str(exc))


class IconBatchWorker(QThread):
    """Load profile icons asynchronously with cooperative cancellation."""

    icon_loaded = pyqtSignal(str, bytes)
    batch_finished = pyqtSignal()

    def __init__(
        self,
        profiles: list[CurseForgeProfile],
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self.profiles = list(profiles)
        self._cancel_event = threading.Event()

    def cancel(self) -> None:
        """Request early termination of icon loading."""
        self._cancel_event.set()
        self.requestInterruption()

    def run(self) -> None:
        try:
            for profile in self.profiles:
                if self._cancel_event.is_set() or self.isInterruptionRequested():
                    break
                try:
                    loaded = load_icon_bytes(profile.icon)
                except Exception:
                    loaded = None
                if self._cancel_event.is_set() or self.isInterruptionRequested():
                    break
                if loaded is not None:
                    data, _ext = loaded
                    if data:
                        self.icon_loaded.emit(profile.id, data)
        finally:
            self.batch_finished.emit()


class PackWorker(QThread):
    """Build a `.ppack` archive from a CurseForge profile in the background."""

    pack_progress = pyqtSignal(object)
    pack_finished = pyqtSignal(object)
    pack_failed = pyqtSignal(str)
    pack_cancelled = pyqtSignal()

    def __init__(
        self,
        profile: CurseForgeProfile,
        options: PackOptions,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self.profile = profile
        self.options = options
        self._cancel_event = threading.Event()

    def cancel(self) -> None:
        """Signal the packing job to cancel."""
        self._cancel_event.set()
        self.requestInterruption()

    def _on_progress(self, progress: PackProgress) -> None:
        if not self._cancel_event.is_set():
            self.pack_progress.emit(progress)

    def run(self) -> None:
        try:
            result = pack_profile(
                self.profile,
                options=self.options,
                progress_cb=self._on_progress,
                cancel_event=self._cancel_event,
            )
        except Exception as exc:
            if self._cancel_event.is_set() or self.isInterruptionRequested():
                self.pack_cancelled.emit()
            else:
                self.pack_failed.emit(str(exc))
            return

        if self._cancel_event.is_set() or self.isInterruptionRequested():
            self.pack_cancelled.emit()
        else:
            self.pack_finished.emit(result)


class InspectWorker(QThread):
    """Inspect and validate a `.ppack` archive in the background."""

    inspect_finished = pyqtSignal(object)
    inspect_failed = pyqtSignal(str)

    def __init__(self, ppack_path: str | Path, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.ppack_path = Path(ppack_path)

    def run(self) -> None:
        try:
            result = inspect_ppack(self.ppack_path)
            if not self.isInterruptionRequested():
                self.inspect_finished.emit(result)
        except Exception as exc:
            if not self.isInterruptionRequested():
                self.inspect_failed.emit(str(exc))
