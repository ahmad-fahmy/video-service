# Riset: Migrasi Scraping Instagram ke Official Meta API (Instagram Graph API)

> Tanggal riset: 2026-11-11 · Branch: `feature/scraping-ig` (video-service & api-frontdoor-go), `feature/blacklist-service` (cms-monorepo)
> Status: **riset / proposal** — belum ada perubahan kode. Versi Graph API terbaru di docs saat riset: **v27.0**.
> Konvensi sitasi: kode → `repo:path:line`; docs Meta → URL. Halaman Meta dibaca lewat varian `.md` (`https://developers.facebook.com/documentation/...md`) pada 2026-11-11; halaman tersebut **tidak mencantumkan tanggal publikasi**, kecuali entri changelog.
> Penanda: **[UNVERIFIED]** = belum dibuktikan dari sumber primer / perlu dicoba dengan API call sungguhan.

---

## 0. TL;DR

1. **Konteks yang sudah dikonfirmasi user:** akun IG yang di-scrape adalah **milik sendiri, tipe Business**. Jalur resmi yang tepat adalah `GET /{ig-user-id}/media` (bukan Business Discovery).
2. **Pilih setup di `graph.facebook.com` (Facebook Login *atau* Unified Login), bukan "Instagram API with Instagram Login".** Alasannya berbasis bukti: field `caption` dan `media_product_type` di referensi IG Media ditandai *"Available for Instagram API with Facebook Login only"*. Padahal `caption` dipakai sebagai title, description, dan input Gemini enrichment di portal (§4.2).
3. **Token:** gunakan **System User token dari Business Manager** (opsi *never expire* jika diizinkan bisnis; jika tidak, token 60 hari + refresh otomatis). Ini menghapus langkah manual paste cookie (§4.6).
4. **Risiko utama (headline):** sejak **30 Juli 2026**, `media_url` **dihilangkan untuk video dengan audio berlisensi/library musik IG, termasuk media milik sendiri** ([changelog](https://developers.facebook.com/documentation/instagram-platform/changelog)). Reels marketing sering memakai musik library, jadi sebagian reels bisa **tidak bisa diunduh lewat jalur resmi**. **Wajib dry-run dulu** untuk mengukur persentasenya sebelum membangun apa pun (§4.4, §10 langkah 1).
5. **Bentuk migrasi minimal tervalidasi:** ganti *internals* `scraper-api` `/metadata` (Graph API) dan `/download` (HTTP GET `media_url` → S3), dengan **kontrak response tetap** (JSONL `stdout`). n8n hanya perlu ±2 node yang berubah, backend tidak perlu diubah, dan frontdoor/CMS juga tidak perlu diubah (§5).
6. **Dedup harus dijaga:** `sourceId` = `ig_<shortcode>` (unique index di portal). Isi JSONL `id` dengan **`shortcode`** dari Graph API, **jangan media id numerik**. Kalau tidak, semua reel lama akan ter-ingest ulang (§3, §5.4).
7. **Adapter pattern:** TikTok/YouTube **tidak punya implementasi apa pun** di scraper-api (hanya label di UI dan `prefixMap` di n8n). Jadi tidak ada yang perlu di-wrap. Boundary yang cukup adalah field `platform` di request + registry kecil di scraper-api, dengan IG Graph sebagai adapter pertama (§6).
8. **Catatan file n8n:** `~/Downloads/Campaign Upload - Process Batchs.json` **bukan** workflow scraping; isinya workflow batch campaign Mautic. Workflow scraping yang relevan adalah `video-service/social-scraper.json` (+ `social-scraper-error.json`, `instagram-cookie-refresh.json`) (§2.3).

---

## 1. Ruang lingkup & sumber

- Repo yang dibaca (read-only): `video-service` (backend, scraper-api, dashboard, file n8n di root), `api-frontdoor-go` (service `portal`), dan `cms-monorepo` (`apps/website`).
- Workflow n8n:
  - `video-service/social-scraper.json`: "VideoReel — Social Media Scraper" (**workflow utama**).
  - `video-service/social-scraper-error.json`: "… ERROR HANDLER".
  - `video-service/instagram-cookie-refresh.json`: "VideoReel — Refresh Instagram Cookie [scr]".
  - `~/Downloads/Campaign Upload - Process Batchs.json`: "Campaign Upload - Process Batch". **Di luar scope.** Isinya: webhook `process-batch` → claim batch di support-service → build payload → create/update campaign **Mautic** (`care.ekahospital.com/api/campaigns/...`) → PATCH row → re-trigger halaman berikutnya. Tidak ada node yang menyentuh Instagram, scraper-api, atau video. File ini kemungkinan tertukar.
- Docs Meta: lihat §11.

---

## 2. Kondisi saat ini (current state)

### 2.1 `video-service/scraper-api` (FastAPI, stateless)

| Endpoint | Implementasi | Catatan |
|---|---|---|
| `POST /metadata` | `app/routers/scraper.py:39-75` → `app/services/instagram.py:153-302` | Hanya Instagram. Memakai cookie `sessionid` (`instagram.py:161-168`) dan scrape `fb_dtsg` dari HTML profil (`instagram.py:116-133`, `180-184`). Lalu POST ke `https://www.instagram.com/graphql/query` dengan `doc_id=9310670392322965` / `PolarisProfilePostsQuery` (`instagram.py:102-113`, `207-220`), memakai `curl_cffi` impersonate chrome110 untuk melewati TLS fingerprinting. Reels difilter dengan `product_type == "clips"` (`instagram.py:253`). `video_offset` dipakai untuk men-skip N reel **terbaru** (`instagram.py:255-257`). |
| `POST /download` | `scraper.py:78-164` | Thumbnail diambil lewat `requests.get` → S3 `public/videos/thumbnails/<source_id>.jpg` (`scraper.py:94-113`). Video diambil lewat `yt-dlp` + cookie file → S3 `public/videos/originals/<source_id>.mp4` (`scraper.py:115-142`). Response `original_key` berisi **URL S3 penuh**, bukan key (`scraper.py:144-148`). README menulis `originals/<id>.mp4` (README:91), tetapi key aktualnya `public/videos/originals/...`. |
| `POST /instagram/cookie` | `app/routers/cookie.py:19-72` | Validasi ada tidaknya `sessionid` lalu tulis file Netscape `<COOKIES_DIR>/instagram.txt` (`instagram.py:26-41`). `expires_at` yang dikembalikan adalah **fiktif** (now + 365 hari, `cookie.py:56-57`). |
| `GET /health` | `main.py:49-52` | — |

- Model request/response: `app/models.py:5-41`. `MetadataRequest` **tidak memiliki field `platform`** (`models.py:5-8`), sehingga `platform` yang dikirim n8n diabaikan diam-diam oleh pydantic.
- Kontrak output `/metadata`: JSONL di `stdout`, satu objek per reel, dengan field `id` (=shortcode), `title` (caption[:150]), `description`, `url`, `webpage_url`, `thumbnail`, `duration`, `timestamp` (**epoch detik**), `tags`, `view_count`, `account_handler` (`instagram.py:282-294`).
- Notifikasi email saat gagal: `send_notification(template_code="IG_DOWNLOAD_FAILED" | "IG_COOKIE_FAILED")` (`scraper.py:55-60`, `cookie.py:46-51`).
- Dependensi yang terkait jalur unofficial: `yt-dlp`, `instaloader`, `curl-cffi` (`pyproject.toml:11-15`). `instaloader` tidak di-import di kode yang dibaca.
- Riwayat git `scraper-api` menunjukkan "kejar-kejaran" dengan proteksi IG: `d57047d` (fix 429), `1c9de09`/`3021878` (cara ambil username), `d1b11a6`/`2d80434` (pindah ke GraphQL), `78291b9` (tambah `fb_dtsg`). Ini bukti pendukung bahwa jalur unofficial memang rapuh.

### 2.2 `video-service/backend` (Go/Echo/GORM)

- Model `SocialAccount`: `Platform` default `'instagram'`, `AccountURL`, `AccountHandle`, `MaxVideos`, `ScrapeIntervalHours`, `LastScrapedAt`, `VideoOffset`, `Status` (`backend/internal/domain/models.go:42-57`). **Tidak ada field kredensial atau ID IG numerik.**
- Model `ScrapingRun`: counters + `ErrorLog` + `ExecutionURL` (`models.go:59-76`).
- Route: `/api/social-accounts` (GET, GET `/pending`, POST, PUT `/:id`, DELETE), `/api/scraping-runs` (GET, POST, PATCH `/:id`), `/api/summary` (`backend/internal/api/handler.go:31-47`).
- `GetPending` menandai run yang macet lebih dari `SCRAPING_RUN_TIMEOUT_HOURS` (default 1 jam) sebagai `failed`, lalu memilih akun `active` yang interval scrape-nya sudah lewat (`backend/internal/usecase/social_account_usecase.go:45-82`).
- `ScrapingRun.Create` **meng-hardcode `Platform: "instagram"`** dan mengabaikan `platform` yang dikirim n8n (`backend/internal/usecase/scraping_run_usecase.go:58-66`; handler hanya bind `social_account_id`, `scraping_run_handler.go:56-73`).
- Backend **tidak memanggil Instagram sama sekali**. Ia hanya menyimpan state. Untuk migrasi ini backend **tidak perlu diubah**.
- Catatan schema: tabel `video_social_accounts` dan `video_scraping_runs` dibuat oleh **dua pihak sekaligus**: goose migration di frontdoor (`api-frontdoor-go/services/portal/cmd/migration/migrations/20260305023009_create_table_social_accounts.sql`, `…023010_create_table_scraping_runs.sql`, `20260312012648_create_video_social_account_offset.sql`, `20260317013615_create_video_scraping_run_execution_url.sql`) **dan** GORM AutoMigrate di backend (`backend/internal/config/config.go:38`). Kalau nanti ada kolom baru (mis. untuk adapter), tentukan dulu siapa pemilik schema-nya.

### 2.3 Workflow n8n "VideoReel — Social Media Scraper" (`video-service/social-scraper.json`)

Semua call memakai `baseUrl` dan `x-api-key` dari node **Env Config** (`social-scraper.json:9`). Saat ini `ENV = 'development'`. Path gateway: `{baseUrl}/video-service/backend/...`, `{baseUrl}/video-service/scraper/...`, dan `{baseUrl}/portal/v1/...`.

| # | Node (baris `name` di JSON) | Tipe | Fungsi / data |
|---|---|---|---|
| 1 | Manual Trigger (20) / Schedule "Tiap 1 Hari" (39) / Webhook Trigger `GET /scraper` (576) | trigger | Nama node menyebut "Tiap 1 Hari", tetapi rule-nya interval **jam**. Gating sebenarnya ada di `scrape_interval_hours` per akun. |
| 2 | Env Config (9) | code | Mengembalikan `{baseUrl, apiKey}` per env. |
| 3 | Get Pending Accounts (64) | HTTP GET | `→ backend /api/social-accounts/pending` |
| 4 | Extract Accounts (77) | code | Map ke `{accountId, platform, accountUrl, accountHandle, maxVideos, scrapeIntervalHours, videoOffset}`. |
| 5 | IF: Ada Accounts? (109) → Loop Accounts (560, batch=1) | if / splitInBatches | Akun diproses satu per satu. |
| 6 | Create Scraping Run (146) | HTTP POST | `→ backend /api/scraping-runs` body `{platform, social_account_id}` (backend hanya membaca `social_account_id`). |
| 7 | Wait (Loop Delay) (592) | wait 5s | — |
| 8 | Merge Run Context (159) | code | `runId` + data akun + `executionUrl` (flowscr). |
| 9 | **Fetch Video Metadata (yt-dlp)** (206) | HTTP POST | `→ scraper /metadata` body `{url: accountUrl, max_videos, platform, video_offset}`, timeout 130s. **Titik IG-specific #1.** |
| 10 | **Parse Video List** (219) | code | Parse JSONL `stdout`. `prefixMap = {youtube:'yt', instagram:'ig', tiktok:'tt'}`, `sourceId = prefix + '_' + video.id`, `sourceUrl = webpage_url \|\| url`, `thumbnailUrl = thumbnail`, `publishedAt = new Date(timestamp*1000)` (fallback `upload_date` gaya yt-dlp), `accountHandler = account_handler`. |
| 11 | IF: Ada Video? (251) → (kosong) Update Run (Empty) (437) | if / HTTP PATCH | PATCH run `completed` dengan semua counter 0. |
| 12 | Dedup Check (276) | HTTP GET | `→ portal /portal/v1/videos?source_platform={platform}&source_id={sourceId}&limit=1` |
| 13 | Check Is New (289) → IF: Video Baru? (321) | code / if | Lama → Skip (Sudah Ada) (332). Baru → Download. |
| 14 | **Download & Upload ke S3** (496) | HTTP POST | `→ scraper /download` body `{source_id, source_url, thumbnail_url}`, timeout 620s, `neverError`. **Titik IG-specific #2.** |
| 15 | Prepare Create Video (510) | code | Map ke body portal. `videoUrl = originalKey = download.original_key`, `thumbnailImages = download.thumbnail_url \|\| thumbnailUrl`. |
| 16 | POST /api/videos (545) | HTTP POST | `→ portal /portal/v1/videos` body `{title, description, sourcePlatform, sourceId, sourceUrl, originalKey, thumbnailImages, videoUrl, publishedAt, sourceAccount}` |
| 17 | Merge Results (343) → Hitung Statistik (356) | merge / code | Hitung new, skipped, dan failed; tentukan status `completed/partial/failed`; `newVideoOffset = videoOffset + videosNew`. |
| 18 | Update Scraping Run (383) → Update last_scraped_at (410) | HTTP PATCH / PUT | Ke backend, lalu kembali ke Loop Accounts. |

- **Tidak ada branching per platform** di workflow ini. `platform` hanya diteruskan sebagai data.
- **Error handler** (`social-scraper-error.json`): Error Trigger → cari `runId` → PATCH run `failed` + `error_log` + `execution_url`. Kalau `runId` tidak ada, fallback ke run `running` terbaru (`?status=running&perPage=1&order=id_desc`). Tidak ada yang IG-specific.
- **Cookie refresh** (`instagram-cookie-refresh.json`): Form "Refresh Instagram Cookie" (textarea) → `POST {devapi}/video-service/scraper/instagram/cookie` (node "Apply Cookie" `instagram-cookie-refresh.json:49`; URL **hardcode dev** di baris 33) → tampilkan sukses/gagal. Workflow ini menjadi usang setelah migrasi.

> **Temuan semantik `video_offset` (perlu keputusan user):** scraper men-skip `video_offset` reel **terbaru** (`instagram.py:255-257`), lalu n8n menaikkan offset sebesar jumlah video baru (node Hitung Statistik). Dengan pola itu, jendela yang diambil bergeser ke reel yang lebih lama (mode *backfill*). Reel baru yang diposting setelahnya jatuh ke jendela yang di-skip dan bisa **tidak pernah ter-ingest**. Ini bertentangan dengan tujuan "akun yang paling update". Lihat Q5.

### 2.4 `api-frontdoor-go` (service `portal`): konsumen video hasil scrape

- `POST /portal/v1/videos` divalidasi schema `services/portal/api/jsonschema/videos/upsert.json:1-74` (`additionalProperties: false`). Field scraper: `sourcePlatform`, `sourceId`, `sourceUrl`, `sourceAccount`, `originalKey`, `thumbnailImages`, `videoUrl`, `publishedAt`, plus `title` (**`minLength: 1`**, `upsert.json:6-9`) dan `description`.
- Kolom DB: migration `20260305095000_add_scraper_fields_to_videos.sql:3-11` (`source_platform`, `source_id`, `source_url`, `original_key` + **`UNIQUE (source_platform, source_id)`**) dan `20260511024449_alter_videos_source_account.sql`. Model: `services/portal/pkg/shared/domain/video.go:26-31`.
- `publishedAt` di-parse sebagai **RFC3339**; kalau gagal parse, nilainya diam-diam diabaikan (`services/portal/internal/modules/videos/domain/request.go:42-46`).
- `CreateVideos` (`services/portal/internal/modules/videos/usecase/videos.go:189-269`):
  - Cek duplikat berdasarkan `(source_platform, source_id)` (`videos.go:271-285`).
  - Kalau `sourcePlatform` bukan `""`/`cms`, enqueue **Gemini enrichment** (`videos.go:249-258`), yang memakai `Description` (caption), `Title`, dan `SourcePlatform` (`videos.go:672-674`, prompt di `gemini_helper.go:486`).
  - Publish ke Kafka transcoding dengan `VideoURL = data.VideoUrl` (`videos.go:243-266`). Worker video-service lalu mengunduh dari S3 dan mengisi `video_duration` lewat callback.
- `GetAllVideosPublished` memakai `SourceURL` (fallback `SourcePlatform`) sebagai "source" (`videos.go:93-96`).

### 2.5 `cms-monorepo` (`apps/website`)

- UI Social Accounts & Scraping History memanggil `/_api_video/api/social-accounts` dan `/_api_video/api/scraping-runs` (`components/ShortVideo/SocialAccount/query.ts:9`, `ScrapingHistory/query.ts:6`).
- Enum platform: `'instagram' | 'youtube' | 'tiktok'` (`SocialAccount/type.ts:1`; form `SocialAccount/Form/Index.vue:21,72-75`).
- Tombol "Scrape Now" memanggil `POST /api/social-accounts/{id}/scrape` (`SocialAccount/query.ts:96`). **Route ini tidak ada di backend** (`handler.go:31-37`). **[UNVERIFIED]** Mungkin ditangani proxy/gateway lain; perlu dicek.
- Link "scraping-histories?…status=failed" di notifikasi scraper-api mengarah ke halaman CMS ini (`scraper.py:54`).

### 2.6 `video-service/dashboard`

Ikon platform `instagram`/`youtube` (`dashboard/src/components/SocialAccounts.tsx:140,366`, `ScrapingHistory.tsx:87`). TikTok tidak tersedia di dropdown dashboard.

### 2.7 Status TikTok / YouTube

- **Tidak ada implementasi scraping TikTok/YouTube** di scraper-api: tidak ada percabangan platform, dan `MetadataRequest` tanpa `platform` (`models.py:5-8`). `git log -S youtube -- scraper-api` hanya mengembalikan `58f2ff5 Updater instagram scrapper`.
- Sisa yang ada hanya: `prefixMap` dan fallback `youtube.com/watch?v=` di node Parse Video List, fallback `upload_date` gaya yt-dlp di node yang sama, enum di CMS, ikon di dashboard, dan teks prompt Gemini.
- Kesimpulan: "TikTok & YouTube" saat ini **hanya ada di UI/data**. Akun TikTok/YouTube yang didaftarkan akan dikirim ke scraper IG dan gagal (atau menghasilkan data yang salah).

### 2.8 Temuan sampingan (keamanan / bug)

1. **`scraper-api/cookies/instagram.txt` di-track git** (`git ls-files` → ada; commit `5908e22`, `adb6f09`). Ini session cookie IG. Perlakukan sebagai **kompromi**: logout semua sesi akun tersebut, lalu hapus file dari repo (dan pertimbangkan membersihkan history).
2. Secret hardcoded: default `notification_api_key` di `scraper-api/app/config.py:29`, serta API key / Basic auth literal di file n8n (`social-scraper.json` node Env Config, file Downloads). Nilainya sengaja tidak disalin ke dokumen ini. Sebaiknya dipindah ke env/credential n8n.
3. URL S3 dibangun manual dengan format `https://{bucket}.s3.{region}.amazonaws.com/{key}` (`scraper.py:110,145`). Format ini mengabaikan `S3_ENDPOINT` (MinIO). Tidak terkait migrasi; hanya dicatat.

---

## 3. Data contract: "scraped reel" yang dibutuhkan downstream

Dari rantai `scraper /metadata` → n8n Parse Video List → `scraper /download` → n8n Prepare Create Video → `POST /portal/v1/videos`:

| Field JSONL `/metadata` | Dipakai di | Wajib? | Catatan |
|---|---|---|---|
| `id` | `sourceId = "ig_" + id` → dedup + `UNIQUE(source_platform, source_id)` | **WAJIB, harus stabil & sama dengan data lama** | Saat ini berisi **shortcode** (`instagram.py:275,283`). Harus tetap shortcode. |
| `description` | `caption` → portal `description` → **Gemini enrichment** | Sangat penting | Sumber konten untuk enrichment. |
| `title` | portal `title` (`minLength:1`) | **WAJIB non-empty** | Kalau caption kosong, title jadi `""` dan portal akan menolak. Kode sekarang punya celah yang sama (`title=caption[:150]`, `instagram.py:282-294`). Sebaiknya ada fallback, mis. `"Instagram Reel <shortcode>"`. |
| `webpage_url` / `url` | `sourceUrl` → portal `source_url`; juga input `/download` | Penting | — |
| `thumbnail` | input `/download.thumbnail_url` → S3 → `thumbnailImages` | Penting (UI) | — |
| `timestamp` | `publishedAt = new Date(ts*1000).toISOString()` | Penting | **Harus epoch detik** (n8n mengalikan 1000). |
| `account_handler` | `sourceAccount` | Opsional | — |
| `duration`, `tags`, `view_count` | Hanya di item n8n; **tidak dikirim** ke portal | Tidak | Durasi dihitung ulang oleh worker transcoding. |

Output `/download`: `{original_key: <URL S3 penuh>, thumbnail_url: <URL S3>|null, success: bool}` → `videoUrl` & `originalKey` & `thumbnailImages`. File video harus **MP4 yang bisa di-transcode FFmpeg** dari S3.

---

## 4. Opsi resmi Meta

### 4.1 Tiga setup Instagram API (per docs saat ini)

Sumber: [Overview](https://developers.facebook.com/documentation/instagram-platform/overview) dan [Unified Login](https://developers.facebook.com/documentation/instagram-platform/instagram-api-with-unified-login).

| | **Unified Login** | **Instagram Login** | **Facebook Login** |
|---|---|---|---|
| Rekomendasi Meta | "recommended for new integrations. New Instagram API features are released only for this setup." | "Existing Instagram Login integrations" | "Existing Page-linked integrations" |
| Login user | IG atau FB (Facebook Login for Business) | IG (Business Login for Instagram) | FB (Facebook Login for Business) |
| Facebook Page | Tidak perlu | Tidak perlu | **Wajib** (IG ter-link ke Page) |
| Business portfolio | **Wajib** | Tidak | Tergantung konfigurasi |
| Token | Business Integration System User token (SUAT) | Instagram User token | Facebook User / Page token |
| Host | `graph.facebook.com` | `graph.instagram.com` | `graph.facebook.com` |
| Permission | `instagram_*` (mis. `instagram_basic`) | `instagram_business_*` (mis. `instagram_business_basic`) | `instagram_basic` + `pages_read_engagement`/`pages_show_list` (+`ads_management`/`business_management` jika role via BM) |

### 4.2 Faktor penentu: ketersediaan field

Dari [IG Media reference](https://developers.facebook.com/documentation/instagram-platform/reference/instagram-media) (baris 81 & 91 versi `.md` yang diunduh):
- `caption`: "Available for Instagram API with Facebook Login only."
- `media_product_type` (`FEED`/`REELS`/…): "Available for Instagram API with Facebook Login only."
- `shortcode`, `permalink`, `thumbnail_url` ("Only available on VIDEO media"), `timestamp` (ISO 8601 UTC), `username`, `media_type`, `media_url`, `view_count`, `media_audio_type`: **tidak** ditandai pembatasan login.
- **Tidak ada field durasi** di IG Media.

**Kesimpulan:** "Instagram API with Instagram Login" (`graph.instagram.com`) **tidak memenuhi kontrak**. Tanpa `caption`, title, description, dan enrichment akan kosong. Pilihannya tinggal setup di `graph.facebook.com`.

**[UNVERIFIED]** Label "Facebook Login only" belum pasti mencakup Unified Login/SUAT (keduanya juga di `graph.facebook.com` dengan `instagram_basic`). Tabel Requirements di halaman yang sama memiliki kolom Unified Login dengan `instagram_basic`. Ini harus dibuktikan dengan satu API call sungguhan sebelum build (§10 langkah 1).

### 4.3 Endpoint `GET /{ig-user-id}/media`

Sumber: [IG User Media](https://developers.facebook.com/documentation/instagram-platform/instagram-graph-api/reference/ig-user/media).
- Mengembalikan IG Media milik akun. "Returns a maximum of 10K of the most recently created media." Stories tidak termasuk.
- Requirements (Facebook Login): `instagram_basic` + `pages_read_engagement` atau `pages_show_list`; jika role diberikan via Business Manager, tambah `ads_management` atau `business_management`.
- Pagination: docs hanya menyebut **time-based** (`since`/`until`). Cursor (`paging.cursors.after`, `limit`) adalah perilaku umum Graph API. **[UNVERIFIED]** untuk endpoint ini; cek response nyata.
- Tidak ada filter "reels only". Filter di client dengan `media_product_type == "REELS"` (atau `media_type == "VIDEO"` sebagai fallback).
- Contoh call (sketsa):
  `GET https://graph.facebook.com/v27.0/{IG_USER_ID}/media?fields=id,shortcode,media_type,media_product_type,media_url,thumbnail_url,permalink,caption,timestamp,username,media_audio_type&limit=50`
  dengan header `Authorization: Bearer <token>` (jangan taruh token di query string agar tidak ter-log), opsional plus `appsecret_proof`.

### 4.4 `media_url` untuk video/reels: bisa diunduh langsung? **Ya, dengan dua catatan besar**

1. **Omission karena audio berhak cipta (berlaku untuk akun sendiri).** [Changelog 30 Juli 2026](https://developers.facebook.com/documentation/instagram-platform/changelog): `media_url` dihilangkan jika "the video contains copyrighted or licensed audio, including audio added from the Instagram audio library … applies even when the app user owns the media." `GET /<IG_USER_ID>/media` termasuk daftar "affected by the copyright check only". Response tetap 200. Meta menyarankan "Treat `media_url` as an optional field … fall back to `permalink` or `thumbnail_url`." Field baru `media_audio_type` (`MUSIC`/`ORIGINAL_SOUND`, changelog 1 Juni 2026) bisa dipakai untuk diagnosis. Pembatasan *download setting* **tidak** berlaku untuk media milik sendiri.
2. **Masa berlaku URL.** Docs **tidak** menyebut expiry `media_url` (sampel response: `"https://sconten..."`, yaitu CDN). Sumber pihak ketiga menyebut URL CDN IG ditandatangani dan kedaluwarsa (rentang klaim 24 jam s/d ~7 hari). **[UNVERIFIED]** Mitigasi: jangan simpan `media_url` antar-node lama-lama. Di `/download`, **re-fetch** `GET /{media-id}?fields=media_url,thumbnail_url` tepat sebelum mengunduh.

Implikasi: untuk reel yang `media_url`-nya kosong, jalur resmi **tidak menyediakan file video**. Opsi fallback ada di §5.6.

### 4.5 Permission, Access level, App Review, Business Verification

- [Overview](https://developers.facebook.com/documentation/instagram-platform/overview) (baris 47 versi `.md`): "Advanced Access is the access level required if your app serves Instagram professional accounts that you don't own or manage and can be used by app users who do not have a role on your app or a role on a business portfolio that has claimed your app. This access level requires App Review and Business Verification."
  - Untuk **akun sendiri**, dengan app yang di-claim business portfolio sendiri dan user/system user yang punya role, **Standard Access cukup → App Review & Business Verification tidak wajib**. **[UNVERIFIED]** sampai dicoba. Catatan: Standard Access disebut "some features might not work properly".
- [Unified Login permissions](https://developers.facebook.com/documentation/instagram-platform/instagram-api-with-unified-login/permissions): saat konfigurasi disimpan, app mendapat Standard Access ("test with people who have a role on your app"). Advanced Access + Live mode baru diperlukan untuk klien tanpa role.
- [System Users overview](https://developers.facebook.com/docs/business-management-apis/system-users/overview): app harus di-claim oleh bisnis yang sama dengan system user. Batas Standard Access adalah **1 system user + 1 system admin**. Halaman [Install apps & generate tokens](https://developers.facebook.com/docs/business-management-apis/system-users/install-apps-and-generate-tokens) menyebut app perlu Standard Access Ads Management API untuk meng-install app ke system user. Dokumentasi system user juga mengingatkan "pastikan app telah menjalani app review (dan verifikasi, jika berlaku)" untuk permission yang dibutuhkan. **[UNVERIFIED]** apakah ini memicu App Review untuk kasus own-account; uji di app nyata.

### 4.6 Token & masa berlaku

| Token | Masa berlaku | Refresh | Sumber |
|---|---|---|---|
| Instagram User token (Instagram Login) | short-lived 1 jam → long-lived **60 hari** | `GET graph.instagram.com/refresh_access_token?grant_type=ig_refresh_token` (token ≥24 jam & belum expire) | [refresh_access_token](https://developers.facebook.com/docs/instagram-platform/reference/refresh_access_token) |
| Facebook User token | long-lived 60 hari | `fb_exchange_token` | [Overview](https://developers.facebook.com/documentation/instagram-platform/overview) |
| **System User token (Business Manager)** | **"Tidak pernah kedaluwarsa"** atau **60 hari** (`set_token_expires_in_60_days=true`, direkomendasikan Meta; *wajib* untuk sebagian bisnis) | Expiring: `GET oauth/access_token?grant_type=fb_exchange_token` sebelum 60 hari | [Install apps & generate tokens](https://developers.facebook.com/docs/business-management-apis/system-users/install-apps-and-generate-tokens) |
| SUAT (Unified Login) | Ditentukan oleh konfigurasi FLfB; dikelola via BISU Token Management API (butuh `business_management`) | API terkait | [Unified Login auth](https://developers.facebook.com/documentation/instagram-platform/instagram-api-with-unified-login/authentication) |

Generate system user token: `POST /{system-user-id}/applications` (install app), lalu `POST /{system-user-id}/access_tokens` dengan `business_app`, `scope`, `appsecret_proof`, dan `set_token_expires_in_60_days`. Alternatifnya lewat UI Business Settings → System users → Generate token. Kedua cara dari sumber yang sama.

Catatan Unified Login: dengan SUAT, `/me` mengembalikan system user, **bukan** akun IG. IG ID diambil lewat `/me/assigned_instagram_accounts` ([auth](https://developers.facebook.com/documentation/instagram-platform/instagram-api-with-unified-login/authentication)).

### 4.7 Rate limit

[Rate limiting](https://developers.facebook.com/docs/graph-api/overview/rate-limiting): Instagram memakai **Business Use Case (BUC)**: "Calls within 24 hours = 4800 * Number of Impressions" per pasangan app–user, dibaca dari header `X-Business-Use-Case-Usage`. Business Discovery & Hashtag Search memakai Platform Rate Limit (`200 * DAU`/jam). Volume pipeline ini (beberapa akun, ≤50 reel, interval jam/hari) jauh di bawah batas. Risiko rate limit **rendah**.

### 4.8 Webhooks

[Webhook fields](https://developers.facebook.com/documentation/instagram-platform/webhooks/fields): field yang ada adalah `comments`, `live_comments`, `mentions`, `messages*`, dan `story_insights`. **Tidak ada webhook "media baru dipublikasikan"**, jadi polling via n8n Schedule tetap diperlukan. Ini cocok dengan arsitektur sekarang.

### 4.9 (Catatan samping) Business Discovery

Untuk akun **pihak ketiga**: `GET /{own-ig-id}?fields=business_discovery.username(x){media{...}}` ([docs](https://developers.facebook.com/documentation/instagram-platform/instagram-api-with-facebook-login/business-discovery)). Hanya tersedia di Facebook/Unified Login, tunduk pada Platform Rate Limit, dan `media_url` reels **juga** dihilangkan jika pemilik mematikan download *atau* audio berhak cipta. Tidak relevan untuk kasus ini karena akunnya milik sendiri.

### 4.10 n8n

n8n punya node bawaan **Facebook Graph API** (`n8n-nodes-base.facebookGraphApi`): host `graph.facebook.com`, pilihan versi, node/edge, dan credential "Facebook Graph API" berupa access token ([node](https://docs.n8n.io/integrations/builtin/app-nodes/n8n-nodes-base.facebookgraphapi/), [credential](https://docs.n8n.io/integrations/builtin/credentials/facebookgraph/)). **Tidak direkomendasikan** untuk alur utama: menaruh logika Graph di n8n berarti memindah logika dari scraper-api ke n8n (perubahan lebih besar), dan proses download→S3 tetap butuh scraper-api. Node ini **berguna untuk dry-run / eksplorasi** (§10 langkah 1). Pilihan versi API yang tersedia di node bergantung pada versi n8n yang terpasang **[UNVERIFIED]**.

---

## 5. Rekomendasi: migrasi minimal

### 5.1 Keputusan setup & token (akun sendiri, Business)

Keputusan bergantung pada satu fakta yang belum diketahui: **apakah akun IG Business sudah ter-link ke Facebook Page di business portfolio Eka?** (Q1)

- **Cabang A — sudah ter-link ke Page (paling umum untuk akun Business):** pakai **Instagram API with Facebook Login** di `graph.facebook.com` + **System User token** (Business Manager). System user diberi aset Page/IG, scope `instagram_basic, pages_show_list, pages_read_engagement` (+ `business_management` bila diperlukan). Ini jalur paling matang dan terdokumentasi untuk own-account server-to-server.
- **Cabang B — tidak ada Page:** pakai **Instagram API with Unified Login** (tanpa Page, butuh business portfolio). Token SUAT dari konfigurasi FLfB, dengan expiry diatur di konfigurasi. Ambil IG ID via `/me/assigned_instagram_accounts`.
- **Bukan** Instagram Login (`graph.instagram.com`): `caption` tidak tersedia (§4.2), dan token 60 hari harus di-refresh terus.

Kedua cabang memakai host, permission family, dan bentuk request `/{ig-user-id}/media` yang sama. Kode scraper-api **identik**; yang berbeda hanya cara membuat token.

**Strategi token tanpa refresh manual:**
1. Utama: System User token **never-expire**. Simpan di secret env `META_ACCESS_TOKEN` scraper-api (atau secret manager). Tidak ada jadwal refresh.
2. Jika kebijakan bisnis mewajibkan token expiring: token 60 hari + **refresh otomatis** (`fb_exchange_token`) oleh n8n Schedule (mis. tiap 30 hari) yang memanggil endpoint internal scraper-api `POST /meta/token/refresh`. Token disimpan di file persisten seperti cookie sekarang (`/cookies` volume → ganti nama `/secrets`).
3. Health check: `GET /{ig-user-id}?fields=id,username` di endpoint `/health/meta`. Kalau error OAuth (code 190), kirim notifikasi lewat template email yang ada.

### 5.2 Validasi hipotesis "ganti internals scraper-api, kontrak tetap"

**Tervalidasi, dengan tiga koreksi:**
1. `/metadata` → Graph API: **ya**, kontrak JSONL tetap. Tetapi `id` **harus shortcode** dan `timestamp` harus dikonversi ke epoch detik.
2. `/download` → HTTP GET `media_url`: **ya untuk reels yang punya `media_url`**. Reels dengan audio berlisensi butuh fallback (§5.6), dan URL sebaiknya di-refetch berdasarkan media id.
3. `/instagram/cookie` → bukan "refresh cookie" lagi. Dengan system user never-expire, endpoint ini cukup **dihapus**, atau diganti `/meta/token` (set/refresh) hanya bila memakai token expiring.

### 5.3 Perubahan file per repo

**`video-service/scraper-api`** (inti perubahan):

| File | Perubahan |
|---|---|
| `app/config.py` | Tambah `meta_graph_version="v27.0"`, `meta_access_token`, `meta_ig_user_id` (atau mapping `username→ig_user_id`), opsional `meta_app_secret` (untuk `appsecret_proof`). Hapus/deprecate `instagram_cookie` & `cookies_dir` setelah cutover. Hapus default `notification_api_key` hardcoded. |
| `app/models.py` | `MetadataRequest`: tambah `platform: str = "instagram"` (§6). `DownloadRequest`: tambah opsional `media_id: str \| None`, `platform: str = "instagram"`. Response tetap. |
| `app/services/instagram_graph.py` (baru) | `list_reels(username, max_videos, offset)`: resolve `ig_user_id` dari config; page `GET /{id}/media?fields=…&limit=…` mengikuti `paging.next` hingga `max_videos` REELS terkumpul; map ke JSONL kontrak lama (§5.4). `get_media(media_id)`: re-fetch `media_url`/`thumbnail_url`. Pakai `requests` biasa (tanpa `curl_cffi`/impersonation). |
| `app/routers/scraper.py` | `/metadata` memanggil service baru. `/download` memanggil `get_media(media_id)`; jika `media_url` ada → stream GET → file lokal → `storage.upload_file` ke key yang **sama** (`public/videos/originals/<source_id>.mp4`). Jika tidak ada → fallback (§5.6). Jika request **tanpa `media_id`** (n8n lama + scraper baru), kembalikan `success:false` + alasan (atau resolve via shortcode bila memungkinkan); jangan crash. Thumbnail tetap. |
| `app/services/instagram.py`, `app/routers/cookie.py` | Dibiarkan selama periode paralel (feature flag `IG_SOURCE=graph\|web`), lalu dihapus. |
| `main.py`, `pyproject.toml`, `Dockerfile`, `README.md`, `.env.example` | Hapus router cookie; hapus `yt-dlp`/`instaloader`/`curl-cffi` **hanya jika** fallback yt-dlp tidak dipilih; update docs. |
| `cookies/instagram.txt` | **Hapus dari git** (§2.8). |

**`video-service/backend`**: **tidak perlu diubah** untuk migrasi IG. Opsional (kebersihan): `ScrapingRun.Create` memakai `platform` dari request, bukan hardcode (`scraping_run_usecase.go:58-66`).

**`api-frontdoor-go`**: **tidak perlu diubah**. Kontrak `POST /portal/v1/videos` dan dedup tetap.

**`cms-monorepo`**: **tidak wajib**. Opsional: sembunyikan opsi `youtube`/`tiktok` di `SocialAccount/Form/Index.vue:72-75` agar tidak ada akun yang pasti gagal. Hapus/arahkan ulang link ke workflow cookie bila ada.

**`video-service/dashboard`**: tidak wajib.

### 5.4 Mapping Graph API → JSONL lama (kunci kompatibilitas)

| JSONL lama | Dari Graph API | Catatan |
|---|---|---|
| `id` | `shortcode` | **Wajib** shortcode. Fallback: parse dari `permalink` (`/reel/<code>/` atau `/p/<code>/`). |
| `media_id` (baru, tambahan) | `id` | Diteruskan ke `/download`. Field tambahan di JSONL aman karena n8n hanya membaca field yang dikenalnya. |
| `title` | `caption[:150]` atau fallback `"Instagram Reel <shortcode>"` | Portal mewajibkan `minLength:1`. |
| `description` | `caption` | — |
| `url`, `webpage_url` | `permalink` (atau rakit `https://www.instagram.com/reel/<shortcode>/` agar identik dengan data lama) | Dedup tidak bergantung pada URL. |
| `thumbnail` | `thumbnail_url` | — |
| `timestamp` | `timestamp` (ISO 8601) → **epoch detik** | n8n mengalikan 1000. |
| `duration` | `0` | Tidak ada di IG Media; worker transcoding yang menghitung. |
| `tags` | hashtag dari caption (logika sama dengan `instagram.py:278`) | — |
| `view_count` | `view_count` (opsional) | Tidak dipakai downstream. |
| `account_handler` | `username` | — |
| `has_media_url` (opsional) | `bool(media_url)` | Untuk statistik/diagnosis. |

### 5.5 Perubahan n8n (`social-scraper.json`)

| Node | Perubahan |
|---|---|
| Fetch Video Metadata (yt-dlp) | Opsional: ganti nama (mis. "Fetch Video Metadata"). Body sudah mengirim `platform`. **Tidak wajib diubah.** |
| Parse Video List | Teruskan `mediaId: video.media_id` ke item. (1 baris) |
| Download & Upload ke S3 | Tambah body param `media_id = {{$json.mediaId}}` dan `platform = {{$json.platform}}`. |
| Prepare Create Video | Opsional: bila `/download` mengembalikan `skip_reason` (mis. `no_media_url_copyright`), teruskan agar Hitung Statistik bisa membedakan. |
| Hitung Statistik | Keputusan `video_offset` (Q5): jika pindah ke mode "terbaru", jangan menaikkan offset (atau set selalu 0). |
| Workflow "Refresh Instagram Cookie" | **Nonaktifkan / hapus** setelah cutover. Jika memakai token expiring: ganti dengan workflow Schedule "Refresh Meta Token". |
| Error handler | Tidak berubah. |

### 5.6 Fallback untuk reel tanpa `media_url` (audio berlisensi)

| Opsi | Kelebihan | Kekurangan |
|---|---|---|
| (a) **Skip + catat alasan** (`videos_failed`/skip dengan `error_log`) | 100% resmi, sederhana | Reel tersebut tidak masuk portal |
| (b) **Upload manual dari tim konten** (file asli) via CMS (portal sudah mendukung jalur `sourcePlatform=cms`) | Resmi; kualitas terbaik (file master) | Proses manual; dedup dengan `ig_<shortcode>` tidak otomatis |
| (c) **yt-dlp fallback** hanya untuk item tanpa `media_url` | Otomatis | **Tetap jalur unofficial & butuh cookie.** Risiko blokir akun tetap ada, hanya volumenya lebih kecil. Bertentangan dengan tujuan migrasi. |
| (d) Kebijakan konten: pakai **original sound** atau musik bebas lisensi saat posting | Menghilangkan masalah di sumbernya | Butuh persetujuan tim marketing |

Rekomendasi: **(a) sebagai default + (d) sebagai kebijakan**, dan (b) untuk reel penting. Hindari (c) kecuali hasil dry-run menunjukkan mayoritas reel tidak punya `media_url` **dan** bisnis menerima risiko blokir.

---

## 6. Adapter / provider pattern (siap tambah sumber lain)

### 6.1 Di mana boundary-nya

- **Fakta saat ini:**
  - `platform` sudah ada di data (`SocialAccount.Platform`, `models.go:45`).
  - n8n sudah mengirim `platform` ke `/metadata` tetapi tidak ada branching per platform (§2.3).
  - scraper-api mengabaikan `platform` (`models.py:5-8`).
  - Backend tidak tahu apa-apa soal scraping.
- **Boundary = scraper-api.** scraper-api adalah satu-satunya tempat yang bicara dengan platform eksternal dan sudah stateless. n8n, backend, dan portal cukup melihat **kontrak normalisasi** (JSONL `MediaItem` + `DownloadResult`).
- Konsekuensinya, menambah platform = menambah **satu modul adapter + registrasi + kredensial env**. n8n/backend/portal tidak berubah, kecuali `prefixMap` di Parse Video List (bisa juga dipindah ke scraper-api, lihat 6.5).

### 6.2 Sketsa interface (Python, scraper-api)

```python
# app/adapters/base.py
from dataclasses import dataclass
from typing import Protocol, Optional

@dataclass
class AccountRef:
    platform: str          # "instagram"
    url: str               # account_url dari SocialAccount
    handle: str            # dari URL / account_handle
    external_id: Optional[str] = None   # mis. ig_user_id (v1: dari config)

@dataclass
class MediaItem:           # == satu baris JSONL /metadata (kontrak §3, nama field lama dipertahankan)
    id: str                # stable public id (IG: shortcode) -> sourceId = f"{prefix}_{id}"
    media_id: str          # id internal platform utk download (IG: Graph media id)
    title: str
    description: str
    url: str
    webpage_url: str
    thumbnail: str
    timestamp: int         # epoch detik
    duration: float = 0
    tags: list[str] = ()
    view_count: int = 0
    account_handler: str = ""

@dataclass
class ListResult:
    items: list[MediaItem]
    next_cursor: Optional[str]   # v1: tidak diekspos ke n8n (lihat 6.6)

class SourceAdapter(Protocol):
    platform: str                # "instagram"
    id_prefix: str               # "ig"
    def list_media(self, account: AccountRef, limit: int, offset: int, cursor: str | None = None) -> ListResult: ...
    def fetch_video(self, media_id: str | None, source_url: str, dest_path: str) -> "FetchResult": ...
        # FetchResult: ok | skipped(reason) ; caller (router) yang upload ke S3 -> key tetap seragam

# app/adapters/__init__.py
REGISTRY: dict[str, SourceAdapter] = {"instagram": InstagramGraphAdapter(settings)}
def get_adapter(platform: str) -> SourceAdapter: ...   # 400 jika tidak terdaftar
```

- Router `/metadata` & `/download` menjadi tipis: `get_adapter(body.platform)` → panggil → serialisasi JSONL / upload S3 (logic S3 & notifikasi **tetap di router**, tidak di adapter).
- Adapter **tidak** menyentuh S3. Ia hanya menulis file lokal (`fetch_video`). Dengan begitu path S3, thumbnail, dan cleanup tetap seragam.

### 6.3 Kredensial per adapter

- Masing-masing adapter membaca kredensialnya sendiri dari `Settings` dengan prefiks platform: `META_ACCESS_TOKEN`, `META_IG_USER_ID` (IG); kelak mis. `TIKTOK_CLIENT_KEY`, `YOUTUBE_API_KEY`.
- Kalau ada adapter yang butuh refresh token, adapter tersebut boleh mengekspos `refresh_credentials()` opsional. Endpoint generik `POST /credentials/{platform}/refresh` dipanggil n8n Schedule.
- v1 **tidak** menyimpan kredensial di DB/backend: hanya satu akun IG, dan token system user cukup di secret env.

### 6.4 n8n & backend jadi platform-agnostic

- `/metadata` dan `/download` menerima `platform`. n8n **sudah** mengirimnya ke `/metadata`; tinggal ditambah ke `/download` (§5.5). Tidak perlu node Switch per platform.
- Backend sudah agnostic, kecuali hardcode `Platform: "instagram"` di `ScrapingRun.Create` (perbaikan 1 baris, opsional).
- `prefixMap` di n8n bisa dipertahankan (paling minimal), atau dipindah dengan cara scraper-api mengembalikan `source_id` siap pakai. Untuk v1: **pertahankan** agar n8n tidak berubah.

### 6.5 TikTok/YouTube: wrap jadi adapter?

**Tidak ada yang bisa di-wrap**, karena belum ada kodenya (§2.7). Saat dibutuhkan nanti, adapter baru harus memakai API resmi masing-masing. Ini **di luar scope** riset ini dan belum diverifikasi.

### 6.6 Yang sengaja TIDAK diabstraksi (hindari over-engineering)

- **Tidak** ada tabel kredensial/connector di DB, **tidak** ada kolom baru di `video_social_accounts` (v1: `ig_user_id` di config). Kalau nanti multi-akun IG, baru tambah kolom `external_id`. Perhatikan dualisme schema frontdoor-goose vs backend-AutoMigrate (§2.2).
- **Tidak** mengekspos cursor ke n8n/backend di v1. Paging internal di adapter; `video_offset` tetap dihormati.
- **Tidak** ada plugin loading dinamis. Registry berupa dict statis.
- **Tidak** menyatukan S3/notifikasi ke adapter.
- Trade-off: sumber baru yang bentuknya sangat berbeda (mis. butuh OAuth per-user, webhook push) mungkin memerlukan perubahan interface. Itu diterima, karena YAGNI untuk saat ini.

### 6.7 Urutan refactor (bukan big-bang)

1. PR-1: buat `app/adapters/` + `InstagramGraphAdapter` + registry, lalu router memakai registry **di balik feature flag** (`IG_SOURCE=graph|web`). Adapter `web` lama dibungkus seadanya dari `instagram.py` agar bisa A/B.
2. PR-2: setelah cutover stabil, hapus adapter `web`, router cookie, dan dependensi unofficial.

---

## 7. Yang bisa dihapus (catatan, bukan instruksi)

| Item | Aman dihapus? |
|---|---|
| `scraper-api/cookies/instagram.txt` (tracked) | **Ya, segera**, dan perlakukan sesinya sebagai bocor |
| `app/routers/cookie.py`, helper cookie di `instagram.py`, workflow "Refresh Instagram Cookie" | Ya, **setelah** cutover Graph API stabil |
| `fetch_reels_metadata` web/GraphQL (`instagram.py:84-302`), `curl-cffi`, `instaloader` | Ya, setelah cutover |
| `yt-dlp` | Hanya jika fallback (c) §5.6 tidak dipilih |
| Opsi `youtube`/`tiktok` di CMS/dashboard | Opsional; tidak ada backend-nya, tetapi menghapusnya mengubah UI. Lebih aman disembunyikan dulu |
| `prefixMap` youtube/tiktok di n8n | Biarkan (tidak berbahaya, berguna untuk adapter masa depan) |

---

## 8. Risiko

| Risiko | Dampak | Mitigasi |
|---|---|---|
| `media_url` hilang untuk reel dengan audio berlisensi (changelog 30 Jul 2026) | Sebagian/mayoritas reel tidak bisa diunduh | Dry-run dulu; kebijakan original sound; fallback §5.6 |
| `caption`/`media_product_type` ternyata tidak tersedia untuk token yang dipilih | Title/enrichment kosong | Uji token nyata sebelum build (§10.1) |
| Expiry `media_url` tidak terdokumentasi | Download gagal jika URL basi | Re-fetch per media id di `/download` |
| Kebijakan bisnis mewajibkan token expiring | Pipeline mati setelah 60 hari | Refresh otomatis + alert OAuth 190 |
| Standard Access ternyata kurang / app perlu review | Delay go-live | Mulai setup Meta App lebih awal; App Review sebagai jalur cadangan |
| Data lama vs baru beda `source_id` | Duplikasi massal di portal | Gunakan `shortcode`; uji dedup di staging terhadap data produksi |
| Token tersimpan di repo/log | Kebocoran | Secret env / credential n8n; jangan log token |
| `video_offset` backfill semantics | Reel terbaru tidak ter-ingest | Keputusan Q5 |

---

## 9. Pertanyaan untuk user

**Sudah terjawab (resolved):**
- ~~Akun milik sendiri atau pihak ketiga?~~ **Milik sendiri, tipe Business** (dikonfirmasi user). Jalur `/{ig-user-id}/media`; Business Discovery tidak dipakai.

**Terbuka:**
1. **Apakah akun IG Business sudah ter-link ke Facebook Page**, dan apakah Page tersebut ada di **Business Manager / business portfolio** milik Eka? (Penentu cabang A/B, §5.1.)
2. **Siapa pemilik Meta App** (dan business portfolio yang meng-claim-nya)? Siapa admin Business Manager yang bisa membuat System User?
3. **Kebijakan token:** apakah business portfolio mengizinkan token system user **never-expire**, atau wajib 60 hari?
4. **Berapa porsi reel yang memakai musik dari library IG / audio berlisensi?** Apakah tim konten bisa beralih ke original sound, atau menyediakan file master untuk reel penting?
5. **Semantik `video_offset`:** mau mode "selalu ambil N reel terbaru" (offset 0, dedup yang menyaring), atau tetap backfill?
6. Berapa akun IG yang akan di-scrape (1 atau beberapa)? Ini menentukan apakah `ig_user_id` cukup di config atau perlu kolom DB.
7. Fallback yt-dlp (§5.6 c): diterima atau tidak?
8. Route `POST /api/social-accounts/{id}/scrape` yang dipanggil CMS: ditangani di mana? (tidak ditemukan di backend)
9. File n8n di `~/Downloads` adalah workflow Mautic. Apakah ada versi workflow scraping di server n8n (`flowscr`, workflow `PB63ZBkTznZVZqlk`) yang **berbeda** dari `social-scraper.json` di repo?

---

## 10. Rollout bertahap

1. **Dry-run (tanpa kode)**, ±1 hari:
   - Buat/gunakan Meta App milik business, lalu buat System User dan beri aset IG (+Page).
   - Generate token, lalu cari IG user id (`/me/accounts?fields=instagram_business_account` untuk cabang A, atau `/me/assigned_instagram_accounts` untuk cabang B).
   - Panggil `GET /{ig-id}/media?fields=id,shortcode,media_product_type,media_url,thumbnail_url,permalink,caption,timestamp,username,media_audio_type&limit=50` lewat Graph API Explorer / curl / node n8n Facebook Graph API.
   - **Ukur:** (a) `caption` & `media_product_type` muncul? (b) % REELS tanpa `media_url`? (c) `shortcode` sama dengan `source_id` di portal? (d) struktur `paging`. (e) coba unduh satu `media_url` (cek format MP4 & expiry di query string).
   - **Go/No-Go** berdasarkan hasil ini.
2. **Keamanan segera:** hapus `cookies/instagram.txt` dari repo dan logout sesi IG terkait. Pindahkan secret hardcoded ke env/credential.
3. **PR scraper-api** (§5.3, §6.7 PR-1) di balik flag `IG_SOURCE=graph|web`, default `web`. Unit test mapping (§5.4) dengan fixture response Graph.
4. **n8n:** update Parse Video List + Download body (§5.5) di workflow staging. Perubahan ini kompatibel mundur karena field tambahan diabaikan scraper lama.
5. **Staging/train:** pastikan perubahan n8n (langkah 4) **sudah live sebelum** flag diganti. Set `IG_SOURCE=graph`, jalankan manual. Verifikasi dedup (tidak ada duplikat dari reel lama), S3 key, transcoding callback, enrichment Gemini, dan tampilan CMS.
6. **Production:** aktifkan `IG_SOURCE=graph`, pantau 1–2 minggu (scraping runs, `videos_failed`, alasan skip).
7. **Cleanup** (§6.7 PR-2, §7): hapus jalur web/cookie, workflow cookie, dan dependensi unofficial. Update README & CLAUDE.md.
8. (Bila token expiring) aktifkan workflow refresh token + alert.

---

## 10b. Hasil dry-run akun dummy (2026-11-12)

Setup: Meta App type **Business** (use case *Other*), product Instagram "API setup with Facebook login", user token dari Graph API Explorer. Scope: `instagram_basic`, `pages_show_list`, `pages_read_engagement`. `business_management` **tidak tersedia** di dropdown dan ternyata **tidak diperlukan**. IG dummy = Business, ter-link ke Page "Audim".

Pelajaran setup:
- App type Consumer atau use case lain (misalnya Fundraiser) → muncul "No permissions available".
- `me/accounts` kosong → Page belum dipilih saat login dialog.
- `instagram_business_account` tidak muncul → IG sudah menjadi aset di Business portfolio, tetapi **belum di-link ke Page**. Dua hal ini berbeda.

Hasil `GET /{ig-id}/media` (2 item):

| Cek | Hasil |
|---|---|
| `caption`, `media_product_type` muncul di Facebook Login | ✅ (menyelesaikan [UNVERIFIED] §4.2 untuk cabang A) |
| `shortcode`, `permalink` (`/reel/<shortcode>/`), `thumbnail_url`, `timestamp` (`2026-05-19T08:22:53+0000`), `username`, `media_audio_type` | ✅ |
| Paging | Cursor `paging.cursors.before/after` (tanpa `next` karena item sedikit) |
| `media_url` bisa diunduh tanpa auth | ✅ HTTP 200, `video/mp4`, avc1 + mp4a |
| Expiry `media_url` | Param `oe` (hex epoch): video **~1 hari** (`6AF70D92` → 2026-11-13 13:16 UTC); thumbnail ~4 hari. Ini membenarkan rekomendasi re-fetch per media id di `/download`. |
| **Resolusi `media_url`** | ⚠️ **360×640** (tag `efg`: `xpv_progressive...C3.360.dash_baseline_3_v1`). Pipeline transcoding menghasilkan 360p + 720p, jadi 720p hasilnya upscale. **Perlu dicek** dengan reel yang diunggah dalam 1080p. |
| Uji ke-2: reel baru diunggah 2026-11-12 (`DfoO_4pBF1M`) | `media_url` = **720×720**, H.264, 9 s, ~564 KB (**~500 kbps**), tag `C3.720.dash_baseline_1_v1`. **Bukan Full HD.** Reel lama tetap 360p. Kesimpulan sementara: varian progressive yang diberikan API maksimal ~720 dengan bitrate rendah. Resolusi file sumber yang diunggah belum diketahui. |
| Pembanding: hasil yt-dlp di S3 staging (`ig_DeiSPsbBiuA.mp4`) | **1080×1920**, **VP9** + AAC, 167.7 s, 32.4 MB (**~1.5 Mbps**). yt-dlp mengambil varian DASH tertinggi. Jalur API (progressive) memberi ≤720 dan ~3× lebih kecil bitrate-nya. Catatan: reel yang dibandingkan berbeda; pembanding reel yang sama baru bisa dilakukan di akun asli. |
| Reel tanpa caption | ✅ Field `caption` **tidak ada sama sekali** di response (bukan string kosong), jadi fallback title wajib ada. |
| Reel musik library (tanpa `media_url`), foto | Belum diuji |

## 11. Referensi

**Meta (diakses 2026-11-11, API v27.0):**
- Instagram Platform overview: https://developers.facebook.com/documentation/instagram-platform/overview
- Instagram API with Unified Login: https://developers.facebook.com/documentation/instagram-platform/instagram-api-with-unified-login
- Unified Login: authentication: https://developers.facebook.com/documentation/instagram-platform/instagram-api-with-unified-login/authentication
- Unified Login: permissions: https://developers.facebook.com/documentation/instagram-platform/instagram-api-with-unified-login/permissions
- IG Media reference: https://developers.facebook.com/documentation/instagram-platform/reference/instagram-media
- IG User Media: https://developers.facebook.com/documentation/instagram-platform/instagram-graph-api/reference/ig-user/media
- Changelog (30 Jul 2026 `media_url` protections; 1 Jun 2026 `media_audio_type`): https://developers.facebook.com/documentation/instagram-platform/changelog
- Business Discovery: https://developers.facebook.com/documentation/instagram-platform/instagram-api-with-facebook-login/business-discovery
- Webhook fields: https://developers.facebook.com/documentation/instagram-platform/webhooks/fields
- refresh_access_token: https://developers.facebook.com/docs/instagram-platform/reference/refresh_access_token
- System users overview: https://developers.facebook.com/docs/business-management-apis/system-users/overview
- System users: install apps & generate tokens: https://developers.facebook.com/docs/business-management-apis/system-users/install-apps-and-generate-tokens
- Rate limiting: https://developers.facebook.com/docs/graph-api/overview/rate-limiting

**n8n:**
- Facebook Graph API node: https://docs.n8n.io/integrations/builtin/app-nodes/n8n-nodes-base.facebookgraphapi/
- Facebook Graph API credentials: https://docs.n8n.io/integrations/builtin/credentials/facebookgraph/

**Pihak ketiga (hanya untuk klaim expiry CDN, tidak otoritatif):**
- https://sociavault.com/blog/how-long-do-social-media-urls-last
- https://apify.com/apify/instagram-post-scraper/issues/cdn-images-expire-kJ1JJ7t5CmS5BkTrT
