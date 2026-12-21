"""Adaptador opcional para Google Gemini (SDK google-genai, Interactions API).

Garantías de diseño:
1. Recibe EXCLUSIVAMENTE `redaction.sanitized_text` verificado con `assert_no_pii_leak`
   antes de cualquier llamada externa (CA3).
2. Usa `from google import genai`, `client.interactions.create`, `model="gemini-4-hydrogen"`
   y `response_format` JSON Schema derivado de Pydantic.
3. Calcula costo estimado por nota a partir de `interaction.usage` y aplica
   fallback automático al motor local costo-cero si falta API key o falla la red.
"""

from __future__ import annotations

import os
import re
from datetime import date
from typing import Dict, Literal, Optional
from pydantic import BaseModel, Field

from est01.engines.local_hybrid import EngineOutput, RawCriterionDraft, run_local_hybrid
from est01.privacy import RedactionResult, assert_no_pii_leak
from est01.schemas import CRITERION_ORDER, CriterionKey, CriterionStatus, REFERENCE_DATE

# Tarifas referenciales estimadas (USD por millón de tokens) para reporte transparente de R8
GEMINI_INPUT_USD_PER_M = 0.25
GEMINI_OUTPUT_USD_PER_M = 1.00

_RE_PII_PLACEHOLDER = re.compile(r"\[(?:CONTACTO|NOMBRE|TELEFONO|CORREO|RUT|PII)_OCULTO\]")


def _strip_pii_placeholders_from_quote(cita: str) -> str:
    """Si un LLM incluye un marcador [.._OCULTO] en la cita, extrae la sub-cláusula clínica literal más larga."""
    if not cita or not _RE_PII_PLACEHOLDER.search(cita):
        return cita
    candidates = [
        seg.strip(" ,;:-\t\r\n")
        for seg in _RE_PII_PLACEHOLDER.split(cita)
        if seg.strip(" ,;:-\t\r\n")
    ]
    if not candidates:
        return ""
    return max(candidates, key=len)


class _LlmCriterionItem(BaseModel):
    estado: Literal["cumple", "no_cumple", "sin_info", "no_aplica"]
    cita: str = Field(
        default="",
        description="Frase textual LITERAL copiada de la nota sanitizada, o cadena vacía si estado es sin_info.",
    )
    valor_extraido: Optional[str] = None
    justificacion: str = ""


class _LlmScreeningPayload(BaseModel):
    diabetes_type: Optional[Literal["DM2", "DM1", "DM_UNSPEC"]] = None
    edad: _LlmCriterionItem
    diagnostico: _LlmCriterionItem
    hba1c: _LlmCriterionItem
    embarazo: _LlmCriterionItem
    renal: _LlmCriterionItem
    insulina: _LlmCriterionItem
    otro_estudio: _LlmCriterionItem


def estimate_gemini_cost_usd(input_tokens: int, output_tokens: int) -> float:
    return round(
        (input_tokens / 1_000_000.0) * GEMINI_INPUT_USD_PER_M
        + (output_tokens / 1_000_000.0) * GEMINI_OUTPUT_USD_PER_M,
        6,
    )


def run_gemini_with_fallback(
    redaction: RedactionResult,
    sexo_biologico_codigo: str,
    reference_date: date = REFERENCE_DATE,
    model: str = "gemini-4-hydrogen",
) -> EngineOutput:
    """Invoca Gemini sobre texto sanitizado; cae a motor local si no hay API key o falla."""
    # Barrera de privacidad obligatoria ANTES de construir el prompt externo (CA3)
    assert_no_pii_leak(redaction.sanitized_text, redaction)

    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        fallback = run_local_hybrid(redaction, sexo_biologico_codigo, reference_date)
        fallback.motor_usado = "neuro_simbolico_local_v2 (fallback_sin_api_key)"
        return fallback

    try:
        from google import genai  # type: ignore

        client = genai.Client(api_key=api_key)
        prompt = (
            f"Fecha de referencia: {reference_date.isoformat()}.\n"
            f"Sexo biológico (Norma N°231): {sexo_biologico_codigo} (1=Hombre, 2=Mujer).\n"
            "Evalúa los 7 criterios del estudio ficticio EST-01 sobre la siguiente nota clínica "
            "ya anonimizada. Reglas:\n"
            "- Inclusiones: edad [40,75], DM2 diagnosticada >= 1 año, HbA1c [7.5, 10.0]%.\n"
            "- Exclusiones: embarazo (no_aplica si hombre o edad > 50), renal VFG < 30 mL/min, "
            "uso actual de insulina, otro estudio en últimos 6 meses.\n"
            "- En exclusiones, 'cumple' significa que la exclusión SÍ ocurre.\n"
            "- Toda 'cita' debe ser subcadena LITERAL exacta de la nota; si es 'sin_info', cita=''.\n"
            "- Nunca incluyas marcadores [.._OCULTO] dentro de 'cita'; cita únicamente el fragmento clínico literal libre de marcadores (ej. 'hombre de 54 años').\n\n"
            f"NOTA:\n{redaction.sanitized_text}"
        )
        # Re-verificar que el prompt completo tampoco tenga PII
        assert_no_pii_leak(prompt, redaction)

        interaction = client.interactions.create(
            model=model,
            input=prompt,
            store=False,
            response_format={
                "type": "text",
                "mime_type": "application/json",
                "schema": _LlmScreeningPayload.model_json_schema(),
            },
        )
        parsed = _LlmScreeningPayload.model_validate_json(interaction.output_text)
        usage = getattr(interaction, "usage", None)
        in_tok = int(getattr(usage, "input_tokens", 0) or 0)
        out_tok = int(getattr(usage, "output_tokens", 0) or 0)
        cost = estimate_gemini_cost_usd(in_tok, out_tok)

        criterios: Dict[CriterionKey, RawCriterionDraft] = {}
        for key in CRITERION_ORDER:
            item: _LlmCriterionItem = getattr(parsed, key)
            clean_cita = (
                _strip_pii_placeholders_from_quote(item.cita)
                if item.estado != "sin_info"
                else ""
            )
            criterios[key] = RawCriterionDraft(
                criterio=key,
                estado=item.estado,
                cita=clean_cita,
                valor_extraido=item.valor_extraido,
                justificacion=item.justificacion,
            )

        return EngineOutput(
            criterios=criterios,
            diabetes_type=parsed.diabetes_type,
            motor_usado=f"gemini:{model}",
            costo_usd=cost,
        )
    except Exception as exc:  # noqa: BLE001
        fallback = run_local_hybrid(redaction, sexo_biologico_codigo, reference_date)
        fallback.motor_usado = "neuro_simbolico_local_v2 (fallback_error_llm)"
        fallback.advertencias.append(f"Fallback a motor local por indisponibilidad de LLM: {type(exc).__name__}")
        return fallback
