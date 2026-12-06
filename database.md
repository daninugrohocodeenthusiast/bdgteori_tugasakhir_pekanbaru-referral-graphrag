# Database Specification (`database.md`)
## Konfigurasi Koneksi Neo4j
- **DBMS Instance:** `PraktikumBasisDataGraf`
- **Database Name:** `bdgteori`
- **Bolt URI:** `bolt://localhost:7687`
- **Total Entitas:** 77 Nodes, 220 Relationships
- **In-Memory GDS Graph:** `'jaringan-rujukan'`

---

### 1. Skema Node (5 Label)
1. **`:Faskes` (32 Nodes - 20 Rumah Sakit, 12 Puskesmas)**
   - `faskes_id` (String, Unique PK): e.g., `'RS01'`, `'PKM09'`
   - `nama_faskes` (String): Nama resmi faskes
   - `kategori` (String): `'RSU'`, `'RS Khusus'`, `'Puskesmas'`
   - `tipe_kelas` (String): `'Tipe A'`, `'Tipe B'`, `'Tipe C'`, `'Tipe D'`, `'FKTP'`
   - `mitra_bpjs` (Boolean): `true` / `false`
   - `wilayah` (String): Kecamatan & Kota/Kabupaten
   - `kapasitas_bed` (Integer): Jumlah tempat tidur
   - `status_igd` (String): `'Tersedia'`, `'Terbatas'`, `'Non-Rawat Inap'`
   - `latitude` (Float), `longitude` (Float)
   - `betweenness_score` (Float - *hasil `gds.betweenness.write`*)
   - `komunitas_id` (Integer - *hasil `gds.louvain.write`*)

2. **`:Poli_Spesialis` (10 Nodes)**
   - `spesialis_id` (String, Unique PK): `'SP01'` .. `'SP10'`
   - `nama_spesialis` (String)
   - `kategori_medis` (String)

3. **`:Alat_Medis` (7 Nodes)**
   - `alat_id` (String, Unique PK): `'AL01'` .. `'AL07'`
   - `nama_alat` (String): e.g., `'Cath Lab'`, `'CT-Scan 128 Slice'`
   - `fungsi_utama` (String)

4. **`:Diagnosis` (10 Nodes)**
   - `icd10_code` (String, Unique PK): e.g., `'I21.9'`, `'I63.9'`
   - `nama_penyakit` (String)
   - `tingkat_urgensi` (String): `'Gawat Darurat'`, `'Segera'`, `'Rujukan Terjadwal'`

5. **`:Catatan_Lapangan` (18 Nodes)**
   - `catatan_id` (String, Unique PK): `'CT01'` .. `'CT18'`
   - `tanggal` (Date)
   - `jenis_laporan` (String): `'Kendala Alat'`, `'Kapasitas & Antrean'`, `'Kesiapan Fasilitas'`, `'Administrasi BPJS'`, `'Kendala Operasional'`
   - `isi_catatan` (String): Teks naratif untuk konteks LLM

---

### 2. Skema Relationship (6 Tipe)
- `(:Faskes)-[:TERHUBUNG_RUJUKAN]->(:Faskes)` (56)
  - Properti: `jarak_km` (Float), `waktu_tempuh_menit` (Integer), `sesuai_jenjang_bpjs` (Boolean), `frekuensi_bulanan` (Integer)
- `(:Faskes)-[:MEMILIKI_SPESIALIS]->(:Poli_Spesialis)` (89)
  - Properti: `jumlah_dokter` (Integer), `status_poli` (`'Buka'` / `'Penuh'`)
- `(:Faskes)-[:MEMILIKI_ALAT]->(:Alat_Medis)` (38)
  - Properti: `status_alat` (`'Aktif'` / `'Maintenance'`)
- `(:Diagnosis)-[:BUTUH_SPESIALIS]->(:Poli_Spesialis)` (10)
- `(:Diagnosis)-[:BUTUH_ALAT]->(:Alat_Medis)` (9)
- `(:Faskes)-[:MEMILIKI_CATATAN]->(:Catatan_Lapangan)` (18)

---

### 3. Template Query Cypher Utama untuk Backend

#### A. Rekomendasi Rujukan Berjenjang (Multi-Hop & Variable-Length `*1..3`)
```cypher
MATCH path = (asal:Faskes)-[:TERHUBUNG_RUJUKAN*1..3]->(tujuan:Faskes)
WHERE toLower(asal.nama_faskes) CONTAINS toLower($nama_asal)
MATCH (d:Diagnosis)
WHERE d.icd10_code = $icd10 OR toLower(d.nama_penyakit) CONTAINS toLower($nama_penyakit)
MATCH (d)-[:BUTUH_SPESIALIS]->(sp:Poli_Spesialis)
MATCH (tujuan)-[rs_sp:MEMILIKI_SPESIALIS]->(sp)
OPTIONAL MATCH (d)-[:BUTUH_ALAT]->(al:Alat_Medis)
OPTIONAL MATCH (tujuan)-[rs_al:MEMILIKI_ALAT]->(al)
WITH path, tujuan, sp, al, rs_sp, rs_al,
     relationships(path) AS rels
WHERE tujuan.mitra_bpjs = true
  AND all(r IN rels WHERE r.sesuai_jenjang_bpjs = true)
  AND rs_sp.status_poli = 'Buka'
  AND (al IS NULL OR rs_al.status_alat = 'Aktif')
OPTIONAL MATCH (tujuan)-[:MEMILIKI_CATATAN]->(cat:Catatan_Lapangan)
RETURN DISTINCT
       [n IN nodes(path) | n.nama_faskes] AS jalur_rujukan,
       length(path) AS jumlah_hop,
       reduce(total = 0, r IN rels | total + r.waktu_tempuh_menit) AS total_waktu_menit,
       tujuan.nama_faskes AS rs_tujuan,
       tujuan.tipe_kelas AS kelas_rs,
       collect(DISTINCT cat.isi_catatan) AS catatan_tujuan
ORDER BY total_waktu_menit ASC;