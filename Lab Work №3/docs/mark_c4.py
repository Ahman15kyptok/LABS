"""Наносит оранжевые рамки на C4 из папки «Lab Work №2/src»."""

import argparse
from pathlib import Path

from PIL import Image, ImageDraw


# Координаты рамок заданы на копиях шириной 1200 px и пересчитываются на оригинал.
HIGHLIGHTS = {
    "02-containers.png": [(64, 177, 361, 307), (475, 415, 780, 545)],
    "03-components-api.png": [
        (62, 146, 273, 245), (62, 345, 273, 444),
        (361, 345, 574, 444), (62, 548, 273, 647),
    ],
    "04-components-worker.png": [
        (256, 152, 488, 251), (678, 152, 910, 251),
        (256, 338, 488, 436), (678, 338, 910, 436),
        (256, 531, 488, 630), (678, 531, 910, 630),
    ],
}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("originals", type=Path)
    args = parser.parse_args()
    output = Path(__file__).parent
    for filename, rectangles in HIGHLIGHTS.items():
        with Image.open(args.originals / filename) as original:
            image = original.convert("RGB")
        draw = ImageDraw.Draw(image)
        scale = image.width / 1200
        for left, top, right, bottom in rectangles:
            # Внутренний контур оставляет исходные связи и подписи видимыми.
            inset = (left + 3, top + 3, right - 3, bottom - 3)
            box = tuple(round(value * scale) for value in inset)
            draw.rounded_rectangle(
                box, radius=round(8 * scale), outline="#C45513", width=round(3 * scale)
            )
        image.save(output / filename, optimize=True)


if __name__ == "__main__":
    main()
