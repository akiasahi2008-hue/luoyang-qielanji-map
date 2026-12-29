# -*- coding: utf-8 -*-
"""Phase 0 (T0-2) 検証スクリプト。

- 親フォルダ ../原文, ../和訳, ../解説 は読み取り専用（変更しない）。
- data/phase0/*.json の件数・原文照合・和訳HTMLの row-N アンカー整合を検査する。
- 実行: python -X utf8 scripts/validate_phase0.py
"""
from __future__ import annotations

import json
import re
import sys
from collections import Counter, OrderedDict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT.parent
DATA = ROOT / "data" / "phase0"
IDS = ["序", "巻1", "巻2", "巻3", "巻4", "巻5"]

errors: list[str] = []
checks = 0


def check(cond: bool, msg: str) -> None:
    global checks
    checks += 1
    if not cond:
        errors.append(msg)


def load(name: str):
    return json.loads((DATA / name).read_text(encoding="utf-8"))


def read_lines(path: Path) -> list[str]:
    return [l.rstrip("\r\n") for l in path.read_text(encoding="utf-8-sig").splitlines() if l.strip()]


orig_lines = {cid: read_lines(SRC / "原文" / f"{cid}.txt") for cid in IDS}
ja_lines = {cid: read_lines(SRC / "和訳" / f"{cid}.txt") for cid in IDS}
html_text = {cid: (SRC / "和訳" / f"{cid}.html").read_text(encoding="utf-8-sig") for cid in IDS}
comm_text = {cid: (SRC / "解説" / f"{cid}.html").read_text(encoding="utf-8-sig") for cid in IDS}


def html_row_ids(cid: str) -> list[int]:
    return [int(x) for x in re.findall(r'id="row-(\d+)"', html_text[cid])]


def classify_row(ja: str, orig: str) -> str:
    so, sj = orig.strip(), ja.strip()
    if so.startswith("〔注〕") or sj.startswith("〔注〕"):
        return "note"
    if (
        len(so) <= 30
        and not re.match(r"^[0-9０-９]", so)
        and not so.endswith(("。", "！", "？", "」", "』", "）", "〕"))
    ):
        return "heading"
    return "body"


# ---------- 1. 原文・和訳の行対応とHTML ----------
line_info = {}
for cid in IDS:
    o, j = orig_lines[cid], ja_lines[cid]
    check(len(o) == len(j), f"{cid}: 原文行数 {len(o)} != 和訳行数 {len(j)}")
    check(len(o) >= 3, f"{cid}: 行数が少なすぎる")
    body_o, body_j = o[2:], j[2:]
    ids = html_row_ids(cid)
    check(ids == list(range(len(body_o))), f"{cid}: HTMLのrow-idが0..{len(body_o)-1}に一致しない")
    classes = [classify_row(jl, ol) for jl, ol in zip(body_j, body_o)]
    counts = Counter(classes)
    info = {
        "original_lines": len(o),
        "translation_lines": len(j),
        "body_rows": len(body_o),
        "note_rows": counts["note"],
        "heading_rows": counts["heading"],
        "heading_row_indices": [i for i, c in enumerate(classes) if c == "heading"],
        "note_html": len(re.findall(r'class="t-row is-note"', html_text[cid])),
        "heading_html": len(re.findall(r'class="t-row is-heading"', html_text[cid])),
        "jump_options": len(re.findall(r'<option value="\d+">', html_text[cid])),
        "commentary_cards": len(re.findall(r'<section class="comm-card"', html_text[cid])),
    }
    check(info["note_rows"] == info["note_html"], f"{cid}: 〔注〕行数 {info['note_rows']} != HTML is-note {info['note_html']}")
    check(info["heading_rows"] == info["heading_html"], f"{cid}: 見出し行数 {info['heading_rows']} != HTML is-heading {info['heading_html']}")
    check(info["jump_options"] == info["heading_rows"], f"{cid}: jump選択肢 {info['jump_options']} != 見出し行数 {info['heading_rows']}")
    check('id="embedded-original-lines"' in html_text[cid], f"{cid}: embedded-original-lines がない")
    check('id="pane-right"' in html_text[cid], f"{cid}: pane-right がない")
    check("rel=\"canonical\"" not in html_text[cid] and "property=\"og:" not in html_text[cid], f"{cid}: canonical/OGPが存在（Phase 0の想定外）")
    check(not comm_text[cid].lstrip().lower().startswith(("<!doctype", "<html")), f"{cid}: 解説が単独HTMLページになっている")
    line_info[cid] = info

