"""Modul perhitungan dan logika bisnis untuk aplikasi Anak Kos Hemat.

Memisahkan logika data, validasi, rekapitulasi berbasis datetime, pengingat
bulanan, pengeluaran berulang (inheritance), dan perhitungan patungan rekursif
dari lapisan antarmuka Streamlit.
"""

from __future__ import annotations

import calendar
import contextlib
import hashlib
import hmac
import json
import math
import os
import re
import sqlite3
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import uuid4

DEFAULT_DATA_PATH = Path(__file__).resolve().parent / "data" / "pengeluaran.json"
DEFAULT_DB_PATH = Path(__file__).resolve().parent / "data" / "anak_kos_hemat.db"
PBKDF2_ITERATIONS = 200_000

NAMA_BULAN_ID: dict[int, str] = {
    1: "Januari",
    2: "Februari",
    3: "Maret",
    4: "April",
    5: "Mei",
    6: "Juni",
    7: "Juli",
    8: "Agustus",
    9: "September",
    10: "Oktober",
    11: "November",
    12: "Desember",
}

FREKUENSI_BERULANG: tuple[str, ...] = ("Bulanan", "Mingguan")


def inisialisasi_kategori() -> list[str]:
    """Mengembalikan daftar kategori standar pengeluaran anak kos."""
    return [
        "Listrik",
        "Air",
        "Internet / WiFi",
        "Galon & Gas",
        "Kebersihan",
        "Belanja Bersama",
        "Lainnya",
    ]


def format_rupiah(nominal: int | float) -> str:
    """Memformat angka menjadi string mata uang Rupiah (contoh: Rp 150.000)."""
    nilai = round(float(nominal))
    tanda = "-" if nilai < 0 else ""
    angka_str = f"{abs(nilai):,}".replace(",", ".")
    return f"{tanda}Rp {angka_str}"


def format_bulan_tahun(bulan: int, tahun: int) -> str:
    """Mengembalikan nama bulan dan tahun dalam bahasa Indonesia."""
    nama_bulan = NAMA_BULAN_ID.get(bulan, str(bulan))
    return f"{nama_bulan} {tahun}"


def _konversi_tanggal(tanggal: Any) -> date | None:
    """Mengonversi input tanggal menjadi objek datetime.date jika valid."""
    if isinstance(tanggal, bool):
        return None
    if isinstance(tanggal, datetime):
        return tanggal.date()
    if isinstance(tanggal, date):
        return tanggal
    if isinstance(tanggal, str):
        teks = tanggal.strip()
        if not teks:
            return None
        try:
            return date.fromisoformat(teks)
        except ValueError:
            return None
    return None


def _konversi_nominal(nominal: Any) -> int | float | None:
    """Mengonversi input nominal menjadi int/float yang valid atau None."""
    if isinstance(nominal, bool) or nominal is None:
        return None
    if isinstance(nominal, str):
        teks = nominal.strip()
        if teks.lower().startswith("rp"):
            teks = teks[2:].strip()
        if not teks:
            return None
        if re.fullmatch(r"-?\d{1,3}(\.\d{3})+", teks):
            teks = teks.replace(".", "")
        try:
            angka: float = float(teks)
        except ValueError:
            return None
    elif isinstance(nominal, (int, float)):
        angka = float(nominal)
    else:
        return None

    if math.isnan(angka) or math.isinf(angka):
        return None
    return int(angka) if angka.is_integer() else angka


def validasi_nominal(nominal: Any) -> tuple[bool, str]:
    """Memvalidasi nominal pengeluaran agar bernilai angka lebih dari 0."""
    angka = _konversi_nominal(nominal)
    if angka is None:
        return False, "Nominal pengeluaran harus berupa angka yang valid."
    if angka <= 0:
        return False, "Nominal pengeluaran harus lebih dari 0."
    return True, "Nominal valid."


def validasi_tanggal(tanggal: Any) -> tuple[bool, str]:
    """Memvalidasi tanggal pengeluaran (objek date atau string YYYY-MM-DD)."""
    if _konversi_tanggal(tanggal) is None:
        return False, "Tanggal tidak valid. Gunakan tanggal kalender (YYYY-MM-DD)."
    return True, "Tanggal valid."


