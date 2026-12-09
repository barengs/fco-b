# Admin Users Endpoint

## Endpoint

```
GET /api/admin/admin-users/
```

## Description

Mengambil daftar pengguna sistem dengan peran `superadmin`, `admin` (staf), dan `regulator`. Mendukung filter per peran dan pencarian teks:

- `?role=superadmin|admin|regulator` (alias `staff`/`staf` -> `admin`, `pengawas` -> `regulator`)
- `?search=<kata_kunci>` (mencocokkan `username`, `email`, serta `full_name`, `department`, `position`, dan `phone` pada `admin_profile`)

## Authentication

Memerlukan autentikasi pengguna.

## Response

Returns a list of admin users with their profile information.

### Success Response

```json
[
  {
    "id": 1,
    "username": "adminuser",
    "email": "admin@example.com",
    "first_name": "Admin",
    "last_name": "User",
    "role": "admin",
    "is_superuser": false,
    "is_active": true,
    "date_joined": "2023-01-01T00:00:00Z",
    "admin_profile": {
      "full_name": "Admin User Full Name",
      "email": "admin@example.com",
      "phone": "+621234567890",
      "department": "IT Department",
      "position": "System Administrator"
    }
  }
]
```

### Error Response

```json
{
  "detail": "Data autentikasi tidak diberikan."
}
```

Status code: 401

## Permissions

- `GET /api/admin/admin-users/`, `POST /api/admin/admin-users/register/`, dan `POST /api/admin/admin-users/register_regulator/`: Memerlukan `IsAdminRole` (`admin`, `superadmin`, `is_staff`, atau `is_superuser`). Registrasi akun dengan peran `superadmin` hanya diizinkan oleh `IsSuperAdminRole`.
- `PATCH /api/admin/admin-users/{id}/`, `PUT /api/admin/admin-users/{id}/`, `DELETE /api/admin/admin-users/{id}/`, `GET /api/admin/admin-users/pending-accounts/`, & `POST /api/admin/admin-users/{id}/set-active/`: Khusus **`IsSuperAdminRole`** (`superadmin` / `is_superuser`). Super Admin tidak diperbolehkan menghapus atau menonaktifkan akunnya sendiri (`400 Bad Request`).

---

## Endpoint Terkait Manajemen Akun & Verifikasi Admin (`AdminUserViewSet`)

### 1. Daftar Akun Pendaftaran & Status Verifikasi
- **Metode**: `GET`
- **URL**: `/api/admin/admin-users/pending-accounts/`
- **Query Parameter**:
  - `all=true` (default): Mengembalikan semua akun `owner` dan `captain` beserta statusnya.
  - `all=false`: Hanya akun berstatus belum aktif (`is_active=False`).
- **Response (`200 OK`)**:
```json
{
  "results": [
    {
      "id": 12,
      "username": "owner_baru",
      "email": "owner@example.com",
      "role": "owner",
      "full_name": "PT Samudera Jaya",
      "detail": "081234567890",
      "is_active": false,
      "is_pending_verification": true,
      "account_status": "pending",
      "account_status_label": "Diproses",
      "date_joined": "2026-12-05T10:15:00Z"
    }
  ]
}
```
Nilai `account_status`: `active` (`Aktif`), `pending` (`Diproses`), `inactive` (`Nonaktif`).

### 2. Aktivasi / Nonaktifkan Akun Pengguna (`set-active`)
- **Metode**: `POST`
- **URL**: `/api/admin/admin-users/{id}/set-active/`
- **Autentikasi**: `Token` (`IsSuperAdminRole`)
- **Request Body**:
```json
{
  "is_active": true,
  "reason": "Dokumen kepelabuhanan dan registrasi kapal telah terverifikasi."
}
```
- **Perilaku**: Mengubah `is_active`, mereset `is_pending_verification=False`, mencabut seluruh token bila `is_active=false`, serta mengirim email notifikasi melalui `send_account_status_email`.
- **Response (`200 OK`)**:
```json
{
  "message": "Akun owner_baru berhasil diaktifkan.",
  "user_id": 12,
  "username": "owner_baru",
  "is_active": true,
  "email_sent": true
}
```

### 3. Pendaftaran Admin & Regulator
- `POST /api/admin/admin-users/register/` (`AdminRegistrationSerializer`) — Mendaftarkan akun admin beserta `AdminProfile`.
- `POST /api/admin/admin-users/register_regulator/` — Mendaftarkan akun `regulator` beserta `AdminProfile` oleh `admin`.
