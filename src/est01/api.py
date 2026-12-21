"""API FastAPI + micro-consola de evidencia clínica y auditoría EST-01."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles

from est01.alerts import MISSING_NAMES, DoctorAuditStore
from est01.baseline import evaluate_keyword_baseline
from est01.evaluation import (
    load_adversarial_notes,
    load_chilegen_ood_cases,
    load_clinical_notes,
    load_documented_failures,
    load_labels,
    load_stress_24_cases,
    run_full_evaluation,
)
from est01.hl7_export import (
    CRITERION_LOINC_MAP,
    export_cohort_fhir_bundle,
    export_cohort_hl7_v2,
    export_to_fhir_r4,
    export_to_hl7_v2,
)
from est01.pipeline import screen_note
from est01.privacy import redact_pii
from est01.schemas import (
    CRITERION_ORDER,
    ClinicalNoteInput,
    CustomNoteRequest,
    DoctorDecisionRecord,
    DoctorDecisionRequest,
    Hl7CustomExportRequest,
    Hl7Format,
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
        "name": "Interoperabilidad HL7",
        "description": "Exportación estándar HL7 FHIR R4 (Bundle) y HL7 v2.5.1 (ORU^R01) alineada a Norma Técnica N°231 y CIE-10, con 0 PII (CA3) y constancia explícita de la decisión médica tomada (R7).",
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
    "/api/chilegen-estres",
    tags=["Robustez, Estrés y Defensa"],
    summary="Evaluar cohorte OOD de 30 casos sintéticos chilenos (ChileGen Clínico MINSAL/CL-Core)",
)
def list_chilegen_estres() -> Dict[str, Any]:
    rows = load_chilegen_ood_cases()
    items: List[Dict[str, Any]] = []
    for row in rows:
        note = ClinicalNoteInput(
            nota_id=row["nota_id"],
            paciente_id=row["paciente_id"],
            tipo_identificador=row.get("tipo_identificador", "1"),
            sexo_biologico_codigo=row["sexo_biologico_codigo"],
            medico_id=row.get("medico_id", "MED-CG"),
            texto=row["texto"],
        )
        res = screen_note(note, engine="local")
        res.baseline_resultado = evaluate_keyword_baseline(note).resultado
        d = res.model_dump()
        d["etiqueta_real"] = row["resultado_esperado"]
        d["es_etiquetada"] = True
        d["categoria_adversaria"] = f"ChileGen OOD ({row['arquetipo_id']})"
        d["descripcion_adversaria"] = row["escenario"]
        items.append(d)
    return {
        "total": len(items),
        "fuente": "ChileGen Clínico v1.0.0 (MINSAL / HL7 CL-Core · 100% sintético)",
        "notas": items,
    }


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
                loinc = CRITERION_LOINC_MAP[k]
                faltantes.append(
                    {
                        "criterio": k,
                        "nombre": MISSING_NAMES[k],
                        "loinc_codigo": loinc["code"],
                        "loinc_display": loinc["display"],
                        "fhir_recurso": "ServiceRequest",
                        "orden_sugerida": loinc["order_text"],
                    }
                )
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


def _find_note_any_pool(nota_id: str) -> Optional[ClinicalNoteInput]:
    for n in load_clinical_notes():
        if n.nota_id == nota_id:
            return n
    for row in load_adversarial_notes():
        if row["nota_id"] == nota_id:
            return ClinicalNoteInput(
                nota_id=row["nota_id"],
                paciente_id=row["paciente_id"],
                tipo_identificador="7",
                sexo_biologico_codigo=row["sexo_biologico_codigo"],
                medico_id="MED-ADV",
                texto=row["texto"],
            )
    for row in load_stress_24_cases():
        if row["case_id"] == nota_id:
            return ClinicalNoteInput(
                nota_id=row["case_id"],
                paciente_id=row["paciente_id"],
                tipo_identificador="7",
                sexo_biologico_codigo=row["sexo_biologico_codigo"],
                medico_id="MED-QA",
                texto=row["texto"],
            )
    for row in load_documented_failures():
        if row["nota_id"] == nota_id:
            return ClinicalNoteInput(
                nota_id=row["nota_id"],
                paciente_id=row["paciente_id"],
                tipo_identificador="7",
                sexo_biologico_codigo=row["sexo_biologico_codigo"],
                medico_id="MED-DEF",
                texto=row["texto"],
            )
    for row in load_chilegen_ood_cases():
        if row["nota_id"] == nota_id:
            return ClinicalNoteInput(
                nota_id=row["nota_id"],
                paciente_id=row["paciente_id"],
                tipo_identificador=row.get("tipo_identificador", "1"),
                sexo_biologico_codigo=row["sexo_biologico_codigo"],
                medico_id=row.get("medico_id", "MED-CG"),
                texto=row["texto"],
            )
    return None


@app.get(
    "/api/exportar/hl7/{nota_id}",
    tags=["Interoperabilidad HL7"],
    summary="Exportar una nota y la decisión médica tomada en estándar HL7 (FHIR R4 o HL7 v2.5.1)",
)
def export_note_hl7(
    nota_id: str,
    formato: Hl7Format = Query(default="fhir", description="Estándar HL7: 'fhir' (FHIR R4 Bundle) o 'v2' (HL7 v2.5.1 ORU^R01)."),
    download: bool = Query(default=False, description="Si es true, incluye Content-Disposition para descarga de archivo."),
):
    note = _find_note_any_pool(nota_id)
    if note is None:
        raise HTTPException(status_code=404, detail=f"Nota {nota_id} no encontrada.")

    latest_dec = _audit_store.latest_by_note().get(nota_id)
    rev_state = latest_dec.estado if latest_dec else "pendiente"
    redaction = redact_pii(note.texto)
    res = screen_note(note, engine="local", estado_revision=rev_state)

    if formato == "v2":
        hl7_msg = export_to_hl7_v2(res, redaction=redaction, decision=latest_dec)
        headers = {"X-HL7-Standard": "HL7-v2.5.1-ORU-R01"}
        if download:
            headers["Content-Disposition"] = f'attachment; filename="EST01_{nota_id}.hl7"'
        return PlainTextResponse(content=hl7_msg, media_type="text/plain; charset=utf-8", headers=headers)

    bundle = export_to_fhir_r4(res, redaction=redaction, decision=latest_dec)
    headers = {"X-HL7-Standard": "HL7-FHIR-R4"}
    if download:
        headers["Content-Disposition"] = f'attachment; filename="EST01_{nota_id}.fhir.json"'
    return JSONResponse(content=bundle, media_type="application/fhir+json; charset=utf-8", headers=headers)


@app.post(
    "/api/exportar/hl7",
    tags=["Interoperabilidad HL7"],
    summary="Tamizar una nota libre y exportarla en estándar HL7 (FHIR R4 o HL7 v2.5.1) con la decisión tomada",
)
def export_custom_note_hl7(req: Hl7CustomExportRequest):
    if not req.texto.strip():
        raise HTTPException(status_code=422, detail="El texto de la nota clínica no puede estar vacío.")

    pac_id = req.paciente_id.strip() or "PAC-999"
    med_id = req.medico_id.strip() or "MED-01"
    note = ClinicalNoteInput(
        nota_id="CUSTOM-HL7",
        paciente_id=pac_id,
        tipo_identificador="7",
        sexo_biologico_codigo=req.sexo_biologico_codigo,
        medico_id=med_id,
        texto=req.texto,
    )
    redaction = redact_pii(note.texto)
    res = screen_note(note, engine=req.motor, estado_revision=req.estado_decision)

    clean_comment = (
        redact_pii(req.comentario_decision.strip()).sanitized_text
        if req.comentario_decision.strip()
        else ""
    )
    custom_dec: Optional[DoctorDecisionRecord] = None
    if req.estado_decision != "pendiente":
        custom_dec = DoctorDecisionRecord(
            nota_id=note.nota_id,
            paciente_id=pac_id,
            medico_id=med_id,
            estado=req.estado_decision,
            comentario=clean_comment,
            timestamp_utc=datetime.now(timezone.utc).isoformat(),
        )

    if req.formato == "v2":
        hl7_msg = export_to_hl7_v2(res, redaction=redaction, decision=custom_dec)
        return PlainTextResponse(
            content=hl7_msg,
            media_type="text/plain; charset=utf-8",
            headers={"X-HL7-Standard": "HL7-v2.5.1-ORU-R01"},
        )

    bundle = export_to_fhir_r4(res, redaction=redaction, decision=custom_dec)
    return JSONResponse(
        content=bundle,
        media_type="application/fhir+json; charset=utf-8",
        headers={"X-HL7-Standard": "HL7-FHIR-R4"},
    )


@app.get(
    "/api/exportar/hl7",
    tags=["Interoperabilidad HL7"],
    summary="Exportar la cohorte oficial de 60 notas en estándar HL7 (FHIR R4 o HL7 v2.5.1)",
)
def export_cohort_hl7(
    formato: Hl7Format = Query(default="fhir", description="Estándar HL7: 'fhir' o 'v2'."),
):
    notes = load_clinical_notes()
    latest_decisions = _audit_store.latest_by_note()
    items = []
    for n in notes:
        dec = latest_decisions.get(n.nota_id)
        rev_state = dec.estado if dec else "pendiente"
        red = redact_pii(n.texto)
        res = screen_note(n, engine="local", estado_revision=rev_state)
        items.append((res, red, dec))

    if formato == "v2":
        return PlainTextResponse(
            content=export_cohort_hl7_v2(items),
            media_type="text/plain; charset=utf-8",
            headers={"X-HL7-Standard": "HL7-v2.5.1-ORU-R01"},
        )
    return JSONResponse(
        content=export_cohort_fhir_bundle(items),
        media_type="application/fhir+json; charset=utf-8",
        headers={"X-HL7-Standard": "HL7-FHIR-R4"},
    )
