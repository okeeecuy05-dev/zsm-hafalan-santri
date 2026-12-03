import csv
import io
import uuid
from datetime import date, datetime, timedelta

import pytest
from openpyxl import load_workbook

from app.core.quran_meta import AYAT_PER_SURAH, NAMA_SURAH, ke_indeks
from app.models.enums import StatusSetoran, TipeSesi
from app.services.analytics_service import LogZiadah
from app.services.export_service import (
    KOLOM_RINCIAN,
    KOLOM_RINGKASAN,
    Laporan,
    LogPeriode,
    buat_csv,
    buat_xlsx,
    hitung_ringkasan_periode,
    jumlah_ayat,
    peta_harian,
    slug,
)
from app.services.santri_query import SantriRow

Z, S, M = TipeSesi.ZIADAH, TipeSesi.SABQI, TipeSesi.MURAJAAH
P, V = StatusSetoran.PENDING, StatusSetoran.VERIFIED
DARI, SAMPAI = date(2026, 10, 10), date(2026, 11, 8)  # 30 hari

AHMAD = SantriRow(uuid.uuid4(), "Ahmad Fauzi", uuid.uuid4(), "Halaqah Al-Fatih")
BUDI = SantriRow(uuid.uuid4(), "Budi", None, None)


def log(santri, hari_ke: int, sesi, status=V, s1=2, a1=1, s2=2, a2=10, rating=None, catatan=None):
    return LogPeriode(santri.id, DARI + timedelta(days=hari_ke), sesi, status, s1, a1, s2, a2, rating, catatan)


def test_nama_surah_lengkap_dan_bertepatan_dengan_jumlah_ayat():
    assert len(NAMA_SURAH) == len(AYAT_PER_SURAH) == 114
    assert (NAMA_SURAH[0], NAMA_SURAH[1], NAMA_SURAH[112], NAMA_SURAH[113]) == ("Al-Fatihah", "Al-Baqarah", "Al-Falaq", "An-Nas")


def test_jumlah_ayat_satu_dan_lintas_surah():
    assert jumlah_ayat(log(AHMAD, 0, Z, s1=2, a1=1, s2=2, a2=10)) == 10
    assert jumlah_ayat(log(AHMAD, 0, Z, s1=1, a1=1, s2=1, a2=1)) == 1
    assert jumlah_ayat(log(AHMAD, 0, Z, s1=1, a1=6, s2=2, a2=3)) == 2 + 3  # Al-Fatihah 6-7, Al-Baqarah 1-3


def test_ringkasan_periode():
    logs = [
        log(AHMAD, 0, Z, V, rating=4),
        log(AHMAD, 0, S, P),
        log(AHMAD, 0, M, P),  # hari 0 lengkap
        log(AHMAD, 1, Z, V, rating=5, s1=2, a1=11, s2=2, a2=20),
        log(AHMAD, 1, S, V, rating=3),  # hari 1 sebagian
    ]
    ziadah = [
        LogZiadah(DARI, ke_indeks(2, 1), ke_indeks(2, 10)),
        LogZiadah(DARI + timedelta(days=1), ke_indeks(2, 11), ke_indeks(2, 20)),
        LogZiadah(DARI - timedelta(days=5), ke_indeks(1, 1), ke_indeks(1, 7)),  # sebelum periode
    ]
    r = hitung_ringkasan_periode(AHMAD, logs, ziadah, 30, 100, DARI, SAMPAI)
    assert r.hari_periode == 30
    assert (r.hari_aktif, r.hari_lengkap) == (2, 1)
    assert (r.n_ziadah, r.n_sabqi, r.n_murajaah) == (2, 2, 1)
    assert (r.n_terverifikasi, r.n_menunggu) == (3, 2)
    assert r.rating_rata == 4.0  # (4+5+3)/3
    assert r.ayat_baru == 20  # 2:1-20; Al-Fatihah sebelum periode tidak dihitung
    assert r.ayat_per_hari == round(20 / 30, 2)
    assert r.analitik.hafalan_awal_ayat == 100
    assert r.analitik.total_hafal_ayat == 100 + 27  # 7 (sebelum periode) + 20


