#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
course-to-3d-breadboard Skill 自检脚本（正例构建 + 反例故障注入 DRC/LVS 拦截测试 + Playwright 无头浏览器渲染实测）
"""

import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"
EXAMPLES = ROOT / "examples"
TMP_DIR = Path(os.environ.get("BB3D_TEST_TMP", str(ROOT / ".selftest_tmp")))
TMP_DIR.mkdir(parents=True, exist_ok=True)


def run_py(cmd):
    r = subprocess.run([sys.executable] + cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    return r.returncode, r.stdout, r.stderr


def test_positive_builds():
    print("=== [1] 正例编译与总导航构建 ===")
    for name in ("01_op07_noninverting.json", "02_ne555_astable_led.json", "03_lm386_audio_amp.json"):
        jpath = EXAMPLES / name
        hpath = EXAMPLES / name.replace(".json", ".html")
        rc, out, err = run_py([str(SCRIPTS / "build_3d_breadboard.py"), str(jpath), "-o", str(hpath)])
        print(out.strip())
        if rc != 0:
            raise AssertionError(f"正例编译失败: {name}\n{err}")
        assert hpath.exists() and hpath.stat().st_size > 10000

    rc, out, err = run_py([
        str(SCRIPTS / "build_hub.py"),
        "--dir", str(EXAMPLES),
        "--title", "course-to-3d-breadboard 示例 3D 总导航",
    ])
    print(out.strip())
    if rc != 0:
        raise AssertionError(f"总导航构建失败:\n{err}")


def test_negative_drc():
    print("\n=== [2] 反例故障注入（验证 DRC / LVS 必须精准拦截） ===")
    sys.path.insert(0, str(SCRIPTS))
    from validate_circuit import validate_model

    # 反例1：同铜条自短路 + 孔位碰撞 + 电源死短路 + 单电源误用负电源轨
    bad_model = {
        "title": "故意埋雷电路",
        "colMin": 12,
        "colMax": 24,
        "modes": [{
            "tabName": "埋雷模式",
            "dualSupply": False,
            "noSigGen": True,
            "noScope": True,
            "items": [
                {"kind": "res",  "c1": 15, "r1": "D", "c2": 15, "r2": "B", "value": "10k", "label": "自短路电阻", "s": 1},
                {"kind": "res",  "c1": 15, "r1": "D", "c2": 18, "r2": "D", "value": "1k",  "label": "撞孔电阻",   "s": 1},
                {"kind": "wire", "c1": 16, "r1": "vccTop", "c2": 16, "r2": "agndTop", "s": 1},
                {"kind": "wire", "c1": 17, "r1": "A", "c2": 17, "r2": "veeBot", "s": 1},
                {"kind": "led",  "cA": 20, "rA": "vccTop", "cK": 20, "rK": "agndBot", "label": "无限流LED", "s": 1},
            ],
            "expectedNets": [
                {"name": "断路测试网", "points": ["18-low", "21-low"]},
            ]
        }]
    }
    errs, warns = validate_model(bad_model)
    err_text = "\n".join(errs)
    warn_text = "\n".join(warns)
    for code in ("[ERR-SHORT-SELF]", "[ERR-COLLISION]", "[ERR-RAIL-SHORT]", "[ERR-SUPPLY]", "[ERR-LVS-OPEN]"):
        assert code in err_text, f"漏检 {code}!\n实际错误:\n{err_text}"
    assert "[WARN-LED-NO-RES]" in warn_text, f"漏报 LED 无限流警告!\n实际警告:\n{warn_text}"
    print(f"PASS: 精准拦住全部 5 类硬错误与 LED 无限流警告（错误 {len(errs)} 条，警告 {len(warns)} 条）")

    # 通过 CLI 验证确实拒绝生成 HTML
    bad_json = TMP_DIR / "bad_test.json"
    bad_html = TMP_DIR / "bad_test.html"
    if bad_html.exists():
        bad_html.unlink()
    bad_json.write_text(json.dumps(bad_model, ensure_ascii=False), encoding="utf-8")
    rc, out, err = run_py([str(SCRIPTS / "build_3d_breadboard.py"), str(bad_json), "-o", str(bad_html)])
    assert rc == 1 and not bad_html.exists(), f"埋雷电路居然未拦截！rc={rc}"
    print("PASS: CLI 门禁生效（Exit Code 1 且未生成坏 HTML）")

    # 反例2：电气上自洽（DRC/LVS 全过）但与原理图不一致 —— 必须被 refNetlist 比对拦下
    import copy
    good = json.loads((EXAMPLES / "01_op07_noninverting.json").read_text(encoding="utf-8"))
    e0, _ = validate_model(good)
    assert not e0, f"正例 OP07 不应报错: {e0}"
    cases = []
    m1 = copy.deepcopy(good)   # R2 反馈脚插错列（6脚→5脚空脚）
    for it in m1["modes"][0]["items"]:
        if it.get("ref") == "R2":
            it["c2"] = 22
    cases.append(("R2 反馈端插错列", m1, "[ERR-REF-OPEN]"))
    m2 = copy.deepcopy(good)   # R1 接地端误接 +15V
    for it in m2["modes"][0]["items"]:
        if it.get("ref") == "R1":
            it["r2"] = "vccTop"
    cases.append(("R1 误接正电源", m2, "[ERR-REF-OPEN]"))
    m3 = copy.deepcopy(good)   # 漏插平衡电阻
    m3["modes"][0]["items"] = [it for it in m3["modes"][0]["items"] if it.get("ref") != "Rp"]
    cases.append(("漏插 Rp", m3, "[ERR-REF-MISSING]"))
    m4 = copy.deepcopy(good)   # 加一根跳线把 2 脚与 3 脚短接
    m4["modes"][0]["items"].append({"kind": "wire", "c1": 20, "r1": "C", "c2": 21, "r2": "D", "s": 3})
    cases.append(("2/3 脚被误短接", m4, "[ERR-REF-SHORT]"))
    for name, model, code in cases:
        errs, _ = validate_model(model)
        assert any(code in e for e in errs), f"refNetlist 漏检「{name}」，期望 {code}，实际: {errs}"
    print(f"PASS: 原理图网表独立比对精准拦住 {len(cases)} 类“自洽但与原图不符”的布局错误")


def test_browser_render():
    print("\n=== [3] 无头 Chrome 交互点击与视觉截图验收 ===")
    from playwright.sync_api import sync_playwright

    targets = [
        (EXAMPLES / "01_op07_noninverting.html", TMP_DIR / "chk_skill_01_op07.png"),
        (EXAMPLES / "02_ne555_astable_led.html", TMP_DIR / "chk_skill_02_ne555.png"),
        (EXAMPLES / "03_lm386_audio_amp.html", TMP_DIR / "chk_skill_03_lm386.png"),
        (EXAMPLES / "00_课程3D实板搭接总导航.html", TMP_DIR / "chk_skill_00_hub.png"),
    ]
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True)
        for html_file, shot_file in targets:
            page = browser.new_page(viewport={"width": 1220, "height": 740})
            js_errors = []
            page.on("pageerror", lambda exc: js_errors.append(str(exc)))
            page.on("console", lambda msg: js_errors.append(msg.text) if msg.type == "error" else None)
            page.goto(html_file.as_uri(), wait_until="load")
            page.wait_for_timeout(450)
            # 若是 3D 单页，依次测试全部步骤按钮与视角切换
            btns = page.locator("#step-btns button")
            for i in range(btns.count()):
                btns.nth(i).click()
                page.wait_for_timeout(120)
            if btns.count() > 0:
                btns.nth(0).click()
                page.wait_for_timeout(180)
            if page.locator("#view-iso").count() > 0:
                page.locator("#view-iso").click()
                page.wait_for_timeout(350)
            page.screenshot(path=str(shot_file))
            assert not js_errors, f"{html_file.name} 存在 JS 错误: {js_errors}"
            print(f"PASS: {html_file.name} -> 0 JS 报错，已截图 {shot_file.name}")
            page.close()
        browser.close()


if __name__ == "__main__":
    test_positive_builds()
    test_negative_drc()
    test_browser_render()
    print("\nALL_SKILL_SELF_TESTS_PASSED")
