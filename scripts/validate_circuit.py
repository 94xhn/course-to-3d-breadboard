#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
course-to-3d-breadboard 电气拓扑与物理孔位 DRC / LVS 校验器（纯 Python 标准库）

检查项：
1. Schema 合法性与列号范围检查
2. 物理插孔碰撞检查（两个引脚/导线/测试桩误插同一孔）
3. 器件自短路检查（二端器件两脚误插同一导通铜条）
4. 三脚器件（TO-92 / 电位器）与 DIP 芯片封装占位检查
5. 电源轨死短路检查（Union-Find 追踪跳线后验证 VCC / AGND / VEE 互不短路）
6. 可选 expectedNets 预期网表连通性核验（LVS：确认该通的必通、不该通的绝不短路）
7. 工程防呆警告（如 LED 直连电源无串联限流电阻）
"""

import argparse
import json
import math
import sys
from collections import defaultdict
from pathlib import Path

ROW_TO_Y = {
    "J": -5.2, "I": -4.2, "H": -3.2, "G": -2.2, "F": -1.2,
    "E":  1.2, "D":  2.2, "C":  3.2, "B":  4.2, "A":  5.2,
}
Y_TO_ROW = {v: k for k, v in ROW_TO_Y.items()}

RAIL_ALIASES = {
    "agndtop": "agndTop", "gndtop": "agndTop", "rail_gnd_top": "agndTop",
    "vcctop": "vccTop", "vddtop": "vccTop", "rail_vcc_top": "vccTop",
    "agndbot": "agndBot", "gndbot": "agndBot", "rail_gnd_bot": "agndBot",
    "veebot": "veeBot", "vsbot": "veeBot", "vssbot": "veeBot", "rail_vee_bot": "veeBot",
}
VALID_RAILS = {"agndTop", "vccTop", "agndBot", "veeBot"}


def normalize_row(row_val, y_val=None):
    """将行字母/母线名或旧版数值 y 统一为标准标识 (row_key, numeric_or_rail)."""
    raw = row_val if row_val is not None else y_val
    if raw is None:
        return None, None
    if isinstance(raw, str):
        s = raw.strip()
        up = s.upper()
        if up in ROW_TO_Y:
            return up, ROW_TO_Y[up]
        low = s.lower()
        if low in RAIL_ALIASES:
            rk = RAIL_ALIASES[low]
            return rk, rk
        return None, None
    if isinstance(raw, (int, float)):
        # 允许微小浮点误差匹配标准行
        best_r, best_diff = None, 999.0
        for r_name, r_y in ROW_TO_Y.items():
            d = abs(float(raw) - r_y)
            if d < best_diff:
                best_r, best_diff = r_name, d
        if best_diff <= 0.15:
            return best_r, ROW_TO_Y[best_r]
        # 也检查数值电源轨
        rail_nums = {"agndTop": -8.0, "vccTop": -6.8, "agndBot": 6.8, "veeBot": 8.0}
        for rk, ry in rail_nums.items():
            if abs(float(raw) - ry) <= 0.15:
                return rk, rk
        return f"y:{raw:.2f}", float(raw)
    return None, None


def strip_of(col, row_key):
    """返回物理插孔 (col, row_key) 对应的面包板内部导通铜条 ID。"""
    if row_key in ("agndTop", "agndBot"):
        return "rail:agnd"
    if row_key == "vccTop":
        return "rail:vccTop"
    if row_key == "veeBot":
        return "rail:veeBot"
    if row_key in ("J", "I", "H", "G", "F"):
        return f"{col}-up"
    if row_key in ("E", "D", "C", "B", "A"):
        return f"{col}-low"
    return f"{col}-{row_key}"


class UnionFind:
    def __init__(self):
        self.parent = {}

    def find(self, x):
        if x not in self.parent:
            self.parent[x] = x
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]
            x = self.parent[x]
        return x

    def union(self, a, b):
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.parent[ra] = rb


def parse_resistance_bands(val_str):
    """将 '10k' / '4.7k' / '330' / '1M' / '6.8k' 自动转为 IEC 4色环颜色列表。"""
    digit_colors = [
        "#111827",  # 0 黑
        "#78350f",  # 1 棕
        "#dc2626",  # 2 红
        "#ea580c",  # 3 橙
        "#eab308",  # 4 黄
        "#16a34a",  # 5 绿
        "#2563eb",  # 6 蓝
        "#7c3aed",  # 7 紫
        "#64748b",  # 8 灰
        "#f8fafc",  # 9 白
    ]
    mult_colors = {
        -2: "#cbd5e1",  # 银 ×0.01
        -1: "#d97706",  # 金 ×0.1
         0: "#111827",  # 黑 ×1
         1: "#78350f",  # 棕 ×10
         2: "#dc2626",  # 红 ×100
         3: "#ea580c",  # 橙 ×1k
         4: "#eab308",  # 黄 ×10k
         5: "#16a34a",  # 绿 ×100k
         6: "#2563eb",  # 蓝 ×1M
    }
    if not val_str or not isinstance(val_str, str):
        return None
    s = val_str.strip().replace("Ω", "").replace("ohm", "").replace("OHM", "").replace(" ", "")
    mult = 1.0
    if s.endswith(("k", "K")):
        mult = 1e3
        s = s[:-1]
    elif s.endswith("M"):
        mult = 1e6
        s = s[:-1]
    elif s.endswith("R"):
        s = s[:-1]
    try:
        ohms = float(s) * mult
    except ValueError:
        return None
    if ohms <= 0:
        return None
    exp = int(math.floor(math.log10(ohms))) - 1
    sig = int(round(ohms / (10 ** exp)))
    while sig >= 100:
        sig //= 10
        exp += 1
    while sig < 10 and exp > -2:
        sig *= 10
        exp -= 1
    d1, d2 = sig // 10, sig % 10
    if 0 <= d1 <= 9 and 0 <= d2 <= 9 and exp in mult_colors:
        return [digit_colors[d1], digit_colors[d2], mult_colors[exp], "#d97706"]
    return None


def validate_model(data):
    """校验整个 JSON 模型，返回 (errors, warnings)。"""
    errors = []
    warnings = []

    if not isinstance(data, dict):
        return ["[ERR-SCHEMA] 顶层 JSON 必须是对象（dict）"], []

    c_min = data.get("colMin", 12)
    c_max = data.get("colMax", 26)
    if not isinstance(c_min, int) or not isinstance(c_max, int) or c_max - c_min < 6:
        errors.append(f"[ERR-SCHEMA] colMin={c_min}, colMax={c_max} 无效（至少需包含 7 列以上）")

    modes = data.get("modes")
    if not isinstance(modes, list) or len(modes) == 0:
        errors.append("[ERR-SCHEMA] 必须包含非空的 modes 数组")
        return errors, warnings

    for m_idx, mode in enumerate(modes):
        m_tag = f"mode[{m_idx}] ({mode.get('tabName', '未命名')})"
        dual = bool(mode.get("dualSupply", False))
        items = mode.get("items", [])
        if not isinstance(items, list) or len(items) == 0:
            errors.append(f"[ERR-SCHEMA] {m_tag}: items 为空")
            continue

        # 物理插孔占用表: (col, row_key) -> 描述
        occupied = {}
        # 并查集（用于计算跳线合并后的真实等电位网络）
        uf = UnionFind()
        # 追踪所有用到的条带
        used_strips = set()

        def claim_hole(col, row_key, owner, allow_rail_share=False):
            if not isinstance(col, int) or col < c_min or col > c_max:
                errors.append(f"[ERR-RANGE] {m_tag} {owner}: 列号 {col} 超出面包板显示范围 [{c_min}, {c_max}]")
                return None
            if row_key is None:
                errors.append(f"[ERR-ROW] {m_tag} {owner}: 行坐标无效（应为 A~J 或 agndTop/vccTop/agndBot/veeBot）")
                return None
            if row_key == "veeBot" and not dual:
                errors.append(f"[ERR-SUPPLY] {m_tag} {owner}: 使用了负电源轨 veeBot，但 dualSupply 为 false！")
            hole = (col, row_key)
            if hole in occupied:
                if not (allow_rail_share and row_key in VALID_RAILS):
                    errors.append(
                        f"[ERR-COLLISION] {m_tag}: 物理插孔碰撞！列 {col} 行 {row_key} 同时被 [{occupied[hole]}] 与 [{owner}] 占用，请换同列另一空闲行！"
                    )
            else:
                occupied[hole] = owner
            st = strip_of(col, row_key)
            used_strips.add(st)
            uf.find(st)
            return st

        # 1. 引擎默认占据的电源干线插孔
        claim_hole(c_min, "vccTop", "电源干线(+Vcc接入)", allow_rail_share=True)
        claim_hole(c_min, "agndTop", "电源干线(AGND上排接入)", allow_rail_share=True)
        claim_hole(c_max, "agndTop", "上下地桥接线(上)", allow_rail_share=True)
        claim_hole(c_max, "agndBot", "上下地桥接线(下)", allow_rail_share=True)
        if dual:
            claim_hole(c_min, "veeBot", "电源干线(-Vee接入)", allow_rail_share=True)

        # 2. 仪器测试桩占据的插孔
        inst = mode.get("inst") or {}
        no_sig = bool(mode.get("noSigGen", False))
        no_scope = bool(mode.get("noScope", False))
        if not no_sig or not no_scope:
            g1 = inst.get("gndC1", c_min + 2)
            g2 = inst.get("gndC2", c_min + 4)
            claim_hole(g1, "agndBot", "AGND公共地桩1")
            if g2 != g1:
                claim_hole(g2, "agndBot", "AGND公共地桩2")
        if not no_sig and inst.get("sigC") is not None:
            sr, _ = normalize_row(inst.get("sigR"), inst.get("sigY", 5.2))
            claim_hole(inst["sigC"], sr, "信号源输入挂钩桩")
        if not no_scope and inst.get("ch1C") is not None:
            r1, _ = normalize_row(inst.get("ch1R"), inst.get("ch1Y"))
            claim_hole(inst["ch1C"], r1, "示波器CH1挂钩桩")
        if not no_scope and inst.get("ch2C") is not None:
            r2, _ = normalize_row(inst.get("ch2R"), inst.get("ch2Y"))
            claim_hole(inst["ch2C"], r2, "示波器CH2挂钩桩")

        # 3. 逐个器件检查占位与拓扑
        resistor_nets = []
        led_edges = []
        max_item_step = 0

        for idx, it in enumerate(items):
            kind = it.get("kind")
            step_num = it.get("s", 0)
            if isinstance(step_num, int):
                max_item_step = max(max_item_step, step_num)
            desc = it.get("label") or it.get("name") or it.get("id") or f"{kind}#{idx}"

            if kind == "dip":
                c0 = it.get("c")
                n = it.get("n")
                if not isinstance(c0, int) or not isinstance(n, int) or n < 2 or n > 20:
                    errors.append(f"[ERR-FOOTPRINT] {m_tag} {desc}: DIP 芯片参数 c={c0}, n={n} 无效")
                    continue
                for offset in range(n):
                    claim_hole(c0 + offset, "E", f"DIP({desc})下排脚{offset + 1}")
                    claim_hole(c0 + offset, "F", f"DIP({desc})上排脚{2 * n - offset}")

            elif kind in ("to92", "pot"):
                c1, c2, c3 = it.get("c1"), it.get("c2"), it.get("c3")
                rk, _ = normalize_row(it.get("r"), it.get("y"))
                if len({c1, c2, c3}) < 3:
                    errors.append(f"[ERR-FOOTPRINT] {m_tag} {desc}: 三脚器件必须插在 3 个不同列！当前 c1={c1}, c2={c2}, c3={c3}")
                if rk in VALID_RAILS:
                    errors.append(f"[ERR-FOOTPRINT] {m_tag} {desc}: 三脚器件不能直接插在电源母线 {rk} 上")
                for pin_i, cc in enumerate((c1, c2, c3), start=1):
                    claim_hole(cc, rk, f"{kind.upper()}({desc})脚{pin_i}")

            elif kind == "button":
                c1, c2 = it.get("c1"), it.get("c2")
                r1, _ = normalize_row(it.get("r1"), it.get("y1", -1.2))
                r2, _ = normalize_row(it.get("r2"), it.get("y2", 1.2))
                if c1 == c2:
                    errors.append(f"[ERR-FOOTPRINT] {m_tag} {desc}: 按键左右两列相同(c={c1})，将永远短路")
                s1 = claim_hole(c1, r1, f"按键({desc})左上脚")
                s2 = claim_hole(c1, r2, f"按键({desc})左下脚")
                s3 = claim_hole(c2, r1, f"按键({desc})右上脚")
                s4 = claim_hole(c2, r2, f"按键({desc})右下脚")
                # 常见四脚轻触按键：同侧两脚常通（或跨槽时上/下常通，视封装而定；这里不强行合并以免误报）

            elif kind in ("res", "ccap", "wire", "2dw"):
                r1, _ = normalize_row(it.get("r1"), it.get("y1"))
                r2, _ = normalize_row(it.get("r2"), it.get("y2"))
                s1 = claim_hole(it.get("c1"), r1, f"{desc}(端1)")
                s2 = claim_hole(it.get("c2"), r2, f"{desc}(端2)")
                if s1 and s2:
                    if s1 == s2:
                        errors.append(
                            f"[ERR-SHORT-SELF] {m_tag} {desc}: 两端 ({it.get('c1')},{r1}) 与 ({it.get('c2')},{r2}) 落在同一导通铜条 [{s1}] 上，元件被直接短路！"
                        )
                    elif kind == "wire":
                        uf.union(s1, s2)
                    elif kind == "res":
                        resistor_nets.append((s1, s2, desc))

            elif kind == "ecap":
                rp, _ = normalize_row(it.get("rPos"), it.get("yPos"))
                rn, _ = normalize_row(it.get("rNeg"), it.get("yNeg"))
                sp = claim_hole(it.get("cPos"), rp, f"{desc}(正极+)")
                sn = claim_hole(it.get("cNeg"), rn, f"{desc}(负极-)")
                if sp and sn and sp == sn:
                    errors.append(
                        f"[ERR-SHORT-SELF] {m_tag} {desc}: 电解电容正负极落在同一铜条 [{sp}] 上，被直接短路！"
                    )

            elif kind in ("diode", "led"):
                ra, _ = normalize_row(it.get("rA"), it.get("yA"))
                rk, _ = normalize_row(it.get("rK"), it.get("yK"))
                sa = claim_hole(it.get("cA"), ra, f"{desc}(阳极+)")
                sk = claim_hole(it.get("cK"), rk, f"{desc}(阴极-)")
                if sa and sk:
                    if sa == sk:
                        errors.append(
                            f"[ERR-SHORT-SELF] {m_tag} {desc}: 阳极与阴极落在同一铜条 [{sa}] 上，被直接短路！"
                        )
                    elif kind == "led":
                        led_edges.append((sa, sk, desc))

            elif kind == "note":
                pass
            else:
                errors.append(f"[ERR-SCHEMA] {m_tag}: 未知元件类型 kind='{kind}'")

        # 4. 电源轨死短路检查
        if uf.find("rail:vccTop") == uf.find("rail:agnd"):
            errors.append(f"[ERR-RAIL-SHORT] {m_tag}: 致命短路！正电源轨(vccTop)与公共地(AGND)通过跳线直接短接！")
        if dual:
            if uf.find("rail:veeBot") == uf.find("rail:agnd"):
                errors.append(f"[ERR-RAIL-SHORT] {m_tag}: 致命短路！负电源轨(veeBot)与公共地(AGND)通过跳线直接短接！")
            if uf.find("rail:vccTop") == uf.find("rail:veeBot"):
                errors.append(f"[ERR-RAIL-SHORT] {m_tag}: 致命短路！正电源轨(vccTop)与负电源轨(veeBot)直接短接！")

        # 5. LED 无串联限流电阻防呆警告
        for sa, sk, ldesc in led_edges:
            ra, rk = uf.find(sa), uf.find(sk)
            rvcc, rgnd = uf.find("rail:vccTop"), uf.find("rail:agnd")
            if {ra, rk} == {rvcc, rgnd}:
                warnings.append(f"[WARN-LED-NO-RES] {m_tag} {ldesc}: LED 直接跨接在正电源与地之间，缺少串联限流电阻，实物必烧！")

        # 6. 可选 expectedNets 预期网表 LVS 核验
        exp_nets = mode.get("expectedNets") or []
        net_roots = {}
        for en in exp_nets:
            n_name = en.get("name", "未命名网络")
            pts = en.get("points", [])
            if len(pts) == 0:
                continue
            roots = []
            for p in pts:
                # 允许写法: "rail:vccTop", "rail:agnd" / "rail:agndTop" / "rail:agndBot", "rail:veeBot", "20-up", "20-low"
                pn = "rail:agnd" if p in ("rail:agndTop", "rail:agndBot") else p
                r = uf.find(pn)
                roots.append((p, r))
            first_p, first_r = roots[0]
            for p, r in roots[1:]:
                if r != first_r:
                    errors.append(
                        f"[ERR-LVS-OPEN] {m_tag} 网络 '{n_name}' 断路！节点 '{first_p}' 与 '{p}' 在面包板上未通过铜条或跳线连通！"
                    )
            if first_r in net_roots:
                errors.append(
                    f"[ERR-LVS-SHORT] {m_tag} 网络误短接！预期独立的网络 '{net_roots[first_r]}' 与 '{n_name}' 在面包板上被短成同一个电位！"
                )
            else:
                net_roots[first_r] = n_name

        # 7. 分步指引一致性检查
        steps = mode.get("steps") or []
        if len(steps) == 0:
            warnings.append(f"[WARN-STEPS] {m_tag}: 未提供 steps 分步引导数组，将丢失分步高亮教学功能")
        elif max_item_step > len(steps) - 1:
            warnings.append(
                f"[WARN-STEPS] {m_tag}: 存在 s={max_item_step} 的元件，但 steps 只有 {len(steps)} 项（索引 0~{len(steps)-1}）"
            )

        # 8. 可选 refNetlist：与“照原理图独立抄录的网表”逐网络比对（防止布局与原图不一致）
        ref = mode.get("refNetlist")
        if ref:
            e2, w2 = compare_ref_netlist(ref, items, uf, m_tag)
            errors.extend(e2)
            warnings.extend(w2)

    return errors, warnings


RAIL_STRIP = {"vccTop": "rail:vccTop", "agnd": "rail:agnd", "agndTop": "rail:agnd",
              "agndBot": "rail:agnd", "veeBot": "rail:veeBot"}


def layout_pins_of(it):
    """从面包板布局元件反推 {引脚名: 铜条ID}；返回 (pins, unordered)。unordered=True 表示两脚可互换（电阻/瓷片电容）。"""
    kind = it.get("kind")

    def st(col, rv, yv):
        rk, _ = normalize_row(rv, yv)
        if col is None or rk is None:
            return None
        return strip_of(col, rk)

    if kind in ("res", "ccap"):
        return {"1": st(it.get("c1"), it.get("r1"), it.get("y1")),
                "2": st(it.get("c2"), it.get("r2"), it.get("y2"))}, True
    if kind == "ecap":
        return {"+": st(it.get("cPos"), it.get("rPos"), it.get("yPos")),
                "-": st(it.get("cNeg"), it.get("rNeg"), it.get("yNeg"))}, False
    if kind in ("diode", "led"):
        return {"A": st(it.get("cA"), it.get("rA"), it.get("yA")),
                "K": st(it.get("cK"), it.get("rK"), it.get("yK"))}, False
    if kind in ("to92", "pot"):
        return {str(i): st(it.get(f"c{i}"), it.get("r"), it.get("y")) for i in (1, 2, 3)}, False
    if kind == "dip":
        c0, n = it.get("c"), it.get("n", 4)
        if not isinstance(c0, int) or not isinstance(n, int):
            return {}, False
        pins = {}
        for p in range(1, 2 * n + 1):
            pins[str(p)] = strip_of(c0 + p - 1, "E") if p <= n else strip_of(c0 + (2 * n - p), "F")
        return pins, False
    return {}, False


def compare_ref_netlist(ref, items, uf, m_tag):
    """
    ref 格式（按原理图抄，不写任何面包板坐标）：
    {
      "rails": {"VCC": "vccTop", "GND": "agnd", "VEE": "veeBot"},
      "components": {
        "R1": ["N_INV", "GND"],                 # 无极性两脚元件：两个网络名，顺序无所谓
        "C1": {"+": "N_A", "-": "N_B"},         # 有极性：+/-；二极管/LED 用 A/K
        "U1": {"2": "N_INV", "3": "N_IN", "6": "VOUT", "7": "VCC", "4": "VEE"},   # 芯片/三脚管：按引脚号
      }
    }
    面包板布局里对应元件需写 "ref": "R1" 等位号。
    """
    errors, warnings = [], []
    comps = ref.get("components") or {}
    rails = ref.get("rails") or {}
    by_ref = {}
    for it in items:
        r = it.get("ref") or it.get("id")
        if r:
            if r in by_ref:
                errors.append(f"[ERR-REF-DUP] {m_tag}: 位号 {r} 在面包板布局中出现多次")
            by_ref[r] = it

    net_to_root = {}    # 原理图网络名 -> 面包板等电位根
    root_to_net = {}    # 面包板等电位根 -> 原理图网络名
    conflicts = []

    def bind(net, root, where):
        if root is None:
            return
        if net in net_to_root and net_to_root[net] != root:
            conflicts.append(("open", net, where))
            return
        if root in root_to_net and root_to_net[root] != net:
            conflicts.append(("short", root_to_net[root], net, where))
            return
        net_to_root[net] = root
        root_to_net[root] = net

    for net, rail in rails.items():
        rs = RAIL_STRIP.get(rail)
        if rs is None:
            errors.append(f"[ERR-REF-SCHEMA] {m_tag}: refNetlist.rails 中 {net} 指向未知母线 {rail}")
            continue
        bind(net, uf.find(rs), f"母线 {rail}")

    unordered_jobs = []
    for cref, spec in comps.items():
        it = by_ref.get(cref)
        if it is None:
            errors.append(f"[ERR-REF-MISSING] {m_tag}: 原理图中有元件 {cref}，但面包板布局里找不到（漏插或未标 ref）")
            continue
        pins, unordered = layout_pins_of(it)
        if isinstance(spec, list):
            if len(spec) != 2 or not unordered:
                errors.append(f"[ERR-REF-SCHEMA] {m_tag}: {cref} 用列表写法只适用于电阻/瓷片电容等两脚无极性元件")
                continue
            unordered_jobs.append((cref, spec, pins))
            continue
        for pin, net in spec.items():
            if str(pin) not in pins:
                errors.append(f"[ERR-REF-SCHEMA] {m_tag}: {cref} 没有引脚 '{pin}'（该类型可用: {', '.join(pins) or '无'}）")
                continue
            s = pins[str(pin)]
            bind(net, uf.find(s) if s else None, f"{cref}.{pin}")

    # 无极性两脚元件：先按已知约束选方向，再兜底
    for _ in range(2):
        rest = []
        for cref, (n1, n2), pins in unordered_jobs:
            r1 = uf.find(pins["1"]) if pins.get("1") else None
            r2 = uf.find(pins["2"]) if pins.get("2") else None

            def ok(na, ra, nb, rb):
                return all(
                    (n not in net_to_root or net_to_root[n] == r) and (r not in root_to_net or root_to_net[r] == n)
                    for n, r in ((na, ra), (nb, rb))
                )
            if ok(n1, r1, n2, r2) and (n1 in net_to_root or n2 in net_to_root or r1 in root_to_net or r2 in root_to_net):
                bind(n1, r1, f"{cref}.端1"); bind(n2, r2, f"{cref}.端2")
            elif ok(n1, r2, n2, r1) and (n1 in net_to_root or n2 in net_to_root or r1 in root_to_net or r2 in root_to_net):
                bind(n1, r2, f"{cref}.端2"); bind(n2, r1, f"{cref}.端1")
            else:
                rest.append((cref, (n1, n2), pins))
        unordered_jobs = rest
    for cref, (n1, n2), pins in unordered_jobs:
        r1 = uf.find(pins["1"]) if pins.get("1") else None
        r2 = uf.find(pins["2"]) if pins.get("2") else None
        bind(n1, r1, f"{cref}.端1"); bind(n2, r2, f"{cref}.端2")

    for c in conflicts:
        if c[0] == "open":
            _, net, where = c
            errors.append(f"[ERR-REF-OPEN] {m_tag}: 与原理图不符——网络 {net} 在原图中是同一节点，但面包板上 {where} 没接到这个节点上（断路/插错列）")
        else:
            _, net_a, net_b, where = c
            errors.append(f"[ERR-REF-SHORT] {m_tag}: 与原理图不符——原图中 {net_a} 与 {net_b} 是两个独立节点，但面包板上在 {where} 处被接成了同一节点（误短接）")

    extra = [r for r in by_ref if r not in comps]
    if extra:
        warnings.append(f"[WARN-REF-EXTRA] {m_tag}: 面包板上的 {', '.join(extra)} 未出现在 refNetlist 中，未参与原图比对")
    return errors, warnings


def main():
    parser = argparse.ArgumentParser(description="校验 3D 面包板电路 JSON 的物理孔位与电气连通性")
    parser.add_argument("json_file", help="待校验的电路 JSON 文件路径")
    args = parser.parse_args()

    p = Path(args.json_file)
    if not p.exists():
        print(f"ERROR: 找不到文件 {p}", file=sys.stderr)
        sys.exit(2)

    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except Exception as e:
        print(f"ERROR: JSON 解析失败: {e}", file=sys.stderr)
        sys.exit(2)

    errors, warnings = validate_model(data)
    for w in warnings:
        print("WARN :", w)
    for e in errors:
        print("ERROR:", e)

    if errors:
        print(f"\nFAILED: 发现 {len(errors)} 项电气/孔位硬错误，{len(warnings)} 项警告。请修复 JSON 后重试。")
        sys.exit(1)
    else:
        print(f"PASS: 电气 DRC/LVS 全部通过（0 错，{len(warnings)} 警告）-> {p.name}")
        sys.exit(0)


if __name__ == "__main__":
    main()
