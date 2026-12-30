"""SQLite data layer for the UMKM Telegram chatbot.

Project layout expected:
    Chatbot_tele/
      Data/stock_barang.json, faq.json, komplain.json, penilaian.json
      Data/umkm.db                 # generated SQLite database
      src/database.py
      src/assets/foto/             # image files, stored outside SQLite

The JSON files remain import sources for backward compatibility. Product photos
are kept as files; this module only stores their relative paths and metadata.
"""
from __future__ import annotations

import hashlib
import json
import mimetypes
import re
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

BASE_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = BASE_DIR / "Data"
ASSET_DIR = BASE_DIR / "src" / "assets" / "foto"
DATABASE_PATH = DATA_DIR / "umkm.db"
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".gif"}

SCHEMA = r"""
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS categories (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT NOT NULL COLLATE NOCASE UNIQUE,
    slug        TEXT NOT NULL UNIQUE,
    created_at  TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS products (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    external_key TEXT NOT NULL UNIQUE,
    category_id  INTEGER NOT NULL REFERENCES categories(id) ON DELETE RESTRICT,
    name         TEXT NOT NULL,
    description  TEXT NOT NULL DEFAULT '',
    size_text    TEXT NOT NULL DEFAULT '',
    price        INTEGER CHECK (price IS NULL OR price >= 0),
    stock        INTEGER CHECK (stock IS NULL OR stock >= 0),
    is_active    INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
    created_at   TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at   TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(category_id, name, size_text)
);
CREATE INDEX IF NOT EXISTS idx_products_category ON products(category_id);
CREATE INDEX IF NOT EXISTS idx_products_name ON products(name);

CREATE TABLE IF NOT EXISTS product_variants (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    product_id  INTEGER NOT NULL REFERENCES products(id) ON DELETE CASCADE,
    color       TEXT NOT NULL COLLATE NOCASE,
    stock       INTEGER CHECK (stock IS NULL OR stock >= 0),
    sku         TEXT,
    created_at  TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at  TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(product_id, color),
    UNIQUE(sku)
);
CREATE INDEX IF NOT EXISTS idx_variants_color ON product_variants(color);

CREATE TABLE IF NOT EXISTS product_assets (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    product_id    INTEGER REFERENCES products(id) ON DELETE CASCADE,
    variant_id    INTEGER REFERENCES product_variants(id) ON DELETE SET NULL,
    relative_path TEXT NOT NULL UNIQUE,
    filename      TEXT NOT NULL,
    media_type    TEXT NOT NULL,
    asset_kind    TEXT NOT NULL DEFAULT 'product' CHECK (asset_kind IN ('brand', 'model', 'product', 'other')),
    alt_text      TEXT NOT NULL DEFAULT '',
    is_primary    INTEGER NOT NULL DEFAULT 0 CHECK (is_primary IN (0, 1)),
    file_size     INTEGER NOT NULL DEFAULT 0 CHECK (file_size >= 0),
    sha256        TEXT NOT NULL,
    created_at    TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_assets_product ON product_assets(product_id);
CREATE INDEX IF NOT EXISTS idx_assets_variant ON product_assets(variant_id);

CREATE TABLE IF NOT EXISTS faq_categories (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    name       TEXT NOT NULL COLLATE NOCASE UNIQUE,
    sort_order INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS faq_items (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    category_id INTEGER NOT NULL REFERENCES faq_categories(id) ON DELETE CASCADE,
    question    TEXT NOT NULL,
    answer      TEXT NOT NULL DEFAULT '',
    keywords_json TEXT NOT NULL DEFAULT '[]',
    sort_order  INTEGER NOT NULL DEFAULT 0,
    is_active   INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
    UNIQUE(category_id, question)
);
CREATE INDEX IF NOT EXISTS idx_faq_category ON faq_items(category_id, sort_order);

CREATE TABLE IF NOT EXISTS complaints (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    chat_id        TEXT,
    user_id        TEXT,
    username       TEXT,
    complaint_text TEXT NOT NULL,
    status         TEXT NOT NULL DEFAULT 'baru',
    created_at     TEXT NOT NULL,
    legacy_hash    TEXT UNIQUE
);
CREATE INDEX IF NOT EXISTS idx_complaints_created ON complaints(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_complaints_status ON complaints(status);

CREATE TABLE IF NOT EXISTS ratings (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    chat_id     TEXT,
    user_id     TEXT,
    rating      INTEGER NOT NULL CHECK (rating BETWEEN 1 AND 5),
    note        TEXT NOT NULL DEFAULT '',
    created_at  TEXT NOT NULL,
    legacy_hash TEXT UNIQUE
);
CREATE INDEX IF NOT EXISTS idx_ratings_created ON ratings(created_at DESC);

CREATE TABLE IF NOT EXISTS migration_log (
    source_path TEXT PRIMARY KEY,
    sha256      TEXT NOT NULL,
    imported_at TEXT NOT NULL,
    row_count   INTEGER NOT NULL DEFAULT 0
);
"""


def _now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def normalize(value: Any) -> str:
    """Normalize labels for reliable matching, e.g. 'Setelan_Dewasa' == 'Setelan Dewasa'."""
    text = str(value or "").casefold().replace("_", " ")
    text = re.sub(r"[^a-z0-9\s]", " ", text)
    return " ".join(text.split())


