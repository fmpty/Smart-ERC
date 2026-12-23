# -*- coding: utf-8 -*-
"""把电气模型渲染成 SVG 布局图，作为修复前后 DRC/审查证据图（可进 git、可截图）。"""
from __future__ import annotations

import html
import os

from .checker import Violation
from .model import DesignModel, is_power_net
from .rules import Rule


def _bbox(m: DesignModel):
    pts = [(c.x, c.y) for c in m.components]
    for t in m.tracks:
        pts += t.points
    if m.board_path:
        p = m.board_path
        if p and p[0] == "R":
            pts += [(p[1], p[2]), (p[1] + p[3], p[2] + p[4])]
        else:
            i = 0
            while i + 1 < len(p) and isinstance(p[i], (int, float)):
                pts.append((p[i], p[i + 1])); i += 2
                while i < len(p) and isinstance(p[i], (int, float)) and i + 1 < len(p):
                    pts.append((p[i], p[i + 1])); i += 2
                    if i < len(p) and isinstance(p[i], str):
                        i += 1
    if not pts:
        return (-500, -500, 500, 500)
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    dx = max(xs) - min(xs) or 1000
    dy = max(ys) - min(ys) or 1000
    pad = max(dx, dy) * 0.15 + 60
    return (min(xs) - pad, min(ys) - pad, max(xs) + pad, max(ys) + pad)


def render_svg(m: DesignModel, rule: Rule, violations: list[Violation],
               path: str, title: str = "") -> str:
    x0, y0, x1, y1 = _bbox(m)
    W, H = 900, 520
    sx = W / (x1 - x0)
    sy = H / (y1 - y0)
    s = min(sx, sy)
    ox = (W - (x1 - x0) * s) / 2 - x0 * s
    oy = (H - (y1 - y0) * s) / 2 - y0 * s

    def P(x, y):
        return (ox + x * s, oy + y * s)

    bad_targets = {v.target.split("/")[0] for v in violations}
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H+56}" '
           f'width="{W}" height="{H+56}">',
           '<rect width="100%" height="100%" fill="#ffffff"/>',
           '<g font-family="Segoe UI, Microsoft YaHei, sans-serif">',
           f'<text x="16" y="26" font-size="17" font-weight="700" fill="#1f2937">'
           f'{html.escape(title)}</text>',
           f'<text x="16" y="45" font-size="12" fill="#6b7280">'
           f'规则: {html.escape(rule.id)} | 违规 {len(violations)} 项 | '
           f'单位 mil（EDA 原生坐标）</text>',
           f'<g transform="translate(0,56)">']

    # 板框
    if m.board_path:
        p = m.board_path
        if p and p[0] == "R":
            _, x, y, w, h = p[:5]
            ax, ay = P(x, y)
            out.append(f'<rect x="{ax:.1f}" y="{ay:.1f}" width="{w*s:.1f}" '
                       f'height="{h*s:.1f}" fill="none" stroke="#9ca3af" '
                       f'stroke-width="2" stroke-dasharray="6 4"/>')
        else:
            pts = []
            i = 0
            while i + 1 < len(p) and isinstance(p[i], (int, float)):
                pts.append(P(p[i], p[i + 1])); i += 2
                while i + 1 < len(p) and isinstance(p[i], (int, float)):
                    pts.append(P(p[i], p[i + 1])); i += 2
                    if i < len(p) and isinstance(p[i], str):
                        i += 1
            if pts:
                out.append('<polygon points="' + ' '.join(f'{a:.1f},{b:.1f}' for a, b in pts) +
                           '" fill="none" stroke="#9ca3af" stroke-width="2" stroke-dasharray="6 4"/>')

    # 晶振禁布区
    if rule.id == "crystal_keepout":
        half = float(rule.params.get("keepout_mil", 197))
        for c in m.components:
            if c.is_crystal:
                a, b = P(c.x - half, c.y - half)
                out.append(f'<rect x="{a:.1f}" y="{b:.1f}" width="{2*half*s:.1f}" '
                           f'height="{2*half*s:.1f}" fill="#f59e0b" fill-opacity="0.10" '
                           f'stroke="#f59e0b" stroke-width="1.5" stroke-dasharray="5 3"/>')

    # 走线
    for t in m.tracks:
        if len(t.points) < 2:
            continue
        col = "#dc2626" if is_power_net(t.net) else "#2563eb"
        w = max(1.2, t.width * s)
        d = ' '.join(('M' if i == 0 else 'L') + f'{P(x,y)[0]:.1f},{P(x,y)[1]:.1f}'
                     for i, (x, y) in enumerate(t.points))
        out.append(f'<path d="{d}" fill="none" stroke="{col}" stroke-width="{w:.2f}" '
                   f'stroke-linecap="round" opacity="0.85"/>')
        mx, my = P(*t.points[len(t.points) // 2])
        out.append(f'<text x="{mx:.1f}" y="{my-6:.1f}" font-size="10" fill="{col}">'
                   f'{html.escape(t.net)} {t.width:g}mil</text>')

    # 器件 + 焊盘
    for c in m.components:
        cx, cy = P(c.x, c.y)
        bad = c.designator in bad_targets
        fill = "#fee2e2" if bad else ("#e0f2fe" if c.is_ic else "#ecfdf5")
        stroke = "#dc2626" if bad else "#334155"
        r = 13 if c.is_ic else 9
        out.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r}" fill="{fill}" '
                   f'stroke="{stroke}" stroke-width="1.8"/>')
        out.append(f'<text x="{cx:.1f}" y="{cy+3.5:.1f}" font-size="10" '
                   f'text-anchor="middle" fill="#111827">{html.escape(c.designator)}</text>')
        for p in c.pads:
            px, py = P(p.x, p.y)
            pc = "#dc2626" if is_power_net(p.net) else "#64748b"
            out.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="2.6" fill="{pc}"/>')
        if bad:
            out.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r+7}" fill="none" '
                       f'stroke="#dc2626" stroke-width="1.6" stroke-dasharray="4 3"/>')

    # 违规标注
    for i, v in enumerate(violations):
        if v.rule == "decoupling_distance":
            a = P(*v.evidence["capacitor_xy_mil"])
            b = P(*v.evidence["power_pad_xy_mil"])
            out.append(f'<line x1="{a[0]:.1f}" y1="{a[1]:.1f}" x2="{b[0]:.1f}" '
                       f'y2="{b[1]:.1f}" stroke="#dc2626" stroke-width="1.5" '
                       f'stroke-dasharray="4 3"/>')
        out.append(f'<text x="12" y="{H-14-i*16}" font-size="11" fill="#dc2626">'
                   f'● {html.escape(v.target)}: {html.escape(v.message[:70])}</text>')

    out.append('</g></g></svg>')
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(out))
    return path
