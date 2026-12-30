# -*- coding: utf-8 -*-
"""Issue #7: 唐洛陽レイヤーの施設マーカー（寺観・邸宅官署）を生成する。

- 入力（すべて読み取り専用）:
    ../../唐兩京城坊考/解説/抽出_卷五.json（巻五抽出：寺観50・邸宅官署491）
    ../../唐兩京城坊考/原文/行対応表.json
    ../../唐兩京城坊考/和訳/index.html（アンカー id="L####" の実在確認）
    data/tang.json（既存の坊108条目・市3・区域4・線状2は変更しない）
- 編集元スペック: data/tang_facilities_spec.json（分類・上書き・高確度・未配置注記）
- 出力: data/tang_facilities.json
- 方針:
    * 541件すべてを施設レコードとして保持（根拠を失わない）。名前は材料の raw_name を保持し、
      表示用 name は語頭の「曰」「又北」等だけを整理（原文・材料の文字は書き換えない）。
    * 坊の記載範囲（行番号）に属する施設は坊内の相対位置（原文の「隅」「門内」等があれば反映、
      それ以外は抽出順グリッド）に模式配置。宮城・皇城・東城は区域内に模式配置。
    * 上陽宮・神都苑・外郭門（既存gatesと重複）・河渠断片等は未配置として理由を明示。
    * 確度: 発掘確認済みの指定3件（應天門・福先寺・白居易宅）を高、坊内の相対表現が読める
      ものを中、それ以外の模式配置を低。未配置は低。
- 実行: python -X utf8 scripts/generate_tang_facilities.py / --check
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
SIB = ROOT.parent.parent / "唐兩京城坊考"
SPEC = ROOT / "data" / "tang_facilities_spec.json"
OUT = ROOT / "data" / "tang_facilities.json"

FAC_SUFFIX = "寺|觀|观|宅|門|殿|堂|樓|閣|臺|台|亭|院|省|衛|府|局|監|署|庫|倉|橋|池|園|苑|廟|祠|壇|宮|驛|場"
FAC_RE = re.compile(r"[\u4e00-\u9fff]{1,14}(?:" + FAC_SUFFIX + r")$")
OFFICIAL_SUFFIX = ("省", "衛", "府", "局", "監", "署", "庫", "倉", "驛")
EXTRA_OFFICIAL = {"御史臺"}

CUE_ORDER = [
    ("西南隅", 0.22, 0.78, "西南隅"),
    ("東北隅", 0.78, 0.22, "東北隅"),
    ("西北隅", 0.22, 0.22, "西北隅"),
    ("東南隅", 0.78, 0.78, "東南隅"),
    ("南門之東", 0.68, 0.82, "南門の東"),
    ("南門之西", 0.32, 0.82, "南門の西"),
    ("北門之東", 0.68, 0.18, "北門の東"),
    ("北門之西", 0.32, 0.18, "北門の西"),
    ("東門內", 0.82, 0.5, "東門内"),
    ("東門内", 0.82, 0.5, "東門内"),
    ("西門內", 0.18, 0.5, "西門内"),
    ("西門内", 0.18, 0.5, "西門内"),
    ("南門內", 0.5, 0.82, "南門内"),
    ("南門内", 0.5, 0.82, "南門内"),
    ("北門內", 0.5, 0.18, "北門内"),
    ("北門内", 0.5, 0.18, "北門内"),
    ("坊北", 0.5, 0.14, "坊北"),
    ("坊南", 0.5, 0.86, "坊南"),
    ("坊東", 0.86, 0.5, "坊東"),
    ("坊西", 0.14, 0.5, "坊西"),
    ("半坊", 0.42, 0.5, "半坊"),
    ("北街之西", 0.36, 0.3, "北街の西"),
    ("北街", 0.5, 0.3, "北街"),
    ("南街", 0.5, 0.7, "南街"),
    ("東街", 0.7, 0.5, "東街"),
    ("西街", 0.3, 0.5, "西街"),
]


def lid_num(lid: str) -> int:
    return int(str(lid).lstrip("L"))


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def is_generic_gate(s: str) -> bool:
    if re.fullmatch(r"(?:東|西|南|北|正|中)?面?(?:有)?[一二三四五六七八九十]+門", s):
        return True
    if re.fullmatch(r"(?:城|殿|垣|宮)[一二三四五六七八九十]+門", s):
        return True
    return False


def clean_name(raw: str) -> str:
    s = raw.strip().strip("。、，,；; ")
    for delim in ["則達", "曰", "為", "有", "則"]:
        if delim in s:
            tail = s.rsplit(delim, 1)[-1].strip("。、，,；; ")
            if tail and 2 <= len(tail) <= 14 and FAC_RE.fullmatch(tail):
                s = tail
    s = re.sub(
        r"^(?:又北|又南|又東|又西|次北|次南|次東|次西|從東第一|從西第一|從南第一|從北第一|"
        r"從東第二|從西第二|從南第二|從北第二|最東者|最東|最南|最西|最北|正南|正門|前|門內)",
        "", s,
    )
    s = re.sub(r"^(?:東|西|南|北)面[一二三四五六七八九十]+門", "", s)
    s = re.sub(r"^(?:又|次|從|最|正|前|其|有|曰|則|達|至|出|入|經|過|注)+", "", s)
    s = s.strip("。、，,；; ")
    return s or raw


def kind_of(name: str, category: str, official: set[str], extra_official: set[str]) -> str:
    if category == "寺観":
        if name in official:
            return "官署"
        if "寺" in name:
            return "寺"
        if "觀" in name or "观" in name:
            return "観"
        if any(k in name for k in ["廟", "祠", "壇"]):
            return "礼制"
        return "その他"
    if "宅" in name:
        return "邸宅"
    if any(k in name for k in ["廟", "祠", "壇"]):
        return "礼制"
    if "橋" in name:
        return "橋"
    if name in extra_official or name in ("客省院", "翰林院", "命婦院", "修書院") or any(name.endswith(s) for s in OFFICIAL_SUFFIX):
        return "官署"
    if any(name.endswith(s) for s in ["殿", "堂", "樓", "閣", "臺", "台", "亭", "宮", "觀"]):
        return "宮殿"
    if name.endswith("院"):
        if any(k in name for k in ["山亭", "竹", "園", "池"]):
            return "池園"
        return "宮殿"
    if any(name.endswith(s) for s in ["池", "園", "苑"]):
        return "池園"
    if "門" in name:
        return "門"
    if "寺" in name:
        return "寺"
    if "觀" in name or "观" in name:
        return "観"
    return "その他"


def sentence_for(raw_name: str, name: str, desc: str) -> str:
    for part in re.split("。", desc):
        p = part.strip()
        if p and (raw_name in p or (name and name in p)):
            return p
    return desc


def clue_for(sentence: str) -> tuple[float, float, str] | None:
    for phrase, rx, ry, label in CUE_ORDER:
        if phrase in sentence:
            return rx, ry, label
    return None


def clamp(v, lo, hi):
    return max(lo, min(hi, v))


def build():
    spec = load(SPEC)
    errs = []
    mat = load(SIB / "解説" / "抽出_卷五.json")
    tang = load(ROOT / "data" / "tang.json")
    rows = load(SIB / "原文" / "行対応表.json")["rows"]
    rowmap = {r["line_id"]: r for r in rows}
    anchors = set(re.findall(r'id="(L\d+)"', (SIB / "和訳" / "index.html").read_text(encoding="utf-8-sig")))
    link_base = spec["source"]["link_base"]
    src_label = spec["source"]["source_layer_label"]
    cats = spec["source_categories"]
    official = set(spec.get("official_temples", []))
    extra_official = set(spec.get("additional_official_names", [])) | EXTRA_OFFICIAL
    name_overrides = spec.get("name_overrides", {})
    unplaced_notes = spec.get("unplaced_notes", {})
    high_conf = spec.get("high_confidence", {})
    outer_gate_names = set(spec.get("outer_gate_names", []))
    kind_defs = spec["kinds"]
    kind_order = [k["id"] for k in kind_defs]
    kind_ids = set(kind_order)

    items = [x for x in mat["items"] if x.get("category") in cats]
    if len(items) != 541:
        errs.append(f"抽出対象件数が541でない: {len(items)}")
    for cat in cats:
        n = sum(1 for x in items if x.get("category") == cat)
        if cat == "寺観" and n != 50:
            errs.append(f"寺観件数が50でない: {n}")
        if cat == "邸宅官署" and n != 491:
            errs.append(f"邸宅官署件数が491でない: {n}")

    fangs = sorted(
        [(lid_num(f["source_refs"][0]["ref"]), f) for f in tang["fangs"] if f.get("source_refs") and f.get("rect")],
        key=lambda t: t[0],
    )
    if len(fangs) != 107:
        errs.append(f"tang.json の配置済み坊が107でない: {len(fangs)}")

    def ward_for(line: int):
        cur = None
        for n, f in fangs:
            if n <= line:
                cur = f
            else:
                break
        return cur if cur and line <= 3653 else None

    def area_for(line: int):
        if 2606 <= line <= 2746:
            return "tang-area-palace", "宮城（紫微城）"
        if 2747 <= line <= 2835:
            return "tang-area-imperial", "皇城（太微城）"
        if 2836 <= line <= 2860:
            return "tang-area-dongcheng", "東城"
        if 2861 <= line <= 2910:
            return "tang-area-joyu", "上陽宮"
        if 2911 <= line <= 2958:
            return "tang-area-dongduyuan", "東都苑（神都苑）"
        return None, None

    def ref_record(lid: str):
        r = rowmap.get(lid)
        if not r:
            errs.append(f"行ID {lid} が行対応表に無い")
            return None
        if r.get("volume") != "卷五":
            errs.append(f"{lid} が卷五でない（{r.get('volume')}）")
        if lid not in anchors:
            errs.append(f"和訳ページにアンカー id=\"{lid}\" が無い")
        return OrderedDict([
            ("ref", lid), ("volume", r["volume"]), ("source_layer", r.get("source_layer", "")),
            ("source_text", r["text"]), ("link", f"{link_base}#{lid}"),
        ])

    records = []
    seen = {}
    for x in items:
        sid = x["id"]
        raw = x["name"]
        desc = x.get("description", "") or ""
        refs = x.get("refs") or []
        if not refs:
            errs.append(f"{sid}: refs が空")
            continue
        line = lid_num(refs[0])
        refs_out = []
        for lid in refs:
            rr = ref_record(lid)
            if rr:
                refs_out.append(rr)
        if not refs_out:
            errs.append(f"{sid}: 有効な source_ref が無い")
            continue

        if sid in name_overrides:
            ov = name_overrides[sid]
            name = raw if ov is None else ov
        else:
            name = clean_name(raw)
        if not name or not name.strip():
            errs.append(f"{sid}: 施設名が空")
            name = raw
        kind = kind_of(name, x["category"], official, extra_official)
        if kind not in kind_ids:
            errs.append(f"{sid}: 種別 {kind} が kinds に無い")

        ward = ward_for(line)
        area_id, area_name = area_for(line)
        location_name = ward["name"] if ward else (area_name or "")
        reason = ""

        if sid in unplaced_notes:
            reason = unplaced_notes[sid]
        elif kind == "その他":
            reason = "河渠・記述断片のため施設マーカー対象外（要確認）"
        elif is_generic_gate(raw) or is_generic_gate(name):
            reason = "抽出断片（門数・方位のみの記述・要確認）"
        elif 2959 <= line <= 2989:
            if name in outer_gate_names or any(nm in raw for nm in outer_gate_names):
                reason = "既存の唐洛陽外郭門（tang.jsonのgates）と重複するため独立マーカーなし（要確認）"
            else:
                reason = "外郭の門・橋・記事の抽出断片のため未配置（要確認）"
            location_name = "外郭門・城外"
        elif line >= 3654:
            reason = "河渠・苑外記事の抽出断片のため施設マーカー対象外（要確認）"
            location_name = "外郭外・河渠"
        elif kind == "その他":
            reason = "城外・記述断片のため施設マーカー対象外（要確認）"

        place_type = None
        if not reason:
            if ward:
                place_type = "ward"
            elif area_id:
                place_type = "area"
            else:
                reason = "既存区域外のため未配置（要確認）"

        # 同一区域・坊内の同名重複は最初の1件だけ配置
        if place_type:
            loc_key = ("ward:" + ward["id"]) if place_type == "ward" else ("area:" + area_id)
            key = (loc_key, name)
            if key in seen:
                reason = f"同一区域内の重複記載（{seen[key]} と同一名）のため独立マーカーなし（要確認）"
                place_type = None
            else:
                seen[key] = sid

        sentence = sentence_for(raw, name, desc)
        clue = clue_for(sentence)
        confidence = "低"
        if sid in high_conf:
            confidence = "高"
        elif place_type == "ward" and clue:
            confidence = "中"

        rec = OrderedDict([
            ("id", f"tang-fac-{sid}"), ("source_id", sid), ("source_category", x["category"]),
            ("raw_name", raw), ("name", name), ("kind", kind),
            ("status", "配置" if place_type else "未配置"), ("place_type", place_type or ""),
            ("confidence", confidence), ("excavated", sid in high_conf),
            ("ward_id", ward["id"] if ward else ""), ("ward_name", ward["name"] if ward else ""),
            ("area_id", area_id or ""), ("area_name", area_name or ""),
            ("location_name", location_name),
            ("rx", None), ("ry", None), ("x", None), ("y", None),
            ("position_text", ""), ("clue", clue[2] if clue else ""),
            ("source_layer", src_label),
            ("original_layer", refs_out[0]["source_layer"]),
            ("source_layers", sorted({r["source_layer"] for r in refs_out})),
            ("source_refs", refs_out), ("source_text", refs_out[0]["source_text"]),
            ("link", refs_out[0]["link"]),
            ("description", desc),
            ("basis", ""), ("note", ""), ("requires_review", True),
            ("unplaced_reason", reason),
            ("_line", line), ("_sentence", sentence),
        ])
        records.append(rec)

    # 配置対象をグループ化
    groups = {}
    for rec in records:
        if rec["place_type"] == "ward":
            groups.setdefault("ward:" + rec["ward_id"], []).append(rec)
        elif rec["place_type"] == "area":
            groups.setdefault("area:" + rec["area_id"], []).append(rec)
    ward_by_id = {f["id"]: f for f in tang["fangs"]}
    area_by_id = {a["id"]: a for a in tang["areas"]}

    for gkey, group in groups.items():
        if gkey.startswith("ward:"):
            f = ward_by_id[gkey.split(":", 1)[1]]
            r = f["rect"]
            fixed = []
            clue_counts = {}
            free = []
            for rec in group:
                sid = rec["source_id"]
                hp = high_conf.get(sid, {}).get("placement") if sid in high_conf else None
                if hp and "rx" in hp:
                    rx, ry = float(hp["rx"]), float(hp["ry"])
                    rec["rx"], rec["ry"] = round(rx, 4), round(ry, 4)
                    rec["position_text"] = f"{f['name']}内・{rec['clue'] or '抽出順'}（模式）"
                    fixed.append(rec)
                elif rec["clue"]:
                    base = clue_for(rec["_sentence"])
                    clue_counts[base[2]] = clue_counts.get(base[2], 0) + 1
                    k = clue_counts[base[2]] - 1
                    dx = ((k % 3) - 1) * 0.12
                    dy = (((k // 3) % 3) - 1) * 0.12
                    rx = clamp(base[0] + dx, 0.13, 0.87)
                    ry = clamp(base[1] + dy, 0.13, 0.87)
                    rec["rx"], rec["ry"] = round(rx, 4), round(ry, 4)
                    rec["position_text"] = f"{f['name']}内・{base[2]}（模式）"
                    fixed.append(rec)
                else:
                    free.append(rec)
            n = len(free)
            if n:
                cols = max(1, math.ceil(math.sqrt(n)))
                rows = math.ceil(n / cols)
                for i, rec in enumerate(free):
                    col, row = i % cols, i // cols
                    rx = 0.14 + (col + 0.5) * (0.72 / cols)
                    ry = 0.14 + (row + 0.5) * (0.72 / rows)
                    rec["rx"], rec["ry"] = round(rx, 4), round(ry, 4)
                    rec["position_text"] = f"{f['name']}内・抽出順（模式）"
                    fixed.append(rec)
            for rec in fixed:
                rec["x"] = round(r["x"] + rec["rx"] * r["w"], 1)
                rec["y"] = round(r["y"] + rec["ry"] * r["h"], 1)
                if not (r["x"] - 0.01 <= rec["x"] <= r["x"] + r["w"] + 0.01 and r["y"] - 0.01 <= rec["y"] <= r["y"] + r["h"] + 0.01):
                    errs.append(f"{rec['source_id']}({rec['name']}): 坊内座標が坊 rect 外")
        else:
            a = area_by_id[gkey.split(":", 1)[1]]
            r = a["rect"]
            free = []
            for rec in group:
                sid = rec["source_id"]
                hp = high_conf.get(sid, {}).get("placement") if sid in high_conf else None
                if hp and "x" in hp and "y" in hp:
                    rec["x"], rec["y"] = round(float(hp["x"]), 1), round(float(hp["y"]), 1)
                    rec["rx"] = round((rec["x"] - r["x"]) / r["w"], 4)
                    rec["ry"] = round((rec["y"] - r["y"]) / r["h"], 4)
                    rec["position_text"] = f"{a['name']}南壁中央（模式）" if rec["name"] == "應天門" else f"{a['name']}内（模式）"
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
            for rec in group:
                if rec["x"] is None:
                    errs.append(f"{rec['source_id']}({rec['name']}): 区域配置の座標が未設定")
                elif not (r["x"] - 0.01 <= rec["x"] <= r["x"] + r["w"] + 0.01 and r["y"] - 0.01 <= rec["y"] <= r["y"] + r["h"] + 0.01):
                    errs.append(f"{rec['source_id']}({rec['name']}): 区域内座標が区域 rect 外")

    facilities = []
    for rec in records:
        sid = rec["source_id"]
        if rec["status"] == "配置":
            if rec["place_type"] == "ward":
                basis = (
                    f"『唐兩京城坊考』巻五の記載（{'・'.join(r['ref'] for r in rec['source_refs'])}）を基に、"
                    f"{rec['ward_name']}内の相対位置（{rec['clue'] or '抽出順'}）に模式配置。位置・範囲は要確認。"
                )
            else:
                basis = (
                    f"『唐兩京城坊考』巻五の記載（{'・'.join(r['ref'] for r in rec['source_refs'])}）を基に、"
                    f"{rec['area_name']}内に抽出順で模式配置。位置・範囲は要確認。"
                )
                if rec["area_id"] in ("tang-area-joyu", "tang-area-dongduyuan"):
                    basis += " 区域は Issue #8 で『河南志』唐城闕古跡の上陽宮・東都苑記事（元代重編本系統・二次編纂）を補助根拠に追加（要確認）。"
        else:
            basis = f"未配置: {rec['unplaced_reason']}"
            rec["position_text"] = f"未配置（{rec['unplaced_reason']}）"
        if sid in high_conf:
            note = high_conf[sid].get("note", "")
        elif rec["status"] == "配置":
            note = "清・徐松の考証による抽出・模式配置。推定配置・同定は要確認。"
        else:
            note = "清・徐松の考証による抽出。配置できないため未配置一覧に記載（要確認）。"
        rec["basis"] = basis
        rec["note"] = note
        rec.pop("_line", None)
        rec.pop("_sentence", None)
        facilities.append(rec)

    # 未配置・高確度一覧
    unplaced = []
    for rec in facilities:
        if rec["status"] == "未配置":
            unplaced.append(OrderedDict([
                ("id", rec["id"]), ("source_id", rec["source_id"]), ("name", rec["name"]),
                ("kind", rec["kind"]), ("reason", rec["unplaced_reason"]),
                ("location_name", rec["location_name"]), ("source_refs", rec["source_refs"]),
            ]))
    high_list = []
    for rec in facilities:
        if rec["confidence"] == "高":
            high_list.append(OrderedDict([
                ("id", rec["id"]), ("name", rec["name"]), ("kind", rec["kind"]),
                ("status", rec["status"]), ("location_name", rec["location_name"]),
                ("position_text", rec["position_text"]), ("note", rec["note"]),
            ]))

    by_status = Counter(r["status"] for r in facilities)
    by_kind = Counter(r["kind"] for r in facilities)
    by_conf = Counter(r["confidence"] for r in facilities)
    placed_by_kind = Counter(r["kind"] for r in facilities if r["status"] == "配置")
    placed_by_conf = Counter(r["confidence"] for r in facilities if r["status"] == "配置")
    by_cat = Counter(r["source_category"] for r in facilities)

    obj = OrderedDict()
    obj["_note"] = "Issue #7 唐洛陽レイヤー施設マーカー（寺観・邸宅官署。『唐兩京城坊考』巻五・清・徐松の考証）。scripts/generate_tang_facilities.py による自動生成物（手編集禁止）。編集は data/tang_facilities_spec.json へ。"
    obj["schema_version"] = spec["schema_version"]
    obj["generated_at"] = spec["generated_at"]
    obj["generator"] = "scripts/generate_tang_facilities.py"
    obj["source"] = spec["source"]
    obj["kinds"] = kind_defs
    obj["summary"] = OrderedDict([
        ("total", len(facilities)),
        ("source_categories", {c: by_cat.get(c, 0) for c in cats}),
        ("placed", by_status.get("配置", 0)),
        ("unplaced", by_status.get("未配置", 0)),
        ("by_status", {k: by_status.get(k, 0) for k in ("配置", "未配置")}),
        ("by_kind", {k: by_kind.get(k, 0) for k in kind_order}),
        ("placed_by_kind", {k: placed_by_kind.get(k, 0) for k in kind_order}),
        ("by_confidence", {k: by_conf.get(k, 0) for k in ("高", "中", "低")}),
        ("placed_by_confidence", {k: placed_by_conf.get(k, 0) for k in ("高", "中", "低")}),
        ("high_confidence", len(high_list)),
        ("unplaced_total", len(unplaced)),
    ])
    obj["high_confidence"] = high_list
    obj["facilities"] = facilities
    obj["unplaced"] = unplaced
    return obj, errs


def dump(o):
    return json.dumps(o, ensure_ascii=False, indent=2) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    obj, errs = build()
    if errs:
        print("ERROR: 唐洛陽施設マーカーの生成を中止しました（data/tang_facilities.json は変更していません）")
        for e in errs:
            print("  -", e)
        return 1
    if args.check:
        if not OUT.is_file() or json.loads(OUT.read_text(encoding="utf-8")) != obj:
            print("NG: data/tang_facilities.json が最新でない")
            return 1
        s = obj["summary"]
        print(f"OK: data/tang_facilities.json は最新（全{s['total']}・配置{s['placed']}・未配置{s['unplaced']}・確度{s['by_confidence']}）")
        return 0
    OUT.write_text(dump(obj), encoding="utf-8", newline="\n")
    s = obj["summary"]
    print("generated:", OUT.relative_to(ROOT), json.dumps(s, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