# ---------- 2. volumes.json ----------
vol = load("volumes.json")
vmap = {v["id"]: v for v in vol["volumes"]}
check(list(vmap.keys()) == IDS, "volumes.json の巻順が 序,巻1..巻5 でない")
for cid in IDS:
    v, info = vmap[cid], line_info[cid]
    for k in ["original_lines", "translation_lines", "body_rows", "note_rows", "heading_rows"]:
        exp = info[k]
        check(v[k] == exp, f"volumes.json {cid}.{k}: {v[k]} != {exp}")
    exp = info["jump_options"]
    check(v["jump_select_options"] == exp, f"volumes.json {cid}.jump_select_options: {v['jump_select_options']} != {exp}")
    check(v.get("heading_row_indices", []) == info["heading_row_indices"], f"volumes.json {cid}.heading_row_indices 不一致")
    check(v["commentary_cards"] == info["commentary_cards"], f"volumes.json {cid}.commentary_cards: {v['commentary_cards']} != {info['commentary_cards']}")
    t = re.search(r"<title>(.*?)</title>", html_text[cid]).group(1)
    check(v["html_title"] == t, f"volumes.json {cid}.html_title 不一致: {v['html_title']} != {t}")
    hbt = re.search(r'<h1 class="header-book-title">(.*?)</h1>', html_text[cid]).group(1)
    badge = re.search(r'<span class="header-period-badge">(.*?)</span>', html_text[cid]).group(1)
    meta = re.match(r"^\s*<!--\s*解説メタ:\s*(.*?)\s*-->\s*", comm_text[cid], flags=re.DOTALL)
    meta_s = meta.group(1) if meta else ""
    mt = re.search(r'title="([^"]*)"', meta_s).group(1)
    mp = re.search(r'period="([^"]*)"', meta_s).group(1)
    ms = re.search(r'subtitle="([^"]*)"', meta_s).group(1)
    check(v["title"] == hbt == mt, f"volumes.json {cid}.title 不一致: {v['title']} / {hbt} / {mt}")
    check(v["period_badge"] == badge == mp, f"volumes.json {cid}.period_badge 不一致")
    check(v["commentary_subtitle"] == ms, f"volumes.json {cid}.commentary_subtitle 不一致")
    check(v["source_file"] == f"../原文/{cid}.txt", f"volumes.json {cid}.source_file")
    check(v["translation_html"] == f"../和訳/{cid}.html", f"volumes.json {cid}.translation_html")
    check(v["commentary_source"] == f"../解説/{cid}.html", f"volumes.json {cid}.commentary_source")
    check(v["href_from_map"] == f"../和訳/{cid}.html", f"volumes.json {cid}.href_from_map")
    check((SRC / "原文" / f"{cid}.txt").is_file(), f"原文/{cid}.txt が存在しない")
    check((SRC / "和訳" / f"{cid}.html").is_file(), f"和訳/{cid}.html が存在しない")
    check((SRC / "解説" / f"{cid}.html").is_file(), f"解説/{cid}.html が存在しない")

tv = vol["totals"]
for k in ["volumes", "original_lines", "translation_lines", "body_rows", "note_rows", "heading_rows"]:
    exp = {"volumes": 6, "original_lines": sum(i["original_lines"] for i in line_info.values()),
           "translation_lines": sum(i["translation_lines"] for i in line_info.values()),
           "body_rows": sum(i["body_rows"] for i in line_info.values()),
           "note_rows": sum(i["note_rows"] for i in line_info.values()),
           "heading_rows": sum(i["heading_rows"] for i in line_info.values())}[k]
    check(tv[k] == exp, f"volumes.json totals.{k}: {tv[k]} != {exp}")

