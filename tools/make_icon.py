"""生成应用图标：深蓝底 + 芯片轮廓 + 烧录箭头，输出多尺寸 ico。"""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw

OUT = Path(__file__).resolve().parent.parent / "assets"
OUT.mkdir(exist_ok=True)

S = 1024
TOP = (59, 130, 246)
BOTTOM = (29, 64, 175)


def rounded_gradient() -> Image.Image:
    base = Image.new("RGB", (S, S), BOTTOM)
    draw = ImageDraw.Draw(base)
    for y in range(S):
        t = y / (S - 1)
        color = tuple(int(TOP[i] + (BOTTOM[i] - TOP[i]) * t) for i in range(3))
        draw.line([(0, y), (S, y)], fill=color)
    mask = Image.new("L", (S, S), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, S - 1, S - 1], radius=int(S * 0.22), fill=255)
    out = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    out.paste(base, (0, 0), mask)
    return out


def main() -> None:
    img = rounded_gradient()
    d = ImageDraw.Draw(img)

    white = (255, 255, 255, 255)
    cx, cy = S // 2, S // 2
    body = int(S * 0.40)
    r = int(S * 0.06)
    x0, y0 = cx - body // 2, cy - body // 2
    x1, y1 = cx + body // 2, cy + body // 2

    # 芯片引脚
    pin_w = int(S * 0.035)
    pin_l = int(S * 0.075)
    gap = int(body * 0.30)
    for offset in (-gap // 2 - pin_w // 2, gap // 2 - pin_w // 2 + pin_w):
        pass
    for k in (-1, 1):
        px = cx + k * (body // 2 + pin_l // 2)
        for dy in (-body // 4, body // 4):
            d.rounded_rectangle([px - pin_l // 2, cy + dy - pin_w // 2,
                                 px + pin_l // 2, cy + dy + pin_w // 2],
                                radius=pin_w // 3, fill=white)
        py = cy + k * (body // 2 + pin_l // 2)
        for dx in (-body // 4, body // 4):
            d.rounded_rectangle([cx + dx - pin_w // 2, py - pin_l // 2,
                                 cx + dx + pin_w // 2, py + pin_l // 2],
                                radius=pin_w // 3, fill=white)

    # 芯片本体（描边式）
    d.rounded_rectangle([x0, y0, x1, y1], radius=r, outline=white, width=int(S * 0.045))

    # 内部：下箭头（烧录）
    ax = cx
    top_y = cy - int(S * 0.10)
    bot_y = cy + int(S * 0.07)
    d.line([(ax, top_y), (ax, bot_y)], fill=white, width=int(S * 0.038))
    head = int(S * 0.075)
    d.polygon([(ax - head // 2, bot_y), (ax + head // 2, bot_y),
               (ax, bot_y + head)], fill=white)

    sizes = [(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (16, 16)]
    ico = OUT / "app.ico"
    img.save(ico, format="ICO", sizes=sizes)
    img.resize((256, 256), Image.LANCZOS).save(OUT / "app.png")
    print("icon ->", ico)


if __name__ == "__main__":
    main()
