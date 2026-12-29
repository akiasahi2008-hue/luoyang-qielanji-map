# -*- coding: utf-8 -*-
"""Phase 2 (T2-1): data/places_specs/*.json と原文（親フォルダ 原文/）を照合し、data/places.json を生成する。

- 原文句（source_text）が指定巻・row の原文行に部分文字列として実在しない場合は、
  エラーを表示して **生成を中止** する（places.json は書き換えない）。
- 配置: placement.type = "xy"（明示座標）／"fang"（里坊rect内の rx,ry）／"area"（区域rect内の rx,ry）。
  rect は data/fang.json・data/areas.json（T1-1）を参照する。
- 実行: python -X utf8 scripts/generate_places.py
        python -X utf8 scripts/generate_places.py --check
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, OrderedDict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT.parent
SPEC_DIR = ROOT / "data" / "places_specs"
OUT = ROOT / "data" / "places.json"
SPEC_FILES = ["vol0.json", "vol1.json", "vol2.json", "vol3.json", "vol4.json", "vol5.json", "temples.json"]
IDS = ["序", "巻1", "巻2", "巻3", "巻4", "巻5"]
KINDS = ["寺", "宮殿", "台閣", "官署", "礼制", "邸宅", "門", "池園", "橋", "水利", "その他"]
STATUSES = ["配置", "未配置", "郭外"]
CONFS = ["高", "中", "低"]


def read_orig() -> dict[str, list[str]]:
    d = {}
    for cid in IDS:
        ls = [l.rstrip("\r\n") for l in (SRC / "原文" / f"{cid}.txt").read_text(encoding="utf-8-sig").splitlines() if l.strip()]
        d[cid] = ls
    return d


def build() -> tuple[dict, list[str]]:
    orig = read_orig()
    fang = json.loads((ROOT / "data" / "fang.json").read_text(encoding="utf-8"))
    areas = json.loads((ROOT / "data" / "areas.json").read_text(encoding="utf-8"))
    fang_rect = {f["id"]: f.get("rect") for f in fang["fang"] if f.get("rect")}
    area_rect = {a["id"]: a["rect"] for a in areas["areas"]}
    ve = areas["coordinate_system"]["view_extent"]

    errs: list[str] = []
    records: list[dict] = []
    seen_ids: set[str] = set()
    for fn in SPEC_FILES:
        p = SPEC_DIR / fn
        if not p.is_file():
            errs.append(f"スペックファイルが無い: {fn}")
            continue
        spec = json.loads(p.read_text(encoding="utf-8"))
        for w in spec.get("facilities", []):
            fid = w.get("id", "?")
            name = w.get("name", "?")
            label = f"{fn}:{fid}({name})"
            for k in ["id", "name", "kind", "subtype", "volume", "row", "source_text", "placement_status", "confidence", "basis"]:
                if k not in w or (k not in ("note",) and w.get(k) in (None, "")):
                    errs.append(f"{label}: 必須項目 {k} が空")
            if fid in seen_ids:
                errs.append(f"{label}: id 重複")
            seen_ids.add(fid)
            if w.get("kind") not in KINDS:
                errs.append(f"{label}: kind 不正 {w.get('kind')}")
            if w.get("placement_status") not in STATUSES:
                errs.append(f"{label}: placement_status 不正 {w.get('placement_status')}")
            if w.get("confidence") not in CONFS:
                errs.append(f"{label}: confidence 不正 {w.get('confidence')}")
            vol, row = w.get("volume"), w.get("row")
            if vol not in IDS or not isinstance(row, int) or not (0 <= row < len(orig[vol]) - 2):
                errs.append(f"{label}: volume/row 不正 {vol} r{row}")
                continue
            line_no = row + 3
            line = orig[vol][row + 2]
            if w["source_text"] not in line:
                errs.append(f"{label}: source_text が原文 {vol} 行{line_no}(row {row}) に存在しない: 「{w['source_text']}」")
                continue
            x = y = None
            status = w["placement_status"]
            pl = w.get("placement")
            if status == "配置":
                if not pl:
                    errs.append(f"{label}: 配置なのに placement が無い")
                    continue
                t = pl.get("type")
                if t == "xy":
                    x, y = float(pl["x"]), float(pl["y"])
                elif t == "fang":
                    r = fang_rect.get(pl.get("anchor_id"))
                    if not r:
                        errs.append(f"{label}: fang anchor が無い {pl.get('anchor_id')}")
                        continue
                    rx, ry = float(pl["rx"]), float(pl["ry"])
                    if not (0 <= rx <= 1 and 0 <= ry <= 1):
                        errs.append(f"{label}: rx/ry が0..1外")
                        continue
                    x, y = r["x"] + rx * r["w"], r["y"] + ry * r["h"]
                elif t == "area":
                    r = area_rect.get(pl.get("anchor_id"))
                    if not r:
                        errs.append(f"{label}: area anchor が無い {pl.get('anchor_id')}")
                        continue
                    rx, ry = float(pl["rx"]), float(pl["ry"])
                    if not (0 <= rx <= 1 and 0 <= ry <= 1):
                        errs.append(f"{label}: rx/ry が0..1外")
                        continue
                    x, y = r["x"] + rx * r["w"], r["y"] + ry * r["h"]
                else:
                    errs.append(f"{label}: placement.type 不正 {t}")
                    continue
                if not (ve["x0"] <= x <= ve["x1"] and ve["y0"] <= y <= ve["y1"]):
                    errs.append(f"{label}: 座標が view_extent 外 ({x},{y})")
                    continue
            else:
                if pl:
                    errs.append(f"{label}: {status} なのに placement がある")
                x = y = None
            rec = OrderedDict()
            rec["id"] = fid
            rec["name"] = name
            rec["kind"] = w["kind"]
            rec["subtype"] = w["subtype"]
            rec["volume"] = vol
            rec["row"] = row
            rec["line"] = line_no
            rec["source_text"] = w["source_text"]
            rec["pos_text"] = w.get("pos_text", "")
            rec["ward"] = w.get("ward", "")
            rec["area"] = w.get("area", "")
            rec["status"] = status
            rec["x"] = None if x is None else round(x, 1)
            rec["y"] = None if y is None else round(y, 1)
            rec["confidence"] = w["confidence"]
            rec["basis"] = w["basis"]
            rec["note"] = w.get("note", "")
            rec["link"] = f"../和訳/{vol}.html#row-{row}"
            rec["spec"] = fn
            records.append(rec)

    # 寺院83の内訳検証（立条44・傍及25・郭外14）
    tcount = Counter(r["subtype"] for r in records if r["kind"] == "寺")
    if tcount.get("立条") != 44 or tcount.get("傍及") != 25 or tcount.get("郭外") != 14:
        errs.append(f"寺院の内訳が立条44・傍及25・郭外14でない: {dict(tcount)}")
    if sum(1 for r in records if r["kind"] == "寺") != 83:
        errs.append("寺院が83件でない")

    # 並び: 巻順 → 種別順 → row → id
    ki = {k: i for i, k in enumerate(KINDS)}
    vi = {v: i for i, v in enumerate(IDS)}
    records.sort(key=lambda r: (vi[r["volume"]], ki[r["kind"]], r["row"], r["id"]))

    by_kind = OrderedDict((k, sum(1 for r in records if r["kind"] == k)) for k in KINDS)
    by_conf = OrderedDict((c, sum(1 for r in records if r["confidence"] == c)) for c in CONFS)
    by_status = OrderedDict((s, sum(1 for r in records if r["status"] == s)) for s in STATUSES)
    by_vol = OrderedDict()
    for v in IDS:
        rs = [r for r in records if r["volume"] == v]
        by_vol[v] = {
            "total": len(rs),
            "by_kind": {k: sum(1 for r in rs if r["kind"] == k) for k in KINDS if any(r["kind"] == k for r in rs)},
            "by_confidence": {c: sum(1 for r in rs if r["confidence"] == c) for c in CONFS},
            "by_status": {s: sum(1 for r in rs if r["status"] == s) for s in STATUSES if any(r["status"] == s for r in rs)},
        }
    temple_sub = OrderedDict((s, sum(1 for r in records if r["kind"] == "寺" and r["subtype"] == s)) for s in ["立条", "傍及", "郭外"])

    out = OrderedDict()
    out["_note"] = "Phase 2 (T2-1) 施設データ。scripts/generate_places.py による自動生成物（手編集禁止）。編集は data/places_specs/ へ。全 source_text を親フォルダ原文/と照合済み。"
    out["schema_version"] = "1.0"
    out["generated_at"] = "2026-12-30"
    out["generator"] = "scripts/generate_places.py"
    out["coordinate_system"] = {"origin": "宮前閶闔門（宮城正門）の中心", "x": "東（m）", "y": "南（m）", "li_m": 502.2}
    out["kinds"] = KINDS
    out["summary"] = {
        "total": len(records),
        "by_kind": dict(by_kind),
        "by_confidence": dict(by_conf),
        "by_status": dict(by_status),
        "by_volume": by_vol,
        "temples": {"total": sum(temple_sub.values()), "by_subtype": dict(temple_sub)},
        "unplaced": [{"id": r["id"], "name": r["name"], "kind": r["kind"], "volume": r["volume"], "row": r["row"]} for r in records if r["status"] == "未配置"],
        "guowai": [{"id": r["id"], "name": r["name"], "volume": r["volume"], "row": r["row"], "note": r["note"]} for r in records if r["status"] == "郭外"],
    }
    out["places"] = records
    return out, errs


def dump(obj: dict) -> str:
    return json.dumps(obj, ensure_ascii=False, indent=2) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    obj, errs = build()
    if errs:
        print("ERROR: 原文照合・整合チェックに失敗したため生成を中止しました（data/places.json は変更していません）")
        for e in errs:
            print("  -", e)
        return 1
    text = dump(obj)
    if args.check:
        if not OUT.is_file() or json.loads(OUT.read_text(encoding="utf-8")) != obj:
            print("NG: data/places.json がスペックと一致しない。python -X utf8 scripts/generate_places.py を実行すること。")
            return 1
        print(f"OK: data/places.json は最新（{obj['summary']['total']}件）")
        return 0
    OUT.write_text(text, encoding="utf-8", newline="\n")
    s = obj["summary"]
    print("generated:", OUT.relative_to(ROOT), "total=", s["total"], "by_kind=", s["by_kind"])
    print("  conf=", s["by_confidence"], "status=", s["by_status"], "temples=", s["temples"])
    for v, d in s["by_volume"].items():
        print(f"  {v}: total={d['total']} kind={d['by_kind']} conf={d['by_confidence']} status={d['by_status']}")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
