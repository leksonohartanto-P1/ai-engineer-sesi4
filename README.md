# Mini Project 2 — News & HR Analytics API

## File utama
- `main.py`: FastAPI, autentikasi API Key/JWT, dan endpoint Mini Project 2.
- `db.py`: query PostgreSQL untuk artikel dan data attrition.
- `requirements.txt`: dependensi.
- `.env.example`: contoh variabel konfigurasi (salin menjadi `.env`).

## Catatan konfigurasi database
Implementasi ini memakai schema `ai_engineer3`, sesuai `db(1).py` dan `transform_attrition.sql` yang dilampirkan.
Nama tabel memakai suffix `leksono3` dari `STUDENT_NAME`:
- `ai_engineer3.articles_leksono3`
- `ai_engineer3.raw_attrition_leksono3`

Pastikan tabel raw attrition sudah dimuat ke PostgreSQL melalui pipeline Session 9/10 sebelum menguji Task 3 dan Task 4.

## Instalasi dan menjalankan
1. Buka terminal di folder ini.
2. Buat virtual environment (opsional tetapi disarankan):
   `python -m venv .venv`
3. Aktifkan:
   Windows PowerShell: `.venv\\Scripts\\Activate.ps1`
4. Install:
   `pip install -r requirements.txt`
5. Salin `.env.example` menjadi `.env`, lalu isi kredensial database dan secret.
6. Jalankan:
   `uvicorn main:app --reload`
7. Buka dokumentasi:
   `http://127.0.0.1:8000/docs`

## Endpoint Mini Project 2
Semua endpoint berikut memerlukan API Key (`X-API-Key`) atau JWT Bearer, kecuali `/` dan `/health`.

- `GET /articles/search`
  Query: `source`, `title`, `date_from`, `date_to`, `page` (default 1), `per_page` (default 10, maksimum 50).
- `GET /articles/stats`
  Total artikel dan jumlah artikel per source.
- `GET /attrition/department/{dept_name}`
  Statistik department dan tiga top earners; 404 bila department tidak ditemukan.
- `GET /attrition/risk-profile`
  Filter high-risk sesuai tiga kriteria tugas; `limit` default 20, maksimum 100.

## Postman
Import `Session11_API.postman_collection.json`. Atur variabel `base_url` menjadi `http://127.0.0.1:8000`.
Isi `api_key`, `client_id`, dan `client_secret` di collection sesuai `.env`.
Untuk membuktikan JWT, jalankan request `POST /token` dahulu lalu gunakan folder/request JWT.

## Catatan keamanan
Jangan mengunggah `.env` ke GitHub. Tambahkan `.env` ke `.gitignore`.
