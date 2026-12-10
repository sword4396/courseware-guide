"""生成两份示例课件（高数 + C 语言）。

用途：
1. 测试流水线，证明同一套代码能吃不同科目的课件
2. 作为 demo 素材，完全自制，没有版权问题

每行文字可以带样式：
    ""  普通
    "b" 加粗（模拟老师划重点）
    "w" 警示色
"""

from pathlib import Path

from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.oxml.ns import qn
from pptx.util import Inches, Pt

ROOT = Path(__file__).resolve().parent
NAVY = RGBColor(0x1F, 0x38, 0x64)
INK = RGBColor(0x2B, 0x2B, 0x2B)
WARN = RGBColor(0xA8, 0x3A, 0x22)
ACCENT = RGBColor(0x2E, 0x6D, 0xA4)
GREY = RGBColor(0x8A, 0x8A, 0x92)
FONT = "Microsoft YaHei"


MATH = [
    ("高等数学（上）· 第二章", "导数与微分", [
        ("2.1 导数的定义", [
            ("定义： f′(x₀) = lim(Δx→0) [f(x₀+Δx) − f(x₀)] / Δx", 0, "b"),
            ("等价形式： lim(x→x₀) [f(x) − f(x₀)] / (x − x₀)", 0, ""),
            ("左导数与右导数都存在且相等 ⇔ 在该点可导", 0, ""),
            ("可导必连续，连续不一定可导", 0, "b"),
            ("反例： y = |x| 在 x = 0 处连续但不可导", 1, "w"),
        ]),
        ("导数的几何意义", [
            ("f′(x₀) 是曲线在点 (x₀, f(x₀)) 处切线的斜率", 0, ""),
            ("切线方程： y − f(x₀) = f′(x₀)(x − x₀)", 0, ""),
            ("法线方程： y − f(x₀) = −1/f′(x₀) · (x − x₀)", 0, ""),
            ("导数为 0 时切线水平", 1, ""),
        ]),
        ("2.2 求导法则", [
            ("和差： (u ± v)′ = u′ ± v′", 0, ""),
            ("乘积： (uv)′ = u′v + uv′", 0, ""),
            ("商： (u/v)′ = (u′v − uv′) / v²", 0, ""),
            ("基本导数表： (sin x)′ = cos x，(cos x)′ = −sin x", 0, ""),
            ("基本导数表： (e^x)′ = e^x，(ln x)′ = 1/x", 0, ""),
        ]),
        ("复合函数求导：链式法则", [
            ("若 y = f(u)，u = g(x)，则 dy/dx = f′(u) · g′(x)", 0, "b"),
            ("例： y = sin(2x+1) → y′ = 2cos(2x+1)", 0, ""),
            ("要点：由外向内，逐层求导，内层导数不能漏乘", 1, ""),
            ("常见错误：只对外层求导，忘了乘内层导数", 1, "w"),
        ]),
        ("2.3 高阶导数", [
            ("二阶导数记作 f″(x) 或 d²y/dx²", 0, ""),
            ("(sin x) 的 n 阶导数 = sin(x + nπ/2)", 0, ""),
            ("莱布尼茨公式： (uv) 的 n 阶导 = Σ C(n,k) u 的 (n−k) 阶导 · v 的 k 阶导", 0, ""),
            ("高阶导数用于判断凹凸性与极值", 1, ""),
        ]),
        ("2.4 隐函数与参数方程求导", [
            ("隐函数：两边对 x 求导，把 y 看作 x 的函数", 0, "b"),
            ("例： x² + y² = 1 → 2x + 2y·y′ = 0 → y′ = −x/y", 0, ""),
            ("参数方程： dy/dx = (dy/dt) / (dx/dt)", 0, ""),
            ("求导结果里同时含 x 和 y，属正常现象", 1, ""),
        ]),
        ("2.5 微分及其应用", [
            ("微分定义： dy = f′(x) dx", 0, "b"),
            ("一元函数可微 ⇔ 可导", 0, ""),
            ("近似计算： f(x₀+Δx) ≈ f(x₀) + f′(x₀)·Δx", 0, ""),
            ("微分是函数增量的线性主部", 1, ""),
        ]),
        ("例题", [
            ("例 1： 求 y = x³ + 2x 的导数　→　y′ = 3x² + 2", 0, ""),
            ("例 2： 求 y = ln(sin x) 的导数　→　y′ = cot x", 0, ""),
            ("例 3： 求 y = x² e^x 的导数　→　y′ = e^x(x² + 2x)", 0, ""),
        ]),
        ("易错点", [
            ("把 (uv)′ 写成 u′v′ —— 错，必须用乘积法则", 0, "w"),
            ("链式法则漏乘内层导数 —— 最常见的失分点", 0, "w"),
            ("分段函数在分界点必须用定义求导", 0, ""),
            ("y = |x| 在 0 处连续但不可导，别想当然", 0, ""),
        ]),
        ("本章小结", [
            ("导数 = 瞬时变化率 = 切线斜率", 0, "b"),
            ("求导三板斧：四则运算、复合（链式）、隐函数", 0, "b"),
            ("微分的本质是增量的线性主部", 0, ""),
            ("下一章：微分中值定理与导数应用", 1, ""),
        ]),
    ]),
]

