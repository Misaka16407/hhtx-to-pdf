# -*- coding: utf-8 -*-
"""
鸿合白板 .hhtx -> PDF 转换器

.hhtx 本质是 zip 包，内含 main.xml（页面清单 + 画布尺寸）与 slides/*.xml（每页板书）。
板书内容为矢量笔画（stroke）：vertex points 为 "x0,y0,dx1,dy1,..." 的累积增量坐标，
path_width 为逐点线宽系数，width 为基准线宽；另有少量几何图形（discipline）。

依赖：PyMuPDF（pip install pymupdf）

用法：
    python hhtx2pdf.py 文件.hhtx
    python hhtx2pdf.py 文件夹
    python hhtx2pdf.py 文件夹 -o 输出目录 --force

输出：默认与源文件同目录、同名 .pdf；若同名 PDF 已存在则生成 xxx_hhtx.pdf，
      不会覆盖鸿合官方导出的参考 PDF。
"""
import argparse
import math
import os
import sys
import zipfile
import xml.etree.ElementTree as ET

import pymupdf as pm

CANVAS_W, CANVAS_H = 1920.0, 1080.0
MARGIN = 24.0          # 画布留白（逻辑单位）
PAGE_SCALE = 2.0       # 输出 PDF 中 1 逻辑单位 = 2pt，与官方导出的 3840x2160 一致
MAX_PAGE_W = 8000.0    # 页面宽度上限（pt），超宽画布自动等比缩小


def mix_with_bg(r, g, b, a, bg):
    if a < 255:
        k = a / 255.0
        r = round(r * k + bg[0] * (1 - k))
        g = round(g * k + bg[1] * (1 - k))
        b = round(b * k + bg[2] * (1 - k))
    return (r / 255.0, g / 255.0, b / 255.0)


def parse_hex_color(text, bg):
    """#aarrggbb / #rrggbb -> (r,g,b)，半透明色与背景混合。"""
    s = (text or "#ff000000").strip().lstrip("#")
    try:
        if len(s) == 8:
            a = int(s[0:2], 16); r = int(s[2:4], 16); g = int(s[4:6], 16); b = int(s[6:8], 16)
        else:
            a = 255; r = int(s[0:2], 16); g = int(s[2:4], 16); b = int(s[4:6], 16)
    except ValueError:
        return (0.0, 0.0, 0.0)
    return mix_with_bg(r, g, b, a, bg)


def parse_argb(text, bg):
    """'a,r,g,b'（鸿合图形属性） -> ((r,g,b), alpha)"""
    try:
        a, r, g, b = [int(float(x)) for x in (text or "255,0,0,0").split(",")]
    except ValueError:
        return ((0.0, 0.0, 0.0), 255)
    return (mix_with_bg(r, g, b, a, bg), a)


def decode_points(text):
    """累积增量坐标 -> (xs, ys)"""
    a = [float(t) for t in text.split(",")]
    xs = [a[0]]; ys = [a[1]]
    i = 2
    while i + 1 < len(a):
        xs.append(xs[-1] + a[i])
        ys.append(ys[-1] + a[i + 1])
        i += 2
    return xs, ys


def read_path_widths(el, n):
    """读取压感线宽系数，必要时按索引比例重采样。"""
    pw = el.find("data/path_width")
    if pw is None:
        return [1.0] * n
    try:
        ws = [float(t) for t in pw.get("points").split(",")]
    except ValueError:
        return [1.0] * n
    if not ws:
        return [1.0] * n
    if len(ws) == n:
        return ws
    return [ws[min(len(ws) - 1, int(i * len(ws) / n))] for i in range(n)]


def iter_drawables(node):
    """按绘制顺序产出 stroke / discipline 元素（含 group 内部）。"""
    for el in list(node):
        if el.tag in ("stroke", "discipline"):
            yield el
        elif el.tag in ("group", "items"):
            yield from iter_drawables(el)


def collect_bbox(el, box):
    """把元素几何范围并入 box=[minx,miny,maxx,maxy]。"""
    if el.tag == "stroke":
        v = el.find("data/vertex")
        if v is None:
            return
        xs, ys = decode_points(v.get("points"))
        if not xs:
            return
        hw = float(el.get("width") or 5) / 2.0
        box[0] = min(box[0], min(xs) - hw); box[1] = min(box[1], min(ys) - hw)
        box[2] = max(box[2], max(xs) + hw); box[3] = max(box[3], max(ys) + hw)
    else:
        rect = el.find("data/rect")
        if rect is None:
            return
        a = [float(t) for t in rect.get("points").split(",")]
        if len(a) >= 4:
            box[0] = min(box[0], min(a[0::2])); box[2] = max(box[2], max(a[0::2]))
            box[1] = min(box[1], min(a[1::2])); box[3] = max(box[3], max(a[1::2]))


class Ctx:
    """坐标变换：逻辑坐标 -> PDF 点坐标"""
    def __init__(self, ox, oy, scale):
        self.ox, self.oy, self.s = ox, oy, scale

    def pt(self, x, y):
        return pm.Point((x - self.ox) * self.s, (y - self.oy) * self.s)

    def w(self, width):
        return max(0.05, width * self.s)