# ---------- 3. pages.json ----------
pg = load("pages.json")
for p in pg["pages"]:
    cid = p["id"]
    info = line_info[cid]
    check(p["body_rows"] == info["body_rows"], f"pages.json {cid}.body_rows 不一致")
    check(p["row_ids"] == len(html_row_ids(cid)), f"pages.json {cid}.row_ids 不一致")
    check(p["note_rows"] == info["note_rows"], f"pages.json {cid}.note_rows 不一致")
    check(p["heading_rows"] == info["heading_rows"], f"pages.json {cid}.heading_rows 不一致")
    check(p["jump_options"] == info["jump_options"], f"pages.json {cid}.jump_options 不一致")
    check(p["commentary_cards"] == info["commentary_cards"], f"pages.json {cid}.commentary_cards 不一致")
    hbt = re.search(r'<h1 class="header-book-title">(.*?)</h1>', html_text[cid]).group(1)
    badge = re.search(r'<span class="header-period-badge">(.*?)</span>', html_text[cid]).group(1)
    check(p["header_title"] == hbt, f"pages.json {cid}.header_title 不一致")
    check(p["period_badge"] == badge, f"pages.json {cid}.period_badge 不一致")
for cid in IDS:
    hrefs = sorted(set(re.findall(r'href="([^"]+)"', html_text[cid])))
    check(hrefs == sorted(pg["link_format"]["page_nav_links"][cid]), f"pages.json {cid} の href 一覧が一致しない: {hrefs}")
idx_html = (SRC / "和訳" / "index.html").read_text(encoding="utf-8-sig")
for h in pg["link_format"]["index_links"]:
    check(f'href="{h}"' in idx_html, f"和訳/index.html に href={h} がない")
check(pg["link_format"]["temple_anchor"].startswith("寺ごとの専用アンカーは無い"), "pages.json temple_anchor")

# ---------- 4. temples.json ----------
tj = load("temples.json")
temples = tj["temples"]
ids = [t["id"] for t in temples]
check(len(ids) == len(set(ids)), "temples.json: id重複")
for t in temples:
    cid = t["volume"]
    check(cid in IDS, f"temples.json {t['id']}: 不明な巻 {cid}")
    if cid not in IDS:
        continue
    n = line_info[cid]["body_rows"]
    check(0 <= t["row"] < n, f"temples.json {t['id']}: row {t['row']} が範囲外(0..{n-1})")
    check(t["line"] == t["row"] + 3, f"temples.json {t['id']}: line {t['line']} != row+3")
    if 0 <= t["row"] < n:
        line = orig_lines[cid][t["row"] + 2]
        check(t["source_text"] in line, f"temples.json {t['id']} {t['name']}: source_text が原文 {cid} r{t['row']} に無い: {t['source_text']}")
        line_ja = ja_lines[cid][t["row"] + 2]
        check(line_ja.strip() != "", f"{cid} r{t['row']} 和訳行が空")
    check(t["link"] == f"../和訳/{cid}.html#row-{t['row']}", f"temples.json {t['id']}: link 不一致 {t['link']}")
    check(t["row"] in html_row_ids(cid), f"temples.json {t['id']}: HTMLに row-{t['row']} が無い")
    check(t["class"] in ("立条", "傍及", "郭外", "西域", "旧迹"), f"temples.json {t['id']}: class不正")
    check(t["area"] != "", f"temples.json {t['id']}: area空")

cls = Counter(t["class"] for t in temples)
s = tj["summary"]
check(s["records_total"] == len(temples), f"temples.json summary.records_total {s['records_total']} != {len(temples)}")
for c in ["立条", "傍及", "郭外", "西域", "旧迹"]:
    check(s[f"{c}_total"] == cls[c], f"temples.json summary.{c}_total {s[f'{c}_total']} != {cls[c]}")