C_LANG = [
    ("C 语言程序设计 · 第八章", "指针与数组", [
        ("8.1 指针是什么", [
            ("变量在内存里有地址，指针就是存地址的变量", 0, ""),
            ("定义： int *p;  p 里存的是一个 int 的地址", 0, "b"),
            ("& 取地址，* 解引用（按地址取值）", 0, ""),
            ("例： int a = 10; int *p = &a; printf(\"%d\", *p); → 10", 0, ""),
            ("指针不是整数，别拿 %d 打印它", 1, "w"),
        ]),
        ("指针的大小与类型", [
            ("64 位系统上 sizeof(int *) = 8", 0, ""),
            ("指针的类型决定解引用时读几个字节", 0, "b"),
            ("int * 和 char * 存的都是地址，但 * 的行为不同", 0, ""),
            ("注意： 强制转换指针类型后解引用，很容易读出半截数据", 1, "w"),
        ]),
        ("8.2 指针与数组", [
            ("数组名在大多数场合退化为首元素地址", 0, "b"),
            ("a[i] 等价于 *(a + i)", 0, "b"),
            ("例： int a[5]; int *p = a; p[2] == a[2]", 0, ""),
            ("sizeof(a) 是数组总字节数，sizeof(p) 是指针大小", 1, ""),
        ]),
        ("指针运算", [
            ("p + 1 不是地址加 1，是加 sizeof(*p)", 0, "b"),
            ("同一数组内，两个指针相减得到元素个数", 0, ""),
            ("越界的指针运算属于未定义行为", 1, "w"),
            ("例： int a[5]; int *p = a + 2; *(p - 1) 就是 a[1]", 0, ""),
        ]),
        ("8.3 字符串与指针", [
            ("char s[] = \"hi\" 是数组，内容可以改", 0, ""),
            ("char *s = \"hi\" 指向常量区，改了就崩", 0, "w"),
            ("这是新手最常见的段错误来源之一", 1, "w"),
            ("strlen 要用指针走一遍，别用 sizeof", 1, ""),
        ]),
        ("8.4 函数与指针", [
            ("想改调用者的变量，必须传地址", 0, "b"),
            ("void swap(int *a, int *b) { int t = *a; *a = *b; *b = t; }", 0, ""),
            ("例： swap(&x, &y);", 0, ""),
            ("传值只是拷贝，改不动外面", 1, ""),
        ]),
        ("常见错误", [
            ("野指针： int *p; *p = 1; → 段错误", 0, "w"),
            ("scanf 少写 &： scanf(\"%d\", x) 会崩", 0, "w"),
            ("返回局部变量的地址，函数一结束就是垃圾", 0, "w"),
            ("数组越界不报错，但会悄悄改坏别的变量", 0, ""),
        ]),
        ("本章小结", [
            ("指针 = 地址 + 类型", 0, "b"),
            ("a[i] ≡ *(a + i)", 0, "b"),
            ("函数想改外部变量就传地址", 0, ""),
            ("下一章：结构体与链表", 1, ""),
        ]),
        ("练习题", [
            ("int a[5]; int *p = a + 2; 则 *(p - 1) 是哪个元素？", 0, ""),
            ("用指针实现 strlen，不许用下标", 0, ""),
            ("写一个 swap，交换两个字符串指针", 0, ""),
        ]),
    ]),
]


