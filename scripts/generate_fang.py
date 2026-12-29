# -*- coding: utf-8 -*-
"""Phase 1 (T1-1): data/fang_source.json と方眼定義から data/fang.json を生成する。

- 座標: 宮前閶闔門（宮城正門）中心を原点 (0,0)、x東・y南（メートル）。
- 1里 = 502.2m（北魏前尺0.279m × 6尺/歩 × 300歩/里）。
- 配置は1里四方の方眼セル（模式）。実測の坊境界ではない。
- 手編集禁止: data/fang.json は本スクリプトの生成物。編集は data/fang_source.json に対して行う。
- 実行: python -X utf8 scripts/generate_fang.py
        python -X utf8 scripts/generate_fang.py --check  # 生成物との一致確認のみ
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, OrderedDict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "data" / "fang_source.json"
OUT = ROOT / "data" / "fang.json"
IDS = ["巻1", "巻2", "巻3", "巻4", "巻5"]


def cell_rect(grid: dict, placement: dict) -> dict:
    li = float(grid["li_m"])
    g = placement["grid"]
    spec = grid[g]
    if "col" in placement:
        c0 = c1 = int(placement["col"])
        r0 = r1 = int(placement["row"])
    else:
        c0, c1 = int(placement["col0"]), int(placement["col1"])
        r0, r1 = int(placement["row0"]), int(placement["row1"])
    if not (0 <= c0 <= c1 < spec["cols"] and 0 <= r0 <= r1 < spec["rows"]):
        raise ValueError(f"セル範囲外: {placement}")
    x = float(spec["x0"]) + c0 * li
    y = float(spec["y0"]) + r0 * li
    w = (c1 - c0 + 1) * li
    h = (r1 - r0 + 1) * li
    grid_name = {"outer": "外", "south": "南"}[g]
    if c0 == c1:
        col_txt = f"列{c0 + 1}"
    else:
        col_txt = f"列{c0 + 1}–{c1 + 1}"
    if r0 == r1:
        row_txt = f"行{r0 + 1}"
    else:
        row_txt = f"行{r0 + 1}–{r1 + 1}"
    return {"x": round(x, 1), "y": round(y, 1), "w": round(w, 1), "h": round(h, 1), "grid_cell": f"{grid_name} {col_txt} {row_txt}"}


def label_size(name: str, rect: dict, li: float) -> float:
    multi = rect["w"] > li * 1.5 or rect["h"] > li * 1.5
    if multi:
        return 140.0
    n = len(name)
    if n <= 2:
        return 120.0
    if n == 3:
        return 98.0
    return 80.0


def build() -> dict:
    src = json.loads(SRC.read_text(encoding="utf-8"))
    grid = dict(src["grid_spec"])
    li = float(grid["li_m"])
    cs = src["coordinate_system"]
    if abs(float(cs["li_m"]) - li) > 1e-9:
        raise ValueError("coordinate_system.li_m と grid_spec.li_m が一致しない")
    fang = []
    for w in src["fang"]:
        rec = OrderedDict()
        rec["id"] = w["id"]
        rec["name"] = w["name"]
        rec["kind"] = w["kind"]
        rec["aliases"] = w.get("aliases", [])
        rec["volume"] = w["volume"]
        rec["row"] = w["row"]
        rec["line"] = w["row"] + 3
        rec["source_text"] = w["source_text"]
        rec["link"] = f"../和訳/{w['volume']}.html#row-{w['row']}"
        rec["note"] = w.get("note", "")
        rec["status"] = w["status"]
        rec["confidence"] = w["confidence"]
        rec["basis"] = w["basis"]
        if w.get("placement"):
            rect = cell_rect(grid, w["placement"])
            rec["grid"] = w["placement"]["grid"]
            rec["grid_cell"] = rect["grid_cell"]
            rec["rect"] = {k: rect[k] for k in ("x", "y", "w", "h")}
            rec["center"] = [round(rect["x"] + rect["w"] / 2, 1), round(rect["y"] + rect["h"] / 2, 1)]
            rec["label_size"] = label_size(w["name"], rect, li)
        else:
            rec["grid"] = None
            rec["grid_cell"] = None
            rec["rect"] = None
            rec["center"] = None
            rec["label_size"] = None
        fang.append(rec)

    placed = [f for f in fang if f["rect"]]
    unplaced = [f for f in fang if not f["rect"]]
    conf = Counter(f["confidence"] for f in fang)
    by_vol = OrderedDict((v, 0) for v in IDS)
    for f in fang:
        if f["volume"] in by_vol:
            by_vol[f["volume"]] += 1
    out = OrderedDict()
    out["_note"] = "Phase 1 (T1-1) 里坊データ。scripts/generate_fang.py による自動生成物（手編集禁止）。編集は data/fang_source.json へ。"
    out["schema_version"] = src["schema_version"]
    out["generated_at"] = src["generated_at"]
    out["generator"] = "scripts/generate_fang.py"
    out["coordinate_system"] = cs
    out["grid"] = {
        "li_m": li,
        "outer": dict(grid["outer"]),
        "south": dict(grid["south"]),
        "outer_cells": grid["outer"]["cols"] * grid["outer"]["rows"],
        "south_cells": grid["south"]["cols"] * grid["south"]["rows"],
        "total_cells": grid["outer"]["cols"] * grid["outer"]["rows"] + grid["south"]["cols"] * grid["south"]["rows"],
        "note": grid["note"],
    }
    out["summary"] = {
        "total": len(fang),
        "ri": sum(1 for f in fang if f["kind"] == "里"),
        "fang": sum(1 for f in fang if f["kind"] == "坊"),
        "placed": len(placed),
        "unplaced": len(unplaced),
        "by_confidence": {k: conf.get(k, 0) for k in ("高", "中", "低")},
        "by_confidence_placed": {k: sum(1 for f in placed if f["confidence"] == k) for k in ("高", "中", "低")},
        "by_volume": dict(by_vol),
    }
    out["fang"] = fang
    out["unplaced"] = [OrderedDict([("id", f["id"]), ("name", f["name"]), ("volume", f["volume"]), ("row", f["row"]), ("source_text", f["source_text"]), ("reason", f["basis"]), ("link", f["link"])]) for f in unplaced]
    return out


def dump(obj: dict) -> str:
    return json.dumps(obj, ensure_ascii=False, indent=2) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser(description="Generate data/fang.json from data/fang_source.json")
    ap.add_argument("--check", action="store_true", help="生成物と一致するか検査のみ（書き込まない）")
    args = ap.parse_args()
    obj = build()
    text = dump(obj)
    if args.check:
        if not OUT.is_file():
            print(f"NG: {OUT} が存在しない")
            return 1
        cur = json.loads(OUT.read_text(encoding="utf-8"))
        if cur != obj:
            print("NG: data/fang.json が fang_source.json と一致しない。python -X utf8 scripts/generate_fang.py を実行すること。")
            return 1
        print(f"OK: data/fang.json は最新（{obj['summary']['total']}件 = 配置{obj['summary']['placed']} + 未配置{obj['summary']['unplaced']}）")
        return 0
    OUT.write_text(text, encoding="utf-8", newline="\n")
    s = obj["summary"]
    print(f"generated: {OUT.relative_to(ROOT)}  total={s['total']} (里{s['ri']}/坊{s['fang']}) placed={s['placed']} unplaced={s['unplaced']} conf={s['by_confidence']}")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