def by_vol(records, c=None):
    d = OrderedDict((cid, 0) for cid in IDS)
    for t in records:
        if c is None or t["class"] == c:
            d[t["volume"]] += 1
    return {k: v for k, v in d.items() if v}

for c in ["立条", "傍及"]:
    exp = by_vol(temples, c)
    got = s[f"{c}_by_volume"]
    check(got == exp, f"temples.json summary.{c}_by_volume 不一致: {got} != {exp}")
check(s["luoyang_named_total"] == cls["立条"] + cls["傍及"] + cls["郭外"], "temples.json summary.luoyang_named_total 不一致")
check(cls["郭外"] == 14, f"temples.json 郭外が14でない: {cls['郭外']}")
check(s["luoyang_named_total"] == 83, f"temples.json 洛陽周辺の寺院名合計が83でない: {s['luoyang_named_total']}")
# volumes.json の temple_entries と 立条 の巻別一致
for cid in IDS:
    exp = s["立条_by_volume"].get(cid, 0)
    check(vmap[cid]["temple_entries"] == exp, f"volumes.json {cid}.temple_entries {vmap[cid]['temple_entries']} != 立条 {exp}")
    check(tv["temple_entries_by_volume"].get(cid, 0) == exp, f"volumes.json totals.temple_entries_by_volume {cid} 不一致")
check(tv["temple_entries"] == cls["立条"], f"volumes.json totals.temple_entries {tv['temple_entries']} != {cls['立条']}")
# 郭外14寺の名前
guowai_names = [t["name"] for t in temples if t["class"] == "郭外"]
exp_guowai = ["馮王寺", "齊獻武王寺", "元領軍寺", "劉長秋寺", "閑居寺", "棲禪寺", "嵩陽寺", "道場寺", "中頂寺", "升道寺", "石窟寺", "靈岩寺", "白馬寺（京西澗）", "照樂寺"]
check(guowai_names == exp_guowai, f"temples.json 郭外14寺の顔ぶれが一致しない: {guowai_names}")

# ---------- 5. places.json ----------
pl = load("places.json")

def check_source_item(item, label):
    cid = item.get("volume") or item.get("first_volume")
    row = item["row"]
    n = line_info[cid]["body_rows"]
    check(0 <= row < n, f"places.json {label}: row範囲外")
    if 0 <= row < n:
        check(item["source_text"] in orig_lines[cid][row + 2], f"places.json {label}: source_text が {cid} r{row} に無い: {item['source_text']}")
    for er in item.get("extra_rows", []):
        check(er["source_text"] in orig_lines[er["volume"]][er["row"] + 2], f"places.json {label}: extra source_text が {er['volume']} r{er['row']} に無い: {er['source_text']}")

for w in pl["wards"]:
    check_source_item(w, "ward " + w["name"])
    check(w["kind"] in ("里", "坊"), f"ward {w['name']} kind不正")
    check(len(w["name"]) >= 2, f"ward name短すぎ: {w['name']}")
for g in pl["gates"]:
    check_source_item(g, "gate " + g["name"])
for m in pl["markets"]:
    check_source_item(m, "market " + m["name"])
for b in pl["bridges"]:
    check_source_item(b, "bridge " + b["name"])
for r in pl["roads"]:
    check_source_item(r, "road " + r["name"])
for w in pl["waters"]:
    check_source_item(w, "water " + w["name"])
for a in pl["areas"]:
    check_source_item(a, "area " + a["name"])
for a in pl["outer_areas"]:
    check_source_item(a, "outer " + a["name"])

