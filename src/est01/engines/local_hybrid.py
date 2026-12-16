"""Motor neuro-simbólico local costo-cero para extracción clínica EST-01.

Opera 100 % en local sin APIs externas ni costos por nota, combinando:
- Segmentación de oraciones con offsets exactos sobre el texto original.
- Análisis de alcance de negación clínica en español (estilo NegEx) y guarda de
  atribución familiar vs. paciente.
- Resolución temporal respecto de fecha_referencia = 2026-12-16.
- Extracción cuantitativa (edad, HbA1c, VFG) y codificación CIE-10 (E11 / E10).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from typing import Dict, List, Optional, Tuple

from est01.privacy import RedactionResult
from est01.schemas import (
    CRITERION_TYPES,
    CriterionKey,
    CriterionStatus,
    REFERENCE_DATE,
    STATUS_DISPLAY,
)

MONTHS_ES: Dict[str, int] = {
    "enero": 1,
    "febrero": 2,
    "marzo": 3,
    "abril": 4,
    "mayo": 5,
    "junio": 6,
    "julio": 7,
    "agosto": 8,
    "septiembre": 9,
    "setiembre": 9,
    "octubre": 10,
    "noviembre": 11,
    "diciembre": 12,
}


@dataclass
class SentenceSpan:
    text: str
    start: int
    end: int


@dataclass
class RawCriterionDraft:
    criterio: CriterionKey
    estado: CriterionStatus
    cita: str = ""
    start_char: Optional[int] = None
    end_char: Optional[int] = None
    valor_extraido: Optional[str] = None
    justificacion: str = ""


@dataclass
class EngineOutput:
    criterios: Dict[CriterionKey, RawCriterionDraft]
    diabetes_type: Optional[str] = None
    motor_usado: str = "local_hibrido_v1"
    costo_usd: float = 0.0
    advertencias: List[str] = field(default_factory=list)


_RE_SENTENCE = re.compile(r"[^.\n]+(?:\.|$)")
_RE_AGE = re.compile(r"\b(?:de\s+|edad\s*:?\s*)?(\d{1,3})\s*a[ñn]os\b", re.IGNORECASE)
_RE_SEX_MALE = re.compile(r"\b(?:hombre|masculino|var[oó]n)\b", re.IGNORECASE)
_RE_SEX_FEMALE = re.compile(r"\b(?:mujer|femenin[oa])\b", re.IGNORECASE)

_RE_DM1 = re.compile(
    r"\bdiabetes(?:\s+mellitus)?\s+tipo\s*1\b|\bDM\s*1\b|\bE10\b",
    re.IGNORECASE,
)
_RE_DM2 = re.compile(
    r"\bdiabetes(?:\s+mellitus)?\s+tipo\s*2\b|\bDM\s*2\b|\bE11\b",
    re.IGNORECASE,
)
_RE_MONTH_YEAR = re.compile(
    r"\b(?:en|desde)\s+(enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|setiembre|octubre|noviembre|diciembre)\s+de\s+(\d{4})\b",
    re.IGNORECASE,
)
_RE_YEAR_ONLY = re.compile(r"\b(?:desde|en|a[ñn]o)\s+(\d{4})\b", re.IGNORECASE)
_RE_REL_DURATION = re.compile(
    r"\bhace\s+(\d+(?:[.,]\d+)?)\s*(a[ñn]os?|mes(?:es)?)\b",
    re.IGNORECASE,
)

_RE_HBA1C = re.compile(
    r"\b(?:HbA1c|hemoglobina\s+glicosilada|A1c)\b[^.;\n]{0,30}?(\d{1,2}(?:[.,]\d{1,2})?)\s*%?",
    re.IGNORECASE,
)
_RE_HBA1C_CURRENT = re.compile(
    r"(?:actual|reciente|hoy|control\s+actual)\s*(?:de|:|=)?\s*(\d{1,2}(?:[.,]\d{1,2})?)\s*%?",
    re.IGNORECASE,
)

_RE_PREG_NEG = re.compile(
    r"\btest\s+de\s+embarazo\s+negativo\b|\bno\s+(?:est[aá]\s+|cursa\s+)?embarazada\b"
    r"|\bsin\s+embarazo\b|\bdescarta\s+embarazo\b|\bgestante\s*\(-\)"
    r"|\bbeta[-\s]?hcg\s+negativa\b|\bembarazo\s+negativo\b|\bembarazo\s*\(-\)",
    re.IGNORECASE,
)
_RE_PREG_POS = re.compile(
    r"\bcursa\s+embarazo\b|\bembarazada\b|\bgestaci[oó]n\s+de\s+\d+\b"
    r"|\bembarazo\s+de\s+\d+\b|\btest\s+de\s+embarazo\s+positivo\b"
    r"|\bbeta[-\s]?hcg\s+positiva\b|\bgestante\s*\(\+\)",
    re.IGNORECASE,
)

_RE_VFG = re.compile(
    r"\b(?:VFG|TFG|eGFR|velocidad\s+de\s+filtraci[oó]n\s+glomerular)(?:\s+estimada)?\s*(?:de|:|=)?\s*(\d{1,3}(?:[.,]\d+)?)\s*(?:mL/min)?",
    re.IGNORECASE,
)
_RE_RENAL_SEVERE = re.compile(
    r"\binsuficiencia\s+renal\s+(?:cr[oó]nica\s+)?(?:grave|severa|terminal)\b"
    r"|\b(?:IRC|ERC)\s*(?:etapa|estadio|grado|G)?\s*[45]\b"
    r"|\b(?:en\s+)?hemodi[aá]lisis\b|\bdi[aá]lisis\s+cr[oó]nica\b",
    re.IGNORECASE,
)
_RE_RENAL_NEG = re.compile(
    r"\bsin\s+insuficiencia\s+renal\b|\bfunci[oó]n\s+renal\s+(?:normal|conservada)\b",
    re.IGNORECASE,
)
_RE_CREATININE_ONLY = re.compile(r"\bcreatinina\s*(?:de|:|=)?\s*(\d+(?:[.,]\d+)?)", re.IGNORECASE)

_RE_FAMILY_CONTEXT = re.compile(
    r"\b(?:antecedentes?\s+familiares?|madre|padre|hermano|hermana|abuel[oa])\b",
    re.IGNORECASE,
)
_RE_INSULIN_TRANSIENT = re.compile(
    r"\b(?:hospitalizaci[oó]n|hospitalizad[oa]|suspendid[ao]\s+al\s+alta|por\s+\d+\s*(?:h|horas|d[ií]as)|transitori[ao])\b",
    re.IGNORECASE,
)
_RE_INSULIN_NEG = re.compile(
    r"\b(?:no\s+(?:usa|utiliza|requiere|recibe)|sin(?:\s+uso\s+de)?|niega(?:\s+uso\s+de)?)\s+insulina\b"
    r"|\binsulina\s*\(-\)",
    re.IGNORECASE,
)
_RE_INSULIN_POS = re.compile(
    r"\binsulina\s+(?:glargina|nph|cristalina|aspart|lispro|detemir|degludec|lenta|r[aá]pida|basal|\d+\s*UI)\b"
    r"|\b(?:usa|utiliza|en\s+tratamiento\s+con|recibe|usuario\s+de|usuaria\s+de)\s+insulina\b",
    re.IGNORECASE,
)

_RE_STUDY_NEG = re.compile(
    r"\bno\s+participa\s+en\s+otros?\s+estudios?\b|\bsin\s+participaci[oó]n\s+en\s+(?:otros?\s+)?estudios?\b"
    r"|\bniega\s+participaci[oó]n\s+en\s+estudios?\b",
    re.IGNORECASE,
)
_RE_STUDY_ACTIVE = re.compile(
    r"\bparticipa\s+actualmente\s+en\s+(?:el\s+)?estudio\b|\benrolad[oa]\s+en\s+(?:el\s+)?estudio\b"
    r"|\bparticipando\s+en\s+(?:un\s+|el\s+)?estudio\b",
    re.IGNORECASE,
)
_RE_STUDY_PAST = re.compile(
    r"\bparticip[oó]\s+en\s+(?:un\s+)?estudio[^.\n]{0,50}?(?:termin[oó]|finaliz[oó])\s+en\s+"
    r"(enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|setiembre|octubre|noviembre|diciembre)\s+de\s+(\d{4})\b",
    re.IGNORECASE,
)
_RE_STUDY_REL = re.compile(
    r"\bparticip[oó]\s+en\s+(?:un\s+)?estudio[^.\n]{0,50}?hace\s+(\d+)\s*(mes(?:es)?|a[ñn]os?)\b",
    re.IGNORECASE,
)


def _to_float(num_str: str) -> float:
    return float(num_str.replace(",", "."))


def _split_sentences(raw_text: str) -> List[SentenceSpan]:
    spans: List[SentenceSpan] = []
    for m in _RE_SENTENCE.finditer(raw_text):
        seg = m.group(0)
        left_trim = len(seg) - len(seg.lstrip())
        right_trim = len(seg) - len(seg.rstrip())
        s = m.start() + left_trim
        e = m.end() - right_trim
        if e > s:
            spans.append(SentenceSpan(text=raw_text[s:e], start=s, end=e))
    return spans


def _safe_quote_for_match(
    sent: SentenceSpan,
    match_start_in_sent: int,
    match_end_in_sent: int,
    redaction: RedactionResult,
) -> Tuple[str, Optional[int], Optional[int]]:
    """Devuelve la oración literal si no contiene PII; si hay PII en la oración, recorta al sub-span clínico."""
    if not redaction.overlaps_pii(sent.start, sent.end):
        return sent.text, sent.start, sent.end

    # Intentar recortar por cláusulas separadas por coma o punto y coma que contengan el match
    abs_m_start = sent.start + match_start_in_sent
    abs_m_end = sent.start + match_end_in_sent
    for clause_m in re.finditer(r"[^,;]+", sent.text):
        c_s = sent.start + clause_m.start()
        c_e = sent.start + clause_m.end()
        if c_s <= abs_m_start and abs_m_end <= c_e:
            sub = sent.text[clause_m.start():clause_m.end()].strip()
            off = sent.text[clause_m.start():clause_m.end()].find(sub)
            s_abs = c_s + off
            e_abs = s_abs + len(sub)
            if not redaction.overlaps_pii(s_abs, e_abs):
                return sub, s_abs, e_abs

    if not redaction.overlaps_pii(abs_m_start, abs_m_end):
        return redaction.raw_text[abs_m_start:abs_m_end], abs_m_start, abs_m_end
    return "", None, None


def run_local_hybrid(
    redaction: RedactionResult,
    sexo_biologico_codigo: str,
    reference_date: date = REFERENCE_DATE,
) -> EngineOutput:
    """Evalúa los 7 criterios EST-01 usando solo texto sanitizado/offsets libres de PII."""
    raw_text = redaction.raw_text
    sentences = _split_sentences(raw_text)
    advertencias: List[str] = []

    # -------------------------------------------------------------------------
    # 1. EDAD (Inclusión: 40 a 75 años inclusive)
    # -------------------------------------------------------------------------
    edad_val: Optional[int] = None
    edad_draft = RawCriterionDraft(
        criterio="edad",
        estado="sin_info",
        justificacion="No se menciona la edad del paciente en la nota clínica.",
    )
    demo_quote: Tuple[str, Optional[int], Optional[int]] = ("", None, None)
    sex_from_text: Optional[str] = None

    for sent in sentences:
        if _RE_FAMILY_CONTEXT.search(sent.text):
            continue
        if _RE_SEX_MALE.search(sent.text):
            sex_from_text = "1"
        elif _RE_SEX_FEMALE.search(sent.text):
            sex_from_text = "2"

        m_age = _RE_AGE.search(sent.text)
        if m_age and edad_val is None:
            edad_val = int(m_age.group(1))
            q, qs, qe = _safe_quote_for_match(sent, m_age.start(), m_age.end(), redaction)
            demo_quote = (q, qs, qe)
            estado: CriterionStatus = "cumple" if 40 <= edad_val <= 75 else "no_cumple"
            edad_draft = RawCriterionDraft(
                criterio="edad",
                estado=estado,
                cita=q,
                start_char=qs,
                end_char=qe,
                valor_extraido=f"{edad_val} años",
                justificacion=(
                    f"Edad de {edad_val} años dentro del rango [40, 75]."
                    if estado == "cumple"
                    else f"Edad de {edad_val} años fuera del rango [40, 75]."
                ),
            )
            break

    # -------------------------------------------------------------------------
    # 2. DIAGNÓSTICO (Inclusión: DM2 >= 1 año desde fecha_referencia)
    # -------------------------------------------------------------------------
    diabetes_type: Optional[str] = None
    dx_draft = RawCriterionDraft(
        criterio="diagnostico",
        estado="sin_info",
        justificacion="No se documenta diagnóstico de diabetes tipo 2 ni su antigüedad.",
    )
    for sent in sentences:
        if _RE_FAMILY_CONTEXT.search(sent.text) and "paciente" not in sent.text.lower():
            continue
        m_dm1 = _RE_DM1.search(sent.text)
        if m_dm1:
            diabetes_type = "DM1"
            q, qs, qe = _safe_quote_for_match(sent, m_dm1.start(), m_dm1.end(), redaction)
            dx_draft = RawCriterionDraft(
                criterio="diagnostico",
                estado="no_cumple",
                cita=q,
                start_char=qs,
                end_char=qe,
                valor_extraido="Diabetes mellitus tipo 1 (CIE-10: E10)",
                justificacion="El paciente presenta diabetes tipo 1 (CIE-10 E10), no tipo 2 (E11).",
            )
            break
        m_dm2 = _RE_DM2.search(sent.text)
        if m_dm2:
            diabetes_type = "DM2"
            q, qs, qe = _safe_quote_for_match(sent, m_dm2.start(), m_dm2.end(), redaction)
            m_my = _RE_MONTH_YEAR.search(sent.text)
            m_rel = _RE_REL_DURATION.search(sent.text)
            m_yr = _RE_YEAR_ONLY.search(sent.text)

            if m_my:
                month_num = MONTHS_ES[m_my.group(1).lower()]
                year_num = int(m_my.group(2))
                ref_ym = (reference_date.year - 1, reference_date.month)
                if (year_num, month_num) < ref_ym:
                    dx_estado: CriterionStatus = "cumple"
                    just = f"DM2 (CIE-10 E11) diagnosticada en {m_my.group(1)} de {year_num} (>= 1 año)."
                elif (year_num, month_num) > ref_ym:
                    dx_estado = "no_cumple"
                    just = f"DM2 (CIE-10 E11) diagnosticada en {m_my.group(1)} de {year_num} (< 1 año al {reference_date.isoformat()})."
                else:
                    dx_estado = "sin_info"
                    q, qs, qe = "", None, None
                    just = f"Diagnóstico en {m_my.group(1)} de {year_num} coincide con el mes límite; requiere día exacto."
                dx_draft = RawCriterionDraft(
                    criterio="diagnostico",
                    estado=dx_estado,
                    cita=q,
                    start_char=qs,
                    end_char=qe,
                    valor_extraido=f"DM2 desde {m_my.group(1)} {year_num} (CIE-10: E11)",
                    justificacion=just,
                )
            elif m_rel:
                qty = _to_float(m_rel.group(1))
                unit = m_rel.group(2).lower()
                months_elapsed = qty * 12 if unit.startswith("a") else qty
                dx_estado = "cumple" if months_elapsed >= 12 else "no_cumple"
                dx_draft = RawCriterionDraft(
                    criterio="diagnostico",
                    estado=dx_estado,
                    cita=q,
                    start_char=qs,
                    end_char=qe,
                    valor_extraido=f"DM2 hace {m_rel.group(1)} {m_rel.group(2)} (CIE-10: E11)",
                    justificacion=f"DM2 con antigüedad declarada de {m_rel.group(1)} {m_rel.group(2)}.",
                )
            elif m_yr:
                year_num = int(m_yr.group(1))
                if year_num < reference_date.year - 1:
                    dx_estado = "cumple"
                    just = f"DM2 diagnosticada en {year_num} (>= 1 año)."
                elif year_num >= reference_date.year:
                    dx_estado = "no_cumple"
                    just = f"DM2 diagnosticada en {year_num} (< 1 año)."
                else:
                    dx_estado = "sin_info"
                    q, qs, qe = "", None, None
                    just = f"Solo se informa año {year_num}; sin mes no puede confirmarse >= 1 año."
                dx_draft = RawCriterionDraft(
                    criterio="diagnostico",
                    estado=dx_estado,
                    cita=q,
                    start_char=qs,
                    end_char=qe,
                    valor_extraido=f"DM2 desde {year_num} (CIE-10: E11)",
                    justificacion=just,
                )
            else:
                # DM2 confirmada pero sin fecha/antigüedad -> sin_info (cita vacía para CA2 estricto)
                dx_draft = RawCriterionDraft(
                    criterio="diagnostico",
                    estado="sin_info",
                    cita="",
                    start_char=None,
                    end_char=None,
                    valor_extraido="DM2 (CIE-10: E11), antigüedad no especificada",
                    justificacion="Se documenta DM2 (CIE-10 E11) pero no se especifica fecha ni antigüedad del diagnóstico.",
                )
            break

    # -------------------------------------------------------------------------
    # 3. HbA1c (Inclusión: 7,5 % a 10,0 % inclusive)
    # -------------------------------------------------------------------------
    hba1c_draft = RawCriterionDraft(
        criterio="hba1c",
        estado="sin_info",
        justificacion="No se registra valor de HbA1c / hemoglobina glicosilada en la nota.",
    )
    hba1c_hits: List[Tuple[float, str, SentenceSpan, int, int]] = []
    for sent in sentences:
        for m in _RE_HBA1C.finditer(sent.text):
            val = _to_float(m.group(1))
            if 3.0 <= val <= 20.0:
                hba1c_hits.append((val, m.group(1), sent, m.start(), m.end()))
        # Capturar segundo valor en la misma oración si hay comparativa evolutiva ("previa 10,4 % y actual 8,2 %")
        if re.search(r"\b(?:HbA1c|hemoglobina\s+glicosilada|A1c)\b", sent.text, re.IGNORECASE):
            m_curr = _RE_HBA1C_CURRENT.search(sent.text)
            if m_curr:
                curr_val = _to_float(m_curr.group(1))
                if 3.0 <= curr_val <= 20.0 and all(abs(curr_val - h[0]) > 1e-6 for h in hba1c_hits):
                    hba1c_hits.append((curr_val, m_curr.group(1), sent, m_curr.start(), m_curr.end()))

    if len(hba1c_hits) == 1:
        val, raw_num, sent, ms, me = hba1c_hits[0]
        q, qs, qe = _safe_quote_for_match(sent, ms, me, redaction)
        h_estado: CriterionStatus = "cumple" if 7.5 <= val <= 10.0 else "no_cumple"
        hba1c_draft = RawCriterionDraft(
            criterio="hba1c",
            estado=h_estado,
            cita=q,
            start_char=qs,
            end_char=qe,
            valor_extraido=f"{raw_num} %",
            justificacion=(
                f"HbA1c de {raw_num} % dentro del rango [7,5 %, 10,0 %]."
                if h_estado == "cumple"
                else f"HbA1c de {raw_num} % fuera del rango [7,5 %, 10,0 %]."
            ),
        )
    elif len(hba1c_hits) > 1:
        verdicts = {7.5 <= h[0] <= 10.0 for h in hba1c_hits}
        if len(verdicts) == 1:
            val, raw_num, sent, ms, me = hba1c_hits[-1]
            q, qs, qe = _safe_quote_for_match(sent, ms, me, redaction)
            h_estado = "cumple" if 7.5 <= val <= 10.0 else "no_cumple"
            hba1c_draft = RawCriterionDraft(
                criterio="hba1c",
                estado=h_estado,
                cita=q,
                start_char=qs,
                end_char=qe,
                valor_extraido=f"{raw_num} %",
                justificacion=f"Múltiples HbA1c consistentes; último valor {raw_num} %.",
            )
        else:
            advertencias.append(
                "Se detectaron múltiples valores discordantes de HbA1c en la nota; se deriva a revisión médica."
            )
            hba1c_draft = RawCriterionDraft(
                criterio="hba1c",
                estado="sin_info",
                cita="",
                valor_extraido=", ".join(f"{h[1]} %" for h in hba1c_hits),
                justificacion="Múltiples valores discordantes de HbA1c en la misma nota; requiere confirmación del valor vigente.",
            )

    # -------------------------------------------------------------------------
    # 4. EMBARAZO (Exclusión: no aplica si hombre o edad > 50)
    # -------------------------------------------------------------------------
    effective_sex = sexo_biologico_codigo if sexo_biologico_codigo in {"1", "2"} else (sex_from_text or sexo_biologico_codigo)
    if effective_sex == "1" or (edad_val is not None and edad_val > 50):
        reason = (
            "No aplica por sexo biológico masculino (Norma N°231 código 1)."
            if effective_sex == "1"
            else f"No aplica por edad ({edad_val} años > 50 años)."
        )
        embarazo_draft = RawCriterionDraft(
            criterio="embarazo",
            estado="no_aplica",
            cita=demo_quote[0],
            start_char=demo_quote[1],
            end_char=demo_quote[2],
            valor_extraido="No aplica",
            justificacion=reason,
        )
    else:
        embarazo_draft = RawCriterionDraft(
            criterio="embarazo",
            estado="sin_info",
            justificacion="Mujer <= 50 años sin registro de estado o test de embarazo en la nota.",
        )
        for sent in sentences:
            m_neg = _RE_PREG_NEG.search(sent.text)
            if m_neg:
                q, qs, qe = _safe_quote_for_match(sent, m_neg.start(), m_neg.end(), redaction)
                embarazo_draft = RawCriterionDraft(
                    criterio="embarazo",
                    estado="no_cumple",
                    cita=q,
                    start_char=qs,
                    end_char=qe,
                    valor_extraido="Negativo / descartado",
                    justificacion="Se descarta embarazo explícitamente en la nota.",
                )
                break
            m_pos = _RE_PREG_POS.search(sent.text)
            if m_pos:
                q, qs, qe = _safe_quote_for_match(sent, m_pos.start(), m_pos.end(), redaction)
                embarazo_draft = RawCriterionDraft(
                    criterio="embarazo",
                    estado="cumple",
                    cita=q,
                    start_char=qs,
                    end_char=qe,
                    valor_extraido="Embarazo activo",
                    justificacion="Se documenta embarazo activo (criterio de exclusión cumplido).",
                )
                break

    # -------------------------------------------------------------------------
    # 5. INSUFICIENCIA RENAL GRAVE (Exclusión: VFG < 30 mL/min)
    # -------------------------------------------------------------------------
    renal_draft = RawCriterionDraft(
        criterio="renal",
        estado="sin_info",
        justificacion="No se informa VFG ni estado de función renal concluyente en la nota.",
    )
    for sent in sentences:
        if _RE_FAMILY_CONTEXT.search(sent.text) and "paciente" not in sent.text.lower():
            continue
        m_vfg = _RE_VFG.search(sent.text)
        if m_vfg:
            vfg_val = _to_float(m_vfg.group(1))
            q, qs, qe = _safe_quote_for_match(sent, m_vfg.start(), m_vfg.end(), redaction)
            r_estado: CriterionStatus = "cumple" if vfg_val < 30.0 else "no_cumple"
            renal_draft = RawCriterionDraft(
                criterio="renal",
                estado=r_estado,
                cita=q,
                start_char=qs,
                end_char=qe,
                valor_extraido=f"VFG {m_vfg.group(1)} mL/min",
                justificacion=(
                    f"VFG estimada de {m_vfg.group(1)} mL/min (< 30 mL/min: insuficiencia renal grave)."
                    if r_estado == "cumple"
                    else f"VFG estimada de {m_vfg.group(1)} mL/min (>= 30 mL/min: sin insuficiencia renal grave)."
                ),
            )
            break

    if renal_draft.estado == "sin_info":
        for sent in sentences:
            if _RE_FAMILY_CONTEXT.search(sent.text) and "paciente" not in sent.text.lower():
                continue
            m_rneg = _RE_RENAL_NEG.search(sent.text)
            if m_rneg:
                q, qs, qe = _safe_quote_for_match(sent, m_rneg.start(), m_rneg.end(), redaction)
                renal_draft = RawCriterionDraft(
                    criterio="renal",
                    estado="no_cumple",
                    cita=q,
                    start_char=qs,
                    end_char=qe,
                    valor_extraido="Función renal normal",
                    justificacion="La nota descarta insuficiencia renal.",
                )
                break
            m_rsev = _RE_RENAL_SEVERE.search(sent.text)
            if m_rsev:
                q, qs, qe = _safe_quote_for_match(sent, m_rsev.start(), m_rsev.end(), redaction)
                renal_draft = RawCriterionDraft(
                    criterio="renal",
                    estado="cumple",
                    cita=q,
                    start_char=qs,
                    end_char=qe,
                    valor_extraido="IRC grave / ERC G4-G5",
                    justificacion="Se documenta insuficiencia renal grave (exclusión cumplida).",
                )
                break
        if renal_draft.estado == "sin_info" and _RE_CREATININE_ONLY.search(raw_text):
            advertencias.append(
                "Se informa creatinina aislada sin VFG calculada; requiere cálculo/evaluación clínica."
            )
            renal_draft.justificacion = (
                "Solo se reporta creatinina sin VFG estimada; no puede descartarse ni confirmarse VFG < 30 mL/min."
            )

    # -------------------------------------------------------------------------
    # 6. USO DE INSULINA (Exclusión)
    # -------------------------------------------------------------------------
    insulina_draft = RawCriterionDraft(
        criterio="insulina",
        estado="sin_info",
        justificacion="No se documenta si el paciente usa o no insulina.",
    )
    for sent in sentences:
        if "insulina" not in sent.text.lower():
            continue
        if _RE_FAMILY_CONTEXT.search(sent.text) and "paciente" not in sent.text.lower():
            advertencias.append(
                "Mención de insulina en contexto de antecedente familiar; excluida de atribución al paciente."
            )
            continue
        if _RE_INSULIN_TRANSIENT.search(sent.text):
            advertencias.append(
                "Uso intrahospitalario o transitorio previo de insulina; se deriva a revisión médica."
            )
            insulina_draft = RawCriterionDraft(
                criterio="insulina",
                estado="sin_info",
                cita="",
                valor_extraido="Uso transitorio/previo ambiguo",
                justificacion="Se describe uso transitorio previo de insulina; requiere criterio médico sobre exclusión.",
            )
            break
        m_ineg = _RE_INSULIN_NEG.search(sent.text)
        if m_ineg:
            q, qs, qe = _safe_quote_for_match(sent, m_ineg.start(), m_ineg.end(), redaction)
            insulina_draft = RawCriterionDraft(
                criterio="insulina",
                estado="no_cumple",
                cita=q,
                start_char=qs,
                end_char=qe,
                valor_extraido="No usa insulina",
                justificacion="La nota descarta explícitamente el uso de insulina.",
            )
            break
        m_ipos = _RE_INSULIN_POS.search(sent.text)
        if m_ipos:
            q, qs, qe = _safe_quote_for_match(sent, m_ipos.start(), m_ipos.end(), redaction)
            insulina_draft = RawCriterionDraft(
                criterio="insulina",
                estado="cumple",
                cita=q,
                start_char=qs,
                end_char=qe,
                valor_extraido="Uso activo de insulina",
                justificacion="Se documenta uso activo de insulina (exclusión cumplida).",
            )
            break

    # -------------------------------------------------------------------------
    # 7. OTRO ESTUDIO EN ÚLTIMOS 6 MESES (Exclusión: >= 2026-06-16)
    # -------------------------------------------------------------------------
    estudio_draft = RawCriterionDraft(
        criterio="otro_estudio",
        estado="sin_info",
        justificacion="No se registra información sobre participación en otros estudios clínicos.",
    )
    for sent in sentences:
        if "estudio" not in sent.text.lower():
            continue
        m_sneg = _RE_STUDY_NEG.search(sent.text)
        if m_sneg:
            q, qs, qe = _safe_quote_for_match(sent, m_sneg.start(), m_sneg.end(), redaction)
            estudio_draft = RawCriterionDraft(
                criterio="otro_estudio",
                estado="no_cumple",
                cita=q,
                start_char=qs,
                end_char=qe,
                valor_extraido="Sin otros estudios",
                justificacion="No participa en otros estudios clínicos.",
            )
            break
        m_sact = _RE_STUDY_ACTIVE.search(sent.text)
        if m_sact:
            q, qs, qe = _safe_quote_for_match(sent, m_sact.start(), m_sact.end(), redaction)
            estudio_draft = RawCriterionDraft(
                criterio="otro_estudio",
                estado="cumple",
                cita=q,
                start_char=qs,
                end_char=qe,
                valor_extraido="Participación activa",
                justificacion="Participa actualmente en otro estudio clínico (exclusión cumplida).",
            )
            break
        m_spast = _RE_STUDY_PAST.search(sent.text)
        if m_spast:
            month_num = MONTHS_ES[m_spast.group(1).lower()]
            year_num = int(m_spast.group(2))
            # 6 meses antes de 2026-12-16 es 2026-06-16
            cutoff_year = reference_date.year
            cutoff_month = reference_date.month - 6
            if cutoff_month <= 0:
                cutoff_month += 12
                cutoff_year -= 1

            q, qs, qe = _safe_quote_for_match(sent, m_spast.start(), m_spast.end(), redaction)
            if (year_num, month_num) < (cutoff_year, cutoff_month):
                e_estado: CriterionStatus = "no_cumple"
                just = f"Estudio previo finalizado en {m_spast.group(1)} de {year_num} (> 6 meses antes del {reference_date.isoformat()})."
            elif (year_num, month_num) > (cutoff_year, cutoff_month):
                e_estado = "cumple"
                just = f"Estudio finalizado en {m_spast.group(1)} de {year_num} (dentro de los últimos 6 meses)."
            else:
                e_estado = "sin_info"
                q, qs, qe = "", None, None
                just = f"Estudio finalizado en {m_spast.group(1)} de {year_num} (mes límite de 6 meses); requiere fecha exacta."
            estudio_draft = RawCriterionDraft(
                criterio="otro_estudio",
                estado=e_estado,
                cita=q,
                start_char=qs,
                end_char=qe,
                valor_extraido=f"Terminó en {m_spast.group(1)} {year_num}",
                justificacion=just,
            )
            break
        m_srel = _RE_STUDY_REL.search(sent.text)
        if m_srel:
            qty = int(m_srel.group(1))
            unit = m_srel.group(2).lower()
            months_ago = qty * 12 if unit.startswith("a") else qty
            q, qs, qe = _safe_quote_for_match(sent, m_srel.start(), m_srel.end(), redaction)
            e_estado = "cumple" if months_ago < 6 else "no_cumple"
            estudio_draft = RawCriterionDraft(
                criterio="otro_estudio",
                estado=e_estado,
                cita=q,
                start_char=qs,
                end_char=qe,
                valor_extraido=f"Hace {qty} {m_srel.group(2)}",
                justificacion=f"Participación previa hace {qty} {m_srel.group(2)}.",
            )
            break

    criterios: Dict[CriterionKey, RawCriterionDraft] = {
        "edad": edad_draft,
        "diagnostico": dx_draft,
        "hba1c": hba1c_draft,
        "embarazo": embarazo_draft,
        "renal": renal_draft,
        "insulina": insulina_draft,
        "otro_estudio": estudio_draft,
    }
    return EngineOutput(
        criterios=criterios,
        diabetes_type=diabetes_type,
        motor_usado="local_hibrido_v1",
        costo_usd=0.0,
        advertencias=advertencias,
    )
