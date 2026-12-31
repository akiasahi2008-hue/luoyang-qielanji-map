# -*- coding: utf-8 -*-
"""洛陽ミクロGIS 検証スクリプト（Phase 0 + Phase 1）。

- 親フォルダ ../原文, ../和訳, ../解説 は読み取り専用（変更しない）。
- Phase 0 検証（scripts/validate_phase0.py）を実行し、続けて Phase 1（T1-1〜T1-3）の
  区域・里坊・方眼・原文照合・比較表・UI配線・README・スクリーンショットを検査する。
- 実行: python -X utf8 scripts/validate.py
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT.parent
IDS = ["序", "巻1", "巻2", "巻3", "巻4", "巻5"]

errors: list[str] = []
checks = 0


def check(cond: bool, msg: str) -> None:
    global checks
    checks += 1
    if not cond:
        errors.append(msg)


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def read_lines(path: Path) -> list[str]:
    return [l.rstrip("\r\n") for l in path.read_text(encoding="utf-8-sig").splitlines() if l.strip()]


orig = {cid: read_lines(SRC / "原文" / f"{cid}.txt") for cid in IDS}
ja = {cid: read_lines(SRC / "和訳" / f"{cid}.txt") for cid in IDS}
html = {cid: (SRC / "和訳" / f"{cid}.html").read_text(encoding="utf-8-sig") for cid in IDS}


def quote_ok(volume: str, row: int, text: str) -> bool:
    if volume not in IDS or not (0 <= row < len(orig[volume]) - 2):
        return False
    return text in orig[volume][row + 2]


# ---------- 1. Phase 0 検証 ----------
p0 = subprocess.run([sys.executable, "-X", "utf8", str(ROOT / "scripts" / "validate_phase0.py")],
                    capture_output=True, text=True, encoding="utf-8", errors="replace")
p0_out = (p0.stdout or "") + (p0.stderr or "")
m = re.search(r"checks:\s*(\d+)\s*/\s*errors:\s*(\d+)", p0_out)
p0_checks = int(m.group(1)) if m else 0
p0_errors = int(m.group(2)) if m else -1
check(p0.returncode == 0 and p0_errors == 0, f"validate_phase0.py が失敗: exit={p0.returncode} errors={p0_errors}\n{p0_out[-800:]}")
checks += p0_checks  # Phase 0 の検査数を合算

# ---------- 2. 必須ファイル ----------
required = [
    "index.html", "css/style.css", "js/app.js", "assets/favicon.svg",
    "data/areas.json", "data/fang_source.json", "data/fang.json", "data/dimension_comparison.json",
    "scripts/generate_fang.py", "scripts/validate.py", "README.md",
    "assets/screenshots/phase1_overview.png",
]
for f in required:
    check((ROOT / f).is_file(), f"必須ファイルが無い: {f}")

# ---------- 3. 里坊（fang_source.json / fang.json） ----------
fs = load(ROOT / "data" / "fang_source.json")
fj = load(ROOT / "data" / "fang.json")
f0 = load(ROOT / "data" / "phase0" / "places.json")
p0_wards = f0["wards"]
p0_names = [w["name"].split("（")[0] for w in p0_wards]
fs_names = [w["name"] for w in fs["fang"]]
check(len(fs["fang"]) == 45, f"fang_source 件数 {len(fs['fang'])} != 45")
check(sorted(fs_names) == sorted(p0_names), "fang_source の里坊名が Phase 0 places.json の wards と一致しない")
check(len(set(fs_names)) == len(fs_names), "fang_source に里坊名の重複")
check(sum(1 for w in fs["fang"] if w["kind"] == "里") == 43, "里が43でない")
check(sum(1 for w in fs["fang"] if w["kind"] == "坊") == 2, "坊が2でない")
check([w["name"] for w in fs["fang"] if w["kind"] == "坊"] == ["白象坊", "獅子坊"], "坊の顔ぶれが白象坊・獅子坊でない")

li = float(fs["grid_spec"]["li_m"])
check(abs(li - 502.2) < 1e-9, f"li_m {li} != 502.2")
check("閶闔門" in fs["coordinate_system"]["origin"], "原点が閶闔門でない")
check(fs["coordinate_system"]["x"].startswith("東") and fs["coordinate_system"]["y"].startswith("南"), "x東・y南でない")

ids = [w["id"] for w in fs["fang"]]
check(len(ids) == len(set(ids)), "fang_source: id重複")
placed_src = [w for w in fs["fang"] if w.get("placement")]
unplaced_src = [w for w in fs["fang"] if not w.get("placement")]
check(len(placed_src) == 43 and len(unplaced_src) == 2, f"fang_source 配置{len(placed_src)}/未配置{len(unplaced_src)} != 43/2")
check([w["name"] for w in unplaced_src] == ["永安里", "昭義里"], f"未配置の里坊が永安里・昭義里でない: {[w['name'] for w in unplaced_src]}")
check(fs["summary"] == {"total": 45, "ri": 43, "fang": 2, "placed": 43, "unplaced": 2, "by_confidence": {"高": 0, "中": 14, "低": 31}}, f"fang_source summary 不一致: {fs['summary']}")

for w in fs["fang"]:
    cid, row = w["volume"], w["row"]
    check(cid in IDS, f"fang_source {w['name']}: 巻不正 {cid}")
    check(quote_ok(cid, row, w["source_text"]), f"fang_source {w['name']}: source_text が {cid} r{row} に無い")
    check(w["confidence"] in ("高", "中", "低"), f"fang_source {w['name']}: confidence不正")
    check(w["status"] in ("配置", "未配置"), f"fang_source {w['name']}: status不正")
    check(bool(w["basis"]), f"fang_source {w['name']}: basis空")
    check(row in [int(x) for x in re.findall(r'id="row-(\d+)"', html[cid])], f"fang_source {w['name']}: HTMLに row-{row} が無い")

# 大市の十里がすべて配置済み
ten_li = ["通商里", "達貨里", "調音里", "樂律里", "延酤里", "治觴里", "慈孝里", "奉終里", "阜財里", "金肆里"]
placed_names = [w["name"] for w in placed_src]
for n in ten_li:
    check(n in placed_names, f"大市の十里 {n} が配置されていない")
check(fs["unplaced"] == [{"id": "fang-027", "name": "永安里", "reason": "原文は「城內」とのみで、門・距離・他の里との相対記載が無い。"}, {"id": "fang-031", "name": "昭義里", "reason": "原文は「城東」とのみで、門・距離・他の里との相対記載が無い。"}], "fang_source unplaced 一覧が一致しない")

# fang.json の生成一致
g = subprocess.run([sys.executable, "-X", "utf8", str(ROOT / "scripts" / "generate_fang.py"), "--check"],
                   capture_output=True, text=True, encoding="utf-8", errors="replace")
check(g.returncode == 0, f"generate_fang.py --check 失敗: {(g.stdout or '') + (g.stderr or '')}")

# fang.json の構造・ジオメトリ
check(fj["generator"] == "scripts/generate_fang.py", "fang.json generator 不正")
check(fj["summary"]["total"] == 45 and fj["summary"]["ri"] == 43 and fj["summary"]["fang"] == 2, "fang.json summary 件数不一致")
check(fj["summary"]["placed"] == 43 and fj["summary"]["unplaced"] == 2, "fang.json summary 配置/未配置 不一致")
check(fj["summary"]["by_confidence"] == {"高": 0, "中": 14, "低": 31}, f"fang.json by_confidence 不一致: {fj['summary']['by_confidence']}")
check(fj["grid"]["outer_cells"] == 300 and fj["grid"]["south_cells"] == 20 and fj["grid"]["total_cells"] == 320, "方眼セル数が300+20=320でない")
check(len(fj["unplaced"]) == 2, "fang.json unplaced が2件でない")

og = fs["grid_spec"]["outer"]
sg = fs["grid_spec"]["south"]
outer_bounds = (og["x0"], og["y0"], og["x0"] + og["cols"] * li, og["y0"] + og["rows"] * li)
south_bounds = (sg["x0"], sg["y0"], sg["x0"] + sg["cols"] * li, sg["y0"] + sg["rows"] * li)
check(abs(outer_bounds[2] - 5022.0) < 1e-6 and abs(outer_bounds[1] - (-3098.0)) < 1e-6 and abs(outer_bounds[3] - 4435.0) < 1e-6, f"外郭方眼境界が想定外: {outer_bounds}")
check(abs(south_bounds[0] - (-1004.4)) < 1e-6 and abs(south_bounds[3] - 6946.0) < 1e-6, f"南突出部方眼境界が想定外: {south_bounds}")

placed_rects = []
for f in fj["fang"]:
    if not f["rect"]:
        check(fj["unplaced"] and f["id"] in [u["id"] for u in fj["unplaced"]], f"fang.json {f['name']}: 未配置だが unplaced に無い")
        continue
    r = f["rect"]
    b = outer_bounds if f["grid"] == "outer" else south_bounds
    check(r["x"] >= b[0] - 1e-6 and r["y"] >= b[1] - 1e-6 and r["x"] + r["w"] <= b[2] + 1e-6 and r["y"] + r["h"] <= b[3] + 1e-6, f"fang.json {f['name']}: rect が方眼範囲外 {r}")
    # 方眼境界に整列
    for val, base in ((r["x"], b[0]), (r["y"], b[1]), (r["w"], 0.0), (r["h"], 0.0)):
        k = (val - base) / li
        check(abs(k - round(k)) < 1e-6, f"fang.json {f['name']}: 方眼に未整列 {val}")
    check(abs(f["center"][0] - (r["x"] + r["w"] / 2)) < 0.05 and abs(f["center"][1] - (r["y"] + r["h"] / 2)) < 0.05, f"fang.json {f['name']}: center 不一致")
    check(f["link"] == f"../和訳/{f['volume']}.html#row-{f['row']}", f"fang.json {f['name']}: link 不一致")
    check(f["line"] == f["row"] + 3, f"fang.json {f['name']}: line != row+3")
    placed_rects.append((f["name"], r))
check(len(placed_rects) == 43, f"fang.json 配置済み rect が43でない: {len(placed_rects)}")

# 重なり検査（配置された里坊どうし）
for i in range(len(placed_rects)):
    n1, a = placed_rects[i]
    for j in range(i + 1, len(placed_rects)):
        n2, b = placed_rects[j]
        overlap = not (a["x"] + a["w"] <= b["x"] + 1e-6 or b["x"] + b["w"] <= a["x"] + 1e-6 or a["y"] + a["h"] <= b["y"] + 1e-6 or b["y"] + b["h"] <= a["y"] + 1e-6)
        check(not overlap, f"里坊rectが重なる: {n1} と {n2}")

# 壽丘里は 2里×15里 = 30セル
shou = [f for f in fj["fang"] if f["name"] == "壽丘里"][0]
check(abs(shou["rect"]["w"] - 2 * li) < 1e-6 and abs(shou["rect"]["h"] - 15 * li) < 1e-6, f"壽丘里が2里×15里でない: {shou['rect']}")
check(abs(shou["rect"]["x"] - (-5022.0)) < 1e-6, "壽丘里が外郭西端に接していない")
# 大市の十里の位置関係（市の東西南北）
def rect_of(name):
    return [f for f in fj["fang"] if f["name"] == name][0]["rect"]
# 大市の十里の方向は areas.json の大市矩形と比較して検査する（後段）

# ---------- 4. 区域（areas.json） ----------
ar = load(ROOT / "data" / "areas.json")
areas = ar["areas"]
amap = {a["id"]: a for a in areas}
need_ids = ["area-outer", "area-outer-south", "area-inner", "area-palace", "area-huayuan", "area-xiyou", "area-jinyong",
            "area-xiaocheng", "area-dashi", "area-xiaoshi", "area-sitong", "area-siyiguan", "area-guangfeng"]
check(list(amap.keys()) == need_ids and len(areas) == 13, f"areas.json の区域が想定13件と一致しない: {list(amap.keys())}")
check(len(set(a["id"] for a in areas)) == 13, "areas.json: id重複")
ac = Counter(a["confidence"] for a in areas)
check(dict(ac) == {"高": 1, "中": 4, "低": 8}, f"areas.json 確度内訳が 高1/中4/低8 でない: {dict(ac)}")
ak = Counter(a["kind"] for a in areas)
check(ar["summary"]["by_kind"] == dict(ak), f"areas.json by_kind 不一致: {ar['summary']['by_kind']} != {dict(ak)}")
at = Counter(a["term_status"] for a in areas)
check(ar["summary"]["term_status_counts"] == dict(at), f"areas.json term_status_counts 不一致: {ar['summary']['term_status_counts']} != {dict(at)}")
check(ar["summary"]["areas_total"] == 13 and ar["summary"]["by_confidence"] == {"高": 1, "中": 4, "低": 8}, "areas.json summary 不一致")
check(ar["summary"]["unplaced_areas"] == 1 and len(ar["unplaced_areas"]) == 1, "areas.json unplaced_areas が1件でない")
ve = ar["coordinate_system"]["view_extent"]
check(abs(ve["x1"] - ve["x0"]) > 0 and abs(ve["y1"] - ve["y0"]) > 0, "view_extent 不正")

for a in areas:
    r = a["rect"]
    check(r["w"] > 0 and r["h"] > 0, f"areas.json {a['id']}: rect 不正")
    check(r["x"] >= ve["x0"] and r["y"] >= ve["y0"] and r["x"] + r["w"] <= ve["x1"] and r["y"] + r["h"] <= ve["y1"], f"areas.json {a['id']}: rect が view_extent 外")
    check(a["confidence"] in ("高", "中", "低"), f"areas.json {a['id']}: confidence不正")
    check(a["term_status"] in ("原文表記", "原文に無い用語"), f"areas.json {a['id']}: term_status不正")
    check(bool(a["basis"]) and bool(a["note"]), f"areas.json {a['id']}: basis/note 空")
    check(a["kind"] in ("外郭", "内城", "宮城", "苑囿", "城郭", "市場", "館"), f"areas.json {a['id']}: kind不正 {a['kind']}")
    for ref in a.get("source_refs", []):
        check(quote_ok(ref["volume"], ref["row"], ref["source_text"]), f"areas.json {a['id']}: source_ref が原文に無い {ref}")
    ml = a.get("map_label")
    check(bool(ml and ml.get("text") and ml.get("size", 0) > 0), f"areas.json {a['id']}: map_label 不正")
    if ml:
        check(r["x"] <= ml["x"] <= r["x"] + r["w"] and r["y"] <= ml["y"] <= r["y"] + r["h"], f"areas.json {a['id']}: map_label が矩形外")

# 区域寸法の算式検査
def rekt(aid):
    return amap[aid]["rect"]
check(abs(rekt("area-outer")["w"] - 20 * li) < 1e-6 and abs(rekt("area-outer")["h"] - 15 * li) < 1e-6, "外郭が20里×15里でない")
check(abs(rekt("area-outer")["x"] - (-10 * li)) < 1e-6 and abs(rekt("area-outer")["y"] + rekt("area-outer")["h"] - 4435.0) < 1e-6, "外郭矩形の原点関係が想定外")
check(abs(rekt("area-outer-south")["w"] - 4 * li) < 1e-6 and abs(rekt("area-outer-south")["h"] - 5 * li) < 1e-6, "南突出部が4里×5里でない")
check(abs(rekt("area-inner")["w"] - 6 * li) < 1e-6 and abs(rekt("area-inner")["h"] - 9 * li) < 1e-6, "内城が6里×9里でない")
check(abs(rekt("area-palace")["w"] - 660.0) < 1e-6 and abs(rekt("area-palace")["h"] - 1398.0) < 1e-6, "宮城が660×1398でない")
check(abs(rekt("area-palace")["y"] + rekt("area-palace")["h"]) < 1e-6, "宮城南辺が原点y=0でない")
check(abs(rekt("area-inner")["x"] + rekt("area-inner")["w"] - 1522.0) < 1e-6, "内城東辺が+1522でない")
check(abs(rekt("area-outer")["x"] + rekt("area-outer")["w"] - (rekt("area-inner")["x"] + rekt("area-inner")["w"]) - 3500.0) < 1e-6, "外郭東墙〜内城東墙が3500mでない")
check(abs(rekt("area-inner")["y"] - (rekt("area-outer")["y"] + 850.0)) < 1e-6, "外郭北墙〜内城北墙が850mでない")
check(abs(rekt("area-outer")["y"] + rekt("area-outer")["h"] - (rekt("area-outer-south")["y"] + rekt("area-outer-south")["h"] - 5 * li)) < 1e-6, "南突出部のy位置が外郭南辺に接していない")
dr = rekt("area-dashi")
check(abs(dr["w"] - 2 * li) < 1e-6 and abs(dr["h"] - 2 * li) < 1e-6, "大市が2里四方でない")
check(abs(4 * dr["w"] - 4017.6) < 1e-6, "大市周回8里（4,017.6m）でない")
xiyang_x = -1491.2
dashi_dist = xiyang_x - dr["x"]
check(abs(dashi_dist - 2024.2) < 0.05, f"大市西縁〜西陽門の距離が2,024.2mでない: {dashi_dist}")
check(abs(dashi_dist - 4 * li) / (4 * li) < 0.01, "大市西縁が西陽門外4里から1%以上ずれる")
check(dr["y"] + dr["h"] < 1500.0, "大市南縁が西明門大道(y=1500)より南にある")
# 大市の十里の方向（市東・市南・市西・市北）
r_d = dr
for n in ["通商里", "達貨里"]:
    r = rect_of(n)
    check(abs(r["x"] - (r_d["x"] + r_d["w"])) < 1e-6, f"{n} が大市の東隣でない")
for n in ["調音里", "樂律里"]:
    r = rect_of(n)
    check(abs(r["y"] - (r_d["y"] + r_d["h"])) < 1e-6, f"{n} が大市の南隣でない")
for n in ["延酤里", "治觴里"]:
    r = rect_of(n)
    check(abs(r["x"] + r["w"] - r_d["x"]) < 1e-6, f"{n} が大市の西隣でない")
for n in ["慈孝里", "奉終里"]:
    r = rect_of(n)
    check(abs(r["y"] + r["h"] - r_d["y"]) < 1e-6, f"{n} が大市の北隣でない")
# 壽丘里は延酤里より西（「自退酤以西」）
check(shou["rect"]["x"] + shou["rect"]["w"] <= rect_of("延酤里")["x"] + 1e-6, "壽丘里が延酤里より西にない")
# 小市は孝義里の東
check(abs(rekt("area-xiaoshi")["x"] - (rect_of("孝義里")["x"] + rect_of("孝義里")["w"])) < 1e-6, "小市が孝義里の東隣でない")
# 白象坊・獅子坊は南突出部の御道東（x>=0）
for n in ["白象坊", "獅子坊"]:
    check(rect_of(n)["x"] >= 0 and rect_of(n)["y"] >= 4435.0, f"{n} が洛水南・御道東にない")
# 四夷里は洛水南・御道西（x<0）
for n in ["歸正里", "歸德里", "慕化里", "慕義里"]:
    check(rect_of(n)["x"] + rect_of(n)["w"] <= 1e-6 and rect_of(n)["y"] >= 4435.0, f"{n} が洛水南・御道西にない")
# 聞義里は北東、永平里は北、寿丘里は西、大市は西、小市は東
check(rect_of("聞義里")["x"] > 0 and rect_of("聞義里")["y"] < 0, "聞義里が北東にない")
check(rect_of("永平里")["y"] < rekt("area-inner")["y"], "永平里が内城北墙より北にない")
check(rect_of("壽丘里")["x"] < 0, "壽丘里が西にない")
check(dr["x"] < 0, "大市が西にない")
check(rekt("area-xiaoshi")["x"] > 0, "小市が東にない")

# 外部出典
srcs = ar["sources"]
check(len(srcs) >= 8, f"外部出典が8件未満: {len(srcs)}")
for s in srcs:
    check(s["id"].startswith("S") and s["url"].startswith("http") and bool(s["citation"]) and bool(s["used_for"]), f"sources {s.get('id')} 不正")
# 原文に無い用語・未配置区域
na_terms = " ".join(x["term"] for x in ar["not_applicable_terms"])
check("皇城" in na_terms and "東市" in na_terms and "西市" in na_terms, "not_applicable_terms に皇城・東市・西市が無い")
check([u["name"] for u in ar["unplaced_areas"]] == ["濯龍園"], "unplaced_areas が濯龍園でない")
all_orig = "\n".join("\n".join(orig[c][2:]) for c in IDS)
for term in ["皇城", "東市", "西市", "宮城", "内城", "外郭"]:
    cnt = all_orig.count(term)
    if term == "東市":
        check(cnt == 2, f"原文の東市出現数が2でない: {cnt}")
    else:
        check(cnt == 0, f"原文に「{term}」が出現する（{cnt}回）。not_applicable_terms の前提が崩れる")

# ---------- 5. 原文寸法比較表（dimension_comparison.json） ----------
dc = load(ROOT / "data" / "dimension_comparison.json")
rows = dc["rows"]
check(len(rows) == 22, f"dimension_comparison rows {len(rows)} != 22")
check(len(set(r["id"] for r in rows)) == 22, "dimension_comparison: id重複")
st = Counter(r["status"] for r in rows)
check(dc["summary"]["rows_total"] == 22 and dc["summary"]["status_counts"] == dict(st), f"dimension_comparison summary 不一致: {dict(st)}")
rmap = {r["id"]: r for r in rows}
for r in rows:
    check(bool(r["item"]) and bool(r["adopted"]["value"]) and bool(r["status"]) and bool(r["basis"]), f"dimension_comparison {r['id']}: 必須項目空")
    if r.get("original"):
        o = r["original"]
        check(quote_ok(o["volume"], o["row"], o["source_text"]), f"dimension_comparison {r['id']}: original source_text が原文に無い")
        if o.get("converted_m") is not None:
            # 原文値の換算検査（里）
            mm = re.match(r"^(\d+)里$", o["value"])
            if mm:
                check(abs(o["converted_m"] - int(mm.group(1)) * li) < 0.05, f"dimension_comparison {r['id']}: 里換算が502.2m/里と不一致")
    if r["adopted"].get("value_m") is not None:
        check(r["adopted"]["value_m"] > 0, f"dimension_comparison {r['id']}: value_m 不正")
check(abs(rmap["cmp-01"]["adopted"]["value_m"] - rekt("area-outer")["w"]) < 0.05, "cmp-01 adopted が外郭東西と不一致")
check(abs(rmap["cmp-02"]["adopted"]["value_m"] - rekt("area-outer")["h"]) < 0.05, "cmp-02 adopted が外郭南北と不一致")
check(abs(rmap["cmp-03"]["adopted"]["value_m"] - rekt("area-outer-south")["w"]) < 0.05, "cmp-03 adopted が南突出部東西と不一致")
check(abs(rmap["cmp-04"]["adopted"]["value_m"] - rekt("area-outer-south")["h"]) < 0.05, "cmp-04 adopted が南突出部南北と不一致")
check(abs(rmap["cmp-05"]["adopted"]["value_m"] - rekt("area-inner")["w"]) < 0.05, "cmp-05 adopted が内城東西と不一致")
check(abs(rmap["cmp-06"]["adopted"]["value_m"] - rekt("area-inner")["h"]) < 0.05, "cmp-06 adopted が内城南北と不一致")
check(abs(rmap["cmp-07"]["adopted"]["value_m"] - rekt("area-palace")["w"]) < 0.05, "cmp-07 adopted が宮城東西と不一致")
check(abs(rmap["cmp-08"]["adopted"]["value_m"] - rekt("area-palace")["h"]) < 0.05, "cmp-08 adopted が宮城南北と不一致")
check(abs(rmap["cmp-11"]["adopted"]["value_m"] - li) < 0.05, "cmp-11 adopted が1里502.2mと不一致")
check(abs(rmap["cmp-13"]["adopted"]["value_m"] - 8 * li) < 0.05, "cmp-13 adopted が周回8里と不一致")
check(abs(rmap["cmp-14"]["adopted"]["value_m"] - dashi_dist) < 0.1, "cmp-14 adopted が大市西縁距離と不一致")
check(abs(rmap["cmp-15"]["adopted"]["value_m"] - shou["rect"]["w"]) < 0.05, "cmp-15 adopted が壽丘里東西と不一致")
check(abs(rmap["cmp-16"]["adopted"]["value_m"] - shou["rect"]["h"]) < 0.05, "cmp-16 adopted が壽丘里南北と不一致")
check(dc["summary"]["status_counts"]["差あり（原典の里数）"] == 1 and "220" in rmap["cmp-12"]["original"]["value"] and "320" in rmap["cmp-12"]["adopted"]["value"], "cmp-12 の220里/320セルが未記録")
check(abs(fj["grid"]["total_cells"] - 320) == 0, "grid total_cells != 320")

# ---------- 6. UI 配線（index.html / css / js） ----------
ih = (ROOT / "index.html").read_text(encoding="utf-8")
css = (ROOT / "css" / "style.css").read_text(encoding="utf-8")
js = (ROOT / "js" / "app.js").read_text(encoding="utf-8")
for token in ['<svg id="map"', 'href="css/style.css"', 'src="js/app.js"', 'href="assets/favicon.svg"', 'id="loading"', 'id="toolbar"', 'id="zoom-in"', 'id="zoom-out"', 'id="zoom-reset"',
              'id="info"', 'id="scalebar"', 'id="scale-line"', 'id="scale-label"', 'id="legend"', 'id="stats"', 'id="toggle-grid"', 'id="toggle-areas"',
              '../和訳/index.html', '../../史書.html', '模式図', '確度', '原文に無い用語', '未配置', '区域13', '里坊45', '配置43', '未配置2']:
    check(token in ih, f"index.html に {token} が無い")
for token in [".fang", ".fang-label", ".area", ".area-label", ".conf-mid", ".conf-low", ".info-badge", ".legend", ".scalebar", ".north", ".toolbar", ".grid-line", ".origin-mark", ".outer-wall"]:
    check(token in css, f"style.css に {token} が無い")
for token in ["data/areas.json", "data/fang.json", "viewBox", "wheel", "pointerdown", "pointermove", "toggle-grid", "toggle-areas", "row-", "../和訳/", "setPointerCapture"]:
    check(token in js, f"app.js に {token} が無い")
check("js/public_data/areas.json" in js and "js/public_data/fang.json" in js, "app.js の fetch パスが想定外")
# JS 構文チェック（node があれば）
try:
    ng = subprocess.run(["node", "--check", str(ROOT / "js" / "app.js")], capture_output=True, text=True, encoding="utf-8", errors="replace")
    check(ng.returncode == 0, f"js/app.js の構文エラー: {(ng.stdout or '') + (ng.stderr or '')}")
except FileNotFoundError:
    pass

# ---------- 7. README・報告書・スクリーンショット ----------
readme = (ROOT / "README.md").read_text(encoding="utf-8")
report = (ROOT / "data" / "volumes.md").read_text(encoding="utf-8")
for s in ["Phase 1", "区域13", "里坊45", "配置43", "未配置2", "502.2m", "閶闔門", "模式", "T1-1", "T1-2", "T1-3", "scripts/validate.py", "assets/screenshots/phase1_overview.png"]:
    check(s in readme, f"README.md に Phase 1 の記載が無い: {s}")
for s in ["Phase 1", "T1-1", "T1-2", "T1-3"]:
    check(s in report, f"data/volumes.md に Phase 1 の記載が無い: {s}")
shot = ROOT / "assets" / "screenshots" / "phase1_overview.png"
if shot.is_file():
    b = shot.read_bytes()
    check(b[:8] == b"\x89PNG\r\n\x1a\n" and len(b) > 20000, f"スクリーンショットがPNGでないか小さすぎる: {len(b)} bytes")

after_p1 = checks

# ---------- 8. Phase 2（T2-1〜T2-3） ----------
p2_required = [
    "data/places.json", "data/places_specs/temples.json", "data/places_specs/vol0.json", "data/places_specs/vol1.json",
    "data/places_specs/vol2.json", "data/places_specs/vol3.json", "data/places_specs/vol4.json", "data/places_specs/vol5.json",
    "data/episodes.json", "data/episodes_spec.json", "scripts/generate_places.py", "scripts/generate_episodes.py",
    "js/search_norm.js", "assets/screenshots/phase2_overview.png", "assets/screenshots/phase2_facility_card.png",
]
for f in p2_required:
    check((ROOT / f).is_file(), f"Phase 2 必須ファイルが無い: {f}")

# 生成物の一致（原文照合に失敗すれば生成中止される）
gp = subprocess.run([sys.executable, "-X", "utf8", str(ROOT / "scripts" / "generate_places.py"), "--check"],
                    capture_output=True, text=True, encoding="utf-8", errors="replace")
check(gp.returncode == 0, f"generate_places.py --check 失敗: {(gp.stdout or '') + (gp.stderr or '')}")
ge = subprocess.run([sys.executable, "-X", "utf8", str(ROOT / "scripts" / "generate_episodes.py"), "--check"],
                    capture_output=True, text=True, encoding="utf-8", errors="replace")
check(ge.returncode == 0, f"generate_episodes.py --check 失敗: {(ge.stdout or '') + (ge.stderr or '')}")

pl = load(ROOT / "data" / "places.json")
pls = pl["summary"]
places = pl["places"]
ids = [p["id"] for p in places]
check(len(ids) == len(set(ids)), "places.json: id重複")
check(pl["generator"] == "scripts/generate_places.py", "places.json generator 不正")
check(pls["total"] == 180 and len(places) == 180, f"places.json 総数が180でない: {len(places)}")
exp_kinds = {"寺": 83, "宮殿": 9, "台閣": 11, "官署": 23, "礼制": 5, "邸宅": 11, "門": 20, "池園": 10, "橋": 4, "水利": 1, "その他": 3}
check(pls["by_kind"] == exp_kinds, f"places.json by_kind 不一致: {pls['by_kind']}")
check(pl["kinds"] == list(exp_kinds.keys()), "places.json kinds 順序が想定外")
check(pls["by_confidence"] == {"高": 4, "中": 82, "低": 94}, f"places.json by_confidence 不一致: {pls['by_confidence']}")
check(pls["by_status"] == {"配置": 163, "未配置": 3, "郭外": 14}, f"places.json by_status 不一致: {pls['by_status']}")
check(pls["temples"] == {"total": 83, "by_subtype": {"立条": 44, "傍及": 25, "郭外": 14}}, f"places.json temples 内訳不一致: {pls['temples']}")
check([u["name"] for u in pls["unplaced"]] == ["般若寺", "禪林寺", "靈覺寺"], f"places.json 未配置施設の顔ぶれが一致しない: {[u['name'] for u in pls['unplaced']]}")
check(len(pls["guowai"]) == 14, f"places.json 郭外が14件でない: {len(pls['guowai'])}")
check(sum(v["total"] for v in pls["by_volume"].values()) == 180, "places.json by_volume 合計が180でない")

# 巻別件数（生成物から独立に再計算して照合）
vc = Counter(p["volume"] for p in places)
for v in IDS:
    check(pls["by_volume"][v]["total"] == vc.get(v, 0), f"places.json by_volume {v} 不一致")
exp_vol_totals = {"序": 14, "巻1": 73, "巻2": 34, "巻3": 22, "巻4": 18, "巻5": 19}
for v, n in exp_vol_totals.items():
    check(vc.get(v, 0) == n, f"巻別施設数 {v}: {vc.get(v, 0)} != {n}")

for p in places:
    lab = f"places.json {p['id']}({p['name']})"
    for k in ["id", "name", "kind", "subtype", "volume", "row", "source_text", "pos_text", "status", "confidence", "basis", "link"]:
        check(k in p, f"{lab}: 必須項目 {k} が無い")
    check(p["kind"] in exp_kinds, f"{lab}: kind不正 {p['kind']}")
    check(p["confidence"] in ("高", "中", "低"), f"{lab}: confidence不正")
    check(p["status"] in ("配置", "未配置", "郭外"), f"{lab}: status不正")
    check(p["line"] == p["row"] + 3, f"{lab}: line != row+3")
    check(quote_ok(p["volume"], p["row"], p["source_text"]), f"{lab}: source_text が原文に無い")
    check(p["link"] == f"../和訳/{p['volume']}.html#row-{p['row']}", f"{lab}: link 不一致 {p['link']}")
    check(p["row"] in [int(x) for x in re.findall(r'id="row-(\d+)"', html[p["volume"]])], f"{lab}: HTMLに row-{p['row']} が無い")
    check(bool(p["basis"]), f"{lab}: basis空")
    if p["status"] == "配置":
        check(p["x"] is not None and p["y"] is not None, f"{lab}: 配置なのに座標なし")
        if p["x"] is not None:
            check(ve["x0"] <= p["x"] <= ve["x1"] and ve["y0"] <= p["y"] <= ve["y1"], f"{lab}: 座標が view_extent 外")
    else:
        check(p["x"] is None and p["y"] is None, f"{lab}: {p['status']} なのに座標がある")
    if p["status"] == "郭外":
        check("不在數限" in (p["basis"] + p["note"]), f"{lab}: 郭外の「不在數限」注記が無い")
    if p["kind"] == "寺" and p["subtype"] == "立条":
        check(p["confidence"] in ("高", "中", "低"), f"{lab}: 立条の確度不正")

# 寺院（立条44・傍及25・郭外14）の原文句は Phase 0 temples.json のものと一致すること
ph_temples = load(ROOT / "data" / "phase0" / "temples.json")["temples"]
ph_rates = {(t["id"]): t for t in ph_temples}
# id 対応: place-T002 -> t-002
tmap = {"place-T" + t["id"].split("-")[1]: t for t in ph_temples if t["class"] in ("立条", "傍及", "郭外")}
for p in places:
    if p["kind"] != "寺":
        continue
    t = tmap.get(p["id"])
    check(t is not None, f"{p['id']}: Phase 0 寺院に対応が無い")
    if t:
        check(p["name"] == t["name"] and p["volume"] == t["volume"] and p["row"] == t["row"] and p["source_text"] == t["source_text"], f"{p['id']}: Phase 0 寺院と名称/巻/row/原文句が不一致")
        check(p["subtype"] == t["class"], f"{p['id']}: subtype が Phase 0 の class と不一致")

# 人物・逸話（episodes.json）
ep = load(ROOT / "data" / "episodes.json")
eps = ep["episodes"]
es = ep["summary"]
check(ep["generator"] == "scripts/generate_episodes.py", "episodes.json generator 不正")
check(es["total"] == 24 and len(eps) == 24, f"episodes 件数が24でない: {len(eps)}")
check(es["by_category"] == {"人物": 8, "逸話": 9, "祥異": 4, "事件": 3}, f"episodes by_category 不一致: {es['by_category']}")
check(es["facilities_with_episodes"] == 21, f"episodes 対象施設数が21でない: {es['facilities_with_episodes']}")
check(es["unique_persons"] == 23, f"episodes 人物数が23でない: {es['unique_persons']}")
check(len(set(e["id"] for e in eps)) == 24, "episodes: id重複")
pmap = {p["id"]: p for p in places}
for e in eps:
    check(e["facility_id"] in pmap, f"episodes {e['id']}: facility_id が places.json に無い")
    if e["facility_id"] in pmap:
        check(pmap[e["facility_id"]]["name"] == e["facility_name"], f"episodes {e['id']}: facility_name 不一致")
    check(e["category"] in ("人物", "逸話", "祥異", "事件"), f"episodes {e['id']}: category不正")
    check(e["line"] == e["row"] + 3, f"episodes {e['id']}: line != row+3")
    check(quote_ok(e["volume"], e["row"], e["source_text"]), f"episodes {e['id']}: source_text が原文に無い")
    check(e["link"] == f"../和訳/{e['volume']}.html#row-{e['row']}", f"episodes {e['id']}: link 不一致")
    check(e["row"] in [int(x) for x in re.findall(r'id="row-(\d+)"', html[e["volume"]])], f"episodes {e['id']}: HTMLに row-{e['row']} が無い")
    check(bool(e["title"]) and bool(e["summary"]), f"episodes {e['id']}: title/summary空")
    for person in e.get("persons", []):
        check(person in es["persons"], f"episodes {e['id']}: 人物 {person} が persons 集計に無い")

# 検索正規化（search_norm.js）
sn = (ROOT / "js" / "search_norm.js").read_text(encoding="utf-8")
for token in ["LuoyangSearchNorm", "CHAR_MAP", "normalize", "NFKC", "竜"]:
    check(token in sn, f"search_norm.js に {token} が無い")
try:
    node_test = (
        "require('./js/search_norm.js');const n=globalThis.LuoyangSearchNorm.normalize;"
        "const pairs=[['龍華寺','竜華寺'],['德','徳'],['佛','仏'],['惠','恵'],['卷','巻'],['尒朱','爾朱']];"
        "for(const [a,b] of pairs){if(n(a)!==n(b)){console.error('NG',a,b,n(a),n(b));process.exit(1);}}"
        "console.log('OK');"
    )
    nt = subprocess.run(["node", "-e", node_test], cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8", errors="replace")
    check(nt.returncode == 0, f"search_norm.js の異体字吸収テスト失敗: {(nt.stdout or '') + (nt.stderr or '')}")
except FileNotFoundError:
    pass

# UI 配線（Phase 2）
for token in ['id="search-input"', 'id="search-results"', 'id="kind-legend"', 'id="toggle-places"', 'src="js/search_norm.js"',
              '施設180', '配置163', '未配置3', '郭外14', '人物逸話24', '異体字吸収', '不在數限', 'episodes.json', 'places.json']:
    check(token in ih, f"index.html に Phase 2 要素 {token} が無い")
for token in [".search-wrap", ".search-result", ".kind-chip", ".place-marker", ".place-dot", ".place-glyph", ".place-label", ".episode", ".rel-btn", ".kind-legend"]:
    check(token in css, f"style.css に Phase 2 クラス {token} が無い")
for token in ["data/places.json", "data/episodes.json", "place-marker", "rel-btn", "search-input", "focusFacility", "episodesByFacility",
              "updateMarkerScaleAndVisibility", "OVERVIEW_ALL_THRESHOLD", "showFacility", "LuoyangSearchNorm", "kind-legend"]:
    check(token in js, f"app.js に Phase 2 機能 {token} が無い")
for token in ['getElementById("search-input")', 'id="search-input"']:
    pass
check("search-input" in js and "search-results" in js, "app.js の検索要素参照が無い")
# 間引き: 表示幅が閾値より広いとき低確度を出さない実装であること
check("showAll || m.conf !== '低'" in js, "app.js の間引きロジック（高＋中→全施設）が想定と異なる")

# README・報告書・スクリーンショット（Phase 2）
for s in ["Phase 2", "施設180", "配置163", "未配置3", "郭外14", "T2-1", "T2-2", "T2-3", "data/places.json", "data/episodes.json",
          "scripts/generate_places.py", "scripts/generate_episodes.py", "phase2_overview.png", "phase2_facility_card.png", "異体字吸収"]:
    check(s in readme, f"README.md に Phase 2 の記載が無い: {s}")
for s in ["Phase 2", "T2-1", "T2-2", "T2-3", "施設180", "立条44", "傍及25", "郭外14"]:
    check(s in report, f"data/volumes.md に Phase 2 の記載が無い: {s}")
for name in ["phase2_overview.png", "phase2_facility_card.png"]:
    sp = ROOT / "assets" / "screenshots" / name
    if sp.is_file():
        b = sp.read_bytes()
        check(b[:8] == b"\x89PNG\r\n\x1a\n" and len(b) > 20000, f"{name} がPNGでないか小さすぎる: {len(b)} bytes")

after_p2 = checks

# ---------- 9. Phase 3（T3-1〜T3-3: 街路・水系・guide・公開準備） ----------
p3_required = [
    "guide.html", "css/guide.css", "LICENSE", "assets/ogp.png",
    "assets/screenshots/phase3_overview.png", "assets/screenshots/phase3_guide.png",
    "data/streets_spec.json", "data/water_spec.json", "data/streets.json", "data/water.json",
    "scripts/generate_linear.py", "scripts/build_public.py", "scripts/ftp_upload.py",
] + [f"js/public_data/{n}" for n in ["areas.json", "fang.json", "places.json", "episodes.json", "streets.json", "water.json"]]
for f in p3_required:
    check((ROOT / f).is_file(), f"Phase 3 必須ファイルが無い: {f}")

# 生成物の一致
gl = subprocess.run([sys.executable, "-X", "utf8", str(ROOT / "scripts" / "generate_linear.py"), "--check"],
                    capture_output=True, text=True, encoding="utf-8", errors="replace")
check(gl.returncode == 0, f"generate_linear.py --check 失敗: {(gl.stdout or '') + (gl.stderr or '')}")
bp = subprocess.run([sys.executable, "-X", "utf8", str(ROOT / "scripts" / "build_public.py"), "--check"],
                    capture_output=True, text=True, encoding="utf-8", errors="replace")
check(bp.returncode == 0, f"build_public.py --check 失敗: {(bp.stdout or '') + (bp.stderr or '')}")
for n in ["areas.json", "fang.json", "places.json", "episodes.json", "streets.json", "water.json"]:
    a, b = (ROOT / "data" / n).read_bytes(), (ROOT / "js" / "public_data" / n).read_bytes()
    check(a == b, f"js/public_data/{n} が data/{n} とバイト一致しない")

# 街路（streets.json）
stj = load(ROOT / "data" / "streets.json")
streets_list = stj["streets"]
sts = stj["summary"]
check(stj["generator"] == "scripts/generate_linear.py", "streets.json generator 不正")
check(sts["total"] == 15 and len(streets_list) == 15, f"streets 件数が15でない: {len(streets_list)}")
check(sts["by_confidence"] == {"高": 1, "中": 13, "低": 1}, f"streets by_confidence 不一致: {sts['by_confidence']}")
check(sts["by_term_status"] == {"原文表記＋通称注記": 2, "原文表記": 13}, f"streets by_term_status 不一致: {sts['by_term_status']}")
check(abs(sts["total_length_m"] - 40439.2) < 0.1, f"streets total_length_m 不一致: {sts['total_length_m']}")
check(len(set(x["id"] for x in streets_list)) == 15, "streets: id重複")
for s in streets_list:
    lab = f"streets {s['id']}({s['name']})"
    check(s["confidence"] in ("高", "中", "低"), f"{lab}: confidence不正")
    check(s["width_m"] is not None and 10 <= s["width_m"] <= 100, f"{lab}: width_m 不正 {s.get('width_m')}")
    check(bool(s["width_basis"]) and bool(s["basis"]) and bool(s["note"]), f"{lab}: 幅根拠/根拠/注記が空")
    g = s["geometry"]
    check(g["type"] == "line", f"{lab}: geometry.type が line でない")
    for pf in (("x1", "y1"), ("x2", "y2")):
        check(ve["x0"] <= g[pf[0]] <= ve["x1"] and ve["y0"] <= g[pf[1]] <= ve["y1"], f"{lab}: 端点が view_extent 外")
    check("銅駝街" not in s["name"], f"{lab}: 街路の正式名に原文に無い通称「銅駝街」が使われている")
    if s["id"].startswith("street-imperial"):
        check(any("銅駝街" in a and "原文に無い通称" in a for a in s["aliases"]), f"{lab}: 銅駝街の通称注記が無い")
    check(len(s["source_refs"]) >= 1, f"{lab}: source_refs が空")
    for r in s["source_refs"]:
        check(quote_ok(r["volume"], r["row"], r["source_text"]), f"{lab}: source_text が原文に無い")
        check(r["link"] == f"../和訳/{r['volume']}.html#row-{r['row']}", f"{lab}: source_ref link 不一致")

# 水系（water.json）
wtj = load(ROOT / "data" / "water.json")
water_list = wtj["water"]
wts = wtj["summary"]
check(wtj["generator"] == "scripts/generate_linear.py", "water.json generator 不正")
check(wts["total"] == 5 and len(water_list) == 5, f"water 件数が5でない: {len(water_list)}")
check(wts["by_confidence"] == {"高": 0, "中": 2, "低": 3}, f"water by_confidence 不一致: {wts['by_confidence']}")
check(wts["by_kind"] == {"川": 2, "水路": 2, "泉池": 1}, f"water by_kind 不一致: {wts['by_kind']}")
check([w["name"] for w in water_list] == ["洛水", "穀水", "陽渠", "張方溝", "翟泉（蒼龍海）"], f"water 顔ぶれが一致しない: {[w['name'] for w in water_list]}")
check(len(set(w["id"] for w in water_list)) == 5, "water: id重複")
for w in water_list:
    lab = f"water {w['id']}({w['name']})"
    check(w["confidence"] in ("高", "中", "低"), f"{lab}: confidence不正")
    check(bool(w["basis"]) and bool(w["note"]), f"{lab}: basis/note 空")
    g = w["geometry"]
    check(g["type"] in ("polyline", "ellipse"), f"{lab}: geometry.type 不正")
    if g["type"] == "polyline":
        check(len(g["points"]) >= 2, f"{lab}: points不足")
        for p in g["points"]:
            check(ve["x0"] <= p[0] <= ve["x1"] and ve["y0"] <= p[1] <= ve["y1"], f"{lab}: 点が view_extent 外")
        check(w["length_m"] is not None and w["length_m"] > 0, f"{lab}: length_m 不正")
    else:
        check(g["rx"] > 0 and g["ry"] > 0, f"{lab}: ellipse 半径不正")
        check(abs(g["cx"] - 1000.0) < 1e-6 and abs(g["cy"] + 1700.0) < 1e-6, f"{lab}: 翟泉の模式中心が想定外")
    check(len(w["source_refs"]) >= 1, f"{lab}: source_refs が空")
    for r in w["source_refs"]:
        check(quote_ok(r["volume"], r["row"], r["source_text"]), f"{lab}: source_text が原文に無い")
        check(r["link"] == f"../和訳/{r['volume']}.html#row-{r['row']}", f"{lab}: source_ref link 不一致")
check([w for w in water_list if w["id"] == "water-zhaiqiang"][0]["aliases"] == ["蒼龍海"], "翟泉の別名が蒼龍海でない")
# 原文に無い街路名（銅駝街）は施設・里坊・区域の名称には使われていないこと
all_names = [x["name"] for x in streets_list] + [x["name"] for x in places] + [x["name"] for x in areas] + [x["name"] for x in fj["fang"]]
check(not any("銅駝街" in n for n in all_names), "名称に原文に無い通称「銅駝街」が使われている")

# UI/SEO（index.html・guide.html）
og_image = (ROOT / "assets" / "ogp.png").read_bytes()
check(og_image[:8] == b"\x89PNG\r\n\x1a\n", "assets/ogp.png がPNGでない")
if og_image[:8] == b"\x89PNG\r\n\x1a\n":
    wpx = int.from_bytes(og_image[16:20], "big"); hpx = int.from_bytes(og_image[20:24], "big")
    check((wpx, hpx) == (1200, 630), f"assets/ogp.png が1200×630でない: {wpx}×{hpx}")
    check(len(og_image) > 20000, "assets/ogp.png が小さすぎる")

BASE_INDEX = "https://aki-asahi.com/hobby/史書/洛陽伽藍記/map/index.html"
BASE_GUIDE = "https://aki-asahi.com/hobby/史書/洛陽伽藍記/map/guide.html"
BASE_OGP = "https://aki-asahi.com/hobby/史書/洛陽伽藍記/map/assets/ogp.png"
gh = (ROOT / "guide.html").read_text(encoding="utf-8") if (ROOT / "guide.html").is_file() else ""
lic = (ROOT / "LICENSE").read_text(encoding="utf-8") if (ROOT / "LICENSE").is_file() else ""

def check_seo(doc: str, label: str, canonical: str, page_title: str):
    for tok in ['rel="canonical"', f'href="{canonical}"', 'property="og:type"', 'property="og:title"', 'property="og:description"',
                'property="og:url"', f'property="og:url" content="{canonical}"', 'property="og:image"', f'content="{BASE_OGP}"',
                'property="og:image:width" content="1200"', 'property="og:image:height" content="630"', 'name="twitter:card" content="summary_large_image"',
                'name="twitter:title"', 'name="twitter:image"', 'name="theme-color"', 'rel="icon"', 'assets/favicon.svg', '<noscript>']:
        check(tok in doc, f"{label} に SEO/OGP 要素が無い: {tok}")
    check(f'<link rel="canonical" href="{canonical}">' in doc, f"{label} の canonical が想定外")
    check(page_title in doc, f"{label} の title に「{page_title}」が無い")

check_seo(ih, "index.html", BASE_INDEX, "洛陽ミクロGIS")
check_seo(gh, "guide.html", BASE_GUIDE, "はじめに・使い方ガイド")
for tok in ['href="guide.html"', 'href="guide.html#sources"', 'href="../和訳/index.html"', 'href="../../史書.html"', 'js/public_data/']:
    check(tok in ih, f"index.html に必要なリンク/パスが無い: {tok}")
for tok in ['href="index.html"', 'href="../和訳/index.html"', 'href="../../史書.html"', 'href="LICENSE"', 'href="css/guide.css"',
            'assets/screenshots/phase3_overview.png', '原文に無い用語', '銅駝街', '皇城', '模式図', '不在數限',
            '区域13', '里坊45', '施設180', '配置163', '未配置3', '郭外14', '人物逸話24', '主要街路15', '水系5']:
    check(tok in gh, f"guide.html に必要な記載/リンクが無い: {tok}")
for tok in ["MIT License", "洛陽伽藍記", "Wikisource", "CC BY-SA", "../和訳/", "search_norm.js", "assets/ogp.png", "FTP", "data/", "scripts/"]:
    check(tok in lic, f"LICENSE に {tok} が無い")
# 認証情報の直書きが無いこと（環境変数方式のみ）
for f in ["scripts/ftp_upload.py", ".gitignore"]:
    txt = (ROOT / f).read_text(encoding="utf-8")
    check("FTP_PASS" not in txt or "environ" in txt, f"{f}: FTP_PASS の扱いが環境変数方式でない")
for f in ["scripts/ftp_upload.py", "README.md", ".gitignore", "guide.html", "index.html"]:
    txt = (ROOT / f).read_text(encoding="utf-8")
    check(not re.search(r"FTP_PASS\s*=\s*['\"][^'\"]+['\"]", txt), f"{f}: FTP_PASS が直書きされている")
    check(not re.search(r"FTP_(USER|HOST)\s*=\s*['\"][^'\"]+['\"]", txt), f"{f}: FTP認証情報が直書きされている")

# 公開データ・FTP ホワイトリスト（dry-run）
js_txt = (ROOT / "js" / "app.js").read_text(encoding="utf-8")
check("fetch('js/public_data/areas.json'" in js_txt and "fetch('js/public_data/water.json'" in js_txt, "app.js の fetch が js/public_data を参照していない")
check("fetch('data/" not in js_txt, "app.js に公開されない data/ への fetch が残っている")
ftp = subprocess.run([sys.executable, "-X", "utf8", str(ROOT / "scripts" / "ftp_upload.py"), "--dry-run"],
                     capture_output=True, text=True, encoding="utf-8", errors="replace")
ftp_out = (ftp.stdout or "")
check(ftp.returncode == 0, f"ftp_upload.py --dry-run 失敗: {ftp_out + (ftp.stderr or '')}")
check("[DRY-RUN] Target: /public_html/hobby/史書/洛陽伽藍記/map" in ftp_out, "FTP dry-run の宛先が想定外")
uploaded = re.findall(r"\[UPLOAD\] (\S+) \(", ftp_out)
expected_ftp = set([
    "index.html", "guide.html", "LICENSE", "css/style.css", "css/guide.css", "js/app.js", "js/search_norm.js",
    "assets/favicon.svg", "assets/ogp.png",
    "assets/screenshots/phase1_overview.png", "assets/screenshots/phase2_overview.png", "assets/screenshots/phase2_facility_card.png",
    "assets/screenshots/phase3_overview.png", "assets/screenshots/phase3_guide.png",
] + [f"js/public_data/{n}" for n in ["areas.json", "fang.json", "places.json", "episodes.json", "streets.json", "water.json", "tang.json", "tang_facilities.json", "tang_henanzhi.json", "era_layers.json", "era_hanwei.json"]])
check(set(uploaded) == expected_ftp, f"FTPホワイトリストの一覧が想定と一致しない: 差分={sorted(set(uploaded) ^ expected_ftp)}")
check(len(uploaded) == len(expected_ftp) == 25, f"FTP対象ファイル数が25でない: {len(uploaded)}")
for u in uploaded:
    check(not (u.startswith("data/") or u.startswith("scripts/") or u.startswith("../") or u in ("README.md", "TASKS.md", "AGENTS.md", "DESIGN.md") or "/." in u), f"FTP対象に公開してはいけないファイルが含まれる: {u}")
    check((ROOT / u).is_file(), f"FTP対象ファイルが実在しない: {u}")
check(not any(u.startswith("data/") or u.startswith("scripts/") for u in uploaded), "FTP対象に data/ scripts/ が含まれる")
check(len(re.findall(r"\[UPLOAD\]", ftp_out)) == len(expected_ftp), "dry-run の [UPLOAD] 行数が想定と異なる")

# README・報告書・スクリーンショット（Phase 3）
for s in ["Phase 3", "T3-1", "T3-2", "T3-3", "guide.html", "LICENSE", "OGP", "canonical", "FTP", "dry-run", "js/public_data",
          "街路15", "水系5", "phase3_overview.png", "phase3_guide.png", "assets/ogp.png", "scripts/build_public.py",
          "scripts/ftp_upload.py", "scripts/generate_linear.py", "23ファイル"]:
    check(s in readme, f"README.md に Phase 3 の記載が無い: {s}")
for s in ["Phase 3", "T3-1", "T3-2", "T3-3", "街路15", "水系5", "銅駝街", "guide.html", "FTP"]:
    check(s in report, f"data/volumes.md に Phase 3 の記載が無い: {s}")
for name in ["phase3_overview.png", "phase3_guide.png"]:
    sp = ROOT / "assets" / "screenshots" / name
    if sp.is_file():
        b = sp.read_bytes()
        check(b[:8] == b"\x89PNG\r\n\x1a\n" and len(b) > 20000, f"{name} がPNGでないか小さすぎる: {len(b)} bytes")
# 旧数値・旧状態の残存チェック
for txt_name, txt in (("README.md", readme), ("data/volumes.md", report)):
    for old in ["3,655", "1,898チェック", "1,722チェック"]:
        check(old not in txt, f"{txt_name} に旧数値 {old} が残っている")
check("Phase 3（T3-1〜T3-3）ローカル実装・検証中" not in readme, "README.md の状態が Phase 3 未完了のまま")

# ---------- 10. Issue #5 回帰チェック（クリックで情報カードが出ない不具合） ----------
after_p3 = checks
js5 = (ROOT / "js" / "app.js").read_text(encoding="utf-8")
pd = re.search(r"els\.svg\.addEventListener\('pointerdown',(.*?)els\.svg\.addEventListener\('pointermove'", js5, re.S)
check(pd is not None, "Issue #5: app.js の pointerdown ハンドラが見つからない")
if pd:
    check("setPointerCapture" not in pd.group(1), "Issue #5: pointerdown で即時に setPointerCapture している（click の target を奪う）")
    check("dragging" not in pd.group(1), "Issue #5: pointerdown で即時に dragging クラスを付けている")
pm = re.search(r"els\.svg\.addEventListener\('pointermove',(.*?)function (?:endDrag|endPointer)", js5, re.S)
check(pm is not None, "Issue #5: app.js の pointermove ハンドラが見つからない")
if pm:
    body = pm.group(1)
    check("setPointerCapture" in body, "Issue #5: ドラッグ開始時に setPointerCapture していない")
    check(body.find("> 3") != -1 and body.find("> 3") < body.find("setPointerCapture"), "Issue #5: 移動量3px超の判定より前に setPointerCapture している")
    check("dragging" in body, "Issue #5: ドラッグ開始時に dragging クラスを付けていない")
# ピンチズーム用のsetPointerCapture（startPinch内）とドラッグ開始用の2か所のみ。pointerdown即時キャプチャは禁止のまま。
check(js5.count("setPointerCapture") == 2, f"Issue #5: setPointerCapture の呼び出しが2か所（ドラッグ開始＋ピンチ開始）でない（{js5.count('setPointerCapture')}）")
pinch_def = re.search(r"function startPinch\(\)(.*?)function updatePinch", js5, re.S)
check(pinch_def is not None and "setPointerCapture" in pinch_def.group(1), "ピンチ開始時に setPointerCapture していない")
check("if (state.suppressClick)" in js5, "Issue #5: ドラッグ直後の click を抑止する suppressClick 判定が無い")
check("setTimeout(function () { state.suppressClick = false; state.moved = false; }, 0);" in js5, "Issue #5: suppressClick の次タスク解除が無い")
check("hasPointerCapture" in js5 and "releasePointerCapture" in js5, "Issue #5: ドラッグ終了時の releasePointerCapture が無い")
check("closest('[data-type]')" in js5, "Issue #5: click の [data-type] 委譲判定が無い")
check("els.svg.classList.add('dragging');" in (pm.group(1) if pm else ""), "Issue #5: dragging クラスがドラッグ開始時に付かない")
shot5 = ROOT / "docs" / "issue5_facility_card.png"
if shot5.is_file():
    b = shot5.read_bytes()
    check(b[:8] == b"\x89PNG\r\n\x1a\n" and len(b) > 20000, "docs/issue5_facility_card.png がPNGでないか小さすぎる")

after_i5 = checks

# ---------- 11. Issue #6 唐洛陽レイヤー（『唐兩京城坊考』巻五） ----------
TANG = ROOT.parent.parent / "唐兩京城坊考"
t6_required = [
    "data/tang_spec.json", "scripts/generate_tang.py", "data/tang.json", "js/public_data/tang.json",
    "docs/issue6_tang_layer.png", "docs/issue6_tang_ward_card.png",
]
for f in t6_required:
    check((ROOT / f).is_file(), f"Issue #6 必須ファイルが無い: {f}")

tg = subprocess.run([sys.executable, "-X", "utf8", str(ROOT / "scripts" / "generate_tang.py"), "--check"],
                    capture_output=True, text=True, encoding="utf-8", errors="replace")
check(tg.returncode == 0, f"generate_tang.py --check 失敗: {(tg.stdout or '') + (tg.stderr or '')}")
bp6 = subprocess.run([sys.executable, "-X", "utf8", str(ROOT / "scripts" / "build_public.py"), "--check"],
                     capture_output=True, text=True, encoding="utf-8", errors="replace")
check(bp6.returncode == 0, f"build_public.py --check（唐追加後）失敗: {(bp6.stdout or '') + (bp6.stderr or '')}")
check((ROOT / "data" / "tang.json").read_bytes() == (ROOT / "js" / "public_data" / "tang.json").read_bytes(), "js/public_data/tang.json が data/tang.json とバイト一致しない")

tj = load(ROOT / "data" / "tang.json")
tsum = tj["summary"]
for k, v in [("fang_records", 108), ("fang_placed", 107), ("fang_alias_unplaced", 1), ("markets_total", 3),
             ("areas_total", 6), ("linears_total", 2), ("columns_total", 20), ("placed_cells", 110),
             ("by_confidence", {"高": 0, "中": 0, "低": 108}), ("gaps_difference", 5), ("gap_items", 6),
             ("missing_fangs", 6), ("name_notes", 3), ("gates_total", 8), ("crosswalk_items", 1)]:
    check(tsum.get(k) == v, f"tang.json summary {k} が想定外: {tsum.get(k)} != {v}")
check(tj["generator"] == "scripts/generate_tang.py", "tang.json generator 不正")
check(tj["source"]["work"] == "唐兩京城坊考" and tj["source"]["author"] == "清・徐松" and "卷五" in tj["source"]["volume"], f"tang.json source 基本情報が不正: {tj['source']}")
check("清・徐松の考証" in tj["source"]["source_layer_label"], "tang.json source_layer_label に「清・徐松の考証」が無い")
check(tj["source"]["link_base"] == "../../唐兩京城坊考/index.html", f"tang.json link_base が想定外: {tj['source']['link_base']}")
check(tj["source"]["material"] == "../../唐兩京城坊考/解説/洛陽唐レイヤー材料.json" and "北魏参考対応" in tj["source"]["crosswalk"], "tang.json 材料パスが想定外")
cs6 = tj["coordinate_system"]
check("定鼎門街" in cs6["origin"] and "洛水" in cs6["origin"], f"唐レイヤー原点が定鼎門街×洛水でない: {cs6['origin']}")
check(cs6["confidence"] == "低" and "模式" in cs6["mode"], "唐レイヤーの確度/模式表記が不正")
check(cs6["x"].startswith("東") and cs6["y"].startswith("南"), "唐レイヤーの座標軸が x東・y南でない")
check(abs(cs6["cell_m"] - 441.0) < 1e-6 and abs(cs6["pitch_x_m"] - 500.0) < 1e-6 and abs(cs6["pitch_y_m"] - 480.0) < 1e-6, "唐レイヤーの模式セル寸法が想定外")
check(cs6["origin"] != fs["coordinate_system"]["origin"], "唐レイヤーが北魏と同じ原点を名乗っている（独自座標系でない）")
t_ext = tj["extent"]
check(t_ext["x0"] < t_ext["x1"] and t_ext["y0"] < t_ext["y1"], "tang.json extent 不正")

# 材料・原文・和訳アンカーとの照合（親フォルダは読み取り専用）
tm6 = load(TANG / "解説" / "洛陽唐レイヤー材料.json")
tx6 = load(TANG / "解説" / "北魏参考対応.json")
tht6 = load(TANG / "原文" / "行対応表.json")["rows"]
trow6 = {r["line_id"]: r for r in tht6}
tanchors6 = set(re.findall(r'id="(L\d+)"', (TANG / "和訳" / "index.html").read_text(encoding="utf-8-sig")))
check(len(tm6["fangs"]) == 108, f"唐材料の坊が108件でない: {len(tm6['fangs'])}")
check([f["name"] for f in tj["fangs"]] == [f["name"] for f in tm6["fangs"]], "tang.json の坊名・順序が材料と一致しない（原文表記を保持）")
check([m["name"] for m in tj["markets"]] == [m["name"] for m in tm6["markets"]] == ["南市", "西市", "北市"], f"tang.json の市が南市・西市・北市と一致しない: {[m['name'] for m in tj['markets']]}")
check([m["name"] for m in tj["markets"]] == ["南市", "西市", "北市"], "唐三市の顔ぶれが想定外")

def tang_ref_ok(ref_obj, lab):
    lid = ref_obj.get("ref", "")
    row = trow6.get(lid)
    check(row is not None, f"{lab}: 行ID {lid} が行対応表に無い")
    if row:
        check(row.get("volume") == "卷五", f"{lab}: {lid} が卷五でない")
        check(ref_obj.get("source_text") == row.get("text"), f"{lab}: {lid} の原文句が行対応表と不一致")
        check(ref_obj.get("source_layer") == row.get("source_layer"), f"{lab}: {lid} の source_layer が行対応表と不一致")
        check(ref_obj.get("volume") == "卷五", f"{lab}: {lid} の volume 表記が想定外")
        check(ref_obj.get("link") == f"../../唐兩京城坊考/index.html#{lid}", f"{lab}: {lid} のリンクが想定外 {ref_obj.get('link')}")
        check(lid in tanchors6, f"{lab}: 和訳ページにアンカー id=\"{lid}\" が無い")
        check(ref_obj.get("source_layer") in ("徐松原文", "張穆校補", "程鴻詔校補記"), f"{lab}: {lid} の source_layer 不正")

tang_ids = [x["id"] for x in tj["fangs"]] + [x["id"] for x in tj["markets"]] + [x["id"] for x in tj["areas"]] + [x["id"] for x in tj["linears"]]
check(len(tang_ids) == len(set(tang_ids)), "tang.json: id重複")
tang_placed = []
for f in tj["fangs"]:
    lab = f"tang.json {f['id']}({f['name']})"
    check(f["category"] == "fang", f"{lab}: category 不正")
    check(f["confidence"] == "低", f"{lab}: confidence が低でない")
    check("清・徐松の考証" in f["source_layer"], f"{lab}: source_layer に清・徐松の考証が無い")
    check(bool(f["basis"]) and "要確認" in f["basis"], f"{lab}: basis に要確認が無い")
    check("要確認" in f["note"], f"{lab}: note に要確認が無い")
    check(len(f["source_refs"]) >= 1, f"{lab}: source_refs が空")
    for r in f["source_refs"]:
        tang_ref_ok(r, lab)
    if f["source_refs"]:
        check(f["source_text"] == f["source_refs"][0]["source_text"], f"{lab}: source_text が先頭 ref と不一致")
        check(f["link"] == f["source_refs"][0]["link"], f"{lab}: link が先頭 ref と不一致")
    if f["rect"]:
        check(f["status"] == "配置", f"{lab}: rect ありだが status が配置でない")
        rr = f["rect"]
        check(abs(rr["w"] - 441.0) < 1e-6 and abs(rr["h"] - 441.0) < 1e-6, f"{lab}: 模式セルが441m四方でない")
        check(t_ext["x0"] <= rr["x"] and rr["x"] + rr["w"] <= t_ext["x1"] and t_ext["y0"] <= rr["y"] and rr["y"] + rr["h"] <= t_ext["y1"], f"{lab}: rect が extent 外")
        check(abs(f["center"][0] - (rr["x"] + rr["w"] / 2)) < 0.11 and abs(f["center"][1] - (rr["y"] + rr["h"] / 2)) < 0.11, f"{lab}: center 不一致")
        check(bool(f["position_text"]) and "模式" in f["position_text"], f"{lab}: position_text に模式表記が無い")
        tang_placed.append((f["name"], rr))
    else:
        check(f["name"] == "本固本坊" and f["status"].startswith("参考"), f"{lab}: 未配置は本固本坊（参考）のみのはず")
        check("西市" in f["basis"] and "要確認" in f["basis"], f"{lab}: 本固本坊の西市旧名・要確認注記が無い")
check(len(tang_placed) == 107, f"唐レイヤー配置済み坊が107でない: {len(tang_placed)}")
check([f["name"] for f in tj["fangs"] if not f["rect"]] == ["本固本坊"], "未配置の唐坊が本固本坊のみでない")
check(len(tj["crosswalk"]) == 1 and tj["crosswalk"][0]["tang_name"] == "歸德坊" and tj["crosswalk"][0]["beiwei_id"] == "fang-024", f"北魏参考対応が想定外: {tj['crosswalk']}")
check(tx6["count"] == 1 and tx6["same_name_candidates"][0]["tang_name"] == "歸德坊" and tx6["same_name_candidates"][0]["beiwei_id"] == "fang-024", "親フォルダの北魏参考対応と不一致")
for xw in tj["crosswalk"]:
    check(xw["confidence"] == "低" and "要確認" in xw["note"] and "参考対応" in xw["relation"], f"北魏参考対応 {xw['tang_name']}: 確度低・要確認・参考対応の注記が無い")
    check(xw["beiwei_id"] in [f["id"] for f in fj["fang"]], f"北魏参考対応 {xw['tang_name']}: beiwei_id が北魏里坊に無い")

for m in tj["markets"]:
    lab = f"tang.json {m['id']}({m['name']})"
    check(m["category"] == "market" and m["confidence"] == "低", f"{lab}: 種別/確度不正")
    check("清・徐松の考証" in m["source_layer"], f"{lab}: source_layer に清・徐松の考証が無い")
    check("要確認" in (m["basis"] + m["note"]), f"{lab}: 要確認が無い")
    check(len(m["source_refs"]) >= 1, f"{lab}: source_refs が空")
    for r in m["source_refs"]:
        tang_ref_ok(r, lab)
    rr = m["rect"]
    check(abs(rr["w"] - 441.0) < 1e-6 and abs(rr["h"] - 441.0) < 1e-6, f"{lab}: 模式セルが441m四方でない")
    check(t_ext["x0"] <= rr["x"] and rr["x"] + rr["w"] <= t_ext["x1"] and t_ext["y0"] <= rr["y"] <= t_ext["y1"] and rr["y"] + rr["h"] <= t_ext["y1"], f"{lab}: rect が extent 外")
    tang_placed.append((m["name"], rr))
check(len(tang_placed) == 110, f"唐レイヤー配置セル（坊107＋市3）が110でない: {len(tang_placed)}")
for i in range(len(tang_placed)):
    for j in range(i + 1, len(tang_placed)):
        n1, a = tang_placed[i]
        n2, b = tang_placed[j]
        ov = not (a["x"] + a["w"] <= b["x"] + 1e-6 or b["x"] + b["w"] <= a["x"] + 1e-6 or a["y"] + a["h"] <= b["y"] + 1e-6 or b["y"] + b["h"] <= a["y"] + 1e-6)
        check(not ov, f"唐レイヤーの矩形が重なる: {n1} と {n2}")

for a in tj["areas"]:
    lab = f"tang.json {a['id']}({a['name']})"
    check(a["category"] == "area" and a["confidence"] == "低", f"{lab}: 種別/確度不正")
    check("清・徐松の考証" in a["source_layer"], f"{lab}: source_layer に清・徐松の考証が無い")
    check("要確認" in a["basis"] + a["note"], f"{lab}: 要確認が無い")
    check(len(a["source_refs"]) >= 1, f"{lab}: source_refs が空")
    for r in a["source_refs"]:
        tang_ref_ok(r, lab)
    rr = a["rect"]
    check(t_ext["x0"] <= rr["x"] and rr["x"] + rr["w"] <= t_ext["x1"] and t_ext["y0"] <= rr["y"] and rr["y"] + rr["h"] <= t_ext["y1"], f"{lab}: rect が extent 外")
for w in tj["linears"]:
    lab = f"tang.json {w['id']}({w['name']})"
    check(w["category"] == "linear" and w["confidence"] == "低", f"{lab}: 種別/確度不正")
    check("清・徐松の考証" in w["source_layer"], f"{lab}: source_layer に清・徐松の考証が無い")
    check("要確認" in w["basis"] + w["note"], f"{lab}: 要確認が無い")
    check(len(w["source_refs"]) >= 1, f"{lab}: source_refs が空")
    for r in w["source_refs"]:
        tang_ref_ok(r, lab)
check([w["name"] for w in tj["linears"]] == ["洛水（原文表記「雒水」）", "定鼎門街（定鼎街）"], f"唐レイヤーの線状が洛水・定鼎門街でない: {[w['name'] for w in tj['linears']]}")
check([g["name"] for g in tj["gates"]] == ["定鼎門", "長夏門", "厚載門", "上東門", "建春門", "永通門", "安喜門", "徽安門"], f"唐レイヤーの城門が想定外: {[g['name'] for g in tj['gates']]}")

# 列と差分（本文113坊＋3市／材料108坊、差5件の整合）
check(len(tj["columns"]) == 20 and sum(c["expected_fangs"] for c in tj["columns"]) == 113, f"唐レイヤー列の期待坊数合計が113でない: {sum(c['expected_fangs'] for c in tj['columns'])}")
check(sum(c["extracted_fangs"] for c in tj["columns"]) == 107, f"唐レイヤー列の抽出坊数合計が107でない: {sum(c['extracted_fangs'] for c in tj['columns'])}")
check(sum(c["gap"] for c in tj["columns"]) == 6, f"唐レイヤー列の欠落合計が6でない: {sum(c['gap'] for c in tj['columns'])}")
g6 = tj["gaps"]
check(g6["text_total_fangs"] == 113 and g6["material_fangs"] == 108 and g6["difference"] == 5, "唐レイヤー差5件（113坊/108坊）が未記録")
check("113" in g6["headline"] and "108" in g6["headline"] and "要確認" in g6["headline"], "唐レイヤー差5件の見出しに件数・要確認が無い")
rec6 = g6["reconciliation"]
check(rec6.get("material_entries") == 108 and rec6.get("material_alias_entries") == 1 and rec6.get("material_placed_fangs") == 107 and rec6.get("missing_fangs") == 6, f"差5件の件数整合が不正: {rec6}")
check(rec6["material_placed_fangs"] + rec6["missing_fangs"] == rec6["text_total_fangs"] == 113, "唐レイヤー 配置107＋欠落6＝113 が不成立")
check(rec6["material_entries"] - rec6["text_total_fangs"] == -5, "材料108−本文113＝−5 が不成立")
check(len(g6["items"]) == 6 and [x["id"] for x in g6["items"]] == [f"gap-{i:02d}" for i in range(1, 7)], "唐レイヤー gap 項目が6件（gap-01〜06）でない")
for it in g6["items"]:
    check("要確認" in (it["title"] + it["note"]), f"唐レイヤー {it['id']}: 要確認が無い")
    check(len(it["source_refs"]) >= 1, f"唐レイヤー {it['id']}: source_refs が空")
    for r in it["source_refs"]:
        tang_ref_ok(r, f"tang gaps {it['id']}")
name_note_names = sorted(f["name"] for f in tj["fangs"] if f.get("name_note"))
check(name_note_names == sorted(["本固本坊", "崇改坊", "旌善口坊"]), f"坊名の要確認注記が想定3件でない: {name_note_names}")
for f in tj["fangs"]:
    if f.get("name_note"):
        check("要確認" in f["name_note"], f"tang.json {f['name']}: name_note に要確認が無い")
        check(f["name"] in f["name_note"] or f["name"] == "本固本坊", f"tang.json {f['name']}: name_note の対象表記が不明")

# UI 配線（唐レイヤー）
for tok in ['id="toggle-tang"', 'id="tang-legend"', 'id="tang-legend-note"', 'id="tang-gaps-btn"', '唐洛陽レイヤー', '清・徐松の考証',
            '独自座標系', '113坊', '差5件', '要確認', 'tang.json', '北魏参考対応', '北魏レイヤーとは直接重ねません']:
    check(tok in ih, f"index.html に Issue #6 要素 {tok} が無い")
for tok in [".tang-fang", ".tang-market", ".tang-fang-label", ".tang-crosswalk", ".tang-gaps-btn", ".sw-tang-fang", ".tang-layer-badge"]:
    check(tok in css, f"style.css に Issue #6 クラス {tok} が無い")
for tok in ["fetch('js/public_data/tang.json'", "renderTang", "updateTangLabels", "showTangFang", "showTangMarket", "showTangArea",
            "showTangLinear", "showTangGaps", "toggle-tang", "setLayer", "tang.json", "清・徐松の考証", "source_layer", "要確認",
            "tangCrosswalkHTML", "crosswalk", "独自座標系", "openWeiFang", "renderTangSearch", "tang-gaps-btn"]:
    check(tok in js, f"app.js に Issue #6 機能 {tok} が無い")
check("if (isTang) renderTang();" in js and "else render();" in js, "app.js が唐/北魏の排他切替（別座標系）になっていない")
check("fetch('data/" not in js, "app.js に公開されない data/ への fetch が残っている（Issue #6 後）")

# README・報告書・スクリーンショット（Issue #6）
for s in ["Issue #6", "唐洛陽レイヤー", "唐兩京城坊考", "清・徐松の考証", "坊108", "市3", "独自座標系", "差5件",
          "北魏参考対応", "source_layer", "js/public_data/tang.json", "21ファイル", "data/tang.json", "scripts/generate_tang.py",
          "docs/issue6_tang_layer.png", "docs/issue6_tang_ward_card.png", "北魏レイヤー", "方眼"]:
    check(s in readme, f"README.md に Issue #6 の記載が無い: {s}")
for s in ["Issue #6", "唐洛陽レイヤー", "唐兩京城坊考", "清・徐松の考証", "坊108", "市3", "差5件", "要確認"]:
    check(s in report, f"data/volumes.md に Issue #6 の記載が無い: {s}")
for name in ["issue6_tang_layer.png", "issue6_tang_ward_card.png"]:
    sp6 = ROOT / "docs" / name
    if sp6.is_file():
        b = sp6.read_bytes()
        check(b[:8] == b"\x89PNG\r\n\x1a\n" and len(b) > 20000, f"docs/{name} がPNGでないか小さすぎる: {len(b)} bytes")

after_i6 = checks

# ---------- 12. 追加改善: 序の洛陽城門13の可視化 ----------
gate13 = [p for p in places if p["kind"] == "門" and p["subtype"] == "城門"]
check(len(gate13) == 13, f"序の城門13件が13でない: {len(gate13)}")
inner_rect = amap["area-inner"]["rect"]
inner_left = inner_rect["x"]
inner_right = inner_rect["x"] + inner_rect["w"]
inner_top = inner_rect["y"]
inner_bottom = inner_rect["y"] + inner_rect["h"]
gate_east = [p["name"] for p in gate13 if abs(p["x"] - inner_right) < 0.05]
gate_south = [p["name"] for p in gate13 if abs(p["y"] - inner_bottom) < 0.05]
gate_west = [p["name"] for p in gate13 if abs(p["x"] - inner_left) < 0.05]
gate_north = [p["name"] for p in gate13 if abs(p["y"] - inner_top) < 0.05]
check(gate_east == ["建春門", "東陽門", "青陽門"], f"東面3門が想定外: {gate_east}")
check(gate_south == ["開陽門", "平昌門", "宣陽門", "津陽門"], f"南面4門が想定外: {gate_south}")
check(gate_west == ["西明門", "西陽門", "閶闔門（城門）", "承明門"], f"西面4門が想定外: {gate_west}")
check(gate_north == ["大夏門", "廣莫門"], f"北面2門が想定外: {gate_north}")
check(len(gate_east) == 3 and len(gate_south) == 4 and len(gate_west) == 4 and len(gate_north) == 2 and len(gate13) == 13, "城門13の面別内訳（東3・南4・西4・北2）が一致しない")
for p in gate13:
    lab = f"city gate {p['id']}({p['name']})"
    check(p["status"] == "配置" and p["confidence"] == "中", f"{lab}: 配置/確度中でない")
    check(p["volume"] == "序" and p["row"] in (8, 10, 12, 14, 16, 18, 20, 22, 24, 26, 28, 30, 32), f"{lab}: 序の行・rowが想定外")
    check(quote_ok(p["volume"], p["row"], p["source_text"]), f"{lab}: source_text が原文に無い")
    on_east = abs(p["x"] - inner_right) < 0.05 and inner_top <= p["y"] <= inner_bottom
    on_south = abs(p["y"] - inner_bottom) < 0.05 and inner_left <= p["x"] <= inner_right
    on_west = abs(p["x"] - inner_left) < 0.05 and inner_top <= p["y"] <= inner_bottom
    on_north = abs(p["y"] - inner_top) < 0.05 and inner_left <= p["x"] <= inner_right
    check(on_east or on_south or on_west or on_north, f"{lab}: 内城壁上の座標でない ({p['x']}, {p['y']})")
    check(p["area"] in ("内城（東壁）", "内城（南壁）", "内城（西壁）", "内城（北壁）"), f"{lab}: area が内城壁でない: {p['area']}")
check("城門13" in ih and "内城壁上" in ih and "外郭の門ではありません" in ih and "sw-gate" in ih, "index.html に城門13の表示・内城壁上/外郭の門ではない注記が無い")
for tok in [".city-gate", ".gate-label", ".gate-jamb", ".sw-gate"]:
    check(tok in css, f"style.css に城門表示クラス {tok} が無い")
for tok in ["city-gate", "gate-label", "gate-jamb", "gateSide", "gateFont", "全体表示でも名前が読めるよう城壁の外側へラベルを常時表示"]:
    check(tok in js, f"app.js に城門13の可視化機能 {tok} が無い")
check("洛陽城門13" in gh and "内城壁上" in gh, "guide.html に洛陽城門13の内城壁上注記が無い")
for tok in ["城門13", "内城壁上", "外郭の門ではありません", "docs/city_gates_overview.png"]:
    check(tok in readme, f"README.md に城門13の記載が無い: {tok}")
for tok in ["城門13", "内城壁上", "docs/city_gates_overview.png"]:
    check(tok in report, f"data/volumes.md に城門13の記載が無い: {tok}")
gate_shot = ROOT / "docs" / "city_gates_overview.png"
if gate_shot.is_file():
    b = gate_shot.read_bytes()
    check(b[:8] == b"\x89PNG\r\n\x1a\n" and len(b) > 20000, f"docs/city_gates_overview.png がPNGでないか小さすぎる: {len(b)} bytes")

after_gates = checks

# ---------- 13. 追加改善: 凡例・マーカー解説の折りたたみ ----------
check('id="legend" class="legend is-collapsed"' in ih, "index.html: 凡例が初期状態で折りたたまれていない")
check('id="map-controls"' in ih and 'id="legend-toggle"' in ih and 'id="toggle-tang"' in ih, "index.html: 折りたたみ操作バー・凡例ボタン・唐トグルが無い")
mc_match = re.search(r'<div id="map-controls".*?</div>', ih, re.S)
check(mc_match is not None and 'id="toggle-tang"' in mc_match.group(0), "index.html: 唐洛陽トグルが常時表示の操作バー内に無い")
check("凡例・マーカー" in ih and "凡例を閉じる" in js, "index.html/app.js: 凡例開閉ボタンのラベルが無い")
for tok in [".legend.is-collapsed", ".map-controls", ".legend-toggle"]:
    check(tok in css, f"style.css に凡例折りたたみクラス {tok} が無い")
for tok in ["setLegendOpen", "legend-toggle", "aria-expanded", "is-collapsed", "evt.key === 'Escape'", "legendToggle"]:
    check(tok in js, f"app.js に凡例折りたたみ機能 {tok} が無い")
for tok in ["凡例・マーカー", "折りたたまれて"]:
    check(tok in gh, f"guide.html に凡例折りたたみの記載が無い: {tok}")
for tok in ["凡例・マーカー", "折りたたみ", "docs/legend_collapsed_overview.png"]:
    check(tok in readme, f"README.md に凡例折りたたみの記載が無い: {tok}")
for tok in ["凡例・マーカー", "折りたたみ", "docs/legend_collapsed_overview.png"]:
    check(tok in report, f"data/volumes.md に凡例折りたたみの記載が無い: {tok}")
legend_shot = ROOT / "docs" / "legend_collapsed_overview.png"
check(legend_shot.is_file(), "docs/legend_collapsed_overview.png が無い")
if legend_shot.is_file():
    b = legend_shot.read_bytes()
    check(b[:8] == b"\x89PNG\r\n\x1a\n" and len(b) > 20000, f"docs/legend_collapsed_overview.png がPNGでないか小さすぎる: {len(b)} bytes")

after_legend = checks

# ---------- 14. 追加改善: 唐洛陽レイヤーの東面3門（上東門・建春門・永通門） ----------
tangs = tj["gates"]
check(len(tangs) == 8 and tsum.get("gates_total") == 8, f"唐レイヤーの城門が8門でない: {len(tangs)}")
te_gates = [g for g in tangs if g["side"] == "east"]
check([g["name"] for g in te_gates] == ["上東門", "建春門", "永通門"], f"唐洛陽の東面3門が想定外: {[g['name'] for g in te_gates]}")
check([g["name"] for g in tangs if g["side"] == "south"] == ["定鼎門", "長夏門", "厚載門"], f"唐洛陽の南面3門が想定外: {[g['name'] for g in tangs if g['side']=='south']}")
check([g["name"] for g in tangs if g["side"] == "north"] == ["安喜門", "徽安門"], f"唐洛陽の北面2門が想定外: {[g['name'] for g in tangs if g['side']=='north']}")
tw = tj["outer"]
outer_right = tw["x"] + tw["w"]
outer_bottom = tw["y"] + tw["h"]
for g in tangs:
    lab = f"tang gate {g['name']}"
    check(g["side"] in ("south", "east", "north"), f"{lab}: side 不正 {g.get('side')}")
    if g["side"] == "east":
        check(abs(g["x"] - outer_right) < 1e-6, f"{lab}: 東壁 x={outer_right} にない: {g['x']}")
        check(tw["y"] <= g["y"] <= outer_bottom, f"{lab}: y が外郭範囲外: {g['y']}")
    elif g["side"] == "south":
        check(abs(g["y"] - outer_bottom) < 1e-6, f"{lab}: 南壁 y={outer_bottom} にない: {g['y']}")
    else:
        check(abs(g["y"] - tw["y"]) < 1e-6, f"{lab}: 北壁 y={tw['y']} にない: {g['y']}")
    check(t_ext["y0"] <= g["y"] <= t_ext["y1"], f"{lab}: extent 外")
    check("模式" in g["note"], f"{lab}: note に模式表記が無い")
    check(len(g.get("source_refs", [])) >= 1, f"{lab}: source_refs が空")
    for r in g.get("source_refs", []):
        tang_ref_ok(r, lab)
    if g.get("source_refs"):
        check(g["source_text"] == g["source_refs"][0]["source_text"] and g["link"] == g["source_refs"][0]["link"], f"{lab}: source_text/link が先頭 ref と不一致")
te_y = [g["y"] for g in te_gates]
check(te_y[0] < te_y[1] < te_y[2], f"東面3門の南北順が上東門→建春門→永通門でない: {te_y}")
yongtong = [g for g in tangs if g["name"] == "永通門"][0]
check("永水通門" in yongtong["source_text"] and "永通門" in yongtong["note"] and "要確認" in yongtong["note"], "永通門の原文表記「永水通門」・永通門名・要確認注記が保持されていない")
check("南3・東3・北2" in ih, "index.html に唐洛陽の門（南3・東3・北2）の凡例が無い")
check("gate.side === 'east'" in js and "tang-gate-mark" in js, "app.js に唐東面門の描画分岐が無い")
for tok in ["上東門", "建春門", "永通門", "南3"]:
    check(tok in gh, f"guide.html に唐洛陽の東面3門の記載が無い: {tok}")
for tok in ["上東門", "建春門", "永通門", "docs/tang_east_gates.png"]:
    check(tok in readme, f"README.md に唐洛陽の東面3門の記載が無い: {tok}")
for tok in ["上東門", "建春門", "永通門", "docs/tang_east_gates.png"]:
    check(tok in report, f"data/volumes.md に唐洛陽の東面3門の記載が無い: {tok}")
te_shot = ROOT / "docs" / "tang_east_gates.png"
check(te_shot.is_file(), "docs/tang_east_gates.png が無い")
if te_shot.is_file():
    b = te_shot.read_bytes()
    check(b[:8] == b"\x89PNG\r\n\x1a\n" and len(b) > 20000, f"docs/tang_east_gates.png がPNGでないか小さすぎる: {len(b)} bytes")

after_tang_east = checks

# ---------- 15. Issue #7 唐洛陽レイヤーへの施設マーカー追加 ----------
t7_required = [
    "data/tang_facilities_spec.json", "scripts/generate_tang_facilities.py",
    "data/tang_facilities.json", "js/public_data/tang_facilities.json",
    "docs/issue7_tang_facilities_overview.png", "docs/issue7_tang_facility_card.png",
]
for f in t7_required:
    check((ROOT / f).is_file(), f"Issue #7 必須ファイルが無い: {f}")
tg7 = subprocess.run([sys.executable, "-X", "utf8", str(ROOT / "scripts" / "generate_tang_facilities.py"), "--check"],
                     capture_output=True, text=True, encoding="utf-8", errors="replace")
check(tg7.returncode == 0, f"generate_tang_facilities.py --check 失敗: {(tg7.stdout or '') + (tg7.stderr or '')}")
bp7 = subprocess.run([sys.executable, "-X", "utf8", str(ROOT / "scripts" / "build_public.py"), "--check"],
                     capture_output=True, text=True, encoding="utf-8", errors="replace")
check(bp7.returncode == 0, f"build_public.py --check（Issue #7 後）失敗: {(bp7.stdout or '') + (bp7.stderr or '')}")
check((ROOT / "data" / "tang_facilities.json").read_bytes() == (ROOT / "js" / "public_data" / "tang_facilities.json").read_bytes(), "js/public_data/tang_facilities.json が data/tang_facilities.json とバイト一致しない")

tfj = load(ROOT / "data" / "tang_facilities.json")
tfsum = tfj["summary"]
check(tfj["generator"] == "scripts/generate_tang_facilities.py", "tang_facilities.json generator 不正")
check("清・徐松の考証" in tfj["source"]["source_layer_label"] and "巻五" in tfj["source"]["source_layer_label"], "tang_facilities.json source_layer_label が不正")
check(tfj["source"]["link_base"] == "../../唐兩京城坊考/index.html", "tang_facilities.json link_base が不正")
tf_expect = {
    "total": 541, "source_categories": {"寺観": 50, "邸宅官署": 491},
    "placed": 491, "unplaced": 50, "by_status": {"配置": 491, "未配置": 50},
    "by_kind": {"寺": 17, "観": 14, "宮殿": 93, "官署": 62, "邸宅": 208, "池園": 19, "門": 98, "礼制": 8, "橋": 11, "その他": 11},
    "placed_by_kind": {"寺": 17, "観": 14, "宮殿": 93, "官署": 61, "邸宅": 208, "池園": 15, "門": 71, "礼制": 8, "橋": 4, "その他": 0},
    "by_confidence": {"高": 3, "中": 8, "低": 530},
    "placed_by_confidence": {"高": 3, "中": 8, "低": 480},
    "high_confidence": 3, "unplaced_total": 50,
}
for k, v in tf_expect.items():
    check(tfsum.get(k) == v, f"tang_facilities.json summary {k} が想定外: {tfsum.get(k)} != {v}")
tf_kinds = [k["id"] for k in tfj["kinds"]]
check(tf_kinds == ["寺", "観", "宮殿", "官署", "邸宅", "池園", "門", "礼制", "橋", "その他"], f"tang_facilities.json kinds 順序が不正: {tf_kinds}")
check(sum(tfsum["by_kind"].values()) == 541 and sum(tfsum["placed_by_kind"].values()) == 491, "by_kind/placed_by_kind 合計が541/491でない")

tmat7 = load(TANG / "解説" / "抽出_卷五.json")
titems = {x["id"]: x for x in tmat7["items"] if x.get("category") in ("寺観", "邸宅官署")}
check(len(titems) == 541, f"抽出_卷五の寺観・邸宅官署が541件でない: {len(titems)}")
tff = tfj["facilities"]
check(len(tff) == 541 and len(set(x["id"] for x in tff)) == 541, f"tang_facilities facilities が541件・ID一意でない: {len(tff)}")
check([x["source_id"] for x in tff] == [x["id"] for x in tmat7["items"] if x.get("category") in ("寺観", "邸宅官署")], "tang_facilities の source_id 順序が抽出と一致しない")
fn_by_id = {f["id"]: f for f in tj["fangs"] if f.get("rect")}
area_by_id7 = {a["id"]: a for a in tj["areas"]}
high_ids7 = {"E0111", "E0546", "E0561"}
high_names7 = {"應天門", "福先寺", "刑部尚書白居易宅"}
for f in tff:
    sid = f["source_id"]
    lab = f"tang facility {f['id']}({f['name']})"
    x0 = titems.get(sid)
    check(x0 is not None, f"{lab}: 抽出に source_id が無い")
    if x0:
        check(f["raw_name"] == x0["name"], f"{lab}: raw_name が抽出と不一致")
        check(f["source_category"] == x0["category"], f"{lab}: source_category が抽出と不一致")
        check(f["description"] == x0.get("description", ""), f"{lab}: description が抽出と不一致")
        check([r["ref"] for r in f["source_refs"]] == x0.get("refs", []), f"{lab}: source_refs の行IDが抽出と不一致")
    check(bool(f["name"]) and bool(f["raw_name"]), f"{lab}: name/raw_name が空")
    check(f["kind"] in tf_kinds, f"{lab}: kind が不正 {f['kind']}")
    check(f["status"] in ("配置", "未配置"), f"{lab}: status が不正")
    check(f["confidence"] in ("高", "中", "低"), f"{lab}: confidence が不正")
    check(f["source_layer"] == tj["source"]["source_layer_label"], f"{lab}: source_layer が唐レイヤー表記でない")
    check("清・徐松の考証" in f["source_layer"] and f["requires_review"] is True, f"{lab}: 清・徐松の考証/requires_review が無い")
    check("要確認" in f["note"], f"{lab}: note に要確認が無い")
    check(len(f["source_refs"]) >= 1, f"{lab}: source_refs が空")
    for r in f["source_refs"]:
        tang_ref_ok(r, lab)
    if f["source_refs"]:
        check(f["source_text"] == f["source_refs"][0]["source_text"] and f["link"] == f["source_refs"][0]["link"], f"{lab}: source_text/link が先頭 ref と不一致")
    if f["confidence"] == "高":
        check(sid in high_ids7 and f["excavated"] is True, f"{lab}: 高確度が指定3件以外")
        check("発掘確認済み" in f["note"] and "要確認" in f["note"], f"{lab}: 高確度の注記が不足")
    else:
        check(f["excavated"] is False, f"{lab}: 高以外で excavated が true")
    if f["status"] == "配置":
        check(f["x"] is not None and f["y"] is not None and f["place_type"] in ("ward", "area"), f"{lab}: 配置なのに座標/place_typeが無い")
        check("模式" in f["position_text"], f"{lab}: position_text に模式表記が無い")
        if f["place_type"] == "ward":
            wf = fn_by_id.get(f["ward_id"])
            check(wf is not None, f"{lab}: ward_id が配置済み坊に無い {f['ward_id']}")
            if wf:
                rr = wf["rect"]
                check(rr["x"] - 0.02 <= f["x"] <= rr["x"] + rr["w"] + 0.02 and rr["y"] - 0.02 <= f["y"] <= rr["y"] + rr["h"] + 0.02, f"{lab}: 座標が坊 rect 外 ({f['x']},{f['y']})")
                check(f["ward_name"] == wf["name"], f"{lab}: ward_name が一致しない")
            if f["confidence"] == "中":
                check(bool(f.get("clue")), f"{lab}: 中確度なのに坊内相対表現 clue が無い")
            if sid not in high_ids7:
                check(f["confidence"] in ("中", "低"), f"{lab}: 坊内配置の確度が不正")
        else:
            aa = area_by_id7.get(f["area_id"])
            check(aa is not None, f"{lab}: area_id が既存区域に無い {f['area_id']}")
            if aa:
                rr = aa["rect"]
                check(rr["x"] - 0.02 <= f["x"] <= rr["x"] + rr["w"] + 0.02 and rr["y"] - 0.02 <= f["y"] <= rr["y"] + rr["h"] + 0.02, f"{lab}: 座標が区域 rect 外 ({f['x']},{f['y']})")
            check(f["confidence"] in ("高", "低"), f"{lab}: 区域内配置の確度が不正")
    else:
        check(f["x"] is None and f["y"] is None and f["place_type"] == "", f"{lab}: 未配置なのに座標/place_typeがある")
        check(bool(f["unplaced_reason"]) and "要確認" in f["unplaced_reason"], f"{lab}: 未配置理由に要確認が無い")
    if sid in high_ids7:
        check(f["status"] == "配置" and f["confidence"] == "高", f"{lab}: 指定の高確度施設が配置/高でない")
check({f["name"] for f in tff if f["confidence"] == "高"} == high_names7, f"高確度施設の顔ぶれが想定外: {[f['name'] for f in tff if f['confidence']=='高']}")
check(len(tfj["high_confidence"]) == 3 and {x["name"] for x in tfj["high_confidence"]} == high_names7, "high_confidence 一覧が想定3件と異なる")
high_loc = {f["name"]: f["location_name"] for f in tff if f["confidence"] == "高"}
check(high_loc.get("應天門") == "宮城（紫微城）" and high_loc.get("福先寺") == "廷福坊" and high_loc.get("刑部尚書白居易宅") == "履道坊", f"高確度施設の所属が想定外: {high_loc}")
check(len(tfj["unplaced"]) == 50 and len(tfsum.get("by_status", {})) == 2, "unplaced 一覧が50件でない")
check({x["id"] for x in tfj["unplaced"]} == {f["id"] for f in tff if f["status"] == "未配置"}, "unplaced 一覧と未配置施設が一致しない")
for u in tfj["unplaced"]:
    check(bool(u["reason"]) and bool(u["name"]) and u["kind"] in tf_kinds, f"unplaced {u['id']}: 理由/名称/種別が不正")
    for r in u.get("source_refs", []):
        tang_ref_ok(r, f"unplaced {u['id']}")
# 既存の唐確定値（坊108・市3・区域4・線状2・門8）は不変
check(tj["summary"]["fang_records"] == 108 and tj["summary"]["fang_placed"] == 107 and tj["summary"]["markets_total"] == 3, "Issue #7 で唐の既存確定値（坊108・市3）が変わった")
check(tj["summary"]["areas_total"] == 6 and tj["summary"]["linears_total"] == 2 and len(tj["gates"]) == 8, "唐の確定値（区域6・線状2・門8）が想定外")

for tok in ['id="tang-kind-legend"', 'id="tang-unplaced-btn"', '唐洛陽の施設マーカー', '唐兩京城坊考541', '河南志96', '637', '配置583', '未配置54', '應天門', '福先寺', '白居易宅', '明堂']:
    check(tok in ih, f"index.html に施設マーカー/河南志の要素 {tok} が無い")
for tok in [".tang-facility-marker", ".tang-facility-label", ".tang-legend-places"]:
    check(tok in css, f"style.css に Issue #7 クラス {tok} が無い")
for tok in ["fetch('js/public_data/tang_facilities.json'", "tangFacilities", "tangFacility", "tangMarkers", "updateTangFacilityVisibility",
            "showTangFacility", "showTangUnplaced", "focusTangFacility", "buildTangKindLegend", "tang-facility", "tang-unplaced-btn", "唐洛陽 施設"]:
    check(tok in js, f"app.js に Issue #7 機能 {tok} が無い")
for tok in ["Issue #7", "唐洛陽レイヤーへの施設マーカー", "抽出541", "配置416", "未配置125", "高3", "中8", "低530", "應天門", "福先寺", "白居易宅",
            "docs/issue7_tang_facilities_overview.png", "docs/issue7_tang_facility_card.png", "23ファイル", "5.75MB", "data/tang_facilities.json", "scripts/generate_tang_facilities.py"]:
    check(tok in readme, f"README.md に Issue #7 の記載が無い: {tok}")
for tok in ["Issue #7", "抽出541", "配置416", "未配置125", "高3", "中8", "低530", "應天門", "福先寺", "白居易宅", "docs/issue7_tang_facilities_overview.png", "docs/issue7_tang_facility_card.png"]:
    check(tok in report, f"data/volumes.md に Issue #7 の記載が無い: {tok}")
for tok in ["唐兩京城坊考541", "河南志追加96", "配置583", "未配置54", "高4", "應天門", "福先寺", "白居易宅", "明堂"]:
    check(tok in gh, f"guide.html に唐施設・河南志の記載が無い: {tok}")
for name in ["issue7_tang_facilities_overview.png", "issue7_tang_facility_card.png"]:
    sp7 = ROOT / "docs" / name
    check(sp7.is_file(), f"docs/{name} が無い")
    if sp7.is_file():
        b = sp7.read_bytes()
        check(b[:8] == b"\x89PNG\r\n\x1a\n" and len(b) > 20000, f"docs/{name} がPNGでないか小さすぎる: {len(b)} bytes")

after_issue7 = checks

# ---------- 16. Issue #8 唐レイヤー充実（河南志連携） ----------
HZ = ROOT.parent.parent / "河南志"
t8_required = [
    "data/tang_henanzhi_spec.json", "scripts/generate_tang_henanzhi.py",
    "data/tang_henanzhi.json", "js/public_data/tang_henanzhi.json",
    "docs/issue8_tang_overview.png", "docs/issue8_henanzhi_card.png",
]
for f in t8_required:
    check((ROOT / f).is_file(), f"Issue #8 必須ファイルが無い: {f}")
tg8 = subprocess.run([sys.executable, "-X", "utf8", str(ROOT / "scripts" / "generate_tang_henanzhi.py"), "--check"],
                     capture_output=True, text=True, encoding="utf-8", errors="replace")
check(tg8.returncode == 0, f"generate_tang_henanzhi.py --check 失敗: {(tg8.stdout or '') + (tg8.stderr or '')}")
bp8 = subprocess.run([sys.executable, "-X", "utf8", str(ROOT / "scripts" / "build_public.py"), "--check"],
                     capture_output=True, text=True, encoding="utf-8", errors="replace")
check(bp8.returncode == 0, f"build_public.py --check（Issue #8 後）失敗: {(bp8.stdout or '') + (bp8.stderr or '')}")
check((ROOT / "data" / "tang_henanzhi.json").read_bytes() == (ROOT / "js" / "public_data" / "tang_henanzhi.json").read_bytes(), "js/public_data/tang_henanzhi.json が data/tang_henanzhi.json とバイト一致しない")

hzj = load(ROOT / "data" / "tang_henanzhi.json")
hzsum = hzj["summary"]
check(hzj["generator"] == "scripts/generate_tang_henanzhi.py", "tang_henanzhi.json generator 不正")
check("元代重編本系統" in hzj["source"]["nature"] and "二次編纂" in hzj["source"]["nature"], "tang_henanzhi.json source nature に元代重編本系統・二次編纂が無い")
check("元代重編本系統" in hzj["source"]["source_layer_label"] and "二次編纂" in hzj["source"]["source_layer_label"], "tang_henanzhi.json source_layer_label が不正")
check(hzj["source"]["link_base"] == "../../河南志/index.html", "tang_henanzhi.json link_base が不正")
hz_expect = {
    "henanzhi_fang_total": 120, "fang_exact": 99, "fang_estimated": 5, "fang_unrecorded": 16,
    "tang_only_fangs": 4, "tang_fang_total": 108,
    "henanzhi_facility_total": 226, "facility_exact": 110, "facility_estimated": 10, "facility_unrecorded": 106,
    "fang_links": 104, "facility_link_gis_ids": 117, "facility_link_records": 120, "area_links": 5,
    "new_facilities_total": 96, "new_facilities_placed": 92, "new_facilities_unplaced": 4, "excluded_unrecorded": 10,
    "new_by_kind": {"寺": 1, "観": 2, "宮殿": 42, "官署": 10, "邸宅": 0, "池園": 3, "門": 29, "礼制": 0, "橋": 4, "その他": 5},
    "new_by_confidence": {"高": 1, "中": 0, "低": 95}, "new_areas_added": 2,
}
for k, v in hz_expect.items():
    check(hzsum.get(k) == v, f"tang_henanzhi.json summary {k} が想定外: {hzsum.get(k)} != {v}")

HZ = ROOT.parent.parent / "河南志"
hrows8 = load(HZ / "原文" / "行対応表.json")["rows"]
hrowmap8 = {r["line_id"]: r for r in hrows8}
hhtml8 = (HZ / "和訳" / "index.html").read_text(encoding="utf-8-sig")
hanchors8 = set(re.findall(r'id="(L\d+)"', hhtml8))
hz_label = hzj["source"]["source_layer_label"]

def hz_ref_ok8(r, lab):
    lid = r.get("ref", "")
    row = hrowmap8.get(lid)
    check(row is not None, f"{lab}: 河南志行ID {lid} が行対応表に無い")
    if row:
        check(r.get("source_text") == row.get("text"), f"{lab}: 河南志 {lid} の原文句が行対応表と不一致")
        check(r.get("section") == row.get("section"), f"{lab}: 河南志 {lid} の section が不一致")
    check(r.get("work_label") == "河南志", f"{lab}: 河南志 {lid} の work_label が無い")
    check(r.get("source_layer") == hz_label, f"{lab}: 河南志 {lid} の source_layer が不一致")
    check(r.get("link") == f"../../河南志/index.html#{lid}", f"{lab}: 河南志 {lid} のリンクが想定外 {r.get('link')}")
    check(lid in hanchors8, f"{lab}: 河南志 和訳ページにアンカー id=\"{lid}\" が無い")

# 唐区域6・新区域
check(tj["summary"]["areas_total"] == 6 and len(tj["areas"]) == 6, f"唐区域が6でない: {tj['summary']['areas_total']}")
area_ids8 = {a["id"]: a for a in tj["areas"]}
check("tang-area-joyu" in area_ids8 and area_ids8["tang-area-joyu"]["name"] == "上陽宮", "上陽宮区域が唐区域に無い")
check("tang-area-dongduyuan" in area_ids8 and area_ids8["tang-area-dongduyuan"]["name"] == "東都苑（神都苑）", "東都苑区域が唐区域に無い")
for aid in ("tang-area-joyu", "tang-area-dongduyuan"):
    a = area_ids8[aid]
    rr = a["rect"]
    check(t_ext["x0"] <= rr["x"] and rr["x"] + rr["w"] <= t_ext["x1"] and t_ext["y0"] <= rr["y"] and rr["y"] + rr["h"] <= t_ext["y1"], f"{aid}: 新区域が extent 外")
    check(a["confidence"] == "低" and "要確認" in a["basis"] + a["note"], f"{aid}: 新区域の確度/要確認注記が不足")
# 区域の重なり検査（新区域と既存区域）
for i, aid in enumerate(("tang-area-joyu", "tang-area-dongduyuan")):
    a = area_ids8[aid]["rect"]
    for oid, oa in area_ids8.items():
        if oid == aid or oid == "tang-area-outer":
            continue
        b = oa["rect"]
        ov = not (a["x"] + a["w"] <= b["x"] + 1e-6 or b["x"] + b["w"] <= a["x"] + 1e-6 or a["y"] + a["h"] <= b["y"] + 1e-6 or b["y"] + b["h"] <= a["y"] + 1e-6)
        check(not ov, f"新区域 {aid} が既存区域 {oid} と重なる")

# 唐兩京城坊考分541施設（Issue #8後: 配置491・未配置50）
check(len(tff) == 541 and len(tfj["unplaced"]) == 50, f"唐兩京城坊考分施設541/未配置50が不一致: {len(tff)}/{len(tfj['unplaced'])}")
check(tfsum["placed"] == 491 and tfsum["unplaced"] == 50, f"唐兩京城坊考分の配置/未配置が491/50でない: {tfsum['placed']}/{tfsum['unplaced']}")
check(tfsum["placed_by_confidence"] == {"高": 3, "中": 8, "低": 480}, f"唐兩京城坊考分配置確度が不正: {tfsum['placed_by_confidence']}")

# 既存坊104件の河南志リンク
fangs8 = {f["id"]: f for f in tj["fangs"]}
fang_links8 = hzj["fang_links"]
check(len(fang_links8) == 104, f"河南志 fang_links が104件でない: {len(fang_links8)}")
check(sum(1 for v in fang_links8.values() if v["status"] == "対応") == 99, "河南志 坊の対応が99件でない")
check(sum(1 for v in fang_links8.values() if v["status"] == "推定同定（要確認）") == 5, "河南志 坊の推定同定が5件でない")
for fid, fl in fang_links8.items():
    lab = f"henanzhi fang link {fid}"
    check(fid in fangs8, f"{lab}: 唐坊IDが存在しない")
    check(fl["status"] in ("対応", "推定同定（要確認）"), f"{lab}: status不正")
    check(fl["source_layer"] == hz_label, f"{lab}: source_layer不正")
    check(len(fl["source_refs"]) == 1, f"{lab}: source_refs が1件でない")
    for r in fl["source_refs"]:
        hz_ref_ok8(r, lab)
    if fl["status"] == "推定同定（要確認）":
        check("要確認" in fl["note"] + fl["status"], f"{lab}: 推定同定の要確認表記が無い")

# 既存唐施設の河南志リンク（117 GIS ID・120レコード）
fac_links8 = hzj["facility_links"]
fac_ids8 = {f["id"] for f in tff}
check(len(fac_links8) == 117 and sum(len(v) for v in fac_links8.values()) == 120, f"河南志 facility_links が117/120でない: {len(fac_links8)}/{sum(len(v) for v in fac_links8.values())}")
fac_status8 = Counter(m["status"] for arr in fac_links8.values() for m in arr)
check(fac_status8.get("対応") == 110 and fac_status8.get("推定同定（要確認）") == 10, f"河南志 施設リンクの対応/推定が110/10でない: {dict(fac_status8)}")
for fid, arr in fac_links8.items():
    lab = f"henanzhi facility link {fid}"
    check(fid in fac_ids8, f"{lab}: 既存唐施設IDが存在しない")
    check(len(arr) >= 1, f"{lab}: リンクが空")
    for m in arr:
        check(m["status"] in ("対応", "推定同定（要確認）"), f"{lab}: status不正")
        check(m["source_layer"] == hz_label, f"{lab}: source_layer不正")
        check(len(m["source_refs"]) >= 1, f"{lab}: source_refs が空")
        for r in m["source_refs"]:
            hz_ref_ok8(r, lab)
        if m["status"] == "推定同定（要確認）":
            check("要確認" in m["note"] + m["status"], f"{lab}: 推定同定の要確認表記が無い")

# 区域リンク5
area_links8 = hzj["area_links"]
check(len(area_links8) == 5 and "tang-area-joyu" in area_links8 and "tang-area-dongduyuan" in area_links8, f"河南志 area_links が5件（上陽宮・東都苑含む）でない: {list(area_links8.keys())}")
for aid, al in area_links8.items():
    lab = f"henanzhi area link {aid}"
    check(aid in area_ids8, f"{lab}: 唐区域IDが存在しない")
    check("元代重編本系統" in al["note"] and "二次編纂" in al["note"], f"{lab}: 元代重編本系統・二次編纂の注記が無い")
    check(len(al["source_refs"]) >= 1, f"{lab}: source_refs が空")
    for r in al["source_refs"]:
        hz_ref_ok8(r, lab)

# 坊の校注（120坊と108条目・本文113坊の差）
fc8 = hzj["fang_crosswalk"]
check(fc8["henanzhi_total"] == 120 and fc8["henanzhi_exact"] == 99 and fc8["henanzhi_estimated"] == 5 and fc8["henanzhi_unrecorded"] == 16, "河南志 坊の件数内訳が想定外")
check(fc8["tang_total"] == 108 and fc8["tang_text_total"] == 113, "唐坊の件数（108/113）が想定外")
check([x["name"] for x in fc8["tang_only"]] == ["嘉慶坊", "洛濱坊", "本固本坊", "玉雞坊"], f"唐のみ4坊が想定外: {[x['name'] for x in fc8['tang_only']]}")
check(len(fc8["variants"]) == 5 and len(fc8["unrecorded"]) == 16, f"河南志 表記異同5/未収録16が不一致: {len(fc8['variants'])}/{len(fc8['unrecorded'])}")
for x in fc8["tang_only"]:
    check(x["name"] in [f["name"] for f in tj["fangs"]], f"唐のみ坊 {x['name']} が唐坊に無い")
for x in fc8["variants"]:
    check("要確認" in x["note"] and x["gis_id"] in fangs8, f"表記異同 {x['henanzhi_name']}: 要確認/唐坊IDが不正")
check(len(fc8["unrecorded"]) == 16, "未収録坊が16件でない")
for x in fc8["unrecorded"]:
    lab = f"河南志未収録坊 {x['henanzhi_name']}"
    check("要確認" in x["note"], f"{lab}: 要確認注記が無い")
    for r in x["source_refs"]:
        hz_ref_ok8(r, lab)

# 河南志未収録106件→新規マーカー候補96件＋除外10件
newf8 = hzj["new_facilities"]
excl8 = hzj["excluded_unrecorded"]
newun8 = hzj["new_unplaced"]
check(len(newf8) == 96 and len(excl8) == 10 and len(newun8) == 4, f"河南志新規96/除外10/未配置4が不一致: {len(newf8)}/{len(excl8)}/{len(newun8)}")
check(len({x["id"] for x in newf8}) == 96, "河南志新規施設のIDが一意でない")
check({x["name"] for x in excl8} == {"小門", "東、西橫門", "□□□□殿", "史省", "右東都苑", "上陽宮", "東都苑", "上林苑", "會通苑", "神都苑"}, f"河南志除外10件の顔ぶれが想定外: {[x['name'] for x in excl8]}")
for x in excl8:
    check(bool(x["reason"]), f"河南志除外 {x['name']}: 理由が空")
new_kind_ids8 = [k["id"] for k in tfj["kinds"]]
new_names8 = set()
for f in newf8:
    lab = f"河南志新規 {f['id']}({f['name']})"
    new_names8.add(f["name"])
    check(f["source_work"] == "河南志", f"{lab}: source_work が河南志でない")
    check(f["kind"] in new_kind_ids8, f"{lab}: kind 不正 {f['kind']}")
    check(f["status"] in ("配置", "未配置") and f["confidence"] in ("高", "中", "低"), f"{lab}: status/confidence 不正")
    check(f["requires_review"] is True and "要確認" in f["note"], f"{lab}: 要確認表示が無い")
    check("元代重編本系統" in f["note"] and "二次編纂" in f["note"], f"{lab}: 元代重編本系統・二次編纂の注記が無い")
    check(f["source_layer"] == hz_label, f"{lab}: source_layer 不正")
    check(len(f["source_refs"]) >= 1, f"{lab}: source_refs が空")
    for r in f["source_refs"]:
        hz_ref_ok8(r, lab)
    if f["source_refs"]:
        check(f["source_text"] == f["source_refs"][0]["source_text"] and f["link"] == f["source_refs"][0]["link"], f"{lab}: source_text/link が先頭 ref と不一致")
    if f["name"] == "明堂":
        check(f["confidence"] == "高" and f["excavated"] is True and "発掘確認済み" in f["note"], f"{lab}: 明堂が高確度/発掘確認済みでない")
    else:
        check(f["confidence"] == "低" and f["excavated"] is False, f"{lab}: 明堂以外が高/発掘確認済み")
    if f["status"] == "配置":
        check(f["x"] is not None and f["y"] is not None and f["area_id"] in area_ids8, f"{lab}: 配置なのに座標/区域が不正")
        if f["area_id"] in area_ids8:
            rr = area_ids8[f["area_id"]]["rect"]
            check(rr["x"] - 0.02 <= f["x"] <= rr["x"] + rr["w"] + 0.02 and rr["y"] - 0.02 <= f["y"] <= rr["y"] + rr["h"] + 0.02, f"{lab}: 座標が区域 rect 外 ({f['x']},{f['y']})")
        check("模式" in f["position_text"], f"{lab}: position_text に模式が無い")
    else:
        check(f["x"] is None and f["y"] is None and bool(f["unplaced_reason"]), f"{lab}: 未配置なのに座標/理由が不正")
check({x["name"] for x in newun8} == {"洛漕諸渠", "分穀渠", "南運渠", "分渠"}, f"河南志新規未配置4件が河渠4件でない: {[x['name'] for x in newun8]}")
check({x["id"] for x in newun8} == {f["id"] for f in newf8 if f["status"] == "未配置"}, "河南志 new_unplaced と未配置施設が一致しない")
check(not (new_names8 & set(x["name"] for x in excl8)), "除外施設名が新規施設に重複している")
check(not (set(x["name"] for x in newf8) & set(x["name"] for x in tff)), "河南志新規施設名が既存唐施設名と重複している")
combined_total = len(tff) + len(newf8)
combined_placed = sum(1 for x in tff + newf8 if x["status"] == "配置")
combined_unplaced = sum(1 for x in tff + newf8 if x["status"] == "未配置")
combined_conf = Counter(x["confidence"] for x in tff + newf8)
check(combined_total == 637 and combined_placed == 583 and combined_unplaced == 54, f"合算施設637/配置583/未配置54が不一致: {combined_total}/{combined_placed}/{combined_unplaced}")
check(dict(combined_conf) == {"高": 4, "中": 8, "低": 625}, f"合算確度が高4/中8/低625でない: {dict(combined_conf)}")

# UI 配線
for tok in ["河南志", "唐兩京城坊考541", "河南志96", "637", "配置583", "未配置54", "上陽宮", "東都苑", "tang-kind-legend", "id=\"tang-legend-note\""]:
    check(tok in ih, f"index.html に Issue #8 要素 {tok} が無い")
for tok in [".henanzhi-source", ".henanzhi-layer", ".henanzhi-note", ".henanzhi-badge", ".tang-area-joyu", ".tang-area-dongduyuan"]:
    check(tok in css, f"style.css に Issue #8 クラス {tok} が無い")
for tok in ["fetch('js/public_data/tang_henanzhi.json'", "tangHenanzhi", "henanzhiSourceHTML", "mergeTangHenanzhiFacilities",
            "henanzhiFangById", "henanzhiFacilityById", "henanzhiAreaById", "元代重編本系統", "二次編纂", "henanzhi-source",
            "henanzhi-layer", "tang-area-joyu", "tang-area-dongduyuan", "河南志"]:
    check(tok in js, f"app.js に Issue #8 機能 {tok} が無い")
for tok in ["Issue #8", "河南志", "元代重編本系統", "二次編纂", "上陽宮", "東都苑", "配置491", "未配置50", "配置92", "未配置4", "除外10",
            "637", "配置583", "未配置54", "高4", "中8", "低625", "docs/issue8_tang_overview.png", "docs/issue8_henanzhi_card.png",
            "data/tang_henanzhi.json", "scripts/generate_tang_henanzhi.py", "23ファイル", "5.75MB"]:
    check(tok in readme, f"README.md に Issue #8 の記載が無い: {tok}")
for tok in ["Issue #8", "河南志", "元代重編本系統", "二次編纂", "上陽宮", "東都苑", "637", "配置583", "未配置54", "高4", "docs/issue8_tang_overview.png", "docs/issue8_henanzhi_card.png"]:
    check(tok in report, f"data/volumes.md に Issue #8 の記載が無い: {tok}")
for tok in ["河南志", "元代重編本系統", "二次編纂", "上陽宮", "東都苑", "配置583", "未配置54", "高4", "明堂", "96"]:
    check(tok in gh, f"guide.html に Issue #8 の記載が無い: {tok}")
for name in ["issue8_tang_overview.png", "issue8_henanzhi_card.png"]:
    sp8 = ROOT / "docs" / name
    check(sp8.is_file(), f"docs/{name} が無い")
    if sp8.is_file():
        b = sp8.read_bytes()
        check(b[:8] == b"\x89PNG\r\n\x1a\n" and len(b) > 20000, f"docs/{name} がPNGでないか小さすぎる: {len(b)} bytes")

# ---------- 17. Issue #9 隋・五代・北宋 時代別レイヤー（『河南志』連携） ----------
after_issue8 = checks
t9_required = [
    "data/era_layers_spec.json", "scripts/generate_era_layers.py",
    "data/era_layers.json", "js/public_data/era_layers.json",
    "docs/issue9_sui_layer.png", "docs/issue9_wudai_layer.png", "docs/issue9_song_layer.png",
]
for f in t9_required:
    check((ROOT / f).is_file(), f"Issue #9 必須ファイルが無い: {f}")
tg9 = subprocess.run([sys.executable, "-X", "utf8", str(ROOT / "scripts" / "generate_era_layers.py"), "--check"],
                     capture_output=True, text=True, encoding="utf-8", errors="replace")
check(tg9.returncode == 0, f"generate_era_layers.py --check 失敗: {(tg9.stdout or '') + (tg9.stderr or '')}")
bp9 = subprocess.run([sys.executable, "-X", "utf8", str(ROOT / "scripts" / "build_public.py"), "--check"],
                     capture_output=True, text=True, encoding="utf-8", errors="replace")
check(bp9.returncode == 0, f"build_public.py --check（Issue #9 後）失敗: {(bp9.stdout or '') + (bp9.stderr or '')}")
check((ROOT / "data" / "era_layers.json").read_bytes() == (ROOT / "js" / "public_data" / "era_layers.json").read_bytes(),
      "js/public_data/era_layers.json が data/era_layers.json とバイト一致しない")

esp9 = load(ROOT / "data" / "era_layers_spec.json")
ej = load(ROOT / "data" / "era_layers.json")
check(ej["source"]["source_layer_label"] == hz_label, "era_layers.json source_layer_label が不正")
check(esp9["schema_version"] == ej["schema_version"] == "1.0", "era_layers.json schema_version が不正")
check(ej["generator"] == "scripts/generate_era_layers.py", "era_layers.json generator が不正")
check("元代重編本系統" in ej["source"]["nature"] and "二次編纂" in ej["source"]["nature"], "河南志の性格（元代重編本系統・二次編纂）が無い")

# 共通の河南志120坊格子
fg9 = ej["fang_grid"]
check(len(fg9) == 120, f"河南志坊格子が120でない: {len(fg9)}")
check(len({f["id"] for f in fg9}) == 120 and len({f["henanzhi_no"] for f in fg9}) == 120, "坊格子のID/番号が一意でない")
check(sorted(f["henanzhi_no"] for f in fg9) == list(range(1, 121)), "坊格子の河南志番号が1..120でない")
fg9_status = Counter(f["status"] for f in fg9)
check(dict(fg9_status) == {"対応": 99, "推定同定（要確認）": 5, "未収録": 16}, f"坊格子の内訳が想定外: {dict(fg9_status)}")
check(sum(1 for f in fg9 if f["extra"]) == 16 and sum(1 for f in fg9 if not f["extra"]) == 104, "坊格子の対応104/未収録16が不一致")
check(ej["fang_grid_summary"]["total"] == 120 and ej["fang_grid_summary"]["matched_tang"] == 104 and ej["fang_grid_summary"]["extra_unrecorded"] == 16,
      "fang_grid_summary が 120/104/16 でない")
check(ej["fang_grid_summary"]["tang_only"] == 4 and ej["fang_grid_summary"]["variants"] == 5 and ej["fang_grid_summary"]["tang_total"] == 108 and ej["fang_grid_summary"]["tang_text_total"] == 113,
      "坊校注の件数（唐のみ4・異同5・唐108・本文113）が不正")
tang_fang9 = {f["id"]: f for f in tj["fangs"]}
check({x["name"] for x in ej["fang_crosswalk"]["tang_only"]} == {"嘉慶坊", "洛濱坊", "本固本坊", "玉雞坊"}, "唐のみ4坊が想定外")
check(len(ej["fang_crosswalk"]["variants"]) == 5 and len(ej["fang_crosswalk"]["unrecorded"]) == 16, "坊校注の異同5/未収録16が不一致")
check("隋曰里一百三" in ej["fang_crosswalk"]["note"] and "要確認" in ej["fang_crosswalk"]["note"], "隋103里との関係注記が無い")
tang_outer9 = load(ROOT / "data" / "tang.json")["outer"]
for f in fg9:
    lab = f"坊格子 {f['henanzhi_no']} {f['name']}"
    check(f["henanzhi_no"] >= 1 and f["source_refs"], f"{lab}: source_refs が空")
    if f["source_refs"]:
        hz_ref_ok8(f["source_refs"][0], lab)
        check(f["source_text"] == f["source_refs"][0]["source_text"] and f["link"] == f["source_refs"][0]["link"], f"{lab}: source_text/link が先頭 ref と不一致")
    r = f["rect"]
    check(r["w"] == 441.0 and r["h"] == 441.0, f"{lab}: 坊セルが 441m でない")
    check(abs(f["center"][0] - (r["x"] + r["w"] / 2)) < 0.11 and abs(f["center"][1] - (r["y"] + r["h"] / 2)) < 0.11, f"{lab}: center が rect 中心と不一致")
    check(tang_outer9["x"] - 0.02 <= r["x"] and r["x"] + r["w"] <= tang_outer9["x"] + tang_outer9["w"] + 0.02 and
          tang_outer9["y"] - 0.02 <= r["y"] and r["y"] + r["h"] <= tang_outer9["y"] + tang_outer9["h"] + 0.02, f"{lab}: 外郭外に配置")
    if not f["extra"]:
        check(f["status"] in ("対応", "推定同定（要確認）") and f["tang_id"] in tang_fang9, f"{lab}: 唐坊対応が不正")
        if f["tang_id"] in tang_fang9:
            tf9 = tang_fang9[f["tang_id"]]
            check(f["rect"] == tf9["rect"] and f["center"] == tf9["center"], f"{lab}: 唐坊の矩形/中心を変更している")
    else:
        check(f["status"] == "未収録" and f["tang_id"] == "" and f["confidence"] == "低", f"{lab}: 未収録坊の属性が不正")
        check("模式配置" in f["note"] and "要確認" in f["note"], f"{lab}: 未収録坊の模式・要確認注記が無い")
extras9 = [f for f in fg9 if f["extra"]]
check(len(ej["fang_extra_positions"]) == 16, "fang_extra_positions が16件でない")
check(any(f["name"] == "承福坊" and f["center"] == [1000.0, -280.0] for f in extras9), "承福坊が雒北漕南五坊の固定スロットに無い")
cells9 = [(f["name"], f["rect"]) for f in fg9] + [(m["name"], m["rect"]) for m in load(ROOT / "data" / "tang.json")["markets"]]
overlap9 = 0
for i in range(len(cells9)):
    for j in range(i + 1, len(cells9)):
        n1, a = cells9[i]
        n2, b = cells9[j]
        if not (a["x"] + a["w"] <= b["x"] + 1e-6 or b["x"] + b["w"] <= a["x"] + 1e-6 or
                a["y"] + a["h"] <= b["y"] + 1e-6 or b["y"] + b["h"] <= a["y"] + 1e-6):
            overlap9 += 1
check(overlap9 == 0, f"坊格子/市場の矩形重なりが{overlap9}件ある")

# 時代別区域
tang_areas9 = {a["id"]: a for a in load(ROOT / "data" / "tang.json")["areas"]}
for ek, exp_n in (("sui", 5), ("wudai", 4), ("song", 4)):
    e = ej["eras"][ek]
    check(len(e["areas"]) == exp_n and e["summary"]["areas_total"] == exp_n, f"{ek}: 区域が{exp_n}件でない")
    for a in e["areas"]:
        lab = f"{ek} 区域 {a['id']}"
        check(a["id"] in tang_areas9, f"{lab}: 唐区域IDに無い")
        if a["id"] in tang_areas9:
            check(a["rect"] == tang_areas9[a["id"]]["rect"], f"{lab}: 共有区域の矩形が唐と不一致")
        check(a["confidence"] == "低" and a["map_label"]["text"] == a["name"], f"{lab}: 確度/ラベルが不正")
        check("模式" in a["basis"] and "要確認" in a["basis"] and "唐代" not in a["note"] and "元代重編本系統" in a["note"], f"{lab}: 模式・要確認/出典注記が不正")
sui_area_names9 = {a["name"] for a in ej["eras"]["sui"]["areas"]}
check(any("上林苑" in n for n in sui_area_names9) and any("紫微城" in n for n in sui_area_names9) and any("太微城" in n for n in sui_area_names9), "隋区域に上林苑/紫微城/太微城が無い")

# 時代別施設
exp_era9 = {
    "sui": {"total": 152, "placed": 152, "unplaced": 0, "conf": {"高": 0, "中": 14, "低": 138},
            "kinds": {"門": 53, "観": 9, "宮殿": 36, "池園": 7, "橋": 7, "その他": 5, "官署": 5, "寺": 4, "邸宅": 26},
            "excluded": 12, "sources": {"隋城闕古跡": 118, "京城門坊街隅古跡（隋有）": 34}},
    "wudai": {"total": 38, "placed": 38, "unplaced": 0, "conf": {"高": 0, "中": 30, "低": 8},
              "kinds": {"宮殿": 12, "門": 21, "池園": 1, "邸宅": 1, "礼制": 1, "寺": 2},
              "excluded": 3, "sources": {"宋城闕古跡（五代タグ）": 24, "京城門坊街隅古跡（五代）": 6}},
    "song": {"total": 124, "placed": 113, "unplaced": 11, "conf": {"高": 0, "中": 35, "低": 89},
             "kinds": {"宮殿": 25, "門": 52, "官署": 7, "池園": 23, "礼制": 3, "邸宅": 1, "観": 3, "寺": 10},
             "excluded": 44, "sources": {"宋城闕古跡（宋タグ）": 70, "京城門坊街隅古跡（宋・今）": 18}},
}
exfac9 = {}
for fn in ("抽出_01_京城門坊街隅古跡.json", "抽出_07_隋城闕古跡.json", "抽出_09_宋城闕古跡.json"):
    for it in load(HZ / "解説" / fn)["items"]:
        exfac9[it["id"]] = it
fac_ids9_all = set()
for ek, cfg9 in exp_era9.items():
    e = ej["eras"][ek]
    lab = f"{ek} レイヤー"
    fs = e["facilities"]
    check(e["label"] == {"sui": "隋", "wudai": "五代", "song": "北宋"}[ek], f"{lab}: label が不正")
    check(len(fs) == cfg9["total"] and e["summary"]["facilities_total"] == cfg9["total"], f"{lab}: 施設数が{cfg9['total']}でない: {len(fs)}")
    st9 = Counter(f["status"] for f in fs)
    cf9 = Counter(f["confidence"] for f in fs)
    kd9 = Counter(f["kind"] for f in fs)
    check(st9.get("配置", 0) == cfg9["placed"] and st9.get("未配置", 0) == cfg9["unplaced"], f"{lab}: 配置/未配置が不一致: {dict(st9)}")
    check(e["summary"]["placed"] == cfg9["placed"] and e["summary"]["unplaced"] == cfg9["unplaced"], f"{lab}: summary 配置/未配置が不一致")
    check({k: cf9.get(k, 0) for k in ("高", "中", "低")} == cfg9["conf"], f"{lab}: 確度が不一致: {dict(cf9)}")
    check(dict(kd9) == cfg9["kinds"], f"{lab}: 種別が不一致: {dict(kd9)}")
    check(e["summary"]["by_kind"] == cfg9["kinds"], f"{lab}: summary 種別が不一致")
    check(e["summary"]["by_confidence"] == cfg9["conf"], f"{lab}: summary 確度が不一致")
    check(e["summary"]["excluded_count"] == cfg9["excluded"] and len(e["excluded"]) == cfg9["excluded"], f"{lab}: 除外件数が{cfg9['excluded']}でない: {len(e['excluded'])}")
    check(e["summary"]["extra_source"] == cfg9["sources"], f"{lab}: 出典内訳が不一致: {e['summary']['extra_source']}")
    check((ek == "song" and len(e["unplaced"]) == 11) or (ek != "song" and not e["unplaced"]), f"{lab}: unplaced が不正: {len(e['unplaced'])}")
    check(e.get("notes", {}).get("default"), f"{lab}: notes が不正")
    for x in e["excluded"]:
        check(bool(x.get("reason")) and len(x.get("reason", "")) >= 4, f"{lab} 除外 {x.get('id')}: 除外理由が無い")
    check(len({f["id"] for f in fs}) == len(fs), f"{lab}: 施設IDが一意でない")
    check(len({f["name"] for f in fs}) == len(fs), f"{lab}: 施設名が重複している")
    check(len({(f["name"], f["location_name"]) for f in fs}) == len(fs), f"{lab}: 同名同所属の重複がある")
    area_map9 = {a["id"]: a for a in e["areas"]}
    for f in fs:
        flab = f"{lab} {f['id']}({f['name']})"
        fac_ids9_all.add(f["source_id"])
        check(f["era"] == ek and f["era_label"] == {"sui": "隋", "wudai": "五代", "song": "北宋"}[ek], f"{flab}: era/era_label が不正")
        is_extra_song = f.get("source_kind") in ("坊注再抽出", "洛陽名園記") or str(f["source_id"]).startswith(("SG-", "MYJ-"))
        is_og_research = f.get("outer_gate") is True and str(f["source_id"]).startswith("OG-")
        if is_og_research:
            check(f["source_work"] in ("河南志", "宋史"), f"{flab}: 外城門研究の source_work が不正")
            check(bool(f.get("research_refs")), f"{flab}: 外城門研究の research_refs が空")
        elif is_extra_song:
            check(f["source_work"] in ("河南志", "洛陽名園記"), f"{flab}: 追加調査の source_work が不正")
        else:
            check(f["source_work"] == "河南志", f"{flab}: source_work が河南志でない")
            check(f["source_id"] in exfac9, f"{flab}: source_id が河南志抽出に無い")
        if f["source_id"] in exfac9:
            it9 = exfac9[f["source_id"]]
            check(it9["category"] in ("門", "寺観", "池園", "邸宅官署", "宮殿", "橋渠"), f"{flab}: 人物・用語・坊などの非施設をマーカーにしている: {it9['category']}")
            check(f["source_category"] == it9["category"], f"{flab}: source_category が抽出と不一致")
            check(f["raw_name"] == it9["name"], f"{flab}: raw_name が抽出原文と不一致")
            check(f["source_refs"] and f["source_refs"][0]["ref"] in it9["line_ids"], f"{flab}: 行IDが抽出の line_ids に無い")
        check(bool(f["era_tags"]) and bool(f["era_basis"]), f"{flab}: 時代タグ/根拠が空")
        check(isinstance(f.get("extraction_era_tags"), list), f"{flab}: extraction_era_tags が無い")
        check(f["requires_review"] is True and "要確認" in f["note"], f"{flab}: 要確認表示が無い")
        check("元代重編本系統" in f["note"] and "二次編纂" in f["note"], f"{flab}: 元代重編本系統・二次編纂の注記が無い")
        if f.get("source_kind") == "洛陽名園記":
            check("洛陽名園記" in f["source_layer"] and "底本未確定" in f["source_layer"], f"{flab}: source_layer が洛陽名園記でない")
        else:
            check(f["source_layer"] == hz_label, f"{flab}: source_layer が不正")
        check(f["status"] in ("配置", "未配置") and f["confidence"] in ("高", "中", "低"), f"{flab}: status/confidence が不正")
        if not ((is_og_research or f.get("source_kind") == "洛陽名園記") and not f["source_refs"]):
            check(len(f["source_refs"]) >= 1, f"{flab}: source_refs が空")
        for r in f["source_refs"]:
            hz_ref_ok8(r, flab)
        if f["source_refs"]:
            check(f["source_text"] == f["source_refs"][0]["source_text"] and f["link"] == f["source_refs"][0]["link"], f"{flab}: source_text/link が先頭 ref と不一致")
        if f["status"] == "配置":
            check(f["x"] is not None and f["y"] is not None, f"{flab}: 座標が無い")
            check("模式" in f["position_text"] and "模式" in f["basis"] and "要確認" in f["basis"], f"{flab}: 位置/根拠に模式・要確認が無い")
        else:
            check(f["x"] is None and f["y"] is None and bool(f["unplaced_reason"]) and "要確認" in f["unplaced_reason"], f"{flab}: 未配置の座標/理由が不正")
            check("未配置" in f["position_text"] and "未配置" in f["basis"], f"{flab}: 未配置の位置/根拠が不正")
        if f["status"] == "未配置":
            check(f["place_type"] == "", f"{flab}: 未配置なのに place_type がある")
        elif f["place_type"] == "ward":
            check(f["ward_id"] in {x["id"] for x in fg9} and f["area_id"] == "", f"{flab}: ward 配置の ward_id が不正")
            fang9 = next((x for x in fg9 if x["id"] == f["ward_id"]), None)
            if fang9:
                rr9 = fang9["rect"]
                check(rr9["x"] - 0.02 <= f["x"] <= rr9["x"] + rr9["w"] + 0.02 and rr9["y"] - 0.02 <= f["y"] <= rr9["y"] + rr9["h"] + 0.02, f"{flab}: 坊セル外の座標")
                check(f["ward_name"] == fang9["name"], f"{flab}: ward_name が不一致")
        elif f["place_type"] == "area":
            check(f["area_id"] in area_map9, f"{flab}: area_id が時代区域に無い")
            if f["area_id"] in area_map9:
                rr9 = area_map9[f["area_id"]]["rect"]
                check(rr9["x"] - 0.02 <= f["x"] <= rr9["x"] + rr9["w"] + 0.02 and rr9["y"] - 0.02 <= f["y"] <= rr9["y"] + rr9["h"] + 0.02, f"{flab}: 区域外の座標")
                check(f["area_name"] == area_map9[f["area_id"]]["name"], f"{flab}: area_name が不一致")
        else:
            check(False, f"{flab}: place_type が不正 {f['place_type']}")
        check("口" not in f["name"] and "□" not in f["name"], f"{flab}: 欠字・断片が施設名に残る")
        check(not f["name"].startswith(("次", "又", "其北", "其南", "殿後")), f"{flab}: 文脈句断片が施設名に残る")
        if f["source_id"] in ("H01-0192", "H01-0193", "H01-0072", "H01-0130", "H01-0156", "H01-0166", "H01-0187", "H01-0188"):
            check(f["era_tags"] == [{"sui": "隋", "wudai": "五代"}.get(ek, "北宋")] and "抽出era_tags" in f["era_basis"], f"{flab}: 本文根拠の時代校訂/抽出タグ注記が無い")
# 隋103里注記・五代範囲・金元分離
check("隋曰里一百三" in js and "隋103里" in js, "app.js に隋103里の関係注記が無い")
check("reference_gold_yuan" in ej and len(ej["reference_gold_yuan"]) == 4, "金・元の参考分離が4件でない")
gy_ids9 = set()
for x in ej["reference_gold_yuan"]:
    gy_ids9.add(x["id"])
    check(bool({"金", "元"} & set(x["era_tags"])), f"金元参考 {x['id']}: 金/元タグが無い")
    check("分離" in x["note"] and "要確認" in x["note"], f"金元参考 {x['id']}: 分離/要確認注記が無い")
check(not (gy_ids9 & fac_ids9_all), f"金・元の記述が時代別施設に混入している: {sorted(gy_ids9 & fac_ids9_all)}")

# UI 配線
for tok in ['id="toggle-sui"', 'id="toggle-wudai"', 'id="toggle-song"', 'id="toggle-tang"', 'id="era-legend"', 'id="era-legend-heading"',
            'id="era-legend-summary"', 'id="era-kind-legend"', 'id="era-legend-note-full"', '隋・五代・北宋', '河南志120坊',
            '金・元記述は参考情報として分離']:
    check(tok in ih, f"index.html に Issue #9 要素 {tok} が無い")
for tok in [".era-fang", ".era-facility-marker", ".era-facility-label", ".era-toggle-label", ".era-active", "#era-legend[hidden]"]:
    check(tok in css, f"style.css に Issue #9 クラス {tok} が無い")
for tok in ["fetch('js/public_data/era_layers.json'", "renderEra", "updateEraLabels", "updateEraLegend", "showEraFang",
            "showEraFacility", "showEraArea", "makeEraDefaultInfo", "renderEraSearch", "runEraSearch", "buildEraSearchIndexes",
            "toggle-sui", "toggle-wudai", "toggle-song", "era_layers.json", "era-fang", "era-facility", "era-area",
            "隋・五代・北宋", "隋103里", "reference_gold_yuan"]:
    check(tok in js, f"app.js に Issue #9 機能 {tok} が無い")
check("id=\"toggle-tang\"" in ih and "toggle-tang" in js, "既存の唐トグル #toggle-tang が失われている")
check("setPointerCapture" in js and "移動量が3pxを超えた時点" in js, "Issue #5 の遅延ポインタキャプチャが維持されていない")

# README・報告書・ガイド・スクリーンショット
for tok in ["Issue #9", "隋・五代・北宋", "河南志120坊", "施設152件", "施設30件", "施設88件", "高0・中14・低138",
            "高0・中30・低0", "高0・中11・低77", "除外12", "除外3", "除外44", "金・元", "docs/issue9_sui_layer.png",
            "docs/issue9_wudai_layer.png", "docs/issue9_song_layer.png", "24ファイル", "6.69MB", "data/era_layers.json",
            "scripts/generate_era_layers.py", "エラー0件"]:
    check(tok in readme, f"README.md に Issue #9 の記載が無い: {tok}")
for tok in ["Issue #9", "隋・五代・北宋", "施設152", "施設30", "施設88", "docs/issue9_sui_layer.png", "docs/issue9_wudai_layer.png",
            "docs/issue9_song_layer.png", "24ファイル", "6.69MB", "era_layers.json"]:
    check(tok in report, f"data/volumes.md に Issue #9 の記載が無い: {tok}")
for tok in ["隋・五代・北宋", "河南志120坊", "施設152", "施設30", "施設88", "元代重編本系統", "二次編纂", "金・元記述"]:
    check(tok in gh, f"guide.html に Issue #9 の記載が無い: {tok}")
for name in ["issue9_sui_layer.png", "issue9_wudai_layer.png", "issue9_song_layer.png"]:
    sp9 = ROOT / "docs" / name
    check(sp9.is_file(), f"docs/{name} が無い")
    if sp9.is_file():
        b = sp9.read_bytes()
        check(b[:8] == b"\x89PNG\r\n\x1a\n" and len(b) > 20000, f"docs/{name} がPNGでないか小さすぎる: {len(b)} bytes")

# ---------- 18. Issue #10 後漢・魏・晉 時代別レイヤー（漢魏洛陽故城・『河南志』連携） ----------
after_issue9 = checks
t10_required = [
    "data/era_hanwei_spec.json", "scripts/generate_era_hanwei.py",
    "data/era_hanwei.json", "js/public_data/era_hanwei.json",
    "docs/issue10_houhan_layer.png", "docs/issue10_wei_layer.png", "docs/issue10_jin_layer.png",
]
for f in t10_required:
    check((ROOT / f).is_file(), f"Issue #10 必須ファイルが無い: {f}")
tg10 = subprocess.run([sys.executable, "-X", "utf8", str(ROOT / "scripts" / "generate_era_hanwei.py"), "--check"],
                      capture_output=True, text=True, encoding="utf-8", errors="replace")
check(tg10.returncode == 0, f"generate_era_hanwei.py --check 失敗: {(tg10.stdout or '') + (tg10.stderr or '')}")
bp10 = subprocess.run([sys.executable, "-X", "utf8", str(ROOT / "scripts" / "build_public.py"), "--check"],
                      capture_output=True, text=True, encoding="utf-8", errors="replace")
check(bp10.returncode == 0, f"build_public.py --check（Issue #10 後）失敗: {(bp10.stdout or '') + (bp10.stderr or '')}")
check((ROOT / "data" / "era_hanwei.json").read_bytes() == (ROOT / "js" / "public_data" / "era_hanwei.json").read_bytes(),
      "js/public_data/era_hanwei.json が data/era_hanwei.json とバイト一致しない")

esp10 = load(ROOT / "data" / "era_hanwei_spec.json")
eh = load(ROOT / "data" / "era_hanwei.json")
check(eh["source"]["source_layer_label"] == hz_label, "era_hanwei.json source_layer_label が不正")
check(esp10["schema_version"] == eh["schema_version"] == "1.0" and eh["generator"] == "scripts/generate_era_hanwei.py", "era_hanwei.json schema/generator が不正")
check("元代重編本系統" in eh["source"]["nature"] and "二次編纂" in eh["source"]["nature"], "河南志の性格（元代重編本系統・二次編纂）が無い")
check("宮前閶闔門" in eh["coordinate_system"]["origin"] and "北魏レイヤーと同じ座標系" in eh["coordinate_system"]["note"], "coordinate_system が北魏と同座標系の注記になっていない")

# 区域（北魏区域矩形の共有と模式配置）
areas10_base = {a["id"]: a for a in load(ROOT / "data" / "areas.json")["areas"]}
outer10 = areas10_base["area-outer"]["rect"]
exp_areas10 = {"houhan": 5, "wei": 4, "jin": 5}
for ek in ("houhan", "wei", "jin"):
    e = eh["eras"][ek]
    check(len(e["areas"]) == exp_areas10[ek] and e["summary"]["areas_total"] == exp_areas10[ek], f"{ek}: 区域数が不一致")
    check(len({a["id"] for a in e["areas"]}) == len(e["areas"]), f"{ek}: 区域IDが重複")
    for a in e["areas"]:
        lab = f"{ek} 区域 {a['id']}"
        check(a["confidence"] == "低" and a["map_label"]["text"] == a["name"], f"{lab}: 確度/ラベルが不正")
        check("模式" in a["basis"] and "要確認" in a["basis"] and "元代重編本系統" in a["note"], f"{lab}: 模式・要確認/出典注記が不正")
        rr = a["rect"]
        check(outer10["x"] - 0.02 <= rr["x"] and rr["x"] + rr["w"] <= outer10["x"] + outer10["w"] + 0.02 and outer10["y"] - 0.02 <= rr["y"] and rr["y"] + rr["h"] <= outer10["y"] + outer10["h"] + 0.02, f"{lab}: 外郭外の区域")
        if a["id"] in areas10_base:
            check(rr == areas10_base[a["id"]]["rect"], f"{lab}: 北魏共有区域の矩形が変わっている")
check(any(a["name"] == "南宮（後漢・模式）" for a in eh["eras"]["houhan"]["areas"]) and any(a["name"] == "北宮（後漢・模式）" for a in eh["eras"]["houhan"]["areas"]), "後漢区域に南宮/北宮が無い")
check(any("太子宮" in a["name"] for a in eh["eras"]["jin"]["areas"]), "晉区域に太子宮が無い")

# 施設の期待値
exp10 = {
    "houhan": {"total": 199, "placed": 196, "unplaced": 3, "conf": {"高": 0, "中": 41, "低": 158},
               "kinds": {"宮殿": 94, "門": 53, "官署": 18, "観": 9, "邸宅": 2, "池園": 17, "市場": 3, "礼制": 3},
               "excluded": 15, "extra": 8, "crosswalk": 10, "gates": 12},
    "wei": {"total": 51, "placed": 51, "unplaced": 0, "conf": {"高": 0, "中": 18, "低": 33},
            "kinds": {"宮殿": 25, "門": 5, "観": 5, "官署": 3, "池園": 10, "橋": 1, "礼制": 2},
            "excluded": 8, "extra": 5, "crosswalk": 9, "gates": 0},
    "jin": {"total": 248, "placed": 192, "unplaced": 56, "conf": {"高": 0, "中": 34, "低": 214},
            "kinds": {"水利": 2, "門": 35, "宮殿": 105, "観": 19, "池園": 15, "礼制": 3, "官署": 6, "橋": 2, "邸宅": 2, "市場": 3, "その他": 1, "里": 45, "坊": 10},
            "excluded": 12, "extra": 9, "crosswalk": 19, "gates": 12},
}
ex10 = {}
for fn in ("抽出_03_後漢城闕古跡.json", "抽出_04_魏城闕古跡.json", "抽出_05_晉城闕古跡.json"):
    for it in load(HZ / "解説" / fn)["items"]:
        ex10[it["id"]] = it
wei_place_ids10 = {p["id"] for p in load(ROOT / "data" / "places.json")["places"]}
wei_place_names10 = {p["name"] for p in load(ROOT / "data" / "places.json")["places"]}
gate_names_expected = {
    "houhan": {"平門", "開陽門", "宣陽門", "津門", "耗門", "中東門", "上東門", "廣陽門", "雍門", "上西門", "穀門", "夏門"},
    "jin": {"平昌門", "開陽門", "宣陽門", "建陽門", "清明門", "東陽門", "建春門", "廣陽門", "西明門", "閭闔門", "廣莫門", "大夏門"},
}
all_source_ids10 = set()
for ek, cfg in exp10.items():
    e = eh["eras"][ek]
    fs = e["facilities"]
    lab = f"{ek} レイヤー"
    check(e["label"] == {"houhan": "後漢", "wei": "魏", "jin": "晉"}[ek], f"{lab}: label が不正")
    check(len(fs) == cfg["total"] and e["summary"]["facilities_total"] == cfg["total"], f"{lab}: 施設数が{cfg['total']}でない: {len(fs)}")
    st = Counter(f["status"] for f in fs)
    cf = Counter(f["confidence"] for f in fs)
    kd = Counter(f["kind"] for f in fs)
    check(st.get("配置", 0) == cfg["placed"] and st.get("未配置", 0) == cfg["unplaced"], f"{lab}: 配置/未配置が不一致: {dict(st)}")
    check({k: cf.get(k, 0) for k in ("高", "中", "低")} == cfg["conf"], f"{lab}: 確度が不一致: {dict(cf)}")
    check(dict(kd) == cfg["kinds"], f"{lab}: 種別が不一致: {dict(kd)}")
    check(e["summary"]["by_kind"] == cfg["kinds"] and e["summary"]["by_confidence"] == cfg["conf"], f"{lab}: summary 種別/確度が不一致")
    check(e["summary"]["excluded_count"] == cfg["excluded"] and len(e["excluded"]) == cfg["excluded"], f"{lab}: 除外件数が不一致")
    check(e["summary"]["extra_count"] == cfg["extra"] and sum(1 for f in fs if f["source_kind"] == "補遺") == cfg["extra"], f"{lab}: 補遺件数が不一致")
    check(e["summary"]["wei_crosswalk_count"] == cfg["crosswalk"] and sum(1 for f in fs if "wei_crosswalk" in f) == cfg["crosswalk"], f"{lab}: 北魏同名対応件数が不一致")
    check(e["summary"]["placed"] == cfg["placed"] and e["summary"]["unplaced"] == cfg["unplaced"], f"{lab}: summary 配置/未配置が不一致")
    check(len({f["id"] for f in fs}) == len(fs), f"{lab}: 施設IDが重複")
    check(len({(f["name"], f["location_name"]) for f in fs}) == len(fs), f"{lab}: 同名同所属の重複がある")
    for x in e["excluded"]:
        check(bool(x.get("reason")) and len(x.get("reason", "")) >= 4, f"{lab} 除外 {x.get('id')}: 除外理由が無い")
    area_map10 = {a["id"]: a for a in e["areas"]}
    gates_found = []
    for f in fs:
        flab = f"{lab} {f['id']}({f['name']})"
        all_source_ids10.add(f["source_id"])
        check(f["era"] == ek and f["era_label"] == {"houhan": "後漢", "wei": "魏", "jin": "晉"}[ek], f"{flab}: era/era_label が不正")
        check(f["source_work"] == "河南志" and f["source_layer"] == hz_label, f"{flab}: source_work/source_layer が不正")
        check(f["requires_review"] is True and "要確認" in f["note"], f"{flab}: 要確認表示が無い")
        check("元代重編本系統" in f["note"] and "二次編纂" in f["note"], f"{flab}: 元代重編本系統・二次編纂の注記が無い")
        check(f["status"] in ("配置", "未配置") and f["confidence"] in ("高", "中", "低"), f"{flab}: status/confidence が不正")
        check(bool(f["era_tags"]) and bool(f["era_basis"]), f"{flab}: 時代タグ/根拠が空")
        if f["source_kind"] != "輯佚":
            check(len(f["source_refs"]) >= 1, f"{flab}: source_refs が空")
        for r in f["source_refs"]:
            hz_ref_ok8(r, flab)
        if f["source_refs"]:
            check(f["source_text"] == f["source_refs"][0]["source_text"] and f["link"] == f["source_refs"][0]["link"], f"{flab}: source_text/link が先頭 ref と不一致")
        check("口" not in f["name"] and "□" not in f["name"], f"{flab}: 欠字・断片が施設名に残る")
        if f["kind"] not in ("里", "坊"):
            check(not f["name"].startswith(("右", "次", "又", "其")), f"{flab}: 区分終端/文脈句が施設名に残る")
        if f["source_kind"] == "抽出":
            check(f["source_id"] in ex10, f"{flab}: source_id が抽出に無い")
            if f["source_id"] in ex10:
                it10 = ex10[f["source_id"]]
                check(it10["category"] in ("門", "寺観", "池園", "邸宅官署", "宮殿", "橋渠"), f"{flab}: 人物・用語・坊など非施設をマーカーにしている")
                check(f["source_category"] == it10["category"] and f["raw_name"] == it10["name"], f"{flab}: 抽出の区分/原文名と不一致")
                check(f["source_refs"] and f["source_refs"][0]["ref"] in it10["line_ids"], f"{flab}: 行IDが抽出 line_ids に無い")
        elif f["source_kind"] == "補遺":
            check(f["source_id"].startswith("S") and f["extraction_era_tags"] == [], f"{flab}: 補遺のID/抽出タグが不正")
            check("補遺" in f["note"] and "要確認" in f["era_basis"], f"{flab}: 補遺の注記/根拠が不正")
        elif f["source_kind"] == "輯佚":
            check(f["source_id"].startswith("YW-") and f["extraction_era_tags"] == [], f"{flab}: 輯佚のID/抽出タグが不正")
            check(len(f.get("yiwen_refs", [])) >= 1, f"{flab}: 輯佚の yiwen_refs が空")
        else:
            check(False, f"{flab}: source_kind が不正 {f['source_kind']}")
        if f["status"] == "配置":
            check(f["x"] is not None and f["y"] is not None and f["area_id"] in area_map10, f"{flab}: 配置なのに座標/区域が不正")
            if f["area_id"] in area_map10:
                rr = area_map10[f["area_id"]]["rect"]
                check(rr["x"] - 0.02 <= f["x"] <= rr["x"] + rr["w"] + 0.02 and rr["y"] - 0.02 <= f["y"] <= rr["y"] + rr["h"] + 0.02, f"{flab}: 区域外の座標 ({f['x']},{f['y']})")
                check(f["area_name"] == area_map10[f["area_id"]]["name"], f"{flab}: area_name が不一致")
            check("模式" in f["position_text"] and "模式" in f["basis"] and "要確認" in f["basis"], f"{flab}: 模式・要確認の位置/根拠が無い")
            if "城壁上" in f["position_text"]:
                gates_found.append(f["name"])
        else:
            check(f["x"] is None and f["y"] is None and bool(f["unplaced_reason"]) and "要確認" in f["unplaced_reason"], f"{flab}: 未配置なのに座標/理由が不正")
            check("未配置" in f["basis"], f"{flab}: 未配置の basis が不正")
        if "wei_crosswalk" in f:
            xw = f["wei_crosswalk"]
            check(f["name"] in wei_place_names10, f"{flab}: 北魏同名対応があるが北魏に同名施設が無い")
            check(xw["wei_place_id"] in wei_place_ids10 and xw["wei_name"] == f["name"], f"{flab}: wei_crosswalk のID/名前が不正")
            check("要確認" in xw["relation"] + xw["note"], f"{flab}: 北魏同名対応に要確認が無い")
    if cfg["gates"]:
        check(len(gates_found) == cfg["gates"] and set(gates_found) == gate_names_expected[ek], f"{lab}: 城壁上の門が想定12門と不一致: {sorted(gates_found)}")
        gp = esp10["gate_positions"][esp10["eras"][ek]["gate_set"]]
        for f in fs:
            if "城壁上" in f["position_text"]:
                check(f["name"] in gp and [f["x"], f["y"]] == [float(gp[f["name"]][0]), float(gp[f["name"]][1])], f"{flab}: 城門座標が gate_positions と不一致")
    else:
        check(not gates_found, f"{lab}: 魏に城門位置の配置が混入している")
# 未配置の顔ぶれ
check({f["name"] for f in eh["eras"]["houhan"]["facilities"] if f["status"] == "未配置"} == {"泰夏門", "照園", "飛兔門"}, "後漢の未配置3件が想定外")
jin_un10 = [f for f in eh["eras"]["jin"]["facilities"] if f["status"] == "未配置"]
check(len(jin_un10) == 56 and any(f["name"] == "飛兔門" for f in jin_un10) and sum(1 for f in jin_un10 if f["kind"] == "里") == 45 and sum(1 for f in jin_un10 if f["kind"] == "坊") == 10, f"晉の未配置56件（飛兔門＋里45＋坊10）が想定外: {len(jin_un10)}")
# 後漢三市・明堂/靈臺/辟雍/太學、晉三市、魏主要施設
for nm in ("金市", "南市", "馬市", "明堂", "靈臺", "辟雍", "太學"):
    check(any(f["name"] == nm for f in eh["eras"]["houhan"]["facilities"]), f"後漢に {nm} が無い")
for nm in ("太極殿", "華林園", "天淵池", "九華臺", "靈臺", "辟雍"):
    check(any(f["name"] == nm for f in eh["eras"]["wei"]["facilities"]), f"魏に {nm} が無い")
for nm in ("太極殿", "華林園", "太子宮", "辟雍", "金市", "馬市", "洛陽縣市"):
    check(any(f["name"] == nm for f in eh["eras"]["jin"]["facilities"]), f"晉に {nm} が無い")
# 周参考8・金元参考4の分離
zhou10 = eh["reference_zhou"]
check(len(zhou10) == 8, f"周城古跡の参考分離が8件でない: {len(zhou10)}")
zhou_ids10 = set()
for z in zhou10:
    zhou_ids10.add(z["id"])
    check("周" in z["era_tags"] and "金" not in z["era_tags"], f"周参考 {z['id']}: 時代タグが不正")
    check("分離" in z["note"] and "要確認" in z["note"], f"周参考 {z['id']}: 分離/要確認注記が無い")
    check("一樓" in z["name"] or z["category"] in ("宮殿", "門", "橋渠"), f"周参考 {z['id']}: 施設区分が不正")
    check(len(z["source_refs"]) >= 1, f"周参考 {z['id']}: source_refs が空")
    for r in z["source_refs"]:
        hz_ref_ok8(r, f"周参考 {z['id']}")
    if z["source_refs"]:
        check(z["source_text"] == z["source_refs"][0]["source_text"] and z["link"] == z["source_refs"][0]["link"], f"周参考 {z['id']}: source_text/link が先頭 ref と不一致")
gold10 = eh["reference_gold_yuan"]
check(len(gold10) == 4, "金・元参考4件の分離が維持されていない")
gold_ids10 = {x["id"] for x in gold10}
check(not (zhou_ids10 & all_source_ids10) and not (gold_ids10 & all_source_ids10), "周・金元の参考が時代別施設に混入している")
check(eh["crosswalk_summary"]["total"] == 38 and eh["crosswalk_summary"]["counts"] == {"houhan": 10, "wei": 9, "jin": 19}, f"北魏同名対応の集計が不正: {eh['crosswalk_summary']}")
check("要確認" in eh["crosswalk_summary"]["note"] and "断定" in eh["crosswalk_summary"]["note"], "北魏同名対応の校注方針が無い")

# UI 配線
for tok in ['id="toggle-houhan"', 'id="toggle-wei"', 'id="toggle-jin"', 'id="hanwei-legend"', 'id="hanwei-legend-heading"',
            'id="hanwei-legend-summary"', 'id="hanwei-kind-legend"', 'id="hanwei-legend-note-full"', '後漢・魏・晉', '8レイヤー',
            '漢魏洛陽故城', '周城古跡', '金・元記述4件', '北魏と同座標系']:
    check(tok in ih, f"index.html に Issue #10 要素 {tok} が無い")
for tok in [".hanwei-area", ".hanwei-facility-marker", ".hanwei-facility-label", ".hanwei-toggle-label", ".hanwei-active",
            "#hanwei-legend[hidden]", ".hw-outer-wall", ".hw-street-context", ".hw-area-palace"]:
    check(tok in css, f"style.css に Issue #10 クラス {tok} が無い")
for tok in ["fetch('js/public_data/era_hanwei.json'", "renderHanWei", "updateHanWeiLabels", "updateHanWeiLegend",
            "showHanWeiFacility", "showHanWeiArea", "makeHanWeiDefaultInfo", "renderHanWeiSearch", "runHanWeiSearch",
            "buildHanWeiSearchIndexes", "toggle-houhan", "toggle-wei", "toggle-jin", "era_hanwei.json", "hanwei-facility",
            "hanwei-area", "漢魏洛陽故城", "北魏と同座標系", "wei_crosswalk", "reference_zhou", "宮前閶闔門"]:
    check(tok in js, f"app.js に Issue #10 機能 {tok} が無い")
check('id="toggle-tang"' in ih and 'id="toggle-sui"' in ih and 'id="toggle-song"' in ih, "既存の時代切替トグルが失われている")
check("setPointerCapture" in js and "移動量が3pxを超えた時点" in js, "Issue #5 の遅延ポインタキャプチャが維持されていない")

# README・報告書・ガイド・スクリーンショット
for tok in ["Issue #10", "後漢・魏・晉", "8レイヤー", "施設**199件", "施設**51件", "施設**159件", "高0・中41・低158",
            "高0・中18・低33", "高0・中34・低125", "除外15", "除外8", "除外12", "補遺8", "補遺5", "補遺9",
            "北魏同名対応", "周城古跡", "金・元記述4件", "docs/issue10_houhan_layer.png", "docs/issue10_wei_layer.png",
            "docs/issue10_jin_layer.png", "25ファイル", "7.81MB", "data/era_hanwei.json", "scripts/generate_era_hanwei.py", "エラー0件"]:
    check(tok in readme, f"README.md に Issue #10 の記載が無い: {tok}")
for tok in ["Issue #10", "後漢・魏・晉", "施設199", "施設51", "施設159", "docs/issue10_houhan_layer.png", "docs/issue10_wei_layer.png",
            "docs/issue10_jin_layer.png", "25ファイル", "7.81MB", "era_hanwei.json", "周城古跡"]:
    check(tok in report, f"data/volumes.md に Issue #10 の記載が無い: {tok}")
for tok in ["後漢・魏・晉", "8レイヤー", "施設199", "施設51", "施設159", "漢魏洛陽故城", "周城古跡", "金・元記述4件", "同名対応"]:
    check(tok in gh, f"guide.html に Issue #10 の記載が無い: {tok}")
for name in ["issue10_houhan_layer.png", "issue10_wei_layer.png", "issue10_jin_layer.png"]:
    sp10 = ROOT / "docs" / name
    check(sp10.is_file(), f"docs/{name} が無い")
    if sp10.is_file():
        b = sp10.read_bytes()
        check(b[:8] == b"\x89PNG\r\n\x1a\n" and len(b) > 20000, f"docs/{name} がPNGでないか小さすぎる: {len(b)} bytes")

# ---------- 19. Issue #11 晉レイヤー充実（佚文輯佚・出典追加） ----------
after_issue10 = checks
t11_required = [
    "data/jin_yiwen_spec.json",
    "docs/issue11_jin_yiwen_layer.png", "docs/issue11_jin_yiwen_card.png",
]
for f in t11_required:
    check((ROOT / f).is_file(), f"Issue #11 必須ファイルが無い: {f}")
tg11 = subprocess.run([sys.executable, "-X", "utf8", str(ROOT / "scripts" / "generate_era_hanwei.py"), "--check"],
                      capture_output=True, text=True, encoding="utf-8", errors="replace")
check(tg11.returncode == 0, f"generate_era_hanwei.py --check（Issue #11 後）失敗: {(tg11.stdout or '') + (tg11.stderr or '')}")
bp11 = subprocess.run([sys.executable, "-X", "utf8", str(ROOT / "scripts" / "build_public.py"), "--check"],
                      capture_output=True, text=True, encoding="utf-8", errors="replace")
check(bp11.returncode == 0, f"build_public.py --check（Issue #11 後）失敗: {(bp11.stdout or '') + (bp11.stderr or '')}")

jspec11 = load(ROOT / "data" / "jin_yiwen_spec.json")
jin11 = eh["eras"]["jin"]
jfs11 = jin11["facilities"]
jsum11 = jin11["summary"]
yws11 = jin11["yiwen_summary"]
check(len(jspec11["sources"]) == 6, f"佚文引書が6種でない: {len(jspec11['sources'])}")
for sname, sinfo in jspec11["sources"].items():
    check(bool(sinfo.get("base_text")) and "暫定" in sinfo.get("base_text", "") + sinfo.get("note", ""), f"引書 {sname}: 底本暫定の注記が無い")
    check("底本未確定" in sinfo.get("note", "") or "底本は未確定" in sinfo.get("note", ""), f"引書 {sname}: 底本未確定の注記が無い")
check(len(jspec11["citations"]) == 22 and len({c["id"] for c in jspec11["citations"]}) == 22, "佚文引書断片が22件でない/ID重複")
cit11 = {c["id"]: c for c in jspec11["citations"]}
for cid, c in cit11.items():
    lab = f"佚文 {cid}"
    check(c["book"] in jspec11["sources"] or c["book"] == "河南志", f"{lab}: 引書名が sources に無い")
    check(bool(c.get("chapter")) and bool(c.get("volume")), f"{lab}: 引書・巻が無い")
    check(len(c.get("quote", "")) >= 8 and len(c.get("url", "")) >= 10 and bool(c.get("base_text")), f"{lab}: 原文句/URL/底本が不正")
    check("要確認" in c.get("note", ""), f"{lab}: 要確認注記が無い")
    check(c["url"].startswith("https://zh.wikisource.org/") or c["url"].startswith("../../河南志/index.html#L"), f"{lab}: URLが想定外 {c['url']}")

# 既存施設への出典追加
cited_existing = [f for f in jfs11 if f.get("yiwen_refs") and f["source_kind"] != "輯佚"]
check(len(cited_existing) == 96 and jsum11.get("yiwen_existing_count") == 96, f"佚文出典追加の既存施設が96件でない: {len(cited_existing)}")
check(jsum11.get("yiwen_citation_count") == 22 and yws11.get("citations_total") == 22, "summary の引書件数が22でない")
for f in cited_existing:
    for r in f.get("yiwen_refs", []):
        check(r.get("id") in cit11, f"既存 {f['name']}: yiwen_refs のIDが citations に無い: {r.get('id')}")
        if r.get("id") in cit11:
            c = cit11[r["id"]]
            check(r.get("book") == c["book"] and r.get("quote") == c["quote"] and r.get("url") == c["url"], f"既存 {f['name']}: yiwen_refs が citations と不一致")
# 閣道接続情報
conn11 = [f for f in jfs11 if f.get("connection_note")]
check(len(conn11) == 9 and jsum11.get("yiwen_connection_count") == 9, f"閣道接続情報が9件でない: {len(conn11)}")
for nm in ("高平觀", "清覽觀", "修齡觀", "臨商觀", "太極殿", "總章觀", "陵雲臺", "永寧宮", "見親觀"):
    check(any(f["name"] == nm for f in conn11), f"閣道接続情報に {nm} が無い")
all_conn_txt = " ".join(f["connection_note"] for f in conn11)
for tok in ("六十四間", "五十五間", "三百二十八間", "十三間", "十一間", "二百八十六間", "九間"):
    check(tok in all_conn_txt, f"閣道接続情報に {tok} が無い")
# 異字同校注
var11 = [f for f in jfs11 if f.get("variant_notes")]
check(len(jspec11.get("variant_notes", [])) == 13 and jsum11.get("yiwen_variant_count") == 13, f"異字同校注が13件でない: {len(jspec11.get('variant_notes', []))}/{jsum11.get('yiwen_variant_count')}")
var_txt = " ".join(n["variant"] + " " + n["note"] for f in var11 for n in f["variant_notes"])
for tok in ("百兒殿", "淵冥殿", "延休殿", "休徵堂", "芳音堂", "輝章殿", "樂日堂", "承先堂", "靈光殿", "桃間堂皇", "流圃殿", "望母涼室", "修□闥"):
    check(tok in var_txt, f"異字同校注に {tok} が無い")
for nm in ("百兒殿", "淵冥殿", "延休殿", "休徵堂", "芳音堂", "桃間堂皇", "流圃殿"):
    check(not any(f["name"] == nm for f in jfs11), f"異字同校注の {nm} が重複マーカーになっている")

# 新規89件（殿6・堂皇9・闥10・室4・東晉回顧3・五營校尉府1・城內都亭1・里45・坊10）
new11 = [f for f in jfs11 if f["source_kind"] == "輯佚"]
check(len(new11) == 89 and jsum11.get("yiwen_new_count") == 89 and yws11.get("new_items_total") == 89, f"佚文新規が89件でない: {len(new11)}")
check(sum(1 for f in new11 if f["status"] == "配置") == 34 and sum(1 for f in new11 if f["status"] == "未配置") == 55 and jsum11.get("yiwen_unplaced_count") == 55, f"佚文新規の配置34/未配置55が不一致")
check(jsum11["facilities_total"] == 248 and jsum11["placed"] == 192 and jsum11["unplaced"] == 56, f"晉の施設248/配置192/未配置56が不一致")
check(jsum11["by_confidence"] == {"高": 0, "中": 34, "低": 214}, f"晉の確度が高0/中34/低214でない: {jsum11['by_confidence']}")
check(jsum11["by_kind"].get("門") == 35 and jsum11["by_kind"].get("宮殿") == 105 and jsum11["by_kind"].get("官署") == 6 and jsum11["by_kind"].get("その他") == 1 and jsum11["by_kind"].get("里") == 45 and jsum11["by_kind"].get("坊") == 10, f"晉の種別が想定外: {jsum11['by_kind']}")
for nm in ("崇光殿", "華光殿", "蔬圃殿", "華德殿", "九華殿", "虞清殿", "杏間堂皇", "柰間堂皇", "竹間堂皇", "李間堂皇", "魚梁堂皇", "醴泉堂皇", "百戲堂皇", "水碓堂皇", "擇果堂皇"):
    check(any(f["name"] == nm for f in new11), f"佚文新規の殿・堂皇 {nm} が無い")
for nm in ("崇陽闥", "延明闥", "通明闥", "修雲闥", "通福闥", "承休闥", "元明闥", "元暉闥", "崇禮闥", "白藏闥"):
    check(any(f["name"] == nm for f in new11), f"佚文新規の闥 {nm} が無い")
for nm in ("望舒涼室", "含章鞠室", "清暑涼室", "靈芝鞠室"):
    check(any(f["name"] == nm for f in new11), f"佚文新規の室 {nm} が無い")
for nm in ("五營校尉府", "城內都亭"):
    check(any(f["name"] == nm for f in new11), f"佚文新規の {nm} が無い")
# 東晉回顧3件
dongjin11 = [f for f in jfs11 if "東晉回顧" in (f.get("era_tags") or [])]
check(len(dongjin11) == 3 and {f["name"] for f in dongjin11} == {"雲氣殿", "避雷室", "御龍室"}, f"東晉回顧3件が想定外: {[f['name'] for f in dongjin11]}")
for f in dongjin11:
    check("東晉回顧" in f["era_basis"] and "楊龍驤" in f["era_basis"] and "要確認" in f["era_basis"], f"東晉回顧 {f['name']}: 根拠が不正")
# 里45・坊10
li11 = [f for f in jfs11 if f["kind"] == "里"]
fang11 = [f for f in jfs11 if f["kind"] == "坊"]
check(len(li11) == 45 and len({f["name"] for f in li11}) == 45, f"里が45件でない: {len(li11)}")
check(len(fang11) == 10 and {f["name"] for f in fang11} == {"顯昌坊", "修成坊", "綏福坊", "延祿坊", "休徵坊", "承慶坊", "桂芬坊", "椒房坊", "舒蘭坊", "藝文坊"}, f"坊10件が想定外: {[f['name'] for f in fang11]}")
check(any(f["name"] == "右池里" for f in li11) and any(f["name"] == "富弼里" for f in li11) and any(f["name"] == "延壽里" for f in li11) and any(f["name"] == "攸陽里" for f in li11), "里45の主要名（右池里・富弼里・延壽里・攸陽里）が無い")
for f in li11 + fang11:
    flab = f"里坊 {f['name']}"
    check(f["status"] == "未配置" and f["x"] is None and f["y"] is None, f"{flab}: 未配置でない/座標がある")
    check("位置情報なし" in f["unplaced_reason"] and "要確認" in f["unplaced_reason"], f"{flab}: 未配置理由が不正")
    check(len(f.get("yiwen_refs", [])) == 1 and f["yiwen_refs"][0]["id"] in ("YW-C20", "YW-C21"), f"{flab}: 里坊の yiwen_refs が不正")
    check(len(f["source_refs"]) >= 1, f"{flab}: 河南志行refが無い")
    for r in f["source_refs"]:
        hz_ref_ok8(r, flab)
# 新規レコードの共通的検証
for f in new11:
    flab = f"佚文新規 {f['id']}({f['name']})"
    check(f["id"].startswith("hw-jin-YW-") and f["source_work"] == "河南志", f"{flab}: ID/source_work が不正")
    check(f["requires_review"] is True and "要確認" in f["note"], f"{flab}: 要確認表示が無い")
    check("元代重編本系統" in f["note"] and "二次編纂" in f["note"], f"{flab}: 元代重編本系統・二次編纂の注記が無い")
    check(len(f.get("yiwen_refs", [])) >= 1, f"{flab}: yiwen_refs が空")
    for r in f.get("yiwen_refs", []):
        check(r.get("id") in cit11 and r.get("quote") == cit11[r["id"]]["quote"], f"{flab}: yiwen_refs が citations と不一致")
    if f["source_refs"]:
        for r in f["source_refs"]:
            hz_ref_ok8(r, flab)
    else:
        check(f.get("yiwen_only") is True and f["source_kind"] == "輯佚", f"{flab}: 河南志行refが無いのに yiwen_only でない")
    if f["status"] == "配置":
        check(f["x"] is not None and f["y"] is not None and f["area_id"] in {a["id"] for a in jin11["areas"]}, f"{flab}: 配置なのに座標/区域が不正")
        check("模式" in f["position_text"] and "要確認" in f["basis"], f"{flab}: 模式・要確認の位置/根拠が無い")
# 未確認候補の分離
unres11 = jspec11.get("unresolved_candidates", [])
check(len(unres11) == 3 and any("永光堂" in x["name"] for x in unres11) and any("崇天堂" in x["name"] for x in unres11), "未確認候補（永光堂・崇天堂等）が分離されていない")
check(not any(f["name"] in ("永光堂", "崇天堂") for f in jfs11), "未確認候補が施設マーカーになっている")
# トップレベル metadata
check("jin_yiwen" in eh and eh["jin_yiwen"]["summary"]["sources"] == list(jspec11["sources"].keys()), "era_hanwei.json に jin_yiwen メタデータが無い")
check("底本未確定" in eh["jin_yiwen"]["note"] and "校注本" in yws11["base_text_note"], "佚文の底本未確定/校注本注記が無い")
# 既存8レイヤー（晉以外）の不変
check(eh["eras"]["houhan"]["summary"]["facilities_total"] == 199 and eh["eras"]["wei"]["summary"]["facilities_total"] == 51, "Issue #11 で後漢・魏の確定値が変わった")
check(len(eh["reference_zhou"]) == 8 and len(eh["reference_gold_yuan"]) == 4, "Issue #11 で周・金元参考の分離が変わった")

# UI 配線
for tok in ['id="hanwei-unplaced-btn"', 'id="toggle-jin"']:
    check(tok in ih, f"index.html に Issue #11 要素 {tok} が無い")
for tok in [".yiwen-source", ".yiwen-variant", ".yiwen-quote", ".yiwen-ref", ".yiwen-meta"]:
    check(tok in css, f"style.css に Issue #11 クラス {tok} が無い")
for tok in ["yiwen_refs", "yiwen-source", "yiwen-quote", "yiwen-variant", "variant_notes", "connection_note",
            "showHanWeiUnplaced", "hanwei-unplaced-btn", "未配置・里坊一覧", "東晉回顧", "佚文出典", "底本未確定", "閣道接続情報"]:
    check(tok in js, f"app.js に Issue #11 機能 {tok} が無い")

# README・報告書・ガイド・スクリーンショット
for tok in ["Issue #11", "引書22件", "既存施設への出典追加", "96件", "新規レコード89件", "施設159→248",
            "配置158→192", "未配置1→56", "高0・中34・低214", "異字同", "閣道", "里45", "坊10", "未配置・里坊一覧",
            "東晉回顧", "docs/issue11_jin_yiwen_layer.png", "docs/issue11_jin_yiwen_card.png", "25ファイル", "8.53MB",
            "data/jin_yiwen_spec.json", "scripts/generate_era_hanwei.py", "底本未確定", "エラー0件"]:
    check(tok in readme, f"README.md に Issue #11 の記載が無い: {tok}")
for tok in ["Issue #11", "引書22件", "新規追加89件", "施設248", "配置192", "未配置56", "高0・中34・低214", "里45", "坊10",
            "docs/issue11_jin_yiwen_layer.png", "docs/issue11_jin_yiwen_card.png", "25ファイル", "8.53MB", "jin_yiwen_spec.json"]:
    check(tok in report, f"data/volumes.md に Issue #11 の記載が無い: {tok}")
for tok in ["248", "引書22件", "新規89件", "里45", "坊10", "東晉回顧", "閣道", "佚文", "未配置一覧"]:
    check(tok in gh, f"guide.html に Issue #11 の記載が無い: {tok}")
for name in ["issue11_jin_yiwen_layer.png", "issue11_jin_yiwen_card.png"]:
    sp11 = ROOT / "docs" / name
    check(sp11.is_file(), f"docs/{name} が無い")
    if sp11.is_file():
        b = sp11.read_bytes()
        check(b[:8] == b"\x89PNG\r\n\x1a\n" and len(b) > 20000, f"docs/{name} がPNGでないか小さすぎる: {len(b)} bytes")

# ---------- 20. 追加調査: 五代・北宋の外城門（羅郭城） ----------
after_issue11 = checks
ogr = ej["outer_gate_research"]
check(set(ogr["sources"].keys()) == {"HZ-01", "SS-85", "SHY-097"}, f"外城門研究の出典が3件でない: {list(ogr['sources'].keys())}")
for sid, s in ogr["sources"].items():
    check(bool(s.get("work")) and bool(s.get("chapter")) and len(s.get("quote", "")) >= 12 and len(s.get("url", "")) >= 8 and "要確認" in s.get("note", ""), f"外城門研究 {sid}: 書名/章/引文/URL/要確認が不正")
check(ogr["counts"] == {"wudai_added": 8, "wudai_outer_total": 8, "song_added": 1, "song_outer_total": 9}, f"外城門研究の件数が想定外: {ogr['counts']}")
check(ogr["wudai"]["gates"] == ["定鼎門", "長夏門", "厚載門", "上東門", "建春門", "永通門", "安喜門", "徽安門"], f"五代外城門の一覧が想定外: {ogr['wudai']['gates']}")
check(ogr["song"]["gates"] == ["定鼎門", "長夏門", "厚載門", "上東門", "羅門", "建春門", "關門", "安喜門", "徽安門"], f"北宋外城門の一覧が想定外: {ogr['song']['gates']}")
check({x["name"] for x in ogr["wudai"]["not_attested"]} == {"羅門", "關門"}, "五代の未確認門（羅門・關門）が分離されていない")
check(any(x["name"] == "永通門" for x in ogr["song"]["former_gates"]), "北宋の舊門・永通門が分離されていない")
check(any("安喜" in x["name"] and "安善" in x["name"] for x in ogr["song"]["variants"]), "安喜門/安善門の異同注記が無い")
check("永通" in ogr["wudai"]["note"] and "周廣順" in ogr["wudai"]["note"] and "羅門" in ogr["wudai"]["note"], "五代外城門の永通/羅門交代注記が無い")
check("宋史" in ogr["song"]["note"] and "河南志" in ogr["song"]["note"] and "關門" in ogr["song"]["note"], "北宋外城門の宋史/河南志異同注記が無い")

og_wd = [f for f in ej["eras"]["wudai"]["facilities"] if f.get("outer_gate")]
og_sg = [f for f in ej["eras"]["song"]["facilities"] if f.get("outer_gate")]
check(len(og_wd) == 8 and {f["name"] for f in og_wd} == set(ogr["wudai"]["gates"]), f"五代の外城門レコードが8件でない: {[f['name'] for f in og_wd]}")
check(len(og_sg) == 9 and {f["name"] for f in og_sg} == set(ogr["song"]["gates"]), f"北宋の外城門レコードが9件でない: {[f['name'] for f in og_sg]}")
dir_expected = {"定鼎門": "南", "長夏門": "南", "厚載門": "南", "上東門": "東", "羅門": "東", "建春門": "東", "關門": "西", "安喜門": "北", "徽安門": "北", "永通門": "東"}
outer_rect = {a["id"]: a["rect"] for a in load(ROOT / "data" / "tang.json")["areas"]}["tang-area-outer"]
for f in og_wd + og_sg:
    lab = f"外城門 {f['era_label']} {f['name']}"
    check(f["kind"] == "門" and f["status"] == "配置" and f["confidence"] == "低", f"{lab}: 種別/状態/確度が不正")
    check(f["area_id"] == "tang-area-outer" and f["direction"] == dir_expected[f["name"]], f"{lab}: 区域/方向が不正")
    check(outer_rect["x"] - 0.02 <= f["x"] <= outer_rect["x"] + outer_rect["w"] + 0.02 and outer_rect["y"] - 0.02 <= f["y"] <= outer_rect["y"] + outer_rect["h"] + 0.02, f"{lab}: 外郭矩形外の座標")
    check("城壁上" in f["position_text"] and "模式" in f["position_text"], f"{lab}: 城壁上/模式の位置表記が無い")
    check(f["requires_review"] is True and "要確認" in f["note"] and "元代重編本系統" in f["note"] and "二次編纂" in f["note"], f"{lab}: 要確認/出典注記が無い")
    rids = [r.get("id") for r in f.get("research_refs", [])]
    check(set(rids) == {"HZ-01", "SS-85", "SHY-097"}, f"{lab}: research_refs が3出典でない: {rids}")
    if f["era"] == "wudai":
        check(len(f["source_refs"]) >= 1, f"{lab}: 五代門の河南志 source_refs が空")
        for r in f["source_refs"]:
            hz_ref_ok8(r, lab)
    else:
        check(f["name"] == "關門" or len(f["source_refs"]) >= 1, f"{lab}: 北宋門の河南志 source_refs が空")
        if f["name"] == "關門":
            check(f["source_refs"] == [] and f["source_work"] == "宋史" and f.get("source_kind") == "外城門補遺", f"{lab}: 關門の出典構成が不正")
            check("西一門" in f["description"] or "西一門" in f["note"] or "西一門" in f["description"] + " ".join(r["quote"] for r in f["research_refs"]), f"{lab}: 宋史の西一門記事が無い")
        else:
            for r in f["source_refs"]:
                hz_ref_ok8(r, lab)
check(any(f["name"] == "永通門" and "周廣順" in f["note"] and "宋初" in f["note"] for f in og_wd), "五代・永通門の周廣順/宋初注記が無い")
check(any(f["name"] == "羅門" and "永通" in f["note"] and "宋初" in f["note"] for f in og_sg), "北宋・羅門の永通門交代注記が無い")
check(any(f["name"] == "建春門" and "永通" in f["note"] for f in og_sg), "北宋・建春門の永通門交代注記が無い")
check(any(f["name"] == "關門" and any("宋史" in r["work"] for r in f["research_refs"]) for f in og_sg), "北宋・關門の宋史研究出典が無い")
# 件数（既存の五代・北宋施設を含む）
check(ej["eras"]["wudai"]["summary"]["facilities_total"] == 38 and ej["eras"]["wudai"]["summary"]["by_kind"]["門"] == 21 and ej["eras"]["wudai"]["summary"]["by_confidence"] == {"高": 0, "中": 30, "低": 8}, "五代の外城門追加後の件数が想定外")
check(ej["eras"]["song"]["summary"]["facilities_total"] == 124 and ej["eras"]["song"]["summary"]["by_kind"]["門"] == 52 and ej["eras"]["song"]["summary"]["by_confidence"] == {"高": 0, "中": 35, "低": 89}, "北宋の外城門追加後の件数が想定外")
check(ej["eras"]["sui"]["summary"]["facilities_total"] == 152 and eh["eras"]["houhan"]["summary"]["facilities_total"] == 199 and eh["eras"]["wei"]["summary"]["facilities_total"] == 51 and eh["eras"]["jin"]["summary"]["facilities_total"] == 248, "外城門追加で他レイヤーの確定値が変わった")

# UI 配線
for tok in [".outer-gate-source"]:
    check(tok in css, f"style.css に外城門のクラス {tok} が無い")
for tok in ["outer_gate", "research_refs", "outer-gate-source", "外城門研究校注", "外城門（追加調査）", "外城門補遺", "宋史地理志", "永通門は周廣順中猶存", "羅門", "關門"]:
    check(tok in js, f"app.js に外城門機能 {tok} が無い")

# README・報告書・ガイド・スクリーンショット
for tok in ["追加調査: 五代・北宋の外城門", "五代の外城門（8門）", "北宋の外城門（9門）", "定鼎門・長夏門・厚載門・上東門・建春門・永通門・安喜門・徽安門",
            "關門", "永通門", "羅門", "宋史", "河南志", "施設30→38", "施設88→89", "高0・中30・低8", "高0・中11・低78",
            "docs/outer_gates_wudai.png", "docs/outer_gates_song.png", "docs/outer_gates_card.png", "25ファイル", "8.61MB", "エラー0件"]:
    check(tok in readme, f"README.md に外城門の記載が無い: {tok}")
for tok in ["五代・北宋の外城門", "五代の外城門8門", "北宋の外城門", "關門", "永通門", "羅門", "宋史", "施設30→38", "施設88→89",
            "docs/outer_gates_wudai.png", "docs/outer_gates_song.png", "docs/outer_gates_card.png", "25ファイル", "8.61MB"]:
    check(tok in report, f"data/volumes.md に外城門の記載が無い: {tok}")
for tok in ["五代・北宋の外城門", "五代の外城8門", "北宋の外城9門", "定鼎・長夏・厚載・上東・建春・永通・安喜・徽安", "關門", "宋史", "宋會要", "五代施設38", "北宋施設89"]:
    check(tok in gh, f"guide.html に外城門の記載が無い: {tok}")
for name in ["outer_gates_wudai.png", "outer_gates_song.png", "outer_gates_card.png"]:
    spog = ROOT / "docs" / name
    check(spog.is_file(), f"docs/{name} が無い")
    if spog.is_file():
        b = spog.read_bytes()
        check(b[:8] == b"\x89PNG\r\n\x1a\n" and len(b) > 20000, f"docs/{name} がPNGでないか小さすぎる: {len(b)} bytes")

# ---------- 21. Issue #12 北宋レイヤー充実（坊注再抽出＋洛陽名園記19園） ----------
after_issue12 = checks
t12_required = [
    "data/song_reenrich_spec.json",
    "docs/issue12_song_reenrich.png", "docs/issue12_garden_card.png", "docs/issue12_wudai_candidates.png",
]
for f in t12_required:
    check((ROOT / f).is_file(), f"Issue #12 必須ファイルが無い: {f}")
tg12 = subprocess.run([sys.executable, "-X", "utf8", str(ROOT / "scripts" / "generate_era_layers.py"), "--check"],
                      capture_output=True, text=True, encoding="utf-8", errors="replace")
check(tg12.returncode == 0, f"generate_era_layers.py --check（Issue #12 後）失敗: {(tg12.stdout or '') + (tg12.stderr or '')}")
bp12 = subprocess.run([sys.executable, "-X", "utf8", str(ROOT / "scripts" / "build_public.py"), "--check"],
                      capture_output=True, text=True, encoding="utf-8", errors="replace")
check(bp12.returncode == 0, f"build_public.py --check（Issue #12 後）失敗: {(bp12.stdout or '') + (bp12.stderr or '')}")

srs12 = load(ROOT / "data" / "song_reenrich_spec.json")
sr12 = ej["song_reenrich"]
sg12 = [f for f in ej["eras"]["song"]["facilities"]]
sg_ids12 = {f["id"] for f in sg12}
sg_names12 = {f["name"] for f in sg12}
check(sr12["counts"] == {"henanzhi_new": 16, "gardens_total": 19, "gardens_placed": 8, "gardens_unplaced": 11, "song_new_total": 35, "wudai_candidates": 28, "existing_notes": 5}, f"北宋充実の件数が想定外: {sr12['counts']}")
check(sr12["source"]["work"] == "洛陽名園記" and sr12["source"]["author"] == "李格非" and "wikisource" in sr12["source"]["url"], "洛陽名園記の書誌情報が不正")
check("底本未確定" in sr12["source"]["base_text"] + sr12["source"]["note"] and "現代校注本" in sr12["source"]["note"], "洛陽名園記の底本未確定/現代校注本注記が無い")
# 坊注再抽出16件
hz_new12 = [f for f in sg12 if f.get("source_kind") == "坊注再抽出"]
check(len(hz_new12) == 16, f"坊注再抽出の北宋追加が16件でない: {len(hz_new12)}")
hz_expected12 = {"慶福尼院", "長興保壽禪院", "福勝禪院", "天慶尼院", "應天禪院", "嚴因院", "廣順洪福尼院", "大雲寺", "天女尼寺", "全真觀（崇聖宮）", "太微宮", "張全義祠堂", "文彥博家廟", "魏仁浦園", "張齊賢園", "溫仲舒園"}
check({f["name"] for f in hz_new12} == hz_expected12, f"坊注再抽出16件の顔ぶれが想定外: {sorted({f['name'] for f in hz_new12})}")
ward_rects = {f["name"]: f["rect"] for f in fg9}
for f in hz_new12:
    lab = f"坊注再抽出 {f['name']}"
    check(f["source_work"] == "河南志" and f["source_layer"] == hz_label, f"{lab}: 出典層が不正")
    check(f["status"] == "配置" and f["confidence"] == "中", f"{lab}: 配置/確度が不正")
    check(f["place_type"] == "ward" and f["ward_id"] in {x["id"] for x in fg9} and f["ward_name"] in ward_rects, f"{lab}: 坊配置が不正")
    check(len(f["source_refs"]) >= 1, f"{lab}: 行refが空")
    for r in f["source_refs"]:
        hz_ref_ok8(r, lab)
    if f["source_refs"]:
        check(f["source_text"] == f["source_refs"][0]["source_text"] and f["link"] == f["source_refs"][0]["link"], f"{lab}: source_text/link が先頭refと不一致")
    rr12 = ward_rects.get(f["ward_name"], {})
    if rr12:
        check(rr12["x"] - 0.02 <= f["x"] <= rr12["x"] + rr12["w"] + 0.02 and rr12["y"] - 0.02 <= f["y"] <= rr12["y"] + rr12["h"] + 0.02, f"{lab}: 坊セル外の座標")
    check("要確認" in f["note"] and ("宋" in f["era_basis"] or "宋" in f["note"]), f"{lab}: 宋存続/要確認注記が無い")
# 五代候補28件（分離）
cands12 = ej["eras"]["wudai"].get("temple_candidates", [])
check(len(cands12) == 28 and sr12["counts"]["wudai_candidates"] == 28, f"五代候補が28件でない: {len(cands12)}")
check({c["name"] for c in cands12} == {c["name"] for c in srs12["wudai_candidates"]}, "五代候補の顔ぶれがspecと不一致")
check(not (set(c["name"] for c in cands12) & sg_names12), f"五代候補が北宋施設に混入している: {sorted(set(c['name'] for c in cands12) & sg_names12)}")
check(not (set(c["name"] for c in cands12) & {f["name"] for f in ej["eras"]["wudai"]["facilities"]}), "五代候補が五代レイヤーの既存マーカーと重複している")
for c in cands12:
    lab = f"五代候補 {c['name']}"
    check(c["status"] == "五代候補（北宋存続未確認）" and c["line_id"].startswith("L"), f"{lab}: status/行IDが不正")
    check(len(c["source_refs"]) >= 1 and c["source_text"] and c["link"] == f"../../河南志/index.html#{c['line_id']}", f"{lab}: 出典情報が不正")
    for r in c["source_refs"]:
        hz_ref_ok8(r, lab)
    check("要確認" in c["note"] and "宋存続未確認" in c["note"], f"{lab}: 未確認注記が無い")
# 洛陽名園記19園
gardens12 = [f for f in sg12 if f.get("source_kind") == "洛陽名園記"]
check(len(gardens12) == 19 and sr12["counts"]["gardens_total"] == 19, f"洛陽名園記の園が19件でない: {len(gardens12)}")
g_names12 = ["富鄭公園", "董氏西園", "董氏東園", "環谿", "劉氏園", "叢春園", "天王院花園子", "歸仁園", "苗帥園", "趙韓王園", "李氏仁豐園", "松島", "東園", "紫金臺張氏園", "水北胡氏園", "大字寺園", "獨樂園", "湖園", "呂文穆園"]
check([f["name"] for f in gardens12] == sr12["garden_names"] and set(f["name"] for f in gardens12) == set(g_names12), f"洛陽名園記19園の名前一覧が想定外: {[f['name'] for f in gardens12]}")
placed12 = [f for f in gardens12 if f["status"] == "配置"]
unplaced12 = [f for f in gardens12 if f["status"] == "未配置"]
check(len(placed12) == 8 and len(unplaced12) == 11, f"洛陽名園記の配置8/未配置11が不一致: {len(placed12)}/{len(unplaced12)}")
check({f["name"] for f in placed12} == {"歸仁園", "苗帥園", "趙韓王園", "李氏仁豐園", "松島", "大字寺園", "湖園", "呂文穆園"}, f"配置8園の顔ぶれが想定外: {sorted(f['name'] for f in placed12)}")
check({f["name"] for f in unplaced12} == {"富鄭公園", "董氏西園", "董氏東園", "環谿", "劉氏園", "叢春園", "天王院花園子", "東園", "紫金臺張氏園", "水北胡氏園", "獨樂園"}, f"未配置11園の顔ぶれが想定外: {sorted(f['name'] for f in unplaced12)}")
garden_ward12 = {"歸仁園": "歸仁坊", "苗帥園": "會節坊", "趙韓王園": "從善坊", "李氏仁豐園": "睦仁坊", "松島": "睦仁坊", "大字寺園": "履道坊", "湖園": "集賢坊", "呂文穆園": "集賢坊"}
for f in gardens12:
    lab = f"洛陽名園記 {f['name']}"
    check(f["kind"] == "池園" and f["source_category"] == "池園" and f.get("garden") is True, f"{lab}: 種別/園フラグが不正")
    check(bool(f.get("owner")), f"{lab}: 所有者・来歴が空")
    check(f["source_work"] == "洛陽名園記" and "洛陽名園記" in f["source_layer"] and "底本未確定" in f["source_layer"], f"{lab}: 出典層が不正")
    check(f["requires_review"] is True and "要確認" in f["note"] and "底本未確定" in f["note"] and "元代重編本系統" in f["note"], f"{lab}: 要確認/底本未確定/河南志注記が無い")
    check(len(f.get("research_refs", [])) == 1, f"{lab}: research_refs が1件でない")
    if f.get("research_refs"):
        r = f["research_refs"][0]
        check(r["work"] == "洛陽名園記" and r["chapter"] == "洛陽名園記 " + f["book_name"], f"{lab}: research_ref の書名/章が不正")
        check(len(r["quote"]) >= 12 and "wikisource" in r["url"] and "底本未確定" in r["base_text"] + r["note"], f"{lab}: 引文/URL/底本が不正")
        check(f["description"] == r["full_quote"] and len(r["full_quote"]) >= 30, f"{lab}: 説明文が名園記全文と不一致")
    for r in f.get("source_refs", []):
        hz_ref_ok8(r, f"{lab} 河南志ref")
    if f["status"] == "配置":
        check(f["place_type"] == "ward" and f["ward_name"] == garden_ward12[f["name"]] and f["confidence"] == "中", f"{lab}: 坊配置/確度が不正")
        rr12 = ward_rects.get(f["ward_name"], {})
        if rr12:
            check(rr12["x"] - 0.02 <= f["x"] <= rr12["x"] + rr12["w"] + 0.02 and rr12["y"] - 0.02 <= f["y"] <= rr12["y"] + rr12["h"] + 0.02, f"{lab}: 坊セル外の座標")
    else:
        check(f["x"] is None and f["y"] is None and f["confidence"] == "低" and "位置" in f["unplaced_reason"] and "要確認" in f["unplaced_reason"], f"{lab}: 未配置の座標/確度/理由が不正")
# 既存北宋89件の保持（外城門9・既存重複5を含む）
check(len([f for f in sg12 if f.get("outer_gate")]) == 9, "既存北宋の外城門9門が保持されていない")
for nm in ("太平禪院", "羅漢殿", "土星觀", "應天院廨院", "羅漢閣"):
    f = next((x for x in sg12 if x["name"] == nm), None)
    check(f is not None and "reenrich_note" in f and "坊注再抽出" in f["note"], f"既存北宋 {nm} の坊注再抽出注記が無い")
    if f:
        check(f["name"] not in [g["name"] for g in hz_new12], f"既存北宋 {nm} が重複追加されている")
# 件数（北宋124）と他レイヤー不変
check(ej["eras"]["song"]["summary"]["facilities_total"] == 124 and ej["eras"]["song"]["summary"]["placed"] == 113 and ej["eras"]["song"]["summary"]["unplaced"] == 11, f"北宋の124/配置113/未配置11が不一致")
check(ej["eras"]["song"]["summary"]["by_confidence"] == {"高": 0, "中": 35, "低": 89}, f"北宋の確度が高0/中35/低89でない: {ej['eras']['song']['summary']['by_confidence']}")
check(ej["eras"]["song"]["summary"]["by_kind"] == {"宮殿": 25, "門": 52, "官署": 7, "池園": 23, "礼制": 3, "邸宅": 1, "観": 3, "寺": 10}, f"北宋の種別が想定外: {ej['eras']['song']['summary']['by_kind']}")
check(ej["eras"]["wudai"]["summary"]["facilities_total"] == 38 and ej["eras"]["sui"]["summary"]["facilities_total"] == 152 and eh["eras"]["houhan"]["summary"]["facilities_total"] == 199 and eh["eras"]["wei"]["summary"]["facilities_total"] == 51 and eh["eras"]["jin"]["summary"]["facilities_total"] == 248, "Issue #12 で他レイヤーの確定値が変わった")

# UI 配線
for tok in ['id="era-unplaced-btn"', 'id="era-wudai-candidates-btn"']:
    check(tok in ih, f"index.html に Issue #12 要素 {tok} が無い")
for tok in [".garden-source"]:
    check(tok in css, f"style.css に Issue #12 クラス {tok} が無い")
for tok in ["坊注再抽出", "洛陽名園記", "garden-source", "reenrich_note", "showEraUnplaced", "showEraWudaiCandidates",
            "temple_candidates", "五代候補", "亭臺は説明に含む", "未配置", "底本未確定", "era-wudai-candidates-btn"]:
    check(tok in js, f"app.js に Issue #12 機能 {tok} が無い")

# README・報告書・ガイド・スクリーンショット
for tok in ["Issue #12", "坊注再抽出", "洛陽名園記", "19園", "16件", "28件", "施設89→124", "配置113", "未配置11",
            "中35", "低89", "五代候補", "docs/issue12_song_reenrich.png", "docs/issue12_garden_card.png",
            "docs/issue12_wudai_candidates.png", "25ファイル", "8.91MB", "data/song_reenrich_spec.json", "底本未確定", "エラー0件"]:
    check(tok in readme, f"README.md に Issue #12 の記載が無い: {tok}")
for tok in ["Issue #12", "坊注再抽出", "洛陽名園記", "19園", "北宋 施設89→124", "中35", "低89", "五代候補28件",
            "docs/issue12_song_reenrich.png", "docs/issue12_garden_card.png", "docs/issue12_wudai_candidates.png", "25ファイル", "8.91MB"]:
    check(tok in report, f"data/volumes.md に Issue #12 の記載が無い: {tok}")
for tok in ["北宋レイヤー充実", "洛陽名園記", "19園", "124", "坊注再抽出", "五代候補", "28件", "底本未確定"]:
    check(tok in gh, f"guide.html に Issue #12 の記載が無い: {tok}")
for name in ["issue12_song_reenrich.png", "issue12_garden_card.png", "issue12_wudai_candidates.png"]:
    sp12 = ROOT / "docs" / name
    check(sp12.is_file(), f"docs/{name} が無い")
    if sp12.is_file():
        b = sp12.read_bytes()
        check(b[:8] == b"\x89PNG\r\n\x1a\n" and len(b) > 20000, f"docs/{name} がPNGでないか小さすぎる: {len(b)} bytes")

# ---------- 22. Issue #13 洛陽名園記19園カード 出典節・和訳行アンカー ----------
after_issue13 = checks
MYJ13 = ROOT.parent.parent / "洛陽名園記"
t13_required = [
    "docs/issue13_garden_card_375.png", "docs/issue13_huyuan_375.png", "docs/issue13_garden_card_pc.png",
]
for f in t13_required:
    check((ROOT / f).is_file(), f"Issue #13 必須ファイルが無い: {f}")
check((MYJ13 / "和訳" / "洛陽名園記_和訳.json").is_file() and (MYJ13 / "解説" / "GIS対応表.json").is_file()
      and (MYJ13 / "index.html").is_file(), "洛陽名園記プロジェクトの参照ファイルが無い")
myj_hy13 = load(MYJ13 / "和訳" / "洛陽名園記_和訳.json")
myj_rows13 = {r["line_id"]: r for r in myj_hy13["rows"]}
check(len(myj_rows13) == 416 and myj_hy13["stats"]["total_lines"] == 416 and myj_hy13["stats"]["translated_lines"] == 416,
      f"洛陽名園記の和訳行が416行でない: {len(myj_rows13)}")
myj_html13 = (MYJ13 / "index.html").read_text(encoding="utf-8")
check(all(f'id="{lid}"' in myj_html13 for lid in ("L001", "L195", "L324", "L416")), "洛陽名園記 index.html に行アンカーが無い")
check('data-ann-id="A02"' in myj_html13, "洛陽名園記 index.html に校注 A02 が無い")
gis13 = load(MYJ13 / "解説" / "GIS対応表.json")
check(gis13["total"] == 19 and gis13["counts"] == {"対応": 2, "推定": 6, "未収録": 11}
      and gis13["gis_placed"] == 8 and gis13["gis_unplaced"] == 11, f"GIS対応表の件数が想定外: {gis13.get('counts')}")
gis13_by_id = {r["gis_id"]: r for r in gis13["rows"]}
check(set(gis13_by_id) == {f["source_id"] for f in gardens12}, "GIS対応表と北宋19園のIDが不一致")
lu13 = srs12["luoyang_mingyuan"]
check("四庫全書本" in lu13["base_text"] and "底本未確定" in lu13["base_text"] and lu13["revid"] == 14234065,
      "洛陽名園記メタの底本情報が四庫全書本暫定でない")
check(lu13["translation_url"] == "../../洛陽名園記/index.html" and lu13["translation_lines"] == 416,
      "洛陽名園記メタの和訳URL/行数が不正")
check(lu13["gis_counts"] == {"対応": 2, "推定": 6, "未収録": 11}, "洛陽名園記メタのGIS対応表件数が不正")
g13_anchor = {
    "MYJ-01": "L071", "MYJ-02": "L111", "MYJ-03": "L130", "MYJ-04": "L147", "MYJ-05": "L162",
    "MYJ-06": "L172", "MYJ-07": "L185", "MYJ-08": "L195", "MYJ-09": "L204", "MYJ-10": "L232",
    "MYJ-11": "L242", "MYJ-12": "L254", "MYJ-13": "L268", "MYJ-14": "L275", "MYJ-15": "L282",
    "MYJ-16": "L301", "MYJ-17": "L313", "MYJ-18": "L324", "MYJ-19": "L351",
}
g13_gis_expected = {
    "MYJ-01": "未収録", "MYJ-02": "未収録", "MYJ-03": "未収録", "MYJ-04": "未収録", "MYJ-05": "未収録",
    "MYJ-06": "未収録", "MYJ-07": "未収録", "MYJ-08": "対応", "MYJ-09": "推定", "MYJ-10": "推定",
    "MYJ-11": "推定", "MYJ-12": "推定", "MYJ-13": "未収録", "MYJ-14": "未収録", "MYJ-15": "未収録",
    "MYJ-16": "対応", "MYJ-17": "未収録", "MYJ-18": "推定", "MYJ-19": "推定",
}
for f in gardens12:
    sid13 = f["source_id"]
    lab = f"Issue13 洛陽名園記 {f['name']}"
    r = f["research_refs"][0]
    grow = gis13_by_id[sid13]
    check(f["book_name"] == grow["name"] and r["book_name"] == f["book_name"], f"{lab}: 正本名がGIS対応表と不一致")
    check(r["chapter"] == "洛陽名園記 " + f["book_name"], f"{lab}: chapter が正本名でない")
    exp_url = f"../../洛陽名園記/index.html#{g13_anchor[sid13]}"
    check(r["translation_url"] == exp_url, f"{lab}: 和訳行アンカーが想定外: {r.get('translation_url')}")
    anchor13 = r["translation_url"].split("#")[-1]
    check(anchor13 in myj_rows13 and f'id="{anchor13}"' in myj_html13, f"{lab}: 和訳行アンカー {anchor13} が和訳ページに無い")
    lns13 = r.get("line_ids", [])
    check(lns13 and lns13[0] == anchor13 and all(l in myj_rows13 for l in lns13), f"{lab}: 主要句の行IDが不正: {lns13}")
    if lns13 and all(l in myj_rows13 for l in lns13):
        check(r["quote"] == "／".join(myj_rows13[l]["original"] for l in lns13), f"{lab}: 主要句が四庫全書本の原文行と不一致")
    sec_rows13 = [x for x in myj_hy13["rows"] if x["section"] == f["book_name"] and x["kind"] == "prose"]
    check(bool(sec_rows13) and r["full_quote"] == "".join(x["original"] for x in sec_rows13),
          f"{lab}: 園条全文が四庫全書本と不一致")
    check(f["description"] == r["full_quote"], f"{lab}: description が園条全文と不一致")
    check("四庫全書本" in r["base_text"] and "底本未確定" in r["base_text"] and "revid 14234065" in r["base_text"]
          and "(四庫全書本)" in r["url"], f"{lab}: 出典節の底本（四庫全書本暫定・底本未確定）が不正")
    check("底本未確定" in r["base_text"] + r["note"] and "現代校注本の本文は使用していない" in r["note"] and "／" in r["note"],
          f"{lab}: 底本未確定/現代校注本不使用/行区切りの注記が無い")
    check(r["gis_status"] == g13_gis_expected[sid13] and r["gis_status"] == grow["status"], f"{lab}: GIS対応表 status が不正")
    check(r["gis_clue"] == grow["clue"] and r["gis_note"] == grow["note"], f"{lab}: GIS対応表の clue/note が転記されていない")
    check(f["requires_review"] is True and "要確認" in f["note"], f"{lab}: 要確認表示が無い")
    if r["gis_status"] == "対応":
        check(f["status"] == "配置" and f["confidence"] == "中" and f["ward_name"] == grow["gis_ward"]
              and "GIS対応表: 対応" in f["basis"] and "要確認" in f["basis"], f"{lab}: 対応（配置）の状態/根拠が不正")
    elif r["gis_status"] == "推定":
        check(f["status"] == "配置" and f["confidence"] == "中" and f["ward_name"] == grow["gis_ward"]
              and "GIS対応表: 推定" in f["basis"] and "要確認" in f["basis"], f"{lab}: 推定配置の要確認表示/根拠が不正")
    else:
        check(f["status"] == "未配置" and f["confidence"] == "低" and f["x"] is None and f["y"] is None and f["place_type"] == ""
              and "未収録" in f["unplaced_reason"] and "要確認" in f["unplaced_reason"], f"{lab}: 未収録（未配置）の状態が不正")
    if f["name"] != f["book_name"]:
        check((f["name"], f["book_name"]) in (("苗帥園", "苖帥園"), ("呂文穆園", "吕文穆園")),
              f"{lab}: 正本表記とGIS表記の異同が想定外")
# GIS対応表の区分件数とレイヤー状態（格上げなし）
check(sum(1 for f in gardens12 if f["research_refs"][0]["gis_status"] == "対応") == 2, "対応が2件でない")
check(sum(1 for f in gardens12 if f["research_refs"][0]["gis_status"] == "推定") == 6, "推定が6件でない")
check(sum(1 for f in gardens12 if f["research_refs"][0]["gis_status"] == "未収録") == 11, "未収録が11件でない")
check(sum(1 for f in gardens12 if f["status"] == "配置") == 8 and sum(1 for f in gardens12 if f["status"] == "未配置") == 11,
      "19園の配置8/未配置11が変わった")
check(all(f["confidence"] == "中" for f in gardens12 if f["status"] == "配置")
      and all(f["confidence"] == "低" for f in gardens12 if f["status"] == "未配置"), "19園の確度が変わった")
check(len(gardens12) == 19, f"19園の件数が不正: {len(gardens12)}")
# 湖園「兼六」句の異同・校注行リンク
col13 = [f for f in gardens12 if f["research_refs"][0].get("collation")]
check([f["name"] for f in col13] == ["湖園"], f"校注情報を持つ園が湖園のみでない: {[f['name'] for f in col13]}")
if col13:
    h18 = col13[0]
    r18 = h18["research_refs"][0]
    c18 = r18["collation"]
    check(c18["id"] == "A02" and c18["title"] == "湖園「兼六」句", "湖園校注のID/表題が不正")
    check(c18["anchor_line"] == "L324" and c18["url"] == "../../洛陽名園記/index.html#L324", "湖園校注行リンクが不正")
    check(c18["line_ids"] == ["L324", "L325", "L326", "L327"] and all(l in myj_rows13 for l in c18["line_ids"]),
          "湖園校注の行IDが不正")
    check(r18["line_ids"] == ["L324", "L325", "L326", "L327"] and "兼此六者惟湖園而巳" in r18["quote"], "湖園の主要句が兼六句でない")
    check("少蒼古" in c18["base"] and "艱眺望" in c18["base"] and "正本" in c18["note"] and "異同" in c18["note"]
          and "要確認" in c18["note"], "湖園校注の正本（少蒼古・艱眺望）異同の記載が無い")
    check("聞見後錄" in c18["note"] and any("聞見後錄" in v["witness"] and "乏蒼古" in v["text"] and "無眺望" in v["text"]
                                             for v in c18["variants"]), "湖園校注に聞見後錄（乏蒼古・無眺望）の異同が無い")
    check("說郛" in c18["note"] and any("說郛" in v["witness"] for v in c18["variants"]), "湖園校注に說郛の異同が無い")
# 既存層の確定値不変（Issue #13 は新規マーカー・件数変更なし）
check(ej["eras"]["song"]["summary"]["facilities_total"] == 124 and ej["eras"]["song"]["summary"]["placed"] == 113
      and ej["eras"]["song"]["summary"]["unplaced"] == 11, "Issue #13 で北宋124/113/11が変わった")
check(ej["eras"]["song"]["summary"]["by_confidence"] == {"高": 0, "中": 35, "低": 89}
      and ej["eras"]["song"]["summary"]["by_kind"] == {"宮殿": 25, "門": 52, "官署": 7, "池園": 23, "礼制": 3, "邸宅": 1, "観": 3, "寺": 10},
      "Issue #13 で北宋の確度/種別が変わった")
check(ej["eras"]["wudai"]["summary"]["facilities_total"] == 38 and ej["eras"]["sui"]["summary"]["facilities_total"] == 152
      and eh["eras"]["houhan"]["summary"]["facilities_total"] == 199 and eh["eras"]["wei"]["summary"]["facilities_total"] == 51
      and eh["eras"]["jin"]["summary"]["facilities_total"] == 248, "Issue #13 で他レイヤーが変わった")
# UI 配線・CSS
for tok in ["translation_url", "garden-line-link", "garden-collation", "garden-fulltext", "garden-gis",
            "正本表記", "園条の主要句", "校注行", "四庫全書本暫定", "和訳行", "garden-main-quote",
            "底本: ", "引文テキストを開く", "gis_status", "gis_clue"]:
    check(tok in js, f"app.js に Issue #13 機能 {tok} が無い")
for tok in [".garden-line-link", ".garden-collation", ".garden-fulltext", ".garden-gis", ".garden-main-quote",
            ".garden-collation-link", ".garden-gis-badge", "@media (max-width: 480px)"]:
    check(tok in css, f"style.css に Issue #13 クラス {tok} が無い")
check("和訳行アンカー" in js or "和訳行" in js, "app.js に和訳行アンカー表記が無い")
# README・報告書・ガイド・スクリーンショット
for tok in ["Issue #13", "洛陽名園記", "19園", "和訳行", "四庫全書本暫定", "底本未確定", "GIS対応表",
            "対応2", "推定6", "未収録11", "湖園", "兼六", "少蒼古", "艱眺望", "乏蒼古", "無眺望", "校注行",
            "375px", "docs/issue13_garden_card_375.png", "docs/issue13_huyuan_375.png", "docs/issue13_garden_card_pc.png"]:
    check(tok in readme, f"README.md に Issue #13 の記載が無い: {tok}")
for tok in ["Issue #13", "洛陽名園記", "19園", "和訳行", "四庫全書本暫定", "底本未確定", "GIS対応表",
            "対応2", "推定6", "未収録11", "湖園", "兼六", "校注行", "375px",
            "docs/issue13_garden_card_375.png", "docs/issue13_huyuan_375.png", "docs/issue13_garden_card_pc.png"]:
    check(tok in report, f"data/volumes.md に Issue #13 の記載が無い: {tok}")
for name in ["issue13_garden_card_375.png", "issue13_huyuan_375.png", "issue13_garden_card_pc.png"]:
    sp13 = ROOT / "docs" / name
    if sp13.is_file():
        b = sp13.read_bytes()
        check(b[:8] == b"\x89PNG\r\n\x1a\n" and len(b) > 20000, f"docs/{name} がPNGでないか小さすぎる: {len(b)} bytes")

# ---------- 24. Issue #14 外郭城門の注記追加（西壁に門なし・外郭8門） ----------
after_issue14 = checks
check((ROOT / "docs" / "issue14_legend_375.png").is_file(), "Issue #14 必須ファイルが無い: docs/issue14_legend_375.png")
for tok in ["外郭城門は8門（南3・東3・北2）で西壁に門はない", "麗景門は金代以降の洛陽城の西門", "隋唐外郭の西門ではない"]:
    check(tok in ih, f"index.html に Issue #14 の外郭城門注記が無い: {tok}")
    check(tok in js, f"app.js に Issue #14 の外郭城門注記が無い: {tok}")
check(ih.count("外郭城門は8門（南3・東3・北2）で西壁に門はない") >= 5,
      f"index.html の外郭城門注記が唐・隋五代北宋の各注記に行き渡っていない: {ih.count('外郭城門は8門（南3・東3・北2）で西壁に門はない')}")
check("西1關門" in js and "關門を補遺表示" in js and "關門を補遺表示" in ih, "北宋の關門異同の注記が無い")
for tok in ["外郭城門は8門（南3・東3・北2）で西壁に門はない", "麗景門は金代以降の洛陽城の西門", "隋唐外郭の西門ではない",
            "長夏門", "定鼎門", "厚載門", "上東門", "建春門", "永通門", "安喜門", "徽安門", "羅門", "接喜門",
            "關門", "要確認"]:
    check(tok in gh, f"guide.html に Issue #14 の外郭城門注記が無い: {tok}")

# 既存門レコードの照合（変更しない。結果を記録・検証）
# 唐: tang.json gates 8（南3・東3・北2、西0）、麗景門は皇城（太微城）
tg14 = tj.get("gates", [])
check(len(tg14) == 8, f"唐レイヤーの外郭門が8門でない: {len(tg14)}")
check([g["name"] for g in tg14] == ["定鼎門", "長夏門", "厚載門", "上東門", "建春門", "永通門", "安喜門", "徽安門"],
      f"唐レイヤーの外郭門の顔ぶれが8門（定鼎・長夏・厚載・上東・建春・永通・安喜・徽安）と不一致: {[g['name'] for g in tg14]}")
sides14 = [g.get("side") for g in tg14]
check(sides14.count("south") == 3 and sides14.count("east") == 3 and sides14.count("north") == 2 and sides14.count("west") == 0,
      f"唐レイヤーの外郭門の面別が南3・東3・北2・西0でない: {sides14}")
check(all(g["name"] != "麗景門" for g in tg14), "唐レイヤーの外郭門に麗景門が含まれている")
tfj14 = tfj["facilities"]
tang_lj = [f for f in tfj14 if f.get("name") == "麗景門"]
check(len(tang_lj) >= 1 and all(f.get("area_name") == "皇城（太微城）" for f in tang_lj),
      "唐レイヤーの麗景門が皇城（太微城）の門になっていない")
check(all(f.get("status") != "配置" or f.get("place_type") != "outer" for f in tang_lj), "唐の麗景門が外郭門として配置されている")
# 五代: 外郭8門（南3・東3・北2、西0）
wd_og14 = [f for f in ej["eras"]["wudai"]["facilities"] if f.get("outer_gate")]
check(len(wd_og14) == 8, f"五代レイヤーの外郭門が8門でない: {len(wd_og14)}")
check({f["name"] for f in wd_og14} == {"定鼎門", "長夏門", "厚載門", "上東門", "建春門", "永通門", "安喜門", "徽安門"},
      f"五代レイヤーの外郭門の顔ぶれが不一致: {sorted(f['name'] for f in wd_og14)}")
wd_dirs14 = [f.get("direction") for f in wd_og14]
check(wd_dirs14.count("南") == 3 and wd_dirs14.count("東") == 3 and wd_dirs14.count("北") == 2 and wd_dirs14.count("西") == 0,
      f"五代レイヤーの外郭門の面別が南3・東3・北2・西0でない: {wd_dirs14}")
check(all(f["name"] != "麗景門" for f in wd_og14), "五代レイヤーの外郭門に麗景門が含まれている")
# 隋: 外郭8門（南3・東3・北2、西壁なし）。顔ぶれは河南志隋城闕古跡の既存抽出のまま（羅門・接喜門、永通門なし）
sui_og14 = [f for f in ej["eras"]["sui"]["facilities"] if f.get("kind") == "門" and f.get("area_name") == "外郭（隋・模式）"]
check(len(sui_og14) == 8, f"隋レイヤーの外郭門が8門でない: {len(sui_og14)}")
check({f["name"] for f in sui_og14} == {"定鼎門", "長夏門", "厚載門", "上東門", "羅門", "建春門", "接喜門", "徽安門"},
      f"隋レイヤーの外郭門の既存の顔ぶれが想定外: {sorted(f['name'] for f in sui_og14)}")
check(sum(1 for f in sui_og14 if f["y"] == 4500.0) == 3 and sum(1 for f in sui_og14 if f["x"] == 4600.0) == 3
      and sum(1 for f in sui_og14 if f["y"] == -3450.0) == 2, "隋レイヤーの外郭門の南3・東3・北2配置が不正")
check(all(f["x"] != -2100.0 for f in sui_og14), "隋レイヤーの外郭に西壁の門がある")
check(not any(f["name"] == "麗景門" for f in sui_og14), "隋レイヤーの外郭門に麗景門が含まれている")
sui_lj = [f for f in ej["eras"]["sui"]["facilities"] if f["name"] == "麗景門"]
check(len(sui_lj) == 1 and sui_lj[0].get("area_name") == "皇城（隋・太微城）", "隋レイヤーの麗景門が皇城（隋・太微城）の門になっていない")
# 北宋: 河南志・宋会要の8門（南3・東3・北2）＋宋史地理志の西1關門（補遺・異同）＝既存9門
sg_og14 = [f for f in ej["eras"]["song"]["facilities"] if f.get("outer_gate")]
check(len(sg_og14) == 9, f"北宋レイヤーの外郭門が既存9門でない: {len(sg_og14)}")
sg_base14 = [f for f in sg_og14 if f.get("source_kind") != "外城門補遺"]
sg_extra14 = [f for f in sg_og14 if f.get("source_kind") == "外城門補遺"]
check(len(sg_base14) == 8 and {f["name"] for f in sg_base14} == {"定鼎門", "長夏門", "厚載門", "上東門", "羅門", "建春門", "安喜門", "徽安門"},
      f"北宋の基本8門（河南志・宋会要）の顔ぶれが不一致: {sorted(f['name'] for f in sg_base14)}")
sg_dirs14 = [f.get("direction") for f in sg_base14]
check(sg_dirs14.count("南") == 3 and sg_dirs14.count("東") == 3 and sg_dirs14.count("北") == 2 and sg_dirs14.count("西") == 0,
      f"北宋の基本8門の面別が南3・東3・北2・西0でない: {sg_dirs14}")
check(len(sg_extra14) == 1 and sg_extra14[0]["name"] == "關門" and sg_extra14[0].get("direction") == "西"
      and sg_extra14[0].get("source_work") == "宋史", "北宋の宋史地理志による西1關門の補遺が保持されていない")
check(all(f["name"] != "麗景門" for f in sg_og14), "北宋レイヤーの外郭門に麗景門が含まれている")
song_lj = [f for f in ej["eras"]["song"]["facilities"] if f["name"] == "麗景門"]
check(len(song_lj) == 1 and song_lj[0].get("area_name") == "皇城（北宋）", "北宋レイヤーの麗景門が皇城（北宋）の門になっていない")
# 全レイヤーで外郭門に麗景門なし・麗景門は外郭門ではない
for ek14 in ("sui", "wudai", "song"):
    check(not any(f["name"] == "麗景門" and f.get("outer_gate") for f in ej["eras"][ek14]["facilities"]),
          f"{ek14} レイヤーで麗景門が外郭門扱いになっている")
# 確定値・他レイヤー不変（注記追加のみ・件数/データ変更なし）
check(ej["eras"]["sui"]["summary"]["facilities_total"] == 152 and ej["eras"]["wudai"]["summary"]["facilities_total"] == 38
      and ej["eras"]["song"]["summary"]["facilities_total"] == 124 and ej["eras"]["song"]["summary"]["placed"] == 113
      and ej["eras"]["song"]["summary"]["unplaced"] == 11, "Issue #14 で隋・五代・北宋の確定値が変わった")
check(ej["eras"]["song"]["summary"]["by_confidence"] == {"高": 0, "中": 35, "低": 89}, "Issue #14 で北宋の確度が変わった")
check(tfsum["total"] == 541 and tfsum["placed"] == 491 and tfsum["unplaced"] == 50
      and combined_total == 637 and combined_placed == 583 and combined_unplaced == 54, "Issue #14 で唐の確定値が変わった")
check(eh["eras"]["houhan"]["summary"]["facilities_total"] == 199 and eh["eras"]["wei"]["summary"]["facilities_total"] == 51
      and eh["eras"]["jin"]["summary"]["facilities_total"] == 248, "Issue #14 で後漢・魏・晉が変わった")
# README・報告書・スクリーンショット
for tok in ["Issue #14", "外郭城門は8門", "南3・東3・北2", "西壁に門はない", "麗景門", "金代以降", "隋唐外郭の西門ではない",
            "羅門", "接喜門", "永通門", "關門", "宋史", "375px", "docs/issue14_legend_375.png", "25ファイル", "8.95MB"]:
    check(tok in readme, f"README.md に Issue #14 の記載が無い: {tok}")
for tok in ["Issue #14", "外郭城門は8門", "南3・東3・北2", "西壁に門はない", "麗景門", "金代以降", "隋唐外郭の西門ではない",
            "羅門", "接喜門", "永通門", "關門", "375px", "docs/issue14_legend_375.png"]:
    check(tok in report, f"data/volumes.md に Issue #14 の記載が無い: {tok}")
sp14 = ROOT / "docs" / "issue14_legend_375.png"
if sp14.is_file():
    b = sp14.read_bytes()
    check(b[:8] == b"\x89PNG\r\n\x1a\n" and len(b) > 20000, f"docs/issue14_legend_375.png がPNGでないか小さすぎる: {len(b)} bytes")

# ---------- 23. 地図のピンチズーム対応（Pointer Events） ----------
after_pinch = checks
for tok in ["state.pointers", "activePointerIds", "startPinch", "updatePinch", "pointercancel",
            "Math.hypot", "gesturestart", "gesturechange", "MAX_VIEW_W_FACTOR"]:
    check(tok in js, f"ピンチズーム実装のトークンが app.js に無い: {tok}")
check(re.search(r"\bMAX_VIEW_FACTOR\b", js) is None, "app.js に未定義の MAX_VIEW_FACTOR 参照が残っている")
check("touch-action: none" in css, "css の #map に touch-action: none が無い")
# pointerdown ハンドラ内ではキャプチャしない（Issue #5）／ピンチは2本指検出で開始
pd22 = re.search(r"els\.svg\.addEventListener\('pointerdown',(.*?)els\.svg\.addEventListener\('pointermove'", js, re.S)
check(pd22 is not None and "startPinch()" in pd22.group(1) and "setPointerCapture" not in pd22.group(1),
      "pointerdown のピンチ開始/即時キャプチャ条件が不正")
# ピンチは startView に対する距離比で拡縮し、clampView/applyView を通す
up22 = re.search(r"function updatePinch\(\)(.*?)els\.svg\.addEventListener\('pointerdown'", js, re.S)
check(up22 is not None and "p.startDist / dist" in up22.group(1) and "clampView();" in up22.group(1)
      and "applyView();" in up22.group(1), "updatePinch の拡縮計算/クランプ/再描画が不正")
check("evt.pointerType === 'mouse'" in js, "マウス右クリック等を除外する pointerType 判定が無い")
# 既存のホイール・ボタン拡縮は維持
check("zoomAt(evt.clientX, evt.clientY" in js and "zoomAt(r.left + r.width / 2, r.top + r.height / 2, 0.75)" in js,
      "既存のホイール/ボタン拡縮が維持されていない")

# ---------- 出力 ----------
p1_checks = after_p1 - p0_checks
p2_checks = after_p2 - after_p1
p3_checks = after_p3 - after_p2
p4_checks = after_i5 - after_p3
p6_checks = after_i6 - after_i5
p7_checks = after_gates - after_i6
p8_checks = after_legend - after_gates
p9_checks = after_tang_east - after_legend
p10_checks = after_issue7 - after_tang_east
p11_checks = checks - after_issue7
p12_checks = checks - after_issue8
p13_checks = checks - after_issue9
p14_checks = checks - after_issue10
p15_checks = checks - after_issue11
p16_checks = after_issue13 - after_issue12
p18_checks = after_issue14 - after_issue13
p19_checks = after_pinch - after_issue14
p17_checks = checks - after_pinch
print("Validation (Phase 0 + Phase 1 + Phase 2 + Phase 3 + Issue #5 regression + Issue #6 Tang layer + city gates + collapsible legend + Tang east gates + Issue #7 facilities + Issue #8 Henan-Zhi + Issue #9 Era layers + Issue #10 Han-Wei-Jin layers + Issue #11 Jin yiwen + Outer gates + Issue #12 Song re-enrichment + pinch zoom)")
print(f"  Phase 0: checks {p0_checks} / errors {p0_errors}")
print(f"  Phase 1: checks {p1_checks}")
print(f"  fang: total {fj['summary']['total']} (里{fj['summary']['ri']}/坊{fj['summary']['fang']}) placed {fj['summary']['placed']} unplaced {fj['summary']['unplaced']} conf {fj['summary']['by_confidence']}")
print(f"  areas: {len(areas)} conf {dict(ac)} kinds {dict(ak)}")
print(f"  comparison: {len(rows)} rows {dict(st)}")
print(f"  Phase 2: checks {p2_checks}")
print(f"  places: total {pls['total']} by_kind {pls['by_kind']}")
print(f"          conf {pls['by_confidence']} status {pls['by_status']} temples {pls['temples']['by_subtype']}")
print(f"          by_volume " + " ".join(f"{v}:{pls['by_volume'][v]['total']}" for v in IDS))
print(f"  episodes: total {es['total']} {es['by_category']} facilities {es['facilities_with_episodes']} persons {es['unique_persons']}")
print(f"  Phase 3: checks {p3_checks}")
print(f"  streets: {sts['total']} {sts['by_confidence']} total_length {sts['total_length_m']}m")
print(f"  water: {wts['total']} {wts['by_confidence']} {wts['by_kind']}")
print(f"  FTP dry-run: {len(uploaded)} files / {sum((ROOT / u).stat().st_size for u in uploaded) / (1024 * 1024):.2f} MB")
print(f"  Issue #5 regression: checks {p4_checks}")
print(f"  Issue #6 Tang layer: checks {p6_checks}")
print(f"  Tang: fangs {tsum['fang_records']} entries (placed {tsum['fang_placed']} + reference {tsum['fang_alias_unplaced']}) markets {tsum['markets_total']} areas {tsum['areas_total']} linears {tsum['linears_total']} columns {tsum['columns_total']}")
print(f"        gaps: text {tj['gaps']['text_total_fangs']} fangs + 3 markets / material {tj['gaps']['material_fangs']} fangs = diff {tj['gaps']['difference']} (items {len(tj['gaps']['items'])}; placed 107 + missing 6 = 113)")
print(f"        crosswalk {tsum['crosswalk_items']} (要確認) / public data {len((ROOT / 'js' / 'public_data' / 'tang.json').read_bytes())} bytes")
print(f"  City gates layer: checks {p7_checks} / 13 gates (east {len(gate_east)} south {len(gate_south)} west {len(gate_west)} north {len(gate_north)}) on inner wall")
print(f"  Collapsible legend: checks {p8_checks} / default collapsed, compact controls 170x30px")
print(f"  Tang east gates: checks {p9_checks} / gates {len(tangs)} (east {[g['name'] for g in te_gates]})")
print(f"  Issue #7/8 facilities: checks {p10_checks}+{p11_checks} / 唐兩京城坊考 total {tfsum['total']} placed {tfsum['placed']} unplaced {tfsum['unplaced']} conf {tfsum['by_confidence']}")
print(f"  Issue #8 Henan-Zhi: fang links {len(hzj['fang_links'])} / facility links {sum(len(v) for v in hzj['facility_links'].values())} (GIS {len(hzj['facility_links'])}) / area links {len(hzj['area_links'])} / new facilities {hzsum['new_facilities_total']} (placed {hzsum['new_facilities_placed']} unplaced {hzsum['new_facilities_unplaced']} excluded {hzsum['excluded_unrecorded']})")
print(f"  combined Tang facilities: {combined_total} (placed {combined_placed} unplaced {combined_unplaced}) conf {dict(combined_conf)} / areas {tj['summary']['areas_total']}")
print(f"  Issue #9 Era layers: checks {p12_checks} / 河南志120坊 (matched {ej['fang_grid_summary']['matched_tang']} + extra {ej['fang_grid_summary']['extra_unrecorded']}) / 隋 {ej['eras']['sui']['summary']['facilities_total']} 五代 {ej['eras']['wudai']['summary']['facilities_total']} 北宋 {ej['eras']['song']['summary']['facilities_total']} / 金元参考 {len(ej['reference_gold_yuan'])}")
print(f"  Issue #10 Han-Wei-Jin layers: checks {p13_checks} / 後漢 {eh['eras']['houhan']['summary']['facilities_total']} (placed {eh['eras']['houhan']['summary']['placed']} unplaced {eh['eras']['houhan']['summary']['unplaced']}) 魏 {eh['eras']['wei']['summary']['facilities_total']} 晉 {eh['eras']['jin']['summary']['facilities_total']} (placed {eh['eras']['jin']['summary']['placed']} unplaced {eh['eras']['jin']['summary']['unplaced']}) / 周参考 {len(eh['reference_zhou'])} 金元参考 {len(eh['reference_gold_yuan'])} / 北魏同名 {eh['crosswalk_summary']['total']}")
print(f"  Issue #11 Jin yiwen: checks {p14_checks} / 引書 {yws11['citations_total']}・既存出典 {yws11['existing_cited_total']}・新規 {yws11['new_items_total']}（里{yws11['li_total']}・坊{yws11['fang_total']}・未配置{yws11['unplaced_new_total']}）・接続 {yws11['connections_total']}・異同 {yws11['variants_total']}")
print(f"  Outer gates: checks {p15_checks} / 五代 {len(og_wd)}門（施設{ej['eras']['wudai']['summary']['facilities_total']}）・北宋 {len(og_sg)}門（施設{ej['eras']['song']['summary']['facilities_total']}） / 宋史9門・河南志/宋会要8門の異同、永通→羅門、關門追加")
print(f"  Issue #12 Song re-enrich: checks {p16_checks} / 坊注再抽出 {len(hz_new12)}・洛陽名園記 {len(gardens12)}（配置{len(placed12)}・未配置{len(unplaced12)}）・五代候補 {len(cands12)} / 北宋 {ej['eras']['song']['summary']['facilities_total']}（配置{ej['eras']['song']['summary']['placed']}・未配置{ej['eras']['song']['summary']['unplaced']}）")
print(f"  Issue #13 洛陽名園記19園: checks {p18_checks} / 出典節・和訳行アンカー19件（四庫全書本暫定・底本未確定）・GIS対応表 対応2/推定6/未収録11・湖園「兼六」句校注A02（校注行L324）・北宋124不変")
print(f"  Issue #14 外郭城門注記: checks {p19_checks} / 外郭8門（南3・東3・北2・西壁なし）・麗景門は金代以降の西門（既存は皇城・夾城門） / 唐8・五代8・隋8（羅門・接喜門）・北宋8＋宋史關門1＝9 / 確定値不変")
print(f"  Pinch zoom: checks {p17_checks} / Pointer Events 2本指ピンチ拡縮・touch-action none・既存ホイール/ボタン維持")
print(f"  total checks: {checks} (Phase0 {p0_checks} + Phase1 {p1_checks} + Phase2 {p2_checks} + Phase3 {p3_checks} + Issue5 {p4_checks} + Issue6 {p6_checks} + Gates {p7_checks} + Legend {p8_checks} + TangEastGates {p9_checks} + Issue7 {p10_checks} + Issue8/9/10/11/OG/12/13/14/pinch {p11_checks}+{p12_checks}+{p13_checks}+{p14_checks}+{p15_checks}+{p16_checks}+{p18_checks}+{p19_checks}+{p17_checks}) / errors: {len(errors)}")
if errors:
    for e in errors:
        print("  ERROR:", e)
    sys.exit(1)
print("  OK")
