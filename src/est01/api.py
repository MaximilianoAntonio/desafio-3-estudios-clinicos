"""API FastAPI + micro-consola de evidencia clínica y auditoría EST-01."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from est01.alerts import MISSING_NAMES, DoctorAuditStore
from est01.baseline import evaluate_keyword_baseline
from est01.evaluation import (
    load_adversarial_notes,
    load_clinical_notes,
    load_documented_failures,
    load_labels,
    load_stress_24_cases,
    run_full_evaluation,
)
from est01.pipeline import screen_note
from est01.schemas import (
    CRITERION_ORDER,
    ClinicalNoteInput,
    CustomNoteRequest,
    DoctorDecisionRecord,
    DoctorDecisionRequest,
    ScreeningResult,
)

STATIC_DIR = Path(__file__).resolve().parent / "static"

OPENAPI_TAGS = [
    {
        "name": "Tamizaje Clínico",
        "description": "Evaluación de notas clínicas contra los 7 criterios EST-01 con firewall PII pre-inferencia y citas literales verificadas (CA2/CA3).",
    },
    {
        "name": "Equipo Científico y Evaluación",
        "description": "Bandeja de criterios sin verificar (HU3) y benchmark cuantitativo U_clin contra 5 modelos (CA1/CA7).",
    },
    {
        "name": "Robustez, Estrés y Defensa",
        "description": "Suite adversaria de 12 notas, batería de 24 casos de estrés/fallos y 3 casos reales documentados para la defensa.",
    },
    {
        "name": "Auditoría Médica (R7)",
        "description": "Registro auditable append-only de decisiones del médico tratante (visto, acepto_evaluar, descarto).",
    },
    {
        "name": "Sistema",
        "description": "Estado del servicio, versión del motor y costo operativo por nota.",
    },
]

app = FastAPI(
    title="Desafío 3 · Estudios Clínicos: Aviso al Médico (EST-01)",
    version="1.0.0",
    description=(
        "API REST de tamizaje clínico para el estudio ficticio EST-01 (DM2 · CIE-10 E11) "
        "con firewall de privacidad pre-inferencia (CA3), verificación estricta de citas literales (CA2), "
        "abstención selectiva conservadora (CA1) y avisos médicos auditables <= 60 palabras (CA6/R7)."
    ),
    openapi_tags=OPENAPI_TAGS,
)

if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

_audit_store = DoctorAuditStore()


def _load_screened_notes() -> List[Dict[str, Any]]:
    notes = load_clinical_notes()
    labels = load_labels()
    latest_decisions = _audit_store.latest_by_note()
    items: List[Dict[str, Any]] = []
    for n in notes:
        rev_state = latest_decisions[n.nota_id].estado if n.nota_id in latest_decisions else "pendiente"
        res = screen_note(n, engine="local", estado_revision=rev_state)
        base = evaluate_keyword_baseline(n)
        res.baseline_resultado = base.resultado
        d = res.model_dump()
        d["etiqueta_real"] = labels.get(n.nota_id, {}).get("resultado")
        d["es_etiquetada"] = n.nota_id in labels
        d["ultimo_registro_medico"] = (
            latest_decisions[n.nota_id].model_dump() if n.nota_id in latest_decisions else None
        )
        items.append(d)
    return items


@app.get("/", include_in_schema=False)
def root() -> FileResponse:
    index_path = STATIC_DIR / "index.html"
    if not index_path.exists():
        raise HTTPException(status_code=404, detail="Interfaz no encontrada.")
    return FileResponse(str(index_path), headers={"Cache-Control": "no-cache, must-revalidate"})


@app.get(
    "/api/health",
    tags=["Sistema"],
    summary="Estado del servicio y motor activo",
)
def health() -> Dict[str, Any]:
    return {
        "status": "ok",
        "estudio": "EST-01",
        "fecha_referencia": "2026-12-16",
        "motor_por_defecto": "neuro_simbolico_local_v2",
        "costo_por_nota_usd": 0.0,
    }


@app.get(
    "/api/notas",
    tags=["Tamizaje Clínico"],
    summary="Listar y tamizar las 60 notas clínicas oficiales",
)
def list_notas() -> Dict[str, Any]:
    items = _load_screened_notes()
    return {"total": len(items), "notas": items}


@app.get(
    "/api/adversarias",
    tags=["Robustez, Estrés y Defensa"],
    summary="Evaluar las 12 notas adversarias (negaciones, abreviaturas, CIE-10)",
)
def list_adversarias() -> Dict[str, Any]:
    rows = load_adversarial_notes()
    items: List[Dict[str, Any]] = []
    for row in rows:
        note = ClinicalNoteInput(
            nota_id=row["nota_id"],
            paciente_id=row["paciente_id"],
            tipo_identificador="7",
            sexo_biologico_codigo=row["sexo_biologico_codigo"],
            medico_id="MED-ADV",
            texto=row["texto"],
        )
        res = screen_note(note, engine="local")
        res.baseline_resultado = evaluate_keyword_baseline(note).resultado
        d = res.model_dump()
        d["etiqueta_real"] = row["resultado_esperado"]
        d["es_etiquetada"] = True
        d["categoria_adversaria"] = row["categoria"]
        d["descripcion_adversaria"] = row["descripcion"]
        items.append(d)
    return {"total": len(items), "notas": items}


@app.get(
    "/api/fallos-documentados",
    tags=["Robustez, Estrés y Defensa"],
    summary="Listar los 3 fallos reales documentados del asistente (Defensa Build Day)",
)
def list_fallos_documentados() -> Dict[str, Any]:
    rows = load_documented_failures()
    items: List[Dict[str, Any]] = []
    for row in rows:
        note = ClinicalNoteInput(
            nota_id=row["nota_id"],
            paciente_id=row["paciente_id"],
            tipo_identificador="7",
            sexo_biologico_codigo=row["sexo_biologico_codigo"],
            medico_id="MED-DEF",
            texto=row["texto"],
        )
        res = screen_note(note, engine="local")
        res.baseline_resultado = evaluate_keyword_baseline(note).resultado
        d = res.model_dump()
        d["etiqueta_real"] = row["verdad_clinica_real"]
        d["es_etiquetada"] = True
        d["categoria_adversaria"] = row["categoria_fallo"]
        d["descripcion_adversaria"] = row["explicacion_clinica"]
        items.append(d)
    return {"total": len(items), "notas": items}


@app.get(
    "/api/casos-estres",
    tags=["Robustez, Estrés y Defensa"],
    summary="Evaluar la batería de 24 casos de estrés, outliers y fallos reales",
)
def list_casos_estres() -> Dict[str, Any]:
    rows = load_stress_24_cases()
    items: List[Dict[str, Any]] = []
    for row in rows:
        note = ClinicalNoteInput(
            nota_id=row["case_id"],
            paciente_id=row["paciente_id"],
            tipo_identificador="7",
            sexo_biologico_codigo=row["sexo_biologico_codigo"],
            medico_id="MED-QA",
            texto=row["texto"],
        )
        res = screen_note(note, engine="local")
        res.baseline_resultado = evaluate_keyword_baseline(note).resultado
        d = res.model_dump()
        d["etiqueta_real"] = row["verdad_humana"]
        d["es_etiquetada"] = True
        d["categoria_adversaria"] = f"{row['familia']} ({row['tipo_verificacion']})"
        d["descripcion_adversaria"] = row["escenario"]
        items.append(d)
    return {"total": len(items), "notas": items}


@app.get(
    "/api/evaluacion",
    tags=["Equipo Científico y Evaluación"],
    summary="Benchmark cuantitativo U_clin de 5 modelos y garantías CA1–CA6",
)
def get_evaluacion() -> Dict[str, Any]:
    return run_full_evaluation(engine="local", save_outputs=False)


@app.get(
    "/api/datos-faltantes",
    tags=["Equipo Científico y Evaluación"],
    summary="Bandeja de criterios sin verificar por paciente para solicitar datos faltantes (HU3)",
)
def get_datos_faltantes() -> Dict[str, Any]:
    """Bandeja para el equipo científico (HU3): criterios sin información por paciente para solicitar dato faltante."""
    items = _load_screened_notes()
    pendientes: List[Dict[str, Any]] = []
    resumen: Dict[str, int] = {k: 0 for k in CRITERION_ORDER}

    for item in items:
        faltantes: List[Dict[str, str]] = []
        for k in CRITERION_ORDER:
            ev = item["criterios"][k]
            if ev["estado"] == "sin_info":
                resumen[k] += 1
                faltantes.append({"criterio": k, "nombre": MISSING_NAMES[k]})
        if faltantes:
            nombres = ", ".join(f["nombre"] for f in faltantes)
            pendientes.append(
                {
                    "nota_id": item["nota_id"],
                    "paciente_id": item["paciente_id"],
                    "medico_id": item["medico_id"],
                    "resultado": item["resultado"],
                    "resultado_display": item["resultado_display"],
                    "criterios_sin_verificar": faltantes,
                    "accion_sugerida": f"Solicitar para {item['paciente_id']}: {nombres}.",
                }
            )

    return {
        "total_notas_con_faltantes": len(pendientes),
        "resumen_por_criterio": resumen,
        "notas": pendientes,
    }


@app.post(
    "/api/evaluar-nota",
    response_model=ScreeningResult,
    tags=["Tamizaje Clínico"],
    summary="Tamizar una nota clínica libre (firewall PII + 7 criterios + aviso <= 60 palabras)",
)
def evaluate_custom_note(req: CustomNoteRequest) -> ScreeningResult:
    if not req.texto.strip():
        raise HTTPException(status_code=422, detail="El texto de la nota clínica no puede estar vacío.")
    note = ClinicalNoteInput(
        nota_id="CUSTOM-001",
        paciente_id=req.paciente_id.strip() or "PAC-999",
        tipo_identificador="7",
        sexo_biologico_codigo=req.sexo_biologico_codigo,
        medico_id=req.medico_id.strip() or "MED-01",
        texto=req.texto,
    )
    res = screen_note(note, engine=req.motor)
    res.baseline_resultado = evaluate_keyword_baseline(note).resultado
    return res


@app.post(
    "/api/alertas/{nota_id}/decision",
    response_model=DoctorDecisionRecord,
    tags=["Auditoría Médica (R7)"],
    summary="Registrar decisión del médico tratante sobre un aviso (visto, acepto_evaluar, descarto)",
)
def record_doctor_decision(nota_id: str, body: DoctorDecisionRequest) -> DoctorDecisionRecord:
    notes = {n.nota_id: n for n in load_clinical_notes()}
    if nota_id not in notes:
        raise HTTPException(status_code=404, detail=f"Nota {nota_id} no encontrada.")
    note = notes[nota_id]
    return _audit_store.record(
        nota_id=nota_id,
        paciente_id=note.paciente_id,
        medico_id=body.medico_id or note.medico_id,
        estado=body.estado,
        comentario=body.comentario,
    )


@app.get(
    "/api/alertas/historial",
    tags=["Auditoría Médica (R7)"],
    summary="Consultar historial auditable de decisiones médicas (JSONL)",
)
def get_doctor_history() -> Dict[str, Any]:
    records = _audit_store.list_records()
    return {"total": len(records), "registros": [r.model_dump() for r in records]}
