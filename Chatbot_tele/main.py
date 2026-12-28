import json
import os
import re
import telebot
from datetime import datetime
from dotenv import load_dotenv


lokasi_project = os.path.dirname(os.path.abspath(__file__))

load_dotenv(os.path.join(lokasi_project, ".env"))

API_TOKEN = os.getenv("API_TOKEN")

if not API_TOKEN:
    raise ValueError("API_TOKEN belum ditemukan di file .env")

bot = telebot.TeleBot(API_TOKEN)

try:
    info = bot.get_me()
    print("Koneksi Telegram berhasil!")
    print("Nama bot:", info.first_name)
    print("Username:", info.username)

except Exception as e:
    print("Gagal menghubungkan bot:", e)

# Mengambil data barang dari JSON
def ambil_data_barang():
    lokasi_file = os.path.join(
        lokasi_project,
        "Data",
        "stock_barang.json"
    )

    with open(lokasi_file, "r", encoding="utf-8") as file:
        data = json.load(file)

    return data["barang"]

daftar_barang = ambil_data_barang()


# Mengambil data FAQ dari JSON
def ambil_data_faq():
    lokasi_file = os.path.join(
        lokasi_project,
        "Data",
        "faq.json"
    )

    with open(lokasi_file, "r", encoding="utf-8") as file:
        data = json.load(file)

    return data


daftar_faq = ambil_data_faq()


# 1. MENU UTAMA (/start)
@bot.message_handler(commands=['start'])
def sapa_user(message):
    bot.reply_to(
        message,
        "👋 Halo! Selamat datang di Layanan Mantolku Bizzaro.\n\n"
        "Ada yang bisa kami bantu?\n\n"
        "1. /barang - Informasi barang\n"
        "2. /faq - FAQ / Informasi layanan\n"
        "3. /komplain - Sampaikan keluhan\n"
        "4. /penilaian - Berikan penilaian layanan\n"
        "5. /admin - Hubungi admin\n\n"
        "Silakan pilih layanan yang kamu butuhkan."
    )


# 2. FAQ / INFORMASI LAYANAN (/faq)

# Membuat tombol kategori FAQ
def tombol_faq():
    markup = telebot.types.InlineKeyboardMarkup(row_width=2)

    tombol_pemesanan = telebot.types.InlineKeyboardButton(
        "🛒 Pemesanan", callback_data="faq_pemesanan"
    )

    tombol_pembayaran = telebot.types.InlineKeyboardButton(
        "💳 Pembayaran", callback_data="faq_pembayaran"
    )

    tombol_pengiriman = telebot.types.InlineKeyboardButton(
        "📦 Pengiriman", callback_data="faq_pengiriman"
    )

    tombol_produk = telebot.types.InlineKeyboardButton(
        "🌧️ Produk", callback_data="faq_produk"
    )

    tombol_layanan = telebot.types.InlineKeyboardButton(
        "ℹ️ Layanan", callback_data="faq_layanan"
    )

    markup.add(
        tombol_pemesanan,
        tombol_pembayaran,
        tombol_pengiriman,
        tombol_produk,
        tombol_layanan
    )
    tombol_tulis = telebot.types.InlineKeyboardButton(
    "✍️ Tulis Pertanyaan Sendiri",
    callback_data="faq_tulis"
)

    markup.add(tombol_tulis)

    return markup


# Memulai layanan FAQ
@bot.message_handler(commands=['faq'])
def mulai_faq(message):
    bot.reply_to(
        message,
        "❓ PUSAT BANTUAN MANTOLKU BIZZARO\n\n"
        "Silakan pilih kategori informasi yang ingin kamu ketahui:",
        reply_markup=tombol_faq()
    )


# Menangani klik kategori FAQ

# Memproses pilihan kategori FAQ
@bot.callback_query_handler(
    func=lambda call: call.data in [
        f"faq_{kategori}" for kategori in daftar_faq
    ]
)
def proses_kategori_faq(call):

    kategori = call.data.replace("faq_", "", 1)

    pertanyaan = daftar_faq[kategori]["pertanyaan"]

    markup = telebot.types.InlineKeyboardMarkup(row_width=1)

    for i, teks in enumerate(pertanyaan):
        tombol = telebot.types.InlineKeyboardButton(
            teks,
            callback_data=f"faq_tanya_{kategori}_{i}"
        )
        markup.add(tombol)

    bot.answer_callback_query(call.id)

    bot.send_message(
        call.message.chat.id,
        f"📌 KATEGORI {kategori.upper()}\n\n"
        "Silakan pilih pertanyaan yang ingin kamu ketahui:",
        reply_markup=markup
    )

