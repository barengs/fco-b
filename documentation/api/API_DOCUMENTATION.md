# Sistem Manajemen Tangkapan Ikan FCO - Dokumentasi API

> **Panduan Lengkap Format Request & Response**: Silakan baca berkas utama [DOKUMENTASI_API.md](DOKUMENTASI_API.md) untuk detail payload JSON, status kode, dan respon Bahasa Indonesia per endpoint.

## Gambaran Umum

Dokumen ini menyediakan informasi terperinci tentang API Sistem Manajemen Tangkapan Ikan FCO. API dibangun menggunakan Django REST Framework dan didokumentasikan menggunakan drf-spectacular.

Untuk dokumentasi yang lebih komprehensif tentang integrasi drf-spectacular dengan sistem ini, lihat [DRF_SPECTACULAR_INTEGRATION.md](DRF_SPECTACULAR_INTEGRATION.md).

## URL Dasar

```
http://localhost:8000/api/
```

## Autentikasi

API menggunakan sistem autentikasi bawaan Django. Beberapa endpoint dilindungi dan memerlukan autentikasi.

## Endpoint API

### 1. Modul Fish (Ikan)

#### Spesies Ikan

- `GET /fish/fish-species/` - Daftar semua spesies ikan
- `POST /fish/fish-species/` - Buat spesies ikan baru
- `GET /fish/fish-species/{id}/` - Ambil spesies ikan tertentu
- `PUT /fish/fish-species/{id}/` - Perbarui spesies ikan
- `PATCH /fish/fish-species/{id}/` - Perbarui sebagian spesies ikan
- `DELETE /fish/fish-species/{id}/` - Hapus spesies ikan
- `POST /fish/fish-species/import_species/` - Impor spesies ikan dari CSV

#### Ikan

- `GET /fish/fish/` - Daftar semua ikan
- `POST /fish/fish/` - Buat ikan baru
- `GET /fish/fish/{id}/` - Ambil ikan tertentu
- `PUT /fish/fish/{id}/` - Perbarui ikan
- `PATCH /fish/fish/{id}/` - Perbarui sebagian ikan
- `DELETE /fish/fish/{id}/` - Hapus ikan
- `GET /fish/fish/?species_id={id}` - Filter ikan berdasarkan spesies
- `POST /fish/fish/import_fish/` - Impor ikan dari CSV

### 2. Modul Owners (Pemilik)

#### Pemilik

- `GET /owners/owners/` - Daftar semua pemilik (mendukung `?all=true` tanpa pagination dan `?account_status=pending|active|inactive`)
- `POST /owners/owners/` - Buat pemilik baru (SuperAdmin dapat menyertakan field `create_account`, `account_username`, `account_password`, `account_email`, `account_status`)
- `GET /owners/owners/{id}/` - Ambil pemilik tertentu
- `PUT /owners/owners/{id}/` - Perbarui pemilik
- `PATCH /owners/owners/{id}/` - Perbarui sebagian pemilik
- `DELETE /owners/owners/{id}/` - Hapus pemilik
- `POST /owners/owners/{id}/account-status/` - Aktivasi/nonaktifkan akun owner terkait beserta pengiriman email (khusus SuperAdmin)

#### Nahkoda

- `GET /owners/captains/` - Daftar semua nahkoda (mendukung `?all=true` tanpa pagination dan `?account_status=pending|active|inactive`)
- `POST /owners/captains/` - Buat nahkoda baru
- `GET /owners/captains/{id}/` - Ambil nahkoda tertentu
- `PUT /owners/captains/{id}/` - Perbarui nahkoda
- `PATCH /owners/captains/{id}/` - Perbarui sebagian nahkoda
- `DELETE /owners/captains/{id}/` - Hapus nahkoda
- `POST /owners/captains/{id}/account-status/` - Aktivasi/nonaktifkan akun nahkoda terkait beserta pengiriman email (khusus SuperAdmin)
- `POST /owners/captains/login/` - Login nahkoda menggunakan nomor registrasi kapal

### 3. Modul Ships (Kapal)

