"""Generate the small bundled UI icons used by the mini program."""
from pathlib import Path
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1] / "src" / "static" / "icons"
ROOT.mkdir(parents=True, exist_ok=True)
S = 4


def icon(name: str, active: bool) -> None:
    color = "#52765c" if active else "#8a9489"
    im = Image.new("RGBA", (96 * S, 96 * S), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)

    def line(points, width=6, joint="curve"):
        d.line([(round(x * S), round(y * S)) for x, y in points],
               fill=color, width=width * S, joint=joint)

    def arc(box, start, end, width=6):
        d.arc(tuple(round(v * S) for v in box), start, end,
              fill=color, width=width * S)

    if name == "home":
        line([(17, 46), (48, 19), (79, 46)])
        line([(25, 41), (25, 77), (71, 77), (71, 41)])
        line([(41, 77), (41, 57), (55, 57), (55, 77)])
    elif name == "catalog":
        for x in (19, 52):
            for y in (19, 52):
                d.rounded_rectangle((x*S, y*S, (x+25)*S, (y+25)*S),
                                    radius=6*S, outline=color, width=6*S)
    elif name == "cart":
        d.rounded_rectangle((22*S, 36*S, 74*S, 78*S), radius=7*S,
                            outline=color, width=6*S)
        arc((36, 18, 60, 51), 180, 360)
    elif name == "profile":
        d.ellipse((37*S, 18*S, 59*S, 40*S), outline=color, width=6*S)
        arc((20, 42, 76, 86), 180, 360)
        line([(20, 65), (20, 76), (76, 76), (76, 65)])
    elif name == "search":
        d.ellipse((19*S, 17*S, 62*S, 60*S), outline=color, width=6*S)
        line([(59, 58), (79, 79)])
    elif name == "arrow":
        line([(22, 70), (72, 20)])
        line([(43, 20), (72, 20), (72, 49)])
    im.resize((96, 96), Image.Resampling.LANCZOS).save(
        ROOT / f"{name}{'-active' if active else ''}.png"
    )


for name in ("home", "catalog", "cart", "profile", "search", "arrow"):
    icon(name, False)
    if name in ("home", "catalog", "cart", "profile"):
        icon(name, True)
