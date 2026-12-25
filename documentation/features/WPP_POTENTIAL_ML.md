# Prediksi Potensi Wilayah Penangkapan Ikan / WPP (`WppPotentialPredictor`)

Dokumentasi teknis fitur **Prediksi Potensi Zona Penangkapan (WPP NRI)** berbasis *Machine Learning* menggunakan model ganda **`RandomForestRegressor`** pada aplikasi `catches`. Fitur ini memetakan tren aktivitas armada dan produktivitas perairan untuk menghasilkan peringkat seluruh Wilayah Pengelolaan Perikanan (WPP NRI) dari skor `0` hingga `100`.

---

## Arsitektur Clean Architecture

| Lapisan | Lokasi File | Tanggung Jawab |
| :--- | :--- | :--- |
| **Infrastructure (ML Engine)** | `catches/infrastructure/wpp_potential_predictor.py` | Rekayasa fitur (*feature engineering*), pelatihan *dual* `RandomForestRegressor`, normalisasi skor komposit, penentuan musim puncak, dan *fallback* historis |
| **Application (Service)** | `catches/application/wpp_potential_service.py` | Orkestrasi kueri data, pemanggilan prediktor (`get_rankings`, `get_forecast_summary`) dengan cache 120 detik berbasis state data, dan penyusunan payload respons ringkas |
| **Presentation (View & URL)** | `catches/dashboard_views.py`, `catches/dashboard_urls.py` | Endpoint REST `GET /api/dashboard/wpp-potential/` (`name='dashboard-wpp-potential'`) |
| **Unit Tests** | `catches/tests.py` | `WppPotentialPredictorTestCase` untuk skenario database kosong, *cold-start fallback*, dan model *Random Forest* multi-bulan |

---

## Pipeline Algoritma & Rekayasa Fitur

### 1. Fitur Input (`FEATURE_NAMES` — 9 Fitur)
Model mengekstrak seri waktu bulanan per WPP (`CatchDetail` + `FishCatch` + `Ship`) dengan 9 fitur berikut:

| Nama Fitur | Deskripsi | Tujuan Analitik |
| :--- | :--- | :--- |
| `wpp_id` | ID/kode numerik wilayah penangkapan (`FishingArea`) | Menangkap karakteristik geografis dasar tiap WPP |
| `month_sin` | Transformasi sinus bulan ($\sin(2\pi \cdot \text{bulan}/12)$) | Representasi siklis musim tangkap agar bulan 12 & 1 berdekatan |
| `month_cos` | Transformasi kosinus bulan ($\cos(2\pi \cdot \text{bulan}/12)$) | Pasangan siklis untuk siklus musiman tahunan |
| `ships_lag_1` | Jumlah kapal unik yang beroperasi di WPP pada bulan `t-1` | Mengukur tren kepadatan/minat armada sebelumnya |
| `trips_lag_1` | Jumlah perjalanan/laporan tangkap pada bulan `t-1` | Mengukur frekuensi aktivitas melaut di WPP tersebut |
| `cpue_lag_1` | *Catch Per Unit Effort* rata-rata (kg per trip/upaya) pada bulan `t-1` | Mengukur kelimpahan sumber daya ikan di perairan tersebut |
| `trips_momentum` | Selisih/perubahan jumlah trip dibanding periode sebelumnya | Mendeteksi zona yang sedang naik daun atau mulai sepi |
| `rolling_cpue_3m` | Rata-rata bergerak (*rolling mean*) CPUE 3 bulan terakhir | Menghaluskan fluktuasi harian/bulanan untuk tren jangka menengah |
| `avg_gt_lag_1` | Rata-rata *Gross Tonnage* (GT) kapal aktif pada bulan `t-1` | Menunjukkan kapasitas kelas armada yang menyasar zona terkait |

### 2. Model Ganda (`RandomForestRegressor`) & Hyperparameter
Jika sampel deret waktu lag berjumlah minimal `MIN_TRAINING_SAMPLES = 6`, sistem melatih dua model regresi `scikit-learn` secara independen pada setiap pemanggilan:
- **Estimator Popularitas (`rf_trips`)**: Memprediksi intensitas trip / aktivitas kapal di WPP.
- **Estimator Produktivitas (`rf_cpue`)**: Memprediksi `predicted_cpue_kg` di WPP.
- **Konfigurasi Default (`WppPotentialPredictor.__init__`)**:
  - `n_estimators = 100`
  - `max_depth = 8`
  - `min_samples_leaf = 2`
  - `random_state = 42`