Mengelola kapal penangkap ikan dan atributnya (`ShipSerializer` memvalidasi maksimal 1 kapal aktif per nahkoda dan rentang `year_built` antara `1900` hingga tahun berjalan `+ 1`). Akses `GET` ter-scope otomatis untuk `owner` (kapal milik sendiri) dan `captain` (kapal yang dinahkodainya), sedangkan `POST`/`PUT`/`PATCH` mengunci kepemilikan `owner` dan nahkoda armadanya.

Endpoint:

- `GET /ships/ships/` - Daftar kapal (otomatis terfilter per `owner`/`captain` bila non-admin)
- `POST /ships/ships/` - Buat kapal baru (memaksa `owner=request.user.owner` untuk peran pemilik)
- `GET /ships/ships/{id}/` - Ambil kapal tertentu
- `PUT /ships/ships/{id}/` - Perbarui kapal
- `PATCH /ships/ships/{id}/` - Perbarui sebagian kapal
- `DELETE /ships/ships/{id}/` - Hapus kapal
- `GET /ships/ships/by_owner/?owner_id={id}` - Daftar kapal milik pemilik tertentu (anti-IDOR)
- `GET /ships/ships/by_captain/?captain_id={id}` - Daftar kapal milik nahkoda tertentu (anti-IDOR)
- `GET /ships/ships/{id}/catch_reports/` - Dapatkan semua laporan tangkapan untuk kapal tertentu
- `GET /ships/ai-recommendations/` - Rekomendasi produktivitas kapal (ter-scope untuk `owner`/`captain`)
- `POST /ships/predict-quota/` - Prediksi kuota kapal AI LSTM + NSGA-III (`owner`/`captain` dibatasi ke kapal tanggung jawabnya)
- `GET /ships/check-ship/?registration_number={nomor}&role={owner|captain}` - Periksa status pendaftaran kapal (`taken`, `unassigned`, `not_found`)
- `GET /ships/check-captain/?license_number={lisensi}` - Periksa status akun & lisensi nahkoda (`taken`, `unassigned`, `available`)
- `POST /ships/ships/import_ships/` - Impor kapal dari CSV (khusus administrator/staf operasional berizin `ships`)

### 4. Modul Catches (Tangkapan)

Mengelola laporan dan detail tangkapan ikan. Pembacaan dan penulisan (`POST`/`PUT`/`PATCH`) untuk `owner` dan `captain` divalidasi hanya untuk kapal milik/pimpinannya masing-masing (`403 Forbidden` bila menyasar kapal lain).

Endpoint:

- `GET /catches/fish-catches/` - Daftar semua laporan tangkapan ikan (terfilter per peran)
- `POST /catches/fish-catches/` - Buat laporan tangkapan ikan baru
- `GET /catches/fish-catches/{id}/` - Ambil laporan tangkapan ikan tertentu
- `PUT /catches/fish-catches/{id}/` - Perbarui laporan tangkapan ikan
- `PATCH /catches/fish-catches/{id}/` - Perbarui sebagian laporan tangkapan ikan
- `DELETE /catches/fish-catches/{id}/` - Hapus laporan tangkapan ikan

- `GET /catches/catch-details/` - Daftar semua detail tangkapan (terfilter per peran)
- `POST /catches/catch-details/` - Buat detail tangkapan baru
- `GET /catches/catch-details/{id}/` - Ambil detail tangkapan tertentu
- `PUT /catches/catch-details/{id}/` - Perbarui detail tangkapan
- `PATCH /catches/catch-details/{id}/` - Perbarui sebagian detail tangkapan
- `DELETE /catches/catch-details/{id}/` - Hapus detail tangkapan

### Import Data Tangkapan

- `POST /catches/fish-catches-with-details/import_csv/` - Impor data tangkapan ikan dari CSV via API (khusus `admin`/`superadmin`/`is_staff`/`is_superuser`)
- `GET /catches/fish-catches-with-details/download_template/` - Download template CSV untuk import data tangkapan

Management Command untuk Import Data:

- `python manage.py import_catch_data <csv_file> [--dry-run]` - Impor data tangkapan ikan dari CSV dengan auto-creation untuk kapal, owner, captain, dan quota

### 5. Modul Regions (Wilayah)

Mengelola area dan lokasi penangkapan (akses baca terbuka sesuai aturan endpoint, sedangkan perubahan data dibatasi oleh `IsAdminOrRegulatorOrReadOnly`)