def draw_stroke(shape, el, bg, ctx):
    v = el.find("data/vertex")
    if v is None:
        return
    xs, ys = decode_points(v.get("points"))
    n = len(xs)
    if n == 0:
        return
    base = float(el.get("width") or 5)
    widths = [max(0.4, base * w) for w in read_path_widths(el, n)]
    color = parse_hex_color(el.get("color"), bg)

    if n == 1:
        shape.draw_circle(ctx.pt(xs[0], ys[0]), ctx.w(widths[0]) / 2.0)
        shape.finish(width=0, color=None, fill=color, closePath=True)
        return

    left = []
    right = []
    for i in range(n):
        x, y = xs[i], ys[i]
        if i == 0:
            dx, dy = xs[1] - xs[0], ys[1] - ys[0]
        elif i == n - 1:
            dx, dy = xs[-1] - xs[-2], ys[-1] - ys[-2]
        else:
            dx, dy = xs[i + 1] - xs[i - 1], ys[i + 1] - ys[i - 1]
        length = math.hypot(dx, dy)
        if length < 1e-6:
            nx = ny = 0.0
        else:
            nx, ny = -dy / length, dx / length
        hw = ctx.w(widths[i]) / 2.0
        px, py = (x - ctx.ox) * ctx.s, (y - ctx.oy) * ctx.s
        left.append(pm.Point(px + nx * hw, py + ny * hw))
        right.append(pm.Point(px - nx * hw, py - ny * hw))

    shape.draw_polyline(left + right[::-1])
    shape.finish(width=0, color=None, fill=color, closePath=True)
    # 圆头笔帽
    r0 = ctx.w(widths[0]) / 2.0
    r1 = ctx.w(widths[-1]) / 2.0
    if r0 > 0.6:
        shape.draw_circle(ctx.pt(xs[0], ys[0]), r0)
        shape.finish(width=0, color=None, fill=color, closePath=True)
    if r1 > 0.6:
        shape.draw_circle(ctx.pt(xs[-1], ys[-1]), r1)
        shape.finish(width=0, color=None, fill=color, closePath=True)


def prop_map(el):
    out = {}
    for p in el.iter("property"):
        out[p.get("name")] = p.get("value")
    return out


def draw_discipline(shape, el, bg, ctx):
    rect = el.find("data/rect")
    if rect is None:
        return
    a = [float(t) for t in rect.get("points").split(",")]
    if len(a) < 4:
        return
    p = prop_map(el)
    kind = el.get("type") or ""
    color, alpha = parse_argb(p.get("Color"), bg)
    if alpha == 0:
        return
    try:
        lw = float(p.get("ArtObj_Width") or p.get("width") or 5)
    except ValueError:
        lw = 5.0
    lw = ctx.w(lw)

    if kind == "Math:2dcircle":
        x0, y0, x1, y1 = min(a[0], a[2]), min(a[1], a[3]), max(a[0], a[2]), max(a[1], a[3])
        fill = None
        if p.get("Be filled") == "1":
            fc, fa = parse_argb(p.get("Fill color"), bg)
            if fa > 0:
                fill = fc
        shape.draw_oval(pm.Rect(ctx.pt(x0, y0), ctx.pt(x1, y1)))
        shape.finish(width=lw, color=color, fill=fill, closePath=True)
    elif kind == "Math:2dsegment":
        shape.draw_line(ctx.pt(a[0], a[1]), ctx.pt(a[2], a[3]))
        shape.finish(width=lw, color=color, closePath=False, lineCap=1)
    elif kind == "Math:2dnewarc":
        x0, y0, x1, y1 = min(a[0], a[2]), min(a[1], a[3]), max(a[0], a[2]), max(a[1], a[3])
        cx, cy = (x0 + x1) / 2.0, (y0 + y1) / 2.0
        rx, ry = (x1 - x0) / 2.0, (y1 - y0) / 2.0
        try:
            start = float(p.get("StartAngle") or 0)
            sweep = float(p.get("SweepAngle") or 0)
        except ValueError:
            return
        steps = max(8, int(abs(sweep) / 6))
        pts = []
        for i in range(steps + 1):
            ang = math.radians(start + sweep * i / steps)
            pts.append(pm.Point((cx + rx * math.cos(ang) - ctx.ox) * ctx.s,
                                (cy + ry * math.sin(ang) - ctx.oy) * ctx.s))
        shape.draw_polyline(pts)
        shape.finish(width=lw, color=color, closePath=False, lineCap=1)
    elif kind == "Math:2dangle":
        cps = rect.get("controlpoints") or ""
        nums = [float(t) for t in cps.split(",")] if cps else []
        if len(nums) >= 4:
            vx, vy = a[0], a[1]
            d1 = math.atan2(nums[1], nums[0])
            d2 = math.atan2(nums[3], nums[2])
            sweep = d2 - d1
            while sweep > math.pi:
                sweep -= 2 * math.pi
            while sweep < -math.pi:
                sweep += 2 * math.pi
            rad = 26.0
            steps = max(4, int(abs(math.degrees(sweep)) / 6))
            pts = []
            for i in range(steps + 1):
                ang = d1 + sweep * i / steps
                pts.append(ctx.pt(vx + rad * math.cos(ang), vy + rad * math.sin(ang)))
            shape.draw_polyline(pts)
            shape.finish(width=lw, color=color, closePath=False, lineCap=1)


