# Anak Kos Hemat

Aplikasi web berbasis Python dan Streamlit untuk mencatat iuran listrik, air, internet, dan patungan kebutuhan bersama penghuni kos secara rapi, transparan, dan mudah dihitung.

Proyek ini disusun untuk memenuhi **Proyek Akhir Mata Kuliah Dasar-Dasar Pemrograman (DDP)** Program Studi Teknik Informatika, STT Terpadu Nurul Fikri.

## Identitas Kelompok

- **Kelompok:** Kelompok 11 - eleven (Kelas TI02)
- **Dosen Pengampu:** Pudy Prima, S.T., M.Kom.
- **Anggota:**
  1. **Muhammad Noval Reza Ramadhan** (`0110226163`) — Analis dan Perancang (`class Transaksi`, `validasi_nominal()`, `validasi_tanggal()`, `inisialisasi_kategori()`)
  2. **Muh Alfina Reza** (`0110226170`) — Pengembang (`tambah_pengeluaran()`, `hapus_pengeluaran()`, `rekap_harian()`, `rekap_mingguan()`, `rekap_bulanan()`, `cek_pengingat_bulanan()`)
  3. **Rasya Nur Ramadhan** (`0110226097`) — Pengembang Antarmuka dan Deploy (`tampilkan_form_input()`, `tampilkan_tabel_pengeluaran()`, `tampilkan_rekap()`, `tampilkan_pengingat()`, `tampilkan_patungan()`, `main()`)
  4. **Fahri Aprizal** (`0110226113`) — Penguji dan Dokumentasi (`class PengeluaranBerulang`, `hitung_total_rekursif()`, pengujian skenario normal/tidak valid/edge case, dan dokumentasi `README.md`)

## Daftar Fitur Utama

1. **Akun Pengguna & Login (Multi-Akun Terpisah)**
   - Setiap pengguna dapat mendaftar akun baru (`Daftar akun`) dan masuk (`Masuk`) menggunakan username serta kata sandi (disimpan aman dengan hash PBKDF2-HMAC-SHA256 + *salt* acak di database SQLite `data/anak_kos_hemat.db`).
   - Setiap akun memiliki daftar transaksi, pengaturan pengingat, dan batas anggaran yang terisolasi satu sama lain.
2. **Catat Pengeluaran**
   - Input nama pengeluaran, kategori, tanggal, nominal, serta opsi pengeluaran berulang (`Bulanan` / `Mingguan`).
   - Validasi input (nama tidak kosong, nominal > 0, format tanggal valid) sebelum disimpan sebagai objek `Transaksi` atau `PengeluaranBerulang`.
3. **Daftar Pengeluaran**
   - Menampilkan tabel pengeluaran dengan kolom **Nama**, **Tanggal**, **Nominal**, **Kategori**, dan **Jenis**.
   - Dilengkapi pencarian nama, filter kategori, ekspor CSV, dan fitur hapus data yang salah input.
4. **Rekap Harian, Mingguan, dan Bulanan**
   - Filter dan perhitungan otomatis per hari, per minggu kalender (Senin–Minggu), dan per bulan dengan modul `datetime`.
   - Menampilkan grafik distribusi kategori dan ringkasan jadwal pengeluaran berulang berikutnya.
5. **Pengingat Bulanan & Batas Anggaran**
   - Saat aplikasi dibuka pada atau setelah tanggal pengingat dan bulan berjalan belum ditandai dicek, notifikasi muncul otomatis bersama total pengeluaran bulan lalu.
   - Mendukung pengaturan batas pengeluaran bulanan dengan peringatan saat mendekati (>= 80%) atau melebihi (> 100%) batas.
6. **Hitung Patungan Penghuni**
   - Menghitung total tagihan dengan fungsi rekursif (`hitung_total_rekursif()`) dan membagi rata menggunakan class turunan (`TransaksiPatungan(Transaksi)`).
   - Menyediakan salinan ringkasan siap kirim untuk grup WhatsApp kos.

## Struktur Berkas

Kode dipisahkan menjadi dua bagian utama: antarmuka tampilan (`streamlit_app.py`) dan logika perhitungan (`perhitungan.py`).

```text
.
├── .streamlit/
│   └── config.toml          # Konfigurasi tema terang & gelap
├── tests/
│   └── test_aplikasi.py     # Pengujian unit & AppTest (normal, invalid, edge case)
├── perhitungan.py           # Class, validasi, autentikasi, SQLite, rekap datetime, rekursif & patungan
├── streamlit_app.py         # Antarmuka web Streamlit
├── requirements.txt         # Dependensi Python untuk lokal & Streamlit Cloud
├── .gitignore
└── README.md
```

## Cara Instalasi

Pastikan **Python 3.10+** sudah terpasang di komputer Anda.

1. Masuk ke direktori proyek:
   ```bash
   cd "Tugas Project akhir DDP"
   ```
2. (Disarankan) Buat dan aktifkan virtual environment:
   ```bash
   python -m venv .venv
   # Windows PowerShell:
   .venv\Scripts\Activate.ps1
   # macOS/Linux:
   source .venv/bin/activate
   ```
3. Pasang dependensi:
   ```bash
   pip install -r requirements.txt
   ```

## Cara Menjalankan Aplikasi

Jalankan perintah berikut dari root direktori proyek:

```bash
streamlit run streamlit_app.py
```

Aplikasi akan terbuka di browser pada alamat `http://localhost:8501`. Untuk mencoba seluruh fitur secara instan, klik tombol **Muat contoh data kos** di sidebar.

## Cara Menjalankan Pengujian

Jalankan suite pengujian otomatis (unit test logika & pengujian antarmuka Streamlit headless):

```bash
python -m unittest discover -s tests -v
```

## Deploy ke GitHub & Streamlit Community Cloud

1. Buat repositori publik GitHub bernama `anak-kos-hemat`.
2. Push seluruh isi folder proyek ke repositori tersebut:
   ```bash
   git init
   git add .
   git commit -m "Implementasi awal Anak Kos Hemat"
   git branch -M main
   git remote add origin https://github.com/<username>/anak-kos-hemat.git
   git push -u origin main
   ```
3. Buka [share.streamlit.io](https://share.streamlit.io), pilih repositori `anak-kos-hemat`, set **Main file path** ke `streamlit_app.py`, lalu klik **Deploy**.