Endpoint:

- `GET /regions/fishing-areas/` - Daftar area penangkapan (tambahkan `?all=true` untuk mengambil seluruh 11 WPP NRI tanpa pagination)
- `POST /regions/fishing-areas/` - Buat area penangkapan baru
- `GET /regions/fishing-areas/{id}/` - Ambil area penangkapan tertentu
- `PUT /regions/fishing-areas/{id}/` - Perbarui area penangkapan
- `PATCH /regions/fishing-areas/{id}/` - Perbarui sebagian area penangkapan
- `DELETE /regions/fishing-areas/{id}/` - Hapus area penangkapan
- `GET /regions/fishing-areas/download_template/` - Download template CSV/Excel WPP NRI
- `POST /regions/fishing-areas/import_areas/` - Impor area penangkapan dari CSV/Excel

### 6. Modul Admin (Administrasi)

Mengelola peran pengguna, hak akses, menu sistem, serta verifikasi akun untuk administrator dan Super Administrator KKP

Endpoint:

- `GET /admin/roles/` - Daftar semua peran
- `POST /admin/roles/` - Buat peran baru
- `GET /admin/roles/{id}/` - Ambil peran tertentu
- `PUT /admin/roles/{id}/` - Perbarui peran
- `DELETE /admin/roles/{id}/` - Hapus peran

- `GET /admin/user-roles/` - Daftar semua penugasan peran pengguna
- `POST /admin/user-roles/assign_role/` - Menugaskan peran kepada pengguna

- `GET /admin/menus/` - Daftar semua menu aktif
- `POST /admin/menus/` - Buat menu baru (menolak URL kanonikal duplikat)
- `POST /admin/menus/sync-defaults/` - Sinkronkan katalog menu & peran sistem secara idempoten serta gabungkan duplikat
- `GET /admin/menus/{id}/` - Ambil menu tertentu

- `GET /admin/role-menus/` - Daftar semua penugasan menu peran (`RoleMenu`); peran `superadmin` mendapat akses penuh sistem secara otomatis, sementara peran lain mengikuti aturan `RoleMenu` (kosong bila belum ditetapkan)
- `POST /admin/role-menus/assign_menu/` - Menugaskan menu & izin CRUD (`can_view`, `can_create`, `can_edit`, `can_delete`) kepada peran (khusus `IsSuperAdminRole`)

- `GET /admin/admin-users/` - Daftar pengguna sistem (`superadmin`, `admin`, `regulator`; mendukung filter `?role=superadmin|admin|regulator` dan `?search=...`)
- `GET /admin/admin-users/{id}/` - Detail akun pengguna sistem
- `PATCH /admin/admin-users/{id}/` - Perbarui profil, kata sandi opsional, atau status aktif akun sistem (khusus `IsSuperAdminRole`; tidak bisa menonaktifkan diri sendiri)
- `DELETE /admin/admin-users/{id}/` - Hapus akun sistem beserta pencabutan token (khusus `IsSuperAdminRole`; tidak bisa menghapus diri sendiri)
- `POST /admin/admin-users/register/` - Daftarkan akun admin/superadmin baru
- `POST /admin/admin-users/register_regulator/` - Daftarkan akun regulator baru (`IsAdminRole`: `admin` & `superadmin`)
- `GET /admin/admin-users/pending-accounts/` - Daftar akun `owner` & `captain` beserta `account_status` (`active`, `pending`, `inactive`; mendukung `?all=true|false`, khusus `IsSuperAdminRole`)
- `POST /admin/admin-users/{id}/set-active/` - Aktivasi/nonaktifkan akun beserta reset `is_pending_verification`, pencabutan token, dan email notifikasi (khusus `IsSuperAdminRole`)

### 7. Modul Authentication (`/auth/`)

- `POST /auth/register/` - Pendaftaran mandiri (`owner` / `captain`), membuat akun dalam status menunggu verifikasi (`Diproses`)
- `POST /auth/login/` - Login token (mengembalikan profil & `auto_lock_minutes`); akun tidak aktif mengembalikan `403` terstruktur (`error_code`: `account_pending` atau `account_inactive`)
- `GET /auth/profile/` - Ambil profil pengguna terautentikasi dan preferensi `auto_lock_minutes`
- `PATCH /auth/profile/` - Perbarui profil mandiri pengguna termasuk `auto_lock_minutes` (`0–1440` menit; `0` = nonaktif)
- `POST /auth/change-password/` - Ubah kata sandi pengguna aktif

