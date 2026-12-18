# Website KPw BI Maluku Utara: pembaruan data ekonomi otomatis

## Isi folder

| File | Fungsi |
|---|---|
| `index.html` | Halaman website (satu file). |
| `data-ekonomi.json` | Data ekonomi yang dibaca halaman setiap kali dibuka. |
| `perbarui-ekonomi.py` | Skrip yang mengambil angka terbaru dari WebAPI BPS dan memperbarui `data-ekonomi.json`. |
| `.github/workflows/perbarui-ekonomi.yml` | Jadwal otomatis harian di GitHub. |

## Cara kerjanya

1. Setiap hari pukul 14.17 WIT, setelah jam rilis resmi BPS, skrip memeriksa WebAPI BPS untuk Provinsi Maluku Utara (kode wilayah `8200`).
2. Jika ada angka baru, `data-ekonomi.json` diperbarui. Jika tidak ada, file tidak diubah.
3. Halaman membaca `data-ekonomi.json` setiap kali dibuka, mengecek ulang setiap 30 menit, dan mengecek lagi setiap kali tab dibuka kembali. Grafik dan kartu langsung berubah tanpa perlu mengedit HTML.
4. Lencana di bagian Ekonomi menunjukkan statusnya: **Otomatis · data per …** (hijau) atau **Memakai data tersimpan** (data cadangan di dalam `index.html`).

## Yang diperbarui otomatis

- Pertumbuhan ekonomi (yoy): kartu sorotan dan grafik batang per triwulan, dengan pembanding nasional.
- Inflasi tahunan (yoy): kartu sorotan dan grafik garis per bulan.
- Inflasi atau deflasi bulanan (mtm): grafik dua arah.
- Rilis BPS Maluku Utara terbaru: daftar 4 rilis beserta tautan PDF-nya.

Data lain tetap diisi manual di `data-ekonomi.json`, karena tidak tersedia di WebAPI BPS sebagai indikator strategis: proyeksi BI, transaksi QRIS, inflasi per kelompok dan per kota, komoditas penyumbang, dan indikator lainnya.

## Langkah pemasangan (GitHub Pages, gratis)

1. **Buat API key BPS.** Daftar gratis di <https://webapi.bps.go.id/developer/>, lalu buat aplikasi dan salin kuncinya.
2. **Unggah folder ini ke repository GitHub baru**, termasuk folder tersembunyi `.github`.
3. **Simpan kunci sebagai secret.** Buka *Settings → Secrets and variables → Actions → New repository secret*. Isi nama `BPS_API_KEY` dan nilainya kunci tadi.
4. **Aktifkan website.** Buka *Settings → Pages → Deploy from a branch → main / (root)*.
5. **Uji sekali.** Buka tab *Actions → Perbarui data ekonomi Maluku Utara → Run workflow*. Jika berhasil dan ada data baru, akan muncul commit "Pembaruan otomatis data ekonomi".

## Jika memakai server sendiri (bukan GitHub)

Letakkan `index.html`, `data-ekonomi.json`, dan `perbarui-ekonomi.py` di folder yang sama di server. Lalu jadwalkan skrip setiap hari dengan cron:

```
17 14 * * *  cd /var/www/bi-malut && BPS_API_KEY=kunci_anda /usr/bin/python3 perbarui-ekonomi.py
```

(Waktu cron di atas mengikuti zona waktu server. Sesuaikan agar berjalan setelah pukul 11.00 WIB.)

## Catatan penting

- Halaman harus dibuka lewat alamat web (http/https). Jika `index.html` dibuka langsung dari komputer (file://), browser memblokir pembacaan `data-ekonomi.json` dan halaman memakai data cadangan.
- API key tidak pernah ditaruh di halaman web. Kunci hanya dipakai skrip di server atau GitHub, jadi aman dari pengunjung.
- Jika suatu saat BPS mengganti judul indikatornya dan skrip melaporkan "indikator … tidak ditemukan", sesuaikan kata kunci di bagian `KUNCI` di awal `perbarui-ekonomi.py`.
- Lokasi file data bisa diganti di `index.html` pada `window.KONFIG.ekonomiOtomatis.url`. Isi `""` untuk mematikan pembaruan otomatis.
- Uji skrip tanpa internet: `python3 perbarui-ekonomi.py --uji contoh.json`.