### 3. Perhitungan Skor Komposit & Klasifikasi Level
Prediksi kedua target dinormalisasi menjadi `pop_score` (0–100) dan `cpue_score` (0–100), lalu digabungkan secara seimbang:

$$\text{score} = \text{round}(0.5 \times \text{pop\_score} + 0.5 \times \text{cpue\_score}, 1)$$

Klasifikasi status potensi & warna tampilan dashboard:

| Rentang Skor / Kondisi | `level` | `status_color` |
| :--- | :--- | :--- |
| `score >= 80` | `Sangat Tinggi` | `emerald` |
| `50 <= score < 80` | `Tinggi` | `blue` |
| `0 < score < 50` (ada aktivitas) | `Sedang` | `amber` |
| Belum ada aktivitas penangkapan | `Belum Ada Data` (`score = 0.0`) | `slate` |

Selain skor, setiap WPP juga menghitung:
- `quota_utilization_pct`: Persentase kuota terpakai kapal aktif yang beroperasi di WPP tersebut (`(quota - remaining_quota) / quota * 100`).
- `dominant_species`: Jenis ikan dengan volume tangkapan dominan di WPP terkait.
- `peak_months`: Rentang bulan puncak musiman (atau `"Belum ada data"` jika belum terdapat catatan tangkapan).
- `estimated_monthly_tonnage`: Estimasi tonase hasil tangkap bulanan (satuan ton).

### 4. Mekanisme *Cold-Start Fallback*
- Ketika jumlah sampel data latih `< 6` (`MIN_TRAINING_SAMPLES = 6`) atau library `scikit-learn` tidak aktif, prediktor secara otomatis beralih ke `prediction_method = "historical_aggregation_fallback"`.
- Dalam mode fallback, skor tetap dihitung menggunakan agregasi langsung aktivitas historis (`0.5 * pop_score + 0.5 * cpue_score`) sehingga endpoint tetap aman tanpa crash pada instalasi baru (*zero-crash*) maupun saat data awal masih sedikit.
- Seluruh WPP yang terdaftar di tabel `FishingArea` (11 WPP NRI) tetap dikembalikan dalam array `rankings`, di mana WPP yang belum memiliki riwayat tangkapan berada di urutan bawah dengan `score = 0.0`.

---

## Kontrak Endpoint API

- **Metode**: `GET`
- **URL**: `/api/dashboard/wpp-potential/`
- **Autentikasi**: `Token` (Seluruh peran terautentikasi: Admin, Superadmin, Regulator, Owner, Captain)

### Contoh Response (`200 OK`)
```json
{
  "status": "success",
  "prediction_method": "random_forest",
  "training_samples": 8,
  "feature_importances": {
    "wpp_id": 0.08,
    "month_sin": 0.05,
    "month_cos": 0.04,
    "ships_lag_1": 0.14,
    "trips_lag_1": 0.18,
    "cpue_lag_1": 0.21,
    "trips_momentum": 0.12,
    "rolling_cpue_3m": 0.11,
    "avg_gt_lag_1": 0.07
  },
  "top_recommendation": {
    "wpp_code": "571",
    "wpp_name": "WPP 571",
    "ocean": "Selat Malaka dan Laut Andaman",
    "score": 94.5,
    "level": "Sangat Tinggi",
    "status_color": "emerald",
    "dominant_species": "Tuna Sirip Kuning",
    "peak_months": "Mei",
    "estimated_monthly_tonnage": 14.2,
    "quota_utilization_pct": 60.0,
    "recommendation_reason": "Tren aktivitas kapal dan produktivitas CPUE tertinggi...",
    "prediction_method": "random_forest",
    "active_ships_count": 6,
    "trips_count": 12,
    "predicted_cpue_kg": 1850.0
  },
  "rankings": [
    {
      "wpp_code": "571",
      "wpp_name": "WPP 571",
      "ocean": "Selat Malaka dan Laut Andaman",
      "score": 94.5,
      "level": "Sangat Tinggi",
      "status_color": "emerald",
      "dominant_species": "Tuna Sirip Kuning",
      "peak_months": "Mei",
      "estimated_monthly_tonnage": 14.2,
      "quota_utilization_pct": 60.0,
      "recommendation_reason": "...",
      "prediction_method": "random_forest",
      "active_ships_count": 6,
      "trips_count": 12,
      "predicted_cpue_kg": 1850.0
    }
  ]
}
```