### 8. Modul Dashboard & Prediksi Potensi WPP AI (`/dashboard/`)

- `GET /dashboard/admin/` - Agregasi dashboard nasional (Admin/Superadmin)
- `GET /dashboard/regulator/` - Radar kepatuhan armada & IoT (Regulator/Admin)
- `GET /dashboard/owner/` - Ringkasan armada & PNBP pemilik kapal
- `GET /dashboard/captain/` - Kuota kapal & riwayat tangkapan nahkoda
- `GET /dashboard/wpp-potential/` - Peringkat dan rekomendasi 11 WPP NRI berbasis model ganda `RandomForestRegressor` (`WppPotentialPredictor`, dengan *cold-start fallback* `historical_aggregation_fallback` jika sampel `< 6`)

### 9. Modul Notifications (`/notifications/`)

- `GET /notifications/` - Ambil notifikasi pengguna & sinkronisasi *live alerts* (`?unread_only=true`, `?search=<query>`, `?limit=50`)
- `POST /notifications/{id}/read/` - Tandai satu notifikasi telah dibaca
- `POST /notifications/read-all/` - Tandai semua notifikasi pengguna telah dibaca
- `DELETE /notifications/{id}/` - *Soft-delete* / dismiss satu notifikasi (`is_dismissed=True` agar tidak muncul ulang)
- `DELETE /notifications/clear/` atau `POST /notifications/clear/` - Bersihkan notifikasi (`?scope=all` atau `?scope=read`)

## Hubungan Data

Sistem ini memiliki hubungan data yang kompleks dan terintegrasi:

### 1. Owner (Pemilik) ↔ Ship (Kapal)

- **Hubungan**: One-to-Many
- **Deskripsi**: Satu pemilik dapat memiliki banyak kapal, tetapi setiap kapal hanya dimiliki oleh satu pemilik.
- **Field**: `owner` di model Ship

### 2. Ship (Kapal) ↔ Captain (Nahkoda)

- **Hubungan**: One-to-Many
- **Deskripsi**: Satu kapal dapat memiliki banyak nahkoda (selama periode waktu berbeda), tetapi setiap nahkoda hanya dikaitkan dengan satu kapal pada satu waktu.
- **Field**: `ship` di model Captain

### 3. Ship (Kapal) ↔ FishCatch (Tangkapan Ikan)

- **Hubungan**: One-to-Many
- **Deskripsi**: Satu kapal dapat memiliki banyak laporan tangkapan ikan, tetapi setiap laporan tangkapan terkait dengan satu kapal.
- **Field**: `ship` di model FishCatch

### 4. FishCatch (Tangkapan Ikan) ↔ CatchDetail (Detail Tangkapan)

- **Hubungan**: One-to-Many
- **Deskripsi**: Satu laporan tangkapan dapat memiliki banyak detail tangkapan, tetapi setiap detail tangkapan terkait dengan satu laporan.
- **Field**: `fish_catch` di model CatchDetail

### 5. FishSpecies (Spesies Ikan) ↔ Fish (Ikan)

- **Hubungan**: One-to-Many
- **Deskripsi**: Satu spesies ikan dapat memiliki banyak variasi ikan, tetapi setiap ikan terkait dengan satu spesies.
- **Field**: `species` di model Fish

### 6. FishingArea (Area Penangkapan) ↔ FishCatch (Tangkapan Ikan)

- **Hubungan**: Many-to-Many
- **Deskripsi**: Satu area penangkapan dapat digunakan dalam banyak laporan tangkapan, dan satu laporan tangkapan dapat mencakup banyak area penangkapan.
- **Field**: `fishing_areas` di model FishCatch (through relationship)

## Model Data

### FishSpecies (Spesies Ikan)

- `name` (string, unik) - Nama spesies ikan
- `scientific_name` (string, opsional) - Nama ilmiah spesies
- `description` (text, opsional) - Deskripsi spesies
- `created_at` (datetime) - Timestamp pembuatan
- `updated_at` (datetime) - Timestamp pembaruan terakhir

