"use client";

import { Download } from "lucide-react";
import { useParams } from "next/navigation";
import { Suspense, useState } from "react"; // Tambahan: import Suspense

import { AuthGuard } from "@/components/auth/auth-guard";
import { ProfilCapaian } from "@/components/profil/profil-capaian";
import { AksiButton, AksiLink } from "@/components/shared/aksi-button";
import { StreakCard } from "@/components/streak/streak-card";
import { ExportDialog } from "@/components/ustadz/export-dialog";
import { useProfil } from "@/hooks/use-profil";

function DetailSantri({ id }: { id: string }) {
  const profil = useProfil(id);
  const [ekspor, setEkspor] = useState(false);

  return (
    <div className="mx-auto min-h-dvh w-full max-w-3xl space-y-5 bg-white px-4 pb-16 pt-4 sm:px-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <AksiLink href="/ustadz">← Kembali ke dasbor</AksiLink>
        <AksiButton
          varian="primer"
          ikon={Download}
          disabled={!profil.data}
          onClick={() => setEkspor(true)}
        >
          Unduh laporan santri
        </AksiButton>
      </div>
      <ProfilCapaian santriId={id} sudutPandang="ustadz" />
      <StreakCard santriId={id} />
      <ExportDialog
        open={ekspor}
        onOpenChange={setEkspor}
        halaqah={[]}
        santri={profil.data ? { id, nama: profil.data.nama_lengkap } : null}
      />
    </div>
  );
}

// 1. Ubah nama fungsi default yang lama menjadi DetailSantriPageContent
function DetailSantriPageContent() {
  const { id } = useParams<{ id: string }>();
  return <AuthGuard roles={["ustadz", "admin"]}>{() => <DetailSantri id={id} />}</AuthGuard>;
}

// 2. Tambahkan fungsi default baru yang membungkus fungsi di atas dengan Suspense
export default function DetailSantriPage() {
  return (
    <Suspense fallback={<div className="p-4 text-center">Memuat data...</div>}>
      <DetailSantriPageContent />
    </Suspense>
  );
}