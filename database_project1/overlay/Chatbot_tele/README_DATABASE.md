# Modul Database Chatbot Layanan UMKM

Modul ini menggabungkan data operasional yang sebelumnya berada di `Data/*.json` ke dalam SQLite, dan mencatat foto yang diletakkan pada `src/assets/foto/`.

## Struktur yang dituju

```text
Chatbot_tele/
├── Data/
│   ├── stock_barang.json       # data lama: produk dan stok per warna
│   ├── faq.json                # data lama: FAQ per kategori
│   ├── komplain.json           # data lama, diimpor saat migrasi
│   ├── penilaian.json          # data lama, diimpor saat migrasi
│   ├── umkm.db                 # DATABASE SQLITE, dibuat otomatis
│   └── README.md
├── src/
│   ├── __init__.py
│   ├── database.py             # koneksi, skema, query, CRUD, path foto
│   └── assets/
│       └── foto/
│           ├── brand/          # logo Bizzaro
│           ├── model/          # foto model dewasa/anak
│           └── products/       # foto produk per warna
├── scripts/
│   └── migrate_json_to_sqlite.py
├── tests/
│   └── test_database.py
├── .gitignore
└── README_DATABASE.md
```

## Tabel database

| Tabel | Isi |
|---|---|
| `categories` | Kategori produk seperti Setelan Dewasa/Ponco/Celana Anak. |
| `products` | Nama, kategori, ukuran, deskripsi, harga, dan stok umum. |
| `product_variants` | Warna, SKU opsional, dan stok untuk tiap warna/variasi. |
| `product_assets` | Path relatif, jenis aset (`brand`, `model`, `product`), tipe media, ukuran, hash, dan relasi foto ke produk/variasi. |
| `faq_categories` | Kategori FAQ. |
| `faq_items` | Pertanyaan, jawaban, kata kunci, urutan. |
| `complaints` | Isi komplain, waktu, identitas Telegram bila tersedia, dan status tindak lanjut. |
| `ratings` | Nilai 1–5, waktu, identitas Telegram bila tersedia, dan catatan opsional. |
| `migration_log` | Hash file sumber supaya impor JSON yang sama tidak diduplikasi. |

## Catatan penting foto

Foto **tidak dimasukkan sebagai BLOB ke SQLite**. File gambar tetap berada di `src/assets/foto/`; tabel `product_assets` menyimpan path yang relatif terhadap folder `Chatbot_tele`, misalnya `src/assets/foto/setelan-dewasa__hitam.jpg`. Ini memudahkan pengiriman foto ke Telegram dan menjaga database tetap kecil.

Asset yang dikirim pengguna dikelompokkan di `src/assets/foto/brand`, `src/assets/foto/model`, dan `src/assets/foto/products`. File `raincoat-{warna}.png` dipetakan ke kategori Ponco, sedangkan `rainsuit-{warna}.png` dipetakan ke Setelan Dewasa; `dusty` dipetakan ke Dusty Pink dan `skyblue` ke Blue Sky. Logo/model dicatat sebagai tipe aset tersendiri, bukan stok produk. Detail ada di `src/assets/foto/README.md`. Untuk foto lain, penamaan umum `slug-produk__slug-warna.jpg` tetap didukung.

## Cara membuat database dari Data yang sudah ada

Pastikan struktur ini sudah ada:

- `Data/stock_barang.json`
- `Data/faq.json`
- `Data/komplain.json` (opsional)
- `Data/penilaian.json` (opsional)
- folder `src/assets/foto/` (foto boleh ditambahkan belakangan)

Dari terminal VS Code, masuk ke folder `Chatbot_tele`, lalu jalankan:

```bash
python3 scripts/migrate_json_to_sqlite.py
```

Skrip membuat `Data/umkm.db`, membuat tabel, mengimpor stok/FAQ/riwayat JSON, lalu memindai folder foto. File JSON sumber **tidak dihapus**. Menjalankan migrasi ulang dengan sumber yang sama tidak menggandakan komplain/rating; sumber stok dan FAQ juga dilewati jika hash sama.

Untuk paksa impor ulang stok/FAQ:

```bash
python3 scripts/migrate_json_to_sqlite.py --force
```

`--force` tidak menghapus database dan tidak menggandakan record komplain/rating yang sudah diimpor.

## Uji modul database

```bash
python3 -m unittest discover -s tests -v
```

Tes menggunakan database sementara dan tidak menyentuh `Data/umkm.db` asli.

## Integrasi dengan `main.py`

Modul ini sudah menyediakan adapter supaya transisi kode bot lebih mudah:

```python
from src.database import (
    append_record_compat,
    get_faq_legacy,
    get_inventory_legacy,
    import_legacy_json,
    init_db,
)

DB_PATH = BASE_DIR / "Data" / "umkm.db"
init_db(db_path=DB_PATH, base_dir=BASE_DIR)
import_legacy_json(base_dir=BASE_DIR, db_path=DB_PATH)
DAFTAR_BARANG = get_inventory_legacy(db_path=DB_PATH)
DAFTAR_FAQ = get_faq_legacy(db_path=DB_PATH)

# Ganti isi append_json_record(filename, record) yang lama dengan:
def append_json_record(filename, record):
    return append_record_compat(filename, record, db_path=DB_PATH)
```

Setelah integrasi, data produk dan FAQ dibaca dari SQLite; komplain dan penilaian baru ditulis ke SQLite. Tambahkan `chat_id`, `user_id`, dan `username` ke record jika ingin data tindak lanjut terhubung dengan pengguna Telegram. Import pertama tetap dilakukan dari file JSON yang ada.

## Contoh penggunaan fungsi database

```python
from src.database import add_product, add_faq_item, save_complaint, save_rating

product_id = add_product(
    "Setelan Dewasa", "Setelan Dewasa",
    size="M/L", price=125000,
    colors=[{"nama": "Hitam", "stok": 8}, {"nama": "Navy", "stok": 5}],
)
add_faq_item("Pengiriman", "Berapa lama pengiriman?", "Silakan konfirmasi estimasi ke admin.", ["pengiriman", "berapa lama sampai"])
# Simpan komplain/rating baru ketika bot menerima data pelanggan:
# save_complaint({"isi_komplain": "Contoh komplain", "chat_id": 123, "user_id": 456})
# save_rating({"nilai": 5, "chat_id": 123, "user_id": 456})
```

Harga pada contoh hanya demonstrasi fungsi, **bukan harga produk dari tokomu**. Jangan masukkan contoh tersebut ke data produksi kecuali sudah diverifikasi.
