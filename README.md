# Rujukan Pekanbaru — Sistem Analisis Jaringan Rujukan Faskes Berbasis GraphRAG

Sistem pendukung keputusan dan analisis jaringan rujukan fasilitas kesehatan (Faskes) di wilayah Pekanbaru dan sekitarnya berbasis **Graph Retrieval-Augmented Generation (GraphRAG)**. Aplikasi ini memadukan pemodelan graf dan algoritma **Neo4j Graph Data Science (GDS)** dengan **Gemini API** untuk menghasilkan rekomendasi jalur rujukan yang akurat, tervalidasi aturan BPJS, dan bebas halusinasi.

## Fitur Utama & Skenario Analisis

1. **Rujukan Berjenjang BPJS (*Multi-Hop Traversal*)**
   - Menelusuri jalur rujukan sah dari Faskes Tingkat Pertama (Puskesmas) menuju RS rujukan sesuai jenjang BPJS dan ketersediaan dokter spesialis.
   - Memeriksa kendala operasional secara *real-time* (status alat medis *Maintenance* seperti CT-Scan/Cath Lab serta catatan kepadatan IGD).
2. **Deteksi Titik Bottleneck RS (*Betweenness Centrality*)**
   - Menghitung skor sentralitas menggunakan algoritma GDS *Betweenness Centrality* dengan pembobotan `frekuensi_bulanan` untuk mengidentifikasi rumah sakit yang menjadi pusat limpahan pasien paling kritis.
3. **Klaster Koridor & Rute Gawat Darurat (*Louvain & Dijkstra*)**
   - Mengelompokkan koridor rujukan wilayah menggunakan algoritma *Louvain Community Detection*.
   - Menghitung rute tercepat berbasis `waktu_tempuh_menit` menggunakan algoritma *Dijkstra Shortest Path* menuju RS dengan fasilitas gawat darurat aktif.
4. **Graph Inspector (Panel Transparansi)**
   - Menampilkan visualisasi jalur *hop*, skor metrik GDS, pembagian klaster, serta *query* Cypher yang dieksekusi di balik setiap jawaban asisten AI.

## Arsitektur & Tech Stack

- **Graph Database:** Neo4j (`bdgteori`) + Neo4j Graph Data Science (GDS)
- **Backend:** Python, FastAPI, Neo4j Python Driver, Google GenAI SDK (`gemini-3.5-flash-lite`)
- **Frontend:** Vue 3, Vite

## Struktur Direktori

```text
tugasbesar-bdgteori/
├── backend/
│   ├── .env.example        # Template konfigurasi environment
│   ├── config.py           # Konfigurasi koneksi database & API
│   ├── llm_service.py      # Integrasi Gemini API & prompt GraphRAG
│   ├── main.py             # Entry point FastAPI & endpoint API
│   ├── neo4j_service.py    # Query Cypher & eksekusi algoritma GDS
│   └── requirements.txt    # Daftar dependensi Python
├── frontend/
│   ├── src/
│   │   ├── services/api.js # Klien HTTP ke backend FastAPI
│   │   ├── App.vue         # Antarmuka chat asisten & Graph Inspector
│   │   └── main.js
│   └── package.json
├── database.md             # Skema graf & query inisialisasi data Neo4j
├── desain.md               # Spesifikasi desain antarmuka
├── prd.md                  # Product Requirements Document
└── skill.md                # Aturan penalaran & routing GraphRAG
```

## Panduan Instalasi Lokal

### 1. Clone Repository
```bash
git clone [https://github.com/daninugrohocodeenthusiast/bdgteori_tugasakhir_pekanbaru-referral-graphrag.git](https://github.com/daninugrohocodeenthusiast/bdgteori_tugasakhir_pekanbaru-referral-graphrag.git)
cd bdgteori_tugasakhir_pekanbaru-referral-graphrag
```

### 2. Setup Database Neo4j & Proyeksi GDS
1. Buka **Neo4j Desktop**, buat database baru bernama **`bdgteori`**, dan pastikan plugin **Graph Data Science Library** sudah terpasang.
2. Jalankan skrip pembentukan *node* dan *relationship* yang tersedia di file **`database.md`**.
3. Buat proyeksi graf *in-memory* bernama **`jaringan-rujukan`** dengan menjalankan perintah Cypher berikut:
   ```cypher
   CALL gds.graph.project(
     'jaringan-rujukan',
     'Faskes',
     {
       TERHUBUNG_RUJUKAN: {
         orientation: 'NATURAL',
         properties: {
           jarak_km: { defaultValue: 5.0 },
           waktu_tempuh_menit: { defaultValue: 10.0 },
           frekuensi_bulanan: { defaultValue: 1.0 }
         }
       }
     }
   )
   YIELD graphName, nodeCount, relationshipCount;
   ```
   *(Catatan: Proyeksi GDS disimpan di RAM sehingga perlu dijalankan ulang apabila instance Neo4j di-restart).*

### 3. Konfigurasi & Jalankan Backend (FastAPI)
```bash
cd backend
cp .env.example .env
```
Buka file `backend/.env`, lalu isi `NEO4J_PASSWORD` dan `GEMINI_API_KEY` milikmu. Setelah itu, instal dependensi dan jalankan server:
```bash
python -m venv venv
# Windows:
.\venv\Scripts\activate
# macOS/Linux:
# source venv/bin/activate

pip install -r requirements.txt
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

### 4. Jalankan Frontend (Vue 3)
Buka terminal baru pada folder root proyek:
```bash
cd frontend
npm install
npm run dev
```
Akses aplikasi melalui browser di **`http://localhost:5174`**.