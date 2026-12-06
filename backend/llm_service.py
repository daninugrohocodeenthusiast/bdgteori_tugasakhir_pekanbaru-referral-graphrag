import re
from typing import Literal

from google import genai
from google.genai import types
from pydantic import BaseModel, Field

from config import get_settings

GEMINI_MODEL = "gemini-3.5-flash-lite"

Intent = Literal[
    "RUJUKAN_BERJENJANG",
    "BOTTLENECK_GDS",
    "KLASTER_DARURAT",
    "AGREGASI_INFO",
    "TEXT_TO_CYPHER",
]


class IntentExtraction(BaseModel):
    intent: Intent
    nama_asal: str | None = None
    icd10: str | None = None
    nama_penyakit: str | None = None


class CypherExtraction(BaseModel):
    cypher: str = Field(description="Satu query Cypher baca-saja untuk skema yang diberikan")


INTENT_PROMPT = """
Klasifikasikan pertanyaan ke tepat satu intent:
RUJUKAN_BERJENJANG untuk pencarian rute rujukan dengan diagnosis, spesialis, atau alat;
BOTTLENECK_GDS untuk betweenness centrality, bottleneck, atau limpahan;
KLASTER_DARURAT untuk analisis Louvain/klaster, atau rute darurat shortest-path;
AGREGASI_INFO untuk ringkasan statistik jaringan;
TEXT_TO_CYPHER untuk eksplorasi data graf lainnya.
Ekstrak nama faskes asal, kode ICD-10, dan nama penyakit jika disebutkan. Isi null jika tidak diketahui.
Jangan menjawab pertanyaan bisnis.
""".strip()

SCHEMA_PROMPT = """
Skema Neo4j yang boleh dibaca: Faskes(faskes_id, nama_faskes, kategori, tipe_kelas,
mitra_bpjs, wilayah, kapasitas_bed, status_igd, betweenness_score, komunitas_id),
Poli_Spesialis(spesialis_id, nama_spesialis, kategori_medis), Alat_Medis(alat_id,
nama_alat, fungsi_utama), Diagnosis(icd10_code, nama_penyakit, tingkat_urgensi),
Catatan_Lapangan(catatan_id, tanggal, jenis_laporan, isi_catatan), dan relasi
TERHUBUNG_RUJUKAN, MEMILIKI_SPESIALIS, MEMILIKI_ALAT, BUTUH_SPESIALIS,
BUTUH_ALAT, MEMILIKI_CATATAN. Buat satu query Cypher read-only yang relevan,
batasi hasil maksimal 50 baris, jangan gunakan CALL, subquery, prosedur, atau mutasi.
""".strip()

SYNTHESIS_SYSTEM_PROMPT = """
Anda adalah asisten analisis jaringan rujukan rumah sakit Pekanbaru. Jawab dalam
Bahasa Indonesia, ringkas, terstruktur, dan hanya berdasarkan payload Neo4j yang
diberikan. Dilarang menyebut nama fasilitas, rute, waktu, jarak, status, diagnosis,
atau skor GDS yang tidak ada di graph_data atau nearest_checks. Jangan menyimpulkan
data yang tidak tersedia. Tegaskan jika mitra_bpjs false sehingga tidak dapat
digunakan untuk rujukan reguler peserta BPJS. Sampaikan secara eksplisit alat
Maintenance dan catatan kepadatan poli/IGD dari notes_context sebagai alasan
mempertimbangkan alternatif. Jika data relevan kosong, katakan bahwa data/rute
tidak ditemukan dalam graf bdgteori saat ini. Jangan memberi diagnosis atau
anjuran medis di luar informasi rute pada payload.
""".strip()


def _client() -> genai.Client:
    api_key = get_settings().gemini_api_key
    if not api_key or api_key == "api_key_gemini_kamu":
        raise RuntimeError("GEMINI_API_KEY belum dikonfigurasi di backend/.env.")
    return genai.Client(api_key=api_key)


def _parse_response(response: object, model: type[BaseModel]) -> BaseModel:
    parsed = getattr(response, "parsed", None)
    if isinstance(parsed, model):
        return parsed
    text = getattr(response, "text", None)
    if not text:
        raise RuntimeError("Gemini mengembalikan respons kosong.")
    return model.model_validate_json(text)


def extract_intent(question: str) -> IntentExtraction:
    with _client() as client:
        response = client.models.generate_content(
            model=GEMINI_MODEL,
            contents=question,
            config=types.GenerateContentConfig(
                system_instruction=INTENT_PROMPT,
                response_mime_type="application/json",
                response_schema=IntentExtraction,
                temperature=0,
            ),
        )
    return _parse_response(response, IntentExtraction)  # type: ignore[return-value]


def generate_readonly_cypher(question: str) -> str:
    with _client() as client:
        response = client.models.generate_content(
            model=GEMINI_MODEL,
            contents=question,
            config=types.GenerateContentConfig(
                system_instruction=SCHEMA_PROMPT,
                response_mime_type="application/json",
                response_schema=CypherExtraction,
                temperature=0,
            ),
        )
    extraction = _parse_response(response, CypherExtraction)
    return validate_readonly_cypher(extraction.cypher)  # type: ignore[attr-defined]


def validate_readonly_cypher(query: str) -> str:
    query = re.sub(r"```(?:cypher)?\s*|```", "", query, flags=re.IGNORECASE).strip()
    query = query.rstrip(";").strip()
    if ";" in query or not re.match(r"^(MATCH|OPTIONAL\s+MATCH)\b", query, re.IGNORECASE):
        raise ValueError("Query eksplorasi harus satu query yang dimulai dengan MATCH.")
    forbidden = re.compile(
        r"\b(CALL|CREATE|MERGE|DELETE|DETACH|SET|REMOVE|DROP|LOAD\s+CSV|FOREACH|UNION)\b",
        re.IGNORECASE,
    )
    if forbidden.search(query) or "//" in query or "/*" in query or "*/" in query:
        raise ValueError("Query eksplorasi hanya boleh membaca data tanpa prosedur atau mutasi.")
    if not re.search(r"\bRETURN\b", query, re.IGNORECASE):
        raise ValueError("Query eksplorasi harus memiliki klausa RETURN.")
    if not re.search(r"\bLIMIT\s+\d+\b", query, re.IGNORECASE):
        query += "\nLIMIT 50"
    return query


def synthesize_answer(
    question: str,
    intent: str,
    graph_data: object,
    nearest_checks: list[dict[str, object]],
    notes_context: list[str],
) -> str:
    with _client() as client:
        response = client.models.generate_content(
            model=GEMINI_MODEL,
            contents=(
                f"Pertanyaan pengguna:\n{question}\n\nIntent: {intent}\n"
                f"graph_data: {graph_data}\nnearest_checks: {nearest_checks}\n"
                f"notes_context: {notes_context}"
            ),
            config=types.GenerateContentConfig(
                system_instruction=SYNTHESIS_SYSTEM_PROMPT,
                temperature=0.2,
            ),
        )
    answer = getattr(response, "text", None)
    if not answer:
        raise RuntimeError("Gemini tidak menghasilkan jawaban.")
    return answer.strip()