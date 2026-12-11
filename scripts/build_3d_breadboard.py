#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
course-to-3d-breadboard 3D 面包板离线 HTML 编译生成器（纯 Python 标准库，零外部前端依赖）

功能：
1. 读取结构化电路 JSON，强制先运行 validate_circuit.py 执行电气/孔位 DRC 与 LVS 校验；
2. 将可读行字母 ("A".."J") 标准化为 3D 坐标，自动根据阻值字符串计算 IEC 四色环；
3. 若未手写 activeCols，自动根据连通铜条涂上柔和分区色条；
4. 输出单个离线可运行的 360° 交互 3D HTML 文件（支持独立全屏版与内嵌轻量版 --embed）。
"""

import argparse
import copy
import json
import sys
from pathlib import Path

# 确保可同目录导入校验器
sys.path.insert(0, str(Path(__file__).resolve().parent))
from validate_circuit import normalize_row, parse_resistance_bands, strip_of, validate_model

AUTO_PALETTE = [
    "rgba(56,189,248,0.44)",   # 天蓝
    "rgba(249,115,22,0.46)",   # 橙
    "rgba(250,204,21,0.48)",   # 金黄
    "rgba(34,197,94,0.42)",    # 翠绿
    "rgba(168,85,247,0.44)",   # 紫
    "rgba(20,184,166,0.44)",   # 青
    "rgba(239,68,68,0.42)",    # 红
    "rgba(244,114,182,0.42)",  # 粉
]

STYLE_STANDALONE = """<style>
  *{box-sizing:border-box;}
  body{margin:0;padding:14px 18px;background:#090d16;color:#e2e8f0;font-family:"Microsoft YaHei",system-ui,sans-serif;user-select:none;}
  .wrap{max-width:1160px;margin:0 auto;display:flex;flex-direction:column;gap:8px;}
  .head-bar{display:flex;flex-wrap:wrap;align-items:baseline;justify-content:space-between;gap:8px;}
  .head-title{font-size:15px;font-weight:700;color:#f8fafc;margin:0;}
  .head-sub{font-size:12px;color:#94a3b8;margin:0;}
  .toolbar{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:6px;padding-bottom:8px;border-bottom:1px solid #334155;}
  .btn-group{display:flex;flex-wrap:wrap;gap:5px;}
  .ctrl-btn{background:#1e293b;color:#cbd5e1;border:1px solid #475569;border-radius:5px;padding:4px 9px;font-size:12px;cursor:pointer;}
  .ctrl-btn:hover{border-color:#94a3b8;color:#fff;}
  .active-step{background:#2563eb!important;color:#fff!important;border-color:#3b82f6!important;font-weight:600;}
  .active-mode{background:#d97706!important;color:#fff!important;border-color:#f59e0b!important;font-weight:600;}
  .active-prac{background:#b45309!important;color:#fef08a!important;border-color:#f59e0b!important;font-weight:700;}
  .active-sub{border-color:#38bdf8;color:#bae6fd;}
  select.ctrl-btn{padding:3px 7px;}
  .canvas-box{position:relative;width:100%;height:530px;border-radius:10px;overflow:hidden;border:1px solid #334155;background:#0b1120;}
  #c3d{width:100%;height:100%;display:block;cursor:grab;touch-action:none;}
  #c3d:active{cursor:grabbing;}
  #c3d.pick-hover{cursor:crosshair;}
  .hud-left{position:absolute;top:8px;left:10px;pointer-events:none;font-size:11.5px;color:#e2e8f0;background:rgba(15,23,42,0.82);padding:4px 8px;border-radius:5px;border:1px solid #334155;}
  .hud-right{position:absolute;top:8px;right:10px;pointer-events:none;font-size:11.5px;font-weight:600;color:#fcd34d;background:rgba(15,23,42,0.88);padding:4px 9px;border-radius:5px;border:1px solid rgba(245,158,11,0.45);max-width:56%;}
  .toast-pop{position:absolute;top:46px;left:50%;transform:translateX(-50%);pointer-events:none;padding:7px 14px;border-radius:8px;font-size:12.5px;font-weight:700;display:none;z-index:10;box-shadow:0 8px 24px rgba(0,0,0,0.55);text-align:center;max-width:86%;}
  .toast-pop.err{display:block;background:rgba(185,28,28,0.96);border:1.5px solid #fca5a5;color:#fff;}
  .toast-pop.ok{display:block;background:rgba(5,150,105,0.96);border:1.5px solid #86efac;color:#fff;}
  .toast-pop.info{display:block;background:rgba(30,64,175,0.95);border:1.5px solid #93c5fd;color:#fff;}
  .quiz-bar{display:none;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:8px;background:#1e1b4b;border:1.5px solid #6366f1;border-radius:7px;padding:8px 12px;font-size:12.5px;color:#e2e8f0;}
  .quiz-bar.show{display:flex;}
  .qbtn{border:1px solid #475569;background:#0f172a;color:#e2e8f0;padding:4px 10px;border-radius:5px;font-size:12px;font-weight:600;cursor:pointer;}
  .qbtn:hover{border-color:#94a3b8;color:#fff;}
  .qbtn.err{border-color:#ef4444;color:#fca5a5;}
  .qbtn.ok{border-color:#22c55e;color:#86efac;}
  .qbtn.hint{border-color:#38bdf8;color:#bae6fd;}
  .qbtn.skip{border-color:#f59e0b;color:#fde68a;}
  .formula-bar{display:none;flex-wrap:wrap;gap:8px;background:linear-gradient(135deg,#0f172a,#13203a);border:1px solid #334155;border-left:4px solid #f59e0b;border-radius:6px;padding:8px 12px;}
  .formula-bar.show{display:flex;}
  .f-item{flex:1 1 220px;background:rgba(15,23,42,0.72);border:1px solid #293852;border-radius:5px;padding:6px 10px;}
  .f-name{font-size:11px;font-weight:700;color:#38bdf8;margin-bottom:2px;}
  .f-expr{font-size:13px;font-weight:800;color:#fde047;font-family:Consolas,"Microsoft YaHei",monospace;letter-spacing:0.2px;}
  .f-note{font-size:11px;color:#94a3b8;margin-top:2px;line-height:1.35;}
  .hover-tip{position:absolute;display:none;pointer-events:none;z-index:12;background:rgba(15,23,42,0.95);border:1px solid #38bdf8;color:#f8fafc;font-size:12px;font-weight:700;padding:4px 9px;border-radius:5px;white-space:nowrap;box-shadow:0 4px 14px rgba(0,0,0,0.5);}
  .prop-panel{position:absolute;display:none;top:44px;right:10px;width:262px;max-height:calc(100% - 56px);overflow:auto;z-index:11;background:rgba(15,23,42,0.96);border:1px solid #334155;border-left:3px solid #38bdf8;border-radius:8px;padding:10px 12px;font-size:12px;color:#e2e8f0;box-shadow:0 10px 28px rgba(0,0,0,0.55);}
  .prop-panel.show{display:block;}
  .pp-head{display:flex;align-items:center;justify-content:space-between;gap:6px;margin-bottom:6px;}
  .pp-title{font-size:14px;font-weight:800;color:#fde047;}
  .pp-type{font-size:11px;color:#94a3b8;}
  .pp-close{border:1px solid #475569;background:transparent;color:#cbd5e1;border-radius:4px;cursor:pointer;font-size:12px;padding:1px 7px;}
  .pp-row{display:flex;gap:8px;padding:4px 0;border-top:1px solid rgba(51,65,85,0.7);}
  .pp-k{flex:0 0 64px;color:#94a3b8;}
  .pp-v{flex:1;color:#f1f5f9;word-break:break-all;}
  .pp-pins{margin:2px 0 0;padding:0;list-style:none;}
  .pp-pins li{padding:2px 0;}
  .pp-net{color:#86efac;font-family:Consolas,monospace;}
  .tip-box{background:#1e293b;border:1px solid #334155;border-left:4px solid #3b82f6;border-radius:6px;padding:9px 14px;font-size:13px;line-height:1.55;}
  @media (max-width: 639px){
    body{padding:8px 10px;}
    .toolbar{gap:6px;}
    .btn-group{width:100%;gap:6px;}
    .ctrl-btn, select.ctrl-btn, .qbtn{min-height:32px;padding:6px 10px;font-size:12.5px;display:inline-flex;align-items:center;justify-content:center;}
    .canvas-box{height:400px;}
    .hud-left{font-size:10.5px;max-width:48%;}
    .hud-right{font-size:10.5px;max-width:48%;}
    .prop-panel{top:auto;bottom:8px;left:8px;right:8px;width:auto;max-height:46%;}
  }
</style>"""

STYLE_EMBED = """<style>
  *{box-sizing:border-box;}
  body{margin:0;background:transparent;color:var(--foreground,#e2e8f0);font-family:"Microsoft YaHei",system-ui,sans-serif;user-select:none;}
  .wrap{padding:4px 0;display:flex;flex-direction:column;gap:6px;}
  .head-bar{display:none;}
  .toolbar{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:4px;padding-bottom:6px;border-bottom:1px solid var(--card-border,#475569);}
  .btn-group{display:flex;flex-wrap:wrap;gap:4px;}
  .ctrl-btn{border:1px solid var(--border,#64748b);color:var(--muted-foreground,#94a3b8);border-radius:4px;padding:2px 7px;font-size:11.5px;cursor:pointer;background:transparent;}
  select.ctrl-btn{background:#0f172a;color:#e2e8f0;}
  .active-step{background:var(--primary,#2563eb)!important;color:var(--primary-foreground,#ffffff)!important;border-color:var(--primary,#2563eb)!important;font-weight:600;}
  .active-mode{background:#d97706!important;color:#fff!important;border-color:#f59e0b!important;font-weight:600;}
  .active-prac{background:#b45309!important;color:#fef08a!important;border-color:#f59e0b!important;font-weight:700;}
  .active-sub{border-color:var(--primary,#38bdf8);color:var(--foreground,#e2e8f0);}
  .canvas-box{position:relative;width:100%;height:352px;border-radius:8px;overflow:hidden;border:1px solid var(--card-border,#475569);background:#0b1120;}
  #c3d{width:100%;height:100%;display:block;cursor:grab;touch-action:none;}
  #c3d:active{cursor:grabbing;}
  #c3d.pick-hover{cursor:crosshair;}
  .hud-left{position:absolute;top:6px;left:8px;pointer-events:none;font-size:10.5px;color:#e2e8f0;background:rgba(15,23,42,0.82);padding:2px 7px;border-radius:4px;border:1px solid #334155;}
  .hud-right{position:absolute;top:6px;right:8px;pointer-events:none;font-size:10.5px;font-weight:600;color:#fcd34d;background:rgba(15,23,42,0.88);padding:2px 8px;border-radius:4px;border:1px solid rgba(245,158,11,0.45);max-width:56%;}
  .toast-pop{position:absolute;top:38px;left:50%;transform:translateX(-50%);pointer-events:none;padding:5px 12px;border-radius:7px;font-size:11.5px;font-weight:700;display:none;z-index:10;text-align:center;max-width:90%;}
  .toast-pop.err{display:block;background:rgba(185,28,28,0.96);border:1.5px solid #fca5a5;color:#fff;}
  .toast-pop.ok{display:block;background:rgba(5,150,105,0.96);border:1.5px solid #86efac;color:#fff;}
  .toast-pop.info{display:block;background:rgba(30,64,175,0.95);border:1.5px solid #93c5fd;color:#fff;}
  .quiz-bar{display:none;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:6px;background:rgba(30,27,75,0.92);border:1px solid #6366f1;border-radius:6px;padding:6px 10px;font-size:11.5px;color:#e2e8f0;}
  .quiz-bar.show{display:flex;}
  .qbtn{border:1px solid #475569;background:#0f172a;color:#e2e8f0;padding:2px 8px;border-radius:4px;font-size:11px;font-weight:600;cursor:pointer;}
  .qbtn:hover{border-color:#94a3b8;color:#fff;}
  .qbtn.err{border-color:#ef4444;color:#fca5a5;}
  .qbtn.ok{border-color:#22c55e;color:#86efac;}
  .qbtn.hint{border-color:#38bdf8;color:#bae6fd;}
  .qbtn.skip{border-color:#f59e0b;color:#fde68a;}
  .formula-bar{display:none;flex-wrap:wrap;gap:6px;background:rgba(15,23,42,0.86);border:1px solid var(--card-border,#475569);border-left:3.5px solid #f59e0b;border-radius:5px;padding:6px 9px;}
  .formula-bar.show{display:flex;}
  .f-item{flex:1 1 180px;background:rgba(30,41,59,0.65);border:1px solid #334155;border-radius:4px;padding:4px 8px;}
  .f-name{font-size:10.5px;font-weight:700;color:#38bdf8;}
  .f-expr{font-size:12px;font-weight:800;color:#fde047;font-family:Consolas,"Microsoft YaHei",monospace;}
  .f-note{font-size:10.5px;color:#cbd5e1;margin-top:1px;line-height:1.3;}
  .hover-tip{position:absolute;display:none;pointer-events:none;z-index:12;background:rgba(15,23,42,0.95);border:1px solid #38bdf8;color:#f8fafc;font-size:11.5px;font-weight:700;padding:3px 8px;border-radius:5px;white-space:nowrap;}
  .prop-panel{position:absolute;display:none;top:34px;right:8px;width:228px;max-height:calc(100% - 44px);overflow:auto;z-index:11;background:rgba(15,23,42,0.96);border:1px solid #334155;border-left:3px solid #38bdf8;border-radius:7px;padding:8px 10px;font-size:11.5px;color:#e2e8f0;}
  .prop-panel.show{display:block;}
  .pp-head{display:flex;align-items:center;justify-content:space-between;gap:6px;margin-bottom:4px;}
  .pp-title{font-size:13px;font-weight:800;color:#fde047;}
  .pp-type{font-size:10.5px;color:#94a3b8;}
  .pp-close{border:1px solid #475569;background:transparent;color:#cbd5e1;border-radius:4px;cursor:pointer;font-size:11px;padding:0 6px;}
  .pp-row{display:flex;gap:6px;padding:3px 0;border-top:1px solid rgba(51,65,85,0.7);}
  .pp-k{flex:0 0 56px;color:#94a3b8;}
  .pp-v{flex:1;color:#f1f5f9;word-break:break-all;}
  .pp-pins{margin:2px 0 0;padding:0;list-style:none;}
  .pp-pins li{padding:1px 0;}
  .pp-net{color:#86efac;font-family:Consolas,monospace;}
  .tip-box{border:1px solid var(--card-border,#475569);border-radius:5px;padding:6px 10px;font-size:12px;line-height:1.45;color:var(--foreground,#e2e8f0);}
  @media (max-width: 639px){
    .toolbar{gap:5px;}
    .btn-group{width:100%;gap:5px;}
    .ctrl-btn, select.ctrl-btn, .qbtn{min-height:32px;padding:5px 9px;font-size:12px;display:inline-flex;align-items:center;justify-content:center;}
    .canvas-box{height:320px;}
    .hud-left{font-size:10px;max-width:48%;}
    .hud-right{font-size:10px;max-width:48%;}
    .prop-panel{top:auto;bottom:6px;left:6px;right:6px;width:auto;max-height:48%;}
  }
</style>"""

# 统一界面层（独立版与内嵌版共用，追加在各自基础样式之后覆盖）
# 思路：模式=标签页，步骤/视角=分段控件，设置项收进“显示”菜单的开关，只保留一个主按钮；
#       去掉左侧彩色竖条与卡片套卡片，用留白分组；数字等宽；手机触控热区 44px。
STYLE_UI = """<style>
  .toolbar{flex-direction:column!important;align-items:stretch!important;gap:8px!important;padding-bottom:10px;border-bottom:1px solid rgba(148,163,184,0.16)!important;}
  .tb-row{display:flex;flex-wrap:wrap;align-items:flex-end;justify-content:space-between;gap:8px;}
  .tb-right{display:flex;flex-wrap:wrap;align-items:center;gap:8px;margin-left:auto;}
  .tabs{display:flex;flex-wrap:wrap;gap:4px;}
  .tabs:empty{display:none;}
  .tabs .ctrl-btn{background:transparent!important;border:none!important;border-bottom:2px solid transparent!important;border-radius:0!important;color:var(--muted-foreground,#94a3b8)!important;padding:6px 4px!important;margin-right:10px;font-size:13px;font-weight:500;}
  .tabs .ctrl-btn:hover{color:var(--foreground,#e2e8f0)!important;}
  .tabs .ctrl-btn.active-mode{color:var(--foreground,#f8fafc)!important;border-bottom-color:#60a5fa!important;font-weight:600;}
  .seg{display:inline-flex;flex-wrap:wrap;gap:2px;padding:2px;background:rgba(148,163,184,0.10);border-radius:8px;}
  .seg.steps{align-self:flex-start;}
  .seg .ctrl-btn{background:transparent!important;border:none!important;color:var(--muted-foreground,#94a3b8)!important;border-radius:6px!important;padding:5px 10px!important;font-size:12px;font-weight:500;}
  .seg .ctrl-btn:hover{color:var(--foreground,#e2e8f0)!important;}
  .seg .ctrl-btn.active-step,.seg .ctrl-btn.active-view{background:var(--card,#1e293b)!important;color:var(--foreground,#f8fafc)!important;box-shadow:0 1px 2px rgba(0,0,0,0.45);font-weight:600;}
  .btn-primary{background:#2563eb;color:#fff;border:none;border-radius:8px;padding:6px 14px;font-size:12.5px;font-weight:600;cursor:pointer;font-family:inherit;}
  .btn-primary:hover{background:#1d4ed8;}
  .btn-primary.active-prac{background:#334155!important;color:#f8fafc!important;}
  .btn-ghost{background:transparent;border:1px solid rgba(148,163,184,0.38);color:var(--foreground,#cbd5e1);border-radius:8px;padding:5px 12px;font-size:12.5px;cursor:pointer;font-family:inherit;}
  .btn-ghost:hover,.btn-ghost[aria-expanded="true"]{background:rgba(148,163,184,0.16);color:var(--foreground,#f8fafc);}
  .menu-wrap{position:relative;}
  .menu{position:absolute;right:0;top:calc(100% + 6px);z-index:30;width:230px;background:#111827;border:1px solid rgba(148,163,184,0.22);border-radius:10px;padding:6px;box-shadow:0 14px 34px rgba(0,0,0,0.55);display:none;}
  .menu.open{display:block;}
  .menu-label{font-size:11px;color:#64748b;padding:8px 8px 4px;}
  .menu-select{width:calc(100% - 8px);margin:0 4px 4px;background:#0b1120;color:#e2e8f0;border:1px solid rgba(148,163,184,0.25);border-radius:6px;padding:6px 8px;font-size:12.5px;font-family:inherit;}
  .sw{display:flex;width:100%;align-items:center;justify-content:space-between;gap:12px;background:transparent;border:none;color:#e2e8f0;font-size:12.5px;padding:8px;border-radius:6px;cursor:pointer;text-align:left;font-family:inherit;}
  .sw:hover{background:rgba(148,163,184,0.10);}
  .sw-track{position:relative;flex:none;width:30px;height:18px;border-radius:9px;background:#334155;transition:background .18s;}
  .sw-knob{position:absolute;top:2px;left:2px;width:14px;height:14px;border-radius:50%;background:#e2e8f0;transition:transform .2s cubic-bezier(.32,.72,0,1);}
  .sw[aria-checked="true"] .sw-track{background:#2563eb;}
  .sw[aria-checked="true"] .sw-knob{transform:translateX(12px);}
  .hud-left,.hud-right{background:rgba(15,23,42,0.78)!important;border:1px solid rgba(148,163,184,0.18)!important;color:#cbd5e1!important;font-weight:500!important;}
  .tip-box{background:transparent!important;border:none!important;padding:2px 2px 0!important;color:var(--foreground,#cbd5e1)!important;}
  .formula-bar{background:transparent!important;border:none!important;padding:2px!important;gap:16px!important;}
  .formula-bar.show{display:grid!important;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));}
  .f-item{background:transparent!important;border:none!important;padding:0!important;}
  .f-name{color:var(--muted-foreground,#94a3b8)!important;font-weight:500!important;}
  .f-expr{color:var(--warning,#fde047)!important;}
  .f-note{color:var(--muted-foreground,#94a3b8)!important;}
  .quiz-bar{border:1px solid rgba(129,140,248,0.35)!important;background:rgba(30,27,75,0.94)!important;color:#e2e8f0!important;}
  .prop-panel{border:1px solid rgba(148,163,184,0.22)!important;background:rgba(17,24,39,0.97)!important;border-radius:10px!important;}
  .pp-row{border-top:none!important;padding:4px 0!important;}
  .pp-title{color:#f8fafc!important;}
  .pp-net{color:#93c5fd!important;}
  .prop-panel,.quiz-bar,.formula-bar,.hud-right{font-variant-numeric:tabular-nums;}
  .pp-grip{display:none;}
  @media (max-width: 639px){
    .ctrl-btn, .qbtn, .btn-primary, .btn-ghost, .sw, .menu-select{min-height:44px;}
    .seg .ctrl-btn{min-height:40px;}
    .tb-right{width:100%;margin-left:0;justify-content:space-between;}
    .menu{right:auto;left:0;}
    .pp-grip{display:block;width:40px;height:5px;border-radius:3px;background:#475569;margin:2px auto 10px;touch-action:none;cursor:grab;}
    .prop-panel{border-radius:14px 14px 10px 10px!important;}
  }
</style>"""

HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>__TITLE__</title>
__HEAD_STYLE__
</head>
<body class="__BODY_CLASS__">
  <div class="wrap">
    <div class="head-bar">
      <h1 class="head-title">__TITLE__</h1>
      <p class="head-sub">__SUBTITLE__</p>
    </div>

    <div class="toolbar">
      <div class="tb-row">
        <div class="tabs" id="mode-btns" role="tablist"></div>
        <div class="tb-right">
          <div class="seg" role="group" aria-label="视角">
            <button id="view-iso" class="ctrl-btn active-view">斜视</button>
            <button id="view-top" class="ctrl-btn">俯视</button>
            <button id="view-side" class="ctrl-btn">侧视</button>
          </div>
          <div class="menu-wrap">
            <button id="btn-display" class="btn-ghost" aria-haspopup="true" aria-expanded="false" aria-controls="display-menu">显示 ▾</button>
            <div class="menu" id="display-menu" role="dialog" aria-label="显示设置">
              <div class="menu-label">实验室仪器</div>
              <select id="inst-sel" class="menu-select" title="切换本校实验仪器">
                <option value="bench">台式三件套</option>
                <option value="mydaq">NI myDAQ</option>
                <option value="box">高校实验箱</option>
              </select>
              <div class="menu-label">板上显示</div>
              <button id="btn-labels" class="sw" role="switch" aria-checked="false"><span>完整标注</span><span class="sw-track"><span class="sw-knob"></span></span></button>
              <button id="btn-formula" class="sw" role="switch" aria-checked="true"><span>公式</span><span class="sw-track"><span class="sw-knob"></span></span></button>
              <button id="btn-xray" class="sw" role="switch" aria-checked="true"><span>透视铜片</span><span class="sw-track"><span class="sw-knob"></span></span></button>
              <button id="btn-avoid" class="sw" role="switch" aria-checked="true"><span>标签自动避让</span><span class="sw-track"><span class="sw-knob"></span></span></button>
            </div>
          </div>
          <button id="btn-practice" class="btn-primary">盲插练手</button>
        </div>
      </div>
      <div class="seg steps" id="step-btns" role="group" aria-label="搭建步骤"></div>
    </div>

    <div class="canvas-box">
      <canvas id="c3d"></canvas>
      <div class="hud-left" id="hud-ctrl">拖动旋转 · 滚轮或双指缩放 · 右键或双指平移</div>
      <div class="hud-right" id="hud-pwr"></div>
      <div class="toast-pop" id="toast-pop"></div>
      <div class="hover-tip" id="hover-tip"></div>
      <div class="prop-panel" id="prop-panel"></div>
    </div>

    <div id="quiz-bar" class="quiz-bar"></div>
    <div id="formula-bar" class="formula-bar"></div>
    <div id="step-tip" class="tip-box"></div>
  </div>

<script>
const MODEL = __MODEL_JSON__;

const canvas = document.getElementById('c3d');
const ctx = canvas.getContext('2d');

let modeIdx = 0;
let activeStep = 0;
let xray = true;
let showFormulas = true;
let avoidLabels = true;
let instType = 'bench';
let practiceOn = false;
let practiceTasks = [];
let practiceIdx = 0;
let practiceErrors = 0;
let practiceConsecErrors = 0;
let practiceLastResult = null;
let practiceFirstHole = null;
let practiceHoverHole = null;
let practiceShortStrip = null;
let practiceShortHoles = null;
let practiceShowGhost = false;
let renderGhostMode = false;
let labelQueue = [];
// 元件标注 / 悬停 / 属性栏
let labelMode = 'value';      // 'value' 仅数值 | 'full' 完整标注
let hoverIdx = -1;
let selectedIdx = -1;
let hitShapes = [];
let curItemIdx = -1;
let labelOverride = null;     // 仅数值模式：元件数值标签统一中性底色，选中元件用主色
let cam = { yaw: 0.22, pitch: 0.80, zoom: MODEL.initZoom || 0.80, panX: 16, panY: -4 };
let targetCam = { ...cam };

function resize() {
  const dpr = window.devicePixelRatio || 1;
  const rect = canvas.getBoundingClientRect();
  canvas.width = Math.max(320, rect.width) * dpr;
  canvas.height = Math.max(220, rect.height) * dpr;
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
}
window.addEventListener('resize', () => { resize(); requestDraw(); });

const colCenter = ((MODEL.colMin || 12) + (MODEL.colMax || 26)) * 0.5;
const colX = c => (c - colCenter) * 1.0;
const upperRowY = [-5.2, -4.2, -3.2, -2.2, -1.2];
const lowerRowY = [1.2, 2.2, 3.2, 4.2, 5.2];
const railY = { agndTop: -8.0, vccTop: -6.8, agndBot: 6.8, veeBot: 8.0 };
const ROW_TO_Y = {
  J: -5.2, I: -4.2, H: -3.2, G: -2.2, F: -1.2,
  E:  1.2, D:  2.2, C:  3.2, B:  4.2, A:  5.2
};
const RAIL_NAMES = ['agndTop', 'vccTop', 'agndBot', 'veeBot'];
const HOLE_ROWS = [
  { row: 'agndTop', y: railY.agndTop, isRail: true },
  { row: 'vccTop',  y: railY.vccTop,  isRail: true },
  { row: 'J', y: -5.2, isRail: false },
  { row: 'I', y: -4.2, isRail: false },
  { row: 'H', y: -3.2, isRail: false },
  { row: 'G', y: -2.2, isRail: false },
  { row: 'F', y: -1.2, isRail: false },
  { row: 'E', y:  1.2, isRail: false },
  { row: 'D', y:  2.2, isRail: false },
  { row: 'C', y:  3.2, isRail: false },
  { row: 'B', y:  4.2, isRail: false },
  { row: 'A', y:  5.2, isRail: false },
  { row: 'agndBot', y: railY.agndBot, isRail: true },
  { row: 'veeBot',  y: railY.veeBot,  isRail: true }
];

function normalizeRowSpec(rowOrY) {
  if (typeof rowOrY === 'string') {
    const s = rowOrY.trim();
    const up = s.toUpperCase();
    if (Object.prototype.hasOwnProperty.call(ROW_TO_Y, up)) {
      return { row: up, y: ROW_TO_Y[up], isRail: false };
    }
    const low = s.toLowerCase();
    for (let i = 0; i < RAIL_NAMES.length; i++) {
      const rn = RAIL_NAMES[i];
      if (rn.toLowerCase() === low) return { row: rn, y: railY[rn], isRail: true };
    }
    return null;
  }
  if (typeof rowOrY === 'number' && Number.isFinite(rowOrY)) {
    for (let i = 0; i < HOLE_ROWS.length; i++) {
      if (Math.abs(HOLE_ROWS[i].y - rowOrY) <= 0.15) return HOLE_ROWS[i];
    }
    return { row: String(rowOrY), y: rowOrY, isRail: false };
  }
  return null;
}

function stripIdOf(col, rowOrY) {
  const spec = normalizeRowSpec(rowOrY);
  if (!spec) return null;
  if (spec.row === 'agndTop' || spec.row === 'agndBot') return 'rail:agnd';
  if (spec.row === 'vccTop') return 'rail:vccTop';
  if (spec.row === 'veeBot') return 'rail:veeBot';
  return col + (spec.y < 0 ? '-up' : '-low');
}

function fmtStrip(stripId) {
  const curMode = MODEL.modes[modeIdx] || {};
  if (stripId === 'rail:agnd') return 'AGND蓝地轨';
  if (stripId === 'rail:vccTop') return (curMode.vccTag || '+VCC') + '正电源红轨';
  if (stripId === 'rail:veeBot') return (curMode.veeTag || '-VEE') + '负电源轨';
  if (typeof stripId === 'string' && stripId.endsWith('-up')) return stripId.slice(0, -3) + '列上';
  if (typeof stripId === 'string' && stripId.endsWith('-low')) return stripId.slice(0, -4) + '列下';
  return String(stripId || '');
}

function fmtHole(h) {
  if (!h) return '';
  if (h.isRail) {
    const mp = { agndTop: '上排AGND', vccTop: '正电源红轨', agndBot: '下排AGND', veeBot: '负电源轨' };
    return `${h.col}列·${mp[h.row] || h.row}`;
  }
  return `${h.col}${h.row}(${h.col}${h.y < 0 ? '列上' : '列下'})`;
}

function holeScreenPos(col, row) {
  const c = Number(col);
  if (!Number.isFinite(c)) return null;
  const spec = normalizeRowSpec(row);
  if (!spec) return null;
  const p = project(colX(c), spec.y, 0.015);
  return { x: p.sx, y: p.sy };
}

function pickHole(clientX, clientY) {
  const rect = canvas.getBoundingClientRect();
  const mx = clientX - rect.left;
  const my = clientY - rect.top;
  const cMin = MODEL.colMin || 12, cMax = MODEL.colMax || 26;
  let best = null;
  let bestDist = Infinity;
  for (let c = cMin; c <= cMax; c++) {
    const cx = colX(c);
    for (let i = 0; i < HOLE_ROWS.length; i++) {
      const hr = HOLE_ROWS[i];
      const p = project(cx, hr.y, 0.015);
      const d = Math.hypot(p.sx - mx, p.sy - my);
      const thresh = Math.max(6, p.scale * 0.45);
      if (d <= thresh && d < bestDist) {
        bestDist = d;
        best = {
          col: c,
          row: hr.row,
          y: hr.y,
          isRail: hr.isRail,
          strip: stripIdOf(c, hr.row),
          sx: p.sx,
          sy: p.sy,
          scale: p.scale
        };
      }
    }
  }
  return best;
}

function project(x, y, z) {
  const cy = Math.cos(cam.yaw), sy = Math.sin(cam.yaw);
  const cp = Math.cos(cam.pitch), sp = Math.sin(cam.pitch);
  const x1 = x * cy - y * sy;
  const y1 = x * sy + y * cy;
  const y2 = y1 * sp - z * cp;
  const near = y1 * cp + z * sp;
  const camDist = 40 - near * 0.40;
  const scale = (40 / Math.max(14, camDist)) * 22.8 * cam.zoom;
  const w = canvas.clientWidth, h = canvas.clientHeight;
  return {
    sx: w * 0.52 + cam.panX + x1 * scale,
    sy: h * 0.54 + cam.panY + y2 * scale,
    depth: 48 - near,
    scale: scale
  };
}

function projectShadow(x, y, z) {
  const h = Math.max(0, z);
  return project(x + h * 0.17, y + h * 0.21, 0.02);
}

let passes = [[], [], [], []];
function pushPass(pIdx, depth, fn) { passes[pIdx].push({ depth, fn }); }

function polyPath(pts) {
  ctx.beginPath();
  pts.forEach((p, i) => i === 0 ? ctx.moveTo(p.sx, p.sy) : ctx.lineTo(p.sx, p.sy));
  ctx.closePath();
}

function addBox(passIdx, x0, x1, y0, y1, z0, z1, colors, alpha = 1.0) {
  const V = [
    [x0,y0,z0],[x1,y0,z0],[x1,y1,z0],[x0,y1,z0],
    [x0,y0,z1],[x1,y0,z1],[x1,y1,z1],[x0,y1,z1]
  ];
  const P = V.map(v => project(v[0], v[1], v[2]));
  const faces = [
    { idx: [4,7,6,5], col: colors.top   },
    { idx: [3,2,6,7], col: colors.front },
    { idx: [1,0,4,5], col: colors.back  },
    { idx: [0,3,7,4], col: colors.left  },
    { idx: [2,1,5,6], col: colors.right }
  ];
  faces.forEach(f => {
    if (!f.col) return;
    const pts = f.idx.map(i => P[i]);
    const area = (pts[1].sx - pts[0].sx) * (pts[2].sy - pts[0].sy) - (pts[1].sy - pts[0].sy) * (pts[2].sx - pts[0].sx);
    if (area > 0) return;
    const d = (pts[0].depth + pts[1].depth + pts[2].depth + pts[3].depth) * 0.25;
    pushPass(passIdx, d, () => {
      ctx.save();
      ctx.globalAlpha = alpha;
      polyPath(pts);
      ctx.fillStyle = f.col;
      ctx.fill();
      if (colors.stroke) { ctx.strokeStyle = colors.stroke; ctx.lineWidth = 0.75; ctx.stroke(); }
      ctx.restore();
    });
  });
}

function addTube3D(points3D, radiusMm, color, stepGroup, opts = {}) {
  const dim = !renderGhostMode && (activeStep !== 0 && stepGroup && activeStep !== stepGroup);
  const glow = !renderGhostMode && (activeStep !== 0 && stepGroup && activeStep === stepGroup);
  const alpha = (dim ? 0.14 : (opts.alpha || 1.0)) * (renderGhostMode ? 0.42 : 1.0);
  const xMinBoard = colX(MODEL.colMin || 12) - 1.2;

  for (let i = 0; i < points3D.length - 1; i++) {
    const a = points3D[i], b = points3D[i + 1];
    const pa = project(a[0], a[1], a[2]);
    const pb = project(b[0], b[1], b[2]);
    const midZ = (a[2] + b[2]) * 0.5;

    if (!dim && !renderGhostMode && midZ > 0.2 && !opts.noShadow && a[0] > xMinBoard) {
      const sa = projectShadow(a[0], a[1], a[2]);
      const sb = projectShadow(b[0], b[1], b[2]);
      pushPass(1, sa.depth - 0.1, () => {
        ctx.save();
        ctx.strokeStyle = 'rgba(15, 23, 42, 0.20)';
        ctx.lineWidth = Math.max(1.4, radiusMm * sa.scale * 1.55);
        ctx.lineCap = 'round';
        ctx.beginPath(); ctx.moveTo(sa.sx, sa.sy); ctx.lineTo(sb.sx, sb.sy); ctx.stroke();
        ctx.restore();
      });
    }

    const d = (pa.depth + pb.depth) * 0.5 + (opts.depthOffset || 0);
    const isGhostSeg = renderGhostMode;
    pushPass(2, d, () => {
      ctx.save();
      ctx.globalAlpha = alpha;
      const w = Math.max(1.35, radiusMm * ((pa.scale + pb.scale) * 0.5) * 1.92);
      ctx.lineCap = opts.butt ? 'butt' : 'round';
      if (isGhostSeg) { ctx.shadowColor = '#38bdf8'; ctx.shadowBlur = 12; }
      else if (glow) { ctx.shadowColor = '#fde047'; ctx.shadowBlur = 10; }
      else if (opts.glowColor) { ctx.shadowColor = opts.glowColor; ctx.shadowBlur = 14; }
      if (opts.outline !== 'transparent') {
        ctx.strokeStyle = isGhostSeg ? 'rgba(56,189,248,0.85)' : (opts.outline || 'rgba(15,23,42,0.55)');
        ctx.lineWidth = w + 1.15;
        ctx.beginPath(); ctx.moveTo(pa.sx, pa.sy); ctx.lineTo(pb.sx, pb.sy); ctx.stroke();
      }
      ctx.strokeStyle = color;
      ctx.lineWidth = w;
      ctx.beginPath(); ctx.moveTo(pa.sx, pa.sy); ctx.lineTo(pb.sx, pb.sy); ctx.stroke();

      if (!opts.noHighlight && w > 3.0) {
        ctx.shadowBlur = 0;
        ctx.strokeStyle = 'rgba(255,255,255,0.40)';
        ctx.lineWidth = w * 0.25;
        ctx.beginPath();
        ctx.moveTo(pa.sx - 0.5, pa.sy - 0.7);
        ctx.lineTo(pb.sx - 0.5, pb.sy - 0.7);
        ctx.stroke();
      }
      ctx.restore();
    });
  }
}

function addLabel3D(passIdx, x, y, z, text, color, fontSize = 9.5, bg = null, stepGroup = 0) {
  if (!text) return;
  if (labelOverride && bg && text !== '+') { bg = labelOverride.bg; color = labelOverride.fg; }
  const isGhostLbl = renderGhostMode;
  const labelText = (isGhostLbl && text !== '+') ? ('👻参考: ' + text) : text;
  const dim = !isGhostLbl && (activeStep !== 0 && stepGroup !== 0 && activeStep !== stepGroup);
  const baseAlpha = dim ? 0.14 : (isGhostLbl ? 0.84 : 0.98);
  const p = project(x, y, z);
  if (passIdx === 3 && bg && avoidLabels) {
    ctx.save();
    ctx.font = `bold ${fontSize}px "Microsoft YaHei", monospace`;
    const tw = ctx.measureText(labelText).width + 9;
    ctx.restore();
    labelQueue.push({
      ox: p.sx, oy: p.sy, sx: p.sx, sy: p.sy,
      tw, th: fontSize * 1.38, depth: p.depth,
      text: labelText, color, fontSize, bg, stepGroup, dim, alpha: baseAlpha, ghost: isGhostLbl
    });
    return;
  }
  pushPass(passIdx, p.depth, () => {
    ctx.save();
    ctx.globalAlpha = baseAlpha;
    ctx.font = `bold ${fontSize}px "Microsoft YaHei", monospace`;
    ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
    if (bg) {
      const tw = ctx.measureText(labelText).width + 9;
      ctx.fillStyle = bg;
      ctx.strokeStyle = isGhostLbl ? '#38bdf8' : ((activeStep !== 0 && activeStep === stepGroup) ? '#fde047' : 'rgba(100,116,139,0.55)');
      ctx.lineWidth = (isGhostLbl || (activeStep !== 0 && activeStep === stepGroup)) ? 1.6 : 0.8;
      ctx.beginPath(); ctx.roundRect(p.sx - tw * 0.5, p.sy - fontSize * 0.68, tw, fontSize * 1.36, 3.5);
      ctx.fill(); ctx.stroke();
    }
    ctx.fillStyle = color;
    ctx.fillText(labelText, p.sx, p.sy);
    ctx.restore();
  });
}

function drawResolvedLabels() {
  if (!labelQueue.length) return;
  const w = canvas.clientWidth, h = canvas.clientHeight;
  const vis = labelQueue.filter(l => !l.dim);
  // 2D 屏幕空间防重叠斥力避让（6轮平滑错开，保留清晰可读性）
  for (let it = 0; it < 6; it++) {
    for (let i = 0; i < vis.length; i++) {
      for (let j = i + 1; j < vis.length; j++) {
        const a = vis[i], b = vis[j];
        const dx = b.sx - a.sx, dy = b.sy - a.sy;
        const minX = (a.tw + b.tw) * 0.5 + 3;
        const minY = (a.th + b.th) * 0.5 + 2.5;
        if (Math.abs(dx) < minX && Math.abs(dy) < minY) {
          const pushY = (minY - Math.abs(dy)) * 0.54;
          const dir = dy >= 0 ? 1 : -1;
          a.sy -= dir * pushY;
          b.sy += dir * pushY;
          if (Math.abs(dx) < minX * 0.65) {
            const pushX = (minX * 0.25) * (dx >= 0 ? 1 : -1) * 0.12;
            a.sx -= pushX; b.sx += pushX;
          }
        }
      }
    }
    vis.forEach(l => {
      l.sx = Math.max(l.tw * 0.5 + 8, Math.min(w - l.tw * 0.5 - 8, l.sx));
      l.sy = Math.max(36, Math.min(h - 14, l.sy));
    });
  }
  labelQueue.sort((a, b) => b.depth - a.depth);
  labelQueue.forEach(l => {
    ctx.save();
    ctx.globalAlpha = l.alpha != null ? l.alpha : (l.dim ? 0.14 : 0.98);
    const dist = Math.hypot(l.sx - l.ox, l.sy - l.oy);
    if (!l.dim && dist > 10) {
      ctx.strokeStyle = l.ghost ? 'rgba(56,189,248,0.68)' : 'rgba(148,163,184,0.52)';
      ctx.lineWidth = 1.0;
      ctx.beginPath(); ctx.moveTo(l.ox, l.oy); ctx.lineTo(l.sx, l.sy); ctx.stroke();
      ctx.fillStyle = l.ghost ? '#38bdf8' : '#fde047';
      ctx.beginPath(); ctx.arc(l.ox, l.oy, 2.0, 0, Math.PI * 2); ctx.fill();
    }
    ctx.font = `bold ${l.fontSize}px "Microsoft YaHei", monospace`;
    ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
    ctx.fillStyle = l.bg;
    ctx.strokeStyle = l.ghost ? '#38bdf8' : ((activeStep !== 0 && activeStep === l.stepGroup) ? '#fde047' : 'rgba(100,116,139,0.55)');
    ctx.lineWidth = (l.ghost || (activeStep !== 0 && activeStep === l.stepGroup)) ? 1.6 : 0.8;
    ctx.beginPath(); ctx.roundRect(l.sx - l.tw * 0.5, l.sy - l.th * 0.5, l.tw, l.th, 3.5);
    ctx.fill(); ctx.stroke();
    ctx.fillStyle = l.color;
    ctx.fillText(l.text, l.sx, l.sy);
    ctx.restore();
  });
}

function addJumper(x1, y1, z1, x2, y2, z2, archZ, color, step) {
  addTube3D([[x1, y1, z1], [x1, y1, z1 + 0.45]], 0.10, '#e2e8f0', step, { noShadow: true });
  addTube3D([[x2, y2, z2], [x2, y2, z2 + 0.45]], 0.10, '#e2e8f0', step, { noShadow: true });
  const pts = [];
  for (let i = 0; i <= 16; i++) {
    const t = i / 16;
    const st = t * t * (3 - 2 * t);
    pts.push([
      x1 + (x2 - x1) * st,
      y1 + (y2 - y1) * st,
      (z1 + 0.4) * (1 - t) + (z2 + 0.4) * t + Math.sin(Math.PI * t) * archZ
    ]);
  }
  addTube3D(pts, 0.20, color, step);
}

// 1. 色环电阻 3D
function addResistor(x1, y1, x2, y2, z, bodyCol, bands, label, step, lz = 0.85) {
  const dx = x2 - x1, dy = y2 - y1;
  const len = Math.hypot(dx, dy) || 1;
  const ux = dx / len, uy = dy / len;
  const bLen = Math.min(2.05, len * 0.58);
  const cx = (x1 + x2) * 0.5, cy = (y1 + y2) * 0.5;
  const bx1 = cx - ux * bLen * 0.5, by1 = cy - uy * bLen * 0.5;
  const bx2 = cx + ux * bLen * 0.5, by2 = cy + uy * bLen * 0.5;

  addTube3D([[x1, y1, 0], [x1, y1, z], [bx1, by1, z]], 0.09, '#cbd5e1', step);
  addTube3D([[bx2, by2, z], [x2, y2, z], [x2, y2, 0]], 0.09, '#cbd5e1', step);
  for (let i = 0; i < 6; i++) {
    const t0 = i / 6, t1 = (i + 1) / 6;
    addTube3D([
      [bx1 + (bx2 - bx1) * t0, by1 + (by2 - by1) * t0, z],
      [bx1 + (bx2 - bx1) * t1, by1 + (by2 - by1) * t1, z]
    ], 0.39, bodyCol, step, { butt: true });
  }
  (bands || ['#78350f','#111827','#ea580c','#d97706']).forEach((bc, idx) => {
    const t = 0.18 + idx * 0.21;
    addTube3D([
      [bx1 + (bx2 - bx1) * (t - 0.035), by1 + (by2 - by1) * (t - 0.035), z],
      [bx1 + (bx2 - bx1) * (t + 0.035), by1 + (by2 - by1) * (t + 0.035), z]
    ], 0.41, bc, step, { butt: true, noShadow: true, noHighlight: true, outline: 'transparent', depthOffset: -0.04 });
  });
  if (label) addLabel3D(3, cx, cy, z + lz, label, '#f8fafc', 9.5, 'rgba(15,23,42,0.92)', step);
}

// 2. 无极性瓷片/独石电容 3D
function addCeramicCap(x1, y1, x2, y2, z, label, step, lz = 0.9) {
  const cx = (x1 + x2) * 0.5, cy = (y1 + y2) * 0.5;
  const dx = x2 - x1, dy = y2 - y1;
  const len = Math.hypot(dx, dy) || 1;
  const ux = dx / len, uy = dy / len;
  const span = Math.min(0.9, len * 0.36);
  const lx1 = cx - ux * span * 0.5, ly1 = cy - uy * span * 0.5;
  const lx2 = cx + ux * span * 0.5, ly2 = cy + uy * span * 0.5;
  addTube3D([[x1, y1, 0], [x1, y1, z - 0.35], [lx1, ly1, z - 0.1]], 0.085, '#cbd5e1', step);
  addTube3D([[x2, y2, 0], [x2, y2, z - 0.35], [lx2, ly2, z - 0.1]], 0.085, '#cbd5e1', step);
  addTube3D([[lx1, ly1, z + 0.1], [lx2, ly2, z + 0.1]], 0.52, '#f59e0b', step);
  if (label) addLabel3D(3, cx, cy, z + lz, label, '#fef3c7', 9.5, 'rgba(146,64,14,0.94)', step);
}

// 3. 极性铝电解电容 3D
function addElecCap(xPos, yPos, xNeg, yNeg, zBase, rad, height, label, step) {
  const cx = (xPos + xNeg) * 0.5, cy = (yPos + yNeg) * 0.5;
  addTube3D([[xPos, yPos, 0], [xPos, yPos, zBase * 0.65], [cx - (cx - xPos)*0.25, cy - (cy - yPos)*0.25, zBase]], 0.095, '#fde047', step);
  addTube3D([[xNeg, yNeg, 0], [xNeg, yNeg, zBase * 0.65], [cx - (cx - xNeg)*0.25, cy - (cy - yNeg)*0.25, zBase]], 0.095, '#cbd5e1', step);
  const segs = 5;
  for (let i = 0; i < segs; i++) {
    const z0 = zBase + (height * i) / segs, z1 = zBase + (height * (i + 1)) / segs;
    addTube3D([[cx, cy, z0], [cx, cy, z1]], rad, '#1e3a8a', step, { butt: true });
  }
  const vx = xNeg - cx, vy = yNeg - cy;
  const vl = Math.hypot(vx, vy) || 1;
  const sx = cx + (vx / vl) * rad * 0.72, sy = cy + (vy / vl) * rad * 0.72;
  addTube3D([[sx, sy, zBase + 0.15], [sx, sy, zBase + height - 0.15]], rad * 0.28, '#e2e8f0', step, { butt: true, noShadow: true, outline: 'transparent', depthOffset: -0.08 });
  addTube3D([[cx, cy, zBase + height], [cx, cy, zBase + height + 0.12]], rad * 0.92, '#cbd5e1', step, { butt: true, noShadow: true });
  addLabel3D(3, xPos, yPos, 0.55, '+', '#fde047', 10, 'rgba(185,28,28,0.88)', step);
  if (label) addLabel3D(3, cx, cy, zBase + height + 0.75, label, '#dbeafe', 9.5, 'rgba(30,58,138,0.94)', step);
}

// 4. 二极管 3D
function addDiode(xAnode, yAnode, xCath, yCath, z, label, step) {
  const dx = xCath - xAnode, dy = yCath - yAnode;
  const len = Math.hypot(dx, dy) || 1;
  const ux = dx / len, uy = dy / len;
  const bLen = Math.min(1.65, len * 0.55);
  const cx = (xAnode + xCath) * 0.5, cy = (yAnode + yCath) * 0.5;
  const bx1 = cx - ux * bLen * 0.5, by1 = cy - uy * bLen * 0.5;
  const bx2 = cx + ux * bLen * 0.5, by2 = cy + uy * bLen * 0.5;

  addTube3D([[xAnode, yAnode, 0], [xAnode, yAnode, z], [bx1, by1, z]], 0.09, '#cbd5e1', step);
  addTube3D([[bx2, by2, z], [xCath, yCath, z], [xCath, yCath, 0]], 0.09, '#cbd5e1', step);
  addTube3D([[bx1, by1, z], [bx2, by2, z]], 0.36, '#111827', step, { butt: true });
  const rx1 = bx1 + (bx2 - bx1) * 0.72, ry1 = by1 + (by2 - by1) * 0.72;
  const rx2 = bx1 + (bx2 - bx1) * 0.90, ry2 = by1 + (by2 - by1) * 0.90;
  addTube3D([[rx1, ry1, z], [rx2, ry2, z]], 0.38, '#f8fafc', step, { butt: true, noShadow: true, outline: 'transparent', depthOffset: -0.06 });
  if (label) addLabel3D(3, cx, cy, z + 0.80, label, '#f8fafc', 9, 'rgba(15,23,42,0.9)', step);
}

// 5. 发光二极管 LED 3D（彩色发光圆顶 + 正极长脚标记）
function addLED(xA, yA, xK, yK, zBase, ledColor, label, step) {
  const cx = (xA + xK) * 0.5, cy = (yA + yK) * 0.5;
  const col = ledColor || '#ef4444';
  addTube3D([[xA, yA, 0], [xA, yA, zBase * 0.7], [cx - (cx - xA)*0.22, cy - (cy - yA)*0.22, zBase]], 0.095, '#fde047', step);
  addTube3D([[xK, yK, 0], [xK, yK, zBase * 0.7], [cx - (cx - xK)*0.22, cy - (cy - yK)*0.22, zBase]], 0.095, '#cbd5e1', step);
  // 底座凸缘
  addTube3D([[cx, cy, zBase], [cx, cy, zBase + 0.22]], 0.54, col, step, { butt: true });
  // 发光透明圆柱+圆顶
  addTube3D([[cx, cy, zBase + 0.22], [cx, cy, zBase + 1.25]], 0.46, col, step, { glowColor: col });
  addTube3D([[cx, cy, zBase + 1.25], [cx, cy, zBase + 1.48]], 0.34, '#ffffff', step, { noShadow: true, alpha: 0.75, outline: 'transparent' });
  addLabel3D(3, xA, yA, 0.55, '+', '#fde047', 10, 'rgba(185,28,28,0.88)', step);
  if (label) addLabel3D(3, cx, cy, zBase + 2.15, label, '#fef2f2', 9.5, 'rgba(127,29,29,0.92)', step);
}

// 6. TO-92 三脚管 3D
function addTO92(c1, c2, c3, rowY, title, pinLabels, step) {
  const x1 = colX(c1), x2 = colX(c2), x3 = colX(c3);
  const dim = (activeStep !== 0 && activeStep !== step);
  addTube3D([[x1, rowY, 0], [x1, rowY, 0.85], [x2 - 0.42, rowY, 1.45]], 0.095, '#cbd5e1', step);
  addTube3D([[x2, rowY, 0], [x2, rowY, 1.45]], 0.095, '#cbd5e1', step);
  addTube3D([[x3, rowY, 0], [x3, rowY, 0.85], [x2 + 0.42, rowY, 1.45]], 0.095, '#cbd5e1', step);
  addBox(2, x2 - 0.62, x2 + 0.62, rowY - 0.48, rowY + 0.36, 1.40, 2.75, {
    top: '#1f2937', front: '#334155', back: '#0f172a', left: '#1e293b', right: '#0f172a', stroke: '#94a3b8'
  }, dim ? 0.16 : 1.0);
  addLabel3D(3, x2, rowY + 0.42, 2.15, title, '#fde047', 9.5, 'rgba(15,23,42,0.88)', step);
  if (pinLabels) {
    addLabel3D(3, x1 - 0.25, rowY + 0.45, 0.72, pinLabels[0], '#bbf7d0', 8.5, 'rgba(21,128,61,0.9)', step);
    addLabel3D(3, x2,        rowY + 0.65, 1.10, pinLabels[1], '#fed7aa', 8.5, 'rgba(194,65,12,0.9)', step);
    addLabel3D(3, x3 + 0.25, rowY + 0.45, 0.72, pinLabels[2], '#fef08a', 8.5, 'rgba(161,98,7,0.9)', step);
  }
}

// 7. 3296 精密电位器 3D
function addPot3D(c1, c2, c3, rowY, label, step) {
  const x1 = colX(c1), x2 = colX(c2), x3 = colX(c3);
  const dim = (activeStep !== 0 && activeStep !== step);
  [x1, x2, x3].forEach(px => addTube3D([[px, rowY, 0], [px, rowY, 0.9]], 0.095, '#cbd5e1', step));
  addBox(2, x1 - 0.38, x3 + 0.38, rowY - 0.45, rowY + 0.45, 0.85, 2.55, {
    top: '#2563eb', front: '#1d4ed8', back: '#1e40af', left: '#1e40af', right: '#1e3a8a', stroke: '#93c5fd'
  }, dim ? 0.16 : 1.0);
  addTube3D([[x3 + 0.1, rowY - 0.15, 2.55], [x3 + 0.1, rowY - 0.15, 2.80]], 0.22, '#facc15', step, { noShadow: true });
  addLabel3D(3, x2, rowY, 3.15, label, '#eff6ff', 9.5, 'rgba(29,78,216,0.94)', step);
}

// 8. 轻触按键开关 3D
function addButton3D(c1, c2, y1, y2, label, step) {
  const x1 = colX(c1), x2 = colX(c2);
  const dim = (activeStep !== 0 && activeStep !== step);
  [[x1, y1], [x1, y2], [x2, y1], [x2, y2]].forEach(([px, py]) => {
    addTube3D([[px, py, 0], [px, py, 0.55]], 0.10, '#cbd5e1', step, { noShadow: true });
  });
  const cx = (x1 + x2) * 0.5, cy = (y1 + y2) * 0.5;
  addBox(2, Math.min(x1,x2) - 0.18, Math.max(x1,x2) + 0.18, Math.min(y1,y2) - 0.18, Math.max(y1,y2) + 0.18, 0.45, 1.20, {
    top: '#cbd5e1', front: '#475569', back: '#334155', left: '#64748b', right: '#475569', stroke: '#94a3b8'
  }, dim ? 0.16 : 1.0);
  addTube3D([[cx, cy, 1.20], [cx, cy, 1.75]], 0.48, '#dc2626', step);
  if (label) addLabel3D(3, cx, cy, 2.35, label, '#f8fafc', 9.0, 'rgba(15,23,42,0.92)', step);
}

// 9. 金属圆帽三脚双向稳压管 2DW231
function add2DW231(x1, y1, x2, y2, z, step) {
  const cx = (x1 + x2) * 0.5, cy = (y1 + y2) * 0.5;
  addTube3D([[x1, y1, 0], [x1, y1, z], [cx - 0.28, cy, z + 0.4]], 0.095, '#e2e8f0', step);
  addTube3D([[x2, y2, 0], [x2, y2, z], [cx + 0.28, cy, z + 0.4]], 0.095, '#e2e8f0', step);
  addTube3D([[cx, cy + 0.28, z + 0.4], [cx, cy + 0.95, z + 0.25]], 0.09, '#f87171', step, { noShadow: true });
  addTube3D([[cx, cy, z + 0.4], [cx, cy, z + 1.55]], 0.62, '#94a3b8', step, { butt: true });
  addTube3D([[cx, cy, z + 1.55], [cx, cy, z + 1.65]], 0.54, '#e2e8f0', step, { butt: true, noShadow: true });
  addLabel3D(3, cx, cy, z + 2.25, '2DW231(两脚双向稳压/第3脚悬空)', '#fef08a', 9, 'rgba(15,23,42,0.92)', step);
}

// 10. DIP 芯片
function addDIP(colStart, pinsPerSide, name, badges, step) {
  const cEnd = colStart + pinsPerSide - 1;
  const dim = (activeStep !== 0 && activeStep !== step);
  addBox(2, colX(colStart) - 0.42, colX(cEnd) + 0.42, -0.82, 0.82, 0.50, 1.55, {
    top: '#1e293b', front: '#0f172a', back: '#0f172a', left: '#334155', right: '#0f172a', stroke: '#64748b'
  }, dim ? 0.16 : 1.0);
  addLabel3D(3, colX(colStart) - 0.12, 0, 1.68, '⊂', '#fbbf24', 12, null, step);
  addLabel3D(3, (colX(colStart) + colX(cEnd)) * 0.5 + 0.15, 0, 1.68, name, '#f8fafc', 11, null, step);
  for (let i = 0; i < pinsPerSide; i++) {
    const px = colX(colStart + i);
    addTube3D([[px, -0.82, 1.05], [px, -1.2, 0.95], [px, -1.2, 0]], 0.095, '#cbd5e1', step, { noShadow: true });
    addTube3D([[px,  0.82, 1.05], [px,  1.2, 0.95], [px,  1.2, 0]], 0.095, '#cbd5e1', step, { noShadow: true });
  }
  (badges || []).forEach(b => {
    addLabel3D(3, colX(b.c) + (b.dx || 0), b.up ? -1.62 : 1.65 + (b.dy || 0), b.z || 1.32, b.t, b.fg || '#f8fafc', 8.5, b.bg || 'rgba(15,23,42,0.9)', step);
  });
}

function addTestPost(c, y, hZ, col, label, step) {
  const x = colX(c);
  addTube3D([[x, y, 0], [x, y, hZ * 0.62]], 0.19, col, step);
  addTube3D([[x, y, hZ * 0.62], [x, y, hZ], [x + 0.26, y, hZ]], 0.12, '#fbbf24', step);
  if (label) addLabel3D(3, x, y, hZ + 0.58, label, '#fef08a', 8.8, 'rgba(15,23,42,0.9)', step);
}

function addScopeProbe(bncX, bncY, bncZ, tipC, tipY, tipZ, gndC, ringCol, chName, step) {
  const tipX = colX(tipC), gndX = colX(gndC), gndY = railY.agndBot, gndZ = 1.65;
  const hx0 = tipX - 2.1, hy0 = tipY + 0.35, hz0 = tipZ + 1.35;
  const hx1 = tipX - 0.5, hy1 = tipY + 0.08, hz1 = tipZ + 0.28;
  const cPts = [];
  for (let i = 0; i <= 12; i++) {
    const t = i / 12, st = t * t * (3 - 2 * t);
    cPts.push([bncX + (hx0 - bncX) * st, bncY + (hy0 - bncY) * st, bncZ * (1 - t) + hz0 * t + Math.sin(Math.PI * t) * 1.3]);
  }
  addTube3D(cPts, 0.18, '#334155', step);
  addTube3D([[hx0, hy0, hz0], [hx1, hy1, hz1]], 0.32, '#64748b', step);
  addTube3D([[hx1, hy1, hz1], [tipX, tipY, tipZ]], 0.15, ringCol, step);
  addLabel3D(3, (hx0 + hx1) * 0.5, (hy0 + hy1) * 0.5, (hz0 + hz1) * 0.5 + 0.62, chName, '#0f172a', 8.8, ringCol, step);

  const gx0 = (hx0 + hx1) * 0.5, gy0 = (hy0 + hy1) * 0.5, gz0 = (hz0 + hz1) * 0.5;
  const gPts = [];
  for (let i = 0; i <= 10; i++) {
    const t = i / 10;
    gPts.push([gx0 + (gndX - gx0) * t, gy0 + (gndY - gy0) * t, gz0 * (1 - t) + gndZ * t + Math.sin(Math.PI * t) * 0.5]);
  }
  addTube3D(gPts, 0.13, '#1e293b', step);
}

const KIND_CN = {
  res: '电阻', ccap: '无极性电容', ecap: '电解电容', diode: '二极管', led: '发光二极管',
  dip: '集成芯片', to92: '三脚管', pot: '电位器', button: '轻触按键', '2dw': '双向稳压管', wire: '跳线'
};

function fmtOhm(v) {
  if (!v) return '';
  const s = String(v).trim();
  return /[ΩRr]$/.test(s) ? s.replace(/[Rr]$/, 'Ω') : s + 'Ω';
}

// 从元件提取“数值”（板上默认只显示它）
function compValue(it) {
  if (it.kind === 'res' && it.value) return fmtOhm(it.value);
  if (it.kind === 'dip' || it.kind === 'to92') return it.name || '';
  if (it.kind === '2dw') return '2DW231';
  const src = String(it.label || '');
  const m = src.match(/\d+(?:\.\d+)?\s*(?:[pnuμmkKM])?\s*(?:F|Ω|H)/);
  if (m) return m[0].replace(/\s+/g, '').replace('uF', 'μF');
  const part = src.match(/\b\d?N\d{3,4}[A-Z]?\b/);
  if (part) return part[0];
  return '';
}

// 元件名称（位号 + 中文类型），悬停时显示
function compName(it) {
  const ref = it.ref || it.id || String(it.label || '').split(/[\s(（]/)[0] || '';
  return ref;
}
function compRole(it) {
  const m = String(it.label || '').match(/[(（]([^)）]+)[)）]/);
  return m ? m[1] : '';
}

function registerHitSeg(a, b, rWorld) {
  if (renderGhostMode || curItemIdx < 0) return;
  const pa = project(a[0], a[1], a[2]), pb = project(b[0], b[1], b[2]);
  hitShapes.push({
    idx: curItemIdx,
    ax: pa.sx, ay: pa.sy, bx: pb.sx, by: pb.sy,
    r: Math.max(7, rWorld * (pa.scale + pb.scale) * 0.5),
    depth: Math.min(pa.depth, pb.depth)
  });
}

function registerItemHit(it, resolveY) {
  const k = it.kind;
  if (k === 'res' || k === 'ccap' || k === 'diode') {
    const z = it.z || (k === 'ccap' ? 1.85 : 1.75);
    registerHitSeg([colX(it.c1 ?? it.cA), resolveY(it.y1 ?? it.yA), z], [colX(it.c2 ?? it.cK), resolveY(it.y2 ?? it.yK), z], 0.55);
  } else if (k === 'ecap' || k === 'led') {
    const xa = colX(it.cPos ?? it.cA), ya = resolveY(it.yPos ?? it.yA);
    const xb = colX(it.cNeg ?? it.cK), yb = resolveY(it.yNeg ?? it.yK);
    const cx = (xa + xb) * 0.5, cy = (ya + yb) * 0.5;
    const z0 = it.z || (k === 'led' ? 1.15 : 0.9), h = k === 'led' ? 1.5 : (it.h || 1.55);
    registerHitSeg([cx, cy, z0], [cx, cy, z0 + h], (it.r || 0.48) + 0.15);
  } else if (k === 'dip') {
    const n = it.n || 4;
    registerHitSeg([colX(it.c) - 0.3, 0, 1.05], [colX(it.c + n - 1) + 0.3, 0, 1.05], 0.85);
  } else if (k === 'to92') {
    registerHitSeg([colX(it.c2), it.y, 1.4], [colX(it.c2), it.y, 2.75], 0.7);
  } else if (k === 'pot') {
    registerHitSeg([colX(it.c1), it.y, 1.7], [colX(it.c3), it.y, 1.7], 0.6);
  } else if (k === 'button') {
    const y1 = resolveY(it.y1), y2 = resolveY(it.y2);
    registerHitSeg([colX(it.c1), (y1 + y2) * 0.5, 1.2], [colX(it.c2), (y1 + y2) * 0.5, 1.2], 0.6);
  } else if (k === '2dw') {
    const cx = (colX(it.c1) + colX(it.c2)) * 0.5, cy = (resolveY(it.y1) + resolveY(it.y2)) * 0.5, z = it.z || 1.2;
    registerHitSeg([cx, cy, z + 0.4], [cx, cy, z + 1.6], 0.7);
  }
}

function pickComponent(clientX, clientY) {
  const rect = canvas.getBoundingClientRect();
  const mx = clientX - rect.left, my = clientY - rect.top;
  let best = -1, bestDepth = Infinity;
  hitShapes.forEach(h => {
    const vx = h.bx - h.ax, vy = h.by - h.ay;
    const L2 = vx * vx + vy * vy;
    let t = L2 > 0 ? ((mx - h.ax) * vx + (my - h.ay) * vy) / L2 : 0;
    t = Math.max(0, Math.min(1, t));
    const d = Math.hypot(mx - (h.ax + vx * t), my - (h.ay + vy * t));
    if (d <= h.r && h.depth < bestDepth) { bestDepth = h.depth; best = h.idx; }
  });
  return best;
}

function drawSelectionHighlight() {
  [[selectedIdx, '#fde047', 3.0], [hoverIdx !== selectedIdx ? hoverIdx : -1, '#38bdf8', 2.0]].forEach(([idx, col, lw]) => {
    if (idx < 0) return;
    hitShapes.filter(h => h.idx === idx).forEach(h => {
      ctx.save();
      ctx.strokeStyle = col; ctx.globalAlpha = 0.85; ctx.lineWidth = lw;
      ctx.shadowColor = col; ctx.shadowBlur = 10; ctx.setLineDash([5, 4]);
      ctx.lineCap = 'round';
      const ang = Math.atan2(h.by - h.ay, h.bx - h.ax);
      const nx = -Math.sin(ang) * h.r, ny = Math.cos(ang) * h.r;
      ctx.beginPath();
      ctx.moveTo(h.ax + nx, h.ay + ny); ctx.lineTo(h.bx + nx, h.by + ny);
      ctx.arc(h.bx, h.by, h.r, ang + Math.PI / 2, ang - Math.PI / 2, true);
      ctx.lineTo(h.ax - nx, h.ay - ny);
      ctx.arc(h.ax, h.ay, h.r, ang - Math.PI / 2, ang + Math.PI / 2, true);
      ctx.closePath(); ctx.stroke();
      ctx.restore();
    });
  });
}

function renderComponentItem(it, resolveY) {
  const full = labelMode === 'full';
  const sel = curItemIdx >= 0 && curItemIdx === selectedIdx;
  const lab = full ? it.label : compValue(it);
  labelOverride = full ? null : (sel ? { bg: 'rgba(37,99,235,0.95)', fg: '#ffffff' } : { bg: 'rgba(15,23,42,0.86)', fg: '#e2e8f0' });
  if (it.kind === 'dip') addDIP(it.c, it.n, it.name, (full || sel) ? it.badges : null, it.s);
  else if (it.kind === 'to92') addTO92(it.c1, it.c2, it.c3, it.y, it.name, (full || sel) ? it.pins : null, it.s);
  else if (it.kind === 'pot') addPot3D(it.c1, it.c2, it.c3, it.y, lab, it.s);
  else if (it.kind === 'button') addButton3D(it.c1, it.c2, resolveY(it.y1), resolveY(it.y2), full ? it.label : '', it.s);
  else if (it.kind === '2dw') add2DW231(colX(it.c1), resolveY(it.y1), colX(it.c2), resolveY(it.y2), it.z || 1.2, it.s);
  else if (it.kind === 'wire') addJumper(colX(it.c1), resolveY(it.y1), 0, colX(it.c2), resolveY(it.y2), 0, it.arch || 1.5, it.col || '#38bdf8', it.s);
  else if (it.kind === 'res') addResistor(colX(it.c1), resolveY(it.y1), colX(it.c2), resolveY(it.y2), it.z || 1.75, it.col || '#e5c99b', it.bands, lab, it.s, it.lz || 0.85);
  else if (it.kind === 'ccap') addCeramicCap(colX(it.c1), resolveY(it.y1), colX(it.c2), resolveY(it.y2), it.z || 1.85, lab, it.s, it.lz || 0.88);
  else if (it.kind === 'ecap') addElecCap(colX(it.cPos), resolveY(it.yPos), colX(it.cNeg), resolveY(it.yNeg), it.z || 0.9, it.r || 0.48, it.h || 1.55, lab, it.s);
  else if (it.kind === 'diode') addDiode(colX(it.cA), resolveY(it.yA), colX(it.cK), resolveY(it.yK), it.z || 1.75, lab, it.s);
  else if (it.kind === 'led') addLED(colX(it.cA), resolveY(it.yA), colX(it.cK), resolveY(it.yK), it.z || 1.15, it.color || '#ef4444', full ? it.label : '', it.s);
  else if (it.kind === 'note') { if (full) addLabel3D(3, colX(it.c), resolveY(it.y), it.z || 0.8, it.t, it.fg || '#fef08a', 9, it.bg || 'rgba(15,23,42,0.88)', it.s); }
  labelOverride = null;
  registerItemHit(it, resolveY);
}

// ---------- 属性栏 ----------
function holeText(col, ySpec) {
  const spec = normalizeRowSpec(ySpec);
  if (!spec) return col + '列';
  if (spec.isRail) return fmtStrip(stripIdOf(col, spec.row));
  return `${col}${spec.row} 孔（${col}${spec.y < 0 ? '列上' : '列下'}）`;
}

function itemPins(it) {
  const k = it.kind;
  if (k === 'res' || k === 'ccap' || k === '2dw' || k === 'wire') return [['端1', it.c1, it.y1], ['端2', it.c2, it.y2]];
  if (k === 'ecap') return [['+ 正极', it.cPos, it.yPos], ['− 负极', it.cNeg, it.yNeg]];
  if (k === 'diode' || k === 'led') return [['A 阳极(+)', it.cA, it.yA], ['K 阴极(−)', it.cK, it.yK]];
  if (k === 'to92' || k === 'pot') {
    const nm = (it.pins && it.pins.length === 3) ? it.pins : (k === 'pot' ? ['1 固定端', '2 滑臂', '3 固定端'] : ['1', '2', '3']);
    return [[nm[0], it.c1, it.y], [nm[1], it.c2, it.y], [nm[2], it.c3, it.y]];
  }
  if (k === 'dip') {
    const n = it.n || 4, out = [];
    for (let p = 1; p <= 2 * n; p++) {
      const col = p <= n ? it.c + p - 1 : it.c + (2 * n - p);
      out.push([String(p), col, p <= n ? 1.2 : -1.2]);
    }
    return out;
  }
  if (k === 'button') return [['左上', it.c1, it.y1], ['左下', it.c1, it.y2], ['右上', it.c2, it.y1], ['右下', it.c2, it.y2]];
  return [];
}

function netOf(it, pinIdx) {
  const curMode = MODEL.modes[modeIdx] || {};
  const comps = (curMode.refNetlist || {}).components || {};
  const spec = comps[it.ref || it.id];
  if (!spec) return '';
  if (Array.isArray(spec)) return '';
  const keyMap = { ecap: ['+', '-'], diode: ['A', 'K'], led: ['A', 'K'] };
  const key = keyMap[it.kind] ? keyMap[it.kind][pinIdx] : String(pinIdx + 1);
  return spec[key] || '';
}

function renderPropPanel() {
  const el = document.getElementById('prop-panel');
  const curMode = MODEL.modes[modeIdx] || {};
  const it = (curMode.items || [])[selectedIdx];
  if (!it) { el.className = 'prop-panel'; el.innerHTML = ''; return; }
  const esc = s => String(s == null ? '' : s).replace(/[&<>]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;' }[c]));
  const name = compName(it), val = compValue(it), role = compRole(it);
  const steps = curMode.steps || [];
  const stepName = (it.s && steps[it.s]) ? steps[it.s].btn : '';
  const comps = (curMode.refNetlist || {}).components || {};
  const spec = comps[it.ref || it.id];
  const rows = [];
  rows.push(['类型', KIND_CN[it.kind] || it.kind]);
  if (val) rows.push(['数值', val]);
  if (role) rows.push(['作用', role]);
  if (it.kind === 'ecap' || it.kind === 'diode' || it.kind === 'led') rows.push(['极性', '<span style="color:#fca5a5">有极性，长脚/阳极接高电位，不可插反</span>']);
  if (stepName) rows.push(['所属步骤', stepName]);
  if (Array.isArray(spec)) rows.push(['两端网络', `<span class="pp-net">${esc(spec[0])}</span> / <span class="pp-net">${esc(spec[1])}</span>`]);

  const badges = {};
  if (it.kind === 'dip') (it.badges || []).forEach(b => {
    const m = String(b.t || '').match(/^(\d+)/);
    if (m) badges[m[1]] = b.t;
  });
  const pins = itemPins(it).map(([pn, col, y], i) => {
    if (it.kind === 'dip' && !badges[pn] && !(spec && spec[pn])) return '';
    const net = (spec && !Array.isArray(spec)) ? (spec[it.kind === 'dip' ? pn : (['ecap','diode','led'].includes(it.kind) ? ['+','-','A','K'][it.kind === 'ecap' ? i : i + 2] : String(i + 1))] || '') : '';
    const label = it.kind === 'dip' ? (badges[pn] || pn + '脚') : pn;
    return `<li><b>${esc(label)}</b> → ${esc(holeText(col, y))}${net ? ` · <span class="pp-net">${esc(net)}</span>` : ''}</li>`;
  }).filter(Boolean).join('');

  el.innerHTML = `
    <div class="pp-grip" title="下滑关闭"></div>
    <div class="pp-head">
      <div><div class="pp-title">${esc(name || KIND_CN[it.kind] || '元件')}</div><div class="pp-type">${esc(it.label || '')}</div></div>
      <button class="pp-close" id="pp-close" title="关闭">✕</button>
    </div>
    ${rows.map(([k, v]) => `<div class="pp-row"><div class="pp-k">${k}</div><div class="pp-v">${k === '极性' || k === '两端网络' ? v : esc(v)}</div></div>`).join('')}
    ${pins ? `<div class="pp-row"><div class="pp-k">引脚插孔</div><div class="pp-v"><ul class="pp-pins">${pins}</ul></div></div>` : ''}`;
  el.className = 'prop-panel show';
  document.getElementById('pp-close').onclick = () => { selectedIdx = -1; renderPropPanel(); requestDraw(); };
}

function setHoverTip(idx, clientX, clientY) {
  const tip = document.getElementById('hover-tip');
  const curMode = MODEL.modes[modeIdx] || {};
  const it = idx >= 0 ? (curMode.items || [])[idx] : null;
  if (!it) { tip.style.display = 'none'; return; }
  const rect = canvas.getBoundingClientRect();
  const role = compRole(it);
  tip.textContent = `${compName(it)} · ${KIND_CN[it.kind] || it.kind}${role ? '（' + role + '）' : ''}`;
  tip.style.display = 'block';
  const x = clientX - rect.left + 14, y = clientY - rect.top - 30;
  tip.style.left = Math.min(x, rect.width - tip.offsetWidth - 6) + 'px';
  tip.style.top = Math.max(4, y) + 'px';
}

function getInstrumentPorts(pX0, pX1) {
  if (instType === 'mydaq') {
    const tx = pX1 - 0.22;
    return {
      vcc: { x: tx, y: -6.2, z0: 0.75, z1: 1.05, rad: 0.22, lx: pX1 - 1.35, ly: -6.2, lz: 1.15 },
      gnd: { x: tx, y: -4.6, z0: 0.75, z1: 1.05, rad: 0.22, lx: pX1 - 1.35, ly: -4.6, lz: 1.15 },
      vee: { x: tx, y: -3.0, z0: 0.75, z1: 1.05, rad: 0.22, lx: pX1 - 1.35, ly: -3.0, lz: 1.15 },
      sig: { x: tx, y: -0.4, z0: 0.75, z1: 1.08, rad: 0.24, portTag: 'AO_0' },
      ch1: { x: tx, y:  2.8, z0: 0.75, z1: 1.08, rad: 0.24, portTag: 'AI_0+' },
      ch2: { x: tx, y:  5.4, z0: 0.75, z1: 1.08, rad: 0.24, portTag: 'AI_1+' }
    };
  }
  if (instType === 'box') {
    const bx = pX1 - 0.95;
    return {
      vcc: { x: pX0 + 1.15, y: -5.6, z0: 0.72, z1: 1.18, rad: 0.28, lx: pX0 + 1.15, ly: -4.75, lz: 1.05 },
      gnd: { x: (pX0 + pX1) * 0.5, y: -5.6, z0: 0.72, z1: 1.18, rad: 0.28, lx: (pX0 + pX1) * 0.5, ly: -4.75, lz: 1.05 },
      vee: { x: pX1 - 1.15, y: -5.6, z0: 0.72, z1: 1.18, rad: 0.28, lx: pX1 - 1.15, ly: -4.75, lz: 1.05 },
      sig: { x: bx, y: -0.6, z0: 0.72, z1: 1.18, rad: 0.30, portTag: '内置信号源' },
      ch1: { x: bx, y:  4.2, z0: 0.72, z1: 1.18, rad: 0.30, portTag: 'CH1测量孔' },
      ch2: { x: bx, y:  7.0, z0: 0.72, z1: 1.18, rad: 0.30, portTag: 'CH2测量孔' }
    };
  }
  return {
    vcc: { x: pX0 + 1.3, y: -5.6, z0: 0.2, z1: 0.75, rad: 0.33, lx: pX0 + 1.3, ly: -4.75, lz: 0.55 },
    gnd: { x: (pX0 + pX1) * 0.5, y: -5.6, z0: 0.2, z1: 0.75, rad: 0.33, lx: (pX0 + pX1) * 0.5, ly: -4.75, lz: 0.55 },
    vee: { x: pX1 - 1.3, y: -5.6, z0: 0.2, z1: 0.75, rad: 0.33, lx: pX1 - 1.3, ly: -4.75, lz: 0.55 },
    sig: { x: pX1 - 1.1, y: -0.3, z0: 0.8, z1: 1.35, rad: 0.34, portTag: null },
    ch1: { x: pX1 - 1.4, y:  5.1, z0: 1.4, z1: 1.95, rad: 0.36, portTag: null },
    ch2: { x: pX1 - 1.4, y:  7.6, z0: 1.4, z1: 1.95, rad: 0.36, portTag: null }
  };
}

function drawPracticeOverlay() {
  if (!practiceOn) return;
  const resolveY = ySpec => (typeof ySpec === 'string' ? railY[ySpec] : ySpec);
  const curTask = (practiceIdx < practiceTasks.length) ? practiceTasks[practiceIdx] : null;

  // 1. 幽灵答案目标孔位靶心提示
  if (practiceShowGhost && curTask) {
    const targets = [
      { c: curTask.c1, y: resolveY(curTask.y1), tag: curTask.polarized ? '+' : '1', col: '#38bdf8' },
      { c: curTask.c2, y: resolveY(curTask.y2), tag: curTask.polarized ? '-' : '2', col: '#22d3ee' }
    ];
    targets.forEach(pt => {
      const p = project(colX(pt.c), pt.y, 0.02);
      const r = Math.max(6.5, 0.34 * p.scale);
      ctx.save();
      ctx.strokeStyle = pt.col;
      ctx.lineWidth = 2.0;
      ctx.setLineDash([4, 3]);
      ctx.beginPath();
      ctx.arc(p.sx, p.sy, r, 0, Math.PI * 2);
      ctx.stroke();
      ctx.setLineDash([]);
      ctx.fillStyle = 'rgba(14,116,144,0.92)';
      ctx.beginPath();
      ctx.arc(p.sx + r * 0.78, p.sy - r * 0.78, 6.5, 0, Math.PI * 2);
      ctx.fill();
      ctx.fillStyle = '#f0f9ff';
      ctx.font = 'bold 9px "Microsoft YaHei", monospace';
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      ctx.fillText(pt.tag, p.sx + r * 0.78, p.sy - r * 0.78);
      ctx.restore();
    });
  }

  // 2. 同列/同母线自短路的两孔红圈标记
  if (practiceShortHoles && practiceShortHoles.length === 2) {
    const p1 = project(colX(practiceShortHoles[0].col), practiceShortHoles[0].y, 0.02);
    const p2 = project(colX(practiceShortHoles[1].col), practiceShortHoles[1].y, 0.02);
    ctx.save();
    ctx.strokeStyle = '#ef4444';
    ctx.lineWidth = 2.6;
    ctx.shadowColor = '#ef4444';
    ctx.shadowBlur = 10;
    ctx.beginPath(); ctx.moveTo(p1.sx, p1.sy); ctx.lineTo(p2.sx, p2.sy); ctx.stroke();
    [p1, p2].forEach(p => {
      const r = Math.max(5.5, 0.30 * p.scale);
      ctx.fillStyle = 'rgba(239,68,68,0.28)';
      ctx.beginPath(); ctx.arc(p.sx, p.sy, r, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
    });
    ctx.restore();
  }

  // 3. 第一次点中孔的持续标记 + 悬停连线预览
  let pFirst = null;
  if (practiceFirstHole) {
    pFirst = project(colX(practiceFirstHole.col), practiceFirstHole.y, 0.02);
    const r = Math.max(6, 0.32 * pFirst.scale);
    ctx.save();
    ctx.strokeStyle = '#facc15';
    ctx.lineWidth = 2.4;
    ctx.shadowColor = '#facc15';
    ctx.shadowBlur = 10;
    ctx.fillStyle = 'rgba(250,204,21,0.24)';
    ctx.beginPath(); ctx.arc(pFirst.sx, pFirst.sy, r, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
    ctx.shadowBlur = 0;
    ctx.fillStyle = '#fef08a';
    ctx.beginPath(); ctx.arc(pFirst.sx, pFirst.sy, Math.max(2.4, r * 0.35), 0, Math.PI * 2); ctx.fill();
    const badge = (curTask && curTask.polarized) ? '①+' : '①';
    ctx.fillStyle = 'rgba(180,83,9,0.95)';
    ctx.beginPath(); ctx.roundRect(pFirst.sx + r * 0.45, pFirst.sy - r - 9, 20, 14, 4); ctx.fill();
    ctx.fillStyle = '#fef9c3';
    ctx.font = 'bold 9.5px "Microsoft YaHei", monospace';
    ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
    ctx.fillText(badge, pFirst.sx + r * 0.45 + 10, pFirst.sy - r - 2);
    ctx.restore();
  }

  // 4. 鼠标悬停孔高亮小圈
  if (practiceHoverHole && curTask) {
    const pHov = project(colX(practiceHoverHole.col), practiceHoverHole.y, 0.02);
    const r = Math.max(5.5, 0.30 * pHov.scale);
    const sameStrip = !!(practiceFirstHole && practiceFirstHole.strip === practiceHoverHole.strip);
    if (pFirst) {
      ctx.save();
      ctx.strokeStyle = sameStrip ? 'rgba(248,113,113,0.92)' : 'rgba(250,204,21,0.85)';
      ctx.lineWidth = 1.8;
      ctx.setLineDash([5, 4]);
      ctx.beginPath(); ctx.moveTo(pFirst.sx, pFirst.sy); ctx.lineTo(pHov.sx, pHov.sy); ctx.stroke();
      ctx.restore();
    }
    ctx.save();
    ctx.strokeStyle = sameStrip ? '#f87171' : '#38bdf8';
    ctx.fillStyle = sameStrip ? 'rgba(239,68,68,0.22)' : 'rgba(56,189,248,0.22)';
    ctx.lineWidth = 2.0;
    ctx.shadowColor = sameStrip ? '#ef4444' : '#38bdf8';
    ctx.shadowBlur = 8;
    ctx.beginPath(); ctx.arc(pHov.sx, pHov.sy, r, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
    ctx.shadowBlur = 0;
    const tag = practiceHoverHole.isRail
      ? ({ agndTop: '上AGND', vccTop: '+VCC', agndBot: '下AGND', veeBot: '-VEE' }[practiceHoverHole.row] || practiceHoverHole.row)
      : (practiceHoverHole.col + practiceHoverHole.row);
    ctx.font = 'bold 9.5px "Microsoft YaHei", monospace';
    const tw = ctx.measureText(tag).width + 8;
    ctx.fillStyle = 'rgba(15,23,42,0.92)';
    ctx.strokeStyle = sameStrip ? '#f87171' : '#38bdf8';
    ctx.lineWidth = 1;
    ctx.beginPath(); ctx.roundRect(pHov.sx - tw * 0.5, pHov.sy - r - 17, tw, 14, 3.5); ctx.fill(); ctx.stroke();
    ctx.fillStyle = sameStrip ? '#fecaca' : '#e0f2fe';
    ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
    ctx.fillText(tag, pHov.sx, pHov.sy - r - 10);
    ctx.restore();
  }
}

function buildAndRender() {
  const w = canvas.clientWidth, h = canvas.clientHeight;
  ctx.clearRect(0, 0, w, h);
  const grad = ctx.createLinearGradient(0, 0, 0, h);
  grad.addColorStop(0, '#090e1a'); grad.addColorStop(1, '#131c31');
  ctx.fillStyle = grad; ctx.fillRect(0, 0, w, h);

  passes = [[], [], [], []];
  labelQueue = [];
  hitShapes = [];
  const curMode = MODEL.modes[modeIdx];
  const cMin = MODEL.colMin || 12, cMax = MODEL.colMax || 26;
  const xL = colX(cMin) - 0.9, xR = colX(cMax) + 0.9;
  const instStep = curMode.instStep || Math.max(1, (curMode.steps || []).length - 1);

  const bbBase = { top: '#e2ddd0', front: '#c2bca9', back: '#b8b29f', left: '#cdc7b6', right: '#b8b29f', stroke: 'rgba(100,116,139,0.4)' };
  const bbTop  = { top: '#f7f5ee', front: '#d8d3c3', back: '#cbc5b4', left: '#e2ddd0', right: '#c7c1b0', stroke: 'rgba(148,163,184,0.45)' };
  addBox(0, xL, xR, -9.0, 9.0, -1.5, -0.55, bbBase);
  addBox(0, xL, xR, -9.0, -0.62, -0.55, 0.0, bbTop);
  addBox(0, xL, xR, 0.62, 9.0, -0.55, 0.0, bbTop);

  const pX0 = xL - 6.6, pX1 = xL - 1.2;
  const ports = getInstrumentPorts(pX0, pX1);

  if (instType === 'mydaq') {
    addBox(0, pX0 + 0.4, pX1, -7.8, 7.8, -1.5, 0.95, { top: '#1e293b', front: '#0f172a', back: '#020617', left: '#1e293b', right: '#0f172a', stroke: '#22c55e' });
    addBox(0, pX1 - 0.55, pX1 + 0.1, -7.0, 7.0, -0.4, 0.75, { top: '#16a34a', front: '#15803d', back: '#166534', left: '#15803d', right: '#166534', stroke: '#86efac' });
    addLabel3D(3, (pX0 + pX1) * 0.5 - 0.25, -2.0, 1.35, 'NI myDAQ 口袋实验盒', '#86efac', 9.5, 'rgba(6,78,59,0.94)');
    addLabel3D(3, (pX0 + pX1) * 0.5 - 0.25, 2.5, 1.35, 'AO_0 / AI_0± (单端AI-接AGND)', '#e2e8f0', 8.5, 'rgba(15,23,42,0.92)', instStep);
  } else if (instType === 'box') {
    addBox(0, pX0, pX1, -8.8, 8.8, -1.5, 0.65, { top: '#cbd5e1', front: '#94a3b8', back: '#64748b', left: '#94a3b8', right: '#64748b', stroke: '#475569' });
    addBox(0, pX0 + 0.3, pX1 - 0.3, -8.3, -4.0, 0.65, 0.72, { top: '#e2e8f0', front: '#cbd5e1', back: '#94a3b8', left: '#cbd5e1', right: '#94a3b8', stroke: '#64748b' });
    if (!curMode.noSigGen) {
      addBox(0, pX0 + 0.3, pX1 - 0.3, -3.2, 1.4, 0.65, 0.72, { top: '#334155', front: '#1e293b', back: '#0f172a', left: '#1e293b', right: '#0f172a', stroke: '#64748b' });
    }
    if (!curMode.noScope) {
      addBox(0, pX0 + 0.3, pX1 - 0.3, 2.2, 8.3, 0.65, 0.72, { top: '#475569', front: '#334155', back: '#1e293b', left: '#334155', right: '#1e293b', stroke: '#94a3b8' });
    }
    addLabel3D(3, (pX0 + pX1) * 0.5, -7.4, 1.05, '高校综合模拟实验箱', '#0f172a', 9.5, 'rgba(254,240,138,0.95)');
    addLabel3D(3, (pX0 + pX1) * 0.5 - 0.3, -1.8, 1.05, '内置函数信号源区', '#fde68a', 8.5, 'rgba(15,23,42,0.92)', instStep);
    addLabel3D(3, (pX0 + pX1) * 0.5 - 0.3, 3.0, 1.05, '板载测量插孔区', '#bae6fd', 8.5, 'rgba(15,23,42,0.92)', instStep);
  } else {
    addBox(0, pX0, pX1, -8.8, -3.5, -1.5, 0.2, { top: '#e2e8f0', front: '#cbd5e1', back: '#94a3b8', left: '#cbd5e1', right: '#94a3b8', stroke: '#64748b' });
    addLabel3D(3, (pX0 + pX1) * 0.5, -8.0, 0.45, curMode.pwrLabel || '直流稳压电源', '#0f172a', 9, 'rgba(241,245,249,0.92)');
    if (!curMode.noSigGen) {
      addBox(0, pX0, pX1, -2.8, 1.8, -1.5, 0.8, { top: '#334155', front: '#1e293b', back: '#0f172a', left: '#1e293b', right: '#0f172a', stroke: '#64748b' });
      addLabel3D(3, (pX0 + pX1) * 0.5, -1.8, 1.05, curMode.sigGenName || '信号源 UTG7062B', '#fbbf24', 9, 'rgba(15,23,42,0.88)', instStep);
    }
    if (!curMode.noScope) {
      addBox(0, pX0, pX1, 2.5, 8.8, -1.5, 1.4, { top: '#475569', front: '#1e293b', back: '#0f172a', left: '#334155', right: '#1e293b', stroke: '#94a3b8' });
      addLabel3D(3, (pX0 + pX1) * 0.5, 3.6, 1.65, curMode.scopeName || '台式示波器 SDS2352X-E', '#38bdf8', 9, 'rgba(15,23,42,0.9)', instStep);
    }
  }

  const drawRailLine = (y, col) => {
    const a = project(xL + 0.5, y, 0.01), b = project(xR - 0.5, y, 0.01);
    pushPass(1, (a.depth + b.depth) * 0.5 + 0.5, () => {
      ctx.strokeStyle = col; ctx.lineWidth = 2.0;
      ctx.beginPath(); ctx.moveTo(a.sx, a.sy); ctx.lineTo(b.sx, b.sy); ctx.stroke();
    });
  };
  drawRailLine(-8.5, '#2563eb'); drawRailLine(-6.3, '#dc2626');
  drawRailLine(6.3, '#2563eb');  drawRailLine(8.5, curMode.dualSupply ? '#0d9488' : '#94a3b8');

  const shortStrip = practiceOn ? practiceShortStrip : null;
  const railDefs = [
    { id: 'rail:agnd',   y: railY.agndTop, c: 'rgba(59,130,246,0.30)', show: true },
    { id: 'rail:vccTop', y: railY.vccTop,  c: 'rgba(239,68,68,0.36)',  show: true },
    { id: 'rail:agnd',   y: railY.agndBot, c: 'rgba(59,130,246,0.34)', show: true },
    { id: 'rail:veeBot', y: railY.veeBot,  c: 'rgba(20,184,166,0.36)', show: !!curMode.dualSupply }
  ];
  railDefs.forEach(r => {
    const isShort = !!(shortStrip && shortStrip === r.id);
    if (!xray && !isShort) return;
    if (!r.show && !isShort) return;
    const pts = [[xL + 0.7, r.y - 0.24], [xR - 0.7, r.y - 0.24], [xR - 0.7, r.y + 0.24], [xL + 0.7, r.y + 0.24]].map(p => project(p[0], p[1], 0.01));
    pushPass(1, pts[0].depth + 0.4, () => {
      ctx.save();
      polyPath(pts);
      ctx.fillStyle = isShort ? 'rgba(239,68,68,0.94)' : r.c;
      if (isShort) { ctx.shadowColor = '#ef4444'; ctx.shadowBlur = 12; }
      ctx.fill();
      if (isShort) { ctx.strokeStyle = '#fecaca'; ctx.lineWidth = 1.4; ctx.stroke(); }
      ctx.restore();
    });
  });

  const hi = curMode.activeCols || {};
  for (let c = cMin; c <= cMax; c++) {
    const cx = colX(c);
    [['up', -5.45, -0.95], ['low', 0.95, 5.45]].forEach(([half, ya, yb]) => {
      const key = `${c}-${half}`;
      const isShort = !!(shortStrip && key === shortStrip);
      if (!xray && !isShort) return;
      const col = isShort ? 'rgba(239,68,68,0.94)' : (hi[key] || 'rgba(180, 138, 48, 0.17)');
      const pts = [[cx - 0.24, ya], [cx + 0.24, ya], [cx + 0.24, yb], [cx - 0.24, yb]].map(p => project(p[0], p[1], 0.01));
      pushPass(1, pts[0].depth + 0.35, () => {
        ctx.save();
        polyPath(pts);
        ctx.fillStyle = col;
        if (isShort) { ctx.shadowColor = '#ef4444'; ctx.shadowBlur = 12; }
        ctx.fill();
        if (isShort) { ctx.strokeStyle = '#fecaca'; ctx.lineWidth = 1.4; ctx.stroke(); }
        ctx.restore();
      });
    });
  }

  for (let c = cMin; c <= cMax; c++) {
    const cx = colX(c);
    const drawHole = (hy) => {
      const p = project(cx, hy, 0.015);
      pushPass(1, p.depth + 0.2, () => {
        const s = Math.max(1.6, 0.15 * p.scale);
        ctx.fillStyle = '#1e293b'; ctx.fillRect(p.sx - s, p.sy - s, s * 2, s * 2);
      });
    };
    upperRowY.forEach(drawHole); lowerRowY.forEach(drawHole);
    [railY.agndTop, railY.vccTop, railY.agndBot, railY.veeBot].forEach(drawHole);
    if (c % 2 === 1 || (curMode.keyCols || []).includes(c)) {
      const isK = (curMode.keyCols || []).includes(c);
      addLabel3D(1, cx, -5.85, 0.02, String(c), isK ? '#b91c1c' : '#64748b', isK ? 9.5 : 8.5);
      addLabel3D(1, cx,  5.85, 0.02, String(c), isK ? '#0f172a' : '#64748b', isK ? 9.5 : 8.5);
    }
  }
  addLabel3D(1, xR - 0.35, -8.0, 0.05, 'AGND', '#1d4ed8', 8.5);
  addLabel3D(1, xR - 0.35, -6.8, 0.05, curMode.vccTag || '+15V', '#dc2626', 8.5);
  addLabel3D(1, xR - 0.35,  6.8, 0.05, 'AGND', '#1d4ed8', 8.5);
  if (curMode.dualSupply) addLabel3D(1, xR - 0.35, 8.0, 0.05, curMode.veeTag || '-15V', '#0f766e', 8.5);

  addTube3D([[ports.vcc.x, ports.vcc.y, ports.vcc.z0], [ports.vcc.x, ports.vcc.y, ports.vcc.z1]], ports.vcc.rad, '#dc2626', 1, { noShadow: true });
  addLabel3D(3, ports.vcc.lx, ports.vcc.ly, ports.vcc.lz, curMode.vccTag || '+15V', '#f8fafc', 8.5, 'rgba(185,28,28,0.88)', 1);
  addJumper(ports.vcc.x, ports.vcc.y, ports.vcc.z1, colX(cMin), railY.vccTop, 0, 2.2, '#ef4444', 1);

  addTube3D([[ports.gnd.x, ports.gnd.y, ports.gnd.z0], [ports.gnd.x, ports.gnd.y, ports.gnd.z1]], ports.gnd.rad, '#1e293b', 1, { noShadow: true });
  addLabel3D(3, ports.gnd.lx, ports.gnd.ly, ports.gnd.lz, 'AGND', '#f8fafc', 8.5, 'rgba(15,23,42,0.88)', 1);
  addJumper(ports.gnd.x, ports.gnd.y, ports.gnd.z1, colX(cMin), railY.agndTop, 0, 2.5, '#475569', 1);
  addJumper(colX(cMax), railY.agndTop, 0, colX(cMax), railY.agndBot, 0, 1.9, '#475569', 1);

  if (curMode.dualSupply) {
    addTube3D([[ports.vee.x, ports.vee.y, ports.vee.z0], [ports.vee.x, ports.vee.y, ports.vee.z1]], ports.vee.rad, '#0d9488', 1, { noShadow: true });
    addLabel3D(3, ports.vee.lx, ports.vee.ly, ports.vee.lz, curMode.veeTag || '-15V', '#f8fafc', 8.5, 'rgba(15,118,110,0.88)', 1);
    addJumper(ports.vee.x, ports.vee.y, ports.vee.z1, colX(cMin), railY.veeBot, 0, 2.7, '#14b8a6', 1);
  }

  const resolveY = ySpec => (typeof ySpec === 'string' ? railY[ySpec] : ySpec);
  const hiddenSet = new Set();
  if (practiceOn) {
    for (let k = practiceIdx; k < practiceTasks.length; k++) hiddenSet.add(practiceTasks[k].itemIdx);
  }
  (curMode.items || []).forEach((it, idx) => {
    if (hiddenSet.has(idx)) return;
    curItemIdx = idx;
    renderComponentItem(it, resolveY);
  });
  curItemIdx = -1;

  // 幽灵半透明参考答案元件（盲插连错2次或点击“显示答案”时出现）
  if (practiceOn && practiceShowGhost && practiceIdx < practiceTasks.length) {
    const tk = practiceTasks[practiceIdx];
    const ghostItem = (curMode.items || [])[tk.itemIdx];
    if (ghostItem) {
      renderGhostMode = true;
      renderComponentItem(ghostItem, resolveY);
      renderGhostMode = false;
    }
  }

  // 同列/同母线自短路时的红色立体警报标牌
  if (practiceOn && practiceShortHoles && practiceShortHoles.length === 2) {
    const h1 = practiceShortHoles[0], h2 = practiceShortHoles[1];
    addTube3D([[colX(h1.col), h1.y, 0.14], [colX(h2.col), h2.y, 0.14]], 0.16, '#ef4444', 0, { noShadow: true, glowColor: '#ef4444' });
    addLabel3D(3, (colX(h1.col) + colX(h2.col)) * 0.5, (h1.y + h2.y) * 0.5, 1.35, '❌ 同列自短路(内部铜条直通!)', '#fecaca', 9.5, 'rgba(185,28,28,0.95)', 0);
  }

  const inst = curMode.inst || {};
  if (!practiceOn && (!curMode.noSigGen || !curMode.noScope)) {
    const gndPost1 = inst.gndC1 || (cMin + 2);
    const gndPost2 = inst.gndC2 || (cMin + 4);
    addTestPost(gndPost1, railY.agndBot, 1.9, '#334155', labelMode === 'full' ? 'AGND公共地桩' : null, instStep);
    if (gndPost2 !== gndPost1) addTestPost(gndPost2, railY.agndBot, 1.9, '#334155', null, instStep);

    if (!curMode.noSigGen && inst.sigC) {
      const sp = ports.sig;
      addTube3D([[sp.x, sp.y, sp.z0], [sp.x, sp.y, sp.z1]], sp.rad, '#d97706', instStep, { noShadow: true });
      if (sp.portTag) addLabel3D(3, sp.x - 1.15, sp.y, sp.z1 + 0.15, sp.portTag, '#fde68a', 8.2, 'rgba(120,53,15,0.92)', instStep);
      addTestPost(inst.sigC, resolveY(inst.sigY ?? 5.2), 1.85, '#dc2626', null, instStep);
      addJumper(sp.x, sp.y, sp.z1, colX(inst.sigC), resolveY(inst.sigY ?? 5.2), 1.4, 2.2, '#ef4444', instStep);
      if (labelMode === 'full') addLabel3D(3, (sp.x + colX(inst.sigC)) * 0.5, (sp.y + resolveY(inst.sigY ?? 5.2)) * 0.5, 3.0, inst.sigLabel || '信号源红夹', '#fca5a5', 8.5, 'rgba(127,29,29,0.9)', instStep);
      addJumper(sp.x, sp.y, sp.z1, colX(gndPost1), railY.agndBot, 1.5, 1.7, '#1e293b', instStep);
    }
    if (!curMode.noScope && inst.ch1C) {
      const p1 = ports.ch1;
      addTestPost(inst.ch1C, resolveY(inst.ch1Y), 2.35, '#38bdf8', labelMode === 'full' ? (inst.ch1PostLabel || '1号测试桩') : null, instStep);
      addTube3D([[p1.x, p1.y, p1.z0], [p1.x, p1.y, p1.z1]], p1.rad, '#38bdf8', instStep, { noShadow: true });
      if (p1.portTag) addLabel3D(3, p1.x - 1.15, p1.y, p1.z1 + 0.15, p1.portTag, '#e0f2fe', 8.2, 'rgba(12,74,110,0.92)', instStep);
      addScopeProbe(p1.x, p1.y, p1.z1, inst.ch1C, resolveY(inst.ch1Y), 2.35, gndPost1, '#38bdf8', labelMode === 'full' ? (inst.ch1Tag || 'CH1探头') : 'CH1', instStep);
    }
    if (!curMode.noScope && inst.ch2C) {
      const p2 = ports.ch2;
      addTestPost(inst.ch2C, resolveY(inst.ch2Y), 2.55, '#eab308', labelMode === 'full' ? (inst.ch2PostLabel || '2号输出桩') : null, instStep);
      addTube3D([[p2.x, p2.y, p2.z0], [p2.x, p2.y, p2.z1]], p2.rad, '#facc15', instStep, { noShadow: true });
      if (p2.portTag) addLabel3D(3, p2.x - 1.15, p2.y, p2.z1 + 0.15, p2.portTag, '#fef9c3', 8.2, 'rgba(113,63,18,0.92)', instStep);
      addScopeProbe(p2.x, p2.y, p2.z1, inst.ch2C, resolveY(inst.ch2Y), 2.55, gndPost2, '#facc15', labelMode === 'full' ? (inst.ch2Tag || 'CH2探头') : 'CH2', instStep);
    }
  }

  passes.forEach(pList => {
    pList.sort((a, b) => b.depth - a.depth);
    pList.forEach(item => item.fn());
  });
  drawResolvedLabels();
  if (!practiceOn) drawSelectionHighlight();
  drawPracticeOverlay();
}

let animId = null;
function tick() {
  let moving = false;
  ['yaw', 'pitch', 'zoom', 'panX', 'panY'].forEach(k => {
    const diff = targetCam[k] - cam[k];
    if (Math.abs(diff) > 0.001) { cam[k] += diff * 0.24; moving = true; }
    else cam[k] = targetCam[k];
  });
  buildAndRender();
  if (moving) animId = requestAnimationFrame(tick);
  else animId = null;
}
function requestDraw() { if (!animId) animId = requestAnimationFrame(tick); }

const activePointers = new Map();
let gestureWasMulti = false;
let pinchPrevDist = 0;
let pinchPrevMid = null;
let touchFallbackPrevDist = 0;
let touchFallbackPrevMid = null;

function getTwoPointers() {
  const vals = Array.from(activePointers.values());
  return vals.length >= 2 ? [vals[0], vals[1]] : null;
}

canvas.addEventListener('contextmenu', e => e.preventDefault());

canvas.addEventListener('pointerdown', e => {
  try { canvas.setPointerCapture(e.pointerId); } catch (_) {}
  setHoverTip(-1);
  activePointers.set(e.pointerId, {
    x: e.clientX,
    y: e.clientY,
    startX: e.clientX,
    startY: e.clientY,
    maxMove: 0,
    btn: e.button,
    shift: e.shiftKey,
    pointerType: e.pointerType
  });
  if (activePointers.size >= 2) {
    gestureWasMulti = true;
    const [p1, p2] = getTwoPointers();
    pinchPrevDist = Math.hypot(p2.x - p1.x, p2.y - p1.y);
    pinchPrevMid = { x: (p1.x + p2.x) * 0.5, y: (p1.y + p2.y) * 0.5 };
    practiceHoverHole = null;
    canvas.classList.remove('pick-hover');
  }
});

canvas.addEventListener('pointermove', e => {
  const ptr = activePointers.get(e.pointerId);
  if (!ptr) {
    if (!practiceOn && e.pointerType !== 'touch') {
      const idx = pickComponent(e.clientX, e.clientY);
      if (idx !== hoverIdx) { hoverIdx = idx; requestDraw(); }
      canvas.style.cursor = idx >= 0 ? 'pointer' : '';
      setHoverTip(idx, e.clientX, e.clientY);
      return;
    }
    if (practiceOn && practiceIdx < practiceTasks.length && e.pointerType !== 'touch') {
      const hit = pickHole(e.clientX, e.clientY);
      const changed = (!hit !== !practiceHoverHole) ||
        (hit && practiceHoverHole && (hit.col !== practiceHoverHole.col || hit.row !== practiceHoverHole.row));
      practiceHoverHole = hit;
      canvas.classList.toggle('pick-hover', !!hit);
      if (changed) requestDraw();
    } else if (practiceHoverHole) {
      practiceHoverHole = null;
      canvas.classList.remove('pick-hover');
      requestDraw();
    }
    return;
  }

  const dx = e.clientX - ptr.x;
  const dy = e.clientY - ptr.y;
  ptr.x = e.clientX;
  ptr.y = e.clientY;
  const totalMove = Math.hypot(e.clientX - ptr.startX, e.clientY - ptr.startY);
  if (totalMove > ptr.maxMove) ptr.maxMove = totalMove;

  if (activePointers.size >= 2) {
    gestureWasMulti = true;
    const [p1, p2] = getTwoPointers();
    const curDist = Math.hypot(p2.x - p1.x, p2.y - p1.y);
    const curMid = { x: (p1.x + p2.x) * 0.5, y: (p1.y + p2.y) * 0.5 };
    if (pinchPrevDist > 1 && curDist > 1) {
      const ratio = curDist / pinchPrevDist;
      targetCam.zoom = Math.max(0.55, Math.min(1.85, targetCam.zoom * ratio));
    }
    if (pinchPrevMid) {
      targetCam.panX += (curMid.x - pinchPrevMid.x);
      targetCam.panY += (curMid.y - pinchPrevMid.y);
    }
    pinchPrevDist = curDist;
    pinchPrevMid = curMid;
    requestDraw();
    return;
  }

  if (activePointers.size === 1) {
    if (practiceOn && ptr.maxMove < 3 && ptr.btn === 0 && !ptr.shift) return;
    if (ptr.btn === 2 || ptr.shift) {
      targetCam.panX += dx;
      targetCam.panY += dy;
    } else {
      targetCam.yaw -= dx * 0.0085;
      targetCam.pitch = Math.max(0.18, Math.min(1.54, targetCam.pitch + dy * 0.0075));
    }
    requestDraw();
  }
});

function handlePointerEnd(e, isCancel) {
  const ptr = activePointers.get(e.pointerId);
  if (ptr) {
    const finalMove = Math.hypot(e.clientX - ptr.startX, e.clientY - ptr.startY);
    const maxMove = Math.max(ptr.maxMove, finalMove);
    activePointers.delete(e.pointerId);
    const wasClick = !isCancel && !gestureWasMulti && activePointers.size === 0 && maxMove < 6 && (ptr.btn === 0 || ptr.pointerType === 'touch');
    if (activePointers.size === 1) {
      const rem = activePointers.values().next().value;
      rem.startX = rem.x;
      rem.startY = rem.y;
    }
    if (activePointers.size === 0) {
      gestureWasMulti = false;
      pinchPrevDist = 0;
      pinchPrevMid = null;
    }
    if (wasClick && practiceOn && practiceIdx < practiceTasks.length) {
      const hit = pickHole(e.clientX, e.clientY);
      if (hit) handleHolePick(hit);
    } else if (wasClick && !practiceOn) {
      selectedIdx = pickComponent(e.clientX, e.clientY);
      renderPropPanel();
      requestDraw();
    }
  } else if (activePointers.size === 0) {
    gestureWasMulti = false;
  }
}

canvas.addEventListener('pointerup', e => handlePointerEnd(e, false));
canvas.addEventListener('pointercancel', e => handlePointerEnd(e, true));
canvas.addEventListener('pointerleave', () => {
  setHoverTip(-1);
  if (hoverIdx >= 0) { hoverIdx = -1; requestDraw(); }
  if (practiceHoverHole) {
    practiceHoverHole = null;
    canvas.classList.remove('pick-hover');
    requestDraw();
  }
});

// Touch 事件兜底：阻止移动浏览器页面滚动，并在未触发多 PointerEvent 时降级支持双指缩放和平移
canvas.addEventListener('touchstart', e => {
  e.preventDefault();
  if (e.touches.length >= 2) {
    gestureWasMulti = true;
    const t0 = e.touches[0], t1 = e.touches[1];
    touchFallbackPrevDist = Math.hypot(t1.clientX - t0.clientX, t1.clientY - t0.clientY);
    touchFallbackPrevMid = { x: (t0.clientX + t1.clientX) * 0.5, y: (t0.clientY + t1.clientY) * 0.5 };
  }
}, { passive: false });

canvas.addEventListener('touchmove', e => {
  e.preventDefault();
  if (e.touches.length >= 2 && activePointers.size < 2) {
    gestureWasMulti = true;
    const t0 = e.touches[0], t1 = e.touches[1];
    const curDist = Math.hypot(t1.clientX - t0.clientX, t1.clientY - t0.clientY);
    const curMid = { x: (t0.clientX + t1.clientX) * 0.5, y: (t0.clientY + t1.clientY) * 0.5 };
    if (touchFallbackPrevDist > 1 && curDist > 1) {
      targetCam.zoom = Math.max(0.55, Math.min(1.85, targetCam.zoom * (curDist / touchFallbackPrevDist)));
    }
    if (touchFallbackPrevMid) {
      targetCam.panX += (curMid.x - touchFallbackPrevMid.x);
      targetCam.panY += (curMid.y - touchFallbackPrevMid.y);
    }
    touchFallbackPrevDist = curDist;
    touchFallbackPrevMid = curMid;
    requestDraw();
  }
}, { passive: false });

canvas.addEventListener('touchend', e => {
  if (e.touches.length < 2) {
    touchFallbackPrevDist = 0;
    touchFallbackPrevMid = null;
  }
  if (e.touches.length === 0 && activePointers.size === 0) {
    gestureWasMulti = false;
  }
});

canvas.addEventListener('wheel', e => {
  e.preventDefault();
  targetCam.zoom = Math.max(0.55, Math.min(1.85, targetCam.zoom * (e.deltaY < 0 ? 1.09 : 0.92)));
  requestDraw();
}, { passive: false });

window.addEventListener('keydown', e => {
  if (e.key === 'Escape' && practiceOn && practiceFirstHole) {
    practiceFirstHole = null;
    showToast('info', '已取消第 1 只脚选孔，请重新点击。');
    renderQuizBar();
    requestDraw();
  }
});

function showToast(kind, msg) {
  const el = document.getElementById('toast-pop');
  if (!el) return;
  if (!msg) { el.className = 'toast-pop'; el.textContent = ''; return; }
  el.className = 'toast-pop ' + kind;
  el.textContent = msg;
}

function fmtNode(c, ySpec) {
  const st = stripIdOf(c, ySpec);
  return fmtStrip(st);
}

function buildPracticeTasks() {
  const curMode = MODEL.modes[modeIdx];
  const tasks = [];
  (curMode.items || []).forEach((it, idx) => {
    if (!['res', 'ecap', 'ccap', 'diode', 'led'].includes(it.kind)) return;
    if (tasks.length >= 5) return;
    let cA, yA, cB, yB;
    if (it.kind === 'ecap') { cA = it.cPos; yA = it.yPos; cB = it.cNeg; yB = it.yNeg; }
    else if (it.kind === 'diode' || it.kind === 'led') { cA = it.cA; yA = it.yA; cB = it.cK; yB = it.yK; }
    else { cA = it.c1; yA = it.y1; cB = it.c2; yB = it.y2; }
    const polarized = (it.kind === 'ecap' || it.kind === 'diode' || it.kind === 'led');
    const pin1Label = it.kind === 'ecap' ? '正极(+)' : (polarized ? '阳极(+)' : '第1只脚');
    const pin2Label = it.kind === 'ecap' ? '负极(-)' : (polarized ? '阴极(-)' : '第2只脚');
    let name = it.label || it.ref || it.kind.toUpperCase();
    if (it.ref && it.label && !it.label.includes(it.ref)) name = it.ref + ' ' + it.label;
    const strip1 = stripIdOf(cA, yA);
    const strip2 = stripIdOf(cB, yB);
    const targetDesc = polarized
      ? `${pin1Label} ${fmtStrip(strip1)} → ${pin2Label} ${fmtStrip(strip2)}`
      : `${fmtStrip(strip1)} ↔ ${fmtStrip(strip2)}`;
    tasks.push({
      itemIdx: idx,
      kind: it.kind,
      name,
      polarized,
      pin1Label,
      pin2Label,
      c1: cA,
      y1: yA,
      strip1,
      c2: cB,
      y2: yB,
      strip2,
      targetDesc
    });
  });
  return tasks;
}

function resetPracticeState(keepOn = false) {
  if (!keepOn) practiceOn = false;
  practiceIdx = 0;
  practiceErrors = 0;
  practiceConsecErrors = 0;
  practiceLastResult = null;
  practiceFirstHole = null;
  practiceHoverHole = null;
  practiceShortStrip = null;
  practiceShortHoles = null;
  practiceShowGhost = false;
  canvas.classList.remove('pick-hover');
}

function exitPractice() {
  resetPracticeState(false);
  document.getElementById('btn-practice').classList.remove('active-prac');
  showToast('', '');
  renderQuizBar();
  renderUI();
  requestDraw();
}

function handleHolePick(hole) {
  if (!practiceOn || practiceIdx >= practiceTasks.length) return;
  const tk = practiceTasks[practiceIdx];

  if (!practiceFirstHole) {
    practiceShortStrip = null;
    practiceShortHoles = null;
    practiceFirstHole = hole;
    const tip = tk.polarized
      ? `已选第 1 只脚(${tk.pin1Label})：${fmtHole(hole)}，请点击第 2 只脚(${tk.pin2Label})应插的孔`
      : `已选第 1 只脚：${fmtHole(hole)}，请点击第 2 只脚应插的孔`;
    showToast('info', tip);
    renderQuizBar();
    requestDraw();
    return;
  }

  const h1 = practiceFirstHole;
  const h2 = hole;
  practiceFirstHole = null;
  const s1 = h1.strip;
  const s2 = h2.strip;
  const t1 = tk.strip1;
  const t2 = tk.strip2;

  // 1. 同列/同母线自短路
  if (s1 === s2) {
    practiceErrors += 1;
    practiceConsecErrors += 1;
    practiceLastResult = 'short';
    practiceShortStrip = s1;
    practiceShortHoles = [h1, h2];
    if (practiceConsecErrors >= 2) practiceShowGhost = true;
    const ghostNote = practiceShowGhost ? '（已显示半透明幽灵参考位置）' : '';
    showToast('err', `❌ 同列自短路！${fmtStrip(s1)} 内部铜片直接连通，本次作废，请重新跨节点选孔！${ghostNote}`);
    renderQuizBar();
    requestDraw();
    return;
  }

  practiceShortStrip = null;
  practiceShortHoles = null;

  // 2. 铜条集合校验（与顺序无关）
  const setMatch = (s1 === t1 && s2 === t2) || (s1 === t2 && s2 === t1);
  if (!setMatch) {
    practiceErrors += 1;
    practiceConsecErrors += 1;
    practiceLastResult = 'wrong_node';
    let detail = '';
    if (tk.polarized) {
      if (s1 !== t1 && s2 === t2) detail = `第 1 只脚(${tk.pin1Label})应在 ${fmtStrip(t1)} 节点`;
      else if (s1 === t1 && s2 !== t2) detail = `第 2 只脚(${tk.pin2Label})应在 ${fmtStrip(t2)} 节点`;
      else detail = `第 1 只脚(${tk.pin1Label})应在 ${fmtStrip(t1)} 节点，第 2 只脚(${tk.pin2Label})应在 ${fmtStrip(t2)} 节点`;
    } else {
      if (s1 === t1) detail = `第 2 只脚应在 ${fmtStrip(t2)} 节点`;
      else if (s1 === t2) detail = `第 2 只脚应在 ${fmtStrip(t1)} 节点`;
      else if (s2 === t1) detail = `第 1 只脚应在 ${fmtStrip(t2)} 节点`;
      else if (s2 === t2) detail = `第 1 只脚应在 ${fmtStrip(t1)} 节点`;
      else detail = `第 1 只脚应在 ${fmtStrip(t1)} 节点，第 2 只脚应在 ${fmtStrip(t2)} 节点`;
    }
    if (practiceConsecErrors >= 2) practiceShowGhost = true;
    const ghostNote = practiceShowGhost ? '（连续出错已显示幽灵参考答案）' : '';
    showToast('err', `❌ 节点接错！${detail}${ghostNote}`);
    renderQuizBar();
    requestDraw();
    return;
  }

  // 3. 极性元件方向判定（第一下必须点正极/阳极）
  if (tk.polarized && !(s1 === t1 && s2 === t2)) {
    practiceErrors += 1;
    practiceConsecErrors += 1;
    practiceLastResult = 'polarity';
    if (practiceConsecErrors >= 2) practiceShowGhost = true;
    const ghostNote = practiceShowGhost ? '（已显示幽灵参考答案）' : '';
    showToast('err', `❌ 极性插反！${tk.name} 第 1 下应先点 ${tk.pin1Label}(${fmtStrip(t1)})，第 2 下再点 ${tk.pin2Label}(${fmtStrip(t2)})${ghostNote}`);
    renderQuizBar();
    requestDraw();
    return;
  }

  // 4. 校验通过
  practiceLastResult = 'ok';
  practiceConsecErrors = 0;
  practiceShowGhost = false;
  practiceIdx += 1;
  if (practiceIdx >= practiceTasks.length) {
    practiceHoverHole = null;
    canvas.classList.remove('pick-hover');
    showToast('ok', `🏆 全部 ${practiceTasks.length} 个元件盲插通关！累计错误 ${practiceErrors} 次`);
  } else {
    showToast('ok', `✅ ${tk.name} 校验通过！实体已就位，进入下一元件`);
  }
  renderQuizBar();
  requestDraw();
}

function renderQuizBar() {
  const bar = document.getElementById('quiz-bar');
  if (!practiceOn) { bar.className = 'quiz-bar'; bar.innerHTML = ''; return; }
  bar.className = 'quiz-bar show';
  if (!practiceTasks.length) {
    bar.innerHTML = `<span>当前电路无可盲插的二端元件。</span><button class="qbtn" id="q-exit">退出练习</button>`;
    document.getElementById('q-exit').onclick = exitPractice;
    return;
  }
  if (practiceIdx >= practiceTasks.length) {
    bar.innerHTML = `<span><strong>🏆 盲插实板全部通关！</strong> 共完成 <strong>${practiceTasks.length}</strong> 个元件，累计错误 <strong>${practiceErrors}</strong> 次。</span>
      <span style="display:flex;gap:6px;flex-wrap:wrap;">
        <button class="qbtn hint" id="q-retry">🔄 再来一轮</button>
        <button class="qbtn ok" id="q-exit">退出练习</button>
      </span>`;
    document.getElementById('q-retry').onclick = () => {
      resetPracticeState(true);
      practiceTasks = buildPracticeTasks();
      showToast('info', `🎯 已重置盲插练习（共 ${practiceTasks.length} 个元件），请在面包板上依次点孔安装！`);
      renderQuizBar(); requestDraw();
    };
    document.getElementById('q-exit').onclick = exitPractice;
    return;
  }
  const tk = practiceTasks[practiceIdx];
  const polHint = tk.polarized ? `（先点${tk.pin1Label}，再点${tk.pin2Label}）` : '';
  const stepStatus = practiceFirstHole
    ? `<span style="color:#fde047;">已选第1脚：${fmtHole(practiceFirstHole)} → 请点第2只脚</span>`
    : `<span style="color:#93c5fd;">目标节点：${tk.targetDesc}</span>`;
  bar.innerHTML = `<span><strong>盲插 ${practiceIdx + 1}/${practiceTasks.length}：</strong>请依次点击 <strong>${tk.name}</strong> 的两只脚应插的孔${polHint} ｜ ${stepStatus} ｜ 错 ${practiceErrors} 次</span>
    <span style="display:flex;gap:6px;flex-wrap:wrap;">
      <button class="qbtn hint" id="q-hint">${practiceShowGhost ? '🙈 隐藏答案' : '👁 显示答案'}</button>
      <button class="qbtn skip" id="q-skip">⏭ 跳过</button>
      <button class="qbtn" id="q-exit">退出练习</button>
    </span>`;
  document.getElementById('q-hint').onclick = () => {
    practiceShowGhost = !practiceShowGhost;
    if (practiceShowGhost) {
      showToast('info', `👻 已显示 ${tk.name} 半透明幽灵参考位置（${tk.targetDesc}）`);
    } else {
      showToast('', '');
    }
    renderQuizBar(); requestDraw();
  };
  document.getElementById('q-skip').onclick = () => {
    practiceFirstHole = null;
    practiceShortStrip = null;
    practiceShortHoles = null;
    practiceConsecErrors = 0;
    practiceShowGhost = false;
    practiceLastResult = 'skip';
    practiceIdx += 1;
    if (practiceIdx >= practiceTasks.length) {
      practiceHoverHole = null;
      canvas.classList.remove('pick-hover');
      showToast('ok', `🏁 盲插练习结束！共 ${practiceTasks.length} 个元件，累计错误 ${practiceErrors} 次`);
    } else {
      showToast('info', `⏭ 已跳过 ${tk.name}，进入下一元件`);
    }
    renderQuizBar(); requestDraw();
  };
  document.getElementById('q-exit').onclick = exitPractice;
}

function renderUI() {
  const curMode = MODEL.modes[modeIdx];
  const instHint = instType === 'mydaq' ? ' ｜ [NI myDAQ模式：单端测量 AI- 接 AGND]' : (instType === 'box' ? ' ｜ [实验箱模式：用板载电源与信号孔]' : '');
  document.getElementById('hud-pwr').textContent = (curMode.hudRight || '') + instHint;
  const ctrlEl = document.getElementById('hud-ctrl');
  if (ctrlEl) {
    ctrlEl.textContent = practiceOn
      ? '盲插模式：依次点击两只脚应插的孔 · 拖动旋转'
      : '拖动旋转 · 滚轮或双指缩放 · 点击元件看属性';
  }
  const pBtn = document.getElementById('btn-practice');
  if (pBtn) pBtn.textContent = practiceOn ? '退出盲插' : '盲插练手';

  const mHost = document.getElementById('mode-btns');
  mHost.innerHTML = '';
  if (MODEL.modes.length > 1) {
    MODEL.modes.forEach((m, idx) => {
      const b = document.createElement('button');
      b.className = 'ctrl-btn ' + (idx === modeIdx ? 'active-mode' : '');
      b.textContent = m.tabName;
      b.onclick = () => {
        modeIdx = idx; activeStep = 0;
        selectedIdx = -1; hoverIdx = -1; renderPropPanel();
        resetPracticeState(false);
        document.getElementById('btn-practice').classList.remove('active-prac');
        showToast('', ''); renderQuizBar(); renderUI(); requestDraw();
      };
      mHost.appendChild(b);
    });
  }

  const sHost = document.getElementById('step-btns');
  sHost.innerHTML = '';
  const steps = curMode.steps && curMode.steps.length ? curMode.steps : [{ btn: '全部', tip: curMode.hudRight || '' }];
  steps.forEach((st, idx) => {
    const b = document.createElement('button');
    b.className = 'ctrl-btn ' + (idx === activeStep ? 'active-step' : '');
    b.textContent = st.btn;
    b.onclick = () => {
      activeStep = idx;
      renderUI();
      if (st.cam) targetCam = { ...targetCam, ...st.cam };
      requestDraw();
    };
    sHost.appendChild(b);
  });

  const fBar = document.getElementById('formula-bar');
  const fBtn = document.getElementById('btn-formula');
  const formulas = curMode.formulas || [];
  if (formulas.length && showFormulas) {
    fBar.className = 'formula-bar show';
    fBar.innerHTML = formulas.map(f =>
      `<div class="f-item"><div class="f-name">📐 ${f.name || '核心公式'}</div><div class="f-expr">${f.expr || ''}</div>${f.note ? `<div class="f-note">${f.note}</div>` : ''}</div>`
    ).join('');
  } else {
    fBar.className = 'formula-bar';
    fBar.innerHTML = '';
  }
  if (fBtn) fBtn.style.display = formulas.length ? '' : 'none';

  document.getElementById('step-tip').innerHTML = (steps[activeStep] || steps[0]).tip || '';
}

function setSwitch(el, on) { if (el) el.setAttribute('aria-checked', on ? 'true' : 'false'); }

document.getElementById('btn-formula').onclick = function() {
  showFormulas = !showFormulas;
  setSwitch(this, showFormulas);
  renderUI();
};

// “显示”菜单：点击打开，点外面或 Esc 关闭
const displayBtn = document.getElementById('btn-display');
const displayMenu = document.getElementById('display-menu');
function setMenu(open) {
  displayMenu.classList.toggle('open', open);
  displayBtn.setAttribute('aria-expanded', open ? 'true' : 'false');
}
displayBtn.onclick = e => { e.stopPropagation(); setMenu(!displayMenu.classList.contains('open')); };
displayMenu.addEventListener('click', e => e.stopPropagation());
document.addEventListener('click', () => setMenu(false));
window.addEventListener('keydown', e => {
  if (e.key !== 'Escape') return;
  if (displayMenu.classList.contains('open')) { setMenu(false); displayBtn.focus(); return; }
  if (selectedIdx >= 0 && !practiceOn) { selectedIdx = -1; renderPropPanel(); requestDraw(); }
});

document.getElementById('inst-sel').onchange = function() {
  instType = this.value;
  renderUI(); requestDraw();
};
document.getElementById('btn-practice').onclick = function() {
  const nextOn = !practiceOn;
  resetPracticeState(nextOn);
  practiceOn = nextOn;
  selectedIdx = -1; hoverIdx = -1; setHoverTip(-1); renderPropPanel();
  this.classList.toggle('active-prac', practiceOn);
  if (practiceOn) {
    activeStep = 0;
    practiceTasks = buildPracticeTasks();
    if (practiceTasks.length) {
      showToast('info', `🎯 已进入盲插练手模式（共 ${practiceTasks.length} 个核心元件），请在面包板上依次点击两只脚应插的孔！`);
    } else {
      showToast('info', '当前电路无可盲插的二端元件');
    }
  } else {
    showToast('', '');
  }
  renderQuizBar(); renderUI(); requestDraw();
};
document.getElementById('btn-labels').onclick = function() {
  labelMode = labelMode === 'value' ? 'full' : 'value';
  setSwitch(this, labelMode === 'full');
  requestDraw();
};
document.getElementById('btn-avoid').onclick = function() {
  avoidLabels = !avoidLabels;
  setSwitch(this, avoidLabels);
  requestDraw();
};
document.getElementById('btn-xray').onclick = function() {
  xray = !xray;
  setSwitch(this, xray);
  requestDraw();
};
function setView(id, cam2) {
  ['view-iso', 'view-top', 'view-side'].forEach(v => document.getElementById(v).classList.toggle('active-view', v === id));
  targetCam = cam2; requestDraw();
}
document.getElementById('view-iso').onclick = () => setView('view-iso', { yaw: 0.22, pitch: 0.80, zoom: MODEL.initZoom || 0.80, panX: 16, panY: -4 });
document.getElementById('view-top').onclick = () => setView('view-top', { yaw: 0, pitch: 1.53, zoom: (MODEL.initZoom || 0.80) * 1.05, panX: 14, panY: -2 });
document.getElementById('view-side').onclick = () => setView('view-side', { yaw: 0.48, pitch: 0.40, zoom: (MODEL.initZoom || 0.80) * 1.08, panX: 18, panY: 14 });

// 手机底部抽屉：按住顶部把手下滑关闭属性栏
(function() {
  let startY = null;
  const panel = document.getElementById('prop-panel');
  panel.addEventListener('pointerdown', e => { if (e.target.classList.contains('pp-grip')) { startY = e.clientY; e.target.setPointerCapture(e.pointerId); } });
  panel.addEventListener('pointermove', e => { if (startY !== null) panel.style.transform = `translateY(${Math.max(0, e.clientY - startY)}px)`; });
  panel.addEventListener('pointerup', e => {
    if (startY === null) return;
    const dy = e.clientY - startY; startY = null; panel.style.transform = '';
    if (dy > 60) { selectedIdx = -1; renderPropPanel(); requestDraw(); }
  });
})();

window.__bb = {
  holeScreenPos(col, row) {
    return holeScreenPos(col, row);
  },
  practiceState() {
    return {
      on: practiceOn,
      idx: practiceIdx,
      total: practiceTasks.length,
      errors: practiceErrors,
      lastResult: practiceLastResult
    };
  },
  camState() {
    return { ...cam, targetZoom: targetCam.zoom, targetPanX: targetCam.panX, targetPanY: targetCam.panY };
  },
  practiceTasks() {
    return practiceTasks.map(t => ({
      name: t.name, kind: t.kind, polarized: t.polarized,
      c1: t.c1, y1: t.y1, strip1: t.strip1,
      c2: t.c2, y2: t.y2, strip2: t.strip2
    }));
  },
  // 元件拾取测试钩子：返回每个元件命中区中心的 canvas 坐标
  componentHits() {
    const seen = {};
    hitShapes.forEach(h => { if (!(h.idx in seen)) seen[h.idx] = { idx: h.idx, x: (h.ax + h.bx) / 2, y: (h.ay + h.by) / 2 }; });
    return Object.values(seen);
  },
  selectedIdx() { return selectedIdx; },
  hoverIdx() { return hoverIdx; }
};

resize();
renderUI();
buildAndRender();
</script>
</body>
</html>"""


def normalize_for_render(raw_data):
    """把含行字母 (r1/r2/rPos/rA 等) 和 value 字段的 JSON 规整为渲染引擎格式，并自动补全 activeCols。"""
    data = copy.deepcopy(raw_data)
    for mode in data.get("modes", []):
        active_cols = dict(mode.get("activeCols") or {})
        auto_strips = []

        def mark_strip(col, rk):
            if col is None or rk is None:
                return
            st = strip_of(col, rk)
            if not st.startswith("rail:") and st not in active_cols and st not in auto_strips:
                auto_strips.append(st)

        for it in mode.get("items", []):
            kind = it.get("kind")
            if kind in ("res", "ccap", "wire", "2dw", "button"):
                rk1, v1 = normalize_row(it.get("r1"), it.get("y1"))
                rk2, v2 = normalize_row(it.get("r2"), it.get("y2"))
                if v1 is not None:
                    it["y1"] = v1
                if v2 is not None:
                    it["y2"] = v2
                mark_strip(it.get("c1"), rk1)
                mark_strip(it.get("c2"), rk2)
                if kind == "res" and not it.get("bands") and it.get("value"):
                    bands = parse_resistance_bands(it["value"])
                    if bands:
                        it["bands"] = bands
            elif kind == "ecap":
                rkp, vp = normalize_row(it.get("rPos"), it.get("yPos"))
                rkn, vn = normalize_row(it.get("rNeg"), it.get("yNeg"))
                if vp is not None:
                    it["yPos"] = vp
                if vn is not None:
                    it["yNeg"] = vn
                mark_strip(it.get("cPos"), rkp)
                mark_strip(it.get("cNeg"), rkn)
            elif kind in ("diode", "led"):
                rka, va = normalize_row(it.get("rA"), it.get("yA"))
                rkk, vk = normalize_row(it.get("rK"), it.get("yK"))
                if va is not None:
                    it["yA"] = va
                if vk is not None:
                    it["yK"] = vk
                mark_strip(it.get("cA"), rka)
                mark_strip(it.get("cK"), rkk)
            elif kind in ("to92", "pot"):
                rk, v = normalize_row(it.get("r"), it.get("y"))
                if v is not None:
                    it["y"] = v
                for c_key in ("c1", "c2", "c3"):
                    mark_strip(it.get(c_key), rk)
            elif kind == "dip":
                c0, n = it.get("c"), it.get("n", 4)
                for off in range(n):
                    mark_strip(c0 + off, "E")
                    mark_strip(c0 + off, "F")
            elif kind == "note":
                rk, v = normalize_row(it.get("r"), it.get("y"))
                if v is not None:
                    it["y"] = v

        inst = mode.get("inst") or {}
        if inst:
            if inst.get("sigC") is not None:
                srk, sv = normalize_row(inst.get("sigR"), inst.get("sigY", 5.2))
                if sv is not None:
                    inst["sigY"] = sv
                mark_strip(inst["sigC"], srk)
            if inst.get("ch1C") is not None:
                rk1, v1 = normalize_row(inst.get("ch1R"), inst.get("ch1Y"))
                if v1 is not None:
                    inst["ch1Y"] = v1
                mark_strip(inst["ch1C"], rk1)
            if inst.get("ch2C") is not None:
                rk2, v2 = normalize_row(inst.get("ch2R"), inst.get("ch2Y"))
                if v2 is not None:
                    inst["ch2Y"] = v2
                mark_strip(inst["ch2C"], rk2)

        for idx, st in enumerate(auto_strips):
            active_cols[st] = AUTO_PALETTE[idx % len(AUTO_PALETTE)]
        mode["activeCols"] = active_cols

        if not mode.get("keyCols"):
            kc = sorted({int(k.split("-")[0]) for k in active_cols if "-" in k and k.split("-")[0].isdigit()})
            mode["keyCols"] = kc

    return data


def compile_html(raw_data, embed=False):
    norm = normalize_for_render(raw_data)
    title = norm.get("title", "3D 面包板实板搭接模型")
    subtitle = norm.get("subtitle", "")
    html = (
        HTML_TEMPLATE
        .replace("__TITLE__", title)
        .replace("__SUBTITLE__", subtitle)
        .replace("__HEAD_STYLE__", (STYLE_EMBED if embed else STYLE_STANDALONE) + "\n" + STYLE_UI)
        .replace("__BODY_CLASS__", "bg-transparent text-[var(--foreground)] antialiased p-0 m-0 select-none" if embed else "")
        .replace("__MODEL_JSON__", json.dumps(norm, ensure_ascii=False))
    )
    return html


def main():
    parser = argparse.ArgumentParser(description="校验并编译课程实验 JSON 为零依赖 3D 交互面包板 HTML")
    parser.add_argument("input_json", help="输入电路 JSON 文件路径")
    parser.add_argument("-o", "--output", help="输出 HTML 文件路径（默认同目录同名 .html）")
    parser.add_argument("--embed", action="store_true", help="输出轻量透明内嵌样式（适配对话内嵌组件）")
    parser.add_argument("--skip-validate", action="store_true", help="跳过电气 DRC 校验（不推荐）")
    args = parser.parse_args()

    in_path = Path(args.input_json)
    if not in_path.exists():
        print(f"ERROR: 找不到输入文件 {in_path}", file=sys.stderr)
        sys.exit(2)

    data = json.loads(in_path.read_text(encoding="utf-8"))

    if not args.skip_validate:
        errors, warnings = validate_model(data)
        for w in warnings:
            print("WARN :", w)
        for e in errors:
            print("ERROR:", e)
        if errors:
            print(f"\nBUILD ABORTED: 电气/孔位校验发现 {len(errors)} 项硬错误，拒绝生成错误电路！", file=sys.stderr)
            sys.exit(1)

    out_path = Path(args.output) if args.output else in_path.with_suffix(".html")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    html = compile_html(data, embed=args.embed)
    out_path.write_text(html, encoding="utf-8")
    print(f"OK: 已生成 3D 交互模型 ({len(html):,} bytes) -> {out_path}")


if __name__ == "__main__":
    main()
