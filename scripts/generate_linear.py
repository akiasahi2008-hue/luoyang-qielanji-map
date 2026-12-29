# -*- coding: utf-8 -*-
"""Phase 3 (T3-1): data/streets_spec.json・data/water_spec.json を原文と照合し、
data/streets.json・data/water.json を生成する。

- すべての source_refs の source_text が親フォルダ 原文/ の該当巻・row行に存在しなければ生成を中止する。
- 街路・水系の線形は模式（推定）。長さは座標から計算した参考値。
- 実行: python -X utf8 scripts/generate_linear.py / --check
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from collections import Counter, OrderedDict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT.parent
IDS = ["序", "巻1", "巻2", "巻3", "巻4", "巻5"]


def read_orig():
    return {cid: [l.rstrip("\r\n") for l in (SRC / "原文" / f"{cid}.txt").read_text(encoding="utf-8-sig").splitlines() if l.strip()] for cid in IDS}


def read_html_rows():
    import re
    return {cid: set(int(x) for x in re.findall(r'id="row-(\d+)"', (SRC / "和訳" / f"{cid}.html").read_text(encoding="utf-8-sig"))) for cid in IDS}


def dist(a, b):
    return math.hypot(b[0] - a[0], b[1] - a[1])


def geom_length(g):
    t = g.get("type")
    if t == "line":
        return round(dist((g["x1"], g["y1"]), (g["x2"], g["y2"])), 1)
    if t == "polyline":
        pts = g["points"]
        return round(sum(dist(pts[i], pts[i + 1]) for i in range(len(pts) - 1)), 1)
    if t == "ellipse":
        return None
    return None


def build(kind: str):
    orig = read_orig()
    hrows = read_html_rows()
    areas = json.loads((ROOT / "data" / "areas.json").read_text(encoding="utf-8"))
    ve = areas["coordinate_system"]["view_extent"]
    spec_file = ROOT / "data" / ("streets_spec.json" if kind == "street" else "water_spec.json")
    key = "streets" if kind == "street" else "water"
    spec = json.loads(spec_file.read_text(encoding="utf-8"))
    items = spec[key]
    errs, out = [], []
    seen = set()
    for w in items:
        wid = w.get("id", "?")
        lab = f"{wid}({w.get('name', '?')})"
        for k in ["id", "name", "kind" if kind == "water" else "term_status", "confidence", "geometry", "source_refs", "basis", "note"]:
            if k not in w or w.get(k) in (None, "", []):
                errs.append(f"{lab}: 必須項目 {k} が空")
        if wid in seen:
            errs.append(f"{lab}: id 重複")
        seen.add(wid)
        if w.get("confidence") not in ("高", "中", "低"):
            errs.append(f"{lab}: confidence 不正")
        g = w.get("geometry") or {}
        t = g.get("type")
        pts = []
        if t == "line":
            pts = [[g["x1"], g["y1"]], [g["x2"], g["y2"]]]
        elif t == "polyline":
            pts = g["points"]
            if len(pts) < 2:
                errs.append(f"{lab}: points が2点未満")
        elif t == "ellipse":
            if not (g.get("rx", 0) > 0 and g.get("ry", 0) > 0):
                errs.append(f"{lab}: ellipse rx/ry 不正")
            pts = [[g["cx"] - g["rx"], g["cy"] - g["ry"]], [g["cx"] + g["rx"], g["cy"] + g["ry"]]]
        else:
            errs.append(f"{lab}: geometry.type 不正 {t}")
            continue
        for p in pts:
            if not (ve["x0"] <= p[0] <= ve["x1"] and ve["y0"] <= p[1] <= ve["y1"]):
                errs.append(f"{lab}: 座標が view_extent 外 {p}")
        refs = w.get("source_refs") or []
        if not refs:
            errs.append(f"{lab}: source_refs が空")
        for r in refs:
            v, row, q = r.get("volume"), r.get("row"), r.get("source_text", "")
            if v not in IDS or not isinstance(row, int) or not (0 <= row < len(orig[v]) - 2):
                errs.append(f"{lab}: source_ref の volume/row 不正")
                continue
            if q not in orig[v][row + 2]:
                errs.append(f"{lab}: source_text が原文 {v} row {row} に無い: 「{q}」")
            if row not in hrows[v]:
                errs.append(f"{lab}: 和訳HTMLに row-{row} が無い")
        rec = OrderedDict()
        rec["id"] = wid
        rec["name"] = w["name"]
        rec["short_name"] = w.get("short_name") or w["name"]
        rec["kind"] = w.get("kind", "街路")
        if kind == "street":
            rec["aliases"] = w.get("aliases", [])
            rec["term_status"] = w.get("term_status", "原文表記")
            rec["width_m"] = float(w["width_m"]) if w.get("width_m") is not None else None
            rec["width_basis"] = w.get("width_basis", "")
        else:
            rec["aliases"] = w.get("aliases", [])
            rec["term_status"] = w.get("term_status", "原文表記")
            rec["width_m"] = float(w["width_m"]) if w.get("width_m") is not None else None
            rec["width_basis"] = w.get("width_basis", "")
        rec["original_terms"] = w.get("original_terms", "")
        rec["geometry"] = g
        rec["length_m"] = geom_length(g)
        rec["confidence"] = w["confidence"]
        rec["basis"] = w["basis"]
        rec["note"] = w.get("note", "")
        rec["source_refs"] = [OrderedDict([("volume", r["volume"]), ("row", r["row"]), ("line", r["row"] + 3), ("source_text", r["source_text"]), ("link", f"../和訳/{r['volume']}.html#row-{r['row']}")]) for r in refs]
        out.append(rec)
    conf = Counter(x["confidence"] for x in out)
    obj = OrderedDict()
    obj["_note"] = (f"Phase 3 (T3-1) {'主要街路' if kind == 'street' else '水系'}データ。scripts/generate_linear.py による自動生成物（手編集禁止）。編集は data/{'streets_spec.json' if kind == 'street' else 'water_spec.json'} へ。全 source_text を原文と照合済み。線形は模式。")
    obj["schema_version"] = "1.0"
    obj["generated_at"] = "2026-12-30"
    obj["generator"] = "scripts/generate_linear.py"
    obj["summary"] = OrderedDict([
        ("total", len(out)),
        ("by_confidence", {c: conf.get(c, 0) for c in ("高", "中", "低")}),
    ])
    if kind == "street":
        obj["summary"]["total_length_m"] = round(sum(x["length_m"] or 0 for x in out), 1)
        obj["summary"]["by_term_status"] = dict(Counter(x["term_status"] for x in out))
    else:
        obj["summary"]["by_kind"] = dict(Counter(x["kind"] for x in out))
    obj[key] = out
    return obj, errs


def dump(o):
    return json.dumps(o, ensure_ascii=False, indent=2) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    ok = True
    for kind, outname in (("street", "streets.json"), ("water", "water.json")):
        obj, errs = build(kind)
        if errs:
            print(f"ERROR: {kind} の原文照合・整合チェックに失敗したため生成を中止しました")
            for e in errs:
                print("  -", e)
            ok = False
            continue
        out = ROOT / "data" / outname
        if args.check:
            if not out.is_file() or json.loads(out.read_text(encoding="utf-8")) != obj:
                print(f"NG: data/{outname} が最新でない")
                ok = False
            else:
                print(f"OK: data/{outname} は最新（{obj['summary']['total']}件）")
        else:
            out.write_text(dump(obj), encoding="utf-8", newline="\n")
            print("generated:", out.relative_to(ROOT), obj["summary"])
    return 0 if ok else 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
