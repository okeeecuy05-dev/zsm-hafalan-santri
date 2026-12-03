export type PresetPeriode = "7hari" | "30hari" | "bulanIni" | "bulanLalu" | "kustom";
export type FormatLaporan = "xlsx" | "csv";

const dua = (n: number) => String(n).padStart(2, "0");

/** Tanggal lokal -> "YYYY-MM-DD". */
export function keIso(d: Date): string {
  return `${d.getFullYear()}-${dua(d.getMonth() + 1)}-${dua(d.getDate())}`;
}

export function dariIso(iso: string): Date {
  const [y, m, d] = iso.split("-").map(Number);
  return new Date(y, m - 1, d);
}

export function geserTanggal(iso: string, hari: number): string {
  const d = dariIso(iso);
  d.setDate(d.getDate() + hari);
  return keIso(d);
}

export function jumlahHari(dari: string, sampai: string): number {
  const selisih = Math.round((dariIso(sampai).getTime() - dariIso(dari).getTime()) / 86_400_000);
  return selisih + 1;
}

export function rentangPreset(
  preset: Exclude<PresetPeriode, "kustom">,
  ref: Date,
): { dari: string; sampai: string } {
  const hariIni = keIso(ref);
  switch (preset) {
    case "7hari":
      return { dari: geserTanggal(hariIni, -6), sampai: hariIni };
    case "30hari":
      return { dari: geserTanggal(hariIni, -29), sampai: hariIni };
    case "bulanIni":
      return { dari: keIso(new Date(ref.getFullYear(), ref.getMonth(), 1)), sampai: hariIni };
    case "bulanLalu":
      return {
        dari: keIso(new Date(ref.getFullYear(), ref.getMonth() - 1, 1)),
        sampai: keIso(new Date(ref.getFullYear(), ref.getMonth(), 0)),
      };
  }
}

export function namaBerkasLaporan(dari: string, sampai: string, format: FormatLaporan, santri?: string): string {
  const slug = santri ? `_${santri.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "")}` : "";
  return `laporan-hafalan${slug}_${dari}_sd_${sampai}.${format}`;
}
