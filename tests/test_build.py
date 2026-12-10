"""回归测试：把踩过的坑钉死。

    python -m unittest discover tests -v

不用任何第三方测试框架，`unittest` 就够。
每条用例都对应一次真实的翻车，不是凑数的。
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "vendor"))

import build  # noqa: E402
import config  # noqa: E402

SAMPLES = ROOT / "sample"


def page(n: int, title: str, *paras: str) -> dict:
    return {"page": n, "title": title,
            "paras": [{"text": t, "bold": False, "size": None,
                       "colored": False, "warn": False} for t in paras]}


class SampleDecks(unittest.TestCase):
    """三份样例必须都能跑出东西——这是最低底线。"""

    def test_every_sample_yields_sections_and_points(self):
        files = sorted(SAMPLES.glob("*.pptx"))
        self.assertGreaterEqual(len(files), 3, "sample/ 里的样例少了")
        for f in files:
            with self.subTest(deck=f.name):
                data = build.analyze_pages(build.clean_pages(build.load(f)), f.name)
                self.assertGreater(data["stats"]["pages"], 0)
                self.assertGreater(data["stats"]["sections"], 0)
                self.assertGreater(data["stats"]["kp"], 0)


class ConfigKnob(unittest.TestCase):
    """config.py 改一个数，输出就得跟着变。

    坑：写成 `def key_points(threshold=config.X)` 的话，默认值在导入时就冻住了，
    改 config 完全没用。这条用例专门防这个。

    这里故意不依赖 jieba / pypdf——换台没装这些东西的机器，用例也得能跑。
    """

    FLAGS = {"bold": False, "warn": False, "size": False, "bold_ratio": 0}

    def fake_deck(self) -> list[dict]:
        return [page(1, "封面"),
                page(2, "第一节 概念",
                     "导数是函数在某一点的变化率，记作 f'(x)。",
                     "左导数和右导数都存在而且相等，函数在该点才可导。",
                     "求导运算满足线性性质，这是最基本的运算法则。")]

    def count(self, threshold: int) -> int:
        old = config.KEYPOINT_THRESHOLD
        config.KEYPOINT_THRESHOLD = threshold
        try:
            # 注意：这里不传 threshold，走的就是 config 里的值
            return len(build.key_points(self.fake_deck(), None, self.FLAGS, core=set()))
        finally:
            config.KEYPOINT_THRESHOLD = old

    def test_threshold_actually_changes_result(self):
        loose = self.count(1)
        strict = self.count(20)     # 高到没有句子能过线
        self.assertGreater(loose, strict,
                           f"阈值改了但结果没变（{loose} vs {strict}），参数可能被冻住了")
        self.assertGreater(loose, 0, "阈值 1 时一条都没出来，说明打分或筛选本身有问题")


class HeadingParsing(unittest.TestCase):
    """标题解析踩过的坑。"""

    def split(self, *pages: dict) -> list[dict]:
        return build.split_sections(list(pages))

    def test_fullwidth_paren_after_number(self):
        # "3）战争形态…" 曾被切成 编号 3 + 标题 "）战争形态…"
        secs = self.split(page(1, "封面"), page(2, "1）第一讲"),
                          page(3, "2）第二讲"), page(4, "3）战争形态和样式的影响"))
        last = secs[-1]
        self.assertEqual(last["num"], "3")
        self.assertFalse(last["title"].startswith("）"), last["title"])

    def test_percentage_is_not_a_section(self):
        # "45 ~ 50 %" 曾被当成"第 45 节"
        secs = self.split(page(1, "封面"), page(2, "一、概述"),
                          page(3, "45~50%"), page(4, "一般的情况"))
        self.assertFalse(any(s["num"] == "45" for s in secs),
                         [s["num"] for s in secs])

    def test_year_is_not_a_section(self):
        secs = self.split(page(1, "封面"), page(2, "一、背景"),
                          page(3, "1944年9月6日 松山战役"),
                          page(4, "1944年9月7日"))
        self.assertFalse(any(s["num"].startswith("1944") for s in secs))


class LatinLetters(unittest.TestCase):
    """曾经的"清洗规则"把 第i行第j列 改成了 第行第列。"""

    def test_ij_survive_cleaning(self):
        pages = [page(1, "封面"), page(2, "矩阵", "第i行第j列的元素记作 a_ij"),
                 page(3, "例子", "第i行第j列")]
        cleaned = build.clean_pages(pages)
        texts = " ".join(p["text"] for pg in cleaned for p in pg["paras"])
        self.assertIn("第i行", texts)

    def test_letters_in_normal_text_untouched(self):
        pages = [page(1, "封面"), page(2, "C 语言", "int *p 是一个指针变量")]
        cleaned = build.clean_pages(pages)
        texts = " ".join(p["text"] for pg in cleaned for p in pg["paras"])
        self.assertIn("int", texts)


class TocPages(unittest.TestCase):
    """目录页上的条目不是内容。"""

    def test_toc_page_produces_no_key_points(self):
        toc = page(2, "内容提要",
                   "7.1 指针的概念与定义",
                   "7.2 指针与数组的关系",
                   "7.3 指针数组与数组指针")
        rest = [page(3, "7.1 指针概述", "指针是变量的地址"),
                page(4, "7.2 指针与数组", "数组名是一个常量指针")]
        kps = build.key_points([page(1, "封面")] + [toc] + rest,
                               None, {"bold": False, "warn": False,
                                      "size": False, "bold_ratio": 0},
                               core=set())
        self.assertFalse([k for k in kps if k["page"] == 2],
                         "目录页的条目被当成要点了")


class Fragments(unittest.TestCase):
    """半句不该当要点。"""

    def test_dangling_tail_rejected(self):
        self.assertFalse(build.readable("说明: 计算中注意利用"))
        self.assertFalse(build.readable("由夹逼准则得:"))
        self.assertTrue(build.readable("夹逼准则要求两端的极限相等且容易求得。"))

    def test_heading_line_rejected(self):
        self.assertTrue(build.is_heading_line("一、罗尔定理"))
        self.assertTrue(build.is_heading_line("定理2"))
        self.assertFalse(build.is_heading_line("定理 2 说明连续函数必有最大值。"))


class FormatGuards(unittest.TestCase):
    """不认识的格式要给出人话，而不是崩在半路。"""

    def test_unknown_suffix_raises_clear_error(self):
        with self.assertRaises(SystemExit) as ctx:
            build.load(Path("某个文件.docx"))
        msg = str(ctx.exception)
        self.assertIn("只认", msg)
        self.assertIn(".pptx", msg)


class Bibliography(unittest.TestCase):
    """参考文献条目不是要点。"""

    def test_citation_rejected(self):
        self.assertFalse(build.readable("《活出生命的意义》弗兰克尔，华夏出版社2019年版"))
        self.assertTrue(build.readable("这本书说人要为自己的选择负责"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