def _style(run, size, bold=False, color=INK):
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.color.rgb = color
    run.font.name = FONT
    rpr = run._r.get_or_add_rPr()
    ea = rpr.find(qn("a:ea"))
    if ea is None:
        ea = rpr.makeelement(qn("a:ea"), {})
        rpr.append(ea)
    ea.set("typeface", FONT)


def _box(slide, left, top, w, h):
    return slide.shapes.add_textbox(Inches(left), Inches(top), Inches(w), Inches(h))


def build(course: str, covered: str, slides, out: Path) -> None:
    from pptx import Presentation

    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    blank = prs.slide_layouts[6]

    # 封面
    s = prs.slides.add_slide(blank)
    t = _box(s, 0.9, 2.0, 11.5, 1.2).text_frame
    _style(t.paragraphs[0].add_run(), 34, True, NAVY)
    t.paragraphs[0].runs[0].text = course
    st = _box(s, 0.95, 3.3, 11.5, 1.0).text_frame
    r = st.paragraphs[0].add_run()
    r.text = covered
    _style(r, 26, False, INK)
    sub = _box(s, 0.95, 4.4, 11.5, 0.6).text_frame
    r2 = sub.paragraphs[0].add_run()
    r2.text = "示例课件 · 由 script 生成 · 无版权问题"
    _style(r2, 13, False, GREY)
    bar = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0.95), Inches(3.15),
                             Inches(6.0), Inches(0.045))
    bar.fill.solid()
    bar.fill.fore_color.rgb = ACCENT
    bar.line.fill.background()
    bar.shadow.inherit = False

    for idx, (title, items) in enumerate(slides, 2):
        s = prs.slides.add_slide(blank)
        tt = _box(s, 0.9, 0.55, 11.5, 1.0).text_frame
        r = tt.paragraphs[0].add_run()
        r.text = title
        _style(r, 30, True, NAVY)
        bar = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0.95), Inches(1.62),
                                 Inches(11.4), Inches(0.045))
        bar.fill.solid()
        bar.fill.fore_color.rgb = ACCENT
        bar.line.fill.background()
        bar.shadow.inherit = False

        body = _box(s, 0.9, 2.0, 11.5, 4.6).text_frame
        body.word_wrap = True
        for i, (text, level, style) in enumerate(items):
            p = body.paragraphs[0] if i == 0 else body.add_paragraph()
            p.space_before = Pt(0 if i == 0 else 14)
            p.line_spacing = 1.35
            prefix = "    " * level + ("· " if level == 0 else "– ")
            r = p.add_run()
            r.text = prefix + text
            if style == "b":
                _style(r, 20, True, NAVY)
            elif style == "w":
                _style(r, 20, False, WARN)
            else:
                _style(r, 20, False, INK)

        pg = _box(s, 0.95, 6.95, 6.0, 0.4).text_frame
        rn = pg.paragraphs[0].add_run()
        rn.text = f"{idx:02d}"
        _style(rn, 11, False, GREY)

    prs.save(out)
    print(f"saved: {out.name}  slides={len(prs.slides)}")


def main() -> None:
    for course, covered, slides in MATH:
        build(course, covered, slides, ROOT / "高数-第二章-导数与微分.pptx")
    for course, covered, slides in C_LANG:
        build(course, covered, slides, ROOT / "C语言-第八章-指针与数组.pptx")


if __name__ == "__main__":
    main()
