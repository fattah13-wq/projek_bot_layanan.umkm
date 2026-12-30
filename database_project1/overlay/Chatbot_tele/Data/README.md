# Folder Data

`stock_barang.json`, `faq.json`, `komplain.json`, dan `penilaian.json` tetap dipertahankan sebagai sumber data lama/seed. Skrip migrasi mengimpor data tersebut ke `umkm.db` tanpa menghapus JSON.

- `schema.sql`: dokumentasi skema SQLite.
- `umkm.db`: dibuat otomatis saat migrasi atau saat bot dimulai; file lokal ini tidak perlu ditimpa manual.

Harga dan stok yang masih `0` di JSON tetap `0` setelah migrasi—database tidak mengarang harga/stok. Perbarui sesuai data bisnis sebenarnya.