# Memproses pilihan pertanyaan dan menampilkan jawaban FAQ
@bot.callback_query_handler(
    func=lambda call: call.data.startswith("faq_tanya_")
)
def jawab_pertanyaan_faq(call):

    bagian = call.data.split("_")

    kategori = bagian[2]
    nomor = int(bagian[3])

    daftar_pertanyaan = daftar_faq[kategori]["pertanyaan"]
    jawaban = daftar_faq[kategori]["jawaban"]

    if nomor >= len(daftar_pertanyaan):
        bot.answer_callback_query(
            call.id,
            "Pertanyaan tidak ditemukan."
        )
        return

    pertanyaan = daftar_pertanyaan[nomor]

    bot.answer_callback_query(call.id)

    bot.send_message(
        call.message.chat.id,
        f"❓ {pertanyaan}\n\n"
        f"💬 {jawaban}"
    )
    # Memulai input pertanyaan sendiri
@bot.callback_query_handler(
    func=lambda call: call.data == "faq_tulis"
)
def mulai_input_faq(call):
    bot.answer_callback_query(call.id)

    pesan = bot.send_message(
        call.message.chat.id,
        "✍️ SILAKAN TULIS PERTANYAANMU\n\n"
        "Ketik pertanyaan seputar produk atau layanan Mantolku."
    )

    bot.register_next_step_handler(
        pesan,
        proses_pertanyaan_bebas
    )
# Memproses pertanyaan berdasarkan kata kunci

# Memproses pertanyaan berdasarkan kata kunci
def proses_pertanyaan_bebas(message):

    if not message.text:
        bot.reply_to(
            message,
            "Mohon kirim pertanyaan dalam bentuk teks."
        )
        return

    if message.text.lower().strip() == "selesai":
        bot.reply_to(
            message,
            "Terima kasih sudah menggunakan layanan FAQ Mantolku!\n\n"
            "Ketik /start untuk kembali ke menu utama."
        )
        return

    teks_pengguna = re.sub(
        r"[^a-z0-9\s]",
        " ",
        message.text.lower()
    )

    teks_pengguna = " ".join(teks_pengguna.split())

    hasil_terbaik = None
    skor_terbaik = 0

    for kategori, data in daftar_faq.items():
        for i, daftar_kata in enumerate(data["kata_kunci"]):
            skor = 0

            for kata in daftar_kata:
                kata = kata.lower()

                if kata in teks_pengguna:
                    skor += len(kata.split())

            if skor > skor_terbaik:
                skor_terbaik = skor
                hasil_terbaik = {
                    "kategori": kategori,
                    "nomor": i
                }

    if hasil_terbaik is not None:
        kategori = hasil_terbaik["kategori"]
        nomor = hasil_terbaik["nomor"]

        pertanyaan_faq = daftar_faq[kategori]["pertanyaan"][nomor]
        jawaban = daftar_faq[kategori]["jawaban"]

        bot.reply_to(
            message,
            f"❓ {pertanyaan_faq}\n\n"
            f"💬 {jawaban}"
        )

    else:
        bot.reply_to(
            message,
            "Maaf, pertanyaanmu belum dapat kami kenali."
        )

    # Meminta pertanyaan berikutnya
    pesan_lanjutan = bot.send_message(
        message.chat.id,
        "❓ Apakah ada pertanyaan lainnya?\n\n"
        "Silakan ketik pertanyaan berikutnya.\n"
        "Ketik 'selesai' untuk mengakhiri."
    )

    bot.register_next_step_handler(
        pesan_lanjutan,
        proses_pertanyaan_bebas
    )

# 2. INFORMASI BARANG (/barang)

# Membuat tombol kategori
def tombol_kategori():
    markup = telebot.types.InlineKeyboardMarkup(row_width=2)

    tombol_setelan_dewasa = telebot.types.InlineKeyboardButton(
        "🧥 Setelan Dewasa", callback_data="kategori_Setelan_Dewasa"
    )

    tombol_ponco = telebot.types.InlineKeyboardButton(
        "🌧️ Ponco", callback_data="kategori_Ponco"
    )

    tombol_setelan_anak = telebot.types.InlineKeyboardButton(
        "🧒🧥 Setelan Anak", callback_data="kategori_Setelan_Anak"
    )

    tombol_ponco_anak = telebot.types.InlineKeyboardButton(
        "🧒🌧️ Ponco Celana Anak", callback_data="kategori_Ponco_Celana_Anak"
    )

    markup.add(
        tombol_setelan_dewasa,
        tombol_ponco,
        tombol_setelan_anak,
        tombol_ponco_anak
    )

    return markup

