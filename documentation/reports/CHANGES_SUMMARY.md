# Ringkasan Perubahan - Relasi Kapal, Pemilik, dan Nahkoda

## Perubahan yang Dilakukan

### 1. Model Ship (ships/models.py)

- **Penambahan field `captain`**:
  - Tipe: `ForeignKey` ke model `Captain`
  - Relationship: One-to-Many (satu nahkoda dapat mengoperasikan banyak kapal)
  - `on_delete`: `SET_NULL` (jika nahkoda dihapus, kapal tetap ada tapi field captain menjadi null)
  - `null`: `True` (kapal bisa tidak memiliki nahkoda)
  - `blank`: `True` (field tidak wajib diisi)
  - `related_name`: `'ships'` (untuk akses reverse dari Captain ke Ship)

### 2. Model Captain (owners/models.py)

- **Perbaikan referensi `user`**:
  - Mengubah referensi `'CustomUser'` (string) menjadi `CustomUser` (objek langsung)
  - Memperbaiki error "Related model 'owners.customuser' cannot be resolved"

### 3. Admin Interface (ships/admin.py)

- **Penambahan field `captain`** di `list_display`
- **Penambahan field `captain`** di `list_filter`

### 4. Serializer (ships/serializers.py)

- **Penambahan field `captain_name`** untuk menampilkan nama nahkoda

### 5. ViewSet (ships/views.py)

- **Optimasi query** dengan `select_related('owner', 'captain')` untuk menghindari N+1 query problem

### 6. Migrations

- **0002_ship_captain.py**: Migration untuk menambahkan field captain ke model Ship
- **Perbaikan migration** untuk model Captain

## Hubungan Data yang Terbentuk

### Struktur Relasi

```
Owner (1) ───< Ship (N)
Owner (1) ───< Captain (N)
Captain (1) ───< Ship (N)
```

### Penjelasan Relasi

1. **Owner → Ship**: Satu pemilik dapat memiliki banyak kapal
2. **Owner → Captain**: Satu pemilik dapat mempekerjakan banyak nahkoda
3. **Captain → Ship**: Satu nahkoda dapat mengoperasikan banyak kapal

## Pengujian

### Test Script (test_relationships.py)

Membuat script pengujian yang memverifikasi:

1. Pembuatan owner, captain, user, dan ship berhasil
2. Relasi ship → owner berfungsi dengan benar
3. Relasi ship → captain berfungsi dengan benar
4. Relasi captain → owner berfungsi dengan benar
5. Relasi reverse owner → ships berfungsi dengan benar
6. Relasi reverse captain → ships berfungsi dengan benar
7. Relasi reverse owner → captains berfungsi dengan benar

### Hasil Pengujian

```
Testing relationships...
Created owner: Test Owner
Created user: testcaptain
Created captain: Captain Test
Created ship: Test Ship

Testing relationships:
Ship owner: Test Owner
Ship captain: Captain Test
Captain owner: Test Owner
Owner ships count: 1
Captain ships count: 1

Testing reverse relationships:
First ship of owner: Test Ship
First ship of captain: Test Ship
First captain of owner: Captain Test

All relationships working correctly!
```

## Dokumentasi

### README.md

- Menambahkan penjelasan tentang hubungan data dalam Fitur Utama
- Menambahkan penjelasan tentang modul Owners yang sekarang mencakup nahkoda
- Menambahkan bagian "Hubungan Data" yang menjelaskan semua relasi dalam sistem

### MODEL_RELATIONSHIPS.md

- Membuat diagram ER untuk memvisualisasikan hubungan antar model
- Memberikan penjelasan detail untuk setiap hubungan
- Menyertakan field-field penting dalam setiap model

## Manfaat Perubahan

### 1. Integritas Data

- Hubungan antar entitas lebih jelas dan terstruktur
- Data dapat diakses secara konsisten dari berbagai arah

### 2. Efisiensi Query

- Penggunaan `select_related()` mengurangi jumlah query database
- Akses ke data terkait tidak memerlukan query tambahan

### 3. Kemudahan Pengembangan

- Struktur data yang jelas memudahkan pengembangan fitur baru
- Relasi yang lengkap memungkinkan analisis data yang lebih kompleks

### 4. User Experience

- Data kapal sekarang menampilkan informasi lengkap tentang pemilik dan nahkoda
- Filter berdasarkan nahkoda memudahkan pencarian data

## Kompatibilitas

Perubahan ini:

- Tidak merusak data yang sudah ada
- Tidak mengubah API endpoint yang sudah ada
- Menambahkan fungsionalitas baru tanpa mengganggu yang lama
- Mengikuti pola desain yang konsisten dengan bagian lain dari sistem