### Fish (Ikan)

- `species` (foreign key ke FishSpecies) - Spesies ikan
- `name` (string, opsional) - Nama ikan
- `length` (decimal, opsional) - Panjang ikan dalam cm
- `weight` (decimal, opsional) - Berat ikan dalam kg
- `notes` (text, opsional) - Catatan tambahan
- `created_at` (datetime) - Timestamp pembuatan
- `updated_at` (datetime) - Timestamp pembaruan terakhir

### Owner (Pemilik)

- `name` (string) - Nama pemilik
- `owner_type` (string) - Tipe pemilik (individual atau company)
- `contact_info` (text, opsional) - Informasi kontak
- `email` (email, opsional) - Email pemilik
- `phone` (string, opsional) - Nomor telepon
- `address` (text, opsional) - Alamat pemilik
- `created_at` (datetime) - Timestamp pembuatan
- `updated_at` (datetime) - Timestamp pembaruan terakhir

### Ship (Kapal)

- `name` (string) - Nama kapal
- `registration_number` (string, unik) - Nomor registrasi kapal
- `owner` (foreign key ke Owner) - Pemilik kapal
- `captain` (foreign key ke Captain, opsional) - Nahkoda kapal
- `length` (decimal, opsional) - Panjang kapal dalam meter
- `width` (decimal, opsional) - Lebar kapal dalam meter
- `gross_tonnage` (decimal, opsional) - Tonase kotor kapal
- `year_built` (integer, opsional) - Tahun pembuatan kapal
- `home_port` (string, opsional) - Pelabuhan asal kapal
- `active` (boolean) - Status aktif kapal
- `created_at` (datetime) - Timestamp pembuatan
- `updated_at` (datetime) - Timestamp pembaruan terakhir

### Captain (Nahkoda)

- `name` (string) - Nama nahkoda
- `license_number` (string, unik) - Nomor lisensi nahkoda
- `owner` (foreign key ke Owner) - Pemilik kapal
- `user` (foreign key ke CustomUser, opsional) - Akun pengguna
- `date_of_birth` (date, opsional) - Tanggal lahir
- `contact_info` (text, opsional) - Informasi kontak
- `email` (email, opsional) - Email
- `phone` (string, opsional) - Nomor telepon
- `address` (text, opsional) - Alamat
- `years_of_experience` (integer, opsional) - Tahun pengalaman
- `created_at` (datetime) - Timestamp pembuatan
- `updated_at` (datetime) - Timestamp pembaruan terakhir

### FishCatch (Tangkapan Ikan)

- `ship` (foreign key ke Ship) - Kapal yang melakukan tangkapan
- `catch_date` (date) - Tanggal tangkapan
- `total_weight` (decimal) - Berat total tangkapan dalam kg
- `total_value` (decimal, opsional) - Nilai total tangkapan
- `fishing_areas` (many-to-many ke FishingArea) - Area penangkapan
- `notes` (text, opsional) - Catatan tambahan
- `created_at` (datetime) - Timestamp pembuatan
- `updated_at` (datetime) - Timestamp pembaruan terakhir

### CatchDetail (Detail Tangkapan)

- `fish_catch` (foreign key ke FishCatch) - Laporan tangkapan yang terkait
- `species` (foreign key ke FishSpecies) - Spesies ikan yang ditangkap
- `quantity` (integer) - Jumlah ikan
- `weight` (decimal) - Berat ikan dalam kg
- `value` (decimal, opsional) - Nilai tangkapan
- `notes` (text, opsional) - Catatan tambahan
- `created_at` (datetime) - Timestamp pembuatan
- `updated_at` (datetime) - Timestamp pembaruan terakhir

### FishingArea (Area Penangkapan)

- `name` (string) - Nama area penangkapan
- `code` (string, unik) - Kode area penangkapan
- `description` (text, opsional) - Deskripsi area
- `boundary_coordinates` (text, opsional) - Koordinat batas area (format JSON atau teks)
- `created_at` (datetime) - Timestamp pembuatan
- `updated_at` (datetime) - Timestamp pembaruan terakhir

## Endpoint Import Data

### Import Spesies Ikan

**Endpoint**: `POST /fish/fish-species/import_species/`

