from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from llm_service import extract_intent, generate_readonly_cypher, synthesize_answer
from neo4j_service import get_neo4j_service


@asynccontextmanager
async def lifespan(_: FastAPI):
    yield
    try:
        get_neo4j_service().close()
    except Exception:
        pass


app = FastAPI(
    title="Sistem Rekomendasi Rujukan RS Pekanbaru",
    version="1.0.0",
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=4000)


@app.get("/api/health")
def health() -> dict[str, Any]:
    try:
        service = get_neo4j_service()
        service.verify_connectivity()
        counts = service.health()
        return {
            "status": "ok",
            "database": "bdgteori",
            "total_nodes": int(counts.get("total_nodes", 0)),
            "total_relationships": int(counts.get("total_relationships", 0)),
        }
    except Exception as error:
        raise HTTPException(
            status_code=503,
            detail={"code": "NEO4J_UNAVAILABLE", "message": str(error)},
        ) from error


@app.get("/api/overview")
def overview() -> dict[str, Any]:
    try:
        data = get_neo4j_service().overview()
        return {
            "total_faskes": int(data.get("total_faskes", 0)),
            "mitra_bpjs_count": int(data.get("mitra_bpjs_count", 0)),
            "top_bottleneck": data.get("top_bottleneck") or "Belum tersedia",
            "total_clusters": int(data.get("total_clusters", 0)),
        }
    except Exception as error:
        raise HTTPException(
            status_code=503,
            detail={"code": "OVERVIEW_UNAVAILABLE", "message": str(error)},
        ) from error


def _collect_notes(graph_data: object, nearest_checks: list[dict[str, object]]) -> list[str]:
    notes: list[str] = []
    entries = graph_data if isinstance(graph_data, list) else []
    for row in entries:
        if isinstance(row, dict):
            for key in ("catatan_tujuan", "catatan"):
                value = row.get(key)
                if isinstance(value, list):
                    notes.extend(item for item in value if isinstance(item, str) and item)
    for check in nearest_checks:
        for key in ("catatan", "alat", "spesialis"):
            value = check.get(key)
            if isinstance(value, list):
                for item in value:
                    if isinstance(item, str) and item:
                        notes.append(item)
                    elif isinstance(item, dict) and item.get("status") in ("Maintenance", "Penuh"):
                        name = item.get("nama", "Fasilitas")
                        notes.append(f"{name}: {item['status']}")
    return list(dict.fromkeys(notes))


@app.post("/api/chat")
def chat(request: ChatRequest) -> dict[str, Any]:
    try:
        extraction = extract_intent(request.question)
        generated_cypher = (
            generate_readonly_cypher(request.question)
            if extraction.intent == "TEXT_TO_CYPHER"
            else None
        )
        result = get_neo4j_service().run_intent(
            extraction.intent,
            extraction.nama_asal,
            extraction.icd10,
            extraction.nama_penyakit,
            generated_cypher,
        )
        graph_data = result["graph_data"]
        nearest_checks = result.get("nearest_checks", [])
        notes_context = _collect_notes(graph_data, nearest_checks)
        answer = synthesize_answer(
            request.question,
            extraction.intent,
            graph_data,
            nearest_checks,
            notes_context,
        )
        return {
            "intent": extraction.intent,
            "answer": answer,
            "cypher_used": result["cypher_used"],
            "graph_data": graph_data,
            "nearest_checks": nearest_checks,
            "notes_context": notes_context,
        }
    except Exception as error:
        message = str(error)
        code = "CHAT_PROCESSING_ERROR"
        if "GEMINI_API_KEY" in message or "Gemini" in message:
            code = "LLM_UNAVAILABLE"
        elif "Neo4j" in message or "GDS" in message or "Proyeksi" in message:
            code = "GRAPH_QUERY_ERROR"
        raise HTTPException(
            status_code=503,
            detail={"code": code, "message": message},
        ) from error