ps = pl["summary"]
check(ps["wards_total"] == len(pl["wards"]), "places.json wards_total 不一致")
check(ps["ri"] == sum(1 for w in pl["wards"] if w["kind"] == "里"), "places.json ri 不一致")
check(ps["fang"] == sum(1 for w in pl["wards"] if w["kind"] == "坊"), "places.json fang 不一致")
check(ps["ri"] == 43 and ps["fang"] == 2 and ps["wards_total"] == 45, "places.json 里43・坊2・計45 でない")
check(ps["gates_total"] == len(pl["gates"]), "places.json gates_total 不一致")
check(ps["city_gates"] == sum(1 for g in pl["gates"] if g["type"] == "城門"), "places.json city_gates 不一致")
check(ps["city_gates"] == 13, "places.json 城門13でない")
check(ps["other_gates"] == ps["gates_total"] - ps["city_gates"], "places.json other_gates 不一致")
check(ps["markets_total"] == len(pl["markets"]), "places.json markets_total 不一致")
check(ps["markets_current"] == sum(1 for m in pl["markets"] if m["status"] == "現行"), "places.json markets_current 不一致")
check(ps["bridges_total"] == len(pl["bridges"]), "places.json bridges_total 不一致")
check(ps["roads_total"] == len(pl["roads"]), "places.json roads_total 不一致")
check(ps["waters_total"] == len(pl["waters"]), "places.json waters_total 不一致")
check(ps["areas_total"] == len(pl["areas"]), "places.json areas_total 不一致")
check(ps["outer_areas_total"] == len(pl["outer_areas"]), "places.json outer_areas_total 不一致")
# 洛陽大市の十里（通商・達貨・調音・樂律・延酤・治觴・慈孝・奉終・阜財・金肆）が wards に存在
ten_li = ["通商里", "達貨里", "調音里", "樂律里", "延酤里", "治觴里", "慈孝里", "奉終里", "阜財里", "金肆里"]
ward_names = [w["name"] for w in pl["wards"]]
for n in ten_li:
    check(n in ward_names, f"places.json: 大市の十里 {n} が wards に無い")
# 固有名の里坊の重複なし
check(len(ward_names) == len(set(ward_names)), "places.json: ward名重複")
# 原文に存在しない用語
all_orig = "\n".join("\n".join(orig_lines[c][2:]) for c in IDS)
for at in pl["absent_terms"]:
    term = at["term"]
    if term.startswith("坊"):
        check(all_orig.count("坊") == at["count_in_original"] == 4, f"places.json absent_terms 坊の出現数: {all_orig.count('坊')} != 4")
    elif term.startswith("東市"):
        check(all_orig.count("東市") == at["count_in_original"] == 2, f"places.json absent_terms 東市の出現数: {all_orig.count('東市')} != 2")
    else:
        c = all_orig.count(term)
        check(c == at["count_in_original"], f"places.json absent_terms {term}: 原文出現数 {c} != {at['count_in_original']}")
        check(c == 0, f"places.json absent_terms {term}: 原文に出現する({c})")
# 東市は2回（巻4 r15の処刑地1回、巻2 r44「孝義里東市北」1回）で、市場名としての用法は巻4 r15のみ
check(all_orig.count("東市") == 2, f"原文の東市出現数が2でない: {all_orig.count('東市')}")
check("斬於東市也" in orig_lines["巻4"][15 + 2], "巻4 r15 に東市の処刑地言及がない")

# ---------- 6. dimensions.json ----------
dj = load("dimensions.json")
dids = [d["id"] for d in dj["records"]]
check(len(dids) == len(set(dids)), "dimensions.json: id重複")
for d in dj["records"]:
    cid = d["volume"]
    check(d["source_text"] in orig_lines[cid][d["row"] + 2], f"dimensions.json {d['id']}: source_text が {cid} r{d['row']} に無い: {d['source_text']}")
    check(d["category"] != "" and d["item"] != "" and d["value"] != "", f"dimensions.json {d['id']}: 必須項目空")
dcat = Counter(d["category"] for d in dj["records"])
ds = dj["summary"]
check(ds["records_total"] == len(dj["records"]), f"dimensions.json summary.records_total {ds['records_total']} != {len(dj['records'])}")
check(ds["by_category"] == dict(dcat), f"dimensions.json summary.by_category 不一致: {ds['by_category']} != {dict(dcat)}")

