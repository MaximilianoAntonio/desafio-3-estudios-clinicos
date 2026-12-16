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

app = FastAPI(
    title="Desafío 3 · Estudios Clínicos: Aviso al Médico (EST-01)",
    version="1.0.0",
    description="Servicio de tamizaje clínico con firewall de privacidad pre-inferencia, citas literales verificadas y evaluación cuantitativa.",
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
    return FileResponse(str(index_path))


@app.get("/api/health")
def health() -> Dict[str, Any]:
    return {
        "status": "ok",
        "estudio": "EST-01",
        "fecha_referencia": "2026-12-16",
        "motor_por_defecto": "neuro_simbolico_local_v2",
        "costo_por_nota_usd": 0.0,
    }


@app.get("/api/notas")
def list_notas() -> Dict[str, Any]:
    items = _load_screened_notes()
    return {"total": len(items), "notas": items}


@app.get("/api/adversarias")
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


@app.get("/api/fallos-documentados")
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


@app.get("/api/casos-estres")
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


@app.get("/api/evaluacion")
def get_evaluacion() -> Dict[str, Any]:
    return run_full_evaluation(engine="local", save_outputs=False)


@app.get("/api/datos-faltantes")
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


@app.post("/api/evaluar-nota", response_model=ScreeningResult)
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


@app.post("/api/alertas/{nota_id}/decision", response_model=DoctorDecisionRecord)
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


@app.get("/api/alertas/historial")
def get_doctor_history() -> Dict[str, Any]:
    records = _audit_store.list_records()
    return {"total": len(records), "registros": [r.model_dump() for r in records]}
