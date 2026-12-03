"""Laporan hafalan untuk analisis: ringkasan per santri, rincian setoran, dan peta harian.

Metrik periode (dari..sampai, inklusif):
- Hari ada setoran / Hari ZSM lengkap : hari dengan >=1 setoran / dengan Ziadah+Sabqi+Muraja'ah (status apa pun).
- Ayat baru                           : ayat yang untuk pertama kalinya disetor sebagai Ziadah TERVERIFIKASI pada periode.
- Total hafalan, progres, estimasi    : kondisi pada tanggal akhir periode (hafalan awal + Ziadah terverifikasi s.d. tanggal itu).
"""
import csv
import io
import re
import uuid
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import NamedTuple
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.quran_meta import NAMA_SURAH, ke_indeks
from app.core.waktu import hari_ini
from app.models.enums import StatusSetoran, TipeSesi
from app.models.setoran_log import SetoranLog
from app.models.user import User
from app.schemas.analytics import AnalitikSantri, StatusPrediksi
from app.services import analytics_service
from app.services.analytics_service import LogZiadah
from app.services.santri_query import SantriRow, cari_santri
from app.services.streak_service import SESI_LENGKAP, URUTAN_SESI

MAKS_HARI_LAPORAN = 366

LABEL_SESI = {TipeSesi.ZIADAH: "Ziadah", TipeSesi.SABQI: "Sabqi", TipeSesi.MURAJAAH: "Muraja'ah"}
LABEL_STATUS = {StatusSetoran.PENDING: "Menunggu", StatusSetoran.VERIFIED: "Terverifikasi"}
LABEL_RATING = {1: "Perlu diulang", 2: "Kurang lancar", 3: "Cukup", 4: "Lancar", 5: "Mutqin"}
LABEL_PREDIKSI = {
    StatusPrediksi.TERPREDIKSI: "Terprediksi",
    StatusPrediksi.TERCAPAI: "Target tercapai",
    StatusPrediksi.BELUM_ADA_DATA: "Belum ada data",
    StatusPrediksi.TIDAK_AKTIF: "Tidak aktif",
    StatusPrediksi.TERLALU_JAUH: "Terlalu jauh",
}
NAMA_HARI = ("Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu")

KOLOM_RINGKASAN: tuple[tuple[str, int], ...] = (
    ("Santri", 26),
    ("Halaqah", 20),
    ("Hari dalam periode", 12),
    ("Hari ada setoran", 12),
    ("Hari ZSM lengkap", 12),
    ("Setoran Ziadah", 11),
    ("Setoran Sabqi", 11),
    ("Setoran Muraja'ah", 12),
    ("Terverifikasi", 13),
    ("Menunggu validasi", 12),
    ("Rata-rata nilai (1-5)", 12),
    ("Ayat baru (Ziadah terverifikasi)", 16),
    ("Ayat baru per hari", 12),
    ("Total hafalan (ayat)", 13),
    ("Setara juz", 10),
    ("Target (juz)", 10),
    ("Progres target (%)", 12),
    ("Estimasi khatam", 14),
    ("Status prediksi", 16),
    ("Melambat", 10),
)

KOLOM_RINCIAN: tuple[tuple[str, int], ...] = (
    ("Tanggal", 12),
    ("Hari", 9),
    ("Santri", 26),
    ("Halaqah", 20),
    ("Sesi", 11),
    ("Dari surah", 16),
    ("Dari ayat", 9),
    ("Sampai surah", 16),
    ("Sampai ayat", 10),
    ("Jumlah ayat", 11),
    ("Status", 14),
    ("Nilai (1-5)", 10),
    ("Penilaian", 14),
    ("Catatan ustadz", 40),
)


class LogPeriode(NamedTuple):
    santri_id: uuid.UUID
    tanggal: date
    sesi: TipeSesi
    status: StatusSetoran
    surah_awal: int
    ayat_awal: int
    surah_akhir: int
    ayat_akhir: int
    rating: int | None
    catatan: str | None


