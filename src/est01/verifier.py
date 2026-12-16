"""Verificador determinista anti-alucinación (CA2), corte libre de PII (CA3) y compuerta conservadora (R4, R5, CA1)."""

from __future__ import annotations

from typing import Dict, List, Tuple

from est01.engines.local_hybrid import RawCriterionDraft
from est01.privacy import RedactionResult, assert_no_pii_leak
from est01.schemas import (
    CRITERION_ORDER,
    CRITERION_TYPES,
    CriterionEvaluation,
    CriterionKey,
    PatientOutcome,
    STATUS_DISPLAY,
)


def _locate_verbatim_span(
    cita: str,
    start_hint: int | None,
    end_hint: int | None,
    redaction: RedactionResult,
) -> Tuple[str, int | None, int | None]:
    """Valida que `cita` exista literalmente en `raw_text` y no solape con ningún span de PII."""
    if not cita:
        return "", None, None

    raw = redaction.raw_text
    # 1. Verificar hint exacto primero
    if (
        start_hint is not None
        and end_hint is not None
        and 0 <= start_hint < end_hint <= len(raw)
        and raw[start_hint:end_hint] == cita
        and not redaction.overlaps_pii(start_hint, end_hint)
    ):
        return cita, start_hint, end_hint

    # 2. Buscar todas las apariciones literales en raw_text y tomar la primera libre de PII
    search_from = 0
    while True:
        idx = raw.find(cita, search_from)
        if idx == -1:
            break
        end_idx = idx + len(cita)
        if not redaction.overlaps_pii(idx, end_idx):
            return cita, idx, end_idx
        search_from = idx + 1

    # Si no existe literalmente o solapa PII, rechazar la cita (jamás emitir cita inventada ni con PII)
    return "", None, None


def verify_and_decide(
    drafts: Dict[CriterionKey, RawCriterionDraft],
    redaction: RedactionResult,
) -> Tuple[Dict[CriterionKey, CriterionEvaluation], PatientOutcome, List[str]]:
    """Verifica citas literales, ausencia de PII y aplica la regla conservadora R4/R5."""
    verified: Dict[CriterionKey, CriterionEvaluation] = {}
    warnings: List[str] = []

    for key in CRITERION_ORDER:
        d = drafts[key]
        estado = d.estado

        if estado == "sin_info":
            cita_final, s_char, e_char = "", None, None
        else:
            cita_final, s_char, e_char = _locate_verbatim_span(
                d.cita, d.start_char, d.end_char, redaction
            )
            # Si un motor (ej. LLM) emitió cita alterada/alucinada en un criterio decisivo, degradar a sin_info
            if d.cita and not cita_final and estado in {"cumple", "no_cumple"}:
                warnings.append(
                    f"Cita no literal rechazada en criterio '{key}'; criterio degradado conservadoramente a sin_info."
                )
                estado = "sin_info"

        if cita_final:
            assert cita_final in redaction.raw_text, f"Violación CA2 en {key}"
            assert_no_pii_leak(cita_final, redaction)

        verified[key] = CriterionEvaluation(
            criterio=key,
            tipo=CRITERION_TYPES[key],
            estado=estado,
            etiqueta_humana=STATUS_DISPLAY[estado],
            cita=cita_final,
            start_char=s_char,
            end_char=e_char,
            valor_extraido=d.valor_extraido,
            justificacion=d.justificacion,
        )

    # Regla R4 + R5 (compuerta conservadora):
    # 1. Cualquier inclusión incumplida o cualquier exclusión cumplida -> no_candidato
    has_exclusion_hit = any(
        verified[k].estado == "cumple"
        for k in CRITERION_ORDER
        if CRITERION_TYPES[k] == "exclusion"
    )
    has_inclusion_fail = any(
        verified[k].estado == "no_cumple"
        for k in CRITERION_ORDER
        if CRITERION_TYPES[k] == "inclusion"
    )
    if has_exclusion_hit or has_inclusion_fail:
        return verified, "no_candidato", warnings

    # 2. Si falta información en algún criterio (sin motivo de descarte) -> revisar
    has_missing = any(verified[k].estado == "sin_info" for k in CRITERION_ORDER)
    if has_missing:
        return verified, "revisar", warnings

    # 3. Todas las inclusiones cumplidas y ninguna exclusión cumplida -> candidato
    return verified, "candidato", warnings
