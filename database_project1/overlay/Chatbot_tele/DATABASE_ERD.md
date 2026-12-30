# Rancangan Database — Chatbot Layanan UMKM

## ERD

```mermaid
erDiagram
    CATEGORIES ||--o{ PRODUCTS : contains
    PRODUCTS ||--o{ PRODUCT_VARIANTS : has
    PRODUCTS ||--o{ PRODUCT_ASSETS : displays
    PRODUCT_VARIANTS o|--o{ PRODUCT_ASSETS : optional_color_photo
    FAQ_CATEGORIES ||--o{ FAQ_ITEMS : contains

    CATEGORIES {
        integer id PK
        text name UK
        text slug UK
    }
    PRODUCTS {
        integer id PK
        text external_key UK
        integer category_id FK
        text name
        text size_text
        integer price
        integer stock
        text description
        integer is_active
    }
    PRODUCT_VARIANTS {
        integer id PK
        integer product_id FK
        text color
        integer stock
        text sku UK
    }
    PRODUCT_ASSETS {
        integer id PK
        integer product_id FK
        integer variant_id FK
        text relative_path UK
        text filename
        text media_type
        text asset_kind
        text alt_text
        text sha256
        integer is_primary
    }
    FAQ_CATEGORIES {
        integer id PK
        text name UK
        integer sort_order
    }
    FAQ_ITEMS {
        integer id PK
        integer category_id FK
        text question
        text answer
        text keywords_json
        integer sort_order
    }
    COMPLAINTS {
        integer id PK
        text chat_id
        text user_id
        text username
        text complaint_text
        text status
        text created_at
    }
    RATINGS {
        integer id PK
        text chat_id
        text user_id
        integer rating
        text note
        text created_at
    }
```

## Aturan data

1. `products.price` menyimpan harga dalam Rupiah bulat, bukan teks seperti `Rp125.000`. Nilai kosong menjadi `NULL`; jangan mengisi harga contoh untuk produk asli.
2. `product_variants.stock` adalah stok spesifik per warna. Nilai stok harus bilangan bulat non-negatif atau `NULL` bila belum diketahui.
3. Nama kategori/warna dibandingkan tanpa membedakan kapitalisasi dan underscore/spasi melalui fungsi normalisasi.
4. `product_assets.relative_path` contohnya `src/assets/foto/products/rainsuit-hitam.png`. Berkas foto tetap ada di sistem berkas, bukan disimpan sebagai BLOB di SQLite. `asset_kind` membedakan `brand`, `model`, dan `product`.
5. `complaints.status` dimulai dari `baru`; status tindak lanjut yang disediakan: `baru`, `diproses`, `selesai`, `ditolak`.
6. `ratings.rating` dibatasi oleh database menjadi integer 1 sampai 5.
7. `migration_log` mencatat hash setiap file sumber agar file JSON yang sama tidak diimpor ulang setiap kali skrip dijalankan.

## Jalur data

```text
Data/stock_barang.json ──┐
Data/faq.json ────────────┤
Data/komplain.json ───────┼──> scripts/migrate_json_to_sqlite.py ──> Data/umkm.db
Data/penilaian.json ──────┘                                           ▲
src/assets/foto/* ─────────────── scan metadata/path foto ─────────────┘
```

`Data/*.json` tetap menjadi sumber impor/migrasi lama. Setelah bot dihubungkan dengan fungsi SQLite, data baru harus ditulis ke SQLite lewat `src/database.py` agar tidak terpecah di dua tempat.