@dataclass
class RingkasanPeriode:
    santri: SantriRow
    hari_periode: int
    hari_aktif: int
    hari_lengkap: int
    n_ziadah: int
    n_sabqi: int
    n_murajaah: int
    n_terverifikasi: int
    n_menunggu: int
    rating_rata: float | None
    ayat_baru: int
    ayat_per_hari: float
    analitik: AnalitikSantri


@dataclass
class Laporan:
    dari: date
    sampai: date
    dibuat_pada: datetime
    dibuat_oleh: str
    cakupan: str
    catatan: list[str] = field(default_factory=list)
    ringkasan: list[RingkasanPeriode] = field(default_factory=list)
    logs: list[LogPeriode] = field(default_factory=list)

    @property
    def nama_santri(self) -> dict[uuid.UUID, SantriRow]:
        return {r.santri.id: r.santri for r in self.ringkasan}


def jumlah_ayat(l: LogPeriode) -> int:
    return ke_indeks(l.surah_akhir, l.ayat_akhir) - ke_indeks(l.surah_awal, l.ayat_awal) + 1


# ---------- perhitungan murni ----------
def hitung_ringkasan_periode(
    santri: SantriRow,
    logs: Sequence[LogPeriode],
    ziadah_verifikasi: Sequence[LogZiadah],
    target_juz: int,
    hafalan_awal: int,
    dari: date,
    sampai: date,
) -> RingkasanPeriode:
    """`logs`: setoran santri pada periode (semua status). `ziadah_verifikasi`: Ziadah terverifikasi s.d. `sampai`."""
    per_hari: dict[date, set[TipeSesi]] = defaultdict(set)
    for l in logs:
        per_hari[l.tanggal].add(l.sesi)
    hari_periode = (sampai - dari).days + 1
    nilai = [l.rating for l in logs if l.rating is not None]
    baru = analytics_service.ayat_baru(ziadah_verifikasi, dari, sampai)
    return RingkasanPeriode(
        santri=santri,
        hari_periode=hari_periode,
        hari_aktif=len(per_hari),
        hari_lengkap=sum(1 for s in per_hari.values() if s >= SESI_LENGKAP),
        n_ziadah=sum(1 for l in logs if l.sesi == TipeSesi.ZIADAH),
        n_sabqi=sum(1 for l in logs if l.sesi == TipeSesi.SABQI),
        n_murajaah=sum(1 for l in logs if l.sesi == TipeSesi.MURAJAAH),
        n_terverifikasi=sum(1 for l in logs if l.status == StatusSetoran.VERIFIED),
        n_menunggu=sum(1 for l in logs if l.status == StatusSetoran.PENDING),
        rating_rata=round(sum(nilai) / len(nilai), 2) if nilai else None,
        ayat_baru=baru,
        ayat_per_hari=round(baru / hari_periode, 2),
        analitik=analytics_service.hitung_analitik(ziadah_verifikasi, hafalan_awal, target_juz, sampai),
    )


def peta_harian(logs: Sequence[LogPeriode]) -> dict[uuid.UUID, dict[date, int]]:
    """santri_id -> tanggal -> jumlah sesi berbeda (0-3) pada hari itu."""
    sesi: dict[uuid.UUID, dict[date, set[TipeSesi]]] = defaultdict(lambda: defaultdict(set))
    for l in logs:
        sesi[l.santri_id][l.tanggal].add(l.sesi)
    return {sid: {tgl: len(s) for tgl, s in hari.items()} for sid, hari in sesi.items()}


# ---------- pengambilan data ----------
def _cek_periode(dari: date, sampai: date) -> tuple[date, list[str]]:
    hari = hari_ini()
    catatan: list[str] = []
    efektif = min(sampai, hari)
    if sampai > hari:
        catatan.append(f"Tanggal akhir dibatasi sampai hari ini ({hari.isoformat()}).")
    if dari > efektif:
        raise HTTPException(422, "Tanggal awal tidak boleh setelah tanggal akhir (maksimal hari ini).")
    if (efektif - dari).days + 1 > MAKS_HARI_LAPORAN:
        raise HTTPException(422, f"Periode laporan maksimal {MAKS_HARI_LAPORAN} hari.")
    return efektif, catatan


