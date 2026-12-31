# -*- coding: utf-8 -*-
"""Issue #9: 隋・五代・北宋の時代別レイヤーを生成する（『河南志』連携）。

- 入力（読み取り専用）:
    ../../河南志/解説/抽出_01_京城門坊街隅古跡.json（京城部・隋有/宋/今）
    ../../河南志/解説/抽出_07_隋城闕古跡.json（隋城闕）
    ../../河南志/解説/抽出_09_宋城闕古跡.json（宋城闕・五代/宋）
    ../../河南志/解説/GIS対応表_唐レイヤー.json（唐坊120対応）
    ../../河南志/原文/行対応表.json、../../河南志/和訳/index.html（id="L####"）
    data/tang.json・data/tang_spec.json（既存の唐模式座標・区域・坊セルを共有。既存データは変更しない）
- 編集元スペック: data/era_layers_spec.json
- 出力: data/era_layers.json
    * 共通: 河南志120坊の坊格子（唐104対応＋未収録16を空きスロットへ模式配置）
    * 隋: 隋城闕古跡＋京城部隋有施設、区域5（上林苑含む）
    * 五代: 宋城闕古跡の五代タグ施設、区域4
    * 北宋: 河南志120坊＋京城部「今」施設＋宋城闕古跡宋施設、区域4
    * 金・元記述は参考情報として分離（レイヤー化しない）
- 実行: python -X utf8 scripts/generate_era_layers.py / --check
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
from collections import Counter, OrderedDict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HZ = ROOT.parent.parent / "河南志"
SPEC = ROOT / "data" / "era_layers_spec.json"
OUT = ROOT / "data" / "era_layers.json"
FAC_CATS = {"門", "寺観", "池園", "邸宅官署", "宮殿", "橋渠"}


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def lid_num(lid: str) -> int:
    return int(str(lid).lstrip("L"))


def clamp(v, lo, hi):
    return max(lo, min(hi, v))


def clean_name(raw: str) -> str:
    s = raw.strip().strip("。、，,；; ")
    s = re.sub(r"^(?:次|又|其北|其南|其東|其西|殿後|門南|殿前|前有|後有|內有|門內)", "", s)
    return s or raw


def era_kind(name: str, category: str) -> str:
    if category == "門" or name.endswith("門"):
        return "門"
    if category == "宮殿" or name.endswith(("殿", "宮", "樓", "閣", "亭", "臺")):
        return "宮殿"
    if category == "寺観":
        if "觀" in name or "观" in name:
            return "観"
        if any(k in name for k in ["廟", "祠", "壇"]):
            return "礼制"
        if "寺" in name or "院" in name:
            return "寺"
        return "その他"
    if category == "池園":
        return "池園"
    if category == "橋渠":
        if name.endswith("橋"):
            return "橋"
        if name.endswith("潭") or name.endswith("池"):
            return "池園"
        return "その他"
    if category == "邸宅官署":
        if any(k in name for k in ["廟", "祠", "壇"]):
            return "礼制"
        if "宅" in name:
            return "邸宅"
        return "官署"
    return "その他"


def find_ward_for_line(line: int, fang_by_line):
    cur = None
    for n, f in fang_by_line:
        if n <= line:
            cur = f
        else:
            break
    return cur


def build():
    spec = load(SPEC)
    tang = load(ROOT / "data" / "tang.json")
    tspec = load(ROOT / "data" / "tang_spec.json")
    gis = load(HZ / "解説" / "GIS対応表_唐レイヤー.json")
    ex01 = load(HZ / "解説" / "抽出_01_京城門坊街隅古跡.json")["items"]
    ex07 = load(HZ / "解説" / "抽出_07_隋城闕古跡.json")["items"]
    ex09 = load(HZ / "解説" / "抽出_09_宋城闕古跡.json")["items"]
    hrows = load(HZ / "原文" / "行対応表.json")["rows"]
    hrowmap = {r["line_id"]: r for r in hrows}
    hanchors = set(re.findall(r'id="(L\d+)"', (HZ / "和訳" / "index.html").read_text(encoding="utf-8-sig")))
    src = spec["source"]
    link_base = src["link_base"]
    src_label = src["source_layer_label"]
    errs = []

    def hz_ref(lid):
        r = hrowmap.get(lid)
        if not r:
            errs.append(f"河南志 行ID {lid} が行対応表に無い")
            return None
        if lid not in hanchors:
            errs.append(f"河南志 和訳ページにアンカー id=\"{lid}\" が無い")
        return OrderedDict([
            ("ref", lid), ("volume", r.get("section", "")), ("work_label", "河南志"),
            ("section", r.get("section", "")), ("source_layer", src_label),
            ("source_text", r["text"]), ("link", f"{link_base}#{lid}"),
        ])

    # ---------------- 共通: 河南志120坊の格子 ----------------
    tang_fang_by_id = {f["id"]: f for f in tang["fangs"] if f.get("rect")}
    area_by_id = {a["id"]: a for a in tang["areas"]}
    outer = tang["outer"]
    occupied = []
    for f in tang_fang_by_id.values():
        occupied.append((f["center"][0], f["center"][1]))
    for m in tang["markets"]:
        occupied.append((m["center"][0], m["center"][1]))

    # 空きスロット（唐グリッドと同じ列・ピッチ）
    cs = tspec["coordinate_system"]
    cell = float(cs["cell_m"])
    px = float(cs["pitch_x_m"])
    py = float(cs["pitch_y_m"])
    south_y = float(cs["south_wall_y"])
    north0 = float(cs["north_grid_start_y"])
    free_slots = []
    for c in tspec["columns"]:
        if c["kind"] == "south_grid":
            for slot in range(1, 10):
                free_slots.append({"column_id": c["id"], "column_name": c["name"], "kind": "south_grid", "slot": slot,
                                   "center": [float(c["x"]), south_y - py / 2.0 - (slot - 1) * py]})
        elif c["kind"] == "north_grid":
            for slot in range(1, 5):
                free_slots.append({"column_id": c["id"], "column_name": c["name"], "kind": "north_grid", "slot": slot,
                                   "center": [float(c["x"]), north0 - (slot - 1) * py]})
        elif c["kind"] == "special_row":
            for slot in range(1, 6):
                free_slots.append({"column_id": c["id"], "column_name": c["name"], "kind": "special_row", "slot": slot,
                                   "center": [float(c["x_start"]) + (slot - 1) * px, float(c["y"])]})
    for s in free_slots:
        x, y = s["center"]
        s["rect"] = {"x": round(x - cell / 2, 1), "y": round(y - cell / 2, 1), "w": cell, "h": cell}
        s["free"] = True
        s["free"] = not any(abs(x - ox) < 200 and abs(y - oy) < 200 for ox, oy in occupied)
        s["in_outer"] = (outer["x"] <= s["rect"]["x"] and s["rect"]["x"] + cell <= outer["x"] + outer["w"] and
                         outer["y"] <= s["rect"]["y"] and s["rect"]["y"] + cell <= outer["y"] + outer["h"])
        s["free"] = s["free"] and s["in_outer"]

    fang_entries = []
    unrecorded = []
    matched_basic = {}
    for m in gis["fang_matches"]:
        no = m.get("henanzhi_no")
        rr = hz_ref(m["line_id"])
        if not rr:
            continue
        if m.get("status") in ("対応", "推定同定（要確認）") and m.get("gis_id") in tang_fang_by_id:
            f = tang_fang_by_id[m["gis_id"]]
            rec = OrderedDict([
                ("id", f"era-fang-{no:03d}"), ("henanzhi_no", no), ("name", m["henanzhi_name"]),
                ("line_id", m["line_id"]), ("status", m["status"]), ("confidence", m.get("confidence", "")),
                ("tang_id", f["id"]), ("tang_name", f["name"]), ("extra", False),
                ("rect", f["rect"]), ("center", f["center"]), ("x", f["center"][0]), ("y", f["center"][1]),
                ("note", m.get("note", "")),
                ("source_layer", src_label), ("source_refs", [rr]), ("source_text", rr["source_text"]), ("link", rr["link"]),
            ])
            fang_entries.append(rec)
            matched_basic[no] = rec
        else:
            unrecorded.append({"no": no, "name": m["henanzhi_name"], "line_id": m["line_id"], "ref": rr, "note": m.get("note", "")})
    if len(fang_entries) + len(unrecorded) != 120:
        errs.append(f"河南志120坊の内訳が合わない: matched {len(fang_entries)} + unrecorded {len(unrecorded)}")
    if len(unrecorded) != 16:
        errs.append(f"河南志未収録坊が16件でない: {len(unrecorded)}")

    # 未収録16坊を、河南志番号で近い対応坊の近くの空きスロットへ模式配置
    free_slots = [s for s in free_slots if s["free"]]
    placed_extra = []
    pins = spec.get("extra_pin", {})
    for u in sorted(unrecorded, key=lambda x: (0 if x["name"] in pins else 1, x["no"])):
        if not free_slots:
            errs.append("未収録坊を配置する空きスロットが無い")
            break
        best = None
        pin = pins.get(u["name"])
        if pin:
            hit = [s for s in free_slots if s["column_id"] == pin["column_id"] and s["slot"] == pin["slot"]]
            if hit:
                best = hit[0]
            else:
                errs.append(f"未収録坊 {u['name']} の固定スロットが空いていない: {pin}")
        if best is None:
            mapped = sorted(matched_basic.keys(), key=lambda n: abs(n - u["no"]))
            ref_centers = [matched_basic[n]["center"] for n in mapped[:3]]

            def slot_cost(s):
                x, y = s["center"]
                return min((x - rx) ** 2 + (y - ry) ** 2 for rx, ry in ref_centers) + s["slot"] * 0.01
            best = min(free_slots, key=slot_cost)
        free_slots.remove(best)
        cx, cy = best["center"]
        rec = OrderedDict([
            ("id", f"era-fang-{u['no']:03d}"), ("henanzhi_no", u["no"]), ("name", u["name"]),
            ("line_id", u["line_id"]), ("status", "未収録"), ("confidence", "低"),
            ("tang_id", ""), ("tang_name", ""), ("extra", True),
            ("rect", best["rect"]), ("center", [round(cx, 1), round(cy, 1)]), ("x", round(cx, 1)), ("y", round(cy, 1)),
            ("note", ("河南志120坊のうち唐108条目に無い16坊。" + (pins.get(u["name"], {}).get("note", "近接する既存坊セルの空きスロットへ模式配置（要確認）。"))) + u["note"]),
            ("source_layer", src_label), ("source_refs", [u["ref"]]), ("source_text", u["ref"]["source_text"]), ("link", u["ref"]["link"]),
        ])
        fang_entries.append(rec)
        placed_extra.append((u["no"], u["name"], best["column_id"], best["slot"]))
    fang_entries.sort(key=lambda x: x["henanzhi_no"])
    if len(fang_entries) != 120:
        errs.append(f"坊格子が120件でない: {len(fang_entries)}")
    # 坊セル同士・市場との重複検査
    cells = [(f["name"], f["rect"]) for f in fang_entries] + [(m["name"], m["rect"]) for m in tang["markets"]]
    for i in range(len(cells)):
        for j in range(i + 1, len(cells)):
            n1, a = cells[i]
            n2, b = cells[j]
            if not (a["x"] + a["w"] <= b["x"] + 1e-6 or b["x"] + b["w"] <= a["x"] + 1e-6 or
                    a["y"] + a["h"] <= b["y"] + 1e-6 or b["y"] + b["h"] <= a["y"] + 1e-6):
                errs.append(f"坊格子/市場の矩形が重なる: {n1} と {n2}")
    fang_by_id = {f["id"]: f for f in fang_entries}
    fang_by_line = sorted([(lid_num(f["line_id"]), f) for f in fang_entries], key=lambda x: x[0])
    first_fang_line = fang_by_line[0][0]
    gate_pos = spec["outer_gate_positions"]

    # ---------------- 時代別区域 ----------------
    def make_areas(era_key):
        out = []
        for cfg in spec["era_area_defs"][era_key]:
            base = area_by_id[cfg["id"]]
            r = base["rect"]
            lab = dict(base.get("map_label") or {"x": r["x"] + r["w"] / 2, "y": r["y"] + r["h"] / 2, "size": 90})
            lab["text"] = cfg["name"]
            out.append(OrderedDict([
                ("id", cfg["id"]), ("name", cfg["name"]), ("kind", cfg["kind"]),
                ("confidence", "低"), ("rect", r), ("map_label", lab),
                ("basis", f"唐洛陽レイヤーと同じ模式矩形を{cfg['name']}として共有（Issue #9）。位置・範囲は模式・要確認。"),
                ("note", "『河南志』（元代重編本系統・二次編纂）の時代別レイヤー用に表示名を変更。既存の唐区域データは変更しない。位置・範囲は模式・要確認。"),
            ]))
        return out

    # ---------------- 施設生成ヘルパ ----------------
    def select_items(items, era_tag, exclude_ids=None, include_ids=None, exclude_names=None, exclude_reasons=None, include_only=None):
        exclude_ids = exclude_ids or {}
        exclude_names = set(exclude_names or [])
        exclude_reasons = exclude_reasons or {}
        cand = []
        excluded = []
        for it in items:
            if it.get("category") not in FAC_CATS:
                continue
            if it.get("category") == "坊":
                continue
            if era_tag is not None and era_tag not in (it.get("era_tags") or []):
                continue
            if it["id"] in exclude_ids:
                excluded.append(OrderedDict([("id", it["id"]), ("name", it["name"]), ("category", it["category"]),
                                             ("line_ids", it["line_ids"]), ("reason", exclude_ids[it["id"]])]))
                continue
            if include_ids is not None and it["id"] not in include_ids:
                excluded.append(OrderedDict([("id", it["id"]), ("name", it["name"]), ("category", it["category"]),
                                             ("line_ids", it["line_ids"]),
                                             ("reason", exclude_reasons.get(it["id"], "時代タグは部の主時代（要確認）で、隋唐・五代・金元の混在や文脈断片・重複のため対象外"))]))
                continue
            if it["name"] in exclude_names:
                excluded.append(OrderedDict([("id", it["id"]), ("name", it["name"]), ("category", it["category"]),
                                             ("line_ids", it["line_ids"]),
                                             ("reason", exclude_reasons.get(it["id"], "隋有の記載がなく唐・五代等の混在または抽出断片のため対象外（要確認）"))]))
                continue
            cand.append(it)
        return cand, excluded

    def base_record(era_key, era_label, it, name, kind, source_section, tags_override=None, basis_override=None):
        refs = []
        for lid in it.get("line_ids", []):
            rr = hz_ref(lid)
            if rr:
                refs.append(rr)
        if not refs:
            errs.append(f"{era_key} {it['id']}({it['name']}): source_ref が無い")
            return None
        return OrderedDict([
            ("id", f"era-{era_key}-{it['id']}"), ("source_id", it["id"]), ("source_work", "河南志"),
            ("era", era_key), ("era_label", era_label),
            ("era_tags", tags_override if tags_override is not None else it.get("era_tags", [])),
            ("extraction_era_tags", it.get("era_tags", [])),
            ("era_basis", basis_override if basis_override is not None else it.get("era_basis", "")),
            ("source_section", source_section or it.get("section", "")),
            ("source_category", it.get("category", "")), ("raw_name", it.get("name", "")), ("name", name), ("kind", kind),
            ("status", "配置"), ("place_type", ""), ("confidence", "低"), ("excavated", False),
            ("ward_id", ""), ("ward_name", ""), ("area_id", ""), ("area_name", ""), ("location_name", ""),
            ("rx", None), ("ry", None), ("x", None), ("y", None), ("position_text", ""),
            ("source_layer", src_label), ("original_layer", source_section or it.get("section", "")),
            ("source_layers", [src_label]), ("source_refs", refs),
            ("source_text", refs[0]["source_text"]), ("link", refs[0]["link"]),
            ("description", it.get("description", "")), ("basis", ""), ("note", ""),
            ("requires_review", True), ("unplaced_reason", ""),
            ("_it", it), ("_section", source_section or it.get("section", "")),
        ])

    def place_records(era_key, records, areas, notes_map):
        """records に _loc_type ('outer'/'area'/'ward'/'none') と _loc_id を設定済みで渡す。"""
        area_map = {a["id"]: a for a in areas}
        # 外郭門の絶対位置
        groups = {}
        unplaced = []
        for rec in records:
            lt = rec.get("_loc_type")
            if lt == "none":
                rec["status"] = "未配置"
                rec["unplaced_reason"] = rec.get("_reason", "位置を特定できないため未配置（要確認）")
                rec["place_type"] = ""
                rec["position_text"] = "未配置（" + rec["unplaced_reason"] + "）"
                unplaced.append(rec)
                continue
            if lt == "outer_gate" and rec["name"] in gate_pos:
                aid = "tang-area-outer"
                a = area_map.get(aid)
                if not a:
                    rec["_loc_type"] = "none"; rec["_reason"] = "外郭区域が無い"; unplaced.append(rec); continue
                x, y = gate_pos[rec["name"]]
                rec["place_type"] = "area"; rec["area_id"] = aid; rec["area_name"] = a["name"]; rec["location_name"] = a["name"]
                rec["x"], rec["y"] = round(float(x), 1), round(float(y), 1)
                rr = a["rect"]
                rec["rx"] = round((rec["x"] - rr["x"]) / rr["w"], 4)
                rec["ry"] = round((rec["y"] - rr["y"]) / rr["h"], 4)
                rec["position_text"] = f"{a['name']}の城門位置（模式・要確認）"
                continue
            if lt == "outer":
                lt = "area"; rec["_loc_id"] = "tang-area-outer"
            if lt == "area":
                key = "area:" + rec["_loc_id"]
                rec["place_type"] = "area"; rec["area_id"] = rec["_loc_id"]
                rec["area_name"] = area_map[rec["_loc_id"]]["name"] if rec["_loc_id"] in area_map else rec["_loc_id"]
                rec["location_name"] = rec["area_name"]
            elif lt == "ward":
                key = "ward:" + rec["_loc_id"]
                rec["place_type"] = "ward"; rec["ward_id"] = rec["_loc_id"]
                f = fang_by_id.get(rec["_loc_id"])
                rec["ward_name"] = f["name"] if f else rec["_loc_id"]
                rec["location_name"] = rec["ward_name"]
            else:
                rec["status"] = "未配置"; rec["unplaced_reason"] = "配置先が未定（要確認）"; unplaced.append(rec); continue
            groups.setdefault(key, []).append(rec)
        for key, grp in groups.items():
            if key.startswith("area:"):
                aid = key.split(":", 1)[1]
                a = area_map[aid]
                r = a["rect"]
                n = len(grp)
                cols = max(1, math.ceil(math.sqrt(n * 1.3)))
                rows = math.ceil(n / cols)
                for i, rec in enumerate(grp):
                    col, row = i % cols, i // cols
                    rx = 0.08 + (col + 0.5) * (0.84 / cols)
                    ry = 0.08 + (row + 0.5) * (0.84 / rows)
                    rec["rx"], rec["ry"] = round(rx, 4), round(ry, 4)
                    rec["x"] = round(r["x"] + rx * r["w"], 1)
                    rec["y"] = round(r["y"] + ry * r["h"], 1)
                    rec["position_text"] = f"{a['name']}内・抽出順（模式）"
            else:
                fid = key.split(":", 1)[1]
                f = fang_by_id[fid]
                r = f["rect"]
                n = len(grp)
                cols = max(1, math.ceil(math.sqrt(n)))
                rows = math.ceil(n / cols)
                for i, rec in enumerate(grp):
                    col, row = i % cols, i // cols
                    rx = 0.14 + (col + 0.5) * (0.72 / cols)
                    ry = 0.14 + (row + 0.5) * (0.72 / rows)
                    rec["rx"], rec["ry"] = round(rx, 4), round(ry, 4)
                    rec["x"] = round(r["x"] + rx * r["w"], 1)
                    rec["y"] = round(r["y"] + ry * r["h"], 1)
                    rec["position_text"] = f"{f['name']}内・抽出順（模式）"
        # エリア内座標チェック・根拠/注記確定
        final = []
        for rec in records:
            if rec["status"] == "配置":
                if rec["place_type"] == "ward":
                    f = fang_by_id[rec["ward_id"]]
                    rr = f["rect"]
                    if not (rr["x"] - 0.02 <= rec["x"] <= rr["x"] + rr["w"] + 0.02 and rr["y"] - 0.02 <= rec["y"] <= rr["y"] + rr["h"] + 0.02):
                        errs.append(f"{rec['id']}: 坊セル外 ({rec['x']},{rec['y']})")
                    basis = f"『河南志』{rec['_section']}（元代重編本系統・二次編纂）の記載（{'・'.join(r['ref'] for r in rec['source_refs'])}）を基に、{rec['ward_name']}内に抽出順で模式配置。位置・範囲は要確認。"
                else:
                    a = area_map[rec["area_id"]]
                    rr = a["rect"]
                    if not (rr["x"] - 0.02 <= rec["x"] <= rr["x"] + rr["w"] + 0.02 and rr["y"] - 0.02 <= rec["y"] <= rr["y"] + rr["h"] + 0.02):
                        errs.append(f"{rec['id']}: 区域外 ({rec['x']},{rec['y']})")
                    basis = f"『河南志』{rec['_section']}（元代重編本系統・二次編纂）の記載（{'・'.join(r['ref'] for r in rec['source_refs'])}）を基に、{rec['area_name']}内に{'城門位置' if '城門位置' in rec['position_text'] else '抽出順'}で模式配置。位置・範囲は要確認。"
                rec["basis"] = basis
                rec["note"] = notes_map.get("default", "『河南志』は宋敏求の都城志の元代重編本系統（二次編纂）。位置・範囲・同定は模式・要確認。")
            else:
                rec["basis"] = "未配置: " + rec["unplaced_reason"]
                rec["note"] = "『河南志』は元代重編本系統（二次編纂）。位置を特定できないため未配置（要確認）。"
            rec.pop("_it", None)
            rec.pop("_section", None)
            rec.pop("_loc_type", None)
            rec.pop("_loc_id", None)
            rec.pop("_reason", None)
            final.append(rec)
        return final, unplaced

    eras = OrderedDict()
    notes_map = {}

    # ================= 隋 =================
    sui_cfg = spec["sui"]
    sui_notes = {
        "default": "『河南志』隋城闕古跡（元代重編本系統・二次編纂）。隋代の抽出・模式配置で、位置・範囲・同定は要確認。",
    }
    areas_sui = make_areas("sui")
    sui_records = []
    # 隋城闕古跡
    sui07_cand, sui07_excl = select_items(ex07, "隋", exclude_ids=sui_cfg["ex07_exclude_ids"])
    for it in sui07_cand:
        name = clean_name(it["name"])
        if it["id"] in sui_cfg.get("name_overrides", {}):
            name = sui_cfg["name_overrides"][it["id"]]
        kind = era_kind(name, it["category"])
        rec = base_record("sui", "隋", it, name, kind, "隋城闕古跡")
        if not rec:
            continue
        line = lid_num(it["line_ids"][0])
        if 1240 <= line <= 1252:
            rec["_loc_type"] = "outer_gate" if name in gate_pos else "outer"
        elif 1253 <= line <= 1352:
            rec["_loc_type"] = "area"; rec["_loc_id"] = "tang-area-palace"
        elif 1353 <= line <= 1389:
            rec["_loc_type"] = "area"; rec["_loc_id"] = "tang-area-imperial"
        elif 1390 <= line <= 1408:
            rec["_loc_type"] = "area"; rec["_loc_id"] = "tang-area-dongcheng"
        elif 1409 <= line <= 1477:
            rec["_loc_type"] = "area"; rec["_loc_id"] = "tang-area-dongduyuan"
        else:
            rec["_loc_type"] = "none"; rec["_reason"] = "隋城闕古跡の区域範囲外（要確認）"
        rec["confidence"] = "中" if name in sui_cfg.get("mid_names", []) else "低"
        rec["_it"] = it; rec["_section"] = "隋城闕古跡"
        sui_records.append(rec)
    # 京城部 隋有（抽出era_tags=隋＋本文に隋の明記がある追加項目）
    extra_sui = sui_cfg.get("ex01_extra_include_ids", {})
    ex01_sui_items = [x for x in ex01 if ("隋" in (x.get("era_tags") or []) or x["id"] in extra_sui)]
    sui01_cand, sui01_excl = select_items(
        ex01_sui_items, None, include_ids={x["id"] for x in ex01_sui_items},
        exclude_names=sui_cfg.get("ex01_exclude_names", []),
        exclude_reasons=sui_cfg.get("ex01_extra_exclude_reasons", {}))
    for it in sui01_cand:
        name = clean_name(it["name"])
        if it["id"] in sui_cfg.get("name_overrides", {}):
            name = sui_cfg["name_overrides"][it["id"]]
        kind = era_kind(name, it["category"])
        is_extra = it["id"] in extra_sui
        rec = base_record("sui", "隋", it, name, kind, "京城門坊街隅古跡（隋有）",
                          tags_override=["隋"] if is_extra else None,
                          basis_override=extra_sui[it["id"]] if is_extra else None)
        if not rec:
            continue
        line = lid_num(it["line_ids"][0])
        if line < first_fang_line:
            rec["_loc_type"] = "outer_gate" if name in gate_pos else "none"
            if rec["_loc_type"] == "none":
                rec["_reason"] = "坊見出し前の記事で配置先なし（要確認）"
        else:
            f = find_ward_for_line(line, fang_by_line)
            if f:
                rec["_loc_type"] = "ward"; rec["_loc_id"] = f["id"]
            else:
                rec["_loc_type"] = "none"; rec["_reason"] = "対応する坊が無い（要確認）"
        rec["_it"] = it; rec["_section"] = "京城門坊街隅古跡（隋有）"
        sui_records.append(rec)
    sui_final, sui_unplaced = place_records("sui", sui_records, areas_sui, sui_notes)
    sui_excluded = sui07_excl + sui01_excl

    # ================= 五代 =================
    wd_cfg = spec["wudai"]
    areas_wd = make_areas("wudai")
    wd_notes = {
        "default": "『河南志』（元代重編本系統・二次編纂）の宋城闕古跡・京城部から五代（後梁・後唐・後晉・後漢・後周）タグ／本文明記の施設を抽出。時代タグは抽出era_tags/era_basisと本文の王朝名に基づく（要確認）。位置・範囲は模式・要確認。",
    }
    wd_cand, wd_excl = select_items(ex09, "五代", exclude_ids=wd_cfg["exclude_ids"])
    wd_records = []
    for it in wd_cand:
        name = clean_name(it["name"])
        if it["id"] in wd_cfg.get("name_overrides", {}):
            name = wd_cfg["name_overrides"][it["id"]]
        kind = era_kind(name, it["category"])
        rec = base_record("wudai", "五代", it, name, kind, "宋城闕古跡（五代）")
        if not rec:
            continue
        line = lid_num(it["line_ids"][0])
        if line <= 1946:
            rec["_loc_type"] = "area"; rec["_loc_id"] = "tang-area-palace"
        elif line <= 1977:
            rec["_loc_type"] = "area"; rec["_loc_id"] = "tang-area-imperial"
        elif line >= 1979:
            rec["_loc_type"] = "area"; rec["_loc_id"] = "tang-area-dongcheng"
        else:
            rec["_loc_type"] = "none"; rec["_reason"] = "宋城闕古跡の区域範囲外（要確認）"
        txt = it.get("description", "") + it.get("era_basis", "")
        rec["confidence"] = "中" if any(k in txt for k in ["梁", "後唐", "晉", "漢", "周", "五代"]) else "低"
        rec["_it"] = it; rec["_section"] = "宋城闕古跡（五代）"
        wd_records.append(rec)
    # 京城部の五代記事（本文に五代王朝の明記がある項目のみ校訂採用）
    ex01_wd = wd_cfg.get("ex01_include_ids", {})
    for it in ex01:
        if it["id"] not in ex01_wd:
            continue
        name = clean_name(it["name"])
        if it["id"] in wd_cfg.get("name_overrides", {}):
            name = wd_cfg["name_overrides"][it["id"]]
        kind = era_kind(name, it["category"])
        rec = base_record("wudai", "五代", it, name, kind, "京城門坊街隅古跡（五代）",
                          tags_override=["五代"], basis_override=ex01_wd[it["id"]])
        if not rec:
            continue
        line = lid_num(it["line_ids"][0])
        if line < first_fang_line:
            rec["_loc_type"] = "none"; rec["_reason"] = "坊見出し前の記事で配置先なし（要確認）"
        else:
            f = find_ward_for_line(line, fang_by_line)
            if f:
                rec["_loc_type"] = "ward"; rec["_loc_id"] = f["id"]
            else:
                rec["_loc_type"] = "none"; rec["_reason"] = "対応する坊が無い（要確認）"
        rec["confidence"] = "中"
        rec["_it"] = it; rec["_section"] = "京城門坊街隅古跡（五代）"
        wd_records.append(rec)
    wd_final, wd_unplaced = place_records("wudai", wd_records, areas_wd, wd_notes)

    # ================= 北宋 =================
    sg_cfg = spec["song"]
    areas_sg = make_areas("song")
    sg_notes = {
        "default": "『河南志』宋城闕古跡／京城部（元代重編本系統・二次編纂）。宋タグ・「今」記事に基づく模式配置で、位置・範囲・同定は要確認。",
    }
    sg_records = []
    # 宋城闕古跡（宋タグ）
    sg09_cand, sg09_excl = select_items(ex09, "宋", exclude_ids=sg_cfg["ex09_exclude_ids"])
    for it in sg09_cand:
        name = clean_name(it["name"])
        if it["id"] in sg_cfg.get("ex09_name_overrides", {}):
            name = sg_cfg["ex09_name_overrides"][it["id"]]
        kind = era_kind(name, it["category"])
        rec = base_record("song", "北宋", it, name, kind, "宋城闕古跡（宋）")
        if not rec:
            continue
        line = lid_num(it["line_ids"][0])
        if 1801 <= line <= 1946:
            rec["_loc_type"] = "area"; rec["_loc_id"] = "tang-area-palace"
        elif 1947 <= line <= 1977:
            rec["_loc_type"] = "area"; rec["_loc_id"] = "tang-area-imperial"
        elif 1979 <= line <= 1987:
            rec["_loc_type"] = "area"; rec["_loc_id"] = "tang-area-dongcheng"
        else:
            rec["_loc_type"] = "none"; rec["_reason"] = "宋城闕古跡の区域範囲外（要確認）"
        basis = it.get("era_basis", "")
        txt = basis + " " + it.get("description", "")
        explicit_basis = ("明記「" in basis) or ("明記:" in basis)
        rec["confidence"] = "中" if (explicit_basis or any(k in txt for k in ["太平興國", "景德", "景祐", "皇祐"])) else "低"
        rec["_it"] = it; rec["_section"] = "宋城闕古跡（宋）"
        sg_records.append(rec)
    # 京城部 宋（「今」施設候補を校訂して採用）
    ex01_sg_items = [x for x in ex01 if "宋" in (x.get("era_tags") or [])]
    include_ids = set(sg_cfg.get("ex01_include_ids", []))
    sg01_cand, sg01_excl = select_items(ex01_sg_items, "宋", include_ids=include_ids,
                                        exclude_reasons=sg_cfg.get("ex01_exclude_reasons", {}))
    for it in sg01_cand:
        name = clean_name(it["name"])
        if it["id"] in sg_cfg.get("ex01_name_overrides", {}):
            name = sg_cfg["ex01_name_overrides"][it["id"]]
        kind = era_kind(name, it["category"])
        rec = base_record("song", "北宋", it, name, kind, "京城門坊街隅古跡（宋・今）")
        if not rec:
            continue
        line = lid_num(it["line_ids"][0])
        if line < first_fang_line:
            rec["_loc_type"] = "outer_gate" if name in gate_pos else "outer"
        else:
            f = find_ward_for_line(line, fang_by_line)
            if f:
                rec["_loc_type"] = "ward"; rec["_loc_id"] = f["id"]
            else:
                rec["_loc_type"] = "none"; rec["_reason"] = "対応する坊が無い（要確認）"
        basis = it.get("era_basis", "")
        txt = basis + " " + it.get("description", "")
        explicit_basis = ("明記「" in basis) or ("明記:" in basis)
        rec["confidence"] = "中" if (explicit_basis or any(k in txt for k in ["景祐", "皇祐", "宋", "太祖", "今"])) else "低"
        rec["_it"] = it; rec["_section"] = "京城門坊街隅古跡（宋・今）"
        sg_records.append(rec)
    sg_final, sg_unplaced = place_records("song", sg_records, areas_sg, sg_notes)
    sg_excluded = sg09_excl + sg01_excl

    # ---------------- 五代・北宋 外城門の追加調査（河南志・宋史・宋会要） ----------------
    og_spec = spec["outer_gates"]
    og_sources = og_spec["sources"]

    def og_research_refs(ids):
        out = []
        for sid in ids:
            s = og_sources.get(sid)
            if s:
                out.append(OrderedDict([(k, s[k]) for k in ("id", "work", "chapter", "quote", "url", "note")]))
        return out

    def og_area_xy(area, x, y):
        r = area["rect"]
        return round((x - r["x"]) / r["w"], 4), round((y - r["y"]) / r["h"], 4)

    def make_outer_gate(era_key, label, cfg, area, section_title, source_work="河南志", source_kind=None):
        refs = []
        for lid in cfg.get("line_ids", []):
            rr = hz_ref(lid)
            if rr:
                refs.append(rr)
        rx, ry = og_area_xy(area, cfg["x"], cfg["y"])
        r = area["rect"]
        if not (r["x"] - 0.02 <= cfg["x"] <= r["x"] + r["w"] + 0.02 and r["y"] - 0.02 <= cfg["y"] <= r["y"] + r["h"] + 0.02):
            errs.append(f"{era_key} 外城門 {cfg['name']}: 外郭矩形外 ({cfg['x']},{cfg['y']})")
        rec = OrderedDict([
            ("id", f"era-{era_key}-{cfg['id']}"), ("source_id", cfg["id"]), ("source_work", source_work),
            ("era", era_key), ("era_label", label),
            ("era_tags", [label]), ("extraction_era_tags", []),
            ("era_basis", "河南志 京城部（自隋通敘至宋）・宋史地理志・宋会要輯稿（要確認）"),
            ("source_section", section_title), ("source_category", "門"),
            ("raw_name", cfg["name"]), ("name", cfg["name"]), ("kind", "門"),
            ("status", "配置"), ("place_type", "area"), ("confidence", cfg.get("confidence", "低")),
            ("excavated", False), ("ward_id", ""), ("ward_name", ""),
            ("area_id", area["id"]), ("area_name", area["name"]), ("location_name", area["name"]),
            ("rx", rx), ("ry", ry), ("x", round(float(cfg["x"]), 1)), ("y", round(float(cfg["y"]), 1)),
            ("position_text", f"{area['name']}の城壁上（{cfg['direction']}面・城門位置・模式）"),
            ("source_layer", src_label), ("original_layer", section_title), ("source_layers", [src_label]),
            ("source_refs", refs), ("source_text", refs[0]["source_text"] if refs else ""),
            ("link", refs[0]["link"] if refs else ""),
            ("description", og_sources.get(cfg.get("research_source_ids", ["HZ-01"])[0], {}).get("quote", "")),
            ("basis", f"『河南志』{section_title}・『宋史』地理志・『宋會要輯稿』の外城門記事（{'・'.join(r['ref'] for r in refs) if refs else '宋史地理志'}）を基に、{area['name']}の城壁上へ模式配置。位置・範囲は要確認。"),
            ("note", cfg["note"] + " 『河南志』（元代重編本系統・二次編纂）の京城部記事と宋史・宋会要を併記（要確認）。"),
            ("requires_review", True), ("unplaced_reason", ""),
            ("outer_gate", True), ("direction", cfg["direction"]),
            ("research_refs", og_research_refs(cfg.get("research_source_ids", []))),
        ])
        if source_kind:
            rec["source_kind"] = source_kind
        return rec

    # 五代: 外城8門を追加
    og_wd_area = {a["id"]: a for a in areas_wd}["tang-area-outer"]
    og_wd_added = []
    for cfg in og_spec["wudai"]["gates"]:
        rec = make_outer_gate("wudai", "五代", cfg, og_wd_area, "京城門坊街隅古跡（五代外城門）")
        og_wd_added.append(rec)
    wd_final.extend(og_wd_added)
    # 北宋: 既存8門に外城門の方向・研究出典を付与し、西面關門を追加
    og_sg_area = {a["id"]: a for a in areas_sg}["tang-area-outer"]
    og_existing_notes = og_spec["song"]["existing_notes"]
    for rec in sg_final:
        info = og_existing_notes.get(rec["name"])
        if info and rec.get("area_id") == "tang-area-outer" and rec["kind"] == "門":
            rec["outer_gate"] = True
            rec["direction"] = info["direction"]
            rec["research_refs"] = og_research_refs(["HZ-01", "SS-85", "SHY-097"])
            rec["position_text"] = f"{rec['area_name']}の城壁上（{info['direction']}面・城門位置・模式）"
            rec["note"] = rec["note"] + " 外城門研究: " + info["append"]
    og_sg_added = []
    for cfg in og_spec["song"]["new_gates"]:
        rec = make_outer_gate("song", "北宋", cfg, og_sg_area, "外城門研究（宋史地理志・河南志京城部）",
                              source_work="宋史", source_kind="外城門補遺")
        og_sg_added.append(rec)
    sg_final.extend(og_sg_added)

    # ---------------- Issue #12: 北宋レイヤー充実（坊注再抽出＋洛陽名園記19園） ----------------
    sr_spec = load(ROOT / "data" / "song_reenrich_spec.json")
    fang_by_name = {}
    for fe in fang_entries:
        fang_by_name.setdefault(fe["name"], fe)
    sr_placed_groups = {}
    sr_new = []
    sr_base_note = "『河南志』（元代重編本系統・二次編纂）の京城部坊注を再抽出し、宋の賜名・重修・今存・宋人関係等で北宋存続を判定（要確認）。位置は坊内の模式配置。"

    def make_ward_record(rec, ward_name, kind, category, conf, status, source_work, source_layer_label, source_section, note, refs, research_refs, source_kind, basis, unplaced_reason, description, source_text, link):
        rec["ward_id"] = ""
        rec["ward_name"] = ""
        rec["area_id"] = ""
        rec["area_name"] = ""
        rec["location_name"] = ""
        rec["rx"] = None; rec["ry"] = None; rec["x"] = None; rec["y"] = None
        rec["place_type"] = ""
        rec["status"] = status; rec["confidence"] = conf
        rec["source_work"] = source_work; rec["source_layer"] = source_layer_label
        rec["original_layer"] = source_section; rec["source_layers"] = [source_layer_label]
        rec["source_refs"] = refs; rec["research_refs"] = research_refs
        rec["source_text"] = source_text; rec["link"] = link
        rec["description"] = description; rec["basis"] = basis; rec["note"] = note
        rec["source_kind"] = source_kind; rec["source_section"] = source_section
        rec["source_category"] = category; rec["kind"] = kind
        rec["requires_review"] = True; rec["excavated"] = False
        rec["unplaced_reason"] = unplaced_reason
        if status == "配置" and ward_name:
            fe = fang_by_name.get(ward_name)
            if fe:
                rec["place_type"] = "ward"; rec["ward_id"] = fe["id"]; rec["ward_name"] = fe["name"]; rec["location_name"] = fe["name"]
                sr_placed_groups.setdefault(fe["id"], []).append(rec)
                return rec
            errs.append(f"song {rec['id']}: 坊名 {ward_name} が坊格子に無い")
        rec["status"] = "未配置"
        rec["unplaced_reason"] = unplaced_reason or f"坊名を特定できないため未配置（{ward_name or '様式・位置不明'}・要確認）"
        rec["basis"] = "未配置: " + rec["unplaced_reason"]
        rec["position_text"] = "未配置（" + rec["unplaced_reason"] + "）"
        return rec

    # 河南志 坊注からの北宋存続施設
    for it in sr_spec["henanzhi_items"]:
        refs = []
        rr = hz_ref(it["line_id"])
        if rr:
            refs.append(rr)
        if not refs:
            continue
        rec = OrderedDict([
            ("id", f"era-song-{it['id']}"), ("source_id", it["id"]), ("source_work", "河南志"),
            ("era", "song"), ("era_label", "北宋"),
            ("era_tags", ["北宋"]), ("extraction_era_tags", []),
            ("era_basis", "『河南志』京城部坊注の宋存続明記（賜名・重修・今存・宋人関係等・要確認）"),
            ("source_section", "京城門坊街隅古跡（坊注再抽出・北宋）"), ("source_category", it["category"]),
            ("raw_name", it["name"]), ("name", it["name"]), ("kind", it["kind"]),
            ("position_text", ""), ("requires_review", True), ("unplaced_reason", ""),
        ])
        make_ward_record(rec, it["ward"], it["kind"], it["category"], it["confidence"], "配置",
                         "河南志", src_label, "京城門坊街隅古跡（坊注再抽出・北宋）",
                         it["note"] + " " + sr_base_note, refs, [], "坊注再抽出",
                         f"『河南志』京城部坊注（{it['line_id']}）の宋存続記事に基づき、{it['ward']}内へ模式配置。位置・範囲は要確認。",
                         "", refs[0]["source_text"], refs[0]["source_text"], refs[0]["link"])
        sr_new.append(rec)
    # 洛陽名園記 19園
    for g in sr_spec["gardens"]:
        refs = []
        for lid in g.get("line_ids", []):
            rr = hz_ref(lid)
            if rr:
                refs.append(rr)
        g13_ref = OrderedDict([
            ("id", f"MYJ-{g['id']}"), ("work", "洛陽名園記"), ("chapter", "洛陽名園記 " + g["book_name"]),
            ("book_name", g["book_name"]), ("quote", g["main_quote"]), ("line_ids", g["main_line_ids"]),
            ("translation_url", g["translation_url"]), ("full_quote", g["quote"]),
            ("url", g["source_url"]), ("base_text", g["base_text"]),
            ("note", g["citation_note"]),
            ("gis_status", g["gis_status"]), ("gis_clue", g["gis_clue"]), ("gis_note", g["gis_note"]),
        ])
        if g.get("collation"):
            g13_ref["collation"] = OrderedDict(g["collation"])
        research = [g13_ref]
        note = g["note"] + " 出典節に『洛陽名園記』四庫全書本（暫定・底本未確定）の主要句と和訳行アンカー（" + g["translation_line"] + "）、GIS対応表（" + g["gis_status"] + "・要確認）を表示。『河南志』（元代重編本系統・二次編纂）の坊注と併記。"
        rec = OrderedDict([
            ("id", f"era-song-MYJ-{g['id']}"), ("source_id", g["id"]), ("source_work", "洛陽名園記"),
            ("era", "song"), ("era_label", "北宋"),
            ("era_tags", ["北宋"]), ("extraction_era_tags", []),
            ("era_basis", "李格非『洛陽名園記』（北宋・1095年・四庫全書本暫定・底本未確定・要確認）"),
            ("source_section", "洛陽名園記（北宋・李格非）"), ("source_category", "池園"),
            ("raw_name", g["name"]), ("name", g["name"]), ("book_name", g["book_name"]), ("kind", "池園"),
            ("position_text", ""), ("requires_review", True), ("unplaced_reason", ""),
            ("owner", g["owner"]), ("garden", True),
        ])
        src_layer = "洛陽名園記（北宋・李格非・四庫全書本暫定・底本未確定）"
        refs_txt = refs[0]["source_text"] if refs else ""
        link = refs[0]["link"] if refs else g["source_url"]
        if g["status"] == "配置" and g["gis_status"] == "対応":
            g13_basis = f"『洛陽名園記』（北宋・李格非・四庫全書本暫定・底本未確定）の{g['book_name']}記事に基づく。本文に坊名「{g['ward']}」の明記あり（GIS対応表: 対応）。坊名から{g['ward']}へ模式配置（要確認）。"
        elif g["status"] == "配置":
            g13_basis = f"『洛陽名園記』（北宋・李格非・四庫全書本暫定・底本未確定）の{g['book_name']}記事に基づく。本文に坊名の記載なし。GIS対応表: 推定（要確認）。{g['ward']}へ模式配置（要確認）。"
        else:
            g13_basis = f"『洛陽名園記』（北宋・李格非・四庫全書本暫定・底本未確定）の{g['book_name']}記事に基づく。坊名・位置の記載が乏しいため未配置（GIS対応表: 未収録・要確認）。"
        g13_unplaced = "" if g["status"] == "配置" else "本文に坊名の記載がなく未配置（GIS対応表: 未収録・位置手がかりは対応表に記録済み・要確認）。"
        make_ward_record(rec, g["ward"], "池園", "池園", g["confidence"], g["status"],
                         "洛陽名園記", src_layer, "洛陽名園記（北宋・李格非）", note, refs, research,
                         "洛陽名園記", g13_basis,
                         g13_unplaced, g["quote"], refs_txt, link)
        if refs:
            rec["source_text"] = refs[0]["source_text"]
        sr_new.append(rec)
    # 坊内に複数ある場合は格子配置
    for fid, grp in sr_placed_groups.items():
        fe = next((x for x in fang_entries if x["id"] == fid), None)
        if not fe:
            continue
        r = fe["rect"]
        n = len(grp)
        cols = max(1, math.ceil(math.sqrt(n * 1.25)))
        rows = math.ceil(n / cols)
        for i, rec in enumerate(grp):
            col, row = i % cols, i // cols
            rx = 0.16 + (col + 0.5) * (0.68 / cols)
            ry = 0.16 + (row + 0.5) * (0.68 / rows)
            rec["rx"], rec["ry"] = round(rx, 4), round(ry, 4)
            rec["x"] = round(r["x"] + rx * r["w"], 1)
            rec["y"] = round(r["y"] + ry * r["h"], 1)
            rec["position_text"] = f"{fe['name']}内・模式配置（坊注／名園記・要確認）"
    # 既存北宋の重複寺観へ再抽出注記
    for rec in sg_final:
        en = sr_spec.get("existing_notes", {}).get(rec["name"])
        if en and rec["era"] == "song" and rec["kind"] in ("寺", "観", "礼制", "宮殿", "池園"):
            rec["reenrich_note"] = en
            rec["note"] = rec["note"] + " " + en
    sg_final.extend(sr_new)
    sg_unplaced.extend([r for r in sr_new if r["status"] != "配置"])
    # 五代候補（宋存続未確認の五代建院等）
    wd_temple_candidates = []
    for c in sr_spec["wudai_candidates"]:
        refs = []
        rr = hz_ref(c["line_id"])
        if rr:
            refs.append(rr)
        wd_temple_candidates.append(OrderedDict([
            ("name", c["name"]), ("category", c["category"]), ("kind", c["kind"]),
            ("ward", c["ward"]), ("line_id", c["line_id"]), ("source_refs", refs),
            ("source_text", refs[0]["source_text"] if refs else ""), ("link", refs[0]["link"] if refs else ""),
            ("note", c["note"] + " 『河南志』京城部坊注（元代重編本系統・二次編纂）・宋存続未確認（要確認）。"),
            ("status", "五代候補（北宋存続未確認）"),
        ]))

    # ---------------- 金・元の参考情報（レイヤー化しない） ----------------
    import glob
    gold_yuan = []
    for fn in sorted(glob.glob(str(HZ / "解説" / "抽出_0*.json"))):
        d = load(Path(fn))
        for it in d.get("items", []):
            tags = it.get("era_tags") or []
            if "金" in tags or "元" in tags:
                gold_yuan.append(OrderedDict([
                    ("id", it["id"]), ("section", it.get("section", "")), ("name", it["name"]),
                    ("category", it["category"]), ("line_ids", it.get("line_ids", [])),
                    ("era_tags", tags), ("era_basis", it.get("era_basis", "")),
                    ("description", it.get("description", "")),
                    ("note", "金・元記述は隋・五代・北宋レイヤーに混入させず参考情報として分離（要確認）。"),
                ]))

    # ---------------- 集計 ----------------
    def summarize(era_key, label, areas, records, unplaced, excluded, notes, extra_source=None):
        by_status = Counter(r["status"] for r in records)
        by_conf = Counter(r["confidence"] for r in records)
        by_kind = Counter(r["kind"] for r in records)
        placed_by_conf = Counter(r["confidence"] for r in records if r["status"] == "配置")
        return OrderedDict([
            ("id", era_key), ("label", label),
            ("fang_total", len(fang_entries)),
            ("areas_total", len(areas)),
            ("facilities_total", len(records)),
            ("placed", by_status.get("配置", 0)),
            ("unplaced", by_status.get("未配置", 0)),
            ("by_status", {k: by_status.get(k, 0) for k in ("配置", "未配置")}),
            ("by_confidence", {k: by_conf.get(k, 0) for k in ("高", "中", "低")}),
            ("placed_by_confidence", {k: placed_by_conf.get(k, 0) for k in ("高", "中", "低")}),
            ("by_kind", dict(by_kind)),
            ("excluded_count", len(excluded)),
            ("notes", notes),
            ("extra_source", extra_source or {}),
        ])

    eras["sui"] = OrderedDict([
        ("id", "sui"), ("label", "隋"),
        ("title", "隋代洛陽レイヤー（『河南志』隋城闕古跡・京城隋有）"),
        ("area_defs", spec["era_area_defs"]["sui"]),
        ("areas", areas_sui),
        ("facilities", sui_final),
        ("unplaced", sui_unplaced),
        ("excluded", sui_excluded),
        ("notes", sui_notes),
        ("summary", summarize("sui", "隋", areas_sui, sui_final, sui_unplaced, sui_excluded, sui_notes, {"隋城闕古跡": len(sui07_cand), "京城門坊街隅古跡（隋有）": len(sui01_cand)})),
    ])
    eras["wudai"] = OrderedDict([
        ("id", "wudai"), ("label", "五代"),
        ("title", "五代洛陽レイヤー（『河南志』宋城闕古跡の五代タグ）"),
        ("area_defs", spec["era_area_defs"]["wudai"]),
        ("areas", areas_wd),
        ("facilities", wd_final),
        ("unplaced", wd_unplaced),
        ("excluded", wd_excl),
        ("notes", wd_notes),
        ("summary", summarize("wudai", "五代", areas_wd, wd_final, wd_unplaced, wd_excl, wd_notes, {"宋城闕古跡（五代タグ）": len(wd_cand), "京城門坊街隅古跡（五代）": len(ex01_wd)})),
    ])
    eras["song"] = OrderedDict([
        ("id", "song"), ("label", "北宋"),
        ("title", "北宋洛陽レイヤー（『河南志』120坊・宋城闕古跡・京城部宋/今）"),
        ("area_defs", spec["era_area_defs"]["song"]),
        ("areas", areas_sg),
        ("facilities", sg_final),
        ("unplaced", sg_unplaced),
        ("excluded", sg_excluded),
        ("notes", sg_notes),
        ("summary", summarize("song", "北宋", areas_sg, sg_final, sg_unplaced, sg_excluded, sg_notes, {"宋城闕古跡（宋タグ）": len(sg09_cand), "京城門坊街隅古跡（宋・今）": len(sg01_cand)})),
    ])

    # 坊の校注（河南志120・唐108・本文113）
    tang_only = [{"name": x} for x in gis.get("tang_only_in_gis", [])]
    variants = []
    for m in gis["fang_matches"]:
        if m.get("status") == "推定同定（要確認）":
            variants.append(OrderedDict([("henanzhi_no", m.get("henanzhi_no")), ("henanzhi_name", m.get("henanzhi_name")),
                                         ("gis_id", m.get("gis_id")), ("gis_name", m.get("gis_name")), ("note", m.get("note", ""))]))
    unrecorded_list = [OrderedDict([("henanzhi_no", u["no"]), ("henanzhi_name", u["name"]), ("line_id", u["line_id"]), ("note", u["note"])]) for u in sorted(unrecorded, key=lambda x: x["no"])]
    extra_positions = [OrderedDict([("no", no), ("name", nm), ("column_id", cid), ("slot", sl)]) for no, nm, cid, sl in placed_extra]

    obj = OrderedDict()
    obj["_note"] = "Issue #9 隋・五代・北宋 時代別レイヤー（『河南志』連携。元代重編本系統・二次編纂）。scripts/generate_era_layers.py による自動生成物（手編集禁止）。編集は data/era_layers_spec.json へ。既存の北魏・唐データは変更しない。"
    obj["schema_version"] = spec["schema_version"]
    obj["generated_at"] = spec["generated_at"]
    obj["generator"] = "scripts/generate_era_layers.py"
    obj["source"] = src
    obj["coordinate_system"] = OrderedDict([
        ("note", "唐洛陽レイヤーと同じ独自模式座標系（原点＝定鼎門街×洛水）を共有。北魏レイヤーとは別座標系。"),
        ("origin", "定鼎門街×洛水"), ("x", "東方向（メートル）"), ("y", "南方向（メートル）"),
        ("cell_m", cell), ("pitch_x_m", px), ("pitch_y_m", py),
    ])
    obj["fang_grid_summary"] = OrderedDict([
        ("total", len(fang_entries)), ("matched_tang", len(fang_entries) - len(unrecorded)),
        ("extra_unrecorded", len(unrecorded)), ("tang_only", len(tang_only)),
        ("variants", len(variants)), ("henanzhi_total", 120), ("tang_total", 108), ("tang_text_total", 113),
        ("note", "『河南志』120坊＝唐108条目対応104（対応99・推定5）＋未収録16。唐のみ4坊・表記異同5件は校注。坊格子は唐108条目不変・隋/五代/北宋レイヤー用に120坊を模式表示。"),
    ])
    obj["fang_grid"] = fang_entries
    obj["fang_extra_positions"] = extra_positions
    obj["fang_crosswalk"] = OrderedDict([
        ("tang_only", tang_only), ("variants", variants), ("unrecorded", unrecorded_list),
        ("note", "隋103里（『唐兩京城坊考』L2987に「隋曰里一百三」）と河南志120坊の関係は要確認。北宋は河南志120坊を表示。坊格子・唐108条目は変更しない。"),
    ])
    obj["eras"] = eras
    eras["wudai"]["temple_candidates"] = wd_temple_candidates
    obj["song_reenrich"] = OrderedDict([
        ("source", sr_spec["luoyang_mingyuan"]),
        ("henanzhi_rule", "河南志京城部坊注（120坊）から禪院・尼院・寺・観・廟・祠・宅・園を再抽出し、宋の賜名・重修・今存・宋人関係等で北宋存続を判定（要確認）。五代建院で宋存続が確認できないものは wudai_temple_candidates として分離。"),
        ("counts", OrderedDict([
            ("henanzhi_new", len(sr_spec["henanzhi_items"])),
            ("gardens_total", len(sr_spec["gardens"])),
            ("gardens_placed", sum(1 for g in sr_spec["gardens"] if g["status"] == "配置")),
            ("gardens_unplaced", sum(1 for g in sr_spec["gardens"] if g["status"] != "配置")),
            ("song_new_total", len(sr_spec["henanzhi_items"]) + len(sr_spec["gardens"])),
            ("wudai_candidates", len(wd_temple_candidates)),
            ("existing_notes", len(sr_spec.get("existing_notes", {}))),
        ])),
        ("wudai_temple_candidates", wd_temple_candidates),
        ("existing_notes", sr_spec.get("existing_notes", {})),
        ("garden_names", [g["name"] for g in sr_spec["gardens"]]),
        ("note", "Issue #12: 北宋レイヤー充実（河南志京城部坊注再抽出＋李格非『洛陽名園記』19園）。『洛陽名園記』の底本はWikisource等の公開電子テキストを暫定とし底本未確定。既存北宋の確定値・他レイヤーは変更しない。"),
    ])
    obj["outer_gate_research"] = OrderedDict([
        ("sources", og_sources),
        ("wudai", OrderedDict([
            ("title", og_spec["wudai"]["title"]), ("note", og_spec["wudai"]["note"]),
            ("gates", [g["name"] for g in og_spec["wudai"]["gates"]]),
            ("not_attested", og_spec["wudai"]["not_attested"]),
        ])),
        ("song", OrderedDict([
            ("title", og_spec["song"]["title"]), ("note", og_spec["song"]["note"]),
            ("gates", ["定鼎門", "長夏門", "厚載門", "上東門", "羅門", "建春門", "關門", "安喜門", "徽安門"]),
            ("former_gates", og_spec["song"]["former_gates"]),
            ("variants", og_spec["song"]["variants"]),
            ("existing_notes", og_spec["song"]["existing_notes"]),
        ])),
        ("counts", OrderedDict([
            ("wudai_added", len(og_wd_added)), ("wudai_outer_total", sum(1 for f in wd_final if f.get("outer_gate"))),
            ("song_added", len(og_sg_added)), ("song_outer_total", sum(1 for f in sg_final if f.get("outer_gate"))),
        ])),
        ("note", "五代・北宋の外城（羅郭城）門の追加調査。北宋既存8門を保持し、五代8門と北宋西面關門を追加。宋史9門と河南志・宋会要8門の異同、永通門から羅門への交代、安喜/安善の異同は要確認。位置は模式。"),
    ])
    obj["reference_gold_yuan"] = gold_yuan
    return obj, errs


def dump(o):
    return json.dumps(o, ensure_ascii=False, indent=2) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    obj, errs = build()
    if errs:
        print("ERROR: 時代別レイヤーの生成を中止しました（data/era_layers.json は変更していません）")
        for e in errs:
            print("  -", e)
        return 1
    if args.check:
        if not OUT.is_file() or json.loads(OUT.read_text(encoding="utf-8")) != obj:
            print("NG: data/era_layers.json が最新でない")
            return 1
        s = obj["fang_grid_summary"]
        print("OK: data/era_layers.json は最新（坊格子{}・未収録{}／隋{}・五代{}・北宋{}）".format(
            s["total"], s["extra_unrecorded"],
            obj["eras"]["sui"]["summary"]["facilities_total"],
            obj["eras"]["wudai"]["summary"]["facilities_total"],
            obj["eras"]["song"]["summary"]["facilities_total"]))
        return 0
    OUT.write_text(dump(obj), encoding="utf-8", newline="\n")
    print("generated:", OUT.relative_to(ROOT), json.dumps({
        "fang_grid": obj["fang_grid_summary"],
        "eras": {k: v["summary"] for k, v in obj["eras"].items()},
        "gold_yuan": len(obj["reference_gold_yuan"]),
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
