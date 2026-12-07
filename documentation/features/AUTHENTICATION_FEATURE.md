# Fitur Autentikasi untuk Sistem FCO

## Gambaran Umum

Fitur autentikasi ini memungkinkan nahkoda (captain) atau pemilik kapal (owner) untuk masuk ke sistem menggunakan salah satu dari dua metode:

1. **Username** - Metode tradisional menggunakan username dan password
2. **Nomor Registrasi Kapal** - Metode alternatif menggunakan nomor registrasi kapal dan password

## Implementasi Teknis

### 1. Backend Autentikasi Kustom

File: `owners/authentication.py`

Backend autentikasi kustom yang mengimplementasikan logika:

- Pertama mencoba mencocokkan input sebagai username
- Jika tidak ditemukan, mencoba mencocokkan input sebagai nomor registrasi kapal
- Untuk kapal yang ditemukan, mencari pengguna yang terkait (pemilik atau nahkoda)
- Memverifikasi password dan mengembalikan pengguna yang berhasil diautentikasi

### 2. Endpoint API

**URL:** `POST /api/owners/login/`

**Deskripsi:** Endpoint untuk login pengguna dengan username atau nomor registrasi kapal

**Request Body:**

```json
{
  "username": "string", // Bisa berupa username atau nomor registrasi kapal
  "password": "string"
}
```

**Response:**

```json
{
  "token": "string", // Token autentikasi untuk penggunaan di header Authorization
  "user_id": "integer", // ID pengguna
  "username": "string", // Username pengguna
  "is_owner": "boolean", // Apakah pengguna adalah pemilik kapal
  "is_captain": "boolean" // Apakah pengguna adalah nahkoda
}
```

### 3. Konfigurasi

**File:** `fco_project/settings.py`

- Menambahkan `rest_framework.authtoken` ke `INSTALLED_APPS`
- Mengkonfigurasi `AUTHENTICATION_BACKENDS` untuk menggunakan backend kustom
- Mengatur `DEFAULT_AUTHENTICATION_CLASSES` untuk menggunakan token authentication

## Cara Penggunaan

### 1. Login dengan Username

```bash
curl -X POST http://localhost:8000/api/owners/login/ \
  -H "Content-Type: application/json" \
  -d '{
    "username": "testuser",
    "password": "testpass123"
  }'
```

### 2. Login dengan Nomor Registrasi Kapal

```bash
curl -X POST http://localhost:8000/api/owners/login/ \
  -H "Content-Type: application/json" \
  -d '{
    "username": "SHIP001",
    "password": "shippassword"
  }'
```

### 3. Menggunakan Token untuk Request Berikutnya

Setelah login berhasil, gunakan token dalam header Authorization untuk request berikutnya:

```bash
curl -X GET http://localhost:8000/api/ships/ \
  -H "Authorization: Token your_token_here"
```

## Keamanan

- Menggunakan token authentication yang aman
- Password disimpan dengan hashing yang aman
- Backend autentikasi kustom hanya mengembalikan pengguna yang berhasil diverifikasi
- Mendukung semua fitur keamanan bawaan Django

## Catatan Penting

- Pastikan setiap kapal memiliki nomor registrasi yang unik
- Setiap pemilik atau nahkoda harus memiliki akun pengguna (CustomUser) yang terkait
- Token yang diberikan harus disimpan dengan aman di sisi klien

---

## Pembaruan Siklus Hidup Akun 3-Status, Profil & Aktivasi Super Admin

### 1. Validasi Login 3 Status Akun (`POST /api/auth/login/`)
Ketika pengguna memasukkan username/kredensial dan kata sandi yang valid tetapi `is_active` bernilai `False`, API kini membedakan alasan penolakan melalui status HTTP `403 Forbidden`:
- **Status `pending` (Diproses)** — `error_code: "account_pending"`, `account_status: "pending"`: Akun hasil pendaftaran mandiri masih menunggu verifikasi dan aktivasi oleh Super Admin.
- **Status `inactive` (Nonaktif)** — `error_code: "account_inactive"`, `account_status: "inactive"`: Akun telah dinonaktifkan oleh administrator.

### 2. Endpoint Profil Mandiri, Auto-Lock & Ganti Kata Sandi
- `GET /api/auth/profile/` (*Authenticated*): Mengambil profil lengkap pengguna sesuai peran (`owner`, `captain`, `regulator`, `admin`, `superadmin`) beserta `auto_lock_minutes`.
- `PATCH /api/auth/profile/` (*Authenticated*, `ProfileUpdateSerializer`): Memperbarui field profil mandiri (`full_name`, `email`, `phone`, `department`, `position`, `owner_type`, `address`, `contact_info`, `years_of_experience`) serta preferensi kunci layar otomatis terpusat `auto_lock_minutes` (`0–1440` menit; `0` = nonaktif, tersimpan pada model `CustomUser` melalui migrasi `owners.0003_customuser_auto_lock_minutes`).
- `POST /api/auth/change-password/` (*Authenticated*, `ChangePasswordSerializer`): Mengganti kata sandi pengguna aktif (`current_password`, `new_password`, `confirm_password`, minimal 8 karakter).

### 3. Manajemen Akun Owner & Nahkoda di `/api/owners/`
- **Filter & Daftar Lengkap**: `GET /api/owners/owners/?all=true&account_status=pending|active|inactive` dan `GET /api/owners/captains/?all=true&account_status=pending|active|inactive`.
- **Aktivasi / Nonaktifkan Akun (`account-status`)**: `POST /api/owners/owners/<id>/account-status/` dan `POST /api/owners/captains/<id>/account-status/` dengan body `{"is_active": true|false, "reason": "..."}` (khusus Super Admin). Sistem otomatis mengirim email notifikasi status akun melalui `send_account_status_email` dan menyertakan flag `email_sent` pada respons.
- **Field Serializer Terhubung (`AccountLinkedSerializerMixin`)**: Payload `OwnerSerializer` dan `CaptainSerializer` menyertakan status akun terhitung (`account_status`: `active`/`pending`/`inactive` dan `account_status_label`: `Aktif`/`Diproses`/`Nonaktif`), serta menerima field opsional `create_account`, `account_username`, `account_password`, `account_email`, dan `account_status` saat dikelola Super Admin.

### 4. Pengecekan Pra-Registrasi (`AllowAny`, Throttled `ship_check`)
- `GET /api/ships/check-ship/?registration_number=<no>&role=owner|captain`
- `GET /api/ships/check-captain/?license_number=<lisensi>`
Mengembalikan status kepemilikan/aktivasi (`taken`, `unassigned`, `available` / `not_found`) sebelum pengguna mengirimkan formulir pendaftaran mandiri.
