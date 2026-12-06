from datetime import date, datetime, time, timedelta
from functools import lru_cache
from typing import Any

from neo4j import GraphDatabase
from neo4j.graph import Node, Path, Relationship

from config import Settings, get_settings


ROUTING_CYPHER = """
MATCH path = (asal:Faskes)-[:TERHUBUNG_RUJUKAN*1..3]->(tujuan:Faskes)
WHERE toLower(asal.nama_faskes) CONTAINS toLower($nama_asal)
MATCH (d:Diagnosis)
WHERE d.icd10_code = $icd10 OR toLower(d.nama_penyakit) CONTAINS toLower($nama_penyakit)
MATCH (d)-[:BUTUH_SPESIALIS]->(sp:Poli_Spesialis)
MATCH (tujuan)-[rs_sp:MEMILIKI_SPESIALIS]->(sp)
OPTIONAL MATCH (d)-[:BUTUH_ALAT]->(al:Alat_Medis)
OPTIONAL MATCH (tujuan)-[rs_al:MEMILIKI_ALAT]->(al)
WITH path, tujuan, sp, al, rs_sp, rs_al, relationships(path) AS rels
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
ORDER BY total_waktu_menit ASC
LIMIT 20
""".strip()

NEAREST_CHECK_CYPHER = """
MATCH (asal:Faskes)-[r:TERHUBUNG_RUJUKAN]->(near:Faskes)
WHERE toLower(asal.nama_faskes) CONTAINS toLower($nama_asal)
  AND near.tipe_kelas <> 'FKTP'
OPTIONAL MATCH (d:Diagnosis)
WHERE d.icd10_code = $icd10 OR toLower(d.nama_penyakit) CONTAINS toLower($nama_penyakit)
OPTIONAL MATCH (d)-[:BUTUH_SPESIALIS]->(sp:Poli_Spesialis)
OPTIONAL MATCH (near)-[rs_sp:MEMILIKI_SPESIALIS]->(sp)
OPTIONAL MATCH (d)-[:BUTUH_ALAT]->(al:Alat_Medis)
OPTIONAL MATCH (near)-[rs_al:MEMILIKI_ALAT]->(al)
OPTIONAL MATCH (near)-[:MEMILIKI_CATATAN]->(cat:Catatan_Lapangan)
RETURN near.nama_faskes AS nama_faskes,
       near.tipe_kelas AS tipe_kelas,
       near.mitra_bpjs AS mitra_bpjs,
       r.waktu_tempuh_menit AS waktu_tempuh_menit,
       collect(DISTINCT CASE WHEN sp IS NOT NULL THEN
         {nama: sp.nama_spesialis, status: rs_sp.status_poli} END) AS spesialis,
       collect(DISTINCT CASE WHEN al IS NOT NULL THEN
         {nama: al.nama_alat, status: rs_al.status_alat} END) AS alat,
       collect(DISTINCT cat.isi_catatan) AS catatan
ORDER BY waktu_tempuh_menit ASC
LIMIT 5
""".strip()

OVERVIEW_CYPHER = """
CALL {
  MATCH (f:Faskes)
  RETURN count(f) AS total_faskes,
         sum(CASE WHEN f.mitra_bpjs = true THEN 1 ELSE 0 END) AS mitra_bpjs_count
}
CALL {
  OPTIONAL MATCH (f:Faskes)
    WITH f WHERE f.betweenness_score IS NOT NULL
    WITH f ORDER BY f.betweenness_score DESC
    RETURN head(collect(f.nama_faskes)) AS top_bottleneck
}
CALL {
  MATCH (f:Faskes)
  WHERE f.komunitas_id IS NOT NULL
  RETURN count(DISTINCT f.komunitas_id) AS total_clusters
}
RETURN total_faskes, mitra_bpjs_count, top_bottleneck, total_clusters
""".strip()

