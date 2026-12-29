# -*- coding: utf-8 -*-
"""Phase 2 (T2-3): data/episodes_spec.json を原文・places.json と照合し、data/episodes.json を生成する。

- 各エピソードは施設ID（places.json に存在）に紐づく。独立マーカーは置かない。
- source_text が原文に無い場合は生成を中止する。
- 実行: python -X utf8 scripts/generate_episodes.py / --check
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, OrderedDict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT.parent
SPEC = ROOT / "data" / "episodes_spec.json"
OUT = ROOT / "data" / "episodes.json"
IDS = ["序", "巻1", "巻2", "巻3", "巻4", "巻5"]
CATS = ["人物", "逸話", "祥異", "事件"]


def orig_lines():
    return {cid: [l.rstrip("\r\n") for l in (SRC / "原文" / f"{cid}.txt").read_text(encoding="utf-8-sig").splitlines() if l.strip()] for cid in IDS}


def build():
    orig = orig_lines()
    places = json.loads((ROOT / "data" / "places.json").read_text(encoding="utf-8"))
    pmap = {p["id"]: p for p in places["places"]}
    spec = json.loads(SPEC.read_text(encoding="utf-8"))
    errs, out = [], []
    seen = set()
    for e in spec["episodes"]:
        eid = e.get("id", "?")
        for k in ["id", "facility_id", "facility_name", "title", "category", "persons", "volume", "row", "source_text", "summary"]:
            if k not in e or (k != "persons" and e.get(k) in (None, "")):
                errs.append(f"{eid}: 必須項目 {k} が空")
        if eid in seen:
            errs.append(f"{eid}: id 重複")
        seen.add(eid)
        if e.get("category") not in CATS:
            errs.append(f"{eid}: category 不正 {e.get('category')}")
        fid = e.get("facility_id")
        if fid not in pmap:
            errs.append(f"{eid}: facility_id が places.json に無い: {fid}")
        elif pmap[fid]["name"] != e.get("facility_name"):
            errs.append(f"{eid}: facility_name 不一致（places: {pmap[fid]['name']} / spec: {e.get('facility_name')}）")
        vol, row = e.get("volume"), e.get("row")
        if vol not in IDS or not isinstance(row, int) or not (0 <= row < len(orig[vol]) - 2):
            errs.append(f"{eid}: volume/row 不正")
            continue
        if e["source_text"] not in orig[vol][row + 2]:
            errs.append(f"{eid}: source_text が原文 {vol} row {row} に無い: 「{e['source_text']}」")
            continue
        if not isinstance(e.get("persons"), list):
            errs.append(f"{eid}: persons が配列でない")
        rec = OrderedDict()
        rec["id"] = eid
        rec["facility_id"] = fid
        rec["facility_name"] = e["facility_name"]
        rec["title"] = e["title"]
        rec["category"] = e["category"]
        rec["persons"] = e["persons"]
        rec["volume"] = vol
        rec["row"] = row
        rec["line"] = row + 3
        rec["source_text"] = e["source_text"]
        rec["summary"] = e["summary"]
        rec["link"] = f"../和訳/{vol}.html#row-{row}"
        out.append(rec)
    cats = Counter(x["category"] for x in out)
    persons = Counter(p for x in out for p in x["persons"])
    by_fac = Counter(x["facility_id"] for x in out)
    obj = OrderedDict()
    obj["_note"] = "Phase 2 (T2-3) 人物・エピソード。scripts/generate_episodes.py による自動生成物（手編集禁止）。編集は data/episodes_spec.json へ。独立マーカーは置かず施設カード内に表示。"
    obj["schema_version"] = "1.0"
    obj["generated_at"] = "2026-12-30"
    obj["generator"] = "scripts/generate_episodes.py"
    obj["policy"] = "人物・エピソードは独立した地図マーカー・別レイヤーを持たず、対応する施設カードの「人物・逸話」節に表示する。検索対象に人物名・表題・要約を含める。"
    obj["summary"] = {
        "total": len(out),
        "by_category": {c: cats.get(c, 0) for c in CATS},
        "facilities_with_episodes": len(by_fac),
        "unique_persons": len(persons),
        "persons": dict(persons.most_common()),
        "by_facility": dict(by_fac),
    }
    obj["episodes"] = out
    return obj, errs


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    obj, errs = build()
    if errs:
        print("ERROR: 人物・エピソードの照合に失敗したため生成を中止しました")
        for e in errs:
            print("  -", e)
        return 1
    text = json.dumps(obj, ensure_ascii=False, indent=2) + "\n"
    if args.check:
        if not OUT.is_file() or json.loads(OUT.read_text(encoding="utf-8")) != obj:
            print("NG: data/episodes.json が最新でない")
            return 1
        print(f"OK: data/episodes.json は最新（{obj['summary']['total']}件）")
        return 0
    OUT.write_text(text, encoding="utf-8", newline="\n")
    print("generated:", OUT.relative_to(ROOT), "total=", obj["summary"]["total"], obj["summary"]["by_category"], "facilities=", obj["summary"]["facilities_with_episodes"], "persons=", obj["summary"]["unique_persons"])
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
