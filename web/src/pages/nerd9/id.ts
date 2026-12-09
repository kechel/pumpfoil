import type { N9 } from "../nerd9.i18n";
/** Menu label (EN "Legal stuff", DE "Legal stuff") */
export const nav = "Legal stuff";
/** One-line landing link text (EN "Legal stuff: two Garmin licences, what goes into the network and what never does") */
export const land = "Legal stuff: dua lisensi Garmin, apa yang masuk ke jaringan dan apa yang tidak pernah";
const t: N9 = {
  back: "← Bagian 8: Percaya tanpa pusat",
  h1: "Bagian 9: Legal stuff",
  subtitle: "Dua lisensi Garmin, dua aturan — apa yang boleh masuk ke jaringan, apa yang tidak pernah, dan mengapa ada sakelar",
  intro:
    "Jam Garmin sampai ke pumpfoil.org lewat dua jalur. **Aplikasi Connect IQ** kami sendiri merekam di jam dan mengunggah langsung ke kami lewat ponsel. Atau seorang rider menautkan **Garmin Connect**, lalu Garmin mengirimkan file aktivitas dari sesi yang sama. Secara teknis itu sesi yang sama — secara hukum itu dua jalur berbeda, masing-masing di bawah lisensi Garmin sendiri. Sejak Bagian 7, hasil sebuah sesi bisa berpindah ke server lain di jaringan. Bagian ini menjelaskan apa artinya bagi data Garmin.",
  wege: {
    h: "Dua jalur, dua lisensi",
    p: "Kedua lisensi mewajibkan kebijakan privasi, persetujuan, dan penghapusan atas permintaan. Bedanya ada pada apa yang mereka katakan tentang meneruskan data.",
    ciq: {
      titel: "Direkam dengan aplikasi Connect IQ kami", tag: "ikut serta", vertrag: "Connect IQ License Agreement, Exhibit A",
      li: [
        "Kebijakan privasi yang menyebutkan apa yang kami kumpulkan, simpan, dan **teruskan** (bagian I.a).",
        "Lokasi hanya setelah opt-in (I.c); data hanya dengan **persetujuan tegas sebelumnya** dari rider dan hanya untuk tujuan itu (I.d).",
        "Tidak ada yang disimpan setelah persetujuan ditarik atau ada permintaan penghapusan (I.d ii).",
      ],
    },
    gc: {
      titel: "Dikirim oleh Garmin Connect", tag: "ditunda", vertrag: "Garmin Connect Developer Program Agreement, Rev H",
      li: [
        "Data dari API hanya untuk diformat, ditampilkan, dan digunakan **di aplikasi kami sendiri** (4.1).",
        "Tidak ada antarmuka yang meneruskan data ke **platform pihak ketiga** tanpa persetujuan tertulis dari Garmin (5.2 o) — server milik operator lain termasuk platform seperti itu.",
        "Di mana pun data ditampilkan atau diteruskan, sumbernya tetap terlihat: **Garmin [model perangkat]** (6.4).",
      ],
    },
    frage:
      "Satu kalimat dalam lisensi Connect IQ bisa ditafsirkan berbeda: kalimat itu melarang menjual, menyewakan, atau memindahkan data tentang aktivitas pengguna yang kami **terima dari Garmin** (I.d iii). Kami membacanya sebagai data yang dikirim Garmin — bukan yang direkam aplikasi kami sendiri di jam, yang oleh lisensi yang sama disebut data yang dikirim kepada kami, bukan kepada Garmin. Kami meminta Garmin untuk mengonfirmasi hal ini.",
  },
  daten: {
    h: "Apa yang masuk ke jaringan — dan apa yang tidak pernah",
    p: "Per sesi, dan hanya dengan opt-in dari rider (Bagian 7). Akselerometer dan rekaman mentah tidak pernah meninggalkan server asal pada level 1 atau 2.",
    zeilen: [
      { stufe: "Level 1", wer: "semua server mitra", was: "Nama tampilan, negara, foto profil · waktu mulai (atau hanya jam penuhnya) · olahraga, perlengkapan, nama tempat jika diizinkan, perangkat · angka dari analisis kami sendiri: run, jarak dan waktu di atas foil, kecepatan tertinggi, run terbaik, pump, flying sprint · gambar bentuk sesi tanpa peta, koordinat, atau waktu" },
      { stufe: "Level 2", wer: "server yang dipilih rider", was: "Run satu per satu · jalur yang ditipiskan menjadi paling banyak 600 posisi (tiap run paling banyak 400, dengan kecepatan), digeser jauh jika tempatnya disembunyikan · detak jantung per titik hanya dengan izin terpisah" },
      { stufe: "Tidak pernah", wer: "", was: "Akselerometer dan data sensor mentah lainnya · file FIT asli · rekaman GPS resolusi penuh · apa pun untuk iklan, penjualan data, atau pelatihan AI" },
    ],
    p2: "Daftar lengkap kolomnya, beserta kode yang menegakkannya, bersifat publik: [docs/federation](https://github.com/kechel/pumpfoil/tree/main/docs/federation).",
  },
  bis: {
    h: "Sampai Garmin memutuskan",
    li: [
      "Aktivitas dari **Garmin Connect** tetap di pumpfoil.org (dan di server cadangan kami sendiri, operator yang sama). Aktivitas itu tidak dikirim ke server milik operator lain.",
      "Jika **aplikasi kami sendiri** juga merekam sesi yang sama, jaringan mendapat hasil rekaman itu sebagai gantinya — dihitung dan terus diperbarui di samping versi Garmin.",
      "**Papan peringkat dan rekor lokal** di pumpfoil.org tetap memakai rekaman yang lebih baik, seperti sebelumnya.",
      "**Papan performa seluruh jaringan** dan **event global** hanya memakai versi yang boleh dibagikan — supaya setiap server menampilkan angka yang sama.",
      "**File FIT yang kamu unggah sendiri** adalah file milikmu: file itu ikut serta seperti rekaman lainnya.",
    ],
  },
  umschalter: {
    h: "Sakelar di detail sesi",
    p: "Jika sebuah sesi ada dalam kedua versi dan keduanya berbeda, halaman sesi menampilkan **Sumber data: Garmin Connect / Aplikasi Pumpfoil**. Di sini yang dihitung adalah rekaman yang lebih baik; di jaringan yang dihitung adalah rekaman aplikasi. Sakelar menampilkan keduanya, supaya tidak ada yang heran mengapa angka di tempat lain sedikit berbeda.",
    beispiel: "Contoh dari Desember 2026: file Garmin 14 run, rekaman aplikasi 13 run — sesi yang sama, rider yang sama.",
  },
  garmin: {
    h: "Apa yang kami tanyakan kepada Garmin",
    p: "Kami meminta dua hal kepada Garmin secara tertulis: persetujuan untuk menyertakan aktivitas Garmin Connect dalam pertukaran, dengan persetujuan rider, penyebutan sumber, dan penghapusan di seluruh jaringan — serta konfirmasi bahwa rekaman dari aplikasi kami sendiri boleh kami bagikan dengan persetujuan. Begitu jawabannya datang, satu sakelar di server mengubah aturannya; tidak perlu pembaruan aplikasi.",
  },
  hinweis: "Bukan nasihat hukum — begini cara kami membaca kontraknya. Setiap klausul dikutip dengan nomor bagiannya di [GARMIN-REGELN.md](https://github.com/kechel/pumpfoil/blob/main/docs/federation/GARMIN-REGELN.md).",
  bild: {
    uhr: "Jam Garmin", app: "Aplikasi Pumpfoil", appUnter: "Connect IQ · unggah langsung", gc: "Garmin Connect",
    gcUnter: "file aktivitas dari Garmin", server: "pumpfoil.org", netz: "Jaringan", teilt: "dibagikan dengan persetujuan",
    bleibt: "tetap di sini sampai Garmin memutuskan", eigene: "jika aplikasi juga merekam: versi itu",
    cap: "Sesi yang sama bisa sampai ke pumpfoil.org lewat dua jalur. Rekaman aplikasi Connect IQ kami ikut serta di jaringan dengan persetujuan rider. Aktivitas dari Garmin Connect tetap di pumpfoil.org sampai Garmin memutuskan — jika aplikasi kami merekam sesi yang sama, jaringan mendapat versi itu sebagai gantinya.",
  },
};
export default t;
