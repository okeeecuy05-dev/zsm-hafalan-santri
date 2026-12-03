"use client";

import { RefreshCw, type LucideIcon } from "lucide-react";
import Link from "next/link";
import type { AnchorHTMLAttributes, ButtonHTMLAttributes } from "react";

import { cn } from "@/lib/utils";

export type VarianAksi = "primer" | "lembut" | "garis" | "bahaya" | "hantu";
export type UkuranAksi = "sm" | "md" | "ikon";

const DASAR =
  "inline-flex shrink-0 items-center justify-center gap-1.5 whitespace-nowrap rounded-lg font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-emerald-500 focus-visible:ring-offset-1 disabled:pointer-events-none disabled:opacity-50";

const VARIAN: Record<VarianAksi, string> = {
  primer: "bg-emerald-600 text-white shadow-sm hover:bg-emerald-700 active:bg-emerald-800",
  lembut: "border border-emerald-200 bg-emerald-50 text-emerald-800 hover:bg-emerald-100",
  garis: "border border-slate-300 bg-white text-slate-700 hover:bg-slate-50",
  bahaya: "border border-red-200 bg-red-50 text-red-700 hover:bg-red-100",
  hantu: "text-slate-600 hover:bg-slate-100",
};

const UKURAN: Record<UkuranAksi, string> = {
  sm: "h-8 px-3 text-sm",
  md: "h-10 px-4 text-sm",
  ikon: "size-8",
};

export function kelasAksi(varian: VarianAksi = "garis", ukuran: UkuranAksi = "sm", tambahan?: string): string {
  return cn(DASAR, VARIAN[varian], UKURAN[ukuran], tambahan);
}

interface Umum {
  varian?: VarianAksi;
  ukuran?: UkuranAksi;
  ikon?: LucideIcon;
}

/** Tombol aksi bergaya dengan ikon opsional. Tombol hanya-ikon wajib memberi aria-label. */
export function AksiButton({
  varian = "garis",
  ukuran = "sm",
  ikon: Ikon,
  memuat = false,
  className,
  children,
  disabled,
  type = "button",
  ...rest
}: Umum & { memuat?: boolean } & ButtonHTMLAttributes<HTMLButtonElement>) {
  return (
    <button type={type} disabled={disabled || memuat} className={kelasAksi(varian, ukuran, className)} {...rest}>
      {memuat ? (
        <RefreshCw aria-hidden className="size-4 animate-spin" />
      ) : (
        Ikon && <Ikon aria-hidden className="size-4" />
      )}
      {children}
    </button>
  );
}

export function AksiLink({
  href,
  varian = "garis",
  ukuran = "sm",
  ikon: Ikon,
  className,
  children,
  ...rest
}: Umum & { href: string } & Omit<AnchorHTMLAttributes<HTMLAnchorElement>, "href">) {
  return (
    <Link href={href} className={kelasAksi(varian, ukuran, className)} {...rest}>
      {Ikon && <Ikon aria-hidden className="size-4" />}
      {children}
    </Link>
  );
}
