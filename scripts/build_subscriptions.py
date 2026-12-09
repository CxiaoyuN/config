#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把仓库里的 .py / .js 影视脚本生成 TVBox 订阅配置。

输入：
  xiaoguopy/*.py   → subscriptions/py.json
  xiaoguojs/*.js   → subscriptions/js.json
  moyipython/*.py  → subscriptions/moyi-py.json（iDuanJu 桌面版自带的 50 个 py 源）

输出格式（App 的 ApiConfig 认这个）：
  {"sites": [{"key":..., "name":..., "type":3, "api":"https://raw.../xx.py"}]}

每条 key 用稳定的 ASCII 标识（文件名去后缀，非 ASCII 用 md5 兜底），
避免中文/emoji 文件名当 key 时被 App 当成非法线路丢掉。
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW_BASE = "https://raw.githubusercontent.com/CxiaoyuN/config/main/"


def _key(file_name: str, prefix: str) -> str:
    stem = re.sub(r"\.(py|js)$", "", file_name, flags=re.I)
    ascii_stem = re.sub(r"[^A-Za-z0-9_-]", "", stem)
    if ascii_stem and len(ascii_stem) <= 40:
        return f"{prefix}_{ascii_stem}"
    h = hashlib.md5(file_name.encode("utf-8")).hexdigest()[:10]
    return f"{prefix}_{h}"


def _load_display_names(directory: Path) -> dict[str, str]:
    """从 xiaoguo.json 读 文件名 → 显示名；中文名更友好。"""
    manifest = directory / "xiaoguo.json"
    if not manifest.is_file():
        return {}
    try:
        data = json.loads(manifest.read_text(encoding="utf-8"))
    except Exception:
        return {}
    names: dict[str, str] = {}
    for row in data.get("sources", []):
        if not isinstance(row, dict):
            continue
        url = str(row.get("url") or "").replace("\\", "/").split("/")[-1]
        name = str(row.get("name") or "").strip()
        if url and name:
            names[url.lower()] = name
    return names


def build(directory: Path, suffix: str, prefix: str) -> list[dict]:
    names = _load_display_names(directory)
    sites: list[dict] = []
    for f in sorted(directory.iterdir(), key=lambda p: p.name.lower()):
        if not f.is_file() or f.suffix.lower() != suffix:
            continue
        if f.name.lower() == "xiaoguo.json":
            continue
        api = RAW_BASE + directory.name + "/" + f.name
        sites.append({
            "key": _key(f.name, prefix),
            "name": names.get(f.name.lower(), f.stem),
            "type": 3,
            "api": api,
            "searchable": 1,
            "filterable": 1,
            "quickSearch": 0,
        })
    return sites


def main() -> None:
    out_dir = ROOT / "subscriptions"
    out_dir.mkdir(exist_ok=True)

    py_sites = build(ROOT / "xiaoguopy", ".py", "py")
    js_sites = build(ROOT / "xiaoguojs", ".js", "js")

    (out_dir / "py.json").write_text(
        json.dumps({"sites": py_sites}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    (out_dir / "js.json").write_text(
        json.dumps({"sites": js_sites}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"[ok] py.json: {len(py_sites)} sites")
    print(f"[ok] js.json: {len(js_sites)} sites")

    moyi_sites = build(ROOT / "moyipython", ".py", "moyi")
    (out_dir / "moyi-py.json").write_text(
        json.dumps({"sites": moyi_sites}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"[ok] moyi-py.json: {len(moyi_sites)} sites")


if __name__ == "__main__":
    main()
