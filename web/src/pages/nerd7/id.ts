import type { N7 } from "../nerd7.i18n";
/** Menu label for this article (EN "The Federation", DE "Die Federation") */
export const nav = "Federation";
/** One-line link text on the landing page (EN "The Federation: many servers, one analysis — how a platform becomes a network") */
export const land = "Federation: banyak server, satu analisis — bagaimana sebuah platform menjadi jaringan";
const t: N7 = {
  back: "← Bagian 6: Pump dan meluncur",
  h1: "Bagian 7: Federation",
  subtitle: "Banyak server, satu analisis — bagaimana sebuah platform menjadi jaringan",
  intro:
    "Sampai sekarang semuanya berjalan lewat satu server: pumpfoil.org. Itu praktis, tapi ada kelemahannya: server, kunci, dan data semuanya bergantung pada satu tempat. Kalau tempat itu mati, semuanya berhenti. Dan klub atau aplikasi lain yang ingin ikut harus mengirim rider-nya ke kami. **Pumpfoil Federation** membalik hal ini: pumpfoil.org bukan lagi *satu-satunya* platform, melainkan **node pertama** dalam jaringan yang terdiri dari banyak node.",
  why: {
    h: "Tentang apa ini",
    p: "Satu tujuan di atas segalanya: **papan peringkat bersama yang angkanya benar-benar bisa dibandingkan** — tidak peduli di server mana seseorang bermain, jam apa yang dipakai, atau aplikasi apa yang merekam. Selain itu:",
    li: [
      "**Tidak ada satu titik kegagalan.** Kalau satu server mati, komunitas kehilangan satu node, bukan jaringannya.",
      "**Kedaulatan data.** Data sebuah klub atau penyedia ada di server miliknya sendiri, bukan di tempat kami.",
      "**Kode terbuka.** Semuanya ada di GitHub dengan lisensi AGPL. Setiap node menjalankan persis kode ini, dan perubahan wajib dipublikasikan — basis kodenya tetap satu.",
    ],
  },
  algo: {
    h: "Analisis yang sama untuk semua",
    p: "Peringkat hanya adil kalau setiap run dideteksi dan diukur dengan cara yang sama. Karena itu **setiap node menghitung dengan algoritme yang persis sama** — deteksi run, deteksi pump dan meluncur, serta sprint dari bagian 2 sampai 6.",
    li: [
      "Dari kode sumber, model, dan tabel analisis dihitung sebuah **sidik jari**. Setiap node melaporkan sidik jarinya, dan setiap entri di jaringan membawanya.",
      "Versi mana yang berlaku tertulis dalam sebuah **daftar bertanda tangan**. Versi baru diumumkan **7 hari sebelumnya**; selama waktu itu semua node menghitung lebih dulu di latar belakang dan beralih pada hari yang sama. Tidak ada yang berubah selama event sedang berlangsung.",
      "Entri yang dihitung dengan analisis lain tidak lagi dihitung dalam peringkat bersama setelah masa transisi berakhir.",
    ],
    p2: "Jadi tidak ada yang bisa membuat rekor dengan deteksi yang lebih *longgar* — bahkan tanpa sengaja pun tidak.",
  },
  nodes: {
    h: "Node yang dijalankan berbagai operator",
    p: "Sebuah **node** adalah server pumpfoil yang lengkap: basis data, analisis, akun, papan peringkat. Setiap operator — sebuah asosiasi, sebuah klub, sebuah penyedia aplikasi — menjalankan node-nya sendiri.",
    li: [
      "Setiap rider punya **tepat satu node asal**. Di sanalah rekamannya tiba, di sana dianalisis, dan di sana data mentahnya tetap tersimpan. **Data GPS mentah dan nilai akselerasi tidak pernah meninggalkan node asal.**",
      "Server mana yang termasuk jaringan tertulis dalam sebuah **daftar server bertanda tangan**. Daftar itu hanya berlaku dengan tanda tangan dari 2 dari 3 kunci root, yang disimpan offline oleh penjaga yang terpisah. Server yang mengirim data ngawur dikeluarkan lewat daftar blokir — secara keseluruhan.",
      "Setiap operator bertanggung jawab sendiri atas rider-nya, termasuk menurut GDPR. Tidak ada basis data pusat dan tidak ada backend akun bersama.",
    ],
  },
  rest: {
    h: "Terhubung lewat REST: aplikasinya tetap, node yang menghitung",
    p: "Tidak semua penyedia ingin punya tampilan web sendiri. Sebuah aplikasi latihan punya rider-nya, desainnya, integrasi jamnya — dan tetap harus bisa ikut. Untuk itulah ada **antarmuka REST** milik node:",
    li: [
      "Aplikasi mengirim rekaman (FIT, GPX, atau TCX) ke **node-nya sendiri**.",
      "Node **menganalisisnya** — dengan deteksi yang sama seperti setiap node lain — dan mengembalikan run, jarak, pump, dan sprint.",
      "Jika rider sudah setuju, node **meneruskan** hasilnya ke jaringan: bertanda tangan, sesuai pengaturan privasinya, dan dengan penanda hapus saat ia menghapus sesuatu.",
    ],
    p2: "Jadi aplikasi tidak perlu membangun ulang analisisnya maupun berbicara dengan protokol jaringan. Aplikasi tetap seperti apa adanya; analisis dan jaringan ditangani node. Untuk itu node bahkan bisa berjalan **headless** — tanpa situs web publik sama sekali, hanya antarmukanya.",
  },
  consent: {
    h: "Tidak ada apa pun tanpa persetujuan",
    p: "Hanya yang dengan tegas diizinkan rider yang masuk ke jaringan. Bawaannya: **tidak ikut**.",
    li: [
      "**Level 1:** angka-angka per sesi untuk papan peringkat dunia dan Performance Board.",
      "**Level 2:** ditambah run, jejak, dan foto, terlihat di server mitra.",
      "Lokasi, waktu mulai yang tepat, dan detak jantung bisa dimatikan satu per satu (detak jantung mati sejak awal). Untuk rider di bawah 16 tahun, tidak ada yang keluar.",
      "Penarikan persetujuan langsung berlaku: penanda hapus bertanda tangan menarik kembali data dari semua server.",
    ],
  },
  next: {
    h: "Selanjutnya",
    p: "Di bagian berikutnya: bagaimana server saling percaya (tanda tangan, daftar server, kunci root), bagaimana data diteruskan lewat node yang bukan mitra langsung, dan bagaimana server cadangan mengambil alih saat sebuah node mati.",
  },
  bild: {
    betreiber: "Operator {x}", weitere: "operator lain", app: "Aplikasi {x}", rest: "REST API", knoten: "Node {x}",
    direkt: "Web · aplikasi · jam", auswertung: "Analisis pumpfoil.org",
    legende: ["Data mentah tetap di operatornya — hanya hasil yang dibagikan.", "Setiap node menjalankan analisis yang sama.", "Pembaruan analisis berversi dan dirilis lebih dulu untuk tanggal berlaku tetap."],
    cap: "Setiap operator menjalankan node-nya sendiri, dan setiap node menjalankan analisis pumpfoil.org yang sama. Aplikasi terhubung lewat REST API, node yang menganalisis dan berkomunikasi dengan jaringan. Di pumpfoil.org tidak ada aplikasi perantara: web, aplikasi, dan jam berkomunikasi langsung dengan node.",
  },
  alt: {
    dream: "Impian kami: semua platform, satu papan peringkat. Pump foiling menjadi terdesentralisasi.",
    email: "Dalam satu kalimat: seperti e-mail, tapi untuk pump foiling. Penyedia berbeda, satu jaringan.",
    anyApp: "Papan peringkat bersama: main dengan aplikasi apa saja, masuk peringkat bersama. Rider dari berbagai platform dalam satu peringkat.",
    nothingChanges: "Tidak ada yang berubah sampai kamu bilang ya. Akunmu, aplikasimu, sesimu tetap di tempatnya.",
    oneTick: "Pilihanmu, level 1: satu centang dan kamu masuk papan — dialog persetujuan dengan level 1 dan level 2.",
    gdpr: "Datamu: GDPR itu sulit, kami membuatnya mudah untukmu. Tidak ada yang dibagikan tanpa persetujuanmu.",
  },
};
export default t;
