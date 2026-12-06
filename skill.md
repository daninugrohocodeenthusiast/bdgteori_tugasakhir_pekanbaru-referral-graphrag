# Engineering Rules & LLM Guardrails (`skill.md`)

### 1. Aturan Pengembangan Backend (Python FastAPI)
- Gunakan **Python 3.10+** dengan **FastAPI**, **Uvicorn**, dan **Pydantic**.
- Seluruh konfigurasi sensitif (`NEO4J_URI`, `NEO4J_USER`, `NEO4J_PASSWORD`, `NEO4J_DATABASE`, `GEMINI_API_KEY`) wajib dimuat dari file `.env` menggunakan `python-dotenv` dan disediakan template `.env.example`.
- Selalu tentukan parameter `database="bdgteori"` saat membuka sesi driver Neo4j (`driver.session(database=NEO4J_DATABASE)`).
- Aktifkan middleware **CORS** (`CORSMiddleware`) pada FastAPI dengan mengizinkan origin frontend Vite (`http://localhost:5173`) agar tidak terjadi error *cross-origin*.
- Gunakan `google-genai` SDK terbaru dengan model `gemini-2.5-flash` untuk kecepatan respons optimal dan dukungan *Structured Outputs* (JSON schema) saat mengekstrak `intent`, `nama_asal`, dan `icd10` / `nama_penyakit` dari pertanyaan pengguna.
- Pastikan seluruh tipe data hasil query Neo4j terkonversi menjadi tipe Python standar (`int`, `float`, `str`, `list`, `dict`) sebelum dikirim sebagai JSON response.
- Tangani error koneksi Neo4j, proyeksi GDS, atau kegagalan parsing query dengan blok `try-except` yang mengembalikan pesan error terstruktur tanpa membuat server *crash*.

### 2. Aturan Pengembangan Frontend (Vue 3)
- Gunakan **Vue 3 Composition API** (`<script setup>`) dengan **Vite** dan **Tailwind CSS**.
- Pisahkan seluruh pemanggilan HTTP API ke backend ke dalam modul terdedikasi `frontend/src/services/api.js` menggunakan `fetch` atau `axios`.
- Render jawaban teks dari LLM menggunakan library parser Markdown (`marked`) agar poin rekomendasi, daftar rumah sakit, dan tabel perbandingan tampil rapi dan mudah dibaca.
- Tampilkan indikator *loading* yang jelas saat sistem sedang mengeksekusi query graf Neo4j dan generasi jawaban LLM, serta tangani pesan error apabila server backend belum menyala.

### 3. Guardrails & System Prompt LLM (*Strict Grounding*)
Seluruh *system prompt* sintesis jawaban LLM di backend wajib mematuhi aturan berikut:
1. **Larangan Halusinasi Entitas:** LLM **dilarang keras** menyebut nama rumah sakit, puskesmas, estimasi waktu tempuh, jarak km, atau skor GDS yang tidak terdapat di dalam `graph_data` hasil eksekusi Neo4j.
2. **Kepatuhan Aturan Rujukan BPJS:** Jika sebuah rumah sakit memiliki `mitra_bpjs = false` (seperti RS Aulia Hospital atau RS Efarina), LLM wajib menegaskan bahwa faskes tersebut tidak dapat digunakan untuk rujukan reguler peserta BPJS Kesehatan.
3. **Transparansi Kendala Operasional:** Jika dalam `notes_context` atau hasil pengecekan RS terdekat terdapat alat medis berstatus `Maintenance` atau catatan lapangan mengenai kepadatan poli/IGD, LLM wajib menyampaikannya secara eksplisit sebagai alasan pemilihan rute alternatif.
4. **Penanganan Data Kosong:** Jika query Neo4j mengembalikan array kosong (`[]`), LLM harus menjawab secara jujur bahwa rute atau data yang diminta tidak ditemukan dalam jaringan graf `bdgteori` saat ini, bukan mengarang rekomendasi.