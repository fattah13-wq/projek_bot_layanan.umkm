"""Helpers to find the Bizzaro brand and product images used by the Telegram bot."""
from __future__ import annotations

import re
from pathlib import Path

ASSET_DIR = Path(__file__).resolve().parent / "assets" / "foto"


def _normalize(value: object) -> str:
    text = str(value or "").casefold().replace("_", " ")
    text = re.sub(r"[^a-z0-9\s]", " ", text)
    return " ".join(text.split())


def brand_logo_path() -> Path | None:
    """Return Bizzaro's brand logo, or None if it has not been installed."""
    path = ASSET_DIR / "brand" / "image-brand.png"
    return path if path.is_file() else None


def product_photo_path(category: object, color: object = None) -> Path | None:
    """Return the best supplied photo for a category/color without guessing stocks.

    The supplied archive has color-specific adult images for raincoats and rainsuits.
    The child categories use the supplied child-model reference photo because the
    archive does not include separate child product cutouts for each color.
    """
    category_key = _normalize(category)
    color_key = _normalize(color)
    color_files = {
        "hitam": "hitam",
        "krem": "krem",
        "sage": "sage",
        "dusty pink": "dusty",
        "dusty": "dusty",
        "lilac": "lilac",
        "army": "army",
        "blue sky": "skyblue",
        "sky blue": "skyblue",
        "skyblue": "skyblue",
        "burgundy": "burgundy",
        "navy": "navy",
    }

    # The source image archive provides generic child-model photos, not each
    # child size/color cutout. Don't pretend an adult cutout is a child product.
    if category_key in {"setelan anak", "ponco celana anak"}:
        # Use the generic child model only as a category preview. The photo pack
        # has no matching cutout for every child color, so do not show it as if it
        # were the exact selected color.
        if color_key:
            return None
        child_image = ASSET_DIR / "model" / "model-child.png"
        return child_image if child_image.is_file() else None

    if category_key == "ponco":
        prefix = "raincoat"
    elif category_key == "setelan dewasa":
        # On category selection (before a color is chosen), show the supplied adult model.
        if not color_key:
            adult_model = ASSET_DIR / "model" / "model-adult.png"
            if adult_model.is_file():
                return adult_model
        prefix = "rainsuit"
    else:
        return None

    # Use Sage as the generic Ponco sample because that color exists in current
    # inventory; exact searches always map to their requested color below.
    color_file = color_files.get(color_key, "sage")
    selected = ASSET_DIR / "products" / f"{prefix}-{color_file}.png"
    if selected.is_file():
        return selected

    # Fallback for incomplete asset installs: first matching product picture.
    fallback = ASSET_DIR / "products" / f"{prefix}-navy.png"
    return fallback if fallback.is_file() else None