class Transaksi:
    """Class dasar untuk merepresentasikan satu transaksi pengeluaran kos."""

    def __init__(
        self,
        nama: str,
        tanggal: date | datetime | str,
        nominal: int | float,
        kategori: str = "Lainnya",
        id_transaksi: str | None = None,
    ) -> None:
        if not isinstance(nama, str) or not nama.strip():
            raise ValueError("Nama pengeluaran tidak boleh kosong.")

        tanggal_valid, pesan_tanggal = validasi_tanggal(tanggal)
        if not tanggal_valid:
            raise ValueError(pesan_tanggal)

        nominal_valid, pesan_nominal = validasi_nominal(nominal)
        if not nominal_valid:
            raise ValueError(pesan_nominal)

        tanggal_obj = _konversi_tanggal(tanggal)
        nominal_nilai = _konversi_nominal(nominal)
        if tanggal_obj is None or nominal_nilai is None:
            raise ValueError("Data transaksi tidak valid.")

        self.id_transaksi: str = id_transaksi or uuid4().hex[:8]
        self.nama: str = nama.strip()
        self.tanggal: date = tanggal_obj
        self.nominal: int | float = nominal_nilai
        self.kategori: str = (
            kategori.strip() if isinstance(kategori, str) and kategori.strip() else "Lainnya"
        )

    def jenis(self) -> str:
        """Mengembalikan label jenis pengeluaran."""
        return "Sekali bayar"

    def to_dict(self) -> dict[str, Any]:
        """Mengubah objek transaksi menjadi dictionary serializable."""
        return {
            "tipe": "Transaksi",
            "id_transaksi": self.id_transaksi,
            "nama": self.nama,
            "tanggal": self.tanggal.isoformat(),
            "nominal": self.nominal,
            "kategori": self.kategori,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Transaksi:
        """Membentuk kembali objek Transaksi atau subclass-nya dari dictionary."""
        tipe = data.get("tipe", "Transaksi")
        if tipe == "PengeluaranBerulang":
            return PengeluaranBerulang(
                nama=data["nama"],
                tanggal=data["tanggal"],
                nominal=data["nominal"],
                kategori=data.get("kategori", "Lainnya"),
                frekuensi=data.get("frekuensi", "Bulanan"),
                aktif=bool(data.get("aktif", True)),
                id_transaksi=data.get("id_transaksi"),
            )
        return cls(
            nama=data["nama"],
            tanggal=data["tanggal"],
            nominal=data["nominal"],
            kategori=data.get("kategori", "Lainnya"),
            id_transaksi=data.get("id_transaksi"),
        )

    def __repr__(self) -> str:
        return (
            f"{self.__class__.__name__}(nama={self.nama!r}, "
            f"tanggal={self.tanggal.isoformat()!r}, nominal={self.nominal!r}, "
            f"kategori={self.kategori!r})"
        )


class PengeluaranBerulang(Transaksi):
    """Class turunan Transaksi untuk pengeluaran rutin kos (bulanan/mingguan)."""

    def __init__(
        self,
        nama: str,
        tanggal: date | datetime | str,
        nominal: int | float,
        kategori: str = "Listrik",
        frekuensi: str = "Bulanan",
        aktif: bool = True,
        id_transaksi: str | None = None,
    ) -> None:
        super().__init__(
            nama=nama,
            tanggal=tanggal,
            nominal=nominal,
            kategori=kategori,
            id_transaksi=id_transaksi,
        )
        if frekuensi not in FREKUENSI_BERULANG:
            raise ValueError(
                f"Frekuensi tidak valid. Pilih salah satu dari: {', '.join(FREKUENSI_BERULANG)}."
            )
        self.frekuensi: str = frekuensi
        self.aktif: bool = bool(aktif)

    def jenis(self) -> str:
        """Mengembalikan label jenis pengeluaran berulang."""
        status = "aktif" if self.aktif else "nonaktif"
        return f"Berulang ({self.frekuensi}, {status})"

    def tanggal_berikutnya(self, dari_tanggal: date | None = None) -> date:
        """Menghitung jadwal tagihan berikutnya setelah tanggal acuan."""
        acuan = _konversi_tanggal(dari_tanggal) if dari_tanggal is not None else self.tanggal
        if acuan is None:
            acuan = self.tanggal

        berikutnya = self.tanggal
        while berikutnya <= acuan:
            if self.frekuensi == "Mingguan":
                berikutnya = berikutnya + timedelta(days=7)
            else:
                bulan_baru = berikutnya.month + 1
                tahun_baru = berikutnya.year
                if bulan_baru > 12:
                    bulan_baru = 1
                    tahun_baru += 1
                hari_maks = calendar.monthrange(tahun_baru, bulan_baru)[1]
                berikutnya = date(tahun_baru, bulan_baru, min(self.tanggal.day, hari_maks))
        return berikutnya

    def estimasi_tahunan(self) -> int | float:
        """Menghitung proyeksi total biaya pengeluaran berulang dalam satu tahun."""
        pengali = 12 if self.frekuensi == "Bulanan" else 52
        return self.nominal * pengali

    def to_dict(self) -> dict[str, Any]:
        """Menyertakan atribut frekuensi dan status aktif ke dictionary."""
        data = super().to_dict()
        data["tipe"] = "PengeluaranBerulang"
        data["frekuensi"] = self.frekuensi
        data["aktif"] = self.aktif
        return data


class TransaksiPatungan(Transaksi):
    """Class turunan Transaksi untuk membagi rata pengeluaran antar penghuni kos."""

    def __init__(
        self,
        nama: str,
        tanggal: date | datetime | str,
        nominal: int | float,
        jumlah_penghuni: int,
        kategori: str = "Patungan Kos",
        daftar_item: list[Transaksi | dict[str, Any]] | None = None,
    ) -> None:
        if isinstance(jumlah_penghuni, bool) or not isinstance(jumlah_penghuni, int):
            raise ValueError("Jumlah penghuni harus berupa bilangan bulat.")
        if jumlah_penghuni <= 0:
            raise ValueError("Jumlah penghuni harus lebih dari 0.")

        total_nilai = (
            hitung_total_rekursif(daftar_item) if daftar_item is not None else nominal
        )
        super().__init__(
            nama=nama,
            tanggal=tanggal,
            nominal=total_nilai,
            kategori=kategori,
        )
        self.jumlah_penghuni: int = jumlah_penghuni
        self.daftar_item: list[Transaksi | dict[str, Any]] = list(daftar_item or [])

    def bagian_per_penghuni(self) -> float:
        """Menghitung pembagian rata exact per penghuni."""
        return float(self.nominal) / self.jumlah_penghuni

    def bagian_bulat(self) -> tuple[int, int]:
        """Mengembalikan (bagian_rupiah_bulat, sisa_pembulatan) per penghuni."""
        total_bulat = round(float(self.nominal))
        return divmod(total_bulat, self.jumlah_penghuni)

    def ringkasan(self) -> dict[str, Any]:
        """Menghasilkan ringkasan lengkap pembagian patungan kos."""
        bagian_bulat, sisa = self.bagian_bulat()
        return {
            "nama": self.nama,
            "tanggal": self.tanggal,
            "total": self.nominal,
            "jumlah_penghuni": self.jumlah_penghuni,
            "bagian_rata": self.bagian_per_penghuni(),
            "bagian_bulat": bagian_bulat,
            "sisa_pembulatan": sisa,
            "jumlah_item": len(self.daftar_item),
        }


def _ambil_nominal_item(item: Transaksi | dict[str, Any]) -> int | float:
    """Mengambil nilai nominal dari objek Transaksi atau dictionary."""
    if isinstance(item, Transaksi):
        return item.nominal
    if isinstance(item, dict) and "nominal" in item:
        nilai = _konversi_nominal(item["nominal"])
        return nilai if nilai is not None else 0
    raise TypeError("Item pengeluaran harus berupa objek Transaksi atau dict dengan key 'nominal'.")


def _ambil_tanggal_item(item: Transaksi | dict[str, Any]) -> date:
    """Mengambil tanggal bertipe date dari objek Transaksi atau dictionary."""
    if isinstance(item, Transaksi):
        return item.tanggal
    if isinstance(item, dict) and "tanggal" in item:
        tgl = _konversi_tanggal(item["tanggal"])
        if tgl is not None:
            return tgl
    raise TypeError("Item pengeluaran tidak memiliki tanggal yang valid.")


def hitung_total_rekursif(
    daftar_pengeluaran: list[Transaksi | dict[str, Any]],
    indeks: int = 0,
) -> int | float:
    """Menghitung total nominal daftar pengeluaran secara rekursif.

    Base case: ketika daftar kosong atau indeks mencapai panjang daftar, kembalikan 0.
    Recursive case: tambahkan nominal elemen ke-`indeks` dengan hasil indeks berikutnya.
    """
    if indeks < 0:
        raise ValueError("Indeks rekursif tidak boleh bernilai negatif.")
    if not daftar_pengeluaran or indeks >= len(daftar_pengeluaran):
        return 0
    return _ambil_nominal_item(daftar_pengeluaran[indeks]) + hitung_total_rekursif(
        daftar_pengeluaran, indeks + 1
    )


def hitung_patungan(
    daftar_pengeluaran: list[Transaksi | dict[str, Any]],
    jumlah_penghuni: int,
    nama_patungan: str = "Patungan Kos",
    tanggal_patungan: date | None = None,
) -> dict[str, Any]:
    """Menghitung bagian iuran tiap penghuni menggunakan class turunan dan fungsi rekursif."""
    if isinstance(jumlah_penghuni, bool) or not isinstance(jumlah_penghuni, int):
        raise ValueError("Jumlah penghuni harus berupa bilangan bulat.")
    if jumlah_penghuni <= 0:
        raise ValueError("Jumlah penghuni harus minimal 1 orang.")

    tanggal_acuan = _konversi_tanggal(tanggal_patungan) or date.today()
    total = hitung_total_rekursif(daftar_pengeluaran)
    if total <= 0:
        return {
            "nama": nama_patungan,
            "tanggal": tanggal_acuan,
            "total": 0,
            "jumlah_penghuni": jumlah_penghuni,
            "bagian_rata": 0.0,
            "bagian_bulat": 0,
            "sisa_pembulatan": 0,
            "jumlah_item": len(daftar_pengeluaran),
        }

    patungan = TransaksiPatungan(
        nama=nama_patungan,
        tanggal=tanggal_acuan,
        nominal=total,
        jumlah_penghuni=jumlah_penghuni,
        daftar_item=daftar_pengeluaran,
    )
    return patungan.ringkasan()


def tambah_pengeluaran(
    daftar_pengeluaran: list[Transaksi],
    nama: str,
    tanggal: date | datetime | str,
    nominal: int | float,
    kategori: str = "Lainnya",
    berulang: bool = False,
    frekuensi: str = "Bulanan",
) -> tuple[bool, str, Transaksi | None]:
    """Memvalidasi input dan menambahkan objek Transaksi atau PengeluaranBerulang."""
    if not isinstance(nama, str) or not nama.strip():
        return False, "Nama pengeluaran tidak boleh kosong.", None

    tanggal_ok, pesan_tanggal = validasi_tanggal(tanggal)
    if not tanggal_ok:
        return False, pesan_tanggal, None

    nominal_ok, pesan_nominal = validasi_nominal(nominal)
    if not nominal_ok:
        return False, pesan_nominal, None

    try:
        if berulang:
            transaksi: Transaksi = PengeluaranBerulang(
                nama=nama,
                tanggal=tanggal,
                nominal=nominal,
                kategori=kategori,
                frekuensi=frekuensi,
            )
        else:
            transaksi = Transaksi(
                nama=nama,
                tanggal=tanggal,
                nominal=nominal,
                kategori=kategori,
            )
    except ValueError as err:
        return False, str(err), None

    daftar_pengeluaran.append(transaksi)
    return (
        True,
        f"Pengeluaran '{transaksi.nama}' ({format_rupiah(transaksi.nominal)}) berhasil dicatat.",
        transaksi,
    )


def hapus_pengeluaran(
    daftar_pengeluaran: list[Transaksi],
    target: int | str,
) -> tuple[bool, str]:
    """Menghapus transaksi berdasarkan indeks list (0-based) atau id_transaksi."""
    if not daftar_pengeluaran:
        return False, "Daftar pengeluaran masih kosong."

    if isinstance(target, bool):
        return False, "Target penghapusan tidak valid."

    if isinstance(target, int):
        if 0 <= target < len(daftar_pengeluaran):
            terhapus = daftar_pengeluaran.pop(target)
            return True, f"Pengeluaran '{terhapus.nama}' berhasil dihapus."
        return False, "Nomor urut pengeluaran tidak ditemukan."

    if isinstance(target, str):
        for idx, item in enumerate(daftar_pengeluaran):
            if item.id_transaksi == target:
                terhapus = daftar_pengeluaran.pop(idx)
                return True, f"Pengeluaran '{terhapus.nama}' berhasil dihapus."
        return False, "ID transaksi tidak ditemukan."

    return False, "Target penghapusan harus berupa indeks atau ID transaksi."


def rentang_minggu(tanggal_acuan: date | datetime | str) -> tuple[date, date]:
    """Mengembalikan tanggal awal (Senin) dan akhir (Minggu) pada pekan tanggal acuan."""
    tgl = _konversi_tanggal(tanggal_acuan)
    if tgl is None:
        raise ValueError("Tanggal acuan tidak valid.")
    awal_minggu = tgl - timedelta(days=tgl.weekday())
    akhir_minggu = awal_minggu + timedelta(days=6)
    return awal_minggu, akhir_minggu


def rekap_harian(
    daftar_pengeluaran: list[Transaksi],
    tanggal_acuan: date | datetime | str,
) -> tuple[int | float, list[Transaksi]]:
    """Menghitung total dan rincian pengeluaran pada satu tanggal tertentu."""
    tgl = _konversi_tanggal(tanggal_acuan)
    if tgl is None:
        raise ValueError("Tanggal acuan rekap harian tidak valid.")

    rincian = [item for item in daftar_pengeluaran if _ambil_tanggal_item(item) == tgl]
    total = hitung_total_rekursif(rincian)
    return total, rincian


def rekap_mingguan(
    daftar_pengeluaran: list[Transaksi],
    tanggal_acuan: date | datetime | str,
) -> tuple[int | float, list[Transaksi]]:
    """Menghitung total dan rincian pengeluaran dalam satu minggu kalender (Senin-Minggu)."""
    awal, akhir = rentang_minggu(tanggal_acuan)
    rincian = sorted(
        (item for item in daftar_pengeluaran if awal <= _ambil_tanggal_item(item) <= akhir),
        key=_ambil_tanggal_item,
    )
    total = hitung_total_rekursif(rincian)
    return total, rincian


def rekap_bulanan(
    daftar_pengeluaran: list[Transaksi],
    bulan: int | date | datetime | str | None = None,
    tahun: int | None = None,
    tanggal_acuan: date | datetime | str | None = None,
) -> tuple[int | float, list[Transaksi]]:
    """Menghitung total dan rincian pengeluaran pada bulan dan tahun tertentu."""
    if tanggal_acuan is not None:
        tgl = _konversi_tanggal(tanggal_acuan)
        if tgl is None:
            raise ValueError("Tanggal acuan rekap bulanan tidak valid.")
        target_bulan, target_tahun = tgl.month, tgl.year
    elif isinstance(bulan, (date, datetime, str)):
        tgl = _konversi_tanggal(bulan)
        if tgl is None:
            raise ValueError("Tanggal acuan rekap bulanan tidak valid.")
        target_bulan, target_tahun = tgl.month, tgl.year
    else:
        sekarang = date.today()
        target_bulan = sekarang.month if bulan is None else bulan
        target_tahun = sekarang.year if tahun is None else tahun

    if isinstance(target_bulan, bool) or isinstance(target_tahun, bool):
        raise ValueError("Bulan (1-12) atau tahun tidak valid.")
    try:
        bulan_int = int(target_bulan)
        tahun_int = int(target_tahun)
    except (TypeError, ValueError) as err:
        raise ValueError("Bulan (1-12) atau tahun tidak valid.") from err

    if not (1 <= bulan_int <= 12) or tahun_int <= 0:
        raise ValueError("Bulan (1-12) atau tahun tidak valid.")

    rincian = sorted(
        (
            item
            for item in daftar_pengeluaran
            if _ambil_tanggal_item(item).month == bulan_int
            and _ambil_tanggal_item(item).year == tahun_int
        ),
        key=_ambil_tanggal_item,
    )
    total = hitung_total_rekursif(rincian)
    return total, rincian


def cek_pengingat_bulanan(
    daftar_pengeluaran: list[Transaksi],
    tanggal_sekarang: date | datetime | str | None = None,
    tanggal_pengingat: int = 1,
    bulan_terakhir_dicek: str | None = None,
    batas_pengeluaran: int | float | None = None,
) -> dict[str, Any]:
    """Memeriksa status pengingat bulanan dan pengingat batas pengeluaran."""
    if tanggal_sekarang is None:
        hari_ini = date.today()
    else:
        parsed = _konversi_tanggal(tanggal_sekarang)
        if parsed is None:
            raise ValueError("Tanggal sekarang tidak valid.")
        hari_ini = parsed

    if not (1 <= tanggal_pengingat <= 28):
        raise ValueError("Tanggal pengingat harus berada di antara 1 sampai 28.")

    awal_bulan_ini = hari_ini.replace(day=1)
    akhir_bulan_lalu = awal_bulan_ini - timedelta(days=1)

    total_bulan_lalu, item_bulan_lalu = rekap_bulanan(
        daftar_pengeluaran,
        bulan=akhir_bulan_lalu.month,
        tahun=akhir_bulan_lalu.year,
    )
    total_bulan_ini, item_bulan_ini = rekap_bulanan(
        daftar_pengeluaran,
        bulan=hari_ini.month,
        tahun=hari_ini.year,
    )

    kode_bulan_ini = f"{hari_ini.year:04d}-{hari_ini.month:02d}"
    sudah_masuk_tanggal = hari_ini.day >= tanggal_pengingat
    belum_dicek = bulan_terakhir_dicek != kode_bulan_ini
    tampilkan_pengingat = sudah_masuk_tanggal and belum_dicek

    persentase_batas = 0.0
    melebihi_batas = False
    mendekati_batas = False
    batas_valid = 0.0
    if batas_pengeluaran is not None and not isinstance(batas_pengeluaran, bool):
        batas_valid = float(batas_pengeluaran)
        if batas_valid > 0:
            persentase_batas = (float(total_bulan_ini) / batas_valid) * 100.0
            melebihi_batas = float(total_bulan_ini) > batas_valid
            mendekati_batas = (not melebihi_batas) and (persentase_batas >= 80.0)

    return {
        "tampilkan_pengingat": tampilkan_pengingat,
        "sudah_masuk_tanggal": sudah_masuk_tanggal,
        "sudah_dicek": not belum_dicek,
        "kode_bulan_ini": kode_bulan_ini,
        "label_bulan_ini": format_bulan_tahun(hari_ini.month, hari_ini.year),
        "label_bulan_lalu": format_bulan_tahun(akhir_bulan_lalu.month, akhir_bulan_lalu.year),
        "total_bulan_lalu": total_bulan_lalu,
        "jumlah_item_bulan_lalu": len(item_bulan_lalu),
        "total_bulan_ini": total_bulan_ini,
        "jumlah_item_bulan_ini": len(item_bulan_ini),
        "tanggal_pengingat": tanggal_pengingat,
        "batas_pengeluaran": batas_valid,
        "persentase_batas": persentase_batas,
        "melebihi_batas": melebihi_batas,
        "mendekati_batas": mendekati_batas,
    }


def pengaturan_default() -> dict[str, Any]:
    """Mengembalikan kamus pengaturan awal untuk setiap akun."""
    return {
        "tanggal_pengingat": 1,
        "bulan_terakhir_dicek": None,
        "batas_pengeluaran": 1_500_000,
        "jumlah_penghuni": 4,
    }


def _buka_koneksi(db_path: Path | str = DEFAULT_DB_PATH) -> sqlite3.Connection:
    """Membuka koneksi SQLite dengan dukungan foreign key."""
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def inisialisasi_database(db_path: Path | str = DEFAULT_DB_PATH) -> None:
    """Membuat tabel pengguna, pengaturan akun, dan transaksi bila belum tersedia."""
    with contextlib.closing(_buka_koneksi(db_path)) as conn:
        with conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT UNIQUE NOT NULL,
                    nama_lengkap TEXT NOT NULL,
                    password_hash TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS pengaturan_user (
                    user_id INTEGER PRIMARY KEY,
                    tanggal_pengingat INTEGER NOT NULL DEFAULT 1,
                    bulan_terakhir_dicek TEXT,
                    batas_pengeluaran REAL NOT NULL DEFAULT 1500000,
                    jumlah_penghuni INTEGER NOT NULL DEFAULT 4,
                    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS transaksi (
                    user_id INTEGER NOT NULL,
                    id TEXT NOT NULL,
                    tipe TEXT NOT NULL,
                    nama TEXT NOT NULL,
                    tanggal TEXT NOT NULL,
                    nominal REAL NOT NULL,
                    kategori TEXT NOT NULL,
                    frekuensi TEXT,
                    aktif INTEGER NOT NULL DEFAULT 1,
                    PRIMARY KEY (user_id, id),
                    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
                );

                CREATE INDEX IF NOT EXISTS idx_transaksi_user_tanggal
                    ON transaksi (user_id, tanggal);
                """
            )


def validasi_username(username: Any) -> tuple[bool, str]:
    """Memvalidasi username (3-30 karakter huruf, angka, titik, garis bawah, atau strip)."""
    if not isinstance(username, str):
        return False, "Username harus berupa teks."
    bersih = username.strip()
    if not re.fullmatch(r"[A-Za-z0-9._-]{3,30}", bersih):
        return (
            False,
            "Username harus 3–30 karakter dan hanya boleh berisi huruf, angka, titik (.), garis bawah (_), atau strip (-).",
        )
    return True, "Username valid."


def validasi_password(password: Any) -> tuple[bool, str]:
    """Memvalidasi kata sandi agar minimal 6 karakter dan tidak kosong."""
    if not isinstance(password, str) or not password.strip():
        return False, "Kata sandi tidak boleh kosong."
    if len(password) < 6:
        return False, "Kata sandi minimal terdiri dari 6 karakter."
    return True, "Kata sandi valid."


def hash_password(password: str, salt: bytes | None = None) -> str:
    """Menghasilkan hash PBKDF2-HMAC-SHA256 beserta salt acak."""
    salt_bytes = salt if salt is not None else os.urandom(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt_bytes,
        PBKDF2_ITERATIONS,
    )
    return f"{salt_bytes.hex()}${digest.hex()}"


def verifikasi_password(password: str, stored_hash: str) -> bool:
    """Memeriksa kecocokan kata sandi dengan hash tersimpan secara aman."""
    if not isinstance(password, str) or not isinstance(stored_hash, str):
        return False
    bagian = stored_hash.split("$", 1)
    if len(bagian) != 2:
        return False
    try:
        salt_bytes = bytes.fromhex(bagian[0])
        expected_digest = bytes.fromhex(bagian[1])
    except ValueError:
        return False

    actual_digest = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt_bytes,
        PBKDF2_ITERATIONS,
    )
    return hmac.compare_digest(actual_digest, expected_digest)


def daftar_akun(
    username: str,
    nama_lengkap: str,
    password: str,
    konfirmasi_password: str,
    db_path: Path | str = DEFAULT_DB_PATH,
) -> tuple[bool, str, dict[str, Any] | None]:
    """Mendaftarkan akun pengguna baru dan menginisialisasi pengaturan bawaannya."""
    ok_user, pesan_user = validasi_username(username)
    if not ok_user:
        return False, pesan_user, None

    if not isinstance(nama_lengkap, str) or not nama_lengkap.strip():
        return False, "Nama lengkap tidak boleh kosong.", None

    ok_pass, pesan_pass = validasi_password(password)
    if not ok_pass:
        return False, pesan_pass, None

    if password != konfirmasi_password:
        return False, "Konfirmasi kata sandi tidak cocok.", None

    username_norm = username.strip().lower()
    nama_bersih = nama_lengkap.strip()
    sandi_hash = hash_password(password)
    waktu_dibuat = datetime.now().isoformat(timespec="seconds")

    inisialisasi_database(db_path)
    try:
        with contextlib.closing(_buka_koneksi(db_path)) as conn:
            with conn:
                cursor = conn.execute(
                    """
                    INSERT INTO users (username, nama_lengkap, password_hash, created_at)
                    VALUES (?, ?, ?, ?)
                    """,
                    (username_norm, nama_bersih, sandi_hash, waktu_dibuat),
                )
                user_id = int(cursor.lastrowid)
                bawaan = pengaturan_default()
                conn.execute(
                    """
                    INSERT INTO pengaturan_user (
                        user_id, tanggal_pengingat, bulan_terakhir_dicek,
                        batas_pengeluaran, jumlah_penghuni
                    ) VALUES (?, ?, ?, ?, ?)
                    """,
                    (
                        user_id,
                        bawaan["tanggal_pengingat"],
                        bawaan["bulan_terakhir_dicek"],
                        bawaan["batas_pengeluaran"],
                        bawaan["jumlah_penghuni"],
                    ),
                )
    except sqlite3.IntegrityError:
        return False, f"Username '{username_norm}' sudah terdaftar. Gunakan username lain.", None

    user_info = {
        "id": user_id,
        "username": username_norm,
        "nama_lengkap": nama_bersih,
    }
    return True, f"Akun '{username_norm}' berhasil dibuat.", user_info


def login_akun(
    username: str,
    password: str,
    db_path: Path | str = DEFAULT_DB_PATH,
) -> tuple[bool, str, dict[str, Any] | None]:
    """Memverifikasi kredensial login dan mengembalikan data pengguna jika valid."""
    if not isinstance(username, str) or not username.strip():
        return False, "Username wajib diisi.", None
    if not isinstance(password, str) or not password:
        return False, "Kata sandi wajib diisi.", None

    username_norm = username.strip().lower()
    inisialisasi_database(db_path)

    with contextlib.closing(_buka_koneksi(db_path)) as conn:
        baris = conn.execute(
            "SELECT id, username, nama_lengkap, password_hash FROM users WHERE username = ?",
            (username_norm,),
        ).fetchone()

    if baris is None or not verifikasi_password(password, baris["password_hash"]):
        return False, "Username atau kata sandi salah.", None

    user_info = {
        "id": int(baris["id"]),
        "username": str(baris["username"]),
        "nama_lengkap": str(baris["nama_lengkap"]),
    }
    return True, f"Selamat datang, {user_info['nama_lengkap']}!", user_info


def muat_data_pengguna(
    user_id: int,
    db_path: Path | str = DEFAULT_DB_PATH,
) -> dict[str, Any]:
    """Memuat seluruh catatan transaksi dan pengaturan milik satu user_id tertentu."""
    inisialisasi_database(db_path)
    pengaturan = pengaturan_default()
    daftar: list[Transaksi] = []

    with contextlib.closing(_buka_koneksi(db_path)) as conn:
        baris_pengaturan = conn.execute(
            """
            SELECT tanggal_pengingat, bulan_terakhir_dicek, batas_pengeluaran, jumlah_penghuni
            FROM pengaturan_user
            WHERE user_id = ?
            """,
            (user_id,),
        ).fetchone()
        if baris_pengaturan is not None:
            pengaturan = {
                "tanggal_pengingat": int(baris_pengaturan["tanggal_pengingat"]),
                "bulan_terakhir_dicek": baris_pengaturan["bulan_terakhir_dicek"],
                "batas_pengeluaran": float(baris_pengaturan["batas_pengeluaran"]),
                "jumlah_penghuni": int(baris_pengaturan["jumlah_penghuni"]),
            }

        baris_transaksi = conn.execute(
            """
            SELECT id, tipe, nama, tanggal, nominal, kategori, frekuensi, aktif
            FROM transaksi
            WHERE user_id = ?
            ORDER BY tanggal ASC, rowid ASC
            """,
            (user_id,),
        ).fetchall()

    for row in baris_transaksi:
        try:
            daftar.append(
                Transaksi.from_dict(
                    {
                        "id_transaksi": row["id"],
                        "tipe": row["tipe"],
                        "nama": row["nama"],
                        "tanggal": row["tanggal"],
                        "nominal": row["nominal"],
                        "kategori": row["kategori"],
                        "frekuensi": row["frekuensi"] or "Bulanan",
                        "aktif": bool(row["aktif"]),
                    }
                )
            )
        except (KeyError, ValueError, TypeError):
            continue

    return {"transaksi": daftar, "pengaturan": pengaturan}


def simpan_data_pengguna(
    user_id: int,
    daftar_pengeluaran: list[Transaksi],
    pengaturan: dict[str, Any] | None = None,
    db_path: Path | str = DEFAULT_DB_PATH,
) -> bool:
    """Menyimpan daftar transaksi dan pengaturan akun ke database SQLite secara terisolasi."""
    inisialisasi_database(db_path)
    nilai_pengaturan = {**pengaturan_default(), **(pengaturan or {})}

    with contextlib.closing(_buka_koneksi(db_path)) as conn:
        with conn:
            conn.execute(
                """
                INSERT INTO pengaturan_user (
                    user_id, tanggal_pengingat, bulan_terakhir_dicek,
                    batas_pengeluaran, jumlah_penghuni
                ) VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(user_id) DO UPDATE SET
                    tanggal_pengingat = excluded.tanggal_pengingat,
                    bulan_terakhir_dicek = excluded.bulan_terakhir_dicek,
                    batas_pengeluaran = excluded.batas_pengeluaran,
                    jumlah_penghuni = excluded.jumlah_penghuni
                """,
                (
                    user_id,
                    int(nilai_pengaturan["tanggal_pengingat"]),
                    nilai_pengaturan.get("bulan_terakhir_dicek"),
                    float(nilai_pengaturan["batas_pengeluaran"]),
                    int(nilai_pengaturan["jumlah_penghuni"]),
                ),
            )
            conn.execute("DELETE FROM transaksi WHERE user_id = ?", (user_id,))
            baris_insert = []
            for item in daftar_pengeluaran:
                data = item.to_dict()
                baris_insert.append(
                    (
                        user_id,
                        data["id_transaksi"],
                        data["tipe"],
                        data["nama"],
                        data["tanggal"],
                        float(data["nominal"]),
                        data["kategori"],
                        data.get("frekuensi"),
                        1 if data.get("aktif", True) else 0,
                    )
                )
            if baris_insert:
                conn.executemany(
                    """
                    INSERT INTO transaksi (
                        user_id, id, tipe, nama, tanggal, nominal, kategori, frekuensi, aktif
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    baris_insert,
                )
    return True


def muat_data(path_file: Path | str = DEFAULT_DATA_PATH) -> dict[str, Any]:
    """Memuat daftar transaksi dan pengaturan dari berkas JSON."""
    path = Path(path_file)
    default_state: dict[str, Any] = {
        "transaksi": [],
        "pengaturan": pengaturan_default(),
    }
    if not path.exists():
        return default_state

    try:
        konten = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return default_state

    daftar: list[Transaksi] = []
    for raw in konten.get("transaksi", []):
        try:
            daftar.append(Transaksi.from_dict(raw))
        except (KeyError, ValueError, TypeError):
            continue

    pengaturan_raw = konten.get("pengaturan", {})
    pengaturan = {**default_state["pengaturan"], **pengaturan_raw}
    return {"transaksi": daftar, "pengaturan": pengaturan}


def simpan_data(
    daftar_pengeluaran: list[Transaksi],
    pengaturan: dict[str, Any] | None = None,
    path_file: Path | str = DEFAULT_DATA_PATH,
) -> bool:
    """Menyimpan daftar transaksi dan pengaturan ke berkas JSON."""
    path = Path(path_file)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "transaksi": [item.to_dict() for item in daftar_pengeluaran],
        "pengaturan": pengaturan or {},
    }
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    return True


def buat_data_contoh(tanggal_acuan: date | None = None) -> list[Transaksi]:
    """Menghasilkan contoh pengeluaran kos yang realistis untuk bulan ini dan bulan lalu."""
    hari_ini = tanggal_acuan or date.today()
    awal_bulan_ini = hari_ini.replace(day=1)
    akhir_bulan_lalu = awal_bulan_ini - timedelta(days=1)
    awal_bulan_lalu = akhir_bulan_lalu.replace(day=1)

    return [
        PengeluaranBerulang(
            nama="Token Listrik Kos Utama",
            tanggal=awal_bulan_lalu + timedelta(days=2),
            nominal=250_000,
            kategori="Listrik",
            frekuensi="Bulanan",
        ),
        PengeluaranBerulang(
            nama="Tagihan Air PDAM",
            tanggal=awal_bulan_lalu + timedelta(days=4),
            nominal=120_000,
            kategori="Air",
            frekuensi="Bulanan",
        ),
        PengeluaranBerulang(
            nama="Internet WiFi Kos",
            tanggal=awal_bulan_lalu + timedelta(days=9),
            nominal=320_000,
            kategori="Internet / WiFi",
            frekuensi="Bulanan",
        ),
        Transaksi(
            nama="Isi Ulang Galon & Gas Elpiji",
            tanggal=akhir_bulan_lalu - timedelta(days=3),
            nominal=75_000,
            kategori="Galon & Gas",
        ),
        PengeluaranBerulang(
            nama="Token Listrik Kos Utama",
            tanggal=awal_bulan_ini,
            nominal=260_000,
            kategori="Listrik",
            frekuensi="Bulanan",
        ),
        PengeluaranBerulang(
            nama="Tagihan Air PDAM",
            tanggal=min(hari_ini, awal_bulan_ini + timedelta(days=2)),
            nominal=135_000,
            kategori="Air",
            frekuensi="Bulanan",
        ),
        Transaksi(
            nama="Isi Ulang 2 Galon Air Minum",
            tanggal=hari_ini,
            nominal=42_000,
            kategori="Galon & Gas",
        ),
        Transaksi(
            nama="Iuran Kebersihan & Sampah",
            tanggal=hari_ini,
            nominal=50_000,
            kategori="Kebersihan",
        ),
    ]
