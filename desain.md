# System Architecture & UI Design (`desain.md`)

### 1. Arsitektur Aliran Data (*Hybrid GraphRAG*)
```text
[Vue 3 Frontend]
       │  HTTP POST /api/chat { "question": "..." }
       ▼
[FastAPI Backend]
       ├── 1. LLM Intent & Entity Extractor (Gemini API)
       │      -> Menentukan intent: "RUJUKAN_BERJENJANG" | "BOTTLENECK_GDS" | "KLASTER_DARURAT" | "AGREGASI_INFO" | "TEXT_TO_CYPHER"
       │      -> Mengekstrak parameter: asal_faskes, kode_icd10 / nama_penyakit
       │
       ├── 2. Neo4j Graph Executor (neo4j driver -> bolt://localhost:7687, db="bdgteori")
       │      -> Menjalankan query Cypher / GDS & mengambil raw records + catatan lapangan
       │
       └── 3. LLM Response Synthesizer (Gemini API)
              -> Menyusun jawaban bisnis terstruktur berdasarkan raw records Neo4j
       │
       ▼  HTTP 200 JSON Response
[Vue 3 Frontend] -> Menampilkan pesan jawaban + Kartu Rute + Panel Transparansi Cypher
```

---

### 2. Kontrak API Backend (FastAPI)

#### Endpoint 1: `GET /api/health`
Memeriksa status koneksi ke Neo4j database `bdgteori` dan total entitas graf.
- **Response (`200 OK`):**
```json
{
  "status": "ok",
  "database": "bdgteori",
  "total_nodes": 77,
  "total_relationships": 220
}
```

#### Endpoint 2: `GET /api/overview`
Mengambil ringkasan statistik jaringan rujukan untuk ditampilkan pada *header* atau *sidebar* dashboard Vue (jumlah faskes mitra BPJS, top *bottleneck* RS berdasarkan `betweenness_score`, dan jumlah klaster Louvain `komunitas_id`).
- **Response (`200 OK`):**
```json
{
  "total_faskes": 32,
  "mitra_bpjs_count": 29,
  "top_bottleneck": "RSUD Arifin Achmad",
  "total_clusters": 4
}
```

#### Endpoint 3: `POST /api/chat`
Endpoint utama untuk memproses pertanyaan bisnis pengguna menggunakan alur *Hybrid GraphRAG*.
- **Request Body:**
```json
{
  "question": "Pasien peserta BPJS di Puskesmas Tambang mengalami Stroke Iskemik Akut (I63.9)..."
}
```
- **Response Body (`200 OK`):**
```json
{
  "intent": "RUJUKAN_BERJENJANG",
  "answer": "Berdasarkan aturan rujukan berjenjang BPJS dan kesiapan fasilitas aktif, berikut rekomendasi rujukan dari Puskesmas Tambang...",
  "cypher_used": "MATCH path = (asal:Faskes)-[:TERHUBUNG_RUJUKAN*1..3]->(tujuan:Faskes) ...",
  "graph_data": [
    {
      "jalur_rujukan": ["Puskesmas Tambang", "RSUD Madani Pekanbaru", "Eka Hospital Pekanbaru"],
      "jumlah_hop": 2,
      "total_waktu_menit": 41,
      "rs_tujuan": "Eka Hospital Pekanbaru",
      "kelas_rs": "Tipe B"
    }
  ],
  "notes_context": [
    "Unit CT-Scan 128 Slice di RS Awal Bros Panam sedang dalam proses kalibrasi rutin..."
  ]
}
```

---

### 3. Desain Antarmuka Pengguna (Vue 3 + Tailwind CSS)
- **Tema Visual:** Minimalis medis modern (*Clinical Clean*) dengan palet latar putih (`#FFFFFF`), permukaan abu-abu lembut (`#F8FAFC`), dan aksen hijau-biru medis (*Teal* `#0D9488` / *Emerald* `#059669`).
- **Tata Letak (*Split-Panel Layout*):**
  1. **Header Atas:** Judul aplikasi (*Sistem Rekomendasi Rujukan RS Pekanbaru*), indikator status koneksi aktif ke Neo4j (`bdgteori • 77 Nodes • 220 Rels`), dan ringkasan metrik cepat.
  2. **Panel Kiri / Utama (65% lebar layar - Area Percakapan):**
     - Baris tombol **3 Pertanyaan Uji Bisnis** (sekali klik langsung mengisi dan mengirim pertanyaan uji dari `prd.md` untuk memudahkan demo).
     - Riwayat gelembung percakapan (*User* vs *Asisten Rujukan GraphRAG*) yang me-render format Markdown (tabel perbandingan, poin bernomor, dan teks tebal).
     - Kolom input teks pertanyaan beserta tombol kirim dan indikator *loading* di bagian bawah.
  3. **Panel Kanan (35% lebar layar - *Graph & Cypher Inspector*):**
     - **Kartu Rute & Metrik:** Menampilkan jalur rujukan step-by-step (`Puskesmas` → `RS Tipe C` → `RS Tipe B` beserta estimasi menit), peringkat *Betweenness Centrality*, atau daftar klaster *Louvain* sesuai jenis pertanyaan.
     - **Blok Transparansi Cypher:** Menampilkan query Cypher yang dieksekusi di balik layar beserta data mentah JSON (dapat di-*expand/collapse* sebagai bukti teknis saat presentasi).