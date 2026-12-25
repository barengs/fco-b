# Sistem Notifikasi Real-Time & Live Alerts (`notifications`)

Dokumentasi teknis modul `notifications` pada backend FCO (Fish Chain Optima). Modul ini menggabungkan notifikasi berbasis kejadian (*event-driven* via Django signals), sinkronisasi peringatan operasional langsung (*live alerts synchronization*), mekanisme *soft-delete* (`is_dismissed`), serta deduplikasi agar peringatan yang sudah dihapus pengguna tidak muncul berulang kali.

---

## Arsitektur & Komponen Utama

| Komponen | Lokasi File | Tanggung Jawab |
| :--- | :--- | :--- |
| **Model** | `notifications/models.py` | Tabel `Notification` dengan dukungan status baca (`is_read`, `read_at`), hapus aman (`is_dismissed`), `dedupe_key`, dan `metadata` JSON |
| **Serializer** | `notifications/serializers.py` | `NotificationSerializer` mengekspor payload notifikasi ke frontend/mobile |
| **Signals** | `notifications/signals.py` | Listener `pre_save` & `post_save` untuk model `Ship`, `Quota`, dan `CatchDetail` (`transaction.on_commit`) |
| **Service** | `notifications/services.py` | Pembuat notifikasi per peran (`notify_*`) dan fungsi `sync_live_alerts_for_user` |
| **API Views & URLs** | `notifications/views.py`, `notifications/urls.py` | Endpoint REST `/api/notifications/*` (didaftarkan di `fco_project/urls.py`) |
| **Unit Tests** | `notifications/tests.py` | `NotificationSystemTests` untuk verifikasi trigger peran, live blockchain alert, search, dismiss, dan clear |

---

## Struktur Model `Notification`

Field utama yang disimpan dan/atau dikirim melalui `NotificationSerializer`:

- `id`: ID unik notifikasi
- `recipient`: Relasi pengguna (`CustomUser`) penerima notifikasi
- `title`: Judul singkat notifikasi
- `message`: Pesan ringkas dan informatif dalam Bahasa Indonesia
- `category`: Kategori notifikasi (`catch`, `quota`, `fleet`, `iot`, `blockchain`, `account`)
- `severity`: Tingkat urgensi (`info`, `success`, `warning`, `critical`)
- `action_url`: Rute halaman tujuan di frontend sesuai peran penerima (mis. `/owner/fleet`, `/captain/ship`, `/regulator/audit`, `/admin/owners`)
- `is_read` & `read_at`: Status sudah dibaca dan stempel waktunya
- `is_dismissed`: Flag *soft-delete* agar record lama dengan `dedupe_key` yang sama tetap tercatat dan tidak diregenerasi ulang oleh `sync_live_alerts_for_user`
- `dedupe_key`: Kunci deduplikasi untuk mencegah notifikasi duplikat dalam rentang waktu tertentu
- `metadata`: Objek JSON kontekstual (mis. `ship_id`, `catch_id`, `quota_pct`, `device_id`, `pending_count`, `block_count`)
- `created_at`: Waktu pembuatan notifikasi

---

## Daftar Endpoint API (`/api/notifications/`)

Seluruh endpoint membutuhkan autentikasi (`Authorization: Token <token>` atau sesi terautentikasi). Setiap pengguna hanya dapat melihat, membaca, dan menghapus notifikasinya sendiri.

### 1. Ambil Daftar Notifikasi & Sinkronisasi Live Alerts
- **Metode**: `GET`
- **URL**: `/api/notifications/`
- **Query Parameter Opsional**:
  - `unread_only=true`: Hanya mengembalikan notifikasi yang belum dibaca (`is_read=False`).
  - `search=<kata_kunci>`: Pencarian teks bebas pada `title` dan `message`.
  - `limit=<angka>`: Membatasi jumlah item yang dikembalikan (default `50`).
