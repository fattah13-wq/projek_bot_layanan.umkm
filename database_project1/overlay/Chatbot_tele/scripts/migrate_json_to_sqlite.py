#!/usr/bin/env python3
"""Create Data/umkm.db and import existing Data JSON + src/assets/foto images."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_DIR))

from src.database import get_dashboard_summary, import_legacy_json, init_db  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-dir", type=Path, default=PROJECT_DIR,
                        help="Folder Chatbot_tele yang berisi Data/ dan src/ (default: otomatis).")
    parser.add_argument("--db", type=Path, default=None,
                        help="Lokasi database SQLite (default: <base-dir>/Data/umkm.db).")
    parser.add_argument("--force", action="store_true",
                        help="Paksa impor ulang stock_barang.json dan faq.json yang hash-nya sama.")
    args = parser.parse_args()

    base_dir = args.base_dir.resolve()
    db_path = args.db.resolve() if args.db else base_dir / "Data" / "umkm.db"
    init_db(db_path=db_path, base_dir=base_dir)
    results = import_legacy_json(base_dir=base_dir, db_path=db_path, force=args.force)
    print("\n=== HASIL MIGRASI DATABASE UMKM ===")
    print(json.dumps(results, ensure_ascii=False, indent=2))
    print("\n=== RINGKASAN DATABASE ===")
    print(json.dumps(get_dashboard_summary(db_path), ensure_ascii=False, indent=2))
    print(f"\nDatabase dibuat/diperbarui: {db_path}")
    print("File JSON sumber tidak dihapus atau ditimpa.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
