#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
多实验 3D 实板搭接总导航页生成器（零依赖单文件侧边栏容器）
用法：
  python build_hub.py --dir <包含多个3D模型html的目录> --title "《模拟电子线路》全套3D导航" -o 00_总导航.html
"""

import argparse
import json
import re
from pathlib import Path


def extract_title(html_path: Path) -> str:
    txt = html_path.read_text(encoding="utf-8", errors="ignore")
    m = re.search(r"<title>(.*?)</title>", txt, re.IGNORECASE | re.DOTALL)
    return m.group(1).strip() if m else html_path.stem


def build_hub(html_files, hub_title, output_path: Path):
    nav_items = []
    for f in html_files:
        rel = f.name
        nav_items.append({"file": rel, "title": extract_title(f)})

    hub_html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>{hub_title}</title>
<style>
  *{{box-sizing:border-box;}}
  body{{margin:0;background:#090d16;color:#e2e8f0;font-family:"Microsoft YaHei",system-ui,sans-serif;display:flex;height:100vh;overflow:hidden;}}
  .side{{width:310px;background:#0f172a;border-right:1px solid #334155;display:flex;flex-direction:column;padding:12px 10px;gap:6px;overflow-y:auto;}}
  .side h1{{font-size:15px;margin:2px 4px 8px;color:#38bdf8;line-height:1.4;}}
  .nav-btn{{text-align:left;background:#1e293b;color:#cbd5e1;border:1px solid #334155;border-radius:7px;padding:9px 10px;font-size:12.5px;cursor:pointer;line-height:1.4;}}
  .nav-btn:hover{{border-color:#64748b;color:#fff;}}
  .nav-btn.active{{background:#2563eb;color:#fff;border-color:#60a5fa;font-weight:600;}}
  .main{{flex:1;display:flex;flex-direction:column;background:#090d16;}}
  iframe{{flex:1;width:100%;border:0;background:#090d16;}}
</style>
</head>
<body>
  <aside class="side">
    <h1>{hub_title}</h1>
    <div id="nav"></div>
  </aside>
  <main class="main">
    <iframe id="viewer" src="{nav_items[0]['file'] if nav_items else ''}"></iframe>
  </main>
<script>
const ITEMS = {json.dumps(nav_items, ensure_ascii=False)};
const nav = document.getElementById('nav');
const viewer = document.getElementById('viewer');
ITEMS.forEach((it, i) => {{
  const b = document.createElement('button');
  b.className = 'nav-btn' + (i === 0 ? ' active' : '');
  b.textContent = it.title;
  b.onclick = () => {{
    document.querySelectorAll('.nav-btn').forEach(x => x.classList.remove('active'));
    b.classList.add('active');
    viewer.src = it.file;
  }};
  nav.appendChild(b);
}});
</script>
</body>
</html>"""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(hub_html, encoding="utf-8")
    print(f"OK: 已生成多实验总导航页（共收录 {len(nav_items)} 个 3D 模型）-> {output_path}")


def main():
    parser = argparse.ArgumentParser(description="将同一目录下多个 3D 面包板 HTML 合并为侧边栏总导航页")
    parser.add_argument("--dir", required=True, help="存放 3D 模型 HTML 的目录")
    parser.add_argument("--title", default="课程实验 3D 实板搭接总导航", help="导航页总标题")
    parser.add_argument("-o", "--output", help="输出路径（默认为目录下 00_课程3D实板搭接总导航.html）")
    args = parser.parse_args()

    d = Path(args.dir)
    out = Path(args.output) if args.output else (d / "00_课程3D实板搭接总导航.html")
    htmls = sorted([p for p in d.glob("*.html") if p.resolve() != out.resolve()])
    if not htmls:
        raise SystemExit(f"ERROR: 目录 {d} 中未找到任何 HTML 文件")
    build_hub(htmls, args.title, out)


if __name__ == "__main__":
    main()