async def bangun_laporan(
    db: AsyncSession,
    pembuat: User,
    ustadz_id: uuid.UUID | None,
    halaqah_id: uuid.UUID | None,
    santri_id: uuid.UUID | None,
    q: str | None,
    dari: date,
    sampai: date,
    cakupan: str,
) -> Laporan:
    sampai_efektif, catatan = _cek_periode(dari, sampai)
    santri = await cari_santri(db, ustadz_id, halaqah_id, q)
    if santri_id is not None:
        santri = [s for s in santri if s.id == santri_id]
    santri.sort(key=lambda s: ((s.nama_halaqah or "~").casefold(), s.nama_lengkap.casefold()))
    ids = [s.id for s in santri]

    logs_per_santri: dict[uuid.UUID, list[LogPeriode]] = defaultdict(list)
    if ids:
        hasil = await db.execute(
            select(
                SetoranLog.santri_id,
                SetoranLog.tanggal,
                SetoranLog.tipe_sesi,
                SetoranLog.status,
                SetoranLog.surah_awal,
                SetoranLog.ayat_awal,
                SetoranLog.surah_akhir,
                SetoranLog.ayat_akhir,
                SetoranLog.rating,
                SetoranLog.catatan_ustadz,
            ).where(
                SetoranLog.santri_id.in_(ids),
                SetoranLog.tanggal >= dari,
                SetoranLog.tanggal <= sampai_efektif,
            )
        )
        for r in hasil.all():
            logs_per_santri[r.santri_id].append(LogPeriode(*r))

    ziadah_map = await analytics_service.muat_log_ziadah(db, ids, sampai_efektif)
    profil_map = await analytics_service.muat_profil_map(db, ids)

    ringkasan: list[RingkasanPeriode] = []
    for s in santri:
        target, awal = profil_map.get(s.id, (30, 0))
        ringkasan.append(
            hitung_ringkasan_periode(
                s, logs_per_santri.get(s.id, []), ziadah_map.get(s.id, []), target, awal, dari, sampai_efektif
            )
        )

    urut_sesi = {sesi: i for i, sesi in enumerate(URUTAN_SESI)}
    nama = {s.id: s.nama_lengkap.casefold() for s in santri}
    semua_log = [l for daftar in logs_per_santri.values() for l in daftar]
    semua_log.sort(key=lambda l: (l.tanggal, nama.get(l.santri_id, ""), urut_sesi[l.sesi]))

    return Laporan(
        dari=dari,
        sampai=sampai_efektif,
        dibuat_pada=datetime.now(ZoneInfo(settings.timezone)),
        dibuat_oleh=pembuat.nama_lengkap,
        cakupan=cakupan,
        catatan=catatan,
        ringkasan=ringkasan,
        logs=semua_log,
    )


# ---------- penulisan berkas ----------
_FORMULA = ("=", "+", "-", "@", "\t", "\r")
_WARNA_HEADER = PatternFill("solid", fgColor="047857")
_HIJAU = PatternFill("solid", fgColor="C6EFCE")
_KUNING = PatternFill("solid", fgColor="FFEB9C")
_MERAH = PatternFill("solid", fgColor="FFC7CE")


def _nama_surah(nomor: int) -> str:
    return NAMA_SURAH[nomor - 1]


def _teks(ws, baris: int, kolom: int, nilai: str | None):
    """Tulis teks apa adanya; tidak pernah dianggap rumus Excel (mencegah formula injection)."""
    sel = ws.cell(row=baris, column=kolom)
    if nilai is None:
        return sel
    sel.value = nilai
    sel.data_type = "s"
    return sel


def _aman_csv(nilai: str | None) -> str:
    if not nilai:
        return ""
    return "'" + nilai if nilai[0] in _FORMULA else nilai


def _header(ws, kolom: Sequence[tuple[str, int]], baris: int = 1) -> None:
    for i, (judul, lebar) in enumerate(kolom, start=1):
        sel = ws.cell(row=baris, column=i, value=judul)
        sel.font = Font(bold=True, color="FFFFFF")
        sel.fill = _WARNA_HEADER
        sel.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        ws.column_dimensions[get_column_letter(i)].width = lebar
    ws.row_dimensions[baris].height = 42