def slugify(value: Any) -> str:
    text = normalize(value).replace(" ", "-")
    return text.strip("-") or "item"


def _sha256_bytes(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _json_hash(value: Any) -> str:
    raw = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return _sha256_bytes(raw.encode("utf-8"))


def _as_int(value: Any, *, allow_zero: bool = True) -> int | None:
    if isinstance(value, bool) or value is None or str(value).strip() == "":
        return None
    try:
        number = int(value)
    except (TypeError, ValueError):
        return None
    if number < 0 or (not allow_zero and number == 0):
        return None
    return number


def _text(value: Any) -> str:
    if value is None:
        return ""
    return str(value).strip()


def _paths(base_dir: str | Path | None = None) -> tuple[Path, Path, Path]:
    base = Path(base_dir).resolve() if base_dir else BASE_DIR.resolve()
    return base, base / "Data", base / "src" / "assets" / "foto"


def connect(db_path: str | Path | None = None) -> sqlite3.Connection:
    """Return a configured connection. Each call gets its own connection for thread safety."""
    path = Path(db_path) if db_path else DATABASE_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(str(path), timeout=30)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA busy_timeout = 30000")
    return connection


def init_db(db_path: str | Path | None = None, base_dir: str | Path | None = None) -> Path:
    """Create the database tables and the required Data/assets directories."""
    base, data_dir, asset_dir = _paths(base_dir)
    data_dir.mkdir(parents=True, exist_ok=True)
    asset_dir.mkdir(parents=True, exist_ok=True)
    target = Path(db_path) if db_path else data_dir / "umkm.db"
    target.parent.mkdir(parents=True, exist_ok=True)
    with closing(connect(target)) as conn:
        conn.executescript(SCHEMA)
        # Upgrade databases created by the earlier schema without deleting data.
        columns = {row["name"] for row in conn.execute("PRAGMA table_info(product_assets)")}
        if "asset_kind" not in columns:
            conn.execute("ALTER TABLE product_assets ADD COLUMN asset_kind TEXT NOT NULL DEFAULT 'product'")
        conn.execute("""UPDATE product_assets SET asset_kind = CASE
            WHEN relative_path LIKE 'src/assets/foto/brand/%' THEN 'brand'
            WHEN relative_path LIKE 'src/assets/foto/model/%' THEN 'model'
            WHEN relative_path LIKE 'src/assets/foto/products/%' THEN 'product'
            ELSE asset_kind END""")
        conn.commit()
    return target


def _read_json(path: Path, default: Any) -> Any:
    try:
        with path.open("r", encoding="utf-8") as stream:
            return json.load(stream)
    except FileNotFoundError:
        return default
    except json.JSONDecodeError as exc:
        raise ValueError(f"JSON tidak valid: {path} (baris {exc.lineno}, kolom {exc.colno})") from exc


def _migration_current(conn: sqlite3.Connection, source_path: str, digest: str, force: bool) -> bool:
    if force:
        return False
    row = conn.execute("SELECT sha256 FROM migration_log WHERE source_path=?", (source_path,)).fetchone()
    return bool(row and row["sha256"] == digest)


def _save_migration(conn: sqlite3.Connection, source_path: str, digest: str, row_count: int) -> None:
    conn.execute(
        """INSERT INTO migration_log(source_path, sha256, imported_at, row_count)
           VALUES (?, ?, ?, ?)
           ON CONFLICT(source_path) DO UPDATE SET
             sha256=excluded.sha256, imported_at=excluded.imported_at,
             row_count=excluded.row_count""",
        (source_path, digest, _now(), row_count),
    )


def _upsert_category(conn: sqlite3.Connection, name: str) -> int:
    display_name = _text(name) or "Tanpa Kategori"
    slug = slugify(display_name)
    # Avoid a slug collision from two different category labels.
    existing_slug = conn.execute("SELECT name FROM categories WHERE slug=?", (slug,)).fetchone()
    if existing_slug and normalize(existing_slug["name"]) != normalize(display_name):
        slug = f"{slug}-{_sha256_bytes(display_name.encode('utf-8'))[:6]}"
    conn.execute(
        "INSERT INTO categories(name, slug) VALUES (?, ?) ON CONFLICT(name) DO UPDATE SET slug=excluded.slug",
        (display_name, slug),
    )
    row = conn.execute("SELECT id FROM categories WHERE name=? COLLATE NOCASE", (display_name,)).fetchone()
    return int(row["id"])


def _legacy_product_key(item: dict[str, Any], index: int) -> str:
    supplied = _text(item.get("id") or item.get("sku") or item.get("kode_barang"))
    if supplied:
        return f"legacy:{supplied}"
    basis = "|".join((normalize(item.get("kategori")), normalize(item.get("nama")), normalize(item.get("ukuran"))))
    if not normalize(item.get("nama")):
        basis += f"|row:{index}"
    return "legacy:" + _sha256_bytes(basis.encode("utf-8"))[:28]


def _upsert_product(conn: sqlite3.Connection, item: dict[str, Any], index: int) -> tuple[int, int]:
    category_name = _text(item.get("kategori")) or "Tanpa Kategori"
    name = _text(item.get("nama"))
    if not name:
        raise ValueError(f"Data barang indeks {index} tidak memiliki field 'nama'.")
    category_id = _upsert_category(conn, category_name)
    size_text = _text(item.get("ukuran"))
    description = _text(item.get("deskripsi") or item.get("keterangan"))
    price = _as_int(item.get("harga"))
    stock = _as_int(item.get("stok"))
    # Keep zero as a recorded value; the bot can present it as an unverified/out-of-stock value.
    external_key = _legacy_product_key(item, index)
    now = _now()
    conn.execute(
        """INSERT INTO products(external_key, category_id, name, description, size_text, price, stock, updated_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?)
           ON CONFLICT(external_key) DO UPDATE SET
             category_id=excluded.category_id, name=excluded.name,
             description=excluded.description, size_text=excluded.size_text,
             price=excluded.price, stock=excluded.stock, updated_at=excluded.updated_at""",
        (external_key, category_id, name, description, size_text, price, stock, now),
    )
    product_row = conn.execute("SELECT id FROM products WHERE external_key=?", (external_key,)).fetchone()
    product_id = int(product_row["id"])

    raw_colors = item.get("warna", [])
    if not isinstance(raw_colors, list):
        raw_colors = []
    active_variant_keys: set[str] = set()
    for color_entry in raw_colors:
        if isinstance(color_entry, dict):
            color_name = _text(color_entry.get("nama") or color_entry.get("warna"))
            variant_stock = _as_int(color_entry.get("stok"))
            sku = _text(color_entry.get("sku")) or None
        else:
            color_name = _text(color_entry)
            variant_stock = stock
            sku = None
        if not color_name:
            continue
        active_variant_keys.add(normalize(color_name))
        # SKU collisions across products are cleared rather than causing the import to fail.
        if sku:
            sku_exists = conn.execute("SELECT product_id FROM product_variants WHERE sku=?", (sku,)).fetchone()
            if sku_exists and int(sku_exists["product_id"]) != product_id:
                sku = None
        conn.execute(
            """INSERT INTO product_variants(product_id, color, stock, sku, updated_at)
               VALUES (?, ?, ?, ?, ?)
               ON CONFLICT(product_id, color) DO UPDATE SET
                 stock=excluded.stock,
                 sku=COALESCE(excluded.sku, product_variants.sku),
                 updated_at=excluded.updated_at""",
            (product_id, color_name, variant_stock, sku, now),
        )
    # Remove variants no longer present in this legacy record. Related photos remain linked to the product.
    if raw_colors:
        rows = conn.execute("SELECT id, color FROM product_variants WHERE product_id=?", (product_id,)).fetchall()
        stale_ids = [int(row["id"]) for row in rows if normalize(row["color"]) not in active_variant_keys]
        if stale_ids:
            conn.executemany("DELETE FROM product_variants WHERE id=?", [(value,) for value in stale_ids])
    return product_id, len(active_variant_keys)


def import_inventory_json(base_dir: str | Path | None = None, db_path: str | Path | None = None, force: bool = False) -> dict[str, int]:
    """Import Data/stock_barang.json. Existing database records are updated by stable key."""
    base, data_dir, _asset_dir = _paths(base_dir)
    source = data_dir / "stock_barang.json"
    if not source.is_file():
        return {"products": 0, "variants": 0, "skipped": 1}
    raw = source.read_bytes()
    digest = _sha256_bytes(raw)
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"Data stok bukan JSON valid: {source}") from exc
    items = payload.get("barang", []) if isinstance(payload, dict) else payload
    if not isinstance(items, list):
        raise ValueError("Data/stock_barang.json harus berupa objek dengan kunci 'barang' berisi list.")

    with closing(connect(db_path or (data_dir / "umkm.db"))) as conn:
        if _migration_current(conn, "Data/stock_barang.json", digest, force):
            return {"products": 0, "variants": 0, "skipped": 1}
        product_count = variant_count = 0
        with conn:
            for index, item in enumerate(items, start=1):
                if not isinstance(item, dict):
                    continue
                _product_id, variants = _upsert_product(conn, item, index)
                product_count += 1
                variant_count += variants
            _save_migration(conn, "Data/stock_barang.json", digest, product_count)
    return {"products": product_count, "variants": variant_count, "skipped": 0}