BOTTLENECK_CYPHER = """
CALL gds.betweenness.stream($graph_name)
YIELD nodeId, score
WITH gds.util.asNode(nodeId) AS f, score
WHERE f:Faskes
OPTIONAL MATCH (f)-[:MEMILIKI_CATATAN]->(cat:Catatan_Lapangan)
RETURN f.nama_faskes AS nama_faskes,
       f.tipe_kelas AS tipe_kelas,
       score AS betweenness_score,
       collect(DISTINCT cat.isi_catatan) AS catatan
ORDER BY betweenness_score DESC
LIMIT 10
""".strip()

LOUVAIN_CYPHER = """
CALL gds.louvain.stream($graph_name)
YIELD nodeId, communityId
WITH gds.util.asNode(nodeId) AS f, communityId
WHERE f:Faskes
RETURN communityId AS komunitas_id,
       collect(f.nama_faskes) AS anggota,
       count(f) AS jumlah_faskes
ORDER BY komunitas_id ASC
""".strip()

CATH_LAB_CANDIDATES_CYPHER = """
MATCH (f:Faskes)-[r:MEMILIKI_ALAT]->(a:Alat_Medis)
WHERE f.mitra_bpjs = true
  AND r.status_alat = 'Aktif'
  AND toLower(a.nama_alat) CONTAINS 'cath lab'
RETURN id(f) AS node_id, f.nama_faskes AS nama_faskes, f.tipe_kelas AS tipe_kelas
ORDER BY f.nama_faskes
""".strip()

FASKES_ID_CYPHER = """
MATCH (f:Faskes)
WHERE toLower(f.nama_faskes) CONTAINS toLower($nama_asal)
RETURN id(f) AS node_id, f.nama_faskes AS nama_faskes
ORDER BY f.nama_faskes
LIMIT 1
""".strip()

DIJKSTRA_CYPHER = """
CALL gds.shortestPath.dijkstra.stream($graph_name, {
  sourceNode: $source_id,
  targetNode: $target_id,
  relationshipWeightProperty: 'waktu_tempuh_menit'
})
YIELD totalCost, nodeIds
RETURN [nodeId IN nodeIds | gds.util.asNode(nodeId).nama_faskes] AS jalur_rujukan,
       totalCost AS total_waktu_menit
""".strip()


