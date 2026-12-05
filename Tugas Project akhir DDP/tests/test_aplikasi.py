"""Pengujian otomatis untuk modul perhitungan, autentikasi, SQLite, dan UI Streamlit.

Mencakup skenario normal, input tidak valid, dan edge case sesuai peran
Penguji dan Dokumentasi pada proposal proyek.
"""

from __future__ import annotations

import math
import tempfile
import unittest
from datetime import date
from pathlib import Path

from streamlit.testing.v1 import AppTest

from perhitungan import (
    PengeluaranBerulang,
    Transaksi,
    TransaksiPatungan,
    buat_data_contoh,
    cek_pengingat_bulanan,
    daftar_akun,
    format_rupiah,
    hapus_pengeluaran,
    hash_password,
    hitung_patungan,
    hitung_total_rekursif,
    inisialisasi_kategori,
    login_akun,
    muat_data,
    muat_data_pengguna,
    rekap_bulanan,
    rekap_harian,
    rekap_mingguan,
    simpan_data,
    simpan_data_pengguna,
    tambah_pengeluaran,
    validasi_nominal,
    validasi_password,
    validasi_tanggal,
    validasi_username,
    verifikasi_password,
)

APP_FILE = str(Path(__file__).resolve().parent.parent / "streamlit_app.py")


class TestValidasiDanClass(unittest.TestCase):
    """Menguji validasi input serta class Transaksi dan class turunannya."""

    def test_inisialisasi_kategori(self) -> None:
        kategori = inisialisasi_kategori()
        self.assertIn("Listrik", kategori)
        self.assertIn("Air", kategori)
        self.assertGreaterEqual(len(kategori), 5)

    def test_validasi_nominal_normal_dan_tidak_valid(self) -> None:
        self.assertTrue(validasi_nominal(50_000)[0])
        self.assertTrue(validasi_nominal("150.000")[0])
        self.assertTrue(validasi_nominal("Rp 25.000")[0])

        for nilai_salah in (0, -1000, None, "", "abc", True, False, math.nan, math.inf):
            with self.subTest(nilai=nilai_salah):
                self.assertFalse(validasi_nominal(nilai_salah)[0])

    def test_validasi_tanggal_normal_dan_tidak_valid(self) -> None:
        self.assertTrue(validasi_tanggal(date(2026, 12, 4))[0])
        self.assertTrue(validasi_tanggal("2026-12-04")[0])

        for tgl_salah in ("", None, "2026-02-30", "04-12-2026", "bukan-tanggal", 12345, True):
            with self.subTest(tanggal=tgl_salah):
                self.assertFalse(validasi_tanggal(tgl_salah)[0])

    def test_inheritance_pengeluaran_berulang_dan_patungan(self) -> None:
        berulang = PengeluaranBerulang(
            nama="WiFi Kos",
            tanggal=date(2026, 1, 31),
            nominal=300_000,
            kategori="Internet / WiFi",
            frekuensi="Bulanan",
        )
        self.assertIsInstance(berulang, Transaksi)
        # Edge case: 31 Januari + 1 bulan harus menjadi 28 Februari pada tahun non-kabisat
        self.assertEqual(berulang.tanggal_berikutnya(date(2026, 1, 31)), date(2026, 2, 28))
        self.assertEqual(berulang.estimasi_tahunan(), 3_600_000)

        patungan = TransaksiPatungan(
            nama="Patungan Listrik",
            tanggal=date(2026, 12, 4),
            nominal=100_000,
            jumlah_penghuni=3,
        )
        self.assertIsInstance(patungan, Transaksi)
        self.assertEqual(patungan.bagian_bulat(), (33_333, 1))


