# SPIKE-RESULT: Gateway Address & HF8 Readiness Tracker

Tanggal verifikasi live: 2026-12-08 (15:51 - 15:54 WIB / 08:51 - 08:54 UTC)
Verdict: **GO-CONDITIONAL**

## 1. Ringkasan Eksekutif

Semua sumber primer untuk melacak kesiapan kembalinya Gateway Addresses dan Hard Fork 8 (HF8) dapat diakses secara publik, read-only, tanpa autentikasi, dan tanpa wallet/secret. Namun ditemukan beberapa perbedaan penting dibanding asumsi awal di brief sehingga build harus memenuhi 6 kondisi terverifikasi di Bagian 4.

## 2. Tabel Verifikasi Sumber Data Live

| Sumber | URL / Endpoint | Status Live | Transport | Apa yang Dikembalikan |
|---|---|---|---|---|
| GitHub Releases API | `https://api.github.com/repos/hyle-team/zano/releases?per_page=10` | LIVE (HTTP 200) | `urllib` (tanpa auth) | JSON 10 rilis terbaru. Rilis terakhir `tag_name: "2.2.3.609"` (`name: "v2.2.3.609"`, `published_at: 2026-11-16T15:27:14Z`). `assets` kosong (`0`); binary checksum PGP & hash build `[2ae520c]` ada di `body`. `X-RateLimit-Remaining: 55/60`. |
| GitHub Commits API | `https://api.github.com/repos/hyle-team/zano/commits?per_page=20` | LIVE (HTTP 200) | `urllib` (tanpa auth) | JSON 20 commit terbaru di `master`. Commit terakhir `d49f34a` (`2026-11-16T15:28:13Z`, `Merge branch 'release'`), diikuti `2ae520c` (`2026-11-16T08:53:35Z`). `32a7881` (`2026-10-23`) menyebut `gw tests to avoid HF7 (to be updated after HF8)`. |
| GitHub Core Config | `https://api.github.com/repos/hyle-team/zano/contents/src/currency_core/currency_config.h` | LIVE (HTTP 200) | `urllib` (tanpa auth) | Mendefinisikan `ZANO_HARDFORK_00`..`07` (`ZANO_HARDFORKS_TOTAL = 8`, `ZANO_ACTIVE_HARDFORKS_TOTAL = 8`), `ZANO_HARDFORK_06_AFTER_HEIGHT = 3833000`, `ZANO_HARDFORK_07_AFTER_HEIGHT = 3833000`, `CURRENCY_GATEWAY_ADDRESS_REGISTRATION_FEE = 100000000000000` (100 ZANO). Belum ada `ZANO_HARDFORK_08`. |
| Explorer API | `https://explorer.zano.org/api` | MATI / ERROR (HTTP 500) | `urllib` | `{"success":false,"data":"Internal server error"}` (masih rusak per 8 Des 2026). |
| Explorer Homepage (SSR) | `https://explorer.zano.org/` | LIVE (HTTP 200) | `urllib` | Halaman Next.js SSR (`__NEXT_DATA__`) memuat `explorerStatus: "online"`, `latestBlocks[0].height: 3937220` (sama dengan teks UI `Height 3 937 220`), `info.height: 3937221`, `info.is_hardfok_active` (8 boolean `true`), `info.mi.build_no: 501`. |
| Public Mainnet Daemon RPC | `http://37.27.100.59:10500/json_rpc` (dari `docs.zano.org/docs/build/public-nodes/`) | LIVE (HTTP 200) | `urllib` POST JSON-RPC | `getinfo` mengembalikan `height: 3937225`, `is_hardfok_active: [true x 8]`, `version: "2.2.3.609[2ae520c]"`, `status: "OK"`. `gateway_get_address_info` & `gateway_get_address_history` (keyless) mengembalikan `status: "NOT_FOUND"` untuk alamat uji. |
| ZanoStats | `https://zanostats.com/` (`/`, `/staking`, `/exchanges`) | LIVE (HTTP 200) | `urllib` | Menampilkan harga, tx/day, block size, aliases (`16602`), assets (`985`), burned (`15238.03 ZANO`), staking APY, exchanges. **Tidak** menampilkan block height saat ini maupun statistik versi node. |
| Blog Zano (Path Forward) | `https://blog.zano.org/zanos-path-forward-our-priorities-for-the-months-ahead/` | LIVE (HTTP 200) | `urllib` | Artikel 12 Nov 2026: audit supply HF7 oleh zkSecurity (`zkao`) + tim Zano (Claude Mythos 5.1 & 5.2) selesai tanpa temuan exploitable di emission logic; reimplementasi + audit penuh Gateway diperkirakan Q1 2027; aktivasi lewat HF8 + hard fork booster; THORChain berkomitmen integrasi setelah Gateway kembali. |
| Blog Zano (Monthly #24) | `https://blog.zano.org/zano-monthly-project-update-24-september-october-2026/` | LIVE (HTTP 200) | `urllib` | Artikel 5 Nov 2026: kronologi exploit 25 Sep 2026, emergency `v2.2.3.600` 27 Sep 2026, rollback ke `3,833,000`, HF7 menonaktifkan Gateway hingga audit independen selesai. |
| Docs Gateway Addresses | `https://docs.zano.org/docs/build/exchange-guidelines/gateway_addresses/` | LIVE (HTTP 200) | `urllib` | Konfirmasi burn permanen 100 ZANO non-refundable per registrasi, format `gwZ...` / `gwiZ...`, model account-based, view key vs spend key. |
| Docs register_gateway_address | `https://docs.zano.org/docs/build/rpc-api/wallet-rpc-api/register_gateway_address/` | LIVE (HTTP 200) | `urllib` | Konfirmasi Wallet RPC langsung broadcast transaksi burn 100 ZANO tanpa langkah konfirmasi tambahan. |
| Docs gateway_get_address_info | `https://docs.zano.org/docs/build/rpc-api/daemon-rpc-api/gateway_get_address_info/` | LIVE (HTTP 200) | `urllib` | Dokumentasi Daemon RPC untuk membaca `balances` dan `descriptor_info` dari satu alamat Gateway spesifik. |
| Docs gateway_rpc_proxy | `https://docs.zano.org/docs/build/exchange-guidelines/gateway_rpc_proxy/` | LIVE (HTTP 200) | `urllib` | Dokumentasi proxy lokal untuk membaca histori terenkripsi tanpa mengirim `gateway_view_secret_key` ke daemon publik (URL `/docs/build/rpc-api/gateway_rpc_proxy/` mengembalikan 404; path sebenarnya ada di `/exchange-guidelines/gateway_rpc_proxy/`). |
| THORChain Blog | `https://blog.thorchain.org/zanos-recovery-plan-and-the-road-to-thorchain` | LIVE (HTTP 200) | `urllib` | Artikel 10 Okt 2026: konfirmasi integrasi THORChain (chain-client StarSquid) tertahan hingga Gateway Addresses kembali setelah audit eksternal independen selesai. |
| Zano Ecosystem Projects | `https://zano.org/projects` | LIVE (HTTP 200) | `urllib` | 12 proyek ekosistem terdaftar; tidak ada tracker Gateway/HF8. |
| GitHub org `hyle-team` & target repo | `api.github.com/orgs/hyle-team/repos`, `api.github.com/repos/Pandaeus54/zano-gateway-hf8-readiness-tracker` | LIVE (200 / 404) | `urllib` | Tidak ada repo tracker HF8/Gateway di `hyle-team`. Target repo di `Pandaeus54` mengembalikan 404 (belum dipakai). |

## 3. Jawaban Pertanyaan Spike

1. **Apakah endpoint GitHub Releases/Commits menjawab tanpa auth?**
   Ya, keduanya menjawab HTTP 200 via `urllib` tanpa token, dengan batas 60 request/jam per IP. Rilis terbaru adalah `2.2.3.609` (16 Nov 2026) dan commit master terakhir `d49f34a` (16 Nov 2026). Catatan penting: body rilis `2.2.3.609` dan commit `32a7881` sudah menyebut kata `"gateway"` dan `"upcoming HF8"` / `"after HF8"` meskipun `2.2.3.609` adalah rilis maintenance yang masih membawa rollback HF7. Logika status `releases` tidak boleh menganggap `2.2.3.609` sebagai `READY`.

2. **Dari mana height bisa diambil secara andal?**
   `https://explorer.zano.org/api` masih mengembalikan HTTP 500 (`Internal server error`), dan `https://zanostats.com/` tidak menampilkan block height saat ini. Sumber primer yang andal adalah `https://explorer.zano.org/` melalui JSON SSR `__NEXT_DATA__` (`props.pageProps.latestBlocks[0].height`, dengan fallback teks HTML `Height`), dan sumber fallback resmi yang andal adalah public mainnet daemon RPC dari `docs.zano.org/docs/build/public-nodes/` (`http://37.27.100.59:10500/json_rpc`, method `getinfo`, `result.height - 1` agar konsisten dengan tinggi blok tip di Explorer).

3. **Apakah registrasi Gateway 100 ZANO burn terkonfirmasi dan bisakah dideteksi lewat `gateway_get_address_info` / `gateway_rpc_proxy`?**
   Ya, burn 100 ZANO permanen dan non-refundable terkonfirmasi di docs (`gateway_addresses`, `register_gateway_address`) dan konstanta `CURRENCY_GATEWAY_ADDRESS_REGISTRATION_FEE` (`100000000000000`) di `currency_config.h`. Pengujian RPC live menunjukkan `gateway_get_address_info` dan `gateway_get_address_history` (mode keyless) aktif di daemon publik `37.27.100.59:10500/json_rpc` (mengembalikan `status: "NOT_FOUND"` untuk alamat contoh). Namun `gateway_rpc_proxy` adalah layanan lokal milik pemegang `gateway_view_secret_key`, dan daemon RPC tidak menyediakan daftar global semua alamat Gateway terdaftar tanpa mengetahui alamat `gwZ...` spesifik. Jadi untuk kesiapan HF8, pelacakan status aktivasi tetap berfokus pada 5 sisi di scope, sementara deteksi per alamat spesifik (`gateway_get_address_info`) bersifat opsional di luar 5 sisi inti.

4. **Apakah ada sumber publik untuk adopsi versi node?**
   Tidak ada. Explorer (`info.mi`) dan public RPC (`getinfo.version`) hanya mencerminkan versi satu node operator endpoint tersebut, bukan distribusi versi node di seluruh jaringan. Rilis GitHub Zano juga memiliki `assets: 0` (installer di-host di `build.zano.org`). Karena itu, `node_adoption` wajib berstatus `UNKNOWN` (`source: null`) sampai tersedia sumber jaringan publik yang sahih.

5. **Apakah ada sumber publik untuk status audit dan THORChain?**
   Ya: `blog.zano.org` (12 Nov 2026 & 5 Nov 2026) dan `blog.thorchain.org` (10 Okt 2026). Keduanya berbentuk artikel blog (bukan JSON API), sehingga cocok dikurasi di `data/curated-status.json` (dengan `evidence`, `source`, `source_date`) sesuai desain arsitektur.

6. **Apakah ada tool komunitas yang sudah mengerjakan ini?**
   Tidak ada. Pemeriksaan `zano.org/projects`, seluruh repo `hyle-team`, dan repo `Pandaeus54` memastikan tidak ada tracker kesiapan Gateway/HF8 yang sudah ada, dan nama repo `Pandaeus54/zano-gateway-hf8-readiness-tracker` masih tersedia (HTTP 404).

## 4. Kondisi Wajib untuk Build v0.1.0

1. **Parser Explorer SSR + Fallback Public Daemon RPC**: Jangan panggil `explorer.zano.org/api` (HTTP 500) atau mengandalkan `zanostats.com` untuk height. Ambil height blok tip primer dari `explorer.zano.org/` (`__NEXT_DATA__` `latestBlocks[0].height`, fallback regex HTML `Height`), dengan fallback sekunder ke `http://37.27.100.59:10500/json_rpc` (`getinfo`, `result.height - 1`). Catat juga `is_hardfok_active` dari sumber yang sama.
2. **Cache Lokal GitHub API**: Simpan cache respons GitHub Releases dan Commits secara lokal (di `data/cache/`, masuk `.gitignore`) dengan TTL default (mis. 15 menit) dan flag `--refresh` agar tidak menabrak batas 60 req/jam tanpa auth.
3. **Evaluasi Sisi `releases` Akurat terhadap Baseline HF7**: Baseline `v2.2.3.609` (`published_at: 2026-11-16T15:27:14Z`, commit `2ae520c`, master merge `d49f34a`) membawa rollback HF7 dan hanya menyebut `"upcoming HF8"`. Status `releases` hanya boleh menjadi `READY` apabila ada rilis baru **setelah** `2.2.3.609` atau commit baru **setelah** `d49f34a` yang menyebut aktivasi/kembalinya gateway atau HF8 (dan tidak menandai diri sebagai rollback HF7), atau ada definisi `ZANO_HARDFORK_08` di rilis/kode. Pada kondisi baseline saat ini, `releases` harus bernilai `WAITING`.
4. **Kejujuran Status `activation` dan `node_adoption`**: Saat `hf8_activation_height` bernilai `null` dan `len(is_hardfok_active) <= 8`, status `activation` harus `UNKNOWN`. Saat `hf8_activation_height` sudah dipublikasikan di kurasi atau di kode, hitung sisa blok (`hf8_activation_height - height`) untuk `WAITING` atau `READY` bila sudah tercapai/terlewati. `node_adoption` wajib `UNKNOWN` dengan `source: null` bila tidak ada sumber publik adopsi versi node jaringan.
5. **Mode `DEGRADED` Jujur (Exit Code 1)**: Jika GitHub API gagal (dan tidak ada cache segar saat `--refresh` atau dalam mode live standar) atau kedua sumber height (Explorer dan Public Daemon RPC) gagal, tool wajib melaporkan `DEGRADED` dengan exit code `1` serta mencantumkan sumber mana yang gagal. Jangan tampilkan data basi seolah-olah live.
6. **Standar Kualitas & Keamanan**: Python 3.10+ stdlib-only, lintas platform memakai `pathlib`, nol wallet/secret/API key, nol em-dash (`\u2014`) dan en-dash (`\u2013`) di semua file, minimal 40 unit test offline yang 100% lolos tanpa jaringan.