def _baris_rincian(l: LogPeriode, santri: SantriRow) -> list[object]:
    return [
        l.tanggal,
        NAMA_HARI[l.tanggal.weekday()],
        santri.nama_lengkap,
        santri.nama_halaqah or "",
        LABEL_SESI[l.sesi],
        _nama_surah(l.surah_awal),
        l.ayat_awal,
        _nama_surah(l.surah_akhir),
        l.ayat_akhir,
        jumlah_ayat(l),
        LABEL_STATUS[l.status],
        l.rating,
        LABEL_RATING.get(l.rating, "") if l.rating else "",
        l.catatan or "",
    ]


def buat_xlsx(lap: Laporan) -> bytes:
    wb = Workbook()

    # --- Ringkasan ---
    ws = wb.active
    ws.title = "Ringkasan"
    _header(ws, KOLOM_RINGKASAN)
    for i, r in enumerate(lap.ringkasan, start=2):
        a = r.analitik
        nilai: list[object] = [
            r.santri.nama_lengkap,
            r.santri.nama_halaqah or "",
            r.hari_periode,
            r.hari_aktif,
            r.hari_lengkap,
            r.n_ziadah,
            r.n_sabqi,
            r.n_murajaah,
            r.n_terverifikasi,
            r.n_menunggu,
            r.rating_rata,
            r.ayat_baru,
            r.ayat_per_hari,
            a.total_hafal_ayat,
            a.juz_hafal,
            a.target_juz,
            a.persen_target,
            a.estimasi_khatam,
            LABEL_PREDIKSI[a.status_prediksi],
            "Ya" if a.melambat else "Tidak",
        ]
        for j, v in enumerate(nilai, start=1):
            if isinstance(v, str):
                _teks(ws, i, j, v)
            else:
                ws.cell(row=i, column=j, value=v)
        ws.cell(row=i, column=18).number_format = "mmm yyyy"
        for kol in (11, 13, 15, 17):
            ws.cell(row=i, column=kol).number_format = "0.0#"
    ws.freeze_panes = "B2"
    if lap.ringkasan:
        ws.auto_filter.ref = f"A1:{get_column_letter(len(KOLOM_RINGKASAN))}{len(lap.ringkasan) + 1}"

    # --- Rincian Setoran ---
    wr = wb.create_sheet("Rincian Setoran")
    _header(wr, KOLOM_RINCIAN)
    nama = lap.nama_santri
    for i, l in enumerate(lap.logs, start=2):
        for j, v in enumerate(_baris_rincian(l, nama[l.santri_id]), start=1):
            if isinstance(v, str):
                _teks(wr, i, j, v)
            else:
                wr.cell(row=i, column=j, value=v)
        wr.cell(row=i, column=1).number_format = "yyyy-mm-dd"
    wr.freeze_panes = "A2"
    if lap.logs:
        wr.auto_filter.ref = f"A1:{get_column_letter(len(KOLOM_RINCIAN))}{len(lap.logs) + 1}"

    # --- Harian (peta kehadiran: jumlah sesi per hari) ---
    wh = wb.create_sheet("Harian")
    tanggal = [lap.dari + timedelta(days=n) for n in range((lap.sampai - lap.dari).days + 1)]
    wh.cell(row=1, column=1, value="Santri")
    wh.cell(row=1, column=2, value="Halaqah")
    for k, tgl in enumerate(tanggal, start=3):
        sel = wh.cell(row=1, column=k, value=tgl)
        sel.number_format = "d mmm"
        wh.column_dimensions[get_column_letter(k)].width = 7
    kolom_total = len(tanggal) + 3
    wh.cell(row=1, column=kolom_total, value="Hari lengkap")
    for k in range(1, kolom_total + 1):
        sel = wh.cell(row=1, column=k)
        sel.font = Font(bold=True, color="FFFFFF")
        sel.fill = _WARNA_HEADER
        sel.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    wh.column_dimensions["A"].width = 26
    wh.column_dimensions["B"].width = 20
    wh.column_dimensions[get_column_letter(kolom_total)].width = 13
    peta = peta_harian(lap.logs)
    for i, r in enumerate(lap.ringkasan, start=2):
        _teks(wh, i, 1, r.santri.nama_lengkap)
        _teks(wh, i, 2, r.santri.nama_halaqah or "")
        hari = peta.get(r.santri.id, {})
        for k, tgl in enumerate(tanggal, start=3):
            n = hari.get(tgl, 0)
            sel = wh.cell(row=i, column=k, value=n)
            sel.alignment = Alignment(horizontal="center")
            sel.fill = _HIJAU if n >= 3 else _KUNING if n > 0 else _MERAH
        wh.cell(row=i, column=kolom_total, value=r.hari_lengkap).alignment = Alignment(horizontal="center")
    wh.freeze_panes = "C2"

    # --- Info ---
    wi = wb.create_sheet("Info")
    wi.column_dimensions["A"].width = 30
    wi.column_dimensions["B"].width = 100
    info: list[tuple[str, str]] = [
        ("Laporan", "Hafalan santri (ZSM Hafalan Santri)"),
        ("Periode", f"{lap.dari.isoformat()} s.d. {lap.sampai.isoformat()} ({(lap.sampai - lap.dari).days + 1} hari)"),
        ("Cakupan", lap.cakupan),
        ("Jumlah santri", str(len(lap.ringkasan))),
        ("Jumlah setoran", str(len(lap.logs))),
        ("Dibuat pada", lap.dibuat_pada.strftime("%Y-%m-%d %H:%M")),
        ("Dibuat oleh", lap.dibuat_oleh),
        *[("Catatan", c) for c in lap.catatan],
        ("", ""),
        ("PENJELASAN KOLOM", ""),
        ("Hari ada setoran", "Jumlah hari pada periode dengan minimal satu setoran (status apa pun)."),
        ("Hari ZSM lengkap", "Jumlah hari dengan Ziadah, Sabqi, dan Muraja'ah sekaligus (status apa pun)."),
        ("Terverifikasi / Menunggu", "Jumlah setoran pada periode yang sudah / belum divalidasi ustadz."),
        ("Rata-rata nilai", "Rata-rata nilai kelancaran (1-5) dari setoran yang sudah dinilai pada periode."),
        ("Ayat baru", "Ayat yang untuk pertama kalinya disetor sebagai Ziadah terverifikasi pada periode (ayat yang sama dihitung sekali)."),
        ("Total hafalan, progres, estimasi", "Kondisi pada tanggal akhir periode: hafalan awal + Ziadah terverifikasi sampai tanggal itu."),
        ("Target / Progres", "Target juz setara ceil(6236 x juz / 30) ayat; progres = total hafalan / target."),
        ("Estimasi khatam", "Tanggal akhir periode + sisa ayat / kecepatan rata-rata 30 hari terakhir (dipendekkan untuk santri baru)."),
        ("Melambat", "Kecepatan 7 hari terakhir turun lebih dari 50% dibanding 28 hari sebelumnya (riwayat minimal 14 hari)."),
        ("Sheet Harian", "Angka = jumlah sesi berbeda (0-3) pada hari itu. Hijau 3, kuning 1-2, merah 0."),
    ]
    for i, (k, v) in enumerate(info, start=1):
        _teks(wi, i, 1, k).font = Font(bold=True)
        _teks(wi, i, 2, v).alignment = Alignment(wrap_text=True, vertical="top")

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def buat_csv(lap: Laporan) -> bytes:
    """CSV rincian setoran (koma, UTF-8 dengan BOM). Untuk Python/R/Google Sheets; Excel lokal Indonesia lebih cocok XLSX."""
    keluar = io.StringIO()
    penulis = csv.writer(keluar, lineterminator="\r\n")
    penulis.writerow([judul for judul, _ in KOLOM_RINCIAN])
    nama = lap.nama_santri
    for l in lap.logs:
        baris = _baris_rincian(l, nama[l.santri_id])
        penulis.writerow(
            [
                v.isoformat() if isinstance(v, date) else _aman_csv(v) if isinstance(v, str) else ("" if v is None else v)
                for v in baris
            ]
        )
    return ("\ufeff" + keluar.getvalue()).encode("utf-8")


def slug(teks: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", teks.lower()).strip("-") or "santri"