# ---------- 7. collations.json ----------
cj = load("collations.json")
cids = [c["id"] for c in cj["collations"]]
check(len(cids) == len(set(cids)), "collations.json: id重複")
for c in cj["collations"]:
    check(len(c["evidence"]) >= 1, f"collations.json {c['id']}: evidence空")
    for e in c["evidence"]:
        cid = e["volume"]
        check(cid in IDS, f"collations.json {c['id']}: 巻不正 {cid}")
        check(e["source_text"] in orig_lines[cid][e["row"] + 2], f"collations.json {c['id']}: evidence が {cid} r{e['row']} に無い: {e['source_text']}")
    check(c["type"] != "" and c["summary"] != "" and c["handling"] != "", f"collations.json {c['id']}: 必須項目空")
ct = Counter(c["type"] for c in cj["collations"])
cs = cj["summary"]
check(cs["records_total"] == len(cj["collations"]), f"collations.json summary.records_total {cs['records_total']} != {len(cj['collations'])}")
check(cs["by_type"] == dict(ct), f"collations.json summary.by_type 不一致: {cs['by_type']} != {dict(ct)}")

# ---------- 8. T0-1 構成・README・報告書 ----------
for d in ["data", "js", "css", "assets", "scripts"]:
    check((ROOT / d).is_dir(), f"T0-1: フォルダ {d}/ が無い")
for f in ["README.md", ".gitignore", "data/volumes.md", "scripts/validate_phase0.py"] + [f"data/phase0/{n}" for n in ["volumes.json", "pages.json", "temples.json", "places.json", "dimensions.json", "collations.json"]]:
    check((ROOT / f).is_file(), f"T0-1: ファイル {f} が無い")
for d in ["js", "css", "assets"]:
    check((ROOT / d / ".gitkeep").is_file(), f"T0-1: {d}/.gitkeep が無い")
gi = (ROOT / ".gitignore").read_text(encoding="utf-8")
check(".env" in gi, ".gitignore に .env の除外が無い")
check(not any(line.strip() in ("data/", "data", "data/*") for line in gi.splitlines()), ".gitignore が data/ を除外している")
readme = (ROOT / "README.md").read_text(encoding="utf-8")
report = (ROOT / "data" / "volumes.md").read_text(encoding="utf-8")
for s_readme in [
    "立条寺院 44寺", "傍及寺院 25寺", "郭外寺院 14寺", "洛陽周辺の寺院名 合計83",
    "里 43・坊 2＝里坊 45", "門 20", "47件", "21件", "1,757チェック",
]:
    check(s_readme in readme, f"README.md に確定値の記載が無い: {s_readme}")
for s_report in ["立条寺院 44寺", "傍及寺院 25寺", "洛陽周辺の寺院名 = 立条44 ＋ 傍及25 ＋ 郭外14 = 83寺", "1,757チェック", "宮前閶闔門", "0.279m"]:
    check(s_report in report, f"data/volumes.md に確定値の記載が無い: {s_report}")

# ---------- 出力 ----------
print("Phase 0 validation")
print(f"  original lines: {tv['original_lines']} / body rows: {tv['body_rows']} / notes: {tv['note_rows']} / headings: {tv['heading_rows']}")
print(f"  temples: total {len(temples)} = 立条{cls['立条']} + 傍及{cls['傍及']} + 郭外{cls['郭外']} + 西域{cls['西域']} + 旧迹{cls['旧迹']} / 洛陽周辺 {s['luoyang_named_total']}")
print(f"  places: wards {len(pl['wards'])} (里{ps['ri']}/坊{ps['fang']}), gates {len(pl['gates'])} (城門{ps['city_gates']}), markets {len(pl['markets'])}, bridges {len(pl['bridges'])}, roads {len(pl['roads'])}, waters {len(pl['waters'])}, areas {len(pl['areas'])}, outer {len(pl['outer_areas'])}")
print(f"  dimensions: {len(dj['records'])} {dict(dcat)}")
print(f"  collations: {len(cj['collations'])} {dict(ct)}")
print(f"  checks: {checks} / errors: {len(errors)}")
if errors:
    for e in errors:
        print("  ERROR:", e)
    sys.exit(1)
print("  OK")
