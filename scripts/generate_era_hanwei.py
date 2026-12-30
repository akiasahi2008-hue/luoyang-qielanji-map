# -*- coding: utf-8 -*-
"""Issue #10: 後漢・魏・晉（漢魏洛陽故城）の時代別レイヤーを生成する（『河南志』連携）。

- 共用する土台: 北魏レイヤーと同じ座標系（原点＝宮前閶闔門）・外郭/内城の模式矩形。
- 入力（読み取り専用）:
    ../../河南志/解説/抽出_02_周城古跡.json（周の参考分離）
    ../../河南志/解説/抽出_03_後漢城闕古跡.json
    ../../河南志/解説/抽出_04_魏城闕古跡.json
    ../../河南志/解説/抽出_05_晉城闕古跡.json
    ../../河南志/原文/行対応表.json、../../河南志/和訳/index.html（id="L####"）
    data/areas.json（北魏の区域矩形・座標系）・data/places.json（北魏施設との同名対応）
    data/era_layers.json（金・元参考4件の維持）
- 編集元スペック: data/era_hanwei_spec.json
- 出力: data/era_hanwei.json（自動生成物・手編集禁止）
- 実行: python -X utf8 scripts/generate_era_hanwei.py / --check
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
SPEC = ROOT / "data" / "era_hanwei_spec.json"
JIN_SPEC = ROOT / "data" / "jin_yiwen_spec.json"
OUT = ROOT / "data" / "era_hanwei.json"
FAC_CATS = {"門", "寺観", "池園", "邸宅官署", "宮殿", "橋渠", "市場"}


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def lid_num(lid: str) -> int:
    return int(str(lid).lstrip("L"))


def clean_name(raw: str) -> str:
    s = raw.strip().strip("。、，,；; ")
    s = re.sub(r"^(?:次|又|其北|其南|其東|其西|殿後|門南|殿前|前有|後有|內有|門內)", "", s)
    return s or raw


def era_kind(name: str, category: str, override=None) -> str:
    if override:
        return override
    if category == "市場":
        return "市場"
    if name in ("明堂", "辟雍", "靈臺"):
        return "礼制"
    if category == "門" or name.endswith("門"):
        return "門"
    if category == "宮殿":
        return "宮殿"
    if category == "寺観":
        if "寺" in name:
            return "寺"
        return "観"
    if category == "池園":
        return "池園"
    if category == "橋渠":
        if name.endswith("橋"):
            return "橋"
        return "水利"
    if category == "邸宅官署":
        if any(k in name for k in ("宅", "第")):
            return "邸宅"
        if any(k in name for k in ("明堂", "辟雍", "靈臺", "廟", "祠", "壇")):
            return "礼制"
        return "官署"
    return "その他"


LOC_RE = re.compile(r"(在[^。]{0,14}(?:門|宮|城|里|側|外|內|隅|西|東|南|北|臺|觀)|門內|門外|宮中|宮內|城內|城外|西北隅|東北隅|之北|之西|之南|之東|洛陽宮|宮之|城南|城北|城西|城東|南宮|北宮)")


def build():
    spec = load(SPEC)
    base_areas = load(ROOT / "data" / "areas.json")
    base_area_by_id = {a["id"]: a for a in base_areas["areas"]}
    wei_places = load(ROOT / "data" / "places.json")["places"]
    wei_place_by_name = {}
    for p in wei_places:
        wei_place_by_name.setdefault(p["name"], p)
    era_layers_existing = load(ROOT / "data" / "era_layers.json")
    rows = load(HZ / "原文" / "行対応表.json")["rows"]
    hrowmap = {r["line_id"]: r for r in rows}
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

    extract = {}
    for key, rel in src["extractions"].items():
        extract[key] = load(HZ / "解説" / Path(rel).name)["items"]

    def make_areas(era_key):
        out = []
        for cfg in spec["era_area_defs"][era_key]:
            if cfg.get("base"):
                b = base_area_by_id[cfg["base"]]
                rect = dict(b["rect"])
                lab = dict(b.get("map_label") or {"x": rect["x"] + rect["w"] / 2, "y": rect["y"] + rect["h"] / 2, "size": 90})
                lab["text"] = cfg["name"]
            else:
                rect = dict(cfg["rect"])
                lab = {"text": cfg["name"], "x": round(rect["x"] + rect["w"] / 2, 1), "y": round(rect["y"] + rect["h"] / 2, 1),
                       "size": 86 if cfg["kind"] == "宮城" else 96}
            out.append(OrderedDict([
                ("id", cfg["id"]), ("name", cfg["name"]), ("kind", cfg["kind"]), ("confidence", "低"),
                ("rect", rect), ("map_label", lab),
                ("basis", f"北魏レイヤーと同じ漢魏洛陽故城の模式座標系（原点＝宮前閶闔門）を共有し、{cfg['name']}として模式表示（Issue #10）。位置・範囲は要確認。"),
                ("note", "『河南志』（元代重編本系統・二次編纂）の時代別レイヤー用の模式区域。既存の北魏区域データは変更しない。位置・範囲は要確認。"),
            ]))
        return out

    def area_subbox(area_id, rec, area_rect):
        """外郭内の城外施設は、記事の方位語から内城周辺の帯へ模式配置する。"""
        if area_id != "area-outer":
            return area_rect
        txt = (rec.get("description", "") + " " + rec.get("name", ""))
        if any(k in txt for k in ("南", "洛水", "浮橋", "城南")):
            return {"x": -2000.0, "y": 2350.0, "w": 4000.0, "h": 1650.0}
        if any(k in txt for k in ("東", "馬市", "建春門外", "七里", "石橋", "白社")):
            return {"x": 1600.0, "y": -1900.0, "w": 1900.0, "h": 3600.0}
        if any(k in txt for k in ("西", "夕陽亭", "西苑", "上西門外", "廣陽門", "津城門外", "平樂觀")):
            return {"x": -3500.0, "y": -1900.0, "w": 1900.0, "h": 3600.0}
        if any(k in txt for k in ("北", "邙", "宣平門外", "夏門外", "北門外")):
            return {"x": -2000.0, "y": -3050.0, "w": 4000.0, "h": 750.0}
        return {"x": -2000.0, "y": 2350.0, "w": 4000.0, "h": 1650.0}

    eras = OrderedDict()
    for era_key in ("houhan", "wei", "jin"):
        ecfg = spec["eras"][era_key]
        label = ecfg["label"]
        items = extract[ecfg["extraction"]]
        areas = make_areas(era_key)
        area_map = {a["id"]: a for a in areas}
        gate_pos = spec["gate_positions"].get(ecfg.get("gate_set", ""), {})
        exclude_ids = ecfg.get("exclude_ids", {})
        name_overrides = ecfg.get("name_overrides", {})
        area_overrides = ecfg.get("area_overrides", {})
        unplaced_ids = set(ecfg.get("unplaced_ids", []))
        mid_names = set(ecfg.get("mid_names", []))
        ranges = ecfg.get("line_ranges", [])
        excluded = []
        records = []

        def pick_area_by_line(line):
            for rg in ranges:
                if rg["from"] <= line <= rg["to"]:
                    if rg.get("gate"):
                        return "__GATE__"
                    return rg["area"]
            return None

        # 抽出項目
        for it in items:
            if it.get("category") not in FAC_CATS:
                continue
            if it["id"] in exclude_ids:
                excluded.append(OrderedDict([("id", it["id"]), ("name", it["name"]), ("category", it["category"]),
                                             ("line_ids", it["line_ids"]), ("reason", exclude_ids[it["id"]])]))
                continue
            name = clean_name(it["name"])
            if it["id"] in name_overrides:
                name = name_overrides[it["id"]]
            kind = era_kind(name, it["category"])
            refs = []
            for lid in it.get("line_ids", []):
                rr = hz_ref(lid)
                if rr:
                    refs.append(rr)
            if not refs:
                errs.append(f"{era_key} {it['id']}: source_ref が無い")
                continue
            line = lid_num(it["line_ids"][0])
            target = area_overrides.get(it["id"])
            gate = False
            if it["id"] in unplaced_ids:
                target = None
            elif target:
                pass
            else:
                pa = pick_area_by_line(line)
                if pa == "__GATE__":
                    if name in gate_pos:
                        gate = True
                        target = ecfg.get("gate_area", "area-inner")
                    else:
                        errs.append(f"{era_key} {it['id']}({name}): 門範囲だが gate_positions に無い")
                        target = ecfg.get("gate_area", "area-inner")
                elif pa:
                    target = pa
                else:
                    target = None
            desc = it.get("description", "") or ""
            conf = "中" if (name in mid_names or gate or LOC_RE.search(desc)) else "低"
            if it["id"] in unplaced_ids:
                conf = "低"
            records.append(OrderedDict([
                ("id", f"hw-{era_key}-{it['id']}"), ("source_id", it["id"]), ("source_work", "河南志"),
                ("era", era_key), ("era_label", label),
                ("era_tags", it.get("era_tags", [])), ("extraction_era_tags", it.get("era_tags", [])),
                ("era_basis", it.get("era_basis", "")),
                ("source_section", it.get("section", "") or ""),
                ("source_kind", "抽出"),
                ("source_category", it["category"]),
                ("raw_name", it["name"]), ("name", name), ("kind", kind),
                ("confidence", conf),
                ("source_layer", src_label), ("original_layer", it.get("section", "") or ""),
                ("source_layers", [src_label]), ("source_refs", refs),
                ("source_text", refs[0]["source_text"]), ("link", refs[0]["link"]),
                ("description", desc),
                ("_target", target), ("_gate", gate), ("_reason", "所在不明（附見・要確認）" if it["id"] in unplaced_ids else ""),
                ("_note_extra", ""),
            ]))
        # 補遺項目（本文に明記があるが抽出されなかった主要施設）
        for ex in ecfg.get("extra_items", []):
            refs = []
            for lid in ex["line_ids"]:
                rr = hz_ref(lid)
                if rr:
                    refs.append(rr)
            if not refs:
                errs.append(f"{era_key} {ex['id']}: source_ref が無い")
                continue
            desc = refs[0]["source_text"]
            gate = bool(ex.get("gate"))
            records.append(OrderedDict([
                ("id", f"hw-{era_key}-{ex['id']}"), ("source_id", ex["id"]), ("source_work", "河南志"),
                ("era", era_key), ("era_label", label),
                ("era_tags", [label]), ("extraction_era_tags", []),
                ("era_basis", "本文の明記（補遺・要確認）"),
                ("source_section", refs[0]["section"]),
                ("source_kind", "補遺"),
                ("source_category", ex["category"]),
                ("raw_name", ex["name"]), ("name", ex["name"]), ("kind", ex.get("kind") or era_kind(ex["name"], ex["category"])),
                ("confidence", ex.get("confidence", "低")),
                ("source_layer", src_label), ("original_layer", refs[0]["section"]),
                ("source_layers", [src_label]), ("source_refs", refs),
                ("source_text", refs[0]["source_text"]), ("link", refs[0]["link"]),
                ("description", desc),
                ("_target", ex.get("area")), ("_gate", gate), ("_reason", ""),
                ("_note_extra", ex.get("note", "")),
            ]))

        # 配置
        for rec in records:
            for k, v in (("location_name", ""), ("area_id", ""), ("area_name", ""), ("place_type", ""),
                         ("x", None), ("y", None), ("rx", None), ("ry", None),
                         ("position_text", ""), ("unplaced_reason", "")):
                rec.setdefault(k, v)
        groups = {}
        unplaced = []
        for rec in records:
            gate = rec["_gate"]
            target = rec["_target"]
            if gate:
                pos = gate_pos.get(rec["name"])
                if not pos:
                    errs.append(f"{era_key} {rec['name']}: gate_positions が無い")
                    rec["_target"] = None
                else:
                    a = area_map[rec["_target"]]
                    rr = a["rect"]
                    rec["place_type"] = "area"; rec["area_id"] = a["id"]; rec["area_name"] = a["name"]; rec["location_name"] = a["name"]
                    rec["x"], rec["y"] = round(float(pos[0]), 1), round(float(pos[1]), 1)
                    rec["rx"] = round((rec["x"] - rr["x"]) / rr["w"], 4)
                    rec["ry"] = round((rec["y"] - rr["y"]) / rr["h"], 4)
                    rec["position_text"] = f"{a['name']}の城壁上（城門位置・模式）"
                    rec["status"] = "配置"
                    continue
            if target is None:
                rec["status"] = "未配置"; rec["place_type"] = ""
                rec["unplaced_reason"] = rec["_reason"] or "配置先を特定できないため未配置（要確認）"
                rec["position_text"] = "未配置（" + rec["unplaced_reason"] + "）"
                unplaced.append(rec)
                continue
            if target not in area_map:
                errs.append(f"{era_key} {rec['id']}: 区域ID {target} が無い")
                rec["status"] = "未配置"; rec["place_type"] = ""
                rec["unplaced_reason"] = "区域IDが不正（要確認）"
                rec["position_text"] = "未配置"
                unplaced.append(rec)
                continue
            rec["status"] = "配置"; rec["place_type"] = "area"
            rec["area_id"] = target; rec["area_name"] = area_map[target]["name"]; rec["location_name"] = rec["area_name"]
            groups.setdefault(target, []).append(rec)
        # 区域内配置: 抽出順に格子配置。外郭は方位帯を使う。
        for aid, grp in groups.items():
            a = area_map[aid]
            n = len(grp)
            cols = max(1, math.ceil(math.sqrt(n * 1.25)))
            rows = math.ceil(n / cols)
            for i, rec in enumerate(grp):
                box = area_subbox(aid, rec, a["rect"])
                col, row = i % cols, i // cols
                rx = 0.08 + (col + 0.5) * (0.84 / cols)
                ry = 0.08 + (row + 0.5) * (0.84 / rows)
                rec["rx"], rec["ry"] = round(rx, 4), round(ry, 4)
                rec["x"] = round(box["x"] + rx * box["w"], 1)
                rec["y"] = round(box["y"] + ry * box["h"], 1)
                rec["position_text"] = f"{a['name']}内・抽出順（模式）"
        # 根拠・注記・北魏同名対応
        for rec in records:
            txt = (rec.get("description", "") + " " + rec.get("name", ""))
            if rec["status"] == "配置":
                a = area_map[rec["area_id"]]
                rr = a["rect"]
                if rec.get("_gate"):
                    basis = f"『河南志』{rec['source_section']}（元代重編本系統・二次編纂）の記載（{'・'.join(r['ref'] for r in rec['source_refs'])}）を基に、{a['name']}の城壁上へ模式配置。位置・範囲は要確認。"
                else:
                    basis = f"『河南志』{rec['source_section']}（元代重編本系統・二次編纂）の記載（{'・'.join(r['ref'] for r in rec['source_refs'])}）を基に、{a['name']}内へ抽出順で模式配置。位置・範囲は要確認。"
                if not (rr["x"] - 0.02 <= rec["x"] <= rr["x"] + rr["w"] + 0.02 and rr["y"] - 0.02 <= rec["y"] <= rr["y"] + rr["h"] + 0.02):
                    # 外郭の方位帯は外郭矩形内なら可
                    if not (rec["area_id"] == "area-outer" and base_area_by_id["area-outer"]["rect"]["x"] <= rec["x"] <= base_area_by_id["area-outer"]["rect"]["x"] + base_area_by_id["area-outer"]["rect"]["w"] and base_area_by_id["area-outer"]["rect"]["y"] <= rec["y"] <= base_area_by_id["area-outer"]["rect"]["y"] + base_area_by_id["area-outer"]["rect"]["h"]):
                        errs.append(f"{era_key} {rec['id']}: 区域外 ({rec['x']},{rec['y']})")
            else:
                basis = "未配置: " + rec["unplaced_reason"]
            note = ecfg["notes"]["default"]
            if rec.get("_note_extra"):
                note += " " + rec["_note_extra"]
            if rec["source_kind"] == "補遺":
                note += " 抽出項目には無く、本文の明記から補遺した主要施設（要確認）。"
            rec["basis"] = basis
            rec["note"] = note
            rec["requires_review"] = True
            rec["excavated"] = False
            rec["unplaced_reason"] = rec.get("unplaced_reason", "") if rec["status"] == "未配置" else ""
            wp = wei_place_by_name.get(rec["name"])
            if wp:
                rec["wei_crosswalk"] = OrderedDict([
                    ("wei_place_id", wp["id"]), ("wei_name", wp["name"]), ("wei_kind", wp["kind"]),
                    ("relation", "同名（要確認）"),
                    ("note", "北魏レイヤー（『洛陽伽藍記』）に同名施設があります。時代・位置・沿革の同一性は要確認です。"),
                ])
            for k in ("_target", "_gate", "_reason", "_note_extra"):
                rec.pop(k, None)
        # 順序を元の抽出順に安定化（idの元順）
        records.sort(key=lambda r: (r["source_kind"] != "抽出", r["source_id"]))
        excluded.sort(key=lambda x: x["id"])
        by_status = Counter(r["status"] for r in records)
        by_conf = Counter(r["confidence"] for r in records)
        by_kind = Counter(r["kind"] for r in records)
        placed_conf = Counter(r["confidence"] for r in records if r["status"] == "配置")
        source_count = Counter(r["source_section"] for r in records)
        summary = OrderedDict([
            ("id", era_key), ("label", label),
            ("areas_total", len(areas)),
            ("facilities_total", len(records)),
            ("placed", by_status.get("配置", 0)), ("unplaced", by_status.get("未配置", 0)),
            ("by_status", {k: by_status.get(k, 0) for k in ("配置", "未配置")}),
            ("by_confidence", {k: by_conf.get(k, 0) for k in ("高", "中", "低")}),
            ("placed_by_confidence", {k: placed_conf.get(k, 0) for k in ("高", "中", "低")}),
            ("by_kind", dict(by_kind)),
            ("excluded_count", len(excluded)),
            ("extra_count", sum(1 for r in records if r["source_kind"] == "補遺")),
            ("wei_crosswalk_count", sum(1 for r in records if "wei_crosswalk" in r)),
            ("notes", ecfg["notes"]),
        ])
        eras[era_key] = OrderedDict([
            ("id", era_key), ("label", label), ("title", ecfg["title"]),
            ("areas", areas), ("facilities", records), ("unplaced", unplaced), ("excluded", excluded),
            ("notes", ecfg["notes"]), ("summary", summary),
        ])

    # ---------------- Issue #11: 晉レイヤーの佚文輯佚・出典追加 ----------------
    jspec = load(JIN_SPEC)
    jin = eras["jin"]
    cit_by_id = {c["id"]: c for c in jspec["citations"]}

    def yiwen_ref(cid):
        c = cit_by_id[cid]
        return OrderedDict([(k, c[k]) for k in ("id", "book", "chapter", "volume", "quote", "url", "base_text", "note")])

    # 既存施設への佚文出典・接続情報・異同注記の付与
    for c in jspec["citations"]:
        ref = yiwen_ref(c["id"])
        for t in c.get("targets", []):
            for f in jin["facilities"]:
                if f["name"] == t:
                    f.setdefault("yiwen_refs", [])
                    if all(x["id"] != ref["id"] for x in f["yiwen_refs"]):
                        f["yiwen_refs"].append(dict(ref))
    for target, text in jspec.get("connections", {}).items():
        for f in jin["facilities"]:
            if f["name"] == target:
                f["connection_note"] = (f.get("connection_note", "") + (" " if f.get("connection_note") else "") + text)
    for v in jspec.get("variant_notes", []):
        for f in jin["facilities"]:
            if f["name"] == v["canonical"]:
                f.setdefault("variant_notes", []).append(OrderedDict([("variant", v["variant"]), ("note", v["note"])]))

    def attach_wei_crosswalk(rec):
        wp = wei_place_by_name.get(rec["name"])
        if wp:
            rec["wei_crosswalk"] = OrderedDict([
                ("wei_place_id", wp["id"]), ("wei_name", wp["name"]), ("wei_kind", wp["kind"]),
                ("relation", "同名（要確認）"),
                ("note", "北魏レイヤー（『洛陽伽藍記』）に同名施設があります。時代・位置・沿革の同一性は要確認です。"),
            ])

    jin_areas = {a["id"]: a for a in jin["areas"]}
    new_records = []
    placed_new = {}
    for item in jspec["new_items"]:
        refs = []
        for lid in item.get("line_ids", []):
            rr = hz_ref(lid)
            if rr:
                refs.append(rr)
        yrefs = [yiwen_ref(cid) for cid in item.get("citation_ids", [])]
        status = item.get("status", "配置")
        rec = OrderedDict([
            ("id", f"hw-jin-{item['id']}"), ("source_id", item["id"]), ("source_work", "河南志"),
            ("era", "jin"), ("era_label", "晉"),
            ("era_tags", item.get("era_tags", ["晉"])), ("extraction_era_tags", []),
            ("era_basis", item.get("era_basis", "佚文（輯佚・要確認）")),
            ("source_section", item.get("source_section", "晉城闕古跡（佚文輯佚）")),
            ("source_kind", "輯佚"), ("source_category", item["category"]),
            ("raw_name", item["name"]), ("name", item["name"]), ("kind", item["kind"]),
            ("status", status), ("confidence", item.get("confidence", "低")), ("excavated", False),
            ("ward_id", ""), ("ward_name", ""), ("area_id", ""), ("area_name", ""), ("location_name", ""),
            ("rx", None), ("ry", None), ("x", None), ("y", None), ("position_text", ""),
            ("source_layer", src_label), ("original_layer", item.get("source_section", "晉城闕古跡（佚文輯佚）")),
            ("source_layers", [src_label]), ("source_refs", refs),
            ("source_text", refs[0]["source_text"] if refs else ""), ("link", refs[0]["link"] if refs else ""),
            ("description", yrefs[0]["quote"] if yrefs else ""),
            ("yiwen_refs", yrefs), ("basis", ""), ("note", item.get("note", "")),
            ("requires_review", True), ("unplaced_reason", ""), ("yiwen_only", not refs),
        ])
        attach_wei_crosswalk(rec)
        new_records.append(rec)
        if status == "配置":
            aid = item.get("area")
            if aid not in jin_areas:
                errs.append(f"jin {item['id']}: 区域ID {aid} が無い")
                rec["status"] = "未配置"; rec["unplaced_reason"] = "区域IDが不正（要確認）"
            else:
                rec["place_type"] = "area"; rec["area_id"] = aid
                rec["area_name"] = jin_areas[aid]["name"]; rec["location_name"] = rec["area_name"]
                placed_new.setdefault(aid, []).append(rec)
        else:
            rec["place_type"] = ""
            rec["unplaced_reason"] = "位置情報なし（要確認）"
    for aid, grp in placed_new.items():
        a = jin_areas[aid]
        n = len(grp)
        cols = max(1, math.ceil(math.sqrt(n * 1.25)))
        rows = math.ceil(n / cols)
        for i, rec in enumerate(grp):
            col, row = i % cols, i // cols
            rx = 0.08 + (col + 0.5) * (0.84 / cols)
            ry = 0.08 + (row + 0.5) * (0.84 / rows)
            rec["rx"], rec["ry"] = round(rx, 4), round(ry, 4)
            rec["x"] = round(a["rect"]["x"] + rx * a["rect"]["w"], 1)
            rec["y"] = round(a["rect"]["y"] + ry * a["rect"]["h"], 1)
            rec["position_text"] = f"{a['name']}内・佚文輯佚の模式配置（要確認）"
    for rec in new_records:
        if rec["status"] == "配置":
            a = jin_areas[rec["area_id"]]
            rec["basis"] = f"『{rec['source_section']}』の佚文（{'・'.join(r['id'] for r in rec.get('yiwen_refs', []))}）を基に、{a['name']}内へ模式配置。位置・範囲は要確認。"
        else:
            rec["basis"] = "未配置: " + rec.get("unplaced_reason", "位置情報なし（要確認）")
        if rec.get("yiwen_only"):
            rec["note"] = (rec["note"] + " " if rec["note"] else "") + "河南志に行IDを持たない佚文のみの項目（要確認）。"

    # 諸里45・諸坊10（位置情報なし・未配置一覧／検索用）
    def make_name_record(prefix, idx, name, category, kind, line_id, citation, group_note, var_note, source_section):
        refs = []
        rr = hz_ref(line_id)
        if rr:
            refs.append(rr)
        yref = yiwen_ref(citation)
        note = group_note + ((" " + var_note) if var_note else "")
        rec = OrderedDict([
            ("id", f"hw-jin-YW-{prefix}-{idx:02d}"), ("source_id", f"YW-{prefix}-{idx:02d}"), ("source_work", "河南志"),
            ("era", "jin"), ("era_label", "晉"),
            ("era_tags", ["晉"]), ("extraction_era_tags", []),
            ("era_basis", "『晉宮閣名』里坊名（輯佚・位置情報なし・要確認）"),
            ("source_section", source_section), ("source_kind", "輯佚"), ("source_category", category),
            ("raw_name", name), ("name", name), ("kind", kind),
            ("status", "未配置"), ("confidence", "低"), ("excavated", False),
            ("ward_id", ""), ("ward_name", ""), ("area_id", ""), ("area_name", ""), ("location_name", ""),
            ("rx", None), ("ry", None), ("x", None), ("y", None),
            ("position_text", "未配置（位置情報なし・要確認）"),
            ("source_layer", src_label), ("original_layer", source_section), ("source_layers", [src_label]),
            ("source_refs", refs),
            ("source_text", refs[0]["source_text"] if refs else ""), ("link", refs[0]["link"] if refs else ""),
            ("description", yref["quote"]),
            ("yiwen_refs", [yref]), ("basis", "未配置: 位置情報なし（『晉宮閣名』里坊名のみ・要確認）"),
            ("note", note), ("requires_review", True),
            ("unplaced_reason", "位置情報なし（『晉宮閣名』里坊名のみ・要確認）"),
            ("yiwen_only", not refs),
        ])
        attach_wei_crosswalk(rec)
        return rec

    li_cfg = jspec["name_lists"]["li"]
    for i, name in enumerate(li_cfg["names"], 1):
        lid = li_cfg.get("individual_lines", {}).get(name, li_cfg["line_id"])
        new_records.append(make_name_record("LI", i, name, "里", "里", lid, li_cfg["citation_id"],
                                            li_cfg["note"], li_cfg.get("variants", {}).get(name, ""),
                                            "晉城闕古跡（佚文輯佚・諸里）"))
    fang_cfg = jspec["name_lists"]["fang"]
    for i, (name, lid) in enumerate(fang_cfg["names"], 1):
        new_records.append(make_name_record("FANG", i, name, "坊", "坊", lid, fang_cfg["citation_id"],
                                            fang_cfg["note"], "", "晉城闕古跡（佚文輯佚・諸坊）"))

    for rec in new_records:
        for v in jspec.get("variant_notes", []):
            if rec["name"] == v["canonical"]:
                rec.setdefault("variant_notes", []).append(OrderedDict([("variant", v["variant"]), ("note", v["note"])]))
        suffix = "『河南志』（元代重編本系統・二次編纂）の引文・行対応表と佚文出典を併記（要確認）。"
        rec["note"] = (rec["note"] + " " if rec.get("note") else "") + suffix
    jin["facilities"] = jin["facilities"] + new_records
    jin["unplaced"] = [r for r in jin["facilities"] if r["status"] == "未配置"]
    # summary 再計算
    fs = jin["facilities"]
    by_status = Counter(r["status"] for r in fs)
    by_conf = Counter(r["confidence"] for r in fs)
    by_kind = Counter(r["kind"] for r in fs)
    placed_conf = Counter(r["confidence"] for r in fs if r["status"] == "配置")
    js = jin["summary"]
    js["facilities_total"] = len(fs)
    js["placed"] = by_status.get("配置", 0)
    js["unplaced"] = by_status.get("未配置", 0)
    js["by_status"] = {k: by_status.get(k, 0) for k in ("配置", "未配置")}
    js["by_confidence"] = {k: by_conf.get(k, 0) for k in ("高", "中", "低")}
    js["placed_by_confidence"] = {k: placed_conf.get(k, 0) for k in ("高", "中", "低")}
    js["by_kind"] = dict(by_kind)
    js["wei_crosswalk_count"] = sum(1 for r in fs if "wei_crosswalk" in r)
    js["yiwen_new_count"] = sum(1 for r in fs if r["source_kind"] == "輯佚")
    js["yiwen_existing_count"] = sum(1 for r in fs if r.get("yiwen_refs") and r["source_kind"] != "輯佚")
    js["yiwen_citation_count"] = len(jspec["citations"])
    js["yiwen_connection_count"] = sum(1 for r in fs if r.get("connection_note"))
    js["yiwen_variant_count"] = len(jspec.get("variant_notes", []))
    js["yiwen_unplaced_count"] = sum(1 for r in fs if r["source_kind"] == "輯佚" and r["status"] == "未配置")
    js["notes"] = jin["notes"]
    jin["yiwen_summary"] = OrderedDict([
        ("sources", list(jspec["sources"].keys())),
        ("citations_total", len(jspec["citations"])),
        ("new_items_total", js["yiwen_new_count"]),
        ("existing_cited_total", js["yiwen_existing_count"]),
        ("connections_total", js["yiwen_connection_count"]),
        ("variants_total", js["yiwen_variant_count"]),
        ("li_total", len(li_cfg["names"])), ("fang_total", len(fang_cfg["names"])),
        ("unplaced_new_total", js["yiwen_unplaced_count"]),
        ("unresolved_candidates", jspec.get("unresolved_candidates", [])),
        ("base_text_note", "佚文の底本はWikisource等の公開電子テキストを暫定とし、底本未確定。校注本・輯佚本の本文は直接転載せず、引書の公開テキストと河南志行対応表の引文を用いた。"),
    ])

    # 周の参考情報（独立レイヤーにしない）
    zhou = []
    z_cfg = spec["reference"]
    for it in extract["zhou"]:
        if it.get("category") not in FAC_CATS:
            continue
        if "周" not in (it.get("era_tags") or []) or "金" in (it.get("era_tags") or []):
            continue
        refs = []
        ok = True
        for lid in it.get("line_ids", []):
            rr = hz_ref(lid)
            if rr:
                refs.append(rr)
        if not refs:
            continue
        zhou.append(OrderedDict([
            ("id", it["id"]), ("section", it.get("section", "")), ("category", it["category"]), ("name", it["name"]),
            ("era_tags", it.get("era_tags", [])), ("era_basis", it.get("era_basis", "")),
            ("line_ids", it.get("line_ids", [])), ("description", it.get("description", "")),
            ("source_refs", refs), ("source_text", refs[0]["source_text"]), ("link", refs[0]["link"]),
            ("note", "周城古跡の参考情報（独立レイヤーにせず後漢レイヤー参考節に分離・位置は模式/要確認）。"),
        ]))
    # 金・元参考4件は Issue #9 の分離を維持
    gold_yuan = era_layers_existing.get("reference_gold_yuan", [])
    if len(gold_yuan) != 4:
        errs.append(f"金・元参考が4件でない: {len(gold_yuan)}")

    # 集計
    obj = OrderedDict()
    obj["_note"] = "Issue #10 後漢・魏・晉（漢魏洛陽故城）時代別レイヤー（『河南志』連携・元代重編本系統・二次編纂）。scripts/generate_era_hanwei.py による自動生成物（手編集禁止）。編集は data/era_hanwei_spec.json へ。北魏レイヤーと同じ座標系を共有し、既存の北魏・唐・隋・五代・北宋データは変更しない。"
    obj["schema_version"] = spec["schema_version"]
    obj["generated_at"] = spec["generated_at"]
    obj["generator"] = "scripts/generate_era_hanwei.py"
    obj["source"] = src
    obj["coordinate_system"] = OrderedDict([
        ("origin", spec["coordinate_system"]["origin"]), ("x", spec["coordinate_system"]["x"]), ("y", spec["coordinate_system"]["y"]),
        ("note", spec["coordinate_system"]["note"]),
        ("base_extent", base_areas["coordinate_system"]["view_extent"]),
    ])
    obj["base_axes"] = spec["base_axes"]
    obj["eras"] = eras
    obj["reference_zhou"] = zhou
    obj["reference_gold_yuan"] = gold_yuan
    obj["references_note"] = OrderedDict([
        ("zhou", z_cfg["zhou_note"]), ("gold_yuan", z_cfg["gold_yuan_note"]),
    ])
    obj["jin_yiwen"] = OrderedDict([
        ("sources", jspec["sources"]),
        ("summary", jin["yiwen_summary"]),
        ("note", "Issue #11: 晉レイヤーの佚文輯佚・出典追加。底本は公開電子テキストを暫定とし底本未確定。既存8レイヤーのうち晉以外は変更しない。"),
    ])
    obj["crosswalk_summary"] = OrderedDict([
        ("counts", {k: eras[k]["summary"]["wei_crosswalk_count"] for k in ("houhan", "wei", "jin")}),
        ("total", sum(eras[k]["summary"]["wei_crosswalk_count"] for k in ("houhan", "wei", "jin"))),
        ("note", "北魏レイヤー（『洛陽伽藍記』）の既存施設と同名の項目に校注（同名・要確認）を付与。位置・時代の同一性は断定しない。"),
    ])
    return obj, errs


def dump(o):
    return json.dumps(o, ensure_ascii=False, indent=2) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    obj, errs = build()
    if errs:
        print("ERROR: 後漢・魏・晉レイヤーの生成を中止しました（data/era_hanwei.json は変更していません）")
        for e in errs:
            print("  -", e)
        return 1
    if args.check:
        if not OUT.is_file() or json.loads(OUT.read_text(encoding="utf-8")) != obj:
            print("NG: data/era_hanwei.json が最新でない")
            return 1
        print("OK: data/era_hanwei.json は最新（後漢{}・魏{}・晉{}／周参考{}・金元参考{}）".format(
            obj["eras"]["houhan"]["summary"]["facilities_total"],
            obj["eras"]["wei"]["summary"]["facilities_total"],
            obj["eras"]["jin"]["summary"]["facilities_total"],
            len(obj["reference_zhou"]), len(obj["reference_gold_yuan"])))
        return 0
    OUT.write_text(dump(obj), encoding="utf-8", newline="\n")
    print("generated:", OUT.relative_to(ROOT), json.dumps({
        "eras": {k: v["summary"] for k, v in obj["eras"].items()},
        "zhou": len(obj["reference_zhou"]), "gold_yuan": len(obj["reference_gold_yuan"]),
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
