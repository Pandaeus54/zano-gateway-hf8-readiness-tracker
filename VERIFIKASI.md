# VERIFIKASI: Gateway Address & HF8 Readiness Tracker v0.1.0

Tanggal verifikasi: 2026-12-08 (WIB)

## 1. Penyimpangan & Upgrade dari Brief Awal (Beserta Alasannya)

Semua penyimpangan di bawah ini berdasarkan temuan live di [SPIKE-RESULT.md](SPIKE-RESULT.md):

1. **Fallback height menggunakan Public Mainnet Daemon RPC (`http://37.27.100.59:10500/json_rpc`), bukan ZanoStats:**
   - Hasil spike membuktikan `https://explorer.zano.org/api` mengembalikan HTTP 500 (`Internal server error`), sedangkan halaman SSR `https://explorer.zano.org/` memuat JSON `__NEXT_DATA__` dengan `latestBlocks[0].height` (`3,937,220` saat spike; `3,937,233` saat run live CLI).
   - `https://zanostats.com/` (`/`, `/staking`, `/exchanges`) tidak menampilkan block height live (angka `3939605` di HTML ZanoStats adalah desimal float grafik). Namun `parse_zanostats_html()` tetap disediakan dan diuji di unit test jika suatu saat ZanoStats menambahkan field height eksplisit.
   - Sebagai fallback yang jauh lebih andal, tool memakai Public Mainnet Daemon RPC resmi dari `docs.zano.org/docs/build/public-nodes/` (`getinfo`, mengambil `result.height - 1` agar konsisten dengan tinggi blok tip di Explorer).

2. **Evaluasi `releases` menghindari false-positive pada baseline `v2.2.3.609`:**
   - Pada brief bagian 3, aturan `READY` ditulis "Rilis/commit terbaru menyebut gateway atau HF8", namun release notes `2.2.3.609` (16 Nov 2026) dan commit `32a7881` (23 Okt 2026) sudah menyebut `"gateway"` dan `"upcoming HF8"` sementara rilis tersebut masih membawa **rollback HF7**.
   - Sesuai contoh output JSON pada bagian 5, `evaluate_releases()` menetapkan baseline `2026-11-16T15:27:14Z` (`v2.2.3.609`) / `2026-11-16T15:28:13Z` (`d49f34a`). Status `releases` hanya menjadi `READY` apabila ada rilis baru setelah baseline tersebut yang menyebut Gateway/HF8 tanpa membawa rollback HF7, atau commit baru setelah `d49f34a` yang menyebut Gateway/HF8.

3. **Deteksi otomatis on-chain `is_hardfok_active` pada sisi `activation`:**
   - Baik Explorer `__NEXT_DATA__` maupun daemon `getinfo` mengembalikan array `is_hardfok_active` (saat ini berisi 8 boolean `true` untuk HF0..HF7). Jika panjang array mencapai 9 dan indeks ke-8 bernilai `true`, sisi `activation` otomatis menjadi `READY` bahkan sebelum file kurasi diperbarui.

4. **Cache lokal GitHub API (`data/cache/`):**
   - Karena GitHub API tanpa auth dibatasi 60 req/jam, respons GitHub Releases & Commits di-cache lokal dengan TTL 900 detik (15 menit) dan flag `--refresh` untuk memaksa ambil live. Cache yang kedaluwarsa tidak pernah dipakai sebagai pengganti data live saat koneksi gagal (tetap `DEGRADED` exit 1).

## 2. Hasil Eksekusi Test Offline

Perintah: `python -m unittest discover -s tests -v`
Hasil: **43 test lulus (`OK`)** tanpa akses jaringan, melawan fixture hasil tangkapan live di `tests/fixtures/`.

Cakupan area test:
- Parsing GitHub Releases & Commits API (`v2.2.3.609`, `2ae520c`, `d49f34a`, `32a7881`, invalid JSON).
- Parsing height dari Explorer (`__NEXT_DATA__` + DOM fallback), Public Daemon RPC `getinfo`, dan ZanoStats (`None` pada HTML live yang tidak memuat height), serta fallback Explorer -> Daemon RPC.
- Cache TTL GitHub API (hit cache, `--refresh`, dan kegagalan jujur saat cache kedaluwarsa + jaringan mati).
- Aturan status 5 sisi (`releases`, `activation`, `node_adoption`, `audit`, `thorchain`) untuk kondisi `READY`, `WAITING`, `BLOCKED`, `UNKNOWN`.
- Mode `DEGRADED` (exit code `1`) saat GitHub API atau kedua sumber height gagal.
- Penulisan/pembacaan snapshot harian WIB (`YYYY-MM-DD.json`) termasuk overwrite pada hari WIB yang sama.
- Render HTML statis (zero external asset, escaping XSS) dan kontrak output JSON CLI (`status`, `releases`, `history`, `report`).

## 3. Hasil Eksekusi Data Live (2026-12-08 15:58 WIB)

Perintah yang dijalankan:
- `python -m gateway_hf8_tracker status` -> exit `0`, height `3,937,233` (`https://explorer.zano.org`), release `v2.2.3.609` (`2026-11-16`, commit `2ae520c`), master `d49f34a` (`2026-11-16`), `hf8_activation_height: null`.
- `python -m gateway_hf8_tracker status --json` -> exit `0`, kontrak JSON sesuai spesifikasi.
- `python -m gateway_hf8_tracker releases --limit 3` -> exit `0`, menampilkan `v2.2.3.609`, `v2.2.3.608`, `v2.2.3.603` serta commit terbaru `d49f34a`, `2ae520c`, `df1104d`.
- `python -m gateway_hf8_tracker history` -> exit `0`, menampilkan 1 entri `2026-12-08`.
- `python -m gateway_hf8_tracker report` -> exit `0`, menghasilkan `data/report.html`.

## 4. Pengecekan Keamanan & Kebersihan File

- Tidak ada wallet, seed, private key, atau API key di seluruh repositori.
- Pengecekan Unicode em-dash (U+2014) dan en-dash (U+2013) dilakukan dengan skrip Python check_dashes.py pada seluruh file .py, .md, .html, .toml, .json yang ditulis penulis: 0 kemunculan. Dua pengecualian terdokumentasi ada di fixture verbatim dari sumber live (bukan konten penulis, dan sengaja tidak diubah agar fixture tetap sama persis dengan payload live): 1 em dash di tests/fixtures/github_releases.json (teks release notes hyle-team untuk 2.2.3.603) dan 1 en dash di tests/fixtures/zanostats_home.html (teks iklan pihak ketiga di HTML ZanoStats).
