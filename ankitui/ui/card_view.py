"""Card content with pictures, drawn with textual-image."""

from __future__ import annotations

import os
from math import ceil
from typing import Sequence
from urllib.parse import unquote

from rich.console import RenderableType
from rich.text import Text
from textual.containers import Center, Vertical
from textual.widget import Widget
from textual.widgets import Static

from .render import ImageRef, html_to_parts, html_to_text, image_placeholder

# setting value -> label, in the order shown in Settings
IMAGE_MODES = {
    "auto": "Auto (best the terminal supports)",
    "off": "Off",
    "unicode": "Unicode",
    "halfcell": "Halfcell",
    "sixel": "Sixel",
    "tgp": "TGP (Kitty)"
}
DEFAULT_IMAGE_MODE = "auto"
MAX_IMAGE_ROWS = 20


def load_image_support() -> bool:
    """Import textual-image. Call this before the app starts.

    textual-image asks the terminal for its cell size and graphics support when
    it is imported, which no longer works once Textual owns the terminal.
    """
    try:
        import textual_image.widget  # noqa: F401
    except Exception:
        return False
    return True


def image_widget_class(mode: str) -> type[Widget] | None:
    if mode == "off":
        return None
    try:
        import textual_image.widget as ti
    except Exception:
        return None
    return {
        "auto": ti.Image,
        "unicode": ti.UnicodeImage,
        "halfcell": ti.HalfcellImage,
        "sixel": ti.SixelImage,
        "tgp": ti.TGPImage
    }.get(mode, ti.Image)


def media_file(media_dir: str, src: str) -> str | None:
    """The media file an <img src> refers to, or None for remote or missing files."""
    if "://" in src or src.startswith("data:"):
        return None
    for name in (src, unquote(src)):
        # media folders are flat; basename also keeps "../" out
        path = os.path.join(media_dir, os.path.basename(name))
        if os.path.isfile(path):
            return path
    return None


def fit_cells(
    px_width: int, px_height: int, cell: tuple[int, int], max_cols: int, max_rows: int
) -> tuple[int, int]:
    """Size in cells for an image: its natural size, scaled down to fit, keeping the aspect ratio."""
    cell_w, cell_h = max(cell[0], 1), max(cell[1], 1)
    cols = px_width / cell_w
    rows = px_height / cell_h
    scale = min(1.0, max_cols / cols if cols else 1.0, max_rows / rows if rows else 1.0)
    return max(1, ceil(cols * scale - 0.01)), max(1, ceil(rows * scale - 0.01))


def card_parts(
    html: str, images: bool, justify: str = "center"
) -> list[Text | ImageRef]:
    return html_to_parts(html, justify) if images else [html_to_text(html, justify)]


class CardView(Vertical):
    """A vertical stack of text blocks and pictures."""

    DEFAULT_CSS = """
    CardView {
        height: auto;
    }
    CardView > .card-text {
        width: 100%;
        text-align: center;
    }
    CardView > Center {
        height: auto;
        margin: 1 0;
    }
    """

    def __init__(self, *, id: str | None = None, classes: str | None = None):
        super().__init__(id=id, classes=classes)
        self._images: list[tuple[Widget, int, int]] = []

    @property
    def image_mode(self) -> str:
        return self.app.settings.get("images", DEFAULT_IMAGE_MODE)

    @property
    def images_enabled(self) -> bool:
        return image_widget_class(self.image_mode) is not None

    def show_html(self, html: str, media_dir: str | None) -> None:
        self.show(card_parts(html, self.images_enabled), media_dir)

    def show(
        self, items: Sequence[RenderableType | ImageRef], media_dir: str | None
    ) -> None:
        widget_class = image_widget_class(self.image_mode)
        widgets: list[Widget] = []
        self._images = []
        for item in items:
            if not isinstance(item, ImageRef):
                widgets.append(Static(item, classes="card-text"))
                continue
            path = (
                media_file(media_dir, item.src) if media_dir and widget_class else None
            )
            image = self._image_widget(widget_class, path) if path else None
            widgets.append(
                Center(image)
                if image
                else Static(image_placeholder(item.src), classes="card-text")
            )
        with self.app.batch_update():
            self.remove_children()
            self.mount_all(widgets)
        self._resize_images()

    def _image_widget(self, widget_class, path: str) -> Widget | None:
        try:
            from PIL import Image as PILImage

            with PILImage.open(path) as img:
                px_width, px_height = img.size
            widget = widget_class(
                path,
                classes="card-image",
                on_error=lambda _err: Static(
                    image_placeholder(os.path.basename(path)), classes="card-text"
                )
            )
        except Exception:
            return None
        self._images.append((widget, px_width, px_height))
        return widget

    def on_resize(self) -> None:
        self._resize_images()

    def _resize_images(self) -> None:
        if not self._images:
            return
        from textual_image._terminal import get_cell_size

        cell = get_cell_size()
        max_cols = self.content_size.width or max(self.app.size.width - 8, 10)
        for widget, px_width, px_height in self._images:
            cols, rows = fit_cells(
                px_width, px_height, (cell.width, cell.height), max_cols, MAX_IMAGE_ROWS
            )
            widget.styles.width = cols
            widget.styles.height = rows
