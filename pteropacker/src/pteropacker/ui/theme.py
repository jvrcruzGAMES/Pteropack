"""Theme helpers, loader badge colors, and procedural icons for Pteropacker."""

from __future__ import annotations

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import (
    QColor,
    QFont,
    QIcon,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QPolygonF,
)
from qfluentwidgets import Theme, setTheme, setThemeColor

ACCENT_HEX = "#10b981"

LOADER_COLORS: dict[str, str] = {
    "neoforge": "#d97706",
    "forge": "#2563eb",
    "fabric": "#059669",
    "quilt": "#9333ea",
    "vanilla": "#64748b",
}

_THEME_MAP: dict[str, Theme] = {
    "dark": Theme.DARK,
    "light": Theme.LIGHT,
    "auto": Theme.AUTO,
    "system": Theme.AUTO,
}


def apply_app_theme(theme_name: str) -> None:
    """Apply the requested Fluent theme and emerald accent color."""
    normalized = (theme_name or "dark").strip().lower()
    theme = _THEME_MAP.get(normalized, Theme.DARK)
    setTheme(theme)
    setThemeColor(ACCENT_HEX)


def format_bytes(num_bytes: int) -> str:
    """Format a byte count into a human-readable string."""
    if num_bytes <= 0:
        return "0 B"
    units = ("B", "KB", "MB", "GB", "TB")
    value = float(num_bytes)
    unit_idx = 0
    while value >= 1024.0 and unit_idx < len(units) - 1:
        value /= 1024.0
        unit_idx += 1
    if unit_idx == 0:
        return f"{int(value)} B"
    return f"{value:.1f} {units[unit_idx]}"


def get_loader_color(loader_type: str) -> str:
    """Return the badge hex color for a given mod loader identifier."""
    return LOADER_COLORS.get((loader_type or "vanilla").strip().lower(), LOADER_COLORS["vanilla"])


def _paint_app_icon_pixmap(size: int) -> QPixmap:
    """Paint a crisp emerald-and-slate isometric cube/package icon at `size` px."""
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)

    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

    s = float(size)
    margin = s * 0.06
    bg_rect = QRectF(margin, margin, s - 2 * margin, s - 2 * margin)
    radius = s * 0.22

    bg_grad = QLinearGradient(bg_rect.topLeft(), bg_rect.bottomRight())
    bg_grad.setColorAt(0.0, QColor("#1e293b"))
    bg_grad.setColorAt(1.0, QColor("#0f172a"))

    painter.setPen(QPen(QColor("#334155"), max(1.0, s * 0.03)))
    painter.setBrush(bg_grad)
    painter.drawRoundedRect(bg_rect, radius, radius)

    # Isometric cube centered inside the badge
    cx = s * 0.5
    cy = s * 0.52
    rx = s * 0.27
    ry = s * 0.145
    h = s * 0.25

    top_pt = QPointF(cx, cy - ry * 2.0)
    right_top = QPointF(cx + rx, cy - ry)
    center_pt = QPointF(cx, cy)
    left_top = QPointF(cx - rx, cy - ry)
    left_bot = QPointF(cx - rx, cy - ry + h)
    bottom_pt = QPointF(cx, cy + h)
    right_bot = QPointF(cx + rx, cy - ry + h)

    outline = QPen(QColor("#064e3b"), max(1.0, s * 0.025))
    outline.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    painter.setPen(outline)

    # Top face (bright emerald)
    painter.setBrush(QColor("#34d399"))
    painter.drawPolygon(QPolygonF([top_pt, right_top, center_pt, left_top]))

    # Left face (core emerald)
    painter.setBrush(QColor("#10b981"))
    painter.drawPolygon(QPolygonF([left_top, center_pt, bottom_pt, left_bot]))

    # Right face (deep emerald)
    painter.setBrush(QColor("#059669"))
    painter.drawPolygon(QPolygonF([center_pt, right_top, right_bot, bottom_pt]))

    # Subtle package tape / seam highlight on top face
    seam_pen = QPen(QColor("#ecfdf5"), max(1.0, s * 0.03))
    seam_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    painter.setPen(seam_pen)
    tape_start = QPointF((top_pt.x() + left_top.x()) * 0.5, (top_pt.y() + left_top.y()) * 0.5)
    tape_end = QPointF((right_top.x() + center_pt.x()) * 0.5, (right_top.y() + center_pt.y()) * 0.5)
    painter.drawLine(tape_start, tape_end)

    painter.end()
    return pixmap


def create_app_icon() -> QIcon:
    """Create the multi-resolution Pteropacker application icon."""
    icon = QIcon()
    for size in (16, 24, 32, 48, 64, 128, 256):
        icon.addPixmap(_paint_app_icon_pixmap(size))
    return icon


def _extract_initials(name: str) -> str:
    """Extract up to two uppercase initials from a modpack name."""
    words = [part for part in (name or "").replace("-", " ").replace("_", " ").split() if part]
    if len(words) >= 2:
        return (words[0][0] + words[1][0]).upper()
    if len(words) == 1:
        cleaned = "".join(ch for ch in words[0] if ch.isalnum())
        if len(cleaned) >= 2:
            return cleaned[:2].upper()
        if cleaned:
            return cleaned[0].upper()
    return "MP"


def create_fallback_profile_pixmap(name: str, loader_type: str, size: int = 56) -> QPixmap:
    """Create a rounded square fallback icon tinted by mod loader with 2-letter initials."""
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)

    base_color = QColor(get_loader_color(loader_type))
    darker_color = base_color.darker(155)
    radius = max(6.0, size * 0.18)

    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

    rect = QRectF(0.5, 0.5, size - 1.0, size - 1.0)
    grad = QLinearGradient(rect.topLeft(), rect.bottomRight())
    grad.setColorAt(0.0, base_color)
    grad.setColorAt(1.0, darker_color)

    painter.setPen(QPen(base_color.lighter(130), 1.0))
    painter.setBrush(grad)
    painter.drawRoundedRect(rect, radius, radius)

    font = QFont()
    font.setBold(True)
    font.setPixelSize(max(12, int(size * 0.36)))
    painter.setFont(font)
    painter.setPen(QColor("#ffffff"))
    painter.drawText(QRectF(0, 0, size, size), Qt.AlignmentFlag.AlignCenter, _extract_initials(name))

    painter.end()
    return pixmap


def bytes_to_rounded_pixmap(data: bytes, size: int = 56, radius: int = 10) -> QPixmap | None:
    """Decode raw image bytes into a square, smoothly rounded QPixmap."""
    if not data:
        return None
    raw = QPixmap()
    if not raw.loadFromData(data) or raw.isNull():
        return None

    scaled = raw.scaled(
        size,
        size,
        Qt.AspectRatioMode.KeepAspectRatioByExpanding,
        Qt.TransformationMode.SmoothTransformation,
    )
    if scaled.width() != size or scaled.height() != size:
        crop_x = max(0, (scaled.width() - size) // 2)
        crop_y = max(0, (scaled.height() - size) // 2)
        scaled = scaled.copy(crop_x, crop_y, size, size)

    output = QPixmap(size, size)
    output.fill(Qt.GlobalColor.transparent)

    painter = QPainter(output)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

    clip = QPainterPath()
    clip.addRoundedRect(QRectF(0, 0, size, size), float(radius), float(radius))
    painter.setClipPath(clip)
    painter.drawPixmap(0, 0, scaled)
    painter.end()
    return output