class TestAutentikasiDanDatabase(unittest.TestCase):
    """Menguji pendaftaran akun, login, password hash, dan isolasi SQLite per akun."""

    def test_validasi_username_dan_password(self) -> None:
        self.assertTrue(validasi_username("noval.reza_01")[0])
        self.assertFalse(validasi_username("ab")[0])
        self.assertFalse(validasi_username("pakai spasi")[0])

        self.assertTrue(validasi_password("rahasia123")[0])
        self.assertFalse(validasi_password("12345")[0])
        self.assertFalse(validasi_password("      ")[0])

        hashed = hash_password("sandiku99")
        self.assertTrue(verifikasi_password("sandiku99", hashed))
        self.assertFalse(verifikasi_password("salah", hashed))

    def test_daftar_login_dan_isolasi_data_sqlite(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = Path(tmpdir) / "kos.db"

            # Gagal karena konfirmasi tidak cocok
            ok_beda, _, _ = daftar_akun("noval", "Noval Reza", "rahasia1", "beda123", db_path)
            self.assertFalse(ok_beda)

            # Daftar dua akun berbeda
            ok_a, _, user_a = daftar_akun("Noval", "Noval Reza", "sandi123", "sandi123", db_path)
            ok_b, _, user_b = daftar_akun("alfina", "Alfina Reza", "sandi456", "sandi456", db_path)
            self.assertTrue(ok_a)
            self.assertTrue(ok_b)
            assert user_a is not None and user_b is not None

            # Duplikat username (case-insensitive) ditolak
            ok_dup, _, _ = daftar_akun("NOVAL", "Duplikat", "sandi123", "sandi123", db_path)
            self.assertFalse(ok_dup)

            # Login gagal & sukses
            self.assertFalse(login_akun("noval", "salah", db_path)[0])
            self.assertFalse(login_akun("tidakada", "sandi123", db_path)[0])
            ok_login, _, logged_a = login_akun("noval", "sandi123", db_path)
            self.assertTrue(ok_login)
            assert logged_a is not None
            self.assertEqual(logged_a["id"], user_a["id"])

            # Simpan data berbeda untuk akun A dan akun B
            tx_a = [
                PengeluaranBerulang("Listrik Kamar A", date(2026, 12, 4), 200_000, "Listrik")
            ]
            tx_b = [
                Transaksi("Air Minum B", date(2026, 12, 4), 25_000, "Galon & Gas"),
                Transaksi("WiFi B", date(2026, 12, 3), 300_000, "Internet / WiFi"),
            ]
            simpan_data_pengguna(user_a["id"], tx_a, {"jumlah_penghuni": 2}, db_path)
            simpan_data_pengguna(user_b["id"], tx_b, {"jumlah_penghuni": 5}, db_path)

            muat_a = muat_data_pengguna(user_a["id"], db_path)
            muat_b = muat_data_pengguna(user_b["id"], db_path)

            self.assertEqual(len(muat_a["transaksi"]), 1)
            self.assertEqual(muat_a["transaksi"][0].nama, "Listrik Kamar A")
            self.assertIsInstance(muat_a["transaksi"][0], PengeluaranBerulang)
            self.assertEqual(muat_a["pengaturan"]["jumlah_penghuni"], 2)

            self.assertEqual(len(muat_b["transaksi"]), 2)
            self.assertEqual(muat_b["pengaturan"]["jumlah_penghuni"], 5)


class TestOperasiDanRekapPengeluaran(unittest.TestCase):
    """Menguji tambah, hapus, rekap harian/mingguan/bulanan, rekursif, dan pengingat."""

    def setUp(self) -> None:
        self.daftar: list[Transaksi] = []

    def test_tambah_dan_hapus_pengeluaran(self) -> None:
        ok, _, t1 = tambah_pengeluaran(
            self.daftar, "Token Listrik", date(2026, 12, 4), 200_000, "Listrik"
        )
        self.assertTrue(ok)
        self.assertIsNotNone(t1)
        self.assertEqual(len(self.daftar), 1)

        # Input invalid tidak boleh masuk ke daftar
        gagal_nama, _, _ = tambah_pengeluaran(self.daftar, "   ", date(2026, 12, 4), 10_000)
        gagal_nominal, _, _ = tambah_pengeluaran(self.daftar, "Galon", date(2026, 12, 4), 0)
        self.assertFalse(gagal_nama)
        self.assertFalse(gagal_nominal)
        self.assertEqual(len(self.daftar), 1)

        # Edge case hapus indeks negatif atau tidak ada
        self.assertFalse(hapus_pengeluaran(self.daftar, -1)[0])
        self.assertFalse(hapus_pengeluaran(self.daftar, 99)[0])
        self.assertFalse(hapus_pengeluaran(self.daftar, "tidak-ada")[0])

        assert t1 is not None
        self.assertTrue(hapus_pengeluaran(self.daftar, t1.id_transaksi)[0])
        self.assertEqual(len(self.daftar), 0)
        self.assertFalse(hapus_pengeluaran(self.daftar, 0)[0])

    def test_rekap_harian_mingguan_bulanan(self) -> None:
        tambah_pengeluaran(self.daftar, "Galon", date(2026, 12, 4), 20_000, "Galon & Gas")
        tambah_pengeluaran(self.daftar, "Listrik", date(2026, 12, 1), 250_000, "Listrik")
        tambah_pengeluaran(self.daftar, "Air", date(2026, 11, 25), 100_000, "Air")

        total_harian, rincian_harian = rekap_harian(self.daftar, date(2026, 12, 4))
        self.assertEqual(total_harian, 20_000)
        self.assertEqual(len(rincian_harian), 1)

        # 2026-12-04 adalah Jumat; minggu Senin-Minggu adalah 30 Nov - 6 Des 2026
        total_mingguan, rincian_mingguan = rekap_mingguan(self.daftar, date(2026, 12, 4))
        self.assertEqual(total_mingguan, 270_000)
        self.assertEqual(len(rincian_mingguan), 2)

        total_des, rincian_des = rekap_bulanan(self.daftar, bulan=12, tahun=2026)
        self.assertEqual(total_des, 270_000)
        self.assertEqual(len(rincian_des), 2)

        total_nov, _ = rekap_bulanan(self.daftar, bulan=11, tahun=2026)
        self.assertEqual(total_nov, 100_000)

    def test_hitung_total_rekursif_dan_patungan(self) -> None:
        self.assertEqual(hitung_total_rekursif([]), 0)

        tambah_pengeluaran(self.daftar, "Listrik", date(2026, 12, 1), 200_000)
        tambah_pengeluaran(self.daftar, "Air", date(2026, 12, 2), 100_000)
        tambah_pengeluaran(self.daftar, "WiFi", date(2026, 12, 3), 300_000)

        self.assertEqual(hitung_total_rekursif(self.daftar), 600_000)
        hasil = hitung_patungan(self.daftar, jumlah_penghuni=4)
        self.assertEqual(hasil["total"], 600_000)
        self.assertEqual(hasil["bagian_bulat"], 150_000)
        self.assertEqual(hasil["sisa_pembulatan"], 0)

        # Edge case patungan daftar kosong dan penghuni tidak valid
        hasil_kosong = hitung_patungan([], jumlah_penghuni=3)
        self.assertEqual(hasil_kosong["total"], 0)
        self.assertEqual(hasil_kosong["bagian_bulat"], 0)
        with self.assertRaises(ValueError):
            hitung_patungan(self.daftar, jumlah_penghuni=0)

    def test_pengingat_bulanan_januari_dan_batas_anggaran(self) -> None:
        # Pengeluaran Desember 2026 saat dicek di Januari 2027 (lintas tahun)
        tambah_pengeluaran(self.daftar, "Listrik Des", date(2026, 12, 10), 400_000)
        tambah_pengeluaran(self.daftar, "WiFi Jan", date(2027, 1, 2), 900_000)

        status = cek_pengingat_bulanan(
            self.daftar,
            tanggal_sekarang=date(2027, 1, 5),
            tanggal_pengingat=1,
            bulan_terakhir_dicek=None,
            batas_pengeluaran=1_000_000,
        )
        self.assertTrue(status["tampilkan_pengingat"])
        self.assertEqual(status["label_bulan_lalu"], "Desember 2026")
        self.assertEqual(status["total_bulan_lalu"], 400_000)
        self.assertTrue(status["mendekati_batas"])
        self.assertFalse(status["melebihi_batas"])

        # Jika bulan ini sudah dicek, pengingat tidak muncul lagi
        status_sudah = cek_pengingat_bulanan(
            self.daftar,
            tanggal_sekarang=date(2027, 1, 5),
            tanggal_pengingat=1,
            bulan_terakhir_dicek="2027-01",
            batas_pengeluaran=800_000,
        )
        self.assertFalse(status_sudah["tampilkan_pengingat"])
        self.assertTrue(status_sudah["melebihi_batas"])

    def test_simpan_dan_muat_json(self) -> None:
        contoh = buat_data_contoh(date(2026, 12, 4))
        with tempfile.TemporaryDirectory() as tmpdir:
            path_json = Path(tmpdir) / "data.json"
            simpan_data(contoh, {"tanggal_pengingat": 5, "jumlah_penghuni": 3}, path_json)
            hasil = muat_data(path_json)
            self.assertEqual(len(hasil["transaksi"]), len(contoh))
            self.assertIsInstance(hasil["transaksi"][0], PengeluaranBerulang)
            self.assertEqual(hasil["pengaturan"]["tanggal_pengingat"], 5)

    def test_format_rupiah(self) -> None:
        self.assertEqual(format_rupiah(150000), "Rp 150.000")
        self.assertEqual(format_rupiah(0), "Rp 0")
        self.assertEqual(format_rupiah(-5000), "-Rp 5.000")


class TestAplikasiStreamlit(unittest.TestCase):
    """Menguji alur login, isolasi multi-akun, dan UI utama menggunakan AppTest."""

    def _siapkan_apptest(self, tmpdir: str) -> AppTest:
        at = AppTest.from_file(APP_FILE, default_timeout=10)
        at.session_state["db_path"] = str(Path(tmpdir) / "test_kos.db")
        return at

    def _daftar_via_ui(
        self,
        at: AppTest,
        nama: str,
        username: str,
        password: str,
    ) -> None:
        at.text_input(key="reg_nama").set_value(nama)
        at.text_input(key="reg_username").set_value(username)
        at.text_input(key="reg_password").set_value(password)
        at.text_input(key="reg_konfirmasi").set_value(password)
        at.button(key="btn_submit_daftar").click().run()

    def test_login_register_dan_isolasi_catatan_antar_akun(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            at = self._siapkan_apptest(tmpdir)
            at.run()
            self.assertFalse(at.exception)
            self.assertIsNone(at.session_state["pengguna_aktif"])

            # Login gagal sebelum ada akun
            at.text_input(key="login_username").set_value("noval")
            at.text_input(key="login_password").set_value("salah123")
            at.button(key="btn_submit_login").click().run()
            self.assertFalse(at.exception)
            self.assertTrue(len(at.error) >= 1)
            self.assertIsNone(at.session_state["pengguna_aktif"])

            # Daftar akun pertama (Noval) -> otomatis masuk
            self._daftar_via_ui(at, "Noval Reza", "noval", "rahasia1")
            self.assertFalse(at.exception)
            self.assertIsNotNone(at.session_state["pengguna_aktif"])
            self.assertEqual(at.session_state["pengguna_aktif"]["username"], "noval")

            # Noval mencatat 1 pengeluaran pribadi
            at.text_input(key="input_nama").set_value("Token Listrik Noval")
            at.number_input(key="input_nominal").set_value(175_000)
            at.form_submit_button[0].click().run()
            self.assertFalse(at.exception)
            self.assertEqual(len(at.session_state["daftar_pengeluaran"]), 1)

            # Noval logout
            at.button(key="btn_logout").click().run()
            self.assertFalse(at.exception)
            self.assertIsNone(at.session_state["pengguna_aktif"])

            # Daftar akun kedua (Fahri) -> catatan harus kosong, terpisah dari Noval
            self._daftar_via_ui(at, "Fahri Aprizal", "fahri", "rahasia2")
            self.assertFalse(at.exception)
            self.assertEqual(at.session_state["pengguna_aktif"]["username"], "fahri")
            self.assertEqual(len(at.session_state["daftar_pengeluaran"]), 0)

            # Fahri memuat contoh data kos (8 transaksi) lalu logout
            at.button(key="btn_muat_contoh").click().run()
            self.assertFalse(at.exception)
            self.assertGreater(len(at.session_state["daftar_pengeluaran"]), 4)
            at.button(key="btn_logout").click().run()
            self.assertFalse(at.exception)

            # Noval login kembali -> hanya melihat 1 transaksi miliknya sendiri
            at.text_input(key="login_username").set_value("noval")
            at.text_input(key="login_password").set_value("rahasia1")
            at.button(key="btn_submit_login").click().run()
            self.assertFalse(at.exception)
            self.assertEqual(at.session_state["pengguna_aktif"]["username"], "noval")
            self.assertEqual(len(at.session_state["daftar_pengeluaran"]), 1)
            self.assertEqual(
                at.session_state["daftar_pengeluaran"][0].nama,
                "Token Listrik Noval",
            )

    def test_fitur_lengkap_setelah_login(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            at = self._siapkan_apptest(tmpdir)
            at.run()
            self._daftar_via_ui(at, "Rasya Nur", "rasya", "sandi123")
            self.assertFalse(at.exception)

            # Uji input tidak valid (nama kosong) memunculkan error
            at.form_submit_button[0].click().run()
            self.assertFalse(at.exception)
            self.assertTrue(len(at.error) >= 1)

            # Uji tambah dan hapus pengeluaran
            at.text_input(key="input_nama").set_value("Token Listrik Tes")
            at.number_input(key="input_nominal").set_value(200_000)
            at.checkbox(key="input_berulang").check()
            at.form_submit_button[0].click().run()
            self.assertFalse(at.exception)
            self.assertEqual(len(at.session_state["daftar_pengeluaran"]), 1)
            self.assertTrue(len(at.success) >= 1)

            at.button(key="btn_hapus_pengeluaran").click().run()
            self.assertFalse(at.exception)
            self.assertEqual(len(at.session_state["daftar_pengeluaran"]), 0)

            # Muat contoh data -> cek pengingat, rekap, dan patungan
            at.button(key="btn_muat_contoh").click().run()
            self.assertFalse(at.exception)
            self.assertTrue(len(at.warning) >= 1)

            at.button(key="btn_tandai_dicek").click().run()
            self.assertFalse(at.exception)
            self.assertEqual(len(at.warning), 0)

            at.segmented_control(key="rekap_periode").set_value("Mingguan").run()
            self.assertFalse(at.exception)
            at.segmented_control(key="rekap_periode").set_value("Harian").run()
            self.assertFalse(at.exception)

            at.number_input(key="patungan_jumlah_penghuni").set_value(5).run()
            self.assertFalse(at.exception)
            self.assertEqual(at.session_state["pengaturan"]["jumlah_penghuni"], 5)


if __name__ == "__main__":
    unittest.main()