def slide_region(box):
    """内容范围 -> 16:9 画布区域（至少覆盖 1920x1080，四周留白）。"""
    if box[0] > box[2] or box[1] > box[3]:
        return (0.0, 0.0, CANVAS_W, CANVAS_H)
    minx, miny, maxx, maxy = box
    minx -= MARGIN; miny -= MARGIN; maxx += MARGIN; maxy += MARGIN
    if maxx - minx < CANVAS_W:
        cx = (minx + maxx) / 2.0
        minx, maxx = cx - CANVAS_W / 2.0, cx + CANVAS_W / 2.0
    if maxy - miny < CANVAS_H:
        cy = (miny + maxy) / 2.0
        miny, maxy = cy - CANVAS_H / 2.0, cy + CANVAS_H / 2.0
    rw, rh = maxx - minx, maxy - miny
    if rw / rh < 16.0 / 9.0:
        nw = rh * 16.0 / 9.0
        cx = (minx + maxx) / 2.0
        minx, maxx = cx - nw / 2.0, cx + nw / 2.0
    else:
        nh = rw * 9.0 / 16.0
        cy = (miny + maxy) / 2.0
        miny, maxy = cy - nh / 2.0, cy + nh / 2.0
    return (minx, miny, maxx, maxy)


def convert(src, dst):
    z = zipfile.ZipFile(src)
    root = ET.fromstring(z.read("main.xml"))
    hrefs = [f.get("href") for f in root.iter("file")]
    doc = pm.open()
    doc.set_metadata({
        "title": root.get("title") or os.path.splitext(os.path.basename(src))[0],
        "creator": "hhtx2pdf",
        "producer": "hhtx2pdf (PyMuPDF)",
    })
    for href in hrefs:
        try:
            sx = ET.fromstring(z.read(href))
        except KeyError:
            continue
        bg_el = sx.find("background/color")
        bg = parse_hex_color(bg_el.get("value") if bg_el is not None else "#ffffff", (255, 255, 255))
        drawables = [el for el in iter_drawables(sx.find("items")) if el.get("visible") != "0"]

        box = [1e18, 1e18, -1e18, -1e18]
        for el in drawables:
            collect_bbox(el, box)
        rx0, ry0, rx1, ry1 = slide_region(box)

        # 页面宽度上限，避免超宽画布生成过大的页面
        scale = min(PAGE_SCALE, MAX_PAGE_W / max(1e-6, rx1 - rx0))
        page_w = (rx1 - rx0) * scale
        page_h = (ry1 - ry0) * scale
        page = doc.new_page(width=page_w, height=page_h)
        page.draw_rect(page.rect, color=bg, fill=bg)

        ctx = Ctx(rx0, ry0, scale)
        shape = page.new_shape()
        for el in drawables:
            if el.tag == "stroke":
                draw_stroke(shape, el, bg, ctx)
            else:
                draw_discipline(shape, el, bg, ctx)
        shape.commit()

    doc.save(dst, garbage=3, deflate=True)
    doc.close()
    z.close()


def main(argv=None):
    ap = argparse.ArgumentParser(description="鸿合白板 .hhtx 转 PDF")
    ap.add_argument("paths", nargs="+", help=".hhtx 文件或包含 .hhtx 的文件夹")
    ap.add_argument("-o", "--out-dir", default=None, help="输出目录（默认与原文件同目录）")
    ap.add_argument("-f", "--force", action="store_true", help="覆盖同名已存在的 PDF")
    args = ap.parse_args(argv)

    files = []
    for p in args.paths:
        if os.path.isdir(p):
            files += sorted(os.path.join(p, f) for f in os.listdir(p) if f.lower().endswith(".hhtx"))
        elif p.lower().endswith(".hhtx"):
            files.append(p)
        else:
            print("跳过（不是 .hhtx）：", p)
    if not files:
        print("没有找到 .hhtx 文件")
        return 1

    ok = 0
    for src in files:
        out_dir = args.out_dir or os.path.dirname(os.path.abspath(src))
        os.makedirs(out_dir, exist_ok=True)
        base = os.path.splitext(os.path.basename(src))[0]
        dst = os.path.join(out_dir, base + ".pdf")
        if os.path.exists(dst) and not args.force:
            dst = os.path.join(out_dir, base + "_hhtx.pdf")
        try:
            convert(src, dst)
            ok += 1
            print("完成：%s -> %s" % (os.path.basename(src), os.path.basename(dst)))
        except Exception as e:
            print("失败：%s（%s）" % (os.path.basename(src), e))
    print("共转换 %d/%d 个文件" % (ok, len(files)))
    return 0 if ok else 2


if __name__ == "__main__":
    sys.exit(main())
