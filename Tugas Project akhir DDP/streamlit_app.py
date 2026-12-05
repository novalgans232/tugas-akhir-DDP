"""Antarmuka web Streamlit untuk aplikasi Anak Kos Hemat.

Menangani tampilan formulir pencatatan, tabel daftar pengeluaran, rekap
harian/mingguan/bulanan, pengingat bulanan, serta hitung patungan penghuni kos.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any

import pandas as pd
import streamlit as st

from perhitungan import (
    DEFAULT_DB_PATH,
    FREKUENSI_BERULANG,
    NAMA_BULAN_ID,
    PengeluaranBerulang,
    Transaksi,
    buat_data_contoh,
    cek_pengingat_bulanan,
    daftar_akun,
    format_bulan_tahun,
    format_rupiah,
    hapus_pengeluaran,
    hitung_patungan,
    hitung_total_rekursif,
    inisialisasi_database,
    inisialisasi_kategori,
    login_akun,
    muat_data_pengguna,
    rekap_bulanan,
    rekap_harian,
    rekap_mingguan,
    rentang_minggu,
    simpan_data_pengguna,
    tambah_pengeluaran,
)

_KEY_STATE_AKUN = (
    "daftar_pengeluaran",
    "pengaturan",
    "notif_form",
    "notif_tabel",
    "_reset_form",
    "login_username",
    "login_password",
    "reg_nama",
    "reg_username",
    "reg_password",
    "reg_konfirmasi",
    "sidebar_tgl_pengingat",
    "sidebar_batas_pengeluaran",
    "input_nama",
    "input_kategori",
    "input_tanggal",
    "input_nominal",
    "input_berulang",
    "input_frekuensi",
    "filter_cari_nama",
    "filter_kategori_tabel",
    "select_hapus_pengeluaran",
    "rekap_periode",
    "rekap_tgl_harian",
    "rekap_tgl_mingguan",
    "rekap_bulan",
    "rekap_tahun",
    "patungan_cakupan",
    "patungan_jumlah_penghuni",
    "patungan_pilih_item",
)


def _path_database() -> Path:
    """Mengembalikan path berkas database SQLite aktif untuk sesi saat ini."""
    nilai = st.session_state.get("db_path", DEFAULT_DB_PATH)
    return Path(nilai)


def _bersihkan_state_sesi_akun() -> None:
    """Menghapus state transaksi dan widget pengguna agar akun tidak saling tercampur."""
    for key in _KEY_STATE_AKUN:
        st.session_state.pop(key, None)


def _masuk_ke_sesi(user_info: dict[str, Any]) -> None:
    """Mengaktifkan sesi pengguna dan memuat catatan pribadinya dari SQLite."""
    _bersihkan_state_sesi_akun()
    st.session_state["pengguna_aktif"] = user_info
    data_user = muat_data_pengguna(int(user_info["id"]), db_path=_path_database())
    st.session_state["daftar_pengeluaran"] = data_user["transaksi"]
    st.session_state["pengaturan"] = data_user["pengaturan"]
    st.session_state["notif_form"] = None
    st.session_state["notif_tabel"] = None


def _keluar_dari_sesi() -> None:
    """Mengakhiri sesi pengguna saat ini dan membersihkan seluruh state akun."""
    _bersihkan_state_sesi_akun()
    st.session_state["pengguna_aktif"] = None


def _inisialisasi_session_state() -> None:
    """Memastikan database siap dan state sesi pengguna terinisialisasi."""
    db_path = _path_database()
    inisialisasi_database(db_path)
    st.session_state.setdefault("pengguna_aktif", None)

    pengguna = st.session_state.get("pengguna_aktif")
    if pengguna is not None and (
        "daftar_pengeluaran" not in st.session_state or "pengaturan" not in st.session_state
    ):
        data_user = muat_data_pengguna(int(pengguna["id"]), db_path=db_path)
        st.session_state.setdefault("daftar_pengeluaran", data_user["transaksi"])
        st.session_state.setdefault("pengaturan", data_user["pengaturan"])

    st.session_state.setdefault("notif_form", None)
    st.session_state.setdefault("notif_tabel", None)


def _simpan_perubahan() -> None:
    """Menyimpan state transaksi dan pengaturan akun yang sedang login ke SQLite."""
    pengguna = st.session_state.get("pengguna_aktif")
    if pengguna is None:
        return
    simpan_data_pengguna(
        int(pengguna["id"]),
        st.session_state["daftar_pengeluaran"],
        st.session_state["pengaturan"],
        db_path=_path_database(),
    )


def tampilkan_halaman_login() -> None:
    """Menampilkan halaman login dan pendaftaran akun baru sebelum membuka aplikasi."""
    _, col_tengah, _ = st.columns([1, 1.5, 1])
    with col_tengah:
        st.title("Anak Kos Hemat", anchor=False)
        st.caption(
            "Masuk atau buat akun terlebih dahulu supaya catatan pengeluaran kos dan "
            "pengingatmu tersimpan terpisah untuk setiap penghuni."
        )

        with st.container(border=True):
            tab_masuk, tab_daftar = st.tabs(
                [
                    ":material/login: Masuk",
                    ":material/person_add: Daftar akun",
                ]
            )

            with tab_masuk:
                with st.form("form_login", clear_on_submit=False, border=False):
                    username_login = st.text_input(
                        "Username",
                        placeholder="Masukkan username akunmu",
                        key="login_username",
                    )
                    password_login = st.text_input(
                        "Kata sandi",
                        type="password",
                        placeholder="Masukkan kata sandi",
                        key="login_password",
                    )
                    submit_login = st.form_submit_button(
                        "Masuk",
                        type="primary",
                        icon=":material/login:",
                        width="stretch",
                        key="btn_submit_login",
                    )

                if submit_login:
                    ok, pesan, user_info = login_akun(
                        username_login,
                        password_login,
                        db_path=_path_database(),
                    )
                    if ok and user_info is not None:
                        _masuk_ke_sesi(user_info)
                        st.toast(pesan, icon=":material/check_circle:")
                        st.rerun()
                    else:
                        st.error(pesan, icon=":material/error:")

            with tab_daftar:
                with st.form("form_daftar", clear_on_submit=False, border=False):
                    nama_reg = st.text_input(
                        "Nama lengkap",
                        placeholder="Contoh: Noval Reza",
                        key="reg_nama",
                    )
                    username_reg = st.text_input(
                        "Username",
                        placeholder="3-30 karakter (huruf, angka, ., _, -)",
                        key="reg_username",
                    )
                    password_reg = st.text_input(
                        "Kata sandi",
                        type="password",
                        placeholder="Minimal 6 karakter",
                        key="reg_password",
                    )
                    konfirmasi_reg = st.text_input(
                        "Konfirmasi kata sandi",
                        type="password",
                        placeholder="Ulangi kata sandi",
                        key="reg_konfirmasi",
                    )
                    submit_daftar = st.form_submit_button(
                        "Buat akun",
                        type="primary",
                        icon=":material/person_add:",
                        width="stretch",
                        key="btn_submit_daftar",
                    )

                if submit_daftar:
                    ok, pesan, user_info = daftar_akun(
                        username_reg,
                        nama_reg,
                        password_reg,
                        konfirmasi_reg,
                        db_path=_path_database(),
                    )
                    if ok and user_info is not None:
                        _masuk_ke_sesi(user_info)
                        st.toast(
                            f"Akun @{user_info['username']} berhasil dibuat!",
                            icon=":material/check_circle:",
                        )
                        st.rerun()
                    else:
                        st.error(pesan, icon=":material/error:")

        st.caption("Kelompok 11 - eleven | Teknik Informatika STT Terpadu Nurul Fikri")


def _transaksi_ke_dataframe(daftar: list[Transaksi]) -> pd.DataFrame:
    """Mengonversi list objek Transaksi menjadi DataFrame siap tampil."""
    baris = [
        {
            "Nama": item.nama,
            "Tanggal": item.tanggal,
            "Nominal": float(item.nominal),
            "Kategori": item.kategori,
            "Jenis": item.jenis(),
        }
        for item in daftar
    ]
    return pd.DataFrame(baris)


@st.dialog("Reset semua data pengeluaran?")
def _dialog_konfirmasi_reset() -> None:
    """Dialog konfirmasi sebelum mengosongkan seluruh data transaksi."""
    st.write(
        "Seluruh catatan pengeluaran dan status pengecekan bulan ini akan dihapus. "
        "Tindakan ini tidak dapat dibatalkan."
    )
    with st.container(horizontal=True, horizontal_alignment="right"):
        if st.button("Batal", key="btn_batal_reset"):
            st.rerun()
        if st.button(
            "Ya, hapus semua",
            type="primary",
            icon=":material/delete_forever:",
            key="btn_konfirmasi_reset",
        ):
            st.session_state["daftar_pengeluaran"] = []
            st.session_state["pengaturan"]["bulan_terakhir_dicek"] = None
            _simpan_perubahan()
            st.rerun()


def _tampilkan_sidebar() -> None:
    """Menampilkan akun aktif, pengaturan pengingat, dan utilitas data di sidebar."""
    pengguna: dict[str, Any] = st.session_state["pengguna_aktif"]
    pengaturan: dict[str, Any] = st.session_state["pengaturan"]
    daftar: list[Transaksi] = st.session_state["daftar_pengeluaran"]

    with st.sidebar:
        with st.container(border=True):
            st.markdown(f":material/account_circle: **{pengguna['nama_lengkap']}**")
            st.caption(f"Akun aktif: `@{pengguna['username']}`")
            if st.button(
                "Keluar",
                icon=":material/logout:",
                width="stretch",
                key="btn_logout",
            ):
                _keluar_dari_sesi()
                st.rerun()

        st.header("Pengaturan", icon=":material/tune:")

        tgl_pengingat_baru = int(
            st.number_input(
                "Tanggal pengingat bulanan",
                min_value=1,
                max_value=28,
                value=int(pengaturan.get("tanggal_pengingat", 1)),
                step=1,
                key="sidebar_tgl_pengingat",
                help="Notifikasi pengecekan bulan lalu muncul mulai tanggal ini setiap bulan.",
            )
        )
        batas_baru = int(
            st.number_input(
                "Batas pengeluaran bulanan (Rp)",
                min_value=0,
                value=int(pengaturan.get("batas_pengeluaran", 1_500_000)),
                step=50_000,
                format="%d",
                key="sidebar_batas_pengeluaran",
                help="Isi 0 untuk menonaktifkan pengingat batas anggaran bulanan.",
            )
        )
        if (
            tgl_pengingat_baru != pengaturan.get("tanggal_pengingat")
            or batas_baru != pengaturan.get("batas_pengeluaran")
        ):
            pengaturan["tanggal_pengingat"] = tgl_pengingat_baru
            pengaturan["batas_pengeluaran"] = batas_baru
            _simpan_perubahan()

        st.subheader("Kelola data", icon=":material/database:")
        if st.button(
            "Muat contoh data kos",
            icon=":material/auto_fix_high:",
            width="stretch",
            key="btn_muat_contoh",
        ):
            st.session_state["daftar_pengeluaran"] = buat_data_contoh()
            st.session_state["pengaturan"]["bulan_terakhir_dicek"] = None
            _simpan_perubahan()
            st.toast("Contoh data pengeluaran kos berhasil dimuat.", icon=":material/check_circle:")
            st.rerun()

        if daftar:
            csv_bytes = _transaksi_ke_dataframe(daftar).to_csv(index=False).encode("utf-8")
            st.download_button(
                "Unduh data (CSV)",
                data=csv_bytes,
                file_name=f"pengeluaran_{pengguna['username']}.csv",
                mime="text/csv",
                icon=":material/download:",
                width="stretch",
                key="btn_download_csv",
            )

        if st.button(
            "Reset semua data",
            icon=":material/delete_sweep:",
            width="stretch",
            disabled=not daftar,
            key="btn_buka_reset",
        ):
            _dialog_konfirmasi_reset()

        with st.expander("Identitas Kelompok 11", icon=":material/school:"):
            st.caption("Kelompok 11 - eleven | Kelas TI02")
            st.markdown(
                "- Fahri Aprizal (`0110226113`)\n"
                "- Muhammad Noval Reza R. (`0110226163`)\n"
                "- Muh Alfina Reza (`0110226170`)\n"
                "- Rasya Nur Ramadhan (`0110226097`)\n\n"
                "Mata Kuliah: Dasar-Dasar Pemrograman\n"
                "Dosen: Pudy Prima, S.T., M.Kom."
            )


def tampilkan_pengingat() -> dict[str, Any]:
    """Menampilkan notifikasi pengingat bulanan dan status batas pengeluaran."""
    daftar: list[Transaksi] = st.session_state["daftar_pengeluaran"]
    pengaturan: dict[str, Any] = st.session_state["pengaturan"]

    status = cek_pengingat_bulanan(
        daftar,
        tanggal_sekarang=date.today(),
        tanggal_pengingat=int(pengaturan.get("tanggal_pengingat", 1)),
        bulan_terakhir_dicek=pengaturan.get("bulan_terakhir_dicek"),
        batas_pengeluaran=pengaturan.get("batas_pengeluaran", 0),
    )

    if status["tampilkan_pengingat"]:
        with st.container(border=True):
            st.warning(
                f"Sudah masuk tanggal pengingat (tanggal {status['tanggal_pengingat']}) dan "
                f"rekap bulan **{status['label_bulan_ini']}** belum ditandai dicek.\n\n"
                f"Total pengeluaran bulan lalu (**{status['label_bulan_lalu']}**): "
                f"**{format_rupiah(status['total_bulan_lalu'])}** "
                f"({status['jumlah_item_bulan_lalu']} transaksi).",
                title="Pengingat pengecekan pengeluaran bulanan",
                icon=":material/notifications_active:",
            )
            if st.button(
                "Tandai bulan ini sudah dicek",
                icon=":material/check_circle:",
                type="primary",
                key="btn_tandai_dicek",
            ):
                pengaturan["bulan_terakhir_dicek"] = status["kode_bulan_ini"]
                _simpan_perubahan()
                st.toast("Pengecekan bulan ini telah ditandai.", icon=":material/check_circle:")
                st.rerun()

    if status["melebihi_batas"]:
        st.error(
            f"Pengeluaran bulan **{status['label_bulan_ini']}** sebesar "
            f"**{format_rupiah(status['total_bulan_ini'])}** telah melewati batas anggaran "
            f"**{format_rupiah(status['batas_pengeluaran'])}** ({status['persentase_batas']:.0f}%).",
            title="Batas pengeluaran bulanan terlampaui",
            icon=":material/warning:",
        )
    elif status["mendekati_batas"]:
        st.info(
            f"Pengeluaran bulan **{status['label_bulan_ini']}** sudah mencapai "
            f"**{status['persentase_batas']:.0f}%** dari batas anggaran "
            f"**{format_rupiah(status['batas_pengeluaran'])}**.",
            title="Mendekati batas pengeluaran bulanan",
            icon=":material/trending_up:",
        )

    return status


def tampilkan_form_input() -> None:
    """Menampilkan formulir pencatatan pengeluaran kos baru."""
    if st.session_state.pop("_reset_form", False):
        st.session_state["input_nama"] = ""
        st.session_state["input_nominal"] = 0
        st.session_state["input_berulang"] = False

    with st.container(border=True):
        st.subheader("Catat pengeluaran", icon=":material/add_circle:")

        notif = st.session_state.pop("notif_form", None)
        if notif:
            jenis_notif, teks_notif = notif
            if jenis_notif == "success":
                st.success(teks_notif, icon=":material/check_circle:")

        with st.form("form_catat_pengeluaran", clear_on_submit=False, border=False):
            nama = st.text_input(
                "Nama pengeluaran",
                placeholder="Contoh: Token Listrik, Air PDAM, Galon",
                key="input_nama",
            )
            kategori = st.selectbox(
                "Kategori",
                options=inisialisasi_kategori(),
                key="input_kategori",
            )
            tanggal = st.date_input(
                "Tanggal",
                value=date.today(),
                key="input_tanggal",
            )
            nominal = st.number_input(
                "Nominal (Rp)",
                min_value=0,
                step=5_000,
                format="%d",
                key="input_nominal",
            )
            berulang = st.checkbox(
                "Pengeluaran berulang (rutin)",
                key="input_berulang",
                help="Centang jika tagihan ini rutin dibayar setiap bulan atau minggu.",
            )
            frekuensi = st.selectbox(
                "Frekuensi berulang",
                options=list(FREKUENSI_BERULANG),
                key="input_frekuensi",
                help="Digunakan apabila opsi pengeluaran berulang dicentang.",
            )
            submitted = st.form_submit_button(
                "Simpan pengeluaran",
                type="primary",
                icon=":material/save:",
                width="stretch",
            )

        if submitted:
            daftar: list[Transaksi] = st.session_state["daftar_pengeluaran"]
            berhasil, pesan, _ = tambah_pengeluaran(
                daftar,
                nama=nama,
                tanggal=tanggal,
                nominal=nominal,
                kategori=kategori,
                berulang=berulang,
                frekuensi=frekuensi,
            )
            if berhasil:
                _simpan_perubahan()
                st.session_state["notif_form"] = ("success", pesan)
                st.session_state["_reset_form"] = True
                st.rerun()
            else:
                st.error(pesan, icon=":material/error:")


def tampilkan_tabel_pengeluaran() -> None:
    """Menampilkan daftar pengeluaran dalam tabel dan kontrol hapus data."""
    daftar: list[Transaksi] = st.session_state["daftar_pengeluaran"]

    with st.container(border=True):
        st.subheader("Daftar pengeluaran", icon=":material/receipt_long:")

        notif = st.session_state.pop("notif_tabel", None)
        if notif:
            jenis_notif, teks_notif = notif
            if jenis_notif == "success":
                st.success(teks_notif, icon=":material/check_circle:")
            else:
                st.error(teks_notif, icon=":material/error:")

        if not daftar:
            st.info(
                "Belum ada data pengeluaran yang tercatat. Silakan isi formulir di samping "
                "atau klik 'Muat contoh data kos' di sidebar untuk mencoba fitur lengkapnya.",
                icon=":material/info:",
            )
            return

        with st.container(horizontal=True, vertical_alignment="bottom"):
            kata_kunci = st.text_input(
                "Cari nama pengeluaran",
                type="search",
                placeholder="Cari berdasarkan nama...",
                key="filter_cari_nama",
            )
            filter_kategori = st.selectbox(
                "Filter kategori",
                options=["Semua"] + inisialisasi_kategori(),
                key="filter_kategori_tabel",
            )

        daftar_tampil = [
            item
            for item in daftar
            if (not kata_kunci.strip() or kata_kunci.strip().lower() in item.nama.lower())
            and (filter_kategori == "Semua" or item.kategori == filter_kategori)
        ]

        if not daftar_tampil:
            st.info(
                "Tidak ada pengeluaran yang cocok dengan pencarian atau filter kategori.",
                icon=":material/search_off:",
            )
            return

        daftar_urut = sorted(daftar_tampil, key=lambda x: x.tanggal, reverse=True)
        df_tampil = _transaksi_ke_dataframe(daftar_urut)

        st.dataframe(
            df_tampil,
            column_config={
                "Nama": st.column_config.TextColumn("Nama", width="medium"),
                "Tanggal": st.column_config.DateColumn("Tanggal", format="DD MMM YYYY"),
                "Nominal": st.column_config.NumberColumn("Nominal", format="Rp %,d"),
                "Kategori": st.column_config.TextColumn("Kategori"),
                "Jenis": st.column_config.TextColumn("Jenis"),
            },
            hide_index=True,
            alt="Tabel daftar pengeluaran kos dengan kolom nama, tanggal, nominal, kategori, dan jenis",
        )

        st.caption(
            f"Menampilkan {len(daftar_urut)} dari {len(daftar)} transaksi | "
            f"Subtotal tampil: {format_rupiah(hitung_total_rekursif(daftar_urut))}"
        )

        opsi_hapus: dict[str, str] = {}
        for idx, item in enumerate(daftar_urut):
            label = (
                f"{idx + 1}. {item.nama} — {item.tanggal.strftime('%d/%m/%Y')} "
                f"({format_rupiah(item.nominal)})"
            )
            opsi_hapus[label] = item.id_transaksi

        with st.container(horizontal=True, vertical_alignment="bottom"):
            pilihan_label = st.selectbox(
                "Pilih pengeluaran yang salah input untuk dihapus",
                options=list(opsi_hapus.keys()),
                key="select_hapus_pengeluaran",
            )
            if st.button(
                "Hapus data",
                icon=":material/delete:",
                key="btn_hapus_pengeluaran",
            ):
                id_target = opsi_hapus[pilihan_label]
                berhasil, pesan = hapus_pengeluaran(daftar, id_target)
                if berhasil:
                    _simpan_perubahan()
                    st.session_state["notif_tabel"] = ("success", pesan)
                    st.rerun()
                else:
                    st.error(pesan, icon=":material/error:")


def tampilkan_rekap() -> None:
    """Menampilkan rekap pengeluaran harian, mingguan, bulanan, dan grafik kategori."""
    daftar: list[Transaksi] = st.session_state["daftar_pengeluaran"]

    st.subheader("Rekapitulasi pengeluaran", icon=":material/bar_chart:")
    if not daftar:
        st.info(
            "Belum ada data pengeluaran untuk direkap. Catat pengeluaran terlebih dahulu.",
            icon=":material/info:",
        )
        return

    periode_terpilih = st.segmented_control(
        "Pilih periode rekap",
        options=["Harian", "Mingguan", "Bulanan"],
        default="Bulanan",
        key="rekap_periode",
    )
    periode = periode_terpilih or "Bulanan"

    keterangan_periode = ""
    if periode == "Harian":
        tgl_acuan = st.date_input("Pilih tanggal", value=date.today(), key="rekap_tgl_harian")
        total_rekap, rincian = rekap_harian(daftar, tgl_acuan)
        keterangan_periode = f"Tanggal {tgl_acuan.strftime('%d %B %Y')}"
    elif periode == "Mingguan":
        tgl_acuan = st.date_input(
            "Pilih tanggal dalam minggu yang ingin dicek",
            value=date.today(),
            key="rekap_tgl_mingguan",
        )
        total_rekap, rincian = rekap_mingguan(daftar, tgl_acuan)
        awal, akhir = rentang_minggu(tgl_acuan)
        keterangan_periode = (
            f"Minggu {awal.strftime('%d %b %Y')} - {akhir.strftime('%d %b %Y')}"
        )
    else:
        col_bulan, col_tahun = st.columns(2)
        with col_bulan:
            bulan_pilihan = st.selectbox(
                "Pilih bulan",
                options=list(NAMA_BULAN_ID.keys()),
                index=date.today().month - 1,
                format_func=lambda b: NAMA_BULAN_ID[b],
                key="rekap_bulan",
            )
        with col_tahun:
            tahun_pilihan = int(
                st.number_input(
                    "Tahun",
                    min_value=2000,
                    max_value=2100,
                    value=date.today().year,
                    step=1,
                    format="%d",
                    key="rekap_tahun",
                )
            )
        total_rekap, rincian = rekap_bulanan(daftar, bulan=bulan_pilihan, tahun=tahun_pilihan)
        keterangan_periode = format_bulan_tahun(bulan_pilihan, tahun_pilihan)

    st.caption(f"Periode aktif: {keterangan_periode}")

    col_m1, col_m2 = st.columns(2)
    col_m1.metric(
        f"Total pengeluaran ({periode.lower()})",
        format_rupiah(total_rekap),
        border=True,
        height="stretch",
    )
    col_m2.metric(
        "Jumlah transaksi pada periode",
        f"{len(rincian)} transaksi",
        border=True,
        height="stretch",
    )

    if rincian:
        df_rincian = _transaksi_ke_dataframe(rincian)
        df_kategori = (
            df_rincian.groupby("Kategori", as_index=False)["Nominal"]
            .sum()
            .sort_values("Nominal", ascending=False)
        )

        col_kiri, col_kanan = st.columns(2)
        with col_kiri:
            with st.container(border=True, height="stretch"):
                st.markdown("**Distribusi per kategori**")
                st.bar_chart(
                    df_kategori,
                    x="Kategori",
                    y="Nominal",
                    x_label="Kategori",
                    y_label="Total (Rp)",
                    alt="Grafik batang total pengeluaran kos per kategori",
                )
        with col_kanan:
            with st.container(border=True, height="stretch"):
                st.markdown("**Rincian transaksi periode ini**")
                st.dataframe(
                    df_rincian[["Nama", "Tanggal", "Nominal", "Kategori"]],
                    column_config={
                        "Tanggal": st.column_config.DateColumn("Tanggal", format="DD MMM YYYY"),
                        "Nominal": st.column_config.NumberColumn("Nominal", format="Rp %,d"),
                    },
                    hide_index=True,
                    alt="Tabel rincian transaksi pada periode rekap terpilih",
                )
    else:
        st.info("Tidak ada transaksi pada periode tersebut.", icon=":material/event_busy:")

    daftar_berulang = [item for item in daftar if isinstance(item, PengeluaranBerulang)]
    if daftar_berulang:
        with st.container(border=True):
            st.subheader("Jadwal pengeluaran berulang", icon=":material/repeat:")
            baris_berulang = [
                {
                    "Nama": item.nama,
                    "Frekuensi": item.frekuensi,
                    "Nominal": float(item.nominal),
                    "Jadwal Berikutnya": item.tanggal_berikutnya(date.today()),
                    "Estimasi Tahunan": float(item.estimasi_tahunan()),
                }
                for item in daftar_berulang
            ]
            st.dataframe(
                pd.DataFrame(baris_berulang),
                column_config={
                    "Nominal": st.column_config.NumberColumn("Nominal", format="Rp %,d"),
                    "Jadwal Berikutnya": st.column_config.DateColumn(
                        "Jadwal berikutnya", format="DD MMM YYYY"
                    ),
                    "Estimasi Tahunan": st.column_config.NumberColumn(
                        "Estimasi per tahun", format="Rp %,d"
                    ),
                },
                hide_index=True,
                alt="Daftar pengeluaran berulang beserta jadwal berikutnya dan estimasi tahunan",
            )


def tampilkan_patungan() -> None:
    """Menampilkan kalkulator pembagian patungan kos antar penghuni."""
    daftar: list[Transaksi] = st.session_state["daftar_pengeluaran"]
    pengaturan: dict[str, Any] = st.session_state["pengaturan"]

    st.subheader("Hitung patungan penghuni kos", icon=":material/group:")
    if not daftar:
        st.info(
            "Belum ada pengeluaran untuk dibagi rata. Tambahkan pengeluaran terlebih dahulu.",
            icon=":material/info:",
        )
        return

    with st.container(border=True):
        col_cakupan, col_penghuni = st.columns([2, 1], vertical_alignment="bottom")
        with col_cakupan:
            cakupan = (
                st.segmented_control(
                    "Tagihan yang ikut patungan",
                    options=["Bulan ini", "Semua pengeluaran", "Pilih transaksi"],
                    default="Bulan ini",
                    key="patungan_cakupan",
                )
                or "Bulan ini"
            )
        with col_penghuni:
            jumlah_penghuni = int(
                st.number_input(
                    "Jumlah penghuni kos",
                    min_value=1,
                    max_value=100,
                    value=int(pengaturan.get("jumlah_penghuni", 4)),
                    step=1,
                    format="%d",
                    key="patungan_jumlah_penghuni",
                )
            )
            if jumlah_penghuni != pengaturan.get("jumlah_penghuni"):
                pengaturan["jumlah_penghuni"] = jumlah_penghuni
                _simpan_perubahan()

        item_patungan: list[Transaksi]
        if cakupan == "Bulan ini":
            _, item_patungan = rekap_bulanan(daftar, tanggal_acuan=date.today())
            nama_patungan = f"Patungan Kos {format_bulan_tahun(date.today().month, date.today().year)}"
        elif cakupan == "Semua pengeluaran":
            item_patungan = list(daftar)
            nama_patungan = "Patungan Seluruh Pengeluaran Kos"
        else:
            peta_item = {
                f"{item.nama} ({item.tanggal.strftime('%d/%m/%Y')} - {format_rupiah(item.nominal)})": item
                for item in daftar
            }
            pilihan = st.multiselect(
                "Pilih transaksi yang akan dipatung",
                options=list(peta_item.keys()),
                default=list(peta_item.keys()),
                key="patungan_pilih_item",
            )
            item_patungan = [peta_item[label] for label in pilihan]
            nama_patungan = "Patungan Transaksi Terpilih"

    hasil = hitung_patungan(
        item_patungan,
        jumlah_penghuni=jumlah_penghuni,
        nama_patungan=nama_patungan,
        tanggal_patungan=date.today(),
    )

    col_p1, col_p2, col_p3 = st.columns(3)
    col_p1.metric(
        "Total tagihan (hitung rekursif)",
        format_rupiah(hasil["total"]),
        border=True,
        height="stretch",
    )
    col_p2.metric(
        "Bagian tiap penghuni",
        format_rupiah(hasil["bagian_bulat"]),
        border=True,
        height="stretch",
    )
    col_p3.metric(
        "Jumlah penghuni",
        f"{hasil['jumlah_penghuni']} orang",
        border=True,
        height="stretch",
    )

    if hasil["total"] <= 0:
        st.info("Total tagihan pada cakupan ini masih Rp 0.", icon=":material/info:")
        return

    if hasil["sisa_pembulatan"] > 0:
        st.caption(
            f"Pembagian rata tepat: {format_rupiah(hasil['bagian_rata'])}. "
            f"Terdapat selisih pembulatan {format_rupiah(hasil['sisa_pembulatan'])} "
            f"untuk {hasil['jumlah_item']} transaksi."
        )
    else:
        st.caption(f"Dihitung dari {hasil['jumlah_item']} transaksi dan terbagi habis merata.")

    rincian_teks = "\n".join(
        f"- {item.nama} ({item.tanggal.strftime('%d/%m')}): {format_rupiah(item.nominal)}"
        for item in item_patungan
    )
    pesan_wa = (
        f"Rekap {hasil['nama']}\n"
        f"{rincian_teks}\n"
        f"Total: {format_rupiah(hasil['total'])}\n"
        f"Patungan ({hasil['jumlah_penghuni']} penghuni): "
        f"{format_rupiah(hasil['bagian_bulat'])} / orang"
    )
    with st.expander("Salin pesan rekap untuk grup WhatsApp kos", icon=":material/share:"):
        st.code(pesan_wa, language=None)


def _tampilkan_ringkasan_pengingat_tab(status_pengingat: dict[str, Any]) -> None:
    """Menampilkan panel status pengingat dan progres anggaran bulanan di tab Pengingat."""
    st.subheader("Status pengingat dan anggaran", icon=":material/notifications_active:")

    col1, col2 = st.columns(2)
    with col1:
        with st.container(border=True, height="stretch"):
            st.markdown("**Pengingat pengecekan bulanan**")
            st.table(
                {
                    "Bulan aktif": status_pengingat["label_bulan_ini"],
                    "Tanggal pengingat": f"Setiap tanggal {status_pengingat['tanggal_pengingat']}",
                    "Status bulan ini": (
                        ":green-badge[Sudah dicek]"
                        if status_pengingat["sudah_dicek"]
                        else ":orange-badge[Belum dicek]"
                    ),
                    f"Total {status_pengingat['label_bulan_lalu']}": format_rupiah(
                        status_pengingat["total_bulan_lalu"]
                    ),
                },
                border="horizontal",
                alt="Ringkasan status pengecekan pengingat bulanan",
            )
            if status_pengingat["sudah_dicek"]:
                if st.button(
                    "Buka kembali pengingat bulan ini",
                    icon=":material/refresh:",
                    key="btn_reset_cek_bulan",
                ):
                    st.session_state["pengaturan"]["bulan_terakhir_dicek"] = None
                    _simpan_perubahan()
                    st.rerun()

    with col2:
        with st.container(border=True, height="stretch"):
            st.markdown("**Pemantauan batas pengeluaran bulan ini**")
            batas = status_pengingat["batas_pengeluaran"]
            total_ini = status_pengingat["total_bulan_ini"]
            if batas > 0:
                rasio = min(1.0, float(total_ini) / float(batas))
                st.metric(
                    f"Terpakai ({status_pengingat['label_bulan_ini']})",
                    format_rupiah(total_ini),
                    delta=f"Batas: {format_rupiah(batas)}",
                    delta_color="off",
                    delta_arrow="off",
                )
                st.progress(
                    rasio,
                    text=f"{status_pengingat['persentase_batas']:.1f}% dari anggaran bulanan",
                )
            else:
                st.info(
                    "Batas pengeluaran bulanan belum diaktifkan. Atur nilainya di sidebar.",
                    icon=":material/info:",
                )


def main() -> None:
    """Titik masuk utama aplikasi Streamlit Anak Kos Hemat."""
    st.set_page_config(
        page_title="Anak Kos Hemat",
        page_icon=":material/savings:",
        layout="wide",
    )
    _inisialisasi_session_state()

    pengguna = st.session_state.get("pengguna_aktif")
    if pengguna is None:
        tampilkan_halaman_login()
        st.stop()

    _tampilkan_sidebar()

    st.title("Anak Kos Hemat", anchor=False)
    st.caption(
        f"Catatan pribadi @{pengguna['username']} ({pengguna['nama_lengkap']}) — "
        "Pencatat iuran listrik, air, dan patungan kos"
    )

    status_pengingat = tampilkan_pengingat()

    daftar: list[Transaksi] = st.session_state["daftar_pengeluaran"]
    pengaturan: dict[str, Any] = st.session_state["pengaturan"]
    total_semua = hitung_total_rekursif(daftar)
    total_ini = status_pengingat["total_bulan_ini"]
    total_lalu = status_pengingat["total_bulan_lalu"]
    selisih_bulan = total_ini - total_lalu

    _, item_bulan_ini = rekap_bulanan(daftar, tanggal_acuan=date.today())
    patungan_bulan_ini = hitung_patungan(
        item_bulan_ini,
        jumlah_penghuni=int(pengaturan.get("jumlah_penghuni", 4)),
    )
    jumlah_berulang = sum(1 for item in daftar if isinstance(item, PengeluaranBerulang))

    kpi1, kpi2, kpi3, kpi4 = st.columns(4)
    kpi1.metric(
        "Total semua pengeluaran",
        format_rupiah(total_semua),
        delta=f"{len(daftar)} catatan",
        delta_color="off",
        delta_arrow="off",
        border=True,
        height="stretch",
    )
    if total_lalu > 0:
        delta_bulan: int | str = (
            0 if selisih_bulan == 0 else format_rupiah(selisih_bulan)
        )
        kpi2.metric(
            f"Bulan {status_pengingat['label_bulan_ini']}",
            format_rupiah(total_ini),
            delta=delta_bulan,
            delta_color="inverse",
            delta_description="vs bulan lalu",
            border=True,
            height="stretch",
        )
    else:
        kpi2.metric(
            f"Bulan {status_pengingat['label_bulan_ini']}",
            format_rupiah(total_ini),
            delta=f"{status_pengingat['jumlah_item_bulan_ini']} transaksi",
            delta_color="off",
            delta_arrow="off",
            border=True,
            height="stretch",
        )
    kpi3.metric(
        "Tagihan berulang",
        f"{jumlah_berulang} rutin",
        delta=f"{len(daftar) - jumlah_berulang} sekali bayar",
        delta_color="off",
        delta_arrow="off",
        border=True,
        height="stretch",
    )
    kpi4.metric(
        f"Patungan bulan ini ({patungan_bulan_ini['jumlah_penghuni']} org)",
        format_rupiah(patungan_bulan_ini["bagian_bulat"]),
        delta="Per penghuni",
        delta_color="off",
        delta_arrow="off",
        border=True,
        height="stretch",
    )

    tab_catat, tab_rekap, tab_patungan, tab_pengingat = st.tabs(
        [
            ":material/receipt_long: Catat & daftar",
            ":material/bar_chart: Rekap pengeluaran",
            ":material/group: Hitung patungan",
            ":material/notifications_active: Pengingat",
        ]
    )

    with tab_catat:
        col_form, col_tabel = st.columns([1, 1.65], gap="medium")
        with col_form:
            tampilkan_form_input()
        with col_tabel:
            tampilkan_tabel_pengeluaran()

    with tab_rekap:
        tampilkan_rekap()

    with tab_patungan:
        tampilkan_patungan()

    with tab_pengingat:
        _tampilkan_ringkasan_pengingat_tab(status_pengingat)


main()
