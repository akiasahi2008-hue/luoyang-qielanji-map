# -*- coding: utf-8 -*-
"""Issue #8: 『河南志』連携データを生成する（唐洛陽レイヤー充実）。

- 入力（すべて読み取り専用）:
    ../../河南志/解説/GIS対応表_唐レイヤー.json（唐坊120・唐施設226の対応表）
    ../../河南志/解説/抽出_08_唐城闕古跡.json（唐城闕古跡248件）
    ../../河南志/原文/行対応表.json、../../河南志/和訳/index.html（id="L####" アンカー）
    data/tang.json（坊108・区域6）、data/tang_facilities.json（既存541施設）
- 編集元スペック: data/tang_henanzhi_spec.json（区域リンク・除外・新規配置上書き等）
- 出力: data/tang_henanzhi.json
    * 既存唐坊104件（対応99・推定5）／既存唐施設（対応110・推定10）の河南志出典リンク
    * 区域リンク（宮城・皇城・東城・上陽宮・東都苑）
    * 河南志未収録106件から、施設名・位置が特定できるものを新規マーカー候補として追加
      （文脈句混入・重複・区域名等は除外し、河渠線状は未配置理由付き）
    * 河南志120坊と唐108条目・本文113坊の差（未収録16・唐のみ4・表記異動5）の校注データ
- 実行: python -X utf8 scripts/generate_tang_henanzhi.py / --check
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
from collections import Counter, OrderedDict, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HZ = ROOT.parent.parent / "河南志"
SPEC = ROOT / "data" / "tang_henanzhi_spec.json"
OUT = ROOT / "data" / "tang_henanzhi.json"


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def lid_num(lid: str) -> int:
    return int(str(lid).lstrip("L"))


def clamp(v, lo, hi):
    return max(lo, min(hi, v))


def hz_kind(name: str, category: str) -> str:
    if category == "宮殿":
        return "宮殿"
    if category == "門":
        return "門"
    if category == "寺観":
        if "寺" in name:
            return "寺"
        if "觀" in name or "观" in name:
            return "観"
        if any(k in name for k in ["廟", "祠", "壇"]):
            return "礼制"
        return "その他"
    if category == "池園":
        return "池園"
    if category == "橋渠":
        if name.endswith("橋"):
            return "橋"
        if name.endswith("潭"):
            return "池園"
        return "その他"
    if category == "邸宅官署":
        if "宅" in name:
            return "邸宅"
        return "官署"
    return "その他"


def build():
    spec = load(SPEC)
    errs = []
    gis = load(HZ / "解説" / "GIS対応表_唐レイヤー.json")
    ex08 = load(HZ / "解説" / "抽出_08_唐城闕古跡.json")
    hrows = load(HZ / "原文" / "行対応表.json")["rows"]
    hrowmap = {r["line_id"]: r for r in hrows}
    hanchors = set(re.findall(r'id="(L\d+)"', (HZ / "和訳" / "index.html").read_text(encoding="utf-8-sig")))
    tang = load(ROOT / "data" / "tang.json")
    tf = load(ROOT / "data" / "tang_facilities.json")
    src = spec["source"]
    link_base = src["link_base"]
    src_label = src["source_layer_label"]

    def hz_ref(lid: str):
        r = hrowmap.get(lid)
        if not r:
            errs.append(f"河南志 行ID {lid} が行対応表に無い")
            return None
        if lid not in hanchors:
            errs.append(f"河南志 和訳ページにアンカー id=\"{lid}\" が無い")
        if r.get("section") != "唐城闕古跡" and not (1 <= r.get("section_no", 99) <= 8):
            pass
        return OrderedDict([
            ("ref", lid), ("volume", r.get("section", "河南志")), ("work_label", "河南志"),
            ("section", r.get("section", "")), ("source_layer", src_label),
            ("source_text", r["text"]), ("link", f"{link_base}#{lid}"),
        ])

    # ---- 既存坊リンク ----
    fang_ids = {f["id"] for f in tang["fangs"]}
    fang_links = OrderedDict()
    fang_unrecorded = []
    fang_variants = []
    for m in gis["fang_matches"]:
        st = m.get("status")
        if st in ("対応", "推定同定（要確認）"):
            gid = m.get("gis_id", "")
            if gid not in fang_ids:
                errs.append(f"河南志 fang_match の gis_id が唐坊に無い: {gid}")
                continue
            rr = hz_ref(m["line_id"])
            if not rr:
                continue
            fang_links[gid] = OrderedDict([
                ("henanzhi_no", m.get("henanzhi_no")), ("henanzhi_name", m.get("henanzhi_name")),
                ("status", st), ("confidence", m.get("confidence", "")), ("note", m.get("note", "")),
                ("source_layer", src_label), ("source_refs", [rr]),
                ("source_text", rr["source_text"]), ("link", rr["link"]),
            ])
            if st == "推定同定（要確認）":
                fang_variants.append(OrderedDict([
                    ("henanzhi_no", m.get("henanzhi_no")), ("henanzhi_name", m.get("henanzhi_name")),
                    ("gis_id", gid), ("gis_name", m.get("gis_name", "")), ("line_id", m["line_id"]),
                    ("note", m.get("note", "")),
                ]))
        elif st == "未収録":
            rr = hz_ref(m["line_id"])
            if not rr:
                continue
            fang_unrecorded.append(OrderedDict([
                ("henanzhi_no", m.get("henanzhi_no")), ("henanzhi_name", m.get("henanzhi_name")),
                ("line_id", m["line_id"]), ("status", st), ("confidence", m.get("confidence", "")),
                ("note", m.get("note", "")), ("source_layer", src_label), ("source_refs", [rr]),
                ("link", rr["link"]),
            ]))

    # ---- 既存施設リンク ----
    fac_ids = {f["id"] for f in tf["facilities"]}
    facility_links_raw = defaultdict(list)
    for m in gis["facility_matches"]:
        st = m.get("status")
        if st in ("対応", "推定同定（要確認）") and m.get("gis_id"):
            gid = m["gis_id"]
            if gid not in fac_ids:
                errs.append(f"河南志 facility_match の gis_id が既存唐施設に無い: {gid}")
                continue
            refs = []
            for lid in m.get("line_ids", []):
                rr = hz_ref(lid)
                if rr:
                    refs.append(rr)
            if not refs:
                errs.append(f"河南志 facility_match {m.get('henanzhi_name')}: 有効な行IDが無い")
                continue
            facility_links_raw[gid].append(OrderedDict([
                ("henanzhi_name", m.get("henanzhi_name")), ("category", m.get("category")),
                ("line_ids", m.get("line_ids", [])), ("item_ids", m.get("item_ids", [])),
                ("status", st), ("confidence", m.get("confidence", "")),
                ("similarity", m.get("similarity")), ("note", m.get("note", "")),
                ("source_layer", src_label), ("source_refs", refs),
                ("source_text", refs[0]["source_text"]), ("link", refs[0]["link"]),
            ]))
    facility_links = OrderedDict((gid, facility_links_raw[gid]) for gid in facility_links_raw)

    # ---- 区域リンク ----
    area_links = OrderedDict()
    area_ids = {a["id"] for a in tang["areas"]}
    for aid, cfg in spec.get("area_links", {}).items():
        if aid not in area_ids:
            errs.append(f"河南志 area_links の区域IDが唐区域に無い: {aid}")
            continue
        refs = [r for r in (hz_ref(lid) for lid in cfg.get("line_ids", [])) if r]
        if not refs:
            errs.append(f"河南志 area_links {aid}: 有効な行IDが無い")
            continue
        area_links[aid] = OrderedDict([
            ("title", cfg.get("title", "")), ("source_layer", src_label),
            ("source_refs", refs), ("source_text", refs[0]["source_text"]), ("link", refs[0]["link"]),
            ("note", "『河南志』は宋敏求の都城志の元代重編本系統（二次編纂）。区域の位置・範囲は模式・要確認。"),
        ])

    # ---- 未収録106件から新規マーカー候補を作成 ----
    ex_items = {x["id"]: x for x in ex08["items"]}
    excluded_cfg = spec.get("excluded_unrecorded", {})
    overrides = spec.get("outer_placement_overrides", {})
    unplaced_reasons = spec.get("unplaced_new_reasons", {})
    high_new = spec.get("new_high_confidence", {})
    area_by_id = {a["id"]: a for a in tang["areas"]}

    def area_for_hz(line: int):
        if 1479 <= line <= 1611:
            return "tang-area-palace", "宮城（紫微城）"
        if 1613 <= line <= 1647:
            return "tang-area-joyu", "上陽宮"
        if 1648 <= line <= 1698:
            return "tang-area-imperial", "皇城（太微城）"
        if 1699 <= line <= 1721:
            return "tang-area-dongcheng", "東城"
        if 1722 <= line <= 1753:
            return "tang-area-dongduyuan", "東都苑（神都苑）"
        return None, None

    new_records = []
    excluded = []
    used_ids = set()
    idx = 0
    for m in gis["facility_matches"]:
        if m.get("status") != "未収録":
            continue
        idx += 1
        name = m.get("henanzhi_name", "")
        category = m.get("category", "")
        line_ids = m.get("line_ids", [])
        if not line_ids:
            errs.append(f"河南志 未収録 {name}: line_ids が空")
            continue
        if name in excluded_cfg:
            excluded.append(OrderedDict([
                ("name", name), ("category", category), ("line_ids", line_ids),
                ("reason", excluded_cfg[name]),
            ]))
            continue
        refs = []
        for lid in line_ids:
            rr = hz_ref(lid)
            if rr:
                refs.append(rr)
        if not refs:
            errs.append(f"河南志 未収録 {name}: 有効な source_ref が無い")
            continue
        line = lid_num(line_ids[0])
        item_id = (m.get("item_ids") or [f"HZ-{idx:03d}"])[0]
        item = ex_items.get(item_id, {})
        kind = hz_kind(name, category)
        confidence = "高" if name in high_new else "低"
        area_id, area_name = area_for_hz(line)
        reason = ""
        override = None
        if name in unplaced_reasons:
            reason = unplaced_reasons[name]
            area_id, area_name = "", "洛漕諸渠"
        elif name in overrides:
            area_id, area_name = "tang-area-outer", "外郭（唐洛陽・模式）"
            override = overrides[name]
        elif not area_id:
            reason = "河南志唐城闕古跡の区域範囲外のため未配置（要確認）"
            area_name = ""
        base_id = f"tang-hz-{item_id}"
        fid = base_id
        n = 2
        while fid in used_ids:
            fid = f"{base_id}-{n}"
            n += 1
        used_ids.add(fid)
        rec = OrderedDict([
            ("id", fid), ("source_id", item_id), ("source_work", "河南志"),
            ("source_category", category), ("raw_name", name), ("name", name), ("kind", kind),
            ("status", "未配置" if reason else "配置"),
            ("place_type", "" if reason else "area"),
            ("confidence", confidence), ("excavated", name in high_new),
            ("ward_id", ""), ("ward_name", ""), ("area_id", area_id), ("area_name", area_name),
            ("location_name", area_name), ("rx", None), ("ry", None), ("x", None), ("y", None),
            ("position_text", ""), ("clue", ""),
            ("source_layer", src_label), ("original_layer", "河南志・唐城闕古跡"),
            ("source_layers", [src_label]), ("source_refs", refs),
            ("source_text", refs[0]["source_text"]), ("link", refs[0]["link"]),
            ("description", item.get("description", "")), ("basis", ""), ("note", ""),
            ("requires_review", True), ("unplaced_reason", reason),
            ("_line", line), ("_override", override), ("_henanzhi_note", item.get("note", "")),
        ])
        new_records.append(rec)

    # 配置対象を区域ごとに模式グリッド配置
    groups = defaultdict(list)
    for rec in new_records:
        if rec["status"] == "配置":
            groups[rec["area_id"]].append(rec)
    for aid, group in groups.items():
        a = area_by_id.get(aid)
        if not a:
            errs.append(f"河南志新規施設の配置先区域が無い: {aid}")
            continue
        r = a["rect"]
        free = []
        for rec in group:
            ov = rec["_override"]
            if ov:
                rec["x"], rec["y"] = round(float(ov["x"]), 1), round(float(ov["y"]), 1)
                rec["rx"] = round((rec["x"] - r["x"]) / r["w"], 4)
                rec["ry"] = round((rec["y"] - r["y"]) / r["h"], 4)
                rec["position_text"] = f"{a['name']}内・{rec['name']}（模式・要確認）"
                if not (r["x"] - 0.01 <= rec["x"] <= r["x"] + r["w"] + 0.01 and r["y"] - 0.01 <= rec["y"] <= r["y"] + r["h"] + 0.01):
                    errs.append(f"{rec['id']}({rec['name']}): 区域外座標 ({rec['x']},{rec['y']})")
            else:
                free.append(rec)
        n = len(free)
        if n:
            cols = max(1, math.ceil(math.sqrt(n * 1.3)))
            rows = math.ceil(n / cols)
            for i, rec in enumerate(free):
                col, row = i % cols, i // cols
                rx = 0.08 + (col + 0.5) * (0.84 / cols)
                ry = 0.08 + (row + 0.5) * (0.84 / rows)
                rec["rx"], rec["ry"] = round(rx, 4), round(ry, 4)
                rec["x"] = round(r["x"] + rx * r["w"], 1)
                rec["y"] = round(r["y"] + ry * r["h"], 1)
                rec["position_text"] = f"{a['name']}内・抽出順（模式）"
                if not (r["x"] - 0.01 <= rec["x"] <= r["x"] + r["w"] + 0.01 and r["y"] - 0.01 <= rec["y"] <= r["y"] + r["h"] + 0.01):
                    errs.append(f"{rec['id']}({rec['name']}): 区域外座標 ({rec['x']},{rec['y']})")

    # 根拠・注記を確定
    new_facilities = []
    for rec in new_records:
        name = rec["name"]
        if rec["status"] == "配置":
            basis = (
                f"『河南志』唐城闕古跡（元代重編本系統・二次編纂）の記載（{'・'.join(x['ref'] for x in rec['source_refs'])}）を基に、"
                f"{rec['area_name']}内に{'個別模式配置' if rec['_override'] else '抽出順で模式配置'}。位置・範囲は要確認。"
            )
            note = high_new.get(name) or "『河南志』は宋敏求の都城志の元代重編本系統（二次編纂）。清・徐松『唐兩京城坊考』とは別系統の出典。位置・範囲・同定は模式・要確認。"
            rec["position_text"] = rec["position_text"]
        else:
            basis = f"未配置: {rec['unplaced_reason']}"
            rec["position_text"] = f"未配置（{rec['unplaced_reason']}）"
            note = "『河南志』は宋敏求の都城志の元代重編本系統（二次編纂）。河渠等のため点マーカー対象外（要確認）。"
        rec["basis"] = basis
        rec["note"] = note
        rec.pop("_line", None)
        rec.pop("_override", None)
        rec.pop("_henanzhi_note", None)
        new_facilities.append(rec)

    new_unplaced = []
    for rec in new_facilities:
        if rec["status"] == "未配置":
            new_unplaced.append(OrderedDict([
                ("id", rec["id"]), ("source_id", rec["source_id"]), ("name", rec["name"]),
                ("kind", rec["kind"]), ("reason", rec["unplaced_reason"]),
                ("location_name", rec["location_name"]), ("source_refs", rec["source_refs"]),
            ]))

    # 坊の校注整理
    tang_only = []
    fang_by_name = {f["name"]: f for f in tang["fangs"]}
    for name in gis.get("tang_only_in_gis", []):
        f = fang_by_name.get(name)
        tang_only.append(OrderedDict([
            ("name", name), ("fang_id", f["id"] if f else ""),
            ("status", f["status"] if f else ""),
            ("note", "唐レイヤー108条目にあるが『河南志』120坊に対応なし（唐のみ・要確認）。"),
        ]))

    new_by_kind = Counter(x["kind"] for x in new_facilities)
    new_by_conf = Counter(x["confidence"] for x in new_facilities)
    new_placed = sum(1 for x in new_facilities if x["status"] == "配置")

    obj = OrderedDict()
    obj["_note"] = "Issue #8 河南志連携（『河南志』は宋敏求の都城志の元代重編本系統・二次編纂）。scripts/generate_tang_henanzhi.py による自動生成物（手編集禁止）。編集は data/tang_henanzhi_spec.json へ。既存の唐兩京城坊考データは変更しない。"
    obj["schema_version"] = spec["schema_version"]
    obj["generated_at"] = spec["generated_at"]
    obj["generator"] = "scripts/generate_tang_henanzhi.py"
    obj["source"] = src
    obj["summary"] = OrderedDict([
        ("henanzhi_fang_total", gis["fang_summary"]["total"]),
        ("fang_exact", gis["fang_summary"]["対応"]),
        ("fang_estimated", gis["fang_summary"]["推定同定（要確認）"]),
        ("fang_unrecorded", gis["fang_summary"]["未収録"]),
        ("tang_only_fangs", len(tang_only)),
        ("tang_fang_total", 108),
        ("henanzhi_facility_total", gis["facility_summary"]["total"]),
        ("facility_exact", gis["facility_summary"]["対応"]),
        ("facility_estimated", gis["facility_summary"]["推定同定（要確認）"]),
        ("facility_unrecorded", gis["facility_summary"]["未収録"]),
        ("fang_links", len(fang_links)),
        ("facility_link_gis_ids", len(facility_links)),
        ("facility_link_records", sum(len(v) for v in facility_links.values())),
        ("area_links", len(area_links)),
        ("new_facilities_total", len(new_facilities)),
        ("new_facilities_placed", new_placed),
        ("new_facilities_unplaced", len(new_unplaced)),
        ("excluded_unrecorded", len(excluded)),
        ("new_by_kind", {k: new_by_kind.get(k, 0) for k in ["寺", "観", "宮殿", "官署", "邸宅", "池園", "門", "礼制", "橋", "その他"]}),
        ("new_by_confidence", {k: new_by_conf.get(k, 0) for k in ["高", "中", "低"]}),
        ("new_areas_added", 2),
    ])
    obj["fang_links"] = fang_links
    obj["facility_links"] = facility_links
    obj["area_links"] = area_links
    obj["fang_crosswalk"] = OrderedDict([
        ("henanzhi_total", gis["fang_summary"]["total"]),
        ("henanzhi_exact", gis["fang_summary"]["対応"]),
        ("henanzhi_estimated", gis["fang_summary"]["推定同定（要確認）"]),
        ("henanzhi_unrecorded", gis["fang_summary"]["未収録"]),
        ("tang_total", 108),
        ("tang_text_total", 113),
        ("tang_only", tang_only),
        ("variants", fang_variants),
        ("unrecorded", fang_unrecorded),
        ("existing_support", gis.get("existing_support", {})),
        ("note", "『河南志』120坊＝対応99・推定5・未収録16。唐108条目＝対応99・推定5・唐のみ4。本文113坊との差は校注として保持し、坊格子は変更しない（要確認）。"),
    ])
    obj["new_facilities"] = new_facilities
    obj["new_unplaced"] = new_unplaced
    obj["excluded_unrecorded"] = excluded
    return obj, errs


def dump(o):
    return json.dumps(o, ensure_ascii=False, indent=2) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    obj, errs = build()
    if errs:
        print("ERROR: 河南志連携データの生成を中止しました（data/tang_henanzhi.json は変更していません）")
        for e in errs:
            print("  -", e)
        return 1
    if args.check:
        if not OUT.is_file() or json.loads(OUT.read_text(encoding="utf-8")) != obj:
            print("NG: data/tang_henanzhi.json が最新でない")
            return 1
        s = obj["summary"]
        print(f"OK: data/tang_henanzhi.json は最新（坊リンク{s['fang_links']}・施設リンク{s['facility_link_records']}・新規{s['new_facilities_total']}〈配置{s['new_facilities_placed']}/未配置{s['new_facilities_unplaced']}〉・除外{s['excluded_unrecorded']}）")
        return 0
    OUT.write_text(dump(obj), encoding="utf-8", newline="\n")
    print("generated:", OUT.relative_to(ROOT), json.dumps(obj["summary"], ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
