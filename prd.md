# Product Requirements Document (PRD)
## Sistem Rekomendasi & Analisis Jaringan Rujukan Rumah Sakit Wilayah Pekanbaru Berbasis Basis Data Graf dan LLM

### 1. Latar Belakang & Tujuan Proyek
Sistem rujukan layanan kesehatan di Kota Pekanbaru dan kabupaten penyangga (Kampar, Siak, Pelalawan) melibatkan hierarki fasilitas kesehatan berjenjang (FKTP/Puskesmas → RS Tipe D/C → RS Tipe B) dengan berbagai kendala operasional seperti status kemitraan BPJS, ketersediaan dokter spesialis, status aktif alat medis, serta kepadatan antrean.

Aplikasi ini bertujuan menyediakan asisten tanya-jawab cerdas (*GraphRAG Chatbot*) bagi tenaga medis/petugas IGD dan manajemen kesehatan (Dinas Kesehatan) untuk:
1. Menemukan jalur rujukan rumah sakit tercepat yang sah secara berjenjang dan bermitra dengan BPJS Kesehatan.
2. Mengidentifikasi rumah sakit pusat limpahan rujukan (*bottleneck*) dan klaster koridor wilayah menggunakan algoritma *Graph Data Science* (GDS).
3. Merangkum catatan kendala lapangan (alat rusak/maintenance, jadwal penuh) secara otomatis menggunakan *Large Language Model* (LLM).

### 2. Mengapa Menggunakan Basis Data Graf (Neo4j) Dibanding Tabel Relasional (SQL)?
- **Kedalaman Lompatan Tidak Pasti (*Variable-Length Path*):** Rantai rujukan dari Puskesmas ke RS rujukan akhir dapat menempuh 1 hingga 3 tingkat eskalasi. Pada SQL, query ini memerlukan *Recursive CTE* dan *self-join* berulang yang kompleks, sedangkan pada Neo4j cukup direpresentasikan dengan pola lintasan variabel `[:TERHUBUNG_RUJUKAN*1..3]`.
- **Analisis Topologi Jaringan Bawaan (GDS):** SQL hanya mencocokkan kunci asing (*foreign key*), sedangkan Neo4j GDS menyediakan algoritma *Betweenness Centrality*, *Louvain Community Detection*, dan *Dijkstra Shortest Path* secara native untuk membaca struktur jaringan.
- **Integrasi Konteks Teks untuk LLM (*GraphRAG*):** Relasi langsung antara entitas rumah sakit dan node teks `:Catatan_Lapangan` memudahkan pengambilan konteks spesifik tanpa skema tabel yang kaku.

### 3. Target Pengguna (*User Personas*)
- **Petugas IGD / Admin Rujukan FKTP (Puskesmas):** Membutuhkan rekomendasi rute rujukan darurat tercepat ke RS mitra BPJS yang memiliki dokter spesialis dan alat medis aktif.
- **Analis Operasional / Dinas Kesehatan:** Membutuhkan pemetaan klaster rujukan antarwilayah dan identifikasi rumah sakit yang mengalami beban limpahan pasien tertinggi.

### 4. Fitur Utama Aplikasi
- **F1 - Antarmuka Percakapan Bisnis (Vue 3):** Pengguna dapat mengajukan pertanyaan dalam bahasa Indonesia natural maupun memilih tombol cepat (*quick prompts*) untuk 3 skenario pengujian utama.
- **F2 - Klasifikasi Niat & Ekstraksi Parameter (LLM Router):** Backend menggunakan Gemini API untuk mengenali jenis pertanyaan (Rute Rujukan/Multi-Hop, Shortest Path Darurat, Analisis Bottleneck Centrality, Klaster Louvain, atau Query Eksplorasi Bebas).
- **F3 - Validasi Aturan Rujukan BPJS & Kesiapan Alat (Neo4j):** Sistem memfilter kandidat tujuan berdasarkan `mitra_bpjs = true`, `sesuai_jenjang_bpjs = true`, `status_poli = 'Buka'`, dan `status_alat = 'Aktif'`.
- **F4 - Ringkasan Kendala Operasional (LLM Synthesizer):** Menggabungkan hasil struktur graf dengan teks `:Catatan_Lapangan` menjadi jawaban rekomendasi yang mudah dipahami, disertai panel transparansi query Cypher dan metrik graf.

### 5. Skenario Pengujian 3 Pertanyaan Bisnis
1. **Pertanyaan 1 (Multi-Hop, Variable-Length & Mitigasi Kendala Alat):**
   > *"Pasien peserta BPJS di Puskesmas Tambang (Kampar) mengalami gejala Stroke Iskemik Akut (I63.9) dan membutuhkan dokter spesialis saraf serta fasilitas CT-Scan yang aktif. Melalui jalur rujukan berjenjang yang sah, rumah sakit mana saja yang paling direkomendasikan beserta estimasi waktu tempuhnya, dan apakah ada kendala operasional di rumah sakit terdekat?"*
   - **Ekspektasi Hasil:** Sistem melewati RS Awal Bros Panam (`RS05`) karena alat CT-Scan berstatus `Maintenance` (kalibrasi 7 hari) dan melewati RS Aulia Hospital (`RS09`) karena non-BPJS, lalu merekomendasikan jalur ke `Eka Hospital Pekanbaru` atau `RSUD Arifin Achmad`.
2. **Pertanyaan 2 (GDS Betweenness Centrality & Agregasi Beban):**
   > *"Berdasarkan analisis topologi jaringan rujukan dan volume pasien bulanan, rumah sakit mana yang menjadi titik pusat limpahan rujukan (bottleneck) paling kritis di wilayah Pekanbaru dan sekitarnya, serta masalah kapasitas atau fasilitas apa yang sedang terjadi di sana?"*
   - **Ekspektasi Hasil:** Menampilkan peringkat teratas `betweenness_score` (seperti `RSUD Arifin Achmad` dan `RS Awal Bros Sudirman`) beserta rangkuman catatan lapangan terkait lonjakan IGD dan antrean poli elektif.
3. **Pertanyaan 3 (GDS Louvain Community Detection & Dijkstra Shortest Path):**
   > *"Bagaimana pengelompokan klaster koridor rujukan wilayah yang terbentuk di sekitar Pekanbaru, dan jika terjadi kasus gawat darurat serangan jantung (I21.9) di Puskesmas Bandar Sei Kijang (Pelalawan), rute rujukan tercepat mana yang harus ditempuh menuju rumah sakit dengan fasilitas Cath Lab aktif?"*
   - **Ekspektasi Hasil:** Menampilkan pembagian klaster wilayah dari hasil algoritma Louvain dan jalur Dijkstra tercepat dari `PKM12` menuju RS mitra BPJS dengan `Cath Lab` aktif beserta total menit tempuhnya.

### 6. Keterbatasan Sistem (*Limitations*)
1. Bobot `waktu_tempuh_menit` bersifat statis berdasarkan perhitungan jarak geometris dan kecepatan rata-rata ambulans, belum terhubung dengan kondisi kemacetan lalu lintas *real-time*.
2. Status ketersediaan tempat tidur (`kapasitas_bed`) dan status alat medis (`Aktif`/`Maintenance`) bergantung pada pembaruan database graf dan belum terintegrasi langsung dengan SIMRS atau SIRANAP Kemenkes.
3. Cakupan diagnosis dibatasi pada 10 kode penyakit rujukan utama ICD-10 yang dimodelkan di dalam graf.