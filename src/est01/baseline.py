"""Reglas simples de palabras clave para comparación justa (R8, CA7)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict

from est01.schemas import (
    CRITERION_TYPES,
    ClinicalNoteInput,
    CriterionKey,
    CriterionStatus,
    PatientOutcome,
)


@dataclass
class BaselinePrediction:
    nota_id: str
    resultado: PatientOutcome
    criterios: Dict[CriterionKey, CriterionStatus]


def evaluate_keyword_baseline(note: ClinicalNoteInput) -> BaselinePrediction:
    """Regla simple de palabras clave sin negación ni parsing numérico/temporal.

    Representa el baseline ingenuo estándar: busca presencia de términos clave
    para inclusiones y exclusiones.
    """
    t = note.texto.lower()

    criterios: Dict[CriterionKey, CriterionStatus] = {
        "edad": "cumple" if "años" in t else "sin_info",
        "diagnostico": "cumple" if ("tipo 2" in t or "dm2" in t) else ("no_cumple" if "tipo 1" in t else "sin_info"),
        "hba1c": "cumple" if ("hba1c" in t or "hemoglobina glicosilada" in t) else "sin_info",
        "embarazo": "cumple" if "embarazo" in t else "no_cumple",
        "renal": "cumple" if ("insuficiencia renal" in t or "diálisis" in t) else ("no_cumple" if "vfg" in t else "sin_info"),
        "insulina": "cumple" if "insulina" in t else "sin_info",
        "otro_estudio": "cumple" if "estudio" in t else "sin_info",
    }

    return BaselinePrediction(
        nota_id=note.nota_id,
        resultado=_decide_from_criteria(criterios),
        criterios=criterios,
    )


def evaluate_keyword_with_basic_negation(note: ClinicalNoteInput) -> BaselinePrediction:
    """Variante intermedia de ablación: palabras clave + negación literal básica,
    pero sin comparación numérica de rangos ni lógica temporal/demográfica.
    """
    t = note.texto.lower()

    if "no usa insulina" in t or "sin insulina" in t:
        ins: CriterionStatus = "no_cumple"
    elif "insulina" in t:
        ins = "cumple"
    else:
        ins = "sin_info"

    if "test de embarazo negativo" in t or "no embarazada" in t:
        emb: CriterionStatus = "no_cumple"
    elif "embarazo" in t:
        emb = "cumple"
    elif note.sexo_biologico_codigo == "1":
        emb = "no_aplica"
    else:
        emb = "sin_info"

    if "no participa en otros estudios" in t:
        est: CriterionStatus = "no_cumple"
    elif "estudio" in t:
        est = "cumple"
    else:
        est = "sin_info"

    criterios: Dict[CriterionKey, CriterionStatus] = {
        "edad": "cumple" if "años" in t else "sin_info",
        "diagnostico": "cumple" if ("tipo 2" in t or "dm2" in t) else ("no_cumple" if "tipo 1" in t else "sin_info"),
        "hba1c": "cumple" if ("hba1c" in t or "hemoglobina glicosilada" in t) else "sin_info",
        "embarazo": emb,
        "renal": "cumple" if "insuficiencia renal" in t else ("no_cumple" if "vfg" in t else "sin_info"),
        "insulina": ins,
        "otro_estudio": est,
    }

    return BaselinePrediction(
        nota_id=note.nota_id,
        resultado=_decide_from_criteria(criterios),
        criterios=criterios,
    )


def _decide_from_criteria(criterios: Dict[CriterionKey, CriterionStatus]) -> PatientOutcome:
    if any(criterios[k] == "no_cumple" for k, tp in CRITERION_TYPES.items() if tp == "inclusion"):
        return "no_candidato"
    if any(criterios[k] == "cumple" for k, tp in CRITERION_TYPES.items() if tp == "exclusion"):
        return "no_candidato"
    if any(criterios[k] == "sin_info" for k in CRITERION_TYPES):
        return "revisar"
    return "candidato"