- **Perilaku Khusus**: Memanggil `sync_live_alerts_for_user(request.user)` terlebih dahulu untuk memeriksa kondisi live (kuota menipis/habis, kapal tanpa nahkoda, data timbangan IoT `pending`, dan integritas blockchain) sebelum mengambil daftar notifikasi yang `is_dismissed=False`.
- **Response (`200 OK`)**:
```json
{
  "status": "success",
  "unread_count": 2,
  "results": [
    {
      "id": 15,
      "title": "Tangkapan baru masuk",
      "message": "KM Bintang Laut baru bongkar 420 kg Tuna Sirip Kuning.",
      "category": "catch",
      "severity": "success",
      "action_url": "/owner/catches",
      "is_read": false,
      "read_at": null,
      "created_at": "2026-12-01T08:30:00Z",
      "metadata": {
        "ship_id": 1,
        "catch_id": 42
      }
    }
  ]
}
```

### 2. Tandai Satu Notifikasi Telah Dibaca
- **Metode**: `POST`
- **URL**: `/api/notifications/<id>/read/`
- **Response (`200 OK`)**:
```json
{
  "status": "success",
  "unread_count": 1
}
```

### 3. Tandai Seluruh Notifikasi Telah Dibaca
- **Metode**: `POST`
- **URL**: `/api/notifications/read-all/`
- **Response (`200 OK`)**:
```json
{
  "status": "success",
  "unread_count": 0
}
```

### 4. Hapus / Dismiss Satu Notifikasi (Soft-Delete)
- **Metode**: `DELETE`
- **URL**: `/api/notifications/<id>/`
- **Perilaku**: Mengatur `is_dismissed=True` dan `is_read=True` (beserta `read_at`) sehingga notifikasi hilang dari daftar namun tidak dipicu ulang oleh deduplikasi live sync.
- **Response (`200 OK`)**:
```json
{
  "status": "success",
  "unread_count": 0
}
```

### 5. Bersihkan Notifikasi (`clear`)
- **Metode**: `DELETE` atau `POST`
- **URL**: `/api/notifications/clear/`
- **Query Parameter**:
  - `scope=all` (default): Membersihkan seluruh notifikasi milik pengguna yang belum di-dismiss.
  - `scope=read`: Hanya membersihkan notifikasi yang sudah berstatus `is_read=True`.
- **Response (`200 OK`)**:
```json
{
  "status": "success",
  "cleared_count": 4,
  "unread_count": 0
}
```

---

## Pemicu Event-Driven & Live Sync (`services.py` & `signals.py`)

| Fungsi Trigger | Pemicu | Penerima (Role) | Kategori & Kebijakan Dedupe |
| :--- | :--- | :--- | :--- |
| `notify_catch_recorded` | `CatchDetail` baru dibuat | `owner`, `captain`, `admin`, `superadmin` | `catch` — unik per `catch_detail.id` |
| `notify_quota_added` | `Quota` baru atau kapasitas `quota` bertambah | `owner`, `captain` | `quota` (`success`) — tanpa batas dedupe |
| `notify_quota_threshold` | Sisa kuota `<= 15%` (*low*) atau `<= 0` (*empty*) | `owner`, `captain`, `regulator`, `superadmin` | `quota` (`warning`/`critical`) — `dedupe_within_hours=24` |
| `notify_ship_status` | Penugasan `captain` baru pada `Ship`, atau `Ship.active=True` tanpa `captain` | `captain` (penugasan), `owner` (tanpa nahkoda) | `fleet` — `24` jam (penugasan), `72` jam (tanpa nahkoda) |
| `notify_iot_anomaly` | Sensor timbangan mengirim lonjakan tidak stabil | `superadmin`, `admin`, `regulator` | `iot` (`warning`) — `dedupe_within_hours=1` |
| `notify_pending_account` | Pendaftaran mandiri pengguna baru berstatus `Diproses` | `superadmin` | `account` (`info`) — unik per `user_id` |
| `sync_live_alerts_for_user` | Dipanggil otomatis pada `GET /api/notifications/` | Sesuai `role` pengguna yang login | Memeriksa kapal tanpa nahkoda (`owner`), kuota `<= 15%`, `ScaleReading` berstatus `pending` (`superadmin`/`admin`/`regulator`), serta validitas `BlockchainApplicationService().get_status()` (`superadmin`/`regulator`); otomatis melakukan auto-dismiss (`is_dismissed=True`, `is_read=True`) pada alert `blockchain-invalid-*` yang terbuka ketika status rantai kembali `valid: True` |