# Memulai layanan informasi barang
@bot.message_handler(commands=['barang'])
def mulai_cari_barang(message):
    bot.reply_to(
        message,
        "📦 SELAMAT DATANG DI INFORMASI PRODUK MANTOLKU\n\n"
        "Silakan pilih kategori produk yang ingin kamu lihat:",
        reply_markup=tombol_kategori()
    )


# Menampilkan produk berdasarkan kategori
@bot.callback_query_handler(
    func=lambda call: call.data.startswith("kategori_")
)
def pilih_kategori(call):
    bot.answer_callback_query(call.id)

    kategori_dipilih = call.data.replace(
        "kategori_", "", 1
    )

    pesan = (
        f"📦 KATEGORI: {kategori_dipilih.upper()}\n\n"
        "Berikut daftar produk yang tersedia:\n\n"
    )

    for barang in daftar_barang:
        if barang["kategori"].lower() == kategori_dipilih.lower():

            pesan += f"• {barang['nama'].strip()}\n"

            # Menampilkan pilihan warna untuk produk Mantol
            if isinstance(barang.get("warna"), list):
                warna_tersedia = [
                    warna["nama"]
                    for warna in barang["warna"]
                    if warna["stok"] > 0
                ]

                if warna_tersedia:
                    pesan += (
                        "  Warna: "
                        + ", ".join(warna_tersedia)
                        + "\n"
                    )
                else:
                    pesan += "  Warna: Stok habis\n"

            pesan += "\n"

    pesan += (
        "🔎 Silakan ketik nama produk atau warna "
        "yang ingin kamu cari.\n\n"
        "Contoh:\n"
        "Setelan Dewasa Hitam\n"
        "Ponco Krem\n"
        "Setelan Anak Sage\n"
        "Ponco Celana Anak Lilac\n\n"
        "Ketik 'selesai' untuk mengakhiri pencarian."
    )

    pertanyaan = bot.send_message(
        call.message.chat.id,
        pesan
    )

    # Meneruskan kategori yang dipilih ke fungsi pencarian
    bot.register_next_step_handler(
        pertanyaan,
        cari_barang,
        kategori_dipilih
    )


# Fungsi pencarian produk
def cari_barang(message, kategori_dipilih):
    nama_barang = message.text.strip().lower()

    # Mengakhiri pencarian
    if nama_barang == "selesai":
        bot.reply_to(
            message,
            "Terima kasih sudah menggunakan layanan "
            "informasi produk Mantolku!\n\n"
            "Ketik /start untuk kembali ke menu utama."
        )
        return

    hasil = []

    for barang in daftar_barang:

        # Membatasi pencarian berdasarkan kategori
        if barang["kategori"].lower() != kategori_dipilih.lower():
            continue

        nama_produk = barang["nama"].strip().lower()

        # Produk Mantol dengan variasi warna
        if isinstance(barang.get("warna"), list):

            for warna in barang["warna"]:
                nama_warna = warna["nama"].strip().lower()

                # Memeriksa apakah warna ada dalam pencarian
                if nama_warna in nama_barang:

                    # Menghapus kata warna untuk mencari nama produk
                    kata_produk = nama_barang.replace(
                        nama_warna, ""
                    ).strip()

                    # Memeriksa kecocokan nama produk
                    if (
                        not kata_produk
                        or kata_produk in nama_produk
                    ):
                        hasil.append((barang, warna))

        # Produk Tas dengan stok keseluruhan
        else:
            if nama_barang in nama_produk:
                hasil.append((barang, None))

    # Menampilkan hasil pencarian
    if hasil:

        for barang, warna in hasil:
            harga = f"Rp{barang['harga']:,}".replace(",", ".")

            if warna is not None:
                stok = warna["stok"]
                nama_warna = warna["nama"]

                if stok > 0:
                    status = f"✅ Tersedia: {stok} unit"
                else:
                    status = "❌ Stok habis"

                pesan = (
                    "🔎 HASIL PENCARIAN PRODUK\n\n"
                    f"Nama: {barang['nama'].strip()}\n"
                    f"Warna: {nama_warna}\n"
                    f"ukuran: {barang.get('ukuran', 'N/A')}\n"
                    f"Harga: {harga}\n"
                    f"Stok: {status}"
                )

            else:
                stok = barang.get("stok", 0)

                if stok > 0:
                    status = f"✅ Tersedia: {stok} unit"
                else:
                    status = "❌ Stok habis"

                pesan = (
                    "🔎 HASIL PENCARIAN PRODUK\n\n"
                    f"Nama: {barang['nama'].strip()}\n"
                    f"Harga: {harga}\n"
                    f"Stok: {status}"
                )

            bot.send_message(
                message.chat.id,
                pesan
            )

    else:
        bot.send_message(
            message.chat.id,
            "❌ Maaf, produk atau warna yang kamu cari "
            "tidak ditemukan dalam kategori ini."
        )

    # Meminta pencarian berikutnya
    pertanyaan = bot.send_message(
        message.chat.id,
        "🔎 Mau mencari produk lainnya?\n\n"
        "Silakan ketik nama produk dan warna.\n"
        "Ketik 'selesai' untuk mengakhiri pencarian."
    )

    bot.register_next_step_handler(
        pertanyaan,
        cari_barang,
        kategori_dipilih
    )

