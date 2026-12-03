"use client";

import { Download, FileSpreadsheet, FileText } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { AksiButton } from "@/components/shared/aksi-button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { api } from "@/lib/api";
import {
  jumlahHari,
  keIso,
  namaBerkasLaporan,
  rentangPreset,
  type FormatLaporan,
  type PresetPeriode,
} from "@/lib/periode";
import { simpanBlob } from "@/lib/unduh";
import { cn } from "@/lib/utils";

export interface SantriTunggal {
  id: string;
  nama: string;
}

interface Props {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  halaqah: { id: string; nama_kelas: string }[];
  halaqahAwal?: string;
  qAwal?: string;
  /** Jika diisi, laporan hanya untuk santri ini (filter halaqah/nama diabaikan). */
  santri?: SantriTunggal | null;
}

const PRESET: ReadonlyArray<{ nilai: Exclude<PresetPeriode, "kustom">; label: string }> = [
  { nilai: "7hari", label: "7 hari terakhir" },
  { nilai: "30hari", label: "30 hari terakhir" },
  { nilai: "bulanIni", label: "Bulan ini" },
  { nilai: "bulanLalu", label: "Bulan lalu" },
];

const SELECT_CLASS =
  "h-10 w-full rounded-lg border border-input bg-background px-3 text-sm shadow-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-emerald-500";