**Deskripsi**: Mengimpor data spesies ikan dari format CSV

**Parameter**:

- `csv_data` (string, required): Data CSV dengan header: name,scientific_name,description
- `clear_existing` (boolean, optional, default: false): Jika true, hapus semua spesies ikan yang ada sebelum mengimpor

**Contoh CSV**:

```
name,scientific_name,description
Tuna Sirip Kuning,Thunnus albacares,Tuna dengan sirip kuning yang populer di perairan tropis
Ikan Kakap,Lutjanus campechanus,Ikan laut yang umum ditemukan di perairan hangat
```

### Import Ikan

**Endpoint**: `POST /fish/fish/import_fish/`

**Deskripsi**: Mengimpor data ikan individual dari format CSV

**Parameter**:

- `csv_data` (string, required): Data CSV dengan header: species_name,name,length,weight,notes
- `clear_existing` (boolean, optional, default: false): Jika true, hapus semua ikan yang ada sebelum mengimpor

**Contoh CSV**:

```
species_name,name,length,weight,notes
Tuna Sirip Kuning,Budi,120.5,30.2,Ikan tangkapan pertama
Ikan Kakap,Andi,30.0,2.5,Ikan ukuran sedang
```

### Import Kapal

**Endpoint**: `POST /ships/ships/import_ships/`

**Deskripsi**: Mengimpor data kapal dari format CSV (khusus `admin`/`superadmin`/`is_staff`/`is_superuser` dengan izin tulis modul `ships`)

**Parameter**:

- `csv_data` (string, required): Data CSV dengan header: name,registration_number,owner_name,captain_name,length,width,gross_tonnage,year_built,home_port,active
- `clear_existing` (boolean, optional, default: false): Jika true, hapus semua kapal yang ada sebelum mengimpor

**Contoh CSV**:

```
name,registration_number,owner_name,captain_name,length,width,gross_tonnage,year_built,home_port,active
Test Ship 1,SHIP001,Test Owner,Test Captain,20.5,5.2,100.5,2020,Port A,true
Test Ship 2,SHIP002,Test Owner,,15.0,4.0,75.0,2018,Port B,true
```

### Import Area Penangkapan

**Endpoint**: `POST /regions/fishing-areas/import_areas/`

**Deskripsi**: Mengimpor data area penangkapan dari format CSV

**Parameter**:

- `csv_data` (string, required): Data CSV dengan header: name,code,description,boundary_coordinates
- `clear_existing` (boolean, optional, default: false): Jika true, hapus semua area penangkapan yang ada sebelum mengimpor

**Contoh CSV**:

```
name,code,description,boundary_coordinates
Area Penangkapan Utara,APU-001,Wilayah penangkapan di utara,"[[10.0, 20.0], [10.5, 20.5]]"
Area Penangkapan Selatan,APS-002,Wilayah penangkapan di selatan,"[[15.0, 25.0], [15.5, 25.5]]"
```

### Import Data Tangkapan Ikan

**Management Command**: `python manage.py import_catch_data <csv_file> [--dry-run]`

**Deskripsi**: Mengimpor data tangkapan ikan dari format CSV dengan fitur auto-creation untuk kapal, pemilik, nahkoda, dan kuota yang belum ada di database.

**Fitur Utama**:
- Auto-create kapal jika belum ada berdasarkan `registration_number`
- Auto-create pemilik (owner) jika belum ada berdasarkan `owner_name`
- Auto-create nahkoda (captain) jika belum ada berdasarkan `captain_license`
- Auto-create kuota kapal jika belum ada untuk tahun tangkapan
- Auto-create spesies ikan jika belum ada berdasarkan `fish_species_name`
- Menggunakan serializer yang sama dengan API manual untuk konsistensi validasi dan quota management
- Mendukung multiple spesies ikan per tangkapan dalam satu baris CSV

**Parameter**:

- `csv_file` (string, required): Path ke file CSV yang akan diimpor
- `--dry-run` (boolean, optional): Jika ditambahkan, hanya menampilkan apa yang akan diimpor tanpa benar-benar mengimpor

**Format CSV**:

Header wajib:
```
ship_registration,ship_name,owner_name,captain_name,captain_license,quota_amount,catch_date,catch_type,location_latitude,location_longitude,description,fish_species_name,quantity,unit,value,notes,wpp_name
```

