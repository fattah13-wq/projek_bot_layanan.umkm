#!/usr/bin/env python3
"""Safely merge database + Bizzaro image assets into an existing Chatbot_tele folder."""
from __future__ import annotations

import argparse
import shutil
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OVERLAY = ROOT / "overlay" / "Chatbot_tele"
DB_IMPORT = (
    "from src.database import (append_record_compat, get_faq_legacy, "
    "get_inventory_legacy, import_legacy_json, init_db)"
)
PHOTO_IMPORT = "from src.product_images import brand_logo_path, product_photo_path"


def replace_once(text: str, old: str, new: str, label: str) -> tuple[str, bool]:
    if new in text:
        return text, False
    count = text.count(old)
    if count != 1:
        raise RuntimeError(
            f"Tidak bisa {label}: pola lama ditemukan {count} kali (seharusnya 1). "
            "main.py tidak ditulis; minta aku periksa versi file kamu."
        )
    return text.replace(old, new, 1), True


def patch_main_text(content: str) -> tuple[str, list[str]]:
    changes: list[str] = []

    # Database/photo imports.
    if DB_IMPORT not in content:
        anchor = "from dotenv import load_dotenv\n"
        if anchor not in content:
            raise RuntimeError("Tidak menemukan import 'from dotenv import load_dotenv' di main.py.")
        content = content.replace(anchor, anchor + DB_IMPORT + "\n" + PHOTO_IMPORT + "\n", 1)
        changes.append("menghubungkan main.py ke SQLite dan helper foto")
    elif PHOTO_IMPORT not in content:
        anchor = DB_IMPORT + "\n"
        if anchor not in content:
            raise RuntimeError("Tidak menemukan import database untuk menyisipkan helper foto.")
        content = content.replace(anchor, anchor + PHOTO_IMPORT + "\n", 1)
        changes.append("menambahkan helper foto")

    # Seed/refresh SQLite from the existing JSON source files, then use DB reads.
    old_inventory_loader = '''def ambil_data_barang():
    lokasi_file = os.path.join(
        lokasi_project,
        "Data",
        "stock_barang.json"
    )

    with open(lokasi_file, "r", encoding="utf-8") as file:
        data = json.load(file)

    return data["barang"]'''
    new_inventory_loader = '''def ambil_data_barang():
    # JSON lama dijadikan sumber impor awal; data runtime dibaca dari SQLite.
    init_db(base_dir=lokasi_project)
    import_legacy_json(base_dir=lokasi_project)
    return get_inventory_legacy()'''
    content, changed = replace_once(content, old_inventory_loader, new_inventory_loader, "menghubungkan data stok ke SQLite")
    if changed:
        changes.append("membaca stok/variasi warna dari SQLite")

    old_faq_loader = '''def ambil_data_faq():
    lokasi_file = os.path.join(
        lokasi_project,
        "Data",
        "faq.json"
    )

    with open(lokasi_file, "r", encoding="utf-8") as file:
        data = json.load(file)

    return data'''
    new_faq_loader = '''def ambil_data_faq():
    # FAQ disimpan di SQLite setelah diimpor dari Data/faq.json.
    return get_faq_legacy()'''
    content, changed = replace_once(content, old_faq_loader, new_faq_loader, "menghubungkan FAQ ke SQLite")
    if changed:
        changes.append("membaca FAQ dari SQLite")

    # Show brand image on /start.
    old_start = "def sapa_user(message):\n    bot.reply_to(\n"
    new_start = '''def sapa_user(message):
    logo_path = brand_logo_path()
    if logo_path is not None:
        with logo_path.open("rb") as photo:
            bot.send_photo(
                message.chat.id,
                photo,
                caption="🌧️ Bizzaro — Unstoppable in Rain",
            )
    bot.reply_to(
'''
    content, changed = replace_once(content, old_start, new_start, "menambahkan logo di /start")
    if changed:
        changes.append("menampilkan logo Bizzaro di /start")

    # FAQ database stores one answer per question. Select matching answer by index.
    old_faq_selected = '''    daftar_pertanyaan = daftar_faq[kategori]["pertanyaan"]
    jawaban = daftar_faq[kategori]["jawaban"]'''
    new_faq_selected = '''    daftar_pertanyaan = daftar_faq[kategori]["pertanyaan"]
    jawaban_data = daftar_faq[kategori]["jawaban"]
    jawaban = (
        jawaban_data[nomor]
        if isinstance(jawaban_data, list) and nomor < len(jawaban_data)
        else jawaban_data
    )'''
    content, changed = replace_once(content, old_faq_selected, new_faq_selected, "memilih jawaban FAQ yang sesuai")
    if changed:
        changes.append("menampilkan jawaban FAQ yang cocok dengan pertanyaannya")

    old_free_faq_answer = '''        pertanyaan_faq = daftar_faq[kategori]["pertanyaan"][nomor]
        jawaban = daftar_faq[kategori]["jawaban"]'''
    new_free_faq_answer = '''        pertanyaan_faq = daftar_faq[kategori]["pertanyaan"][nomor]
        jawaban_data = daftar_faq[kategori]["jawaban"]
        jawaban = (
            jawaban_data[nomor]
            if isinstance(jawaban_data, list) and nomor < len(jawaban_data)
            else jawaban_data
        )'''
    content, changed = replace_once(content, old_free_faq_answer, new_free_faq_answer, "memilih jawaban FAQ untuk pertanyaan bebas")
    if changed:
        changes.append("memperbaiki pencocokan jawaban FAQ bebas")

    # Normalize button callback category names: underscores in callback -> spaces in data.
    old_category = '''    kategori_dipilih = call.data.replace(
        "kategori_", "", 1
    )'''
    new_category = '''    kategori_dipilih = call.data.replace(
        "kategori_", "", 1
    ).replace("_", " ")'''
    content, changed = replace_once(content, old_category, new_category, "menyamakan format nama kategori")
    if changed:
        changes.append("memperbaiki nama kategori underscore/spasi")

    # Show a representative photo after a user selects a category.
    old_category_send = '''    pertanyaan = bot.send_message(
        call.message.chat.id,
        pesan
    )'''
    new_category_send = '''    foto_kategori = product_photo_path(kategori_dipilih)
    if foto_kategori is not None:
        with foto_kategori.open("rb") as photo:
            bot.send_photo(
                call.message.chat.id,
                photo,
                caption=f"📸 Contoh foto kategori {kategori_dipilih}",
            )

    pertanyaan = bot.send_message(
        call.message.chat.id,
        pesan
    )'''
    content, changed = replace_once(content, old_category_send, new_category_send, "menambahkan foto contoh kategori")
    if changed:
        changes.append("menampilkan foto contoh saat kategori dipilih")

    # Send color-specific photo for adult Ponco/Setelan Dewasa, or the provided child model image.
    old_product_send = '''            bot.send_message(
                message.chat.id,
                pesan
            )'''
    new_product_send = '''            photo_path = product_photo_path(
                barang.get("kategori"),
                warna["nama"] if warna is not None else None,
            )
            if photo_path is not None:
                with photo_path.open("rb") as photo:
                    bot.send_photo(
                        message.chat.id,
                        photo,
                        caption=pesan,
                    )
            else:
                bot.send_message(
                    message.chat.id,
                    pesan
                )'''
    content, changed = replace_once(content, old_product_send, new_product_send, "menambahkan foto sesuai produk/warna")
    if changed:
        changes.append("mengirim foto produk sesuai kategori dan warna")

    # Write complaints to SQLite instead of editing JSON files during every conversation.
    old_complaint_save = '''    # Lokasi file penyimpanan komplain
    lokasi_file = os.path.join(
        lokasi_project,
        "Data",
        "komplain.json"
    )

    # Membaca data komplain yang sudah ada
    with open(lokasi_file, "r", encoding="utf-8") as file:
        data_komplain = json.load(file)
    # Membuat data komplain baru
    komplain_baru = {
        "tanggal": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "isi_komplain": isi_komplain
    }

    # Menambahkan komplain ke daftar
    data_komplain.append(komplain_baru)

    # Menyimpan kembali ke JSON
    with open(lokasi_file, "w", encoding="utf-8") as file:
        json.dump(
            data_komplain,
            file,
            indent=4,
            ensure_ascii=False
        )'''
    new_complaint_save = '''    append_record_compat(
        "komplain.json",
        {
            "tanggal": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "isi_komplain": isi_komplain,
            "chat_id": message.chat.id,
            "user_id": message.from_user.id if message.from_user else None,
            "username": message.from_user.username if message.from_user else None,
        },
    )'''
    content, changed = replace_once(content, old_complaint_save, new_complaint_save, "menghubungkan penyimpanan komplain ke SQLite")
    if changed:
        changes.append("menyimpan komplain ke SQLite")

    old_rating_function = '''lokasi_penilaian = os.path.join(
    lokasi_project, "Data", "penilaian.json"
)

def simpan_data_penilaian(nilai):
    with open(lokasi_penilaian, "r", encoding="utf-8") as file:
        data = json.load(file)

    data_baru = {
        "tanggal": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "nilai": int(nilai)
    }

    data.append(data_baru)

    with open(lokasi_penilaian, "w", encoding="utf-8") as file:
        json.dump(data, file, indent=4, ensure_ascii=False)'''
    new_rating_function = '''def simpan_data_penilaian(nilai, message=None):
    record = {
        "tanggal": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "nilai": int(nilai),
        "chat_id": message.chat.id if message is not None else None,
        "user_id": message.from_user.id if message is not None and message.from_user else None,
        "username": message.from_user.username if message is not None and message.from_user else None,
    }
    append_record_compat("penilaian.json", record)'''
    content, changed = replace_once(content, old_rating_function, new_rating_function, "menghubungkan penyimpanan penilaian ke SQLite")
    if changed:
        changes.append("menyimpan penilaian ke SQLite")

    old_rating_call = "        simpan_data_penilaian(nilai)"
    new_rating_call = "        simpan_data_penilaian(nilai, message)"
    content, changed = replace_once(content, old_rating_call, new_rating_call, "mengirim identitas penilai ke database")
    if changed:
        changes.append("menyimpan identitas Telegram pada penilaian")

    return content, changes


def copy_overlay(project_dir: Path) -> list[str]:
    copied: list[str] = []
    for source in sorted(OVERLAY.rglob("*")):
        if not source.is_file() or "__pycache__" in source.parts or source.suffix == ".pyc":
            continue
        relative = source.relative_to(OVERLAY)
        # Never copy README.md over the user's application README.
        if relative.as_posix() in {"README.md", ".gitignore"}:
            continue
        destination = project_dir / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        # Preserve an existing package marker and local Data README.
        if destination.exists() and relative.as_posix() in {"src/__init__.py", "Data/README.md"}:
            continue
        shutil.copy2(source, destination)
        copied.append(relative.as_posix())
    return copied


def ensure_gitignore(project_dir: Path) -> None:
    path = project_dir / ".gitignore"
    existing = path.read_text(encoding="utf-8") if path.exists() else ""
    entries = ["Data/umkm.db", "Data/umkm.db-shm", "Data/umkm.db-wal", "__pycache__/", "*.py[cod]"]
    missing = [line for line in entries if line not in existing.splitlines()]
    if missing:
        with path.open("a", encoding="utf-8") as stream:
            if existing and not existing.endswith("\n"):
                stream.write("\n")
            stream.write("\n# Generated local SQLite/cache files\n")
            stream.write("\n".join(missing) + "\n")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", required=True, type=Path,
                        help="Path to the existing Chatbot_tele folder, not the extracted patch folder.")
    args = parser.parse_args()

    project_dir = args.project.expanduser().resolve()
    main_file = project_dir / "main.py"
    if not main_file.is_file():
        print(f"ERROR: {main_file} tidak ditemukan. --project harus menunjuk ke folder aplikasi yang berisi main.py.", file=sys.stderr)
        return 2
    if not OVERLAY.is_dir():
        print(f"ERROR: folder overlay tidak ditemukan: {OVERLAY}", file=sys.stderr)
        return 2

    try:
        original = main_file.read_text(encoding="utf-8")
        patched, changes = patch_main_text(original)
    except (OSError, RuntimeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    backup = None
    if patched != original:
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        backup = main_file.with_name(f"main.py.before_assets_{stamp}.bak")
        shutil.copy2(main_file, backup)

    copied = copy_overlay(project_dir)
    ensure_gitignore(project_dir)
    if patched != original:
        main_file.write_text(patched, encoding="utf-8")

    print("Integrasi database + asset selesai disalin.")
    print(f"Folder aplikasi: {project_dir}")
    print(f"File overlay disalin/diperbarui: {len(copied)}")
    print("Perubahan main.py: " + (", ".join(changes) if changes else "sudah terpasang; tidak perlu diubah lagi"))
    if backup:
        print(f"Cadangan main.py lama: {backup}")
    print("Data JSON lama tidak ditimpa atau dihapus.")
    print("Berikutnya jalankan: python3 scripts/migrate_json_to_sqlite.py")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
