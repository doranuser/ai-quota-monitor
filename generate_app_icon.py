"""
Generates high-resolution Swiss Precision Dark Titanium HUD icons (app.ico and icon.png).
Multi-AI quota design: four colored ring gauges + four quota bars (no text).
Packs multi-size PNG frames into a native multi-resolution Windows ICO (256, 128, 64, 48, 32, 16).
"""

import io
from pathlib import Path
import struct
import sys

from PySide6.QtCore import QBuffer, QIODevice, QRectF, Qt
from PySide6.QtGui import (
    QBrush,
    QColor,
    QImage,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
)
from PySide6.QtWidgets import QApplication

PROJECT_ROOT = Path(__file__).resolve().parent
ASSETS_DIR = PROJECT_ROOT / "src" / "assets"
ASSETS_DIR.mkdir(parents=True, exist_ok=True)


def draw_hud_icon(size: int) -> QImage:
    """Draw a vector-quality Swiss Precision HUD icon at specified dimension."""
    img = QImage(size, size, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(Qt.GlobalColor.transparent)

    painter = QPainter(img)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)

    s = float(size)
    pad = s * 0.04
    radius = s * 0.22

    # 1. Outer Titanium Dark Plate with subtle gradient
    bg_path = QPainterPath()
    bg_rect = QRectF(pad, pad, s - 2 * pad, s - 2 * pad)
    bg_path.addRoundedRect(bg_rect, radius, radius)

    grad = QLinearGradient(0, pad, 0, s - pad)
    grad.setColorAt(0.0, QColor(22, 25, 32))   # Dark Titanium Top
    grad.setColorAt(1.0, QColor(10, 11, 14))   # Obsidian Bottom
    painter.fillPath(bg_path, QBrush(grad))

    # Hairline rim stroke
    rim_pen = QPen(QColor(255, 255, 255, 40), max(1.0, s * 0.02))
    painter.setPen(rim_pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawPath(bg_path)

    # Multi-AI design (2026-12-06): the app monitors several AIs, so the icon no longer says
    # "AGY". Four ring gauges + four quota bars, one per monitored AI, in the same accent
    # colors as CLI_THEME_COLORS (src/monitor/multi_cli_parser.py). No text: stays legible
    # at 16 px and does not depend on fonts (offscreen rendering has none).
    ai_colors = [
        QColor("#00e599"),  # AGY (Electric Emerald)
        QColor("#e57b39"),  # Claude Code (Warm Terracotta)
        QColor("#58a6ff"),  # Copilot (Electric Blue)
        QColor("#a855f7"),  # Codex / combined (Vivid Violet; OpenAI green is too close to AGY)
    ]
    fills = [0.82, 0.58, 0.70, 0.40]  # illustrative remaining quota per gauge

    center_x = s / 2.0
    center_y = s / 2.0
    small = size <= 32

    # 2. Outer ring: four quadrant gauges (dim track + bright remaining arc)
    ring_radius = s * (0.34 if small else 0.355)
    ring_width = max(1.6, s * (0.075 if small else 0.055))
    ring_rect = QRectF(center_x - ring_radius, center_y - ring_radius, ring_radius * 2, ring_radius * 2)
    gap_deg = 14 if small else 12
    span_deg = 90 - gap_deg
    for i, (color, fill) in enumerate(zip(ai_colors, fills)):
        # Quadrants start at top (90°) and go clockwise: top-right, bottom-right, ...
        start = 90 - i * 90 - gap_deg / 2.0
        track = QColor(color)
        track.setAlpha(55)
        pen = QPen(track, ring_width)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(pen)
        painter.drawArc(ring_rect, int(start * 16), int(-span_deg * 16))
        if not small:
            pen = QPen(color, ring_width)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            painter.setPen(pen)
            painter.drawArc(ring_rect, int(start * 16), int(-span_deg * fill * 16))
        else:
            pen = QPen(color, ring_width)
            pen.setCapStyle(Qt.PenCapStyle.FlatCap)
            painter.setPen(pen)
            painter.drawArc(ring_rect, int(start * 16), int(-span_deg * 16))

    # 3. Center: four rounded quota bars (bar chart), one per AI.
    #    At 16 px the bars blur into a blob, so only the colored ring is drawn.
    painter.setPen(Qt.PenStyle.NoPen)
    if size <= 16:
        painter.end()
        return img
    bar_area_w = s * (0.34 if small else 0.36)
    bar_area_h = s * (0.30 if small else 0.32)
    n = len(ai_colors)
    gap = bar_area_w * (0.16 if small else 0.18)
    bar_w = (bar_area_w - gap * (n - 1)) / n
    base_y = center_y + bar_area_h / 2.0
    left = center_x - bar_area_w / 2.0
    heights = [0.62, 1.0, 0.78, 0.45]
    for i, (color, h) in enumerate(zip(ai_colors, heights)):
        x = left + i * (bar_w + gap)
        bh = bar_area_h * h
        r = min(bar_w / 2.0, s * 0.02)
        if not small:
            track = QColor(255, 255, 255, 22)
            painter.setBrush(QBrush(track))
            painter.drawRoundedRect(QRectF(x, base_y - bar_area_h, bar_w, bar_area_h), r, r)
        painter.setBrush(QBrush(color))
        painter.drawRoundedRect(QRectF(x, base_y - bh, bar_w, bh), r, r)

    painter.end()
    return img


def qimage_to_png_bytes(img: QImage) -> bytes:
    """Convert QImage to in-memory PNG bytes."""
    buf = QBuffer()
    buf.open(QIODevice.OpenModeFlag.WriteOnly)
    img.save(buf, "PNG")
    data = bytes(buf.data())
    buf.close()
    return data


def create_multi_res_ico(png_data_list: list, output_path: Path) -> None:
    """
    Pack multiple PNG byte streams into a standard Windows .ico file.
    Structure:
    - ICONDIR (6 bytes): 0 (uint16), 1 (uint16), count (uint16)
    - Array of ICONDIRENTRY (16 bytes each)
    - Raw image bytes
    """
    count = len(png_data_list)
    header = struct.pack("<HHH", 0, 1, count)

    entries = []
    offset = 6 + count * 16

    for sz, data in png_data_list:
        w = 0 if sz >= 256 else sz
        h = 0 if sz >= 256 else sz
        size_bytes = len(data)
        entry = struct.pack("<BBBBHHII", w, h, 0, 0, 1, 32, size_bytes, offset)
        entries.append(entry)
        offset += size_bytes

    with open(output_path, "wb") as f:
        f.write(header)
        for entry in entries:
            f.write(entry)
        for _, data in png_data_list:
            f.write(data)


def main():
    app = QApplication.instance() or QApplication(["--platform", "offscreen"])

    # 1. Generate 256x256 PNG
    img_256 = draw_hud_icon(256)
    png_path = ASSETS_DIR / "icon.png"
    img_256.save(str(png_path), "PNG")
    print(f"Generated PNG: {png_path}")

    # 2. Multi-size ICO: 256, 128, 64, 48, 32, 16
    sizes = [256, 128, 64, 48, 32, 16]
    png_list = []
    for sz in sizes:
        im = draw_hud_icon(sz)
        raw_png = qimage_to_png_bytes(im)
        png_list.append((sz, raw_png))

    ico_path = ASSETS_DIR / "app.ico"
    create_multi_res_ico(png_list, ico_path)
    print(f"Generated multi-resolution ICO (256/128/64/48/32/16): {ico_path}")


if __name__ == "__main__":
    main()