def _keyword_group(groups: Any, index: int) -> list[str]:
    if not isinstance(groups, list) or index >= len(groups):
        return []
    group = groups[index]
    if isinstance(group, list):
        return [_text(value) for value in group if _text(value)]
    if _text(group):
        return [_text(group)]
    return []


def import_faq_json(base_dir: str | Path | None = None, db_path: str | Path | None = None, force: bool = False) -> dict[str, int]:
    """Import the existing category -> pertanyaan/jawaban/kata_kunci JSON format."""
    _base, data_dir, _asset_dir = _paths(base_dir)
    source = data_dir / "faq.json"
    if not source.is_file():
        return {"categories": 0, "questions": 0, "skipped": 1}
    raw = source.read_bytes()
    digest = _sha256_bytes(raw)
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"Data FAQ bukan JSON valid: {source}") from exc
    if not isinstance(payload, dict):
        raise ValueError("Data/faq.json harus berupa objek JSON per kategori.")

    with closing(connect(db_path or (data_dir / "umkm.db"))) as conn:
        if _migration_current(conn, "Data/faq.json", digest, force):
            return {"categories": 0, "questions": 0, "skipped": 1}
        category_count = question_count = 0
        with conn:
            for category_index, (category, category_data) in enumerate(payload.items()):
                if not isinstance(category_data, dict):
                    continue
                conn.execute(
                    "INSERT INTO faq_categories(name, sort_order) VALUES (?, ?) "
                    "ON CONFLICT(name) DO UPDATE SET sort_order=excluded.sort_order",
                    (_text(category) or "Lainnya", category_index),
                )
                category_row = conn.execute("SELECT id FROM faq_categories WHERE name=? COLLATE NOCASE", (_text(category) or "Lainnya",)).fetchone()
                category_id = int(category_row["id"])
                category_count += 1
                questions = category_data.get("pertanyaan", [])
                answers = category_data.get("jawaban", "")
                keywords = category_data.get("kata_kunci", [])
                if not isinstance(questions, list):
                    questions = [questions] if _text(questions) else []
                # On an authoritative FAQ JSON change, replace items in this category so deletions are reflected.
                conn.execute("DELETE FROM faq_items WHERE category_id=?", (category_id,))
                for question_index, question in enumerate(questions):
                    q = _text(question)
                    if not q:
                        continue
                    if isinstance(answers, list):
                        answer = _text(answers[question_index]) if question_index < len(answers) else ""
                    else:
                        answer = _text(answers)
                    keyword_list = _keyword_group(keywords, question_index)
                    conn.execute(
                        "INSERT INTO faq_items(category_id, question, answer, keywords_json, sort_order) VALUES (?, ?, ?, ?, ?)",
                        (category_id, q, answer, json.dumps(keyword_list, ensure_ascii=False), question_index),
                    )
                    question_count += 1
            _save_migration(conn, "Data/faq.json", digest, question_count)
    return {"categories": category_count, "questions": question_count, "skipped": 0}


