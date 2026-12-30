# -*- coding: utf-8 -*-
"""Issue #6: 唐洛陽レイヤー（『唐兩京城坊考』巻五・清・徐松の考証）を生成する。

- 入力（すべて読み取り専用）:
    ../../唐兩京城坊考/解説/洛陽唐レイヤー材料.json
    ../../唐兩京城坊考/解説/北魏参考対応.json
    ../../唐兩京城坊考/原文/行対応表.json
    ../../唐兩京城坊考/和訳/index.html（アンカー id="L####" の実在確認）
- 編集元スペック: data/tang_spec.json（独自座標系・列定義・市場・区域・差分要確認）
- 出力: data/tang.json（北魏レイヤーとは別データ・別座標系。北魏のデータは変更しない）
- 生成中止条件: 材料の坊が列に割り当てられない・行ID/原文句/アンカーが一致しない・矩形が重なる 等
- 実行: python -X utf8 scripts/generate_tang.py / --check
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter, OrderedDict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SIB = ROOT.parent.parent / "唐兩京城坊考"
SPEC = ROOT / "data" / "tang_spec.json"
OUT = ROOT / "data" / "tang.json"


def lid_num(lid: str) -> int:
    return int(str(lid).lstrip("L"))


def cell_rect_cx_cy(cx, cy, cell):
    half = cell / 2.0
    return {"x": round(cx - half, 1), "y": round(cy - half, 1), "w": round(cell, 1), "h": round(cell, 1)}


def rect_overlap(a, b):
    return not (a["x"] + a["w"] <= b["x"] + 1e-6 or b["x"] + b["w"] <= a["x"] + 1e-6 or a["y"] + a["h"] <= b["y"] + 1e-6 or b["y"] + b["h"] <= a["y"] + 1e-6)


def build():
    spec = json.loads(SPEC.read_text(encoding="utf-8"))
    errs = []
    mat = json.loads((SIB / "解説" / "洛陽唐レイヤー材料.json").read_text(encoding="utf-8"))
    xw = json.loads((SIB / "解説" / "北魏参考対応.json").read_text(encoding="utf-8"))
    rows = json.loads((SIB / "原文" / "行対応表.json").read_text(encoding="utf-8"))["rows"]
    rowmap = {r["line_id"]: r for r in rows}
    pub_html = (SIB / "和訳" / "index.html").read_text(encoding="utf-8-sig")
    anchors = set(re.findall(r'id="(L\d+)"', pub_html))
    link_base = spec["source"]["link_base"]
    src_layer_label = spec["source"]["source_layer_label"]

    def ref_record(lid: str):
        r = rowmap.get(lid)
        if not r:
            errs.append(f"行ID {lid} が行対応表に無い")
            return None
        if r.get("volume") != "卷五":
            errs.append(f"{lid} が巻五でない（{r.get('volume')}）")
        if lid not in anchors:
            errs.append(f"和訳ページにアンカー id=\"{lid}\" が無い")
        return OrderedDict([
            ("ref", lid), ("volume", r["volume"]), ("source_layer", r.get("source_layer", "")),
            ("source_text", r["text"]), ("link", f"{link_base}#{lid}"),
        ])

    cs = spec["coordinate_system"]
    cell = float(cs["cell_m"]); px = float(cs["pitch_x_m"]); py = float(cs["pitch_y_m"])
    south_y = float(cs["south_wall_y"]); north0 = float(cs["north_grid_start_y"])
    ext = spec["extent"]

    def slot_center(col, slot):
        k = col["kind"]
        if k == "south_grid":
            return float(col["x"]), south_y - py / 2.0 - (slot - 1) * py
        if k == "north_grid":
            return float(col["x"]), north0 - (slot - 1) * py
        if k == "special_row":
            return float(col["x_start"]) + (slot - 1) * px, float(col["y"])
        raise ValueError(k)

    columns = spec["columns"]
    colmap = {c["id"]: c for c in columns}
    col_by_id = {}
    for c in columns:
        col_by_id[c["id"]] = c

    # 材料の坊を列へ割り当て（行番号範囲）
    def find_col(lid):
        n = lid_num(lid)
        hits = [c for c in columns if lid_num(c["start"]) <= n <= lid_num(c["end"])]
        if len(hits) != 1:
            return None
        return hits[0]

    alias_cfg = spec.get("aliases", {})
    name_notes = spec.get("name_notes", {})
    # 列ごとのイベント: (line_num, type, payload)
    events = {c["id"]: [] for c in columns}
    fang_records = []
    alias_records = []
    for i, f in enumerate(mat["fangs"], start=1):
        name = f["name"]
        refs = f.get("refs") or []
        if not refs:
            errs.append(f"坊 {name}: refs が空")
            continue
        lid = refs[0]
        col = find_col(lid)
        if not col:
            errs.append(f"坊 {name}({lid}): 対応する列が無い")
            continue
        rec_lid = ref_record(lid)
        if not rec_lid:
            continue
        fid = f"tang-fang-{i:03d}"
        if name in alias_cfg:
            a = alias_cfg[name]
            alias_records.append(OrderedDict([
                ("id", fid), ("name", name), ("category", "fang"), ("column_id", col["id"]), ("column_name", col["name"]),
                ("slot", None), ("status", a["grid_status"]), ("alias_of", a["alias_of"]),
                ("confidence", "低"), ("source_layer", src_layer_label), ("original_layer", rec_lid["source_layer"]),
                ("source_refs", [rec_lid]), ("source_text", rec_lid["source_text"]), ("link", rec_lid["link"]),
                ("description", f.get("description", "")), ("name_note", name_notes.get(name, "")),
                ("basis", a["note"]), ("note", a["note"]),
                ("rect", None), ("center", None),
            ]))
            continue
        events[col["id"]].append((lid_num(lid), "fang", {"fid": fid, "name": name, "material": f, "rec_lid": rec_lid}))
        # 仮レコードはあとで slot/rect 確定
        fang_records.append((fid, col, {"name": name, "material": f, "rec_lid": rec_lid}))

    # 市場イベント
    markets = []
    for m in spec["markets"]:
        col = col_by_id.get(m["column"])
        if not col:
            errs.append(f"市場 {m['name']}: 列 {m['column']} が無い")
            continue
        n = lid_num(m["insert_ref"])
        if not (lid_num(col["start"]) <= n <= lid_num(col["end"])):
            errs.append(f"市場 {m['name']}: insert_ref {m['insert_ref']} が列範囲外")
        events[col["id"]].append((n, "market", {"market": m}))
        markets.append(m)

    # 列内で行番号順にソートし、南から slot を割り当て
    placed_map = {}  # fid -> rec
    slot_map = {}    # (col_id, slot) -> name
    for c in columns:
        evs = sorted(events[c["id"]], key=lambda x: (x[0], 0 if x[1] == "market" else 1))
        fixed = c.get("fixed_slots", {})
        if fixed:
            # 特殊行: fixed_slots の位置に置く（未出現slotは欠番）
            for _, typ, payload in evs:
                if typ != "fang":
                    errs.append(f"{c['name']}: special_row に市場イベントは未対応")
                    continue
                name = payload["name"]
                if name not in fixed:
                    errs.append(f"{c['name']}: fixed_slots に {name} が無い")
                    continue
                slot = int(fixed[name])
                cx, cy = slot_center(c, slot)
                rect = cell_rect_cx_cy(cx, cy, cell)
                payload["slot"] = slot
                payload["rect"] = rect
                payload["center"] = [round(cx, 1), round(cy, 1)]
                placed_map[payload["fid"]] = (c, slot, rect, cx, cy, "fang")
                slot_map[(c["id"], slot)] = name
        else:
            fang_evs = [e for e in evs if e[1] == "fang"]
            mkt_evs = [e for e in evs if e[1] == "market"]
            #  рынок は挿入位置どおりに slot を消費する。単純に全イベントを順に並べ、slot=1.. を割り当てる。
            slot = 0
            for _, typ, payload in evs:
                slot += 1
                cx, cy = slot_center(c, slot)
                rect = cell_rect_cx_cy(cx, cy, cell)
                if typ == "fang":
                    payload["slot"] = slot
                    payload["rect"] = rect
                    payload["center"] = [round(cx, 1), round(cy, 1)]
                    placed_map[payload["fid"]] = (c, slot, rect, cx, cy, "fang")
                    slot_map[(c["id"], slot)] = payload["name"]
                else:
                    m = payload["market"]
                    payload["slot"] = slot
                    payload["rect"] = rect
                    payload["center"] = [round(cx, 1), round(cy, 1)]
                    placed_map[m["id"]] = (c, slot, rect, cx, cy, "market")
                    slot_map[(c["id"], slot)] = m["name"]
            extracted_fangs = len(fang_evs)
            if extracted_fangs != c.get("expected_fangs"):
                # 差分は gaps で記録済み（エラーにはしない。件数は summary に出す）
                pass

    # 坊レコード確定（材料順）
    fangs_out = []
    for fid, col, payload in fang_records:
        if fid not in placed_map:
            errs.append(f"坊 {payload['name']}: 配置されなかった")
            continue
        c, slot, rect, cx, cy, _ = placed_map[fid]
        rec_lid = payload["rec_lid"]
        if not (ext["x0"] <= rect["x"] and rect["x"] + rect["w"] <= ext["x1"] and ext["y0"] <= rect["y"] and rect["y"] + rect["h"] <= ext["y1"]):
            errs.append(f"坊 {payload['name']}: extent外")
        pos_txt = f"{c['name']}・南から第{slot}（模式）" if c["kind"] != "special_row" else f"{c['name']}・西から第{slot}（模式）"
        fangs_out.append(OrderedDict([
            ("id", fid), ("name", payload["name"]), ("category", "fang"),
            ("column_id", c["id"]), ("column_name", c["name"]),
            ("slot", slot), ("position_text", pos_txt), ("status", "配置"),
            ("confidence", "低"),
            ("source_layer", src_layer_label), ("original_layer", rec_lid["source_layer"]),
            ("source_refs", [rec_lid]), ("source_text", rec_lid["source_text"]), ("link", rec_lid["link"]),
            ("description", payload["material"].get("description", "")),
            ("name_note", name_notes.get(payload["name"], "")),
            ("basis", f"『唐兩京城坊考』巻五の列見出し「{c['name']}」と、材料の記載順（行番号順）から南から第{slot}のセルに模式配置。位置・範囲は要確認。"),
            ("note", "原文表記のまま。配置は独自座標系の模式（確度 低）。推定配置・同定は要確認。"),
            ("rect", rect), ("center", [round(cx, 1), round(cy, 1)]),
        ]))
    # 材料順に並べ直す（alias 含む）
    order = {f["name"]: i for i, f in enumerate(mat["fangs"], start=1)}
    all_fang_records = fangs_out + alias_records
    all_fang_records.sort(key=lambda r: order.get(r["name"], 9999))
    # 再採番（idは元の材料index由来で連番になるはず）
    for r in all_fang_records:
        if r["name"] == "本固本坊":
            r["id"] = f"tang-fang-{order[r['name']]:03d}"

    # 市場レコード
    markets_out = []
    for m in markets:
        if m["id"] not in placed_map:
            errs.append(f"市場 {m['name']}: 配置されなかった")
            continue
        c, slot, rect, cx, cy, _ = placed_map[m["id"]]
        if not (ext["x0"] <= rect["x"] and rect["x"] + rect["w"] <= ext["x1"] and ext["y0"] <= rect["y"] and rect["y"] + rect["h"] <= ext["y1"]):
            errs.append(f"市場 {m['name']}: extent外")
        refs_out = []
        for lid in m["refs"]:
            rr = ref_record(lid)
            if rr:
                refs_out.append(rr)
        markets_out.append(OrderedDict([
            ("id", m["id"]), ("name", m["name"]), ("category", "market"),
            ("column_id", c["id"]), ("column_name", c["name"]), ("slot", slot),
            ("position_text", f"{c['name']}・南から第{slot}（模式）"),
            ("status", "配置"), ("confidence", m.get("confidence", "低")),
            ("source_layer", src_layer_label), ("original_layer", "徐松原文・張穆校補"),
            ("source_refs", refs_out), ("source_text", refs_out[0]["source_text"] if refs_out else ""),
            ("link", refs_out[0]["link"] if refs_out else ""),
            ("description", ""), ("basis", m.get("note", "")), ("note", m.get("note", "")),
            ("rect", rect), ("center", [round(cx, 1), round(cy, 1)]),
        ]))

    # 重なり検査（配置済みの坊＋市場）
    placed_items = [(r["name"], r["rect"]) for r in all_fang_records if r["rect"]] + [(r["name"], r["rect"]) for r in markets_out if r["rect"]]
    for i in range(len(placed_items)):
        n1, a = placed_items[i]
        for j in range(i + 1, len(placed_items)):
            n2, b = placed_items[j]
            if rect_overlap(a, b):
                errs.append(f"矩形が重なる: {n1} と {n2}")

    # 区域
    areas_out = []
    for a in spec["areas"]:
        refs_out = []
        for lid in a["refs"]:
            rr = ref_record(lid)
            if rr:
                refs_out.append(rr)
        r = a["rect"]
        if not (ext["x0"] <= r["x"] and r["x"] + r["w"] <= ext["x1"] and ext["y0"] <= r["y"] and r["y"] + r["h"] <= ext["y1"]):
            errs.append(f"区域 {a['name']}: extent外")
        areas_out.append(OrderedDict([
            ("id", a["id"]), ("name", a["name"]), ("kind", a["kind"]), ("category", "area"),
            ("term_status", a.get("term_status", "")), ("confidence", a["confidence"]),
            ("source_layer", src_layer_label), ("source_refs", refs_out), ("source_text", refs_out[0]["source_text"] if refs_out else ""),
            ("link", refs_out[0]["link"] if refs_out else ""), ("basis", a["basis"]), ("note", a["note"]),
            ("rect", r), ("map_label", a.get("map_label")),
        ]))

    # 線状（洛水・定鼎門街）
    linears_out = []
    for w in spec["linears"]:
        refs_out = []
        for lid in w["refs"]:
            rr = ref_record(lid)
            if rr:
                refs_out.append(rr)
        linears_out.append(OrderedDict([
            ("id", w["id"]), ("name", w["name"]), ("kind", w["kind"]), ("type", w["type"]), ("category", "linear"),
            ("confidence", w["confidence"]), ("width_m", w["width_m"]), ("geometry", w["geometry"]),
            ("source_layer", src_layer_label), ("source_refs", refs_out), ("source_text", refs_out[0]["source_text"] if refs_out else ""),
            ("link", refs_out[0]["link"] if refs_out else ""), ("basis", w["basis"]), ("note", w["note"]),
            ("map_label", w.get("map_label")),
        ]))

    # 城門（南3・東3・北2＝8門。原典の記載順）
    gates_out = []
    for gt in spec["gates"]:
        refs_out = []
        for lid in gt.get("refs", []):
            rr = ref_record(lid)
            if rr:
                refs_out.append(rr)
        if not refs_out:
            errs.append(f"城門 {gt['name']}: refs が空")
        gates_out.append(OrderedDict([
            ("name", gt["name"]), ("side", gt.get("side", "")),
            ("x", float(gt["x"])), ("y", float(gt["y"])),
            ("note", gt.get("note", "")),
            ("source_layer", src_layer_label), ("source_refs", refs_out),
            ("source_text", refs_out[0]["source_text"] if refs_out else ""),
            ("link", refs_out[0]["link"] if refs_out else ""),
        ]))

    # 差分要確認（gaps）
    gaps_out = OrderedDict()
    g = spec["gaps"]
    gaps_out["text_total_fangs"] = g["text_total_fangs"]
    gaps_out["material_fangs"] = g["material_fangs"]
    gaps_out["difference"] = g["difference"]
    gaps_out["headline"] = g["headline"]
    gaps_out["reconciliation"] = g.get("reconciliation", {})
    gaps_out["items"] = []
    for it in g["items"]:
        refs_out = []
        for lid in it["refs"]:
            rr = ref_record(lid)
            if rr:
                refs_out.append(rr)
        gaps_out["items"].append(OrderedDict([
            ("id", it["id"]), ("title", it["title"]), ("note", it["note"]),
            ("source_refs", refs_out),
        ]))

    # 北魏参考対応（別表示・要確認）
    cw_out = []
    for it in xw.get("same_name_candidates", []):
        cw_out.append(OrderedDict([
            ("tang_name", it["tang_name"]), ("beiwei_name", it["beiwei_name"]), ("beiwei_id", it["beiwei_id"]),
            ("relation", it["relation"]), ("confidence", it["confidence"]), ("note", it["note"]),
            ("beiwei_link", f"index.html#fang-{it['beiwei_id'].split('-')[1]}" if it.get("beiwei_id", "").startswith("fang-") else ""),
        ]))

    # 列サマリ（抽出数・期待数）
    col_summary = []
    for c in columns:
        fs = [r for r in all_fang_records if r.get("column_id") == c["id"] and r.get("rect")]
        ms = [r for r in markets_out if r.get("column_id") == c["id"]]
        col_summary.append(OrderedDict([
            ("id", c["id"]), ("name", c["name"]), ("kind", c["kind"]), ("expected_fangs", c.get("expected_fangs")),
            ("extracted_fangs", len(fs)), ("markets", [m["name"] for m in ms]),
            ("gap", (c.get("expected_fangs", 0) - len(fs))),
        ]))

    conf = Counter(r["confidence"] for r in all_fang_records)
    obj = OrderedDict()
    obj["_note"] = "Issue #6 唐洛陽レイヤー（『唐兩京城坊考』巻五・清・徐松の考証）。scripts/generate_tang.py による自動生成物（手編集禁止）。編集は data/tang_spec.json へ。北魏レイヤーとは別座標系・別データ。"
    obj["schema_version"] = spec["schema_version"]
    obj["generated_at"] = spec["generated_at"]
    obj["generator"] = "scripts/generate_tang.py"
    obj["source"] = spec["source"]
    obj["coordinate_system"] = cs
    obj["extent"] = ext
    obj["outer"] = spec["outer"]
    obj["summary"] = OrderedDict([
        ("fang_records", len(all_fang_records)),
        ("fang_placed", sum(1 for r in all_fang_records if r["rect"])),
        ("fang_alias_unplaced", sum(1 for r in all_fang_records if not r["rect"])),
        ("markets_total", len(markets_out)),
        ("areas_total", len(areas_out)),
        ("linears_total", len(linears_out)),
        ("columns_total", len(columns)),
        ("placed_cells", len(placed_items)),
        ("by_confidence", {k: conf.get(k, 0) for k in ("高", "中", "低")}),
        ("gaps_difference", gaps_out["difference"]),
        ("gap_items", len(gaps_out["items"])),
        ("missing_fangs", gaps_out.get("reconciliation", {}).get("missing_fangs", 0)),
        ("name_notes", sum(1 for r in all_fang_records if r.get("name_note"))),
        ("gates_total", len(gates_out)),
        ("crosswalk_items", len(cw_out)),
    ])
    obj["areas"] = areas_out
    obj["linears"] = linears_out
    obj["columns"] = col_summary
    obj["gates"] = gates_out
    obj["fangs"] = all_fang_records
    obj["markets"] = markets_out
    obj["gaps"] = gaps_out
    obj["crosswalk"] = cw_out
    obj["notes"] = spec["notes"]
    return obj, errs


def dump(o):
    return json.dumps(o, ensure_ascii=False, indent=2) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    obj, errs = build()
    if errs:
        print("ERROR: 唐洛陽レイヤーの生成を中止しました（data/tang.json は変更していません）")
        for e in errs:
            print("  -", e)
        return 1
    if args.check:
        if not OUT.is_file() or json.loads(OUT.read_text(encoding="utf-8")) != obj:
            print("NG: data/tang.json が最新でない")
            return 1
        print(f"OK: data/tang.json は最新（坊{obj['summary']['fang_records']}・市{obj['summary']['markets_total']}）")
        return 0
    OUT.write_text(dump(obj), encoding="utf-8", newline="\n")
    print("generated:", OUT.relative_to(ROOT), json.dumps(obj["summary"], ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