**Contoh CSV**:

```
ship_registration,ship_name,owner_name,captain_name,captain_license,quota_amount,catch_date,catch_type,location_latitude,location_longitude,description,fish_species_name,quantity,unit,value,notes,wpp_name
ABC123,Kapal Maju Jaya,Ahmad Surya,Nahkoda Rahman,LSN123456,50000,2024-01-15,pelagic,-6.2088,106.8456,Tangkapan pagi hari,Tuna Sirip Kuning,150.50,kg,750000,Catch bagus,WPP 711
ABC123,Kapal Maju Jaya,Ahmad Surya,Nahkoda Rahman,LSN123456,50000,2024-01-15,pelagic,-6.2088,106.8456,Tangkapan pagi hari,Ikan Kakap,75.25,kg,375000,Catch sedang,WPP 711
DEF456,Kapal Bahari,PT. Samudra Jaya,Kapten Budi,LSN789012,75000,2024-01-16,demersal,-7.7956,110.3695,Tangkapan sore,Ikan Kerapu,45.00,kg,225000,,WPP 712
```

**Penjelasan Kolom**:

- `ship_registration`: Nomor registrasi kapal (unik)
- `ship_name`: Nama kapal
- `owner_name`: Nama pemilik kapal (akan dibuat jika belum ada)
- `captain_name`: Nama nahkoda
- `captain_license`: Nomor lisensi nahkoda (unik)
- `quota_amount`: Jumlah kuota tahunan kapal (kg)
- `catch_date`: Tanggal tangkapan (format: YYYY-MM-DD)
- `catch_type`: Jenis tangkapan (pelagic/demersal/reef)
- `location_latitude/longitude`: Koordinat lokasi tangkapan
- `description`: Deskripsi tangkapan
- `fish_species_name`: Nama spesies ikan (harus sudah ada di database)
- `quantity`: Jumlah yang ditangkap
- `unit`: Satuan (kg/tons)
- `value`: Nilai monetary (opsional)
- `notes`: Catatan tambahan (opsional)
- `wpp_name`: Nama WPP/Fishing Area (opsional, harus sudah ada di database)

**Contoh Penggunaan**:

```bash
# Dry run untuk test
python manage.py import_catch_data data_tangkapan.csv --dry-run

# Import sebenarnya
python manage.py import_catch_data data_tangkapan.csv
```

**Output Contoh**:

```
Would create owner: Ahmad Surya
Would create captain: Nahkoda Rahman (LSN123456)
Would create ship: Kapal Maju Jaya (ABC123) with owner Ahmad Surya and captain Nahkoda Rahman
Would create quota for Kapal Maju Jaya 2024: 50000.0 kg
Would import: Ship ABC123 - 2024-01-15 - 2 species
Import completed. Success: 2, Errors: 0
```

**Catatan Penting**:

1. **Auto-Creation**: Kapal, owner, captain, quota, dan spesies ikan akan otomatis dibuat jika belum ada
2. **Data Validation**: Hanya WPP yang harus sudah ada di database (opsional)
3. **Quota Management**: Kuota akan otomatis dikurangi sesuai tangkapan yang diimpor
4. **Transactional**: Setiap tangkapan diproses dalam transaksi terpisah
5. **Error Handling**: Jika satu tangkapan gagal, yang lain tetap akan diproses
6. **Dry Run**: Selalu test dengan `--dry-run` terlebih dahulu

### Import Data Tangkapan via API

**Endpoint**: `POST /api/catches/fish-catches-with-details/import_csv/`

**Deskripsi**: Mengimpor data tangkapan ikan dari konten CSV melalui API dengan fitur auto-creation (khusus `admin`/`superadmin`/`is_staff`/`is_superuser`).

**Headers**:
```
Content-Type: application/json
Authorization: Bearer <your-token>
```

**Parameter Body (JSON)**:

```json
{
  "csv_data": "ship_registration,ship_name,owner_name,captain_name,captain_license,quota_amount,catch_date,catch_type,location_latitude,location_longitude,description,fish_species_name,quantity,unit,value,notes,wpp_name\nABC123,Kapal Maju Jaya,Ahmad Surya,Nahkoda Rahman,LSN123456,50000,2024-01-15,pelagic,-6.2088,106.8456,Tangkapan pagi hari,Tuna Sirip Kuning,150.50,kg,750000,Catch bagus,WPP 711",
  "dry_run": false
}
```

