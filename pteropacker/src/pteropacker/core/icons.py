"""Icon loading and optional caching for CurseForge profiles."""

from __future__ import annotations

import hashlib
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from .models import ProfileIconInfo

SUPPORTED_ICON_EXTENSIONS: tuple[str, ...] = (".png", ".jpg", ".jpeg", ".webp")


def _detect_icon_extension(
    data: bytes,
    hint_ext: str | None = None,
    content_type: str | None = None,
) -> str | None:
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    if data.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return ".webp"

    if content_type:
        ct = content_type.split(";", 1)[0].strip().lower()
        if ct == "image/png":
            return ".png"
        if ct in ("image/jpeg", "image/jpg"):
            return ".jpg"
        if ct == "image/webp":
            return ".webp"

    if hint_ext:
        lower = hint_ext.lower()
        if not lower.startswith("."):
            lower = f".{lower}"
        if lower in SUPPORTED_ICON_EXTENSIONS:
            return lower

    return None


def _load_local_icon(local_path: str) -> tuple[bytes, str] | None:
    path = Path(local_path)
    if not path.is_file():
        return None
    try:
        data = path.read_bytes()
    except OSError:
        return None
    if not data:
        return None
    ext = _detect_icon_extension(data, hint_ext=path.suffix)
    if ext is None:
        return None
    return data, ext


def _load_remote_icon(
    remote_url: str,
    cache_dir: Path | None = None,
    timeout: float = 6.0,
) -> tuple[bytes, str] | None:
    parsed = urllib.parse.urlparse(remote_url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        return None

    url_hash = hashlib.sha256(remote_url.encode("utf-8")).hexdigest()
    if cache_dir is not None:
        for ext in SUPPORTED_ICON_EXTENSIONS:
            cached = cache_dir / f"{url_hash}{ext}"
            if cached.is_file():
                try:
                    data = cached.read_bytes()
                    if data:
                        return data, ext
                except OSError:
                    pass

    request = urllib.request.Request(
        remote_url,
        headers={"User-Agent": "Pteropacker/1.0.0"},
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            data = response.read()
            content_type = response.headers.get("Content-Type")
    except (urllib.error.URLError, TimeoutError, OSError, ValueError):
        return None

    if not data:
        return None

    url_suffix = Path(parsed.path).suffix
    ext = _detect_icon_extension(data, hint_ext=url_suffix, content_type=content_type)
    if ext is None:
        return None

    if cache_dir is not None:
        try:
            cache_dir.mkdir(parents=True, exist_ok=True)
            (cache_dir / f"{url_hash}{ext}").write_bytes(data)
        except OSError:
            pass

    return data, ext


def load_icon_bytes(
    icon_info: ProfileIconInfo,
    cache_dir: Path | None = None,
    timeout: float = 6.0,
) -> tuple[bytes, str] | None:
    """Load icon bytes and normalized extension from a ProfileIconInfo descriptor."""
    if icon_info.source in ("local-profile-image", "local-file") and icon_info.local_path:
        loaded = _load_local_icon(icon_info.local_path)
        if loaded is not None:
            return loaded

    if icon_info.remote_url and icon_info.source in (
        "remote-thumbnail",
        "local-profile-image",
        "local-file",
    ):
        return _load_remote_icon(icon_info.remote_url, cache_dir=cache_dir, timeout=timeout)

    return None
