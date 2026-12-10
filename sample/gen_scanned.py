"""生成一份"扫描版"课件：每一页是一张图片，没有文字层。

用来验证 OCR 这条路：真实课件里，老师发的 PDF 打印件、手机拍的板书、
扫描的讲义，都是这种——文字层是空的，只能认图。
"""

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from pptx import Presentation
from pptx.util import Inches

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "线代-第四章-矩阵的秩（扫描版）.pptx"
W, H = 1280, 720

FONT_R = r"C:\Windows\Fonts\msyh.ttc"
FONT_B = r"C:\Windows\Fonts\msyhbd.ttc"

PAGES = [
    ("第四章 矩阵的秩", []),
    ("4.1 定义", [
        "定义：矩阵 A 中非零子式的最高阶数称为 A 的秩，记作 r(A)",
        "规定：零矩阵的秩为 0",
        "注意：r(A) = 0 当且仅当 A = O",
    ]),
    ("4.2 性质", [
        "r(A) = r(Aᵀ)",
        "r(AB) ≤ min{ r(A), r(B) }",
        "若 A 可逆，则 r(AB) = r(B)",
        "注意：r(A+B) 与 r(A)、r(B) 没有固定关系",
    ]),
    ("4.3 求法", [
        "方法：用初等行变换把矩阵化为阶梯形",
        "结论：阶梯形中非零行的个数就是秩",
        "例：对 A 作行变换，得到 3 个非零行，则 r(A) = 3",
    ]),
    ("本章小结", [
        "秩 = 非零子式的最高阶数 = 阶梯形非零行数",
        "初等变换不改变秩",
        "下一章：线性方程组解的判定",
    ]),
]


def render(title: str, bullets: list[str]) -> Image.Image:
    img = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(img)
    f_title = ImageFont.truetype(FONT_B, 46)
    f_body = ImageFont.truetype(FONT_R, 32)
    f_sub = ImageFont.truetype(FONT_R, 26)

    d.text((70, 60), title, font=f_title, fill=(31, 56, 100))
    d.line([(70, 140), (W - 70, 140)], fill=(46, 109, 164), width=3)

    y = 200
    for b in bullets:
        d.text((80, y), "·", font=f_body, fill=(46, 109, 164))
        d.text((120, y), b, font=f_body, fill=(35, 35, 38))
        y += 78

    d.text((W - 120, H - 60), "扫描示例", font=f_sub, fill=(140, 140, 148))
    return img


def main() -> None:
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    blank = prs.slide_layouts[6]

    tmp = ROOT / "_page.png"
    for title, bullets in PAGES:
        img = render(title, bullets)
        img.save(tmp)
        slide = prs.slides.add_slide(blank)
        slide.shapes.add_picture(str(tmp), 0, 0,
                                 width=prs.slide_width, height=prs.slide_height)

    tmp.unlink(missing_ok=True)
    prs.save(OUT)
    print(f"saved: {OUT.name}  slides={len(prs.slides)}（每页只有一张图，没有文字层）")


if __name__ == "__main__":
    main()
