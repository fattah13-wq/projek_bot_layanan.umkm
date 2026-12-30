-- Referensi skema; sumber implementasi utama ada di src/database.py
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