def _record_created_at(record: dict[str, Any]) -> str:
    value = _text(record.get("tanggal") or record.get("created_at"))
    return value or _now()


def _import_records(source: Path, table: str, base_dir: Path, db_path: str | Path | None, force: bool) -> dict[str, int]:
    if table not in {"complaints", "ratings"}:
        raise ValueError("Tabel impor tidak diperbolehkan.")
    if not source.is_file():
        return {"records": 0, "skipped": 1}
    raw = source.read_bytes()
    digest = _sha256_bytes(raw)
    try:
        records = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"Berkas {source.name} bukan JSON valid.") from exc
    if not isinstance(records, list):
        raise ValueError(f"{source.name} harus berisi array JSON.")
    target_db = db_path or (base_dir / "Data" / "umkm.db")
    with closing(connect(target_db)) as conn:
        source_key = f"Data/{source.name}"
        if _migration_current(conn, source_key, digest, force):
            return {"records": 0, "skipped": 1}
        imported = 0
        with conn:
            for record in records:
                if not isinstance(record, dict):
                    continue
                record_hash = _json_hash({"table": table, "record": record})
                if table == "complaints":
                    text = _text(record.get("isi_komplain") or record.get("komplain") or record.get("pesan"))
                    if not text:
                        continue
                    conn.execute(
                        "INSERT OR IGNORE INTO complaints(chat_id, user_id, username, complaint_text, status, created_at, legacy_hash) VALUES (?, ?, ?, ?, 'baru', ?, ?)",
                        (str(record["chat_id"]) if record.get("chat_id") is not None else None,
                         str(record["user_id"]) if record.get("user_id") is not None else None,
                         _text(record.get("username")) or None, text, _record_created_at(record), record_hash),
                    )
                else:
                    rating = _as_int(record.get("nilai") or record.get("rating"))
                    if rating is None or not 1 <= rating <= 5:
                        continue
                    conn.execute(
                        "INSERT OR IGNORE INTO ratings(chat_id, user_id, rating, note, created_at, legacy_hash) VALUES (?, ?, ?, ?, ?, ?)",
                        (str(record["chat_id"]) if record.get("chat_id") is not None else None,
                         str(record["user_id"]) if record.get("user_id") is not None else None,
                         rating, _text(record.get("catatan")), _record_created_at(record), record_hash),
                    )
                if conn.execute("SELECT changes()").fetchone()[0]:
                    imported += 1
            _save_migration(conn, source_key, digest, imported)
    return {"records": imported, "skipped": 0}


def import_legacy_json(base_dir: str | Path | None = None, db_path: str | Path | None = None, force: bool = False) -> dict[str, dict[str, int]]:
    """Import all legacy Data/*.json files without deleting them."""
    base, data_dir, _asset_dir = _paths(base_dir)
    target_db = db_path or (data_dir / "umkm.db")
    init_db(target_db, base)
    results = {
        "inventory": import_inventory_json(base, target_db, force),
        "faq": import_faq_json(base, target_db, force),
        "complaints": _import_records(data_dir / "komplain.json", "complaints", base, target_db, force),
        "ratings": _import_records(data_dir / "penilaian.json", "ratings", base, target_db, force),
    }
    results["photos"] = scan_photo_assets(base, target_db)
    return results