**Atau Upload File (multipart/form-data)**:

```
POST /api/catches/fish-catches-with-details/import_csv/
Content-Type: multipart/form-data

csv_file: [file upload]
dry_run: false
```

**Parameter**:
- `csv_data` (string, optional): Konten CSV lengkap dengan header dan data (untuk request JSON)
- `csv_file` (file, optional): File CSV yang akan diupload (untuk multipart/form-data)
- `dry_run` (boolean, optional, default: false): Jika true, hanya menampilkan apa yang akan diimpor tanpa benar-benar mengimpor

**Catatan**: Gunakan salah satu dari `csv_data` atau `csv_file`, tidak perlu keduanya.

**Response Success**:

```json
{
  "total_processed": 2,
  "success_count": 2,
  "error_count": 0,
  "dry_run": false,
  "results": [
    {
      "status": "success",
      "message": "Imported: Ship ABC123 - 2024-01-15"
    },
    {
      "status": "success",
      "message": "Imported: Ship DEF456 - 2024-01-16"
    }
  ]
}
```

**Response dengan Error**:

```json
{
  "total_processed": 2,
  "success_count": 1,
  "error_count": 1,
  "dry_run": false,
  "results": [
    {
      "status": "success",
      "message": "Imported: Ship ABC123 - 2024-01-15"
    },
    {
      "status": "error",
      "message": "Error importing ('DEF456', '2024-01-16', 'demersal', '-7.7956', '110.3695', 'Tangkapan sore'): [\"Fish species 'Ikan Kerapu' not found\"]"
    }
  ]
}
```

### Download Template CSV

**Endpoint**: `GET /api/catches/fish-catches-with-details/download_template/`

**Deskripsi**: Download template CSV yang bisa digunakan untuk mengisi data tangkapan sebelum diimpor.

**Headers**:
```
Authorization: Bearer <your-token>
```

**Response**: File CSV akan didownload dengan nama `catch_data_import_template.csv`

**Contoh Template CSV**:

```csv
ship_registration,ship_name,owner_name,captain_name,captain_license,quota_amount,catch_date,catch_type,location_latitude,location_longitude,description,fish_species_name,quantity,unit,value,notes,wpp_name
ABC123,Kapal Maju Jaya,Ahmad Surya,Nahkoda Rahman,LSN123456,50000,2024-01-15,pelagic,-6.2088,106.8456,Tangkapan pagi hari,Tuna Sirip Kuning,150.50,kg,750000,Catch bagus,WPP 711
ABC123,Kapal Maju Jaya,Ahmad Surya,Nahkoda Rahman,LSN123456,50000,2024-01-15,pelagic,-6.2088,106.8456,Tangkapan pagi hari,Ikan Kakap,75.25,kg,375000,Catch sedang,WPP 711
DEF456,Kapal Bahari,PT. Samudra Jaya,Kapten Budi,LSN789012,75000,2024-01-16,demersal,-7.7956,110.3695,Tangkapan sore,Ikan Kerapu,45.00,kg,225000,,WPP 712
```

**Cara Penggunaan API**:

1. **Download template**: `GET /api/catches/fish-catches-with-details/download_template/`
2. **Isi data** dalam file CSV tersebut
3. **Import via JSON**:
   ```bash
   curl -X POST "http://localhost:8000/api/catches/fish-catches-with-details/import_csv/" \
        -H "Content-Type: application/json" \
        -H "Authorization: Bearer YOUR_TOKEN" \
        -d '{
          "csv_data": "ship_registration,ship_name,...\nABC123,Kapal Maju Jaya,...",
          "dry_run": true
        }'
   ```
4. **Atau import via file upload**:
   ```bash
   curl -X POST "http://localhost:8000/api/catches/fish-catches-with-details/import_csv/" \
        -H "Authorization: Bearer YOUR_TOKEN" \
        -F "csv_file=@catch_data.csv" \
        -F "dry_run=true"
   ```
5. **Verifikasi hasil** dan ulangi tanpa `dry_run` jika sudah benar
