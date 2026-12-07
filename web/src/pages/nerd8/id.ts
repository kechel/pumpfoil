import type { N8 } from "../nerd8.i18n";
/** Menu label (EN "Trust without a centre", DE "Vertrauen ohne Zentrale") */
export const nav = "Percaya tanpa pusat";
/** One-line landing link text (EN "Trust without a centre: keys, a signed server list and receipts") */
export const land = "Percaya tanpa pusat: kunci, daftar server bertanda tangan, dan bukti";
const t: N8 = {
  back: "← Bagian 7: Federation",
  h1: "Bagian 8: Percaya tanpa pusat",
  subtitle: "Kunci, daftar server bertanda tangan, dan bukti — bagaimana node tahu siapa yang bisa dipercaya",
  intro:
    "Bagian 7 menunjukkan idenya: banyak server independen, satu analisis bersama. Dari situ muncul pertanyaan yang harus dijawab setiap jaringan: **tanpa server pusat, siapa yang dipercaya sebuah node?** Siapa yang boleh ikut, angka siapa yang dihitung, dan bagaimana sebuah node bisa yakin bahwa sebuah sesi benar-benar berasal dari node asal rider-nya? Jawabannya ada tiga bagian: setiap node punya **kunci**, sebuah **daftar server bertanda tangan** menyebutkan kunci mana yang termasuk jaringan, dan setiap entri membawa **bukti** dari node asalnya.",
  schluessel: {
    h: "Setiap node punya kunci",
    p: "Saat disiapkan, sebuah node membuat pasangan kuncinya sendiri (**Ed25519**). Kunci privat tidak pernah meninggalkan server; kunci publik adalah identitasnya di jaringan.",
    li: [
      "**Setiap permintaan antarserver ditandatangani** — dengan waktu (±5 menit), terikat pada server penerima; permintaan yang menulis data tidak bisa diputar ulang.",
      "Penolakan juga ditandatangani (diblokir, bukan mitra, ada di daftar blokir). Setelah itu pengirim hanya bertanya lagi setiap 30 menit.",
      "Setiap node menerbitkan **manifes** bertanda tangan: operator, kontak privasi, yurisdiksi, negara hosting, level yang ditawarkan, dan versi perjanjian jaringan yang diterimanya.",
    ],
  },
  liste: {
    h: "Daftar server dan kunci root",
    p: "Kunci mana yang termasuk jaringan tertulis dalam **daftar server**. Daftar itu hanya berlaku dengan tanda tangan dari **2 dari 3 kunci root**. Bagian privatnya disimpan offline oleh penjaga yang terpisah; bagian publiknya tertanam di dalam kode — jadi setiap node memeriksa daftar itu sendiri, tidak ada yang perlu memercayai server unduhan.",
    li: [
      "Daftar itu berisi sebuah **direktori** (server, kunci, operator, negara, hash manifes) dan sebuah **daftar blokir**.",
      "Hanya **versi yang lebih tinggi** yang bisa menggantikan versi saat ini — daftar lama tidak bisa dimasukkan kembali.",
      "Server yang terdaftar hanya diterima dengan kunci terdaftar **miliknya sendiri**.",
      "Server yang diblokir tidak mendapat apa-apa dan tidak bisa mengirim apa-apa, bahkan lewat node lain, dan datanya dihapus di mana-mana.",
    ],
    p2: "Mengapa 2 dari 3? Satu kunci yang hilang atau dicuri tidak merusak apa pun: kunci itu tidak bisa menandatangani daftar sendirian, dan juga tidak bisa mencegah jaringan menandatangani daftar baru.",
  },
  arbeit: {
    h: "Kunci kerja untuk urusan rutin",
    p: "Kunci root dipakai sejarang mungkin. Dokumen sehari-hari — **versi analisis** dari bagian 7 dan versi kode yang dirilis — ditandatangani oleh sebuah **kunci kerja**. Kunci root menunjuknya di dalam daftar server, hanya untuk tujuan ini, dan hanya kunci root yang bisa mengganti atau mencabutnya. Jika dicabut atau kedaluwarsa, dokumen-dokumennya langsung tidak berlaku lagi.",
  },
  relay: {
    h: "Meneruskan data — tanpa harus memercayai kurirnya",
    p: "Tidak setiap node adalah mitra langsung dari setiap node lain. Karena itu data juga berpindah **lewat node di antaranya** (relay). Triknya: kurirnya tidak perlu dipercaya.",
    li: [
      "**Node asal menandatangani setiap entri** (bukti). Node di antaranya meneruskannya tanpa perubahan — mereka tidak bisa mengubahnya dan tidak bisa menyisipkan apa pun yang tidak ditandatangani node asal.",
      "Penerima memeriksa tanda tangan dengan kunci node asal **dari daftar server**. Entri hanya disimpan jika buktinya sah dan menyatakan bahwa rider membagikannya ke seluruh jaringan.",
      "Bukti yang dimasukkan kembali belakangan tidak berpengaruh dan tidak diteruskan.",
      "Detail (level 2) hanya berpindah lewat koneksi yang kedua sisinya mengizinkan level 2. Data event untuk event seluruh federasi **disegel** untuk node penyelenggara (X25519, AES-GCM) — node di antaranya tidak bisa membacanya.",
      "Setiap 6 jam, setiap node asal menandatangani daftar berisi apa saja yang dimilikinya di jaringan. Yang tidak tercantum akan dihapus penerima; tanpa daftar yang sah selama 7 hari, data node asal itu menghilang.",
    ],
    p2: "Setiap operator memutuskan untuk node-nya sendiri apakah ia meneruskan data dari node lain sama sekali, dan bisa memblokir sebuah node sepenuhnya.",
  },
  loeschen: {
    h: "Penghapusan juga ikut berpindah",
    p: "Apa yang sudah diteruskan harus bisa ditarik kembali. Karena itu penghapusan menempuh jalur yang sama dengan datanya:",
    li: [
      "Jika rider menghapus sebuah sesi, menarik persetujuannya, atau menghapus akunnya, node asal mengirim **penanda hapus bertanda tangan**.",
      "Penanda itu berpindah lewat jalur yang sama dengan data — biasanya salinannya sudah hilang di mana-mana dalam hitungan menit.",
      "Penanda hapus hanya diterima dengan bukti dari node asal, tepat untuk jenis penghapusan tersebut.",
    ],
  },
  next: {
    h: "Selanjutnya",
    p: "Di bagian 9: apa yang terjadi ketika sebuah node mati — bagaimana server cadangan dari operator yang sama menyimpan salinan yang terus berjalan dan mengambil alih, dan bagaimana jam serta aplikasi menemukannya dengan sendirinya.",
  },
  bild: {
    wurzeln: "Kunci root", zweiVonDrei: "2 dari 3 menandatangani · offline", liste: "Daftar server", listeInhalt: "node · kunci · operator · daftar blokir",
    arbeit: "Kunci kerja", arbeitInhalt: "versi analisis · rilis", heimat: "Node asal", weiter: "Node perantara",
    empfaenger: "Node penerima", signiert: "menandatangani entri", unveraendert: "meneruskan tanpa perubahan", prueft: "memeriksa tanda tangan",
    schluesselVon: "kunci node asal", links: "Siapa anggota jaringan", rechts: "Bagaimana data berpindah", cap:
      "Kiri: kunci root menandatangani daftar server, yang menyebut setiap node beserta kuncinya; untuk dokumen rutin, kunci root menunjuk sebuah kunci kerja. Kanan: node asal menandatangani setiap entri, node di antaranya meneruskannya tanpa perubahan, dan penerima memeriksa tanda tangan dengan kunci node asal dari daftar server.",
  },
  g: {
    knoten: "Node {x}", anfrage: "Permintaan", zeit: "waktu ±5 menit", an: "ke: node B",
    signatur: "tanda tangan A", privat: "kunci privat tetap di sini", prueft: "dicek dengan kunci publik A", wiederholt: "permintaan sama lagi → ditolak",
    version: "Versi", server: "Server", schluessel: "Kunci", betreiber: "Operator",
    land: "Negara", gesperrt: "diblokir", signaturen: "tanda tangan", alt: "lebih lama",
    neu: "lebih baru", nurHoeher: "hanya versi lebih tinggi yang menggantikan", selten: "jarang · offline", setztEin: "menunjuk · tujuan · masa berlaku",
    routine: "menandatangani rutinitas", fassung: "Versi analisis", freigabe: "Versi kode yang dirilis", entzogen: "dicabut → dokumen tidak berlaku",
    gastgeber: "Penyelenggara", versiegelt: "disegel untuk penyelenggara", kannNicht: "tidak bisa membaca", oeffnet: "membuka dan menilai",
    loescht: "Rider menghapus", marke: "penanda hapus bertanda tangan", weg: "salinan dihapus", minuten: "biasanya dalam hitungan menit",
    cap1: "Setiap permintaan membawa waktu, penerima, dan tanda tangan pengirim. Penerima memeriksanya dengan kunci publik pengirim; permintaan yang diputar ulang untuk kedua kalinya ditolak.",
    cap2: "Daftar server mencantumkan setiap node beserta kunci, operator, dan negaranya, ditambah node yang diblokir. Daftar ini butuh 2 dari 3 tanda tangan root, dan hanya versi yang lebih tinggi yang bisa menggantikan versi saat ini.",
    cap3: "Kunci root menunjuk kunci kerja satu kali, untuk satu tujuan dan satu jangka waktu. Kunci kerja menandatangani rutinitas; jika dicabut atau kedaluwarsa, dokumen-dokumennya langsung tidak berlaku lagi.",
    cap4: "Data event disegel untuk node penyelenggara. Node di antaranya meneruskan paket yang tersegel, tetapi tidak bisa membukanya.",
    cap5: "Penghapusan berpindah sebagai penanda hapus bertanda tangan lewat jalur yang sama dengan data — salinannya hilang di mana-mana.",
  },
};
export default t;
