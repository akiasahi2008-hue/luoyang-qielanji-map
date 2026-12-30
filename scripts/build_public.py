# -*- coding: utf-8 -*-
"""Phase 3 (T3-3): 公開用ランタイム JSON を data/ から js/public_data/ へバイト単位で複製する。

- data/ は編集・生成の正本として FTP 公開対象から除外し、実行時に地図が読む JSON だけを公開する。
- 手編集禁止: js/public_data/ のファイルは本スクリプトの生成物。
- 実行: python -X utf8 scripts/build_public.py / --check
"""
from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "data"
DST = ROOT / "js" / "public_data"
FILES = ["areas.json", "fang.json", "places.json", "episodes.json", "streets.json", "water.json", "tang.json", "tang_facilities.json", "tang_henanzhi.json", "era_layers.json", "era_hanwei.json"]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    if not args.check:
        DST.mkdir(parents=True, exist_ok=True)
    ok = True
    total = 0
    for name in FILES:
        src, dst = SRC / name, DST / name
        if not src.is_file():
            print(f"NG: {src.relative_to(ROOT)} が無い")
            ok = False
            continue
        b = src.read_bytes()
        total += len(b)
        if args.check:
            if not dst.is_file() or dst.read_bytes() != b:
                print(f"NG: js/public_data/{name} が data/{name} とバイト一致しない")
                ok = False
        else:
            dst.write_bytes(b)
            print(f"copied: data/{name} -> js/public_data/{name} ({len(b)} bytes)")
    if args.check:
        print(f"OK: js/public_data {len(FILES)}ファイルが data/ とバイト一致（{total} bytes）" if ok else "NG: 公開データの一致チェックに失敗")
    else:
        print(f"done: {len(FILES)} files, {total} bytes")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
