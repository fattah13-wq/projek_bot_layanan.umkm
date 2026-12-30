# Bizzaro assets (logo, model, produk, dan warna)

Folder ini adalah sumber file gambar. **File gambar tetap disimpan sebagai file**, sedangkan SQLite mencatat path, tipe aset, metadata, dan relasi produk/warna.

```text
assets/foto/
├── brand/image-brand.png
├── model/model-adult.png
├── model/model-child.png
└── products/
    ├── raincoat-hitam.png
    ├── raincoat-krem.png
    ├── raincoat-sage.png
    ├── raincoat-dusty.png
    ├── raincoat-lilac.png
    ├── raincoat-army.png
    ├── raincoat-skyblue.png
    ├── raincoat-burgundy.png
    ├── raincoat-navy.png
    └── rainsuit-...png (warna yang sama)
```

## Cara kode memakainya

- `brand/image-brand.png`: otomatis dikirim saat pengguna menjalankan `/start`.
- `model/model-adult.png`: foto contoh kategori Setelan Dewasa sebelum memilih warna.
- `model/model-child.png`: foto contoh kategori anak. Ini **foto model umum**, bukan foto potongan warna yang spesifik.
- `products/raincoat-{warna}.png`: foto warna untuk kategori `Ponco`.
- `products/rainsuit-{warna}.png`: foto warna untuk kategori `Setelan Dewasa`.

Nama warna pada nama file disesuaikan dengan `Data/stock_barang.json`: `dusty` = `Dusty Pink`; `skyblue` = `Blue Sky`. File `*-navy.png` tetap disimpan, tetapi `Navy` belum tercatat di variasi stok JSON saat aset ini disiapkan, jadi jangan dianggap stok tersedia sebelum datanya ditambahkan.

Foto-foto dipindai ke tabel `product_assets`; setiap foto produk akan ditautkan ke produk dan variasi warna jika nama kategorinya cocok. Logo dan foto model dicatat sebagai `asset_kind=brand` atau `model`, tanpa dipalsukan sebagai stok produk.
