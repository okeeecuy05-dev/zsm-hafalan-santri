import uuid
from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Query, Response
from starlette.concurrency import run_in_threadpool

from app.api.deps import DbSession, PenilaiUser, tentukan_ustadz_id
from app.services import akses, export_service

router = APIRouter(prefix="/export", tags=["export"])

TIPE_MEDIA = {
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "csv": "text/csv; charset=utf-8",
}


@router.get("/hafalan")
async def unduh_laporan_hafalan(
    user: PenilaiUser,
    db: DbSession,
    dari: date,
    sampai: date,
    fmt: Annotated[Literal["xlsx", "csv"], Query(alias="format")] = "xlsx",
    ustadz_id: uuid.UUID | None = None,
    halaqah_id: uuid.UUID | None = None,
    santri_id: uuid.UUID | None = None,
    q: Annotated[str | None, Query(max_length=100)] = None,
) -> Response:
    """Unduh laporan hafalan untuk analisis.

    XLSX: sheet Ringkasan, Rincian Setoran, Harian, Info. CSV: rincian setoran saja.
    Ustadz hanya mendapat santri halaqahnya; admin mendapat semua (atau sesuai filter).
    """
    nama_berkas_santri = ""
    cakupan = "Semua santri yang dapat Anda akses"
    if santri_id is not None:
        santri = await akses.pastikan_akses_santri(db, user, santri_id)
        nama_berkas_santri = f"_{export_service.slug(santri.nama_lengkap)}"
        cakupan = f"Satu santri: {santri.nama_lengkap}"
    elif halaqah_id is not None or (q and q.strip()):
        cakupan = "Terfilter" + (f" halaqah {halaqah_id}" if halaqah_id else "") + (f", nama memuat '{q.strip()}'" if q and q.strip() else "")

    laporan = await export_service.bangun_laporan(
        db,
        pembuat=user,
        ustadz_id=tentukan_ustadz_id(user, ustadz_id),
        halaqah_id=halaqah_id,
        santri_id=santri_id,
        q=q,
        dari=dari,
        sampai=sampai,
        cakupan=cakupan,
    )
    isi = await run_in_threadpool(
        export_service.buat_xlsx if fmt == "xlsx" else export_service.buat_csv, laporan
    )
    nama_berkas = f"laporan-hafalan{nama_berkas_santri}_{laporan.dari}_sd_{laporan.sampai}.{fmt}"
    return Response(
        content=isi,
        media_type=TIPE_MEDIA[fmt],
        headers={
            "Content-Disposition": f'attachment; filename="{nama_berkas}"',
            "Cache-Control": "no-store",
        },
    )
