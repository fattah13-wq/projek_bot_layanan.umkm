from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from src.database import (
    add_faq_item,
    add_product,
    get_dashboard_summary,
    get_faq_legacy,
    get_inventory_legacy,
    get_product_photos,
    update_variant_stock,
    import_legacy_json,
    init_db,
    save_complaint,
    save_rating,
    scan_photo_assets,
)


class DatabaseTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.base = Path(self.temp.name) / "Chatbot_tele"
        self.data = self.base / "Data"
        self.photo_dir = self.base / "src" / "assets" / "foto"
        self.data.mkdir(parents=True)
        self.photo_dir.mkdir(parents=True)
        self.db = self.data / "test.db"
        init_db(self.db, self.base)

    def tearDown(self) -> None:
        self.temp.cleanup()

    def _write_sources(self) -> None:
        (self.data / "stock_barang.json").write_text(json.dumps({
            "barang": [
                {
                    "nama": "Setelan Dewasa",
                    "kategori": "Setelan Dewasa",
                    "ukuran": "M/L",
                    "harga": 125000,
                    "warna": [
                        {"nama": "Hitam", "stok": 8},
                        {"nama": "Navy", "stok": 3},
                    ],
                }
            ]
        }, ensure_ascii=False), encoding="utf-8")
        (self.data / "faq.json").write_text(json.dumps({
            "Pengiriman": {
                "pertanyaan": ["Berapa lama pengiriman?", "Apakah bisa dilacak?"],
                "jawaban": ["Tanyakan estimasi ke admin.", "Nomor resi diberikan setelah dikirim."],
                "kata_kunci": [["pengiriman", "berapa lama"], ["lacak", "resi"]],
            }
        }, ensure_ascii=False), encoding="utf-8")
        (self.data / "komplain.json").write_text(json.dumps([
            {"tanggal": "2026-12-28 10:00:00", "isi_komplain": "Paket belum datang"}
        ], ensure_ascii=False), encoding="utf-8")
        (self.data / "penilaian.json").write_text(json.dumps([
            {"tanggal": "2026-12-28 10:05:00", "nilai": 5}
        ], ensure_ascii=False), encoding="utf-8")

    def test_import_legacy_json_and_idempotence(self) -> None:
        self._write_sources()
        result1 = import_legacy_json(self.base, self.db)
        self.assertEqual(result1["inventory"]["products"], 1)
        self.assertEqual(result1["inventory"]["variants"], 2)
        self.assertEqual(result1["faq"]["questions"], 2)
        self.assertEqual(result1["complaints"]["records"], 1)
        self.assertEqual(result1["ratings"]["records"], 1)

        inventory = get_inventory_legacy(self.db)
        self.assertEqual(inventory[0]["nama"], "Setelan Dewasa")
        self.assertEqual(inventory[0]["warna"][0]["nama"], "Hitam")
        product_id = add_product("Mantol", "Mantol", colors=[{"nama": "Hitam", "stok": 1}], db_path=self.db)
        update_variant_stock(product_id, "Hitam", 6, self.db)
        self.assertEqual(next(p for p in get_inventory_legacy(self.db) if p["nama"] == "Mantol")["warna"][0]["stok"], 6)
        faq = get_faq_legacy(self.db)
        self.assertEqual(faq["Pengiriman"]["jawaban"][1], "Nomor resi diberikan setelah dikirim.")

        result2 = import_legacy_json(self.base, self.db)
        self.assertEqual(result2["inventory"]["skipped"], 1)
        summary = get_dashboard_summary(self.db)
        self.assertEqual(summary["complaints"], 1)
        self.assertEqual(summary["ratings"], 1)

    def test_add_product_faq_complaint_rating(self) -> None:
        product_id = add_product(
            "Ponco", "Ponco", price=100000, stock=2,
            colors=[{"nama": "Biru", "stok": 2}], db_path=self.db,
        )
        self.assertGreater(product_id, 0)
        add_faq_item("Produk", "Bahan apa?", "Bahan tersedia pada deskripsi produk.", ["bahan"], db_path=self.db)
        save_complaint({"isi_komplain": "Perlu tindak lanjut", "chat_id": 99, "user_id": 7}, self.db)
        save_rating({"nilai": 4, "chat_id": 99, "user_id": 7}, self.db)
        summary = get_dashboard_summary(self.db)
        self.assertEqual(summary["products"], 1)
        self.assertEqual(summary["faq_questions"], 1)
        self.assertEqual(summary["complaints"], 1)
        self.assertEqual(summary["ratings"], 1)
        with self.assertRaises(ValueError):
            save_rating({"nilai": 7}, self.db)

    def test_photo_asset_indexing(self) -> None:
        add_product("Setelan Dewasa", "Setelan Dewasa", colors=[{"nama": "Hitam", "stok": 8}], db_path=self.db)
        photo = self.photo_dir / "setelan-dewasa__hitam.jpg"
        # A minimal test fixture; scanning verifies file naming/path registration, not image decoding.
        photo.write_bytes(b"test image bytes")
        result = scan_photo_assets(self.base, self.db)
        self.assertEqual(result["indexed"], 1)
        self.assertEqual(result["unmatched"], 0)
        found = get_product_photos("Setelan Dewasa", "Setelan Dewasa", "Hitam", self.base, self.db)
        self.assertEqual(found, [photo.resolve()])
        summary = get_dashboard_summary(self.db)
        self.assertEqual(summary["photos"], 1)

    def test_bizzaro_asset_mapping(self) -> None:
        self._write_sources()
        # Add Ponco as the category used by raincoat-*.png in the supplied photo pack.
        import json as _json
        source = _json.loads((self.data / "stock_barang.json").read_text(encoding="utf-8"))
        source["barang"][0]["warna"].append({"nama": "Dusty Pink", "stok": 0})
        source["barang"].append({
            "nama": "Ponco", "kategori": "Ponco", "harga": 0, "ukuran": "",
            "warna": [
                {"nama": "Sage", "stok": 0},
                {"nama": "Dusty Pink", "stok": 0},
                {"nama": "Blue Sky", "stok": 0},
            ],
        })
        (self.data / "stock_barang.json").write_text(_json.dumps(source, ensure_ascii=False), encoding="utf-8")
        products_dir = self.photo_dir / "products"
        brand_dir = self.photo_dir / "brand"
        model_dir = self.photo_dir / "model"
        for folder in (products_dir, brand_dir, model_dir):
            folder.mkdir(parents=True, exist_ok=True)
        (products_dir / "raincoat-sage.png").write_bytes(b"raincoat sage fixture")
        (products_dir / "rainsuit-dusty.png").write_bytes(b"rainsuit dusty fixture")
        (brand_dir / "image-brand.png").write_bytes(b"brand fixture")
        (model_dir / "model-child.png").write_bytes(b"child model fixture")

        result = import_legacy_json(self.base, self.db)
        self.assertEqual(result["photos"]["indexed"], 4)
        self.assertEqual(result["photos"]["unmatched"], 0)
        found_ponco = get_product_photos("Ponco", "Ponco", "Sage", self.base, self.db)
        found_suit = get_product_photos("Setelan Dewasa", "Setelan Dewasa", "Dusty Pink", self.base, self.db)
        self.assertEqual(found_ponco, [(products_dir / "raincoat-sage.png").resolve()])
        self.assertEqual(found_suit, [(products_dir / "rainsuit-dusty.png").resolve()])
        from src.database import connect
        with connect(self.db) as conn:
            rows = {row["filename"]: row["asset_kind"] for row in conn.execute("SELECT filename, asset_kind FROM product_assets")}
        self.assertEqual(rows["image-brand.png"], "brand")
        self.assertEqual(rows["model-child.png"], "model")


if __name__ == "__main__":
    unittest.main()
