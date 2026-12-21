"""Orquestador extremo a extremo: Firewall PII -> Motor Clínico -> Verificador -> Aviso Médico."""

from __future__ import annotations

import time
from datetime import date
from typing import Literal

from est01.alerts import build_doctor_alert
from est01.engines.gemini_adapter import run_gemini_with_fallback
from est01.engines.local_hybrid import run_local_hybrid
from est01.medications import extract_active_medications
from est01.n231 import decode_sexo_biologico, decode_tipo_identificador, resolve_cie10
from est01.privacy import assert_no_pii_leak, redact_pii
from est01.remediation import build_diagnostic_findings
from est01.schemas import (
    ClinicalNoteInput,
    DoctorAction,
    OUTCOME_DISPLAY,
    REFERENCE_DATE,
    ScreeningResult,
)
from est01.verifier import verify_and_decide


def screen_note(
    note: ClinicalNoteInput,
    engine: Literal["local", "gemini"] = "local",
    reference_date: date = REFERENCE_DATE,
    estado_revision: DoctorAction = "pendiente",
) -> ScreeningResult:
    """Evalúa una nota clínica aplicando todas las garantías de privacidad y verificación."""
    t0 = time.perf_counter()

    # Etapa 0: Firewall de privacidad pre-inferencia (R6, CA3)
    redaction = redact_pii(note.texto)
    assert_no_pii_leak(redaction.sanitized_text, redaction)

    # Etapa 1: Extracción clínica (modo local costo-cero o adaptador Gemini con fallback)
    if engine == "gemini":
        eng_out = run_gemini_with_fallback(
            redaction=redaction,
            sexo_biologico_codigo=note.sexo_biologico_codigo,
            reference_date=reference_date,
        )
    else:
        eng_out = run_local_hybrid(
            redaction=redaction,
            sexo_biologico_codigo=note.sexo_biologico_codigo,
            reference_date=reference_date,
        )

    # Etapa 2: Verificación literal de citas (CA2) y compuerta conservadora (R4, R5, CA1)
    verified_criterios, resultado, ver_warnings = verify_and_decide(
        eng_out.criterios, redaction
    )
    cie10_code, cie10_desc = resolve_cie10(eng_out.diabetes_type)

    # Etapa 3: Aviso al médico <= 60 palabras (R7, CA6)
    aviso = build_doctor_alert(
        paciente_id=note.paciente_id,
        medico_id=note.medico_id,
        resultado=resultado,
        criterios=verified_criterios,
        cie10_codigo=cie10_code,
        redaction=redaction,
        estado_revision=estado_revision,
    )

    latency_ms = round((time.perf_counter() - t0) * 1000.0, 3)

    all_warnings = eng_out.advertencias + ver_warnings
    findings = build_diagnostic_findings(
        sanitized_text=redaction.sanitized_text,
        paciente_id=note.paciente_id,
        criterios=verified_criterios,
        advertencias=all_warnings,
    )
    has_failure_alert = any(
        f.tipo_alerta in {"anomalia_ingreso", "riesgo_modelo"} for f in findings
    )
    meds = extract_active_medications(redaction)

    result = ScreeningResult(
        nota_id=note.nota_id,
        paciente_id=note.paciente_id,
        medico_id=note.medico_id,
        tipo_identificador_codigo=note.tipo_identificador,
        tipo_identificador_valor=decode_tipo_identificador(note.tipo_identificador),
        sexo_biologico_codigo=note.sexo_biologico_codigo,
        sexo_biologico_valor=decode_sexo_biologico(note.sexo_biologico_codigo),
        cie10_codigo=cie10_code,
        cie10_descripcion=cie10_desc,
        resultado=resultado,
        resultado_display=OUTCOME_DISPLAY[resultado],
        criterios=verified_criterios,
        texto_sanitizado=redaction.sanitized_text,
        pii_resumen=redaction.summary,
        aviso_medico=aviso,
        motor_usado=eng_out.motor_usado,
        latencia_ms=latency_ms,
        costo_usd=eng_out.costo_usd,
        advertencias=all_warnings,
        tiene_alerta_fallo=has_failure_alert,
        hallazgos_diagnosticos=findings,
        medicamentos_detectados=meds,
    )

    # Barrera final post-salida: 0 fugas PII en el JSON completo serializado (CA3)
    assert_no_pii_leak(result.model_dump_json(), redaction)
    return result
