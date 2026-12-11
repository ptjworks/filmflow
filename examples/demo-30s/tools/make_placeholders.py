"""Create the three demo keyframes using the colors in plan/02_bible/style.md."""

from pathlib import Path

from PIL import Image, ImageDraw, ImageOps

SIZE = (1920, 1080)
# Shadow, middle tone, highlight, and the position of the middle tone.
PALETTES = {
    "SH010": ("#22332B", "#4A5D6E", "#E6A756", 220),
    "SH020": ("#4A5D6E", "#E6A756", "#F4EBD9", 152),
    "SH030": ("#3E5B43", "#E6A756", "#F4EBD9", 95),
}


def light_map() -> Image.Image:
    width, height = 640, 360
    mask = Image.new("L", (width, height))
    mask.putdata([
        round(255 * (0.65 * x / (width - 1) + 0.35 * (1 - y / (height - 1))))
        for y in range(height)
        for x in range(width)
    ])
    return mask


def main() -> None:
    output = Path(__file__).resolve().parents[1] / "keyframes"
    output.mkdir(exist_ok=True)
    mask = light_map()
    for shot, (shadow, middle, highlight, midpoint) in PALETTES.items():
        frame = ImageOps.colorize(mask, shadow, highlight, middle, midpoint=midpoint)
        label = f"{shot}   /   placeholder keyframe"
        draw = ImageDraw.Draw(frame)
        left, bottom = 26, 334
        _, _, text_right, _ = draw.textbbox((left + 9, bottom - 19), label)
        draw.rounded_rectangle((left, bottom - 25, text_right + 9, bottom), radius=4, fill="#22332B")
        draw.text((left + 9, bottom - 19), label, fill="#F4EBD9")
        target = output / f"{shot}.png"
        try:
            with target.open("xb") as file:
                frame.resize(SIZE, Image.Resampling.BICUBIC).save(file, format="PNG")
        except FileExistsError:
            print(f"Kept existing keyframes/{target.name}")
        else:
            print(f"Wrote keyframes/{target.name}")


if __name__ == "__main__":
    main()
