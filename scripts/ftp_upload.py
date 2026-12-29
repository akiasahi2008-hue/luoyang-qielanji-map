#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""洛陽ミクロGIS FTPアップロード（ホワイトリスト方式・Phase 3 T3-3）

公開先: ftp://ftp.aki-asahi.com/public_html/hobby/史書/洛陽伽藍記/map
公開対象は DESIGN.md / README.md のホワイトリストのみ:
  ルート: index.html / guide.html / LICENSE
  配下:   css/ / js/（js/public_data/ を含む） / assets/
`data/`・`scripts/`・`../原文`・`../和訳`・`../解説` などは
どれだけローカルに存在してもアップロードしない。

使い方:
  python -X utf8 scripts/ftp_upload.py --dry-run   # 接続せず一覧と件数のみ表示
  python -X utf8 scripts/ftp_upload.py             # 実アップロード（所有者指示後・環境変数のみ）

実アップロードの認証情報は環境変数 FTP_HOST / FTP_USER / FTP_PASS（FTP_PORT は任意）から読む。
ファイル・ログ・報告に認証情報を書かない。
"""
from __future__ import annotations

import argparse
import ftplib
import os
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

ROOT_DIR = Path(__file__).resolve().parent.parent
REMOTE_BASE = "/public_html/hobby/史書/洛陽伽藍記/map"

# ホワイトリスト（この範囲だけを公開する）
ROOT_FILES = ("index.html", "guide.html", "LICENSE")
ALLOWED_SUBDIRS = ("css", "js", "assets")
SKIP_NAMES = {".gitkeep", ".DS_Store", "Thumbs.db"}
SKIP_PREFIXES = ("preview_", "hero_demo_", "_tmp")


def collect_files(root: Path = ROOT_DIR) -> list[tuple[Path, str]]:
    """アップロード対象の (ローカルパス, ルートからの相対POSIXパス) を返す。"""
    items: list[tuple[Path, str]] = []

    def is_skipped(rel_parts: tuple[str, ...]) -> bool:
        name = rel_parts[-1]
        if name in SKIP_NAMES or name.startswith("."):
            return True
        if any(part.startswith(SKIP_PREFIXES) for part in rel_parts):
            return True
        return False

    for name in ROOT_FILES:
        fp = root / name
        if fp.is_file():
            items.append((fp, name))

    for subdir in ALLOWED_SUBDIRS:
        base = root / subdir
        if not base.is_dir():
            continue
        for dirpath, dirnames, filenames in os.walk(base):
            dirnames.sort()
            dirnames[:] = [d for d in dirnames if not d.startswith(".") and d not in SKIP_NAMES]
            for filename in sorted(filenames):
                fp = Path(dirpath) / filename
                rel = fp.relative_to(root).as_posix()
                parts = tuple(rel.split("/"))
                if is_skipped(parts):
                    continue
                if fp.is_symlink() or not fp.is_file():
                    continue
                items.append((fp, rel))

    safe_items: list[tuple[Path, str]] = []
    for fp, rel in items:
        parts = rel.split("/")
        if len(parts) == 1 and parts[0] in ROOT_FILES:
            safe_items.append((fp, rel))
        elif parts[0] in ALLOWED_SUBDIRS:
            safe_items.append((fp, rel))
    return safe_items


def ensure_remote_dir(ftp: ftplib.FTP, remote_path: str) -> None:
    parts = [p for p in remote_path.strip("/").split("/") if p]
    curr = ""
    for part in parts:
        curr += "/" + part
        try:
            ftp.cwd(curr)
        except ftplib.error_perm:
            try:
                ftp.mkd(curr)
            except Exception as exc:  # noqa: BLE001
                print(f"  [WARN] mkd {curr}: {exc}")
            ftp.cwd(curr)


def upload_file(ftp: ftplib.FTP, local_file: Path, remote_dir: str, rel: str) -> None:
    ftp.cwd(remote_dir)
    size_kb = local_file.stat().st_size / 1024.0
    print(f"  Uploading {rel} ({size_kb:.1f} KB) -> {remote_dir}/{local_file.name}")
    with open(local_file, "rb") as fh:
        ftp.storbinary(f"STOR {local_file.name}", fh)


def main() -> int:
    parser = argparse.ArgumentParser(description="Upload 洛陽ミクロGIS public files via FTP (whitelist only)")
    parser.add_argument("--dry-run", action="store_true", help="接続せず、アップロード対象の一覧と件数のみ表示")
    args = parser.parse_args()

    items = collect_files(ROOT_DIR)
    total_bytes = sum(fp.stat().st_size for fp, _ in items)

    if args.dry_run:
        print(f"[DRY-RUN] Target: {REMOTE_BASE}")
        for fp, rel in items:
            size_kb = fp.stat().st_size / 1024.0
            print(f"  [UPLOAD] {rel} ({size_kb:.1f} KB) -> {REMOTE_BASE}/{rel}")
        print(f"\n[DRY-RUN] Complete! Would upload {len(items)} files ({total_bytes / (1024 * 1024):.2f} MB) to {REMOTE_BASE}")
        return 0

    host = os.environ.get("FTP_HOST")
    user = os.environ.get("FTP_USER")
    passwd = os.environ.get("FTP_PASS")
    try:
        port = int(os.environ.get("FTP_PORT", "21"))
    except ValueError:
        print("Error: FTP_PORT must be an integer.")
        return 1
    if not all([host, user, passwd]):
        print("Error: FTP_HOST, FTP_USER, or FTP_PASS is missing from environment variables.")
        return 1

    print(f"Connecting to {host}:{port}...")
    ftp = ftplib.FTP()
    ftp.encoding = "utf-8"
    ftp.connect(host, port, timeout=60)
    ftp.login(user, passwd)
    print("Logged in.")

    ensure_remote_dir(ftp, REMOTE_BASE)
    total_files = 0
    total_bytes = 0
    for fp, rel in items:
        remote_dir = f"{REMOTE_BASE}/{Path(rel).parent.as_posix()}" if "/" in rel else REMOTE_BASE
        ensure_remote_dir(ftp, remote_dir)
        upload_file(ftp, fp, remote_dir, rel)
        total_files += 1
        total_bytes += fp.stat().st_size

    ftp.quit()
    print(f"\nFTP Upload Complete! Uploaded {total_files} files ({total_bytes / (1024 * 1024):.2f} MB) to {REMOTE_BASE}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