def test_ringkasan_tanpa_setoran():
    r = hitung_ringkasan_periode(BUDI, [], [], 30, 0, DARI, SAMPAI)
    assert (r.hari_aktif, r.hari_lengkap, r.ayat_baru, r.ayat_per_hari) == (0, 0, 0, 0.0)
    assert r.rating_rata is None
    assert r.analitik.status_prediksi.value == "belum_ada_data"


def test_ayat_yang_sudah_ada_sebelum_periode_tidak_dihitung_baru():
    ziadah = [LogZiadah(DARI - timedelta(days=3), 1, 50), LogZiadah(DARI + timedelta(days=2), 41, 70)]
    r = hitung_ringkasan_periode(AHMAD, [], ziadah, 30, 0, DARI, SAMPAI)
    assert r.ayat_baru == 20  # 41-50 sudah ada sebelumnya


def test_peta_harian_menghitung_sesi_berbeda():
    logs = [log(AHMAD, 0, Z), log(AHMAD, 0, Z), log(AHMAD, 0, S), log(BUDI, 3, M)]
    p = peta_harian(logs)
    assert p[AHMAD.id][DARI] == 2  # dua Ziadah + satu Sabqi = 2 sesi berbeda
    assert p[BUDI.id][DARI + timedelta(days=3)] == 1


def laporan_contoh(catatan: str | None = "Perbaiki mad") -> Laporan:
    logs = [
        log(AHMAD, 0, Z, V, rating=5, catatan=catatan),
        log(AHMAD, 0, S, P),
        log(AHMAD, 2, Z, V, rating=4, s1=1, a1=6, s2=2, a2=3),
        log(BUDI, 1, M, P),
    ]
    logs.sort(key=lambda l: l.tanggal)
    ziadah_a = [LogZiadah(l.tanggal, ke_indeks(l.surah_awal, l.ayat_awal), ke_indeks(l.surah_akhir, l.ayat_akhir)) for l in logs if l.santri_id == AHMAD.id and l.sesi == Z]
    return Laporan(
        dari=DARI,
        sampai=SAMPAI,
        dibuat_pada=datetime(2026, 11, 9, 8, 30),
        dibuat_oleh="Ustadz Uji",
        cakupan="Semua santri",
        catatan=["Tanggal akhir dibatasi sampai hari ini (2026-11-08)."],
        ringkasan=[
            hitung_ringkasan_periode(AHMAD, [l for l in logs if l.santri_id == AHMAD.id], ziadah_a, 30, 0, DARI, SAMPAI),
            hitung_ringkasan_periode(BUDI, [l for l in logs if l.santri_id == BUDI.id], [], 30, 0, DARI, SAMPAI),
        ],
        logs=logs,
    )