def get_inventory_legacy(db_path: str | Path | None = None) -> list[dict[str, Any]]:
    """Return product rows in the legacy JSON shape expected by the current bot."""
    with closing(connect(db_path)) as conn:
        rows = conn.execute(
            """SELECT p.*, c.name AS category_name FROM products p
               JOIN categories c ON c.id=p.category_id WHERE p.is_active=1
               ORDER BY c.name, p.name, p.size_text"""
        ).fetchall()
        inventory: list[dict[str, Any]] = []
        for row in rows:
            variants = conn.execute(
                "SELECT color, stock, sku FROM product_variants WHERE product_id=? ORDER BY color",
                (row["id"],),
            ).fetchall()
            item: dict[str, Any] = {
                "id": row["external_key"],
                "nama": row["name"],
                "kategori": row["category_name"],
                "ukuran": row["size_text"],
                "harga": row["price"] if row["price"] is not None else 0,
                "stok": row["stock"],
                "warna": [{"nama": v["color"], "stok": v["stock"], **({"sku": v["sku"]} if v["sku"] else {})} for v in variants],
            }
            if row["description"]:
                item["deskripsi"] = row["description"]
            inventory.append(item)
        return inventory


def get_faq_legacy(db_path: str | Path | None = None) -> dict[str, dict[str, Any]]:
    """Return FAQ in the category -> pertanyaan/jawaban/kata_kunci shape used by main.py."""
    result: dict[str, dict[str, Any]] = {}
    with closing(connect(db_path)) as conn:
        categories = conn.execute("SELECT id, name FROM faq_categories ORDER BY sort_order, name").fetchall()
        for category in categories:
            rows = conn.execute(
                "SELECT question, answer, keywords_json FROM faq_items WHERE category_id=? AND is_active=1 ORDER BY sort_order, id",
                (category["id"],),
            ).fetchall()
            result[category["name"]] = {
                "pertanyaan": [row["question"] for row in rows],
                "jawaban": [row["answer"] for row in rows],
                "kata_kunci": [json.loads(row["keywords_json"] or "[]") for row in rows],
            }
    return result


def add_product(
    name: str, category: str, *, size: str = "", price: int | None = None,
    stock: int | None = None, description: str = "", external_key: str | None = None,
    colors: Iterable[dict[str, Any] | str] = (), db_path: str | Path | None = None,
) -> int:
    """Insert/update one product and its color variants; returns product ID."""
    name = _text(name)
    category = _text(category)
    if not name or not category:
        raise ValueError("Nama produk dan kategori wajib diisi.")
    price_value = _as_int(price)
    stock_value = _as_int(stock)
    if price is not None and price_value is None:
        raise ValueError("Harga harus bilangan bulat non-negatif.")
    if stock is not None and stock_value is None:
        raise ValueError("Stok harus bilangan bulat non-negatif.")
    key = external_key or ("manual:" + _sha256_bytes("|".join((normalize(category), normalize(name), normalize(size))).encode())[:28])
    with closing(connect(db_path)) as conn, conn:
        category_id = _upsert_category(conn, category)
        now = _now()
        conn.execute(
            """INSERT INTO products(external_key, category_id, name, description, size_text, price, stock, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(external_key) DO UPDATE SET category_id=excluded.category_id,
                 name=excluded.name, description=excluded.description, size_text=excluded.size_text,
                 price=excluded.price, stock=excluded.stock, updated_at=excluded.updated_at""",
            (key, category_id, name, _text(description), _text(size), price_value, stock_value, now),
        )
        product_id = int(conn.execute("SELECT id FROM products WHERE external_key=?", (key,)).fetchone()["id"])
        for color_entry in colors:
            if isinstance(color_entry, dict):
                color = _text(color_entry.get("nama") or color_entry.get("color"))
                variant_stock = _as_int(color_entry.get("stok", color_entry.get("stock")))
                sku = _text(color_entry.get("sku")) or None
            else:
                color, variant_stock, sku = _text(color_entry), stock_value, None
            if not color:
                continue
            conn.execute(
                """INSERT INTO product_variants(product_id, color, stock, sku, updated_at) VALUES (?, ?, ?, ?, ?)
                   ON CONFLICT(product_id, color) DO UPDATE SET stock=excluded.stock,
                   sku=COALESCE(excluded.sku, product_variants.sku), updated_at=excluded.updated_at""",
                (product_id, color, variant_stock, sku, now),
            )
        return product_id


def add_faq_item(category: str, question: str, answer: str, keywords: Iterable[str] = (), db_path: str | Path | None = None) -> int:
    category, question = _text(category), _text(question)
    if not category or not question:
        raise ValueError("Kategori dan pertanyaan FAQ wajib diisi.")
    with closing(connect(db_path)) as conn, conn:
        conn.execute("INSERT INTO faq_categories(name) VALUES (?) ON CONFLICT(name) DO NOTHING", (category,))
        category_id = int(conn.execute("SELECT id FROM faq_categories WHERE name=? COLLATE NOCASE", (category,)).fetchone()["id"])
        packed_keywords = json.dumps([_text(x) for x in keywords if _text(x)], ensure_ascii=False)
        conn.execute(
            """INSERT INTO faq_items(category_id, question, answer, keywords_json)
               VALUES (?, ?, ?, ?)
               ON CONFLICT(category_id, question) DO UPDATE SET answer=excluded.answer, keywords_json=excluded.keywords_json""",
            (category_id, question, _text(answer), packed_keywords),
        )
        row = conn.execute("SELECT id FROM faq_items WHERE category_id=? AND question=?", (category_id, question)).fetchone()
        return int(row["id"])