---

# Ringkasan Pembaruan Backend: Notifikasi, ML Potensi WPP, Siklus Akun & Validasi Armada

## 1. Sistem Notifikasi Real-Time & Live Alerts (`notifications/`)
- Menambahkan model `Notification` dengan field status baca (`is_read`, `read_at`), penanda hapus aman (`is_dismissed`), `dedupe_key`, `category`, `severity`, `action_url`, dan `metadata`.
- Menyediakan 5 endpoint pada `/api/notifications/`: `GET /api/notifications/` (dengan filter `?unread_only=`, `?search=`, `?limit=` serta pemanggilan `sync_live_alerts_for_user`), `POST .../read/`, `POST .../read-all/`, `DELETE .../<id>/` (*soft-delete* agar alert terhapus tidak muncul ulang), dan `DELETE|POST .../clear/?scope=all|read`.
- Mengintegrasikan `notifications/signals.py` (`pre_save`/`post_save` pada `Ship`, `Quota`, `CatchDetail`) dan trigger `notify_iot_anomaly` serta `notify_pending_account`.

## 2. Prediksi Potensi WPP NRI dengan Dual `RandomForestRegressor` (`catches/`)
- Menambahkan `WppPotentialPredictor` (`catches/infrastructure/wpp_potential_predictor.py`) dan `WppPotentialService` (`catches/application/wpp_potential_service.py`) yang melayani `GET /api/dashboard/wpp-potential/`.
- Menggunakan 9 fitur deret waktu & musiman (`wpp_id`, `month_sin`, `month_cos`, `ships_lag_1`, `trips_lag_1`, `cpue_lag_1`, `trips_momentum`, `rolling_cpue_3m`, `avg_gt_lag_1`) untuk memprediksi intensitas trip (`rf_trips`) dan CPUE (`rf_cpue`), lalu menyusun skor komposit `0–100` (`0.5 * pop_score + 0.5 * cpue_score`), `quota_utilization_pct`, serta `peak_months`.
- Menyediakan *cold-start fallback* (`historical_aggregation_fallback`) ketika sampel latih `< 6` (`MIN_TRAINING_SAMPLES = 6`).

## 3. Autentikasi 3-Status, Profil & Manajemen Akun (`authentication/` & `owners/`)
- Memisahkan penolakan login HTTP `403` menjadi `account_pending` (`pending` / *Diproses*) dan `account_inactive` (`inactive` / *Nonaktif*) di `POST /api/auth/login/`.
- Menambahkan `GET`/`PATCH /api/auth/profile/` dan `POST /api/auth/change-password/`.
- Menambahkan dukungan `?all=true` (tanpa pagination) dan filter `?account_status=` pada `/api/owners/owners/` dan `/api/owners/captains/`, serta endpoint `POST .../account-status/` untuk aktivasi/penonaktifan akun oleh Super Admin lengkap dengan pengiriman email notifikasi.

## 4. Wilayah WPPNRI, Pra-Registrasi & Validasi Kapal (`regions/` & `ships/`)
- Menambahkan parameter `?all=true` pada `GET /api/regions/fishing-areas/` dan menerapkan pembatasan izin penulisan `IsAdminOrRegulatorOrReadOnly`.
- Menambahkan endpoint pra-registrasi `GET /api/ships/check-ship/` & `GET /api/ships/check-captain/` (`AllowAny`, throttled `ship_check`).
- Memperketat validasi `ShipSerializer` agar 1 nahkoda tidak dapat ditugaskan ke dua kapal aktif sekaligus dan `year_built` berada pada rentang `1900` hingga tahun berjalan `+ 1`.

## 5. Kunci Layar Otomatis Terpusat (`auto_lock_minutes` pada `CustomUser`)
- Menambahkan field `auto_lock_minutes` (`PositiveIntegerField(default=0)`) pada model `CustomUser` di `owners/models.py` (migrasi `owners/migrations/0003_customuser_auto_lock_minutes.py`) untuk menyimpan batas waktu tidak aktif (*idle timeout*, `0–1440` menit; `0` = nonaktif) per akun secara terpusat di database.
- Memperluas `ProfileUpdateSerializer`, `AuthApplicationService` (`get_user_profile`, `update_user_profile`, `_create_login_response`, `_build_profile_response`), serta schema/response `GET`/`PATCH /api/auth/profile/` dan `POST /api/auth/login/` agar menyertakan dan memvalidasi `auto_lock_minutes`.
- Menambahkan pengujian unit `test_auto_lock_minutes_persisted_in_profile_and_login` pada `authentication/tests_profile.py`.