def to_python(value: Any) -> Any:
    if value is None or isinstance(value, (str, bool, int, float)):
        return value
    if isinstance(value, (date, datetime, time)):
        return value.isoformat()
    if isinstance(value, timedelta):
        return value.total_seconds()
    if isinstance(value, Node):
        return {key: to_python(item) for key, item in value.items()}
    if isinstance(value, Relationship):
        return {key: to_python(item) for key, item in value.items()}
    if isinstance(value, Path):
        return {
            "nodes": [to_python(node) for node in value.nodes],
            "relationships": [to_python(rel) for rel in value.relationships],
        }
    if isinstance(value, dict):
        return {str(key): to_python(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [to_python(item) for item in value]
    if hasattr(value, "items"):
        return {str(key): to_python(item) for key, item in value.items()}
    return str(value)


class Neo4jService:
    def __init__(self, settings: Settings):
        self.database = settings.neo4j_database
        self.driver = GraphDatabase.driver(
            settings.neo4j_uri,
            auth=(settings.neo4j_user, settings.neo4j_password),
        )

    def close(self) -> None:
        self.driver.close()

    def run(self, query: str, **parameters: Any) -> list[dict[str, Any]]:
        with self.driver.session(database="bdgteori") as session:
            result = session.run(query, **parameters)
            return [to_python(record.data()) for record in result]

    def verify_connectivity(self) -> None:
        self.driver.verify_connectivity()

    def health(self) -> dict[str, Any]:
        records = self.run(
            "MATCH (n) WITH count(n) AS total_nodes "
            "MATCH ()-[r]->() "
            "RETURN total_nodes, count(r) AS total_relationships"
        )
        return records[0] if records else {"total_nodes": 0, "total_relationships": 0}

    def overview(self) -> dict[str, Any]:
        records = self.run(OVERVIEW_CYPHER)
        return records[0] if records else {
            "total_faskes": 0,
            "mitra_bpjs_count": 0,
            "top_bottleneck": None,
            "total_clusters": 0,
        }

    def projection_exists(self) -> bool:
        records = self.run(
            "CALL gds.graph.exists($graph_name) YIELD exists RETURN exists",
            graph_name="jaringan-rujukan",
        )
        return bool(records and records[0].get("exists"))

    def run_intent(
        self,
        intent: str,
        nama_asal: str | None,
        icd10: str | None,
        nama_penyakit: str | None,
        generated_cypher: str | None = None,
    ) -> dict[str, Any]:
        parameters = {
            "nama_asal": nama_asal or "",
            "icd10": icd10,
            "nama_penyakit": nama_penyakit or "",
        }
        if intent == "RUJUKAN_BERJENJANG":
            if not nama_asal or not (icd10 or nama_penyakit):
                raise ValueError("Nama faskes asal dan diagnosis belum berhasil diekstrak dari pertanyaan.")
            routes = self.run(ROUTING_CYPHER, **parameters)
            nearest = self.run(NEAREST_CHECK_CYPHER, **parameters)
            return {
                "graph_data": routes,
                "nearest_checks": nearest,
                "cypher_used": ROUTING_CYPHER + "\n\n-- Pemeriksaan kendala RS terdekat --\n" + NEAREST_CHECK_CYPHER,
            }
        if intent == "BOTTLENECK_GDS":
            if not self.projection_exists():
                raise RuntimeError("Proyeksi GDS 'jaringan-rujukan' tidak tersedia.")
            records = self.run(BOTTLENECK_CYPHER, graph_name="jaringan-rujukan")
            return {"graph_data": records, "nearest_checks": [], "cypher_used": BOTTLENECK_CYPHER}
        if intent == "KLASTER_DARURAT":
            if not self.projection_exists():
                raise RuntimeError("Proyeksi GDS 'jaringan-rujukan' tidak tersedia.")
            clusters = self.run(LOUVAIN_CYPHER, graph_name="jaringan-rujukan")
            source = self.run(FASKES_ID_CYPHER, nama_asal=nama_asal) if nama_asal else []
            candidates = self.run(CATH_LAB_CANDIDATES_CYPHER)
            paths: list[dict[str, Any]] = []
            if source:
                for candidate in candidates:
                    candidate_paths = self.run(
                        DIJKSTRA_CYPHER,
                        graph_name="jaringan-rujukan",
                        source_id=source[0]["node_id"],
                        target_id=candidate["node_id"],
                    )
                    for path in candidate_paths:
                        path["rs_tujuan"] = candidate["nama_faskes"]
                        path["kelas_rs"] = candidate["tipe_kelas"]
                    paths.extend(candidate_paths)
            paths.sort(key=lambda item: item.get("total_waktu_menit", float("inf")))
            return {
                "graph_data": {"klaster": clusters, "rute_darurat": paths[:10]},
                "nearest_checks": [],
                "cypher_used": LOUVAIN_CYPHER + "\n\n" + DIJKSTRA_CYPHER,
            }
        if intent == "AGREGASI_INFO":
            overview = self.overview()
            return {"graph_data": [overview], "nearest_checks": [], "cypher_used": OVERVIEW_CYPHER}
        if intent == "TEXT_TO_CYPHER" and generated_cypher:
            records = self.run(generated_cypher)
            return {"graph_data": records, "nearest_checks": [], "cypher_used": generated_cypher}
        raise ValueError(f"Intent tidak didukung: {intent}")


@lru_cache
def get_neo4j_service() -> Neo4jService:
    return Neo4jService(get_settings())