# 3. LAYANAN KOMPLAIN (/komplain)
@bot.message_handler(commands=['komplain'])
def tanya_komplain(message):
    pertanyaan = bot.reply_to(
        message,
        "Silakan tuliskan keluhan atau masalah yang ingin disampaikan:"
    )

    bot.register_next_step_handler(pertanyaan, simpan_komplain)


#penyimpanan komplain pelanggan
def simpan_komplain(message):

    isi_komplain = message.text

    # Lokasi file penyimpanan komplain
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
        )

    bot.reply_to(
        message,
        "Terima kasih telah menyampaikan keluhan.\n\n"
        "Komplain kamu berhasil dicatat dan "
        "akan menjadi bahan evaluasi pelayanan kami."
    )

    print("Komplain pelanggan berhasil disimpan!")

    # Meminta pelanggan memberikan penilaian
    pertanyaan = bot.send_message(
        message.chat.id,
        "⭐ Untuk evaluasi lebih lanjut, tolong berikan "
        "penilaian terhadap pelayanan kami.\n\n"
        "Silakan pilih angka 1-5:\n\n"
        "1 = Sangat Buruk\n"
        "2 = Buruk\n"
        "3 = Cukup\n"
        "4 = Baik\n"
        "5 = Sangat Baik"
    )

    bot.register_next_step_handler(
        pertanyaan,
        simpan_penilaian
    )


lokasi_penilaian = os.path.join(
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
        json.dump(data, file, indent=4, ensure_ascii=False)

# 4. PENILAIAN LAYANAN (/penilaian)
@bot.message_handler(commands=['penilaian'])
def tanya_penilaian(message):
    pertanyaan = bot.reply_to(
        message,
        "Silakan berikan penilaian pelayanan kami (1-5):\n\n"
        "1 = Sangat Buruk\n"
        "2 = Buruk\n"
        "3 = Cukup\n"
        "4 = Baik\n"
        "5 = Sangat Baik"
    )

    bot.register_next_step_handler(pertanyaan, simpan_penilaian)


def simpan_penilaian(message):
    nilai = message.text.strip()

    if nilai in ["1", "2", "3", "4", "5"]:
        simpan_data_penilaian(nilai)
        bot.reply_to(
            message,
            "Terima kasih banyak atas penilaian kamu!\n\n"
            f"Penilaian kamu: {nilai}/5\n\n"
            "Masukan kamu sangat berarti bagi kami. "
            "Semoga kami bisa terus memberikan pelayanan terbaik!\n\n"
            "Apakah kamu ingin bertanya atau selesai?\n\n"
            "Ketik /faq untuk bertanya.\n"
            "Ketik /selesai untuk mengakhiri."
        )

        print("Penilaian pelanggan:", nilai)

    else:
        pesan = bot.reply_to(
            message,
            "Maaf, penilaian tidak valid.\n"
            "Silakan masukkan angka 1 sampai 5."
        )

        bot.register_next_step_handler(
            pesan,
            simpan_penilaian
        )

@bot.message_handler(commands=['selesai'])
def selesai_layanan(message):
    bot.reply_to(
        message,
        "Terima kasih telah menggunakan layanan "
        "Mantolku Bizzaro!\n\n"
        "Semoga hari kamu menyenangkan!\n\n"
        "Ketik /start untuk kembali ke menu utama."
    )

# 5. HUBUNGI ADMIN (/admin)
@bot.message_handler(commands=['admin'])
def hubungi_admin(message):
    bot.reply_to(
        message,
        "📞 LAYANAN PELANGGAN Mantolku Bizzar\n\n"
        "Jika membutuhkan bantuan lebih lanjut, "
        "silakan hubungi admin kami melalui:\n\n"
        "WhatsApp: +62 856-xxxx-xxxx\n"
        "Email: admin@mantolku.com\n"
        "Tele admin : @mantolku_Bizzar\n\n"
        "Terima kasih telah menghubungi kami."
    )


# Menjalankan Bot
print("Bot sedang berjalan...")
bot.infinity_polling()