def save_complaint(record: dict[str, Any], db_path: str | Path | None = None) -> int:
    text = _text(record.get("isi_komplain") or record.get("complaint_text") or record.get("komplain"))
    if not text:
        raise ValueError("Isi komplain tidak boleh kosong.")
    with closing(connect(db_path)) as conn, conn:
        cursor = conn.execute(
            "INSERT INTO complaints(chat_id, user_id, username, complaint_text, status, created_at) VALUES (?, ?, ?, ?, 'baru', ?)",
            (str(record["chat_id"]) if record.get("chat_id") is not None else None,
             str(record["user_id"]) if record.get("user_id") is not None else None,
             _text(record.get("username")) or None, text, _record_created_at(record)),
        )
        return int(cursor.lastrowid)


def save_rating(record: dict[str, Any], db_path: str | Path | None = None) -> int:
    rating = _as_int(record.get("nilai", record.get("rating")))
    if rating is None or not 1 <= rating <= 5:
        raise ValueError("Penilaian harus berupa angka 1 sampai 5.")
    with closing(connect(db_path)) as conn, conn:
        cursor = conn.execute(
            "INSERT INTO ratings(chat_id, user_id, rating, note, created_at) VALUES (?, ?, ?, ?, ?)",
            (str(record["chat_id"]) if record.get("chat_id") is not None else None,
             str(record["user_id"]) if record.get("user_id") is not None else None,
             rating, _text(record.get("catatan") or record.get("note")), _record_created_at(record)),
        )
        return int(cursor.lastrowid)


def append_record_compat(filename: str, record: dict[str, Any], db_path: str | Path | None = None) -> int:
    """Adapter for a bot currently calling append_json_record(filename, record)."""
    name = Path(filename).name.casefold()
    if name == "komplain.json":
        return save_complaint(record, db_path)
    if name == "penilaian.json":
        return save_rating(record, db_path)
    raise ValueError(f"File record tidak didukung: {filename}")


def _resolve_photo(base_dir: Path, relative_path: str) -> Path | None:
    candidate = (base_dir / relative_path).resolve()
    asset_root = (base_dir / "src" / "assets" / "foto").resolve()
    try:
        candidate.relative_to(asset_root)
    except ValueError:
        return None
    if candidate.is_file() and candidate.suffix.lower() in IMAGE_EXTENSIONS:
        return candidate
    return None


def register_photo(relative_path: str, *, product_id: int | None = None, color: str | None = None,
                   alt_text: str = "", primary: bool = False, asset_kind: str | None = None,
                   base_dir: str | Path | None = None, db_path: str | Path | None = None) -> int:
    """Register an existing image under src/assets/foto; paths outside that folder are rejected."""
    base, _data_dir, _asset_dir = _paths(base_dir)
    safe_path = _resolve_photo(base, relative_path)
    if safe_path is None:
        raise ValueError("Foto harus berupa file gambar yang ada di src/assets/foto/.")
    content = safe_path.read_bytes()
    media_type = mimetypes.guess_type(safe_path.name)[0] or "application/octet-stream"
    stored_relative = safe_path.relative_to(base).as_posix()
    relative_to_assets = safe_path.relative_to((base / "src" / "assets" / "foto").resolve())
    top_folder = relative_to_assets.parts[0].casefold() if len(relative_to_assets.parts) > 1 else "products"
    inferred_kind = {"brand": "brand", "model": "model", "products": "product"}.get(top_folder, "product")
    kind = (asset_kind or inferred_kind).casefold()
    if kind not in {"brand", "model", "product", "other"}:
        raise ValueError("asset_kind harus brand, model, product, atau other.")
    target_db = db_path or (base / "Data" / "umkm.db")
    with closing(connect(target_db)) as conn, conn:
        variant_id = None
        if product_id is not None and color:
            row = conn.execute("SELECT id FROM product_variants WHERE product_id=? AND color=? COLLATE NOCASE", (product_id, color)).fetchone()
            if row:
                variant_id = int(row["id"])
        if primary and product_id is not None:
            conn.execute("UPDATE product_assets SET is_primary=0 WHERE product_id=?", (product_id,))
        conn.execute(
            """INSERT INTO product_assets(product_id, variant_id, relative_path, filename, media_type, asset_kind, alt_text, is_primary, file_size, sha256)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(relative_path) DO UPDATE SET product_id=excluded.product_id,
                 variant_id=excluded.variant_id, filename=excluded.filename, media_type=excluded.media_type,
                 asset_kind=excluded.asset_kind, alt_text=excluded.alt_text, is_primary=excluded.is_primary,
                 file_size=excluded.file_size, sha256=excluded.sha256""",
            (product_id, variant_id, stored_relative, safe_path.name, media_type, kind, _text(alt_text) or safe_path.stem.replace("-", " "), int(primary), len(content), _sha256_bytes(content)),
        )
        row = conn.execute("SELECT id FROM product_assets WHERE relative_path=?", (stored_relative,)).fetchone()
        return int(row["id"])


def scan_photo_assets(base_dir: str | Path | None = None, db_path: str | Path | None = None) -> dict[str, int]:
    """Index brand/model/product images and link raincoat/rainsuit color images to inventory.

    Uploaded asset convention:
      brand/image-brand.png                 -> brand asset
      model/model-adult.png/model-child.png -> model asset
      products/raincoat-COLOR.png           -> category Ponco + matching color
      products/rainsuit-COLOR.png           -> category Setelan Dewasa + matching color

    Child-category/model images are indexed as model assets, not falsely linked to a
    particular product color. Product filenames following the generic
    product-slug__color-slug convention also continue to work.
    """
    base, _data_dir, asset_dir = _paths(base_dir)
    asset_dir.mkdir(parents=True, exist_ok=True)
    target_db = db_path or (base / "Data" / "umkm.db")
    with closing(connect(target_db)) as conn:
        products = conn.execute(
            """SELECT p.id, p.name, c.name AS category FROM products p
               JOIN categories c ON c.id=p.category_id WHERE p.is_active=1"""
        ).fetchall()

    # Filenames use short color names: dusty -> Dusty Pink, skyblue -> Blue Sky.
    color_slug_aliases = {"dusty": "dusty-pink", "skyblue": "blue-sky"}
    indexed = unmatched = 0
    for photo in sorted(asset_dir.rglob("*")):
        if not photo.is_file() or photo.suffix.lower() not in IMAGE_EXTENSIONS:
            continue
        relative = photo.resolve().relative_to(base.resolve()).as_posix()
        rel_to_assets = photo.relative_to(asset_dir)
        top_folder = rel_to_assets.parts[0].casefold() if len(rel_to_assets.parts) > 1 else "products"
        asset_kind = {"brand": "brand", "model": "model", "products": "product"}.get(top_folder, "product")

        stem = slugify(photo.stem)
        match_product = None
        match_variant_color = None
        suffix = None

        if asset_kind == "product":
            target_category = None
            if stem.startswith("raincoat-"):
                target_category = "ponco"
                suffix = stem[len("raincoat-"):]
            elif stem.startswith("rainsuit-"):
                target_category = "setelan dewasa"
                suffix = stem[len("rainsuit-"):]

            if target_category:
                match_product = next(
                    (product for product in products
                     if normalize(product["category"]) == target_category
                     or normalize(product["name"]) == target_category),
                    None,
                )
            else:
                longest = -1
                for product in products:
                    product_slug = slugify(product["name"])
                    candidate_suffix = None
                    if stem == product_slug:
                        candidate_suffix = None
                    elif stem.startswith(product_slug + "__"):
                        candidate_suffix = stem[len(product_slug) + 2:]
                    elif stem.startswith(product_slug + "-"):
                        candidate_suffix = stem[len(product_slug) + 1:]
                    else:
                        continue
                    if len(product_slug) > longest:
                        match_product = product
                        suffix = candidate_suffix or None
                        longest = len(product_slug)

            if match_product is not None and suffix:
                canonical_suffix = color_slug_aliases.get(suffix, suffix)
                with closing(connect(target_db)) as conn:
                    variants = conn.execute(
                        "SELECT color FROM product_variants WHERE product_id=?",
                        (int(match_product["id"]),),
                    ).fetchall()
                for variant in variants:
                    if slugify(variant["color"]) == canonical_suffix:
                        match_variant_color = variant["color"]
                        break

        product_id = int(match_product["id"]) if match_product is not None else None
        register_photo(
            relative,
            product_id=product_id,
            color=match_variant_color,
            alt_text=(
                f"{match_product['name']} - {match_variant_color}"
                if match_product is not None and match_variant_color
                else (match_product["name"] if match_product is not None
                      else photo.stem.replace("-", " "))
            ),
            primary=bool(match_product is not None and not suffix),
            asset_kind=asset_kind,
            base_dir=base,
            db_path=target_db,
        )
        indexed += 1
        if asset_kind == "product" and product_id is None:
            unmatched += 1
    return {"indexed": indexed, "unmatched": unmatched}


def get_product_photos(name: str, category: str | None = None, color: str | None = None,
                       base_dir: str | Path | None = None, db_path: str | Path | None = None) -> list[Path]:
    """Return safe, existing photo paths for a product, prioritizing its color variant."""
    base, _data_dir, _asset_dir = _paths(base_dir)
    target_db = db_path or (base / "Data" / "umkm.db")
    params: list[Any] = [_text(name)]
    query = """SELECT a.relative_path FROM product_assets a
               JOIN products p ON p.id=a.product_id
               JOIN categories c ON c.id=p.category_id
               LEFT JOIN product_variants v ON v.id=a.variant_id
               WHERE p.name=? COLLATE NOCASE"""
    if category:
        query += " AND c.name=? COLLATE NOCASE"
        params.append(_text(category))
    if color:
        query += " AND (v.color=? COLLATE NOCASE OR a.is_primary=1)"
        params.append(_text(color))
        query += " ORDER BY CASE WHEN v.color=? COLLATE NOCASE THEN 0 ELSE 1 END, a.is_primary DESC, a.id"
        params.append(_text(color))
    else:
        query += " ORDER BY a.is_primary DESC, a.id"
    with closing(connect(target_db)) as conn:
        rows = conn.execute(query, params).fetchall()
    photos = []
    seen = set()
    for row in rows:
        path = _resolve_photo(base, row["relative_path"])
        if path and path not in seen:
            seen.add(path)
            photos.append(path)
    return photos