function Isi({ onSelesai, halaqah, halaqahAwal, qAwal, santri }: Omit<Props, "open" | "onOpenChange"> & { onSelesai: () => void }) {
  const hariIni = keIso(new Date());
  const [preset, setPreset] = useState<PresetPeriode>("30hari");
  const [rentang, setRentang] = useState(() => rentangPreset("30hari", new Date()));
  const [format, setFormat] = useState<FormatLaporan>("xlsx");
  const [halaqahId, setHalaqahId] = useState(halaqahAwal ?? "");
  const [memuat, setMemuat] = useState(false);

  const jumlah = rentang.dari && rentang.sampai ? jumlahHari(rentang.dari, rentang.sampai) : 0;

  function pilihPreset(p: Exclude<PresetPeriode, "kustom">) {
    setPreset(p);
    setRentang(rentangPreset(p, new Date()));
  }

  function ubahTanggal(kunci: "dari" | "sampai", nilai: string) {
    setPreset("kustom");
    setRentang((r) => ({ ...r, [kunci]: nilai }));
  }

  async function unduh() {
    if (!rentang.dari || !rentang.sampai) {
      toast.error("Isi tanggal awal dan tanggal akhir.");
      return;
    }
    if (rentang.dari > rentang.sampai) {
      toast.error("Tanggal awal tidak boleh setelah tanggal akhir.");
      return;
    }
    if (jumlah > 366) {
      toast.error("Periode laporan maksimal 366 hari.");
      return;
    }
    const sampai = rentang.sampai > hariIni ? hariIni : rentang.sampai;
    setMemuat(true);
    try {
      const blob = await api.unduhLaporan({
        dari: rentang.dari,
        sampai,
        format,
        halaqahId: santri ? undefined : halaqahId || undefined,
        santriId: santri?.id,
        q: santri ? undefined : qAwal || undefined,
      });
      simpanBlob(blob, namaBerkasLaporan(rentang.dari, sampai, format, santri?.nama));
      toast.success("Laporan diunduh.");
      onSelesai();
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Gagal mengunduh laporan.");
    } finally {
      setMemuat(false);
    }
  }

  return (
    <>
      <DialogHeader>
        <DialogTitle>Unduh laporan hafalan</DialogTitle>
        <DialogDescription>
          Hasil setoran dan capaian santri untuk bahan analisis di Excel, Google Sheets, atau Python/R.
        </DialogDescription>
      </DialogHeader>

      <div className="space-y-4">
        <div className="space-y-1.5">
          <p className="text-sm font-medium">Periode</p>
          <div role="group" aria-label="Pilih periode" className="flex flex-wrap gap-2">
            {PRESET.map((p) => (
              <AksiButton
                key={p.nilai}
                varian={preset === p.nilai ? "primer" : "garis"}
                aria-pressed={preset === p.nilai}
                onClick={() => pilihPreset(p.nilai)}
              >
                {p.label}
              </AksiButton>
            ))}
          </div>
          <div className="grid grid-cols-2 gap-3 pt-1">
            <div className="space-y-1">
              <Label htmlFor="ekspor-dari" className="text-xs text-slate-600">Dari tanggal</Label>
              <Input id="ekspor-dari" type="date" value={rentang.dari} max={hariIni} onChange={(e) => ubahTanggal("dari", e.target.value)} />
            </div>
            <div className="space-y-1">
              <Label htmlFor="ekspor-sampai" className="text-xs text-slate-600">Sampai tanggal</Label>
              <Input id="ekspor-sampai" type="date" value={rentang.sampai} max={hariIni} onChange={(e) => ubahTanggal("sampai", e.target.value)} />
            </div>
          </div>
          <p className="text-xs text-slate-500">{jumlah > 0 ? `${jumlah} hari` : "—"} (maksimal 366 hari)</p>
        </div>

        {santri ? (
          <p className="rounded-xl bg-emerald-50 px-3 py-2 text-sm text-emerald-900">
            Santri: <span className="font-semibold">{santri.nama}</span>
          </p>
        ) : (
          halaqah.length > 1 && (
            <div className="space-y-1.5">
              <Label htmlFor="ekspor-halaqah">Halaqah</Label>
              <select id="ekspor-halaqah" className={SELECT_CLASS} value={halaqahId} onChange={(e) => setHalaqahId(e.target.value)}>
                <option value="">Semua halaqah</option>
                {halaqah.map((h) => (
                  <option key={h.id} value={h.id}>{h.nama_kelas}</option>
                ))}
              </select>
            </div>
          )
        )}

        <div className="space-y-1.5">
          <p className="text-sm font-medium">Format berkas</p>
          <div role="radiogroup" aria-label="Format berkas" className="grid gap-2 sm:grid-cols-2">
            {(
              [
                { nilai: "xlsx", judul: "Excel (.xlsx)", ket: "4 sheet: Ringkasan, Rincian, Harian, Info. Disarankan.", ikon: FileSpreadsheet },
                { nilai: "csv", judul: "CSV (.csv)", ket: "Rincian setoran saja, untuk Python/R/Google Sheets.", ikon: FileText },
              ] as const
            ).map((f) => (
              <button
                key={f.nilai}
                type="button"
                role="radio"
                aria-checked={format === f.nilai}
                onClick={() => setFormat(f.nilai)}
                className={cn(
                  "flex items-start gap-2 rounded-xl border p-3 text-left transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-emerald-500",
                  format === f.nilai ? "border-emerald-600 bg-emerald-50" : "border-slate-200 bg-white hover:bg-slate-50",
                )}
              >
                <f.ikon aria-hidden className="mt-0.5 size-5 text-emerald-700" />
                <span>
                  <span className="block text-sm font-semibold">{f.judul}</span>
                  <span className="block text-xs text-slate-600">{f.ket}</span>
                </span>
              </button>
            ))}
          </div>
        </div>
      </div>

      <AksiButton varian="primer" ukuran="md" ikon={Download} memuat={memuat} className="w-full" onClick={unduh}>
        {memuat ? "Menyiapkan laporan…" : "Unduh laporan"}
      </AksiButton>
    </>
  );
}

export function ExportDialog({ open, onOpenChange, ...isi }: Props) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-h-[90dvh] overflow-y-auto sm:max-w-lg">
        <Isi {...isi} onSelesai={() => onOpenChange(false)} />
      </DialogContent>
    </Dialog>
  );
}