def test_xlsx_struktur_dan_isi():
    wb = load_workbook(io.BytesIO(buat_xlsx(laporan_contoh())))
    assert wb.sheetnames == ["Ringkasan", "Rincian Setoran", "Harian", "Info"]

    r = wb["Ringkasan"]
    assert [c.value for c in r[1]] == [k for k, _ in KOLOM_RINGKASAN]
    assert r.max_row == 3
    kolom = {k: i for i, (k, _) in enumerate(KOLOM_RINGKASAN)}
    ahmad = [c.value for c in r[2]]
    assert ahmad[kolom["Santri"]] == "Ahmad Fauzi" and ahmad[kolom["Halaqah"]] == "Halaqah Al-Fatih"
    assert ahmad[kolom["Hari dalam periode"]] == 30
    assert ahmad[kolom["Setoran Ziadah"]] == 2 and ahmad[kolom["Menunggu validasi"]] == 1
    assert ahmad[kolom["Ayat baru (Ziadah terverifikasi)"]] == 12  # unik: 2:1-10 (10) + 1:6-7 (2); 2:1-3 tumpang tindih
    assert ahmad[kolom["Rata-rata nilai (1-5)"]] == 4.5
    budi = [c.value for c in r[3]]
    assert budi[kolom["Halaqah"]] in ("", None) and budi[kolom["Status prediksi"]] == "Belum ada data"

    d = wb["Rincian Setoran"]
    assert [c.value for c in d[1]] == [k for k, _ in KOLOM_RINCIAN]
    assert d.max_row == 1 + 4
    k2 = {k: i for i, (k, _) in enumerate(KOLOM_RINCIAN)}
    baris = [c.value for c in d[2]]
    assert baris[k2["Santri"]] == "Ahmad Fauzi" and baris[k2["Sesi"]] == "Ziadah"
    assert baris[k2["Dari surah"]] == "Al-Baqarah" and baris[k2["Jumlah ayat"]] == 10
    assert baris[k2["Status"]] == "Terverifikasi" and baris[k2["Penilaian"]] == "Mutqin"
    assert baris[k2["Catatan ustadz"]] == "Perbaiki mad"
    assert isinstance(baris[k2["Tanggal"]], datetime) and baris[k2["Tanggal"]].date() == DARI
    lintas = [c.value for c in d[5]]  # baris terakhir (hari ke-2): Al-Fatihah 6 -> Al-Baqarah 3
    assert lintas[k2["Dari surah"]] == "Al-Fatihah" and lintas[k2["Sampai surah"]] == "Al-Baqarah"
    assert lintas[k2["Jumlah ayat"]] == 5

    h = wb["Harian"]
    assert h.max_column == 2 + 30 + 1 and h.max_row == 3
    assert h.cell(row=1, column=1).value == "Santri" and h.cell(row=1, column=h.max_column).value == "Hari lengkap"
    assert h.cell(row=2, column=3).value == 2  # Ahmad hari 0: Ziadah + Sabqi
    assert h.cell(row=2, column=4).value == 0
    assert h.cell(row=2, column=3).fill.fgColor.rgb.endswith("FFEB9C")  # kuning
    assert h.cell(row=2, column=4).fill.fgColor.rgb.endswith("FFC7CE")  # merah
    assert h.cell(row=3, column=4).value == 1  # Budi hari 1

    info = {row[0].value: row[1].value for row in wb["Info"].iter_rows() if row[0].value}
    assert "2026-10-10 s.d. 2026-11-08 (30 hari)" == info["Periode"]
    assert info["Dibuat oleh"] == "Ustadz Uji" and info["Jumlah setoran"] == "4"


def test_xlsx_tidak_menganggap_teks_sebagai_rumus():
    berbahaya = "=HYPERLINK(\"http://jahat.example\",\"klik\")"
    wb = load_workbook(io.BytesIO(buat_xlsx(laporan_contoh(catatan=berbahaya))))
    sel = wb["Rincian Setoran"].cell(row=2, column=len(KOLOM_RINCIAN))
    assert sel.value == berbahaya and sel.data_type == "s"


def test_csv_isi_bom_dan_injection():
    data = buat_csv(laporan_contoh(catatan="=1+1"))
    assert data.startswith(b"\xef\xbb\xbf")
    baris = list(csv.reader(io.StringIO(data.decode("utf-8-sig"))))
    assert baris[0] == [k for k, _ in KOLOM_RINCIAN]
    assert len(baris) == 5
    k2 = {k: i for i, (k, _) in enumerate(KOLOM_RINCIAN)}
    assert baris[1][k2["Tanggal"]] == "2026-10-10" and baris[1][k2["Hari"]] == "Sabtu"
    assert baris[1][k2["Catatan ustadz"]] == "'=1+1"  # dinetralkan untuk Excel
    assert baris[1][k2["Jumlah ayat"]] == "10" and baris[1][k2["Nilai (1-5)"]] == "5"
    assert baris[2][k2["Nilai (1-5)"]] == ""  # belum dinilai


def test_laporan_kosong_tetap_valid():
    kosong = Laporan(dari=DARI, sampai=SAMPAI, dibuat_pada=datetime(2026, 11, 9), dibuat_oleh="X", cakupan="Tidak ada")
    wb = load_workbook(io.BytesIO(buat_xlsx(kosong)))
    assert wb["Ringkasan"].max_row == 1 and wb["Rincian Setoran"].max_row == 1
    assert len(list(csv.reader(io.StringIO(buat_csv(kosong).decode("utf-8-sig"))))) == 1


def test_slug():
    assert slug("Ahmad Fauzi") == "ahmad-fauzi"
    assert slug("Ali 'Imran  Bin Zaid!") == "ali-imran-bin-zaid"
    assert slug("###") == "santri"