def list_products(db_path: str | Path | None = None, include_inactive: bool = False) -> list[dict[str, Any]]:
    """List products with category and variant details for a simple admin/data view."""
    where = "" if include_inactive else "WHERE p.is_active=1"
    with closing(connect(db_path)) as conn:
        rows = conn.execute(
            f"SELECT p.id, p.external_key, p.name, c.name AS category, p.size_text, p.price, p.stock, p.description, p.is_active "
            f"FROM products p JOIN categories c ON c.id=p.category_id {where} ORDER BY c.name, p.name, p.size_text"
        ).fetchall()
        results: list[dict[str, Any]] = []
        for row in rows:
            variants = conn.execute(
                "SELECT color, stock, sku FROM product_variants WHERE product_id=? ORDER BY color",
                (row["id"],),
            ).fetchall()
            results.append({
                "id": int(row["id"]), "external_key": row["external_key"], "nama": row["name"],
                "kategori": row["category"], "ukuran": row["size_text"], "harga": row["price"],
                "stok": row["stock"], "deskripsi": row["description"], "aktif": bool(row["is_active"]),
                "warna": [{"nama": item["color"], "stok": item["stock"], "sku": item["sku"]} for item in variants],
            })
        return results


def update_variant_stock(product_id: int, color: str, stock: int, db_path: str | Path | None = None) -> None:
    """Set stock for one product/color pair; rejects negative or missing inventory rows."""
    value = _as_int(stock)
    if value is None:
        raise ValueError("Stok harus bilangan bulat non-negatif.")
    with closing(connect(db_path)) as conn, conn:
        cursor = conn.execute(
            "UPDATE product_variants SET stock=?, updated_at=? WHERE product_id=? AND color=? COLLATE NOCASE",
            (value, _now(), int(product_id), _text(color)),
        )
        if cursor.rowcount == 0:
            raise LookupError(f"Variasi warna '{color}' tidak ditemukan untuk produk ID {product_id}.")


def set_complaint_status(complaint_id: int, status: str, db_path: str | Path | None = None) -> None:
    """Update a complaint workflow status."""
    allowed = {"baru", "diproses", "selesai", "ditolak"}
    normalized_status = normalize(status)
    if normalized_status not in allowed:
        raise ValueError(f"Status harus salah satu dari: {', '.join(sorted(allowed))}.")
    with closing(connect(db_path)) as conn, conn:
        cursor = conn.execute("UPDATE complaints SET status=? WHERE id=?", (normalized_status, int(complaint_id)))
        if cursor.rowcount == 0:
            raise LookupError(f"Komplain ID {complaint_id} tidak ditemukan.")


def get_complaints(limit: int = 100, db_path: str | Path | None = None) -> list[dict[str, Any]]:
    """Return latest complaints for an authorized admin/reporting flow."""
    limit = max(1, min(int(limit), 1000))
    with closing(connect(db_path)) as conn:
        rows = conn.execute(
            "SELECT id, chat_id, user_id, username, complaint_text, status, created_at FROM complaints ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()
        return [dict(row) for row in rows]


def get_ratings(limit: int = 100, db_path: str | Path | None = None) -> list[dict[str, Any]]:
    """Return latest ratings for internal reporting."""
    limit = max(1, min(int(limit), 1000))
    with closing(connect(db_path)) as conn:
        rows = conn.execute(
            "SELECT id, chat_id, user_id, rating, note, created_at FROM ratings ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()
        return [dict(row) for row in rows]

def get_dashboard_summary(db_path: str | Path | None = None) -> dict[str, Any]:
    """Small summary helpful for checking the database after migration."""
    with closing(connect(db_path)) as conn:
        product_count = conn.execute("SELECT COUNT(*) FROM products WHERE is_active=1").fetchone()[0]
        variant_count = conn.execute("SELECT COUNT(*) FROM product_variants").fetchone()[0]
        total_stock = conn.execute("SELECT COALESCE(SUM(stock), 0) FROM product_variants").fetchone()[0]
        faq_count = conn.execute("SELECT COUNT(*) FROM faq_items WHERE is_active=1").fetchone()[0]
        complaint_count = conn.execute("SELECT COUNT(*) FROM complaints").fetchone()[0]
        rating_stats = conn.execute("SELECT COUNT(*) AS total, AVG(rating) AS avg FROM ratings").fetchone()
        asset_count = conn.execute("SELECT COUNT(*) FROM product_assets").fetchone()[0]
    return {
        "products": int(product_count), "variants": int(variant_count), "variant_stock_total": int(total_stock),
        "faq_questions": int(faq_count), "complaints": int(complaint_count),
        "ratings": int(rating_stats["total"]),
        "average_rating": round(float(rating_stats["avg"]), 2) if rating_stats["avg"] is not None else None,
        "photos": int(asset_count),
    }
