"""Motor neuro-simbólico local costo-cero para extracción clínica EST-01.

Combina cuatro capas 100 % reproducibles sin servicios pagados:
1. Segmentación de oraciones preservando offsets exactos en `raw_text` (CA2),
   con vista normalizada tolerante a Unicode sucio (\u00a0, \u200b, \ufeff, \t),
   bytes de control (\x00, escapes ANSI, RTL \u202e), mojibake UTF-8/Latin-1 y
   dígitos full-width (NFKC).
2. Retriever semántico local (embeddings char_wb TF-IDF + TruncatedSVD L2) para
   rescatar oraciones con errores de digitación severos.
3. Solver simbólico clínico (NegEx en español, atribución familiar vs. paciente,
   resolución temporal respecto de 2026-12-16, desigualdades de laboratorio VFG >= 60,
   CIE-10 E11/E10).
4. Validación de plausibilidad fisiológica, cronológica y de dominio (detecta
   outliers imposibles como 540 años, HbA1c 84 %, HbA1c en mmol/mol, VFG -25,
   fechas futuras o previas al nacimiento, y notas veterinarias o fuera de dominio).
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date
from typing import Dict, List, Optional, Tuple

from est01.ml_models import get_semantic_retriever
from est01.privacy import RedactionResult
from est01.schemas import (
    CriterionKey,
    CriterionStatus,
    REFERENCE_DATE,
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

_MOJIBAKE_MAP = {
    "Ã¡": "a", "Ã©": "e", "Ã­": "i", "Ã³": "o", "Ãº": "u",
    "Ã±": "n", "Ã‘": "N", "Ã": "A", "Ã‰": "E", "Ã": "I",
    "Ã“": "O", "Ãš": "U", "Â°": " ", "Â": "",
}


@dataclass
class SentenceSpan:
    text: str       # texto literal exacto de raw_text[start:end]
    norm: str       # vista limpia para matching (sin alterar offsets ni raw_text)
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
    motor_usado: str = "neuro_simbolico_local_v2"
    costo_usd: float = 0.0
    advertencias: List[str] = field(default_factory=list)


_RE_ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
_RE_CTRL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\u200b\u202e\ufeff]")
_RE_SENTENCE = re.compile(r"(?:[^.\n]|(?<=\d)\.(?=\d))+(?:\.(?!\d)|$)")

_RE_AGE = re.compile(
    r"(?<!\w)(?:de\s+|edad\s*[:=~]*\s*)?([-−]?\d{1,4})\s*a[ñn]os\b",
    re.IGNORECASE,
)
_RE_INFANT_AGE = re.compile(
    r"\b(?:lactante(?:\s+menor|\s+mayor)?|recien\s+nacid[oa]|neonato|\d{1,2}\s*mes(?:es)?\s+de\s+(?:edad|vida))\b",
    re.IGNORECASE,
)
_RE_AGE_SWAPPED = re.compile(r"\bedad\s*[:=~]\s*\d+(?:[.,]\d+)?\s*%", re.IGNORECASE)
_RE_SEX_MALE = re.compile(r"\b(?:hombre|masculino|var[oó]n)\b", re.IGNORECASE)
_RE_SEX_FEMALE = re.compile(r"\b(?:mujer|femenin[oa])\b", re.IGNORECASE)
_RE_VETERINARY = re.compile(
    r"\b(?:canino|felino|perro|perra|gato|gata|mascota|veterinari[oa]|pastor\s+aleman)\b",
    re.IGNORECASE,
)

_RE_DM1 = re.compile(
    r"\bdiab?v?etes?(?:\s+mell?itus)?\s+tipo\s*1\b|\bDM\s*1\b|\bE10\b",
    re.IGNORECASE,
)
_RE_DM2 = re.compile(
    r"\bdiab?v?etes?(?:\s+mell?itus)?\s+tipo\s*2\b|\bDM\s*2\b|\bE11\b",
    re.IGNORECASE,
)
_RE_EXACT_DATE = re.compile(
    r"\b(?:(?:el|en|desde(?:\s+el)?)\s+)?(?:(\d{1,2})[/-](\d{1,2})[/-](\d{4})|(\d{4})-(\d{2})-(\d{2}))\b",
    re.IGNORECASE,
)
_RE_MONTH_YEAR = re.compile(
    r"\b(?:en|desde|el)\s+(enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|setiembre|octubre|noviembre|diciembre)(?:\s+(?:de|del))?\s+(\d{4})\b",
    re.IGNORECASE,
)
_RE_YEAR_ONLY = re.compile(
    r"\b(?:desde(?:\s+el)?|en(?:\s+el)?|diagnosticad[oa]\s+el|ano|año)\s+(\d{4})\b",
    re.IGNORECASE,
)
_RE_REL_DURATION = re.compile(
    r"(?:\bhace\s+(\d+(?:[.,]\d+)?)\s*(a[ñn]os?|mes(?:es)?)\b)"
    r"|(?:\b(?:de|con)\s+(\d+(?:[.,]\d+)?)\s*(a[ñn]os?|mes(?:es)?)\s+de\s+(?:evolucion|antiguedad|diagnostico)\b)",
    re.IGNORECASE,
)

_RE_HBA1C_MMOL = re.compile(
    r"\b(?:hba1c|hemoglo[bv]ina\s+glico[szc]ilada|a1c)\b[^.;\n]{0,30}?(\d{1,3}(?:[.,]\d{1,2})?)\s*mmol/mol\b",
    re.IGNORECASE,
)
_RE_HBA1C_SWAPPED_AGE = re.compile(
    r"\b(?:hba1c|hemoglo[bv]ina\s+glico[szc]ilada|a1c)\s*[:=~]*\s*\d{1,3}\s*a[ñn]os\b",
    re.IGNORECASE,
)
_RE_HBA1C = re.compile(
    r"\b(?:hba1c|hemoglo[bv]ina\s+glico[szc]ilada|a1c)\b[^.;\n]{0,30}?([-−]?\d{1,3}(?:[.,]\d{1,2})?)(?:\s*±\s*\d+(?:[.,]\d+)?)?\s*%?",
    re.IGNORECASE,
)
_RE_HBA1C_CURRENT = re.compile(
    r"(?:actual|reciente|hoy|control\s+actual)\s*(?:de|[:=~])?\s*([-−]?\d{1,2}(?:[.,]\d{1,2})?)\s*%?",
    re.IGNORECASE,
)
_RE_GENERIC_PCT_NUM = re.compile(r"([-−]?\d{1,3}(?:[.,]\d{1,2})?)\s*%")

_RE_PREG_NEG = re.compile(
    r"\btest\s+de\s+embara[zs]o\s+negativo\b|\bno\s+(?:esta\s+|cursa\s+)?embara[zs]ada\b"
    r"|\bsin\s+embara[zs]o\b|\bdescarta\s+embara[zs]o\b|\bgestante\s*\([-–−]\)"
    r"|\bno\s+(?:es\s+|esta\s+)?gestante\b|\bsin\s+gestacion\b|\bdescarta\s+gestacion\b"
    r"|\bbeta[-\s]?hcg\s+negativa\b|\bembara[zs]o\s+negativo\b|\bembara[zs]o\s*\([-–−]\)",
    re.IGNORECASE,
)
_RE_PREG_POS = re.compile(
    r"\bcursa\s+embara[zs]o\b|\bembara[zs]ada\b|\bgestacion\s+de\s+\d+\b"
    r"|\bembara[zs]o\s+de\s+\d+\b|\btest\s+de\s+embara[zs]o\s+positivo\b"
    r"|\bbeta[-\s]?hcg\s+positiva\b|\bgestante\s*\(\+\)"
    r"|\bgestante\b(?!\s*\([-–−]\))|\bpreeclampsia\b|\beclampsia\b|\bhiperemesis\s+gravidica\b"
    r"|\b\d{1,2}\s+semanas\s+de\s+gestacion\b|\btrimestre\s+de\s+(?:embara[zs]o|gestacion)\b"
    r"|(?:\(|cie[-\s]*10\s*:?\s*)O(?:1[0-6]|2[0-9]|3[0-9])(?:\.\d+)?\b",
    re.IGNORECASE,
)

_RE_VFG = re.compile(
    r"\b(?:vfg|tfg|egfr|velocidad\s+de\s+filtracion\s+glomerular)(?:\s+estimada)?(?:[\s:=~><≥≤]|de\b)*([-−]?\d{1,4}(?:[.,]\d+)?)\s*(?:ml/min)?",
    re.IGNORECASE,
)
_RE_RENAL_SEVERE = re.compile(
    r"\binsuficiencia\s+renal\s+(?:cronica\s+)?(?:grave|severa|terminal)\b"
    r"|\b(?:irc|erc)\s*(?:etapa|estadio|grado|g)?\s*[45]\b"
    r"|\b(?:en\s+)?hemodialisis\b|\bdialisis\s+cronica\b",
    re.IGNORECASE,
)
_RE_RENAL_NEG = re.compile(
    r"\bsin\s+insuficiencia\s+renal\b|\bfuncion\s+renal\s+(?:normal|conservada)\b",
    re.IGNORECASE,
)
_RE_CREATININE_ONLY = re.compile(r"\bcreatinina\s*(?:de|[:=~])?\s*(\d+(?:[.,]\d+)?)", re.IGNORECASE)

_RE_FAMILY_CONTEXT = re.compile(
    r"\b(?:antecedentes?\s+familiares?|madre|padre|hermano|hermana|abuel[oa])\b",
    re.IGNORECASE,
)
_RE_INSULIN_TRANSIENT = re.compile(
    r"\b(?:hospitalizacion|hospitalizad[oa]|suspendid[ao]\s+al\s+alta|por\s+\d+\s*(?:h|horas|dias)|transitori[ao])\b",
    re.IGNORECASE,
)
_RE_INSULIN_NEG = re.compile(
    r"\b(?:no\s+(?:usa|utiliza|requiere|recibe)|sin(?:\s+uso\s+de)?|niega(?:\s+uso\s+de)?)\s+insuli?na\b"
    r"|\binsuli?na\s*\([-–−]\)",
    re.IGNORECASE,
)
_RE_INSULIN_POS = re.compile(
    r"\binsuli?na\s+(?:glargi?na|nph|cristalina|aspart|lispro|detemir|degludec|lenta|rapida|basal|\d+\s*ui)\b"
    r"|\b(?:usa|utiliza|en\s+tratamiento\s+con|recibe|usuario\s+de|usuaria\s+de)\s+insuli?na\b",
    re.IGNORECASE,
)

_RE_STUDY_NEG = re.compile(
    r"\bno\s+parti[cs]ipa\s+en\s+otros?\s+estudios?\b|\bsin\s+parti[cs]ipacion\s+en\s+(?:otros?\s+)?estudios?\b"
    r"|\bniega\s+parti[cs]ipacion\s+en\s+estudios?\b",
    re.IGNORECASE,
)
_RE_STUDY_ACTIVE = re.compile(
    r"\bparti[cs]ipa\s+actualmente\s+en\s+(?:el\s+)?estudio\b|\benrolad[oa]\s+en\s+(?:el\s+)?estudio\b"
    r"|\bparti[cs]ipando\s+en\s+(?:un\s+|el\s+)?estudio\b",
    re.IGNORECASE,
)
_RE_STUDY_PAST = re.compile(
    r"\bparti[cs]ipo\s+en\s+(?:un\s+)?estudio[^.\n]{0,50}?(?:termino|finalizo)\s+en\s+"
    r"(enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|setiembre|octubre|noviembre|diciembre)(?:\s+(?:de|del))?\s+(\d{4})\b",
    re.IGNORECASE,
)
_RE_STUDY_REL = re.compile(
    r"\bparti[cs]ipo\s+en\s+(?:un\s+)?estudio[^.\n]{0,50}?hace\s+(\d+)\s*(mes(?:es)?|a[ñn]os?)\b",
    re.IGNORECASE,
)


def _strip_accents_and_noise(text: str) -> str:
    """Vista normalizada sin mojibake, bytes de control, ANSI ni tildes (nunca altera raw_text)."""
    cleaned = _RE_ANSI.sub(" ", text)
    cleaned = _RE_CTRL.sub("", cleaned)
    for bad, good in _MOJIBAKE_MAP.items():
        if bad in cleaned:
            cleaned = cleaned.replace(bad, good)
    cleaned = unicodedata.normalize("NFKC", cleaned)
    cleaned = re.sub(r"[\u00a0\t\r\n]+", " ", cleaned)
    cleaned = cleaned.replace("«", " ").replace("»", " ")
    nfkd = unicodedata.normalize("NFKD", cleaned)
    ascii_like = "".join(ch for ch in nfkd if not unicodedata.combining(ch))
    return re.sub(r"\s+", " ", ascii_like).strip()


def _to_float(num_str: str) -> float:
    return float(num_str.replace("−", "-").replace(",", "."))


def _split_sentences(raw_text: str) -> List[SentenceSpan]:
    spans: List[SentenceSpan] = []
    for m in _RE_SENTENCE.finditer(raw_text):
        seg = m.group(0)
        stripped = seg.strip(" \t\r\n\u00a0\u200b\ufeff\x00")
        if not stripped:
            continue
        left_off = seg.find(stripped)
        s = m.start() + left_off
        e = s + len(stripped)
        literal = raw_text[s:e]
        spans.append(
            SentenceSpan(
                text=literal,
                norm=_strip_accents_and_noise(literal),
                start=s,
                end=e,
            )
        )
    return spans


def _safe_quote_for_sentence(
    sent: SentenceSpan,
    redaction: RedactionResult,
    fallback_regex: Optional[re.Pattern[str]] = None,
) -> Tuple[str, Optional[int], Optional[int]]:
    """Devuelve la oración literal exacta si está libre de PII; si solapa PII, recorta al sub-span clínico."""
    if not redaction.overlaps_pii(sent.start, sent.end):
        return sent.text, sent.start, sent.end

    for clause_m in re.finditer(r"[^,;]+", sent.text):
        sub_raw = sent.text[clause_m.start():clause_m.end()]
        sub = sub_raw.strip(" \t\r\n\u00a0\u200b\ufeff\x00")
        if not sub:
            continue
        s_abs = sent.start + clause_m.start() + sub_raw.find(sub)
        e_abs = s_abs + len(sub)
        if redaction.overlaps_pii(s_abs, e_abs):
            continue
        if fallback_regex is None or fallback_regex.search(_strip_accents_and_noise(sub)):
            return redaction.raw_text[s_abs:e_abs], s_abs, e_abs

    if fallback_regex is not None:
        m = fallback_regex.search(sent.text)
        if m:
            s_abs = sent.start + m.start()
            e_abs = sent.start + m.end()
            if not redaction.overlaps_pii(s_abs, e_abs):
                return redaction.raw_text[s_abs:e_abs], s_abs, e_abs
    return "", None, None


def run_local_hybrid(
    redaction: RedactionResult,
    sexo_biologico_codigo: str,
    reference_date: date = REFERENCE_DATE,
) -> EngineOutput:
    """Evalúa los 7 criterios EST-01 combinando retriever semántico, solver clínico y guardas de outliers."""
    raw_text = redaction.raw_text
    sentences = _split_sentences(raw_text)
    full_norm = _strip_accents_and_noise(raw_text)
    retriever = get_semantic_retriever()
    advertencias: List[str] = []

    # Guarda de fuera de dominio veterinario
    is_veterinary = bool(_RE_VETERINARY.search(full_norm))
    if is_veterinary:
        advertencias.append(
            "Nota fuera de dominio humano (contexto veterinario detectado); se bloquea candidatura automática."
        )

    # -------------------------------------------------------------------------
    # 1. EDAD (Inclusión: 40 a 75 años inclusive; plausibilidad humana: [1, 120])
    # -------------------------------------------------------------------------
    edad_val: Optional[int] = None
    edad_draft = RawCriterionDraft(
        criterio="edad",
        estado="sin_info",
        justificacion="No se menciona la edad del paciente en la nota clínica.",
    )
    demo_quote: Tuple[str, Optional[int], Optional[int]] = ("", None, None)
    sex_quote: Tuple[str, Optional[int], Optional[int]] = ("", None, None)
    sex_from_text: Optional[str] = None

    for sent in sentences:
        if _RE_FAMILY_CONTEXT.search(sent.norm):
            continue
        if _RE_SEX_MALE.search(sent.norm):
            sex_from_text = "1"
            if not sex_quote[0]:
                sex_quote = _safe_quote_for_sentence(sent, redaction, _RE_SEX_MALE)
        elif _RE_SEX_FEMALE.search(sent.norm):
            sex_from_text = "2"
            if not sex_quote[0]:
                sex_quote = _safe_quote_for_sentence(sent, redaction, _RE_SEX_FEMALE)

        if _RE_AGE_SWAPPED.search(sent.norm):
            advertencias.append("Posible cruce de campos: se detectó un porcentaje asociado a 'Edad'.")
            continue

        # Evitar capturar años dentro de "hace X años" o "HbA1c: 55 años" o recetas ("masa de 2 años")
        if _RE_HBA1C_SWAPPED_AGE.search(sent.norm):
            advertencias.append("Posible cruce de campos: se detectó unidad 'años' asociada a 'HbA1c'.")
            continue
        if re.search(r"\b(?:hace|masa|vino|edificio|auto)\b", sent.norm, re.IGNORECASE) and not re.search(
            r"\b(?:paciente|edad|hombre|mujer)\b", sent.norm, re.IGNORECASE
        ):
            continue

        m_age = None
        if edad_val is None:
            for cand in _RE_AGE.finditer(sent.norm):
                before_num = sent.norm[:cand.start(1)]
                after = sent.norm[cand.end():]
                if re.search(
                    r"^\s*de\s+(?:evolucion|antiguedad|diagnostico|enfermedad|tratamiento|control)\b",
                    after,
                    re.IGNORECASE,
                ):
                    continue
                if re.search(r"\bhace\s+$", before_num, re.IGNORECASE):
                    continue
                if re.search(
                    r"(?:\bdm\s*[12]\b|\bdiabetes[^,;.\n]{0,25})\s+(?:de|con)\s+$",
                    before_num,
                    re.IGNORECASE,
                ):
                    continue
                m_age = cand
                break
        if m_age and edad_val is None:
            raw_age = int(m_age.group(1).replace("−", "-"))
            if not (0 <= raw_age <= 120):
                advertencias.append(
                    f"Valor atípico fisiológicamente imposible en edad ({raw_age} años); se deriva a revisión."
                )
                edad_draft = RawCriterionDraft(
                    criterio="edad",
                    estado="sin_info",
                    cita="",
                    valor_extraido=f"{raw_age} años (outlier)",
                    justificacion=f"Edad fuera de rango fisiológico humano [0, 120]: {raw_age} años.",
                )
                break

            edad_val = raw_age
            q, qs, qe = _safe_quote_for_sentence(sent, redaction, _RE_AGE)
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

    if edad_val is None and not any("edad" in a.lower() for a in advertencias):
        for sent in sentences:
            if _RE_FAMILY_CONTEXT.search(sent.norm):
                continue
            m_inf = _RE_INFANT_AGE.search(sent.norm)
            if m_inf:
                edad_val = 0
                q, qs, qe = _safe_quote_for_sentence(sent, redaction, _RE_INFANT_AGE)
                demo_quote = (q, qs, qe)
                edad_draft = RawCriterionDraft(
                    criterio="edad",
                    estado="no_cumple",
                    cita=q,
                    start_char=qs,
                    end_char=qe,
                    valor_extraido="< 1 año (lactante/neonato)",
                    justificacion="Edad pediátrica (< 1 año), fuera del rango [40, 75].",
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
        if _RE_FAMILY_CONTEXT.search(sent.norm) and "paciente" not in sent.norm.lower():
            continue
        m_dm1 = _RE_DM1.search(sent.norm)
        m_dm2 = _RE_DM2.search(sent.norm)

        if not m_dm1 and not m_dm2:
            sem = retriever.match_sentence(sent.norm, min_score=0.58)
            if sem and sem.criterion == "diagnostico" and re.search(r"\b(?:diab|diav|dm)\w*", sent.norm, re.IGNORECASE):
                if sem.polarity == "dm1" and re.search(r"\btipo\s*1\b|\bdm\s*1\b", sent.norm, re.IGNORECASE):
                    m_dm1 = re.search(r"1", sent.norm)
                elif sem.polarity == "dm2" and re.search(r"\btipo\s*2\b|\bdm\s*2\b", sent.norm, re.IGNORECASE):
                    m_dm2 = re.search(r"2", sent.norm)

        if m_dm1:
            diabetes_type = "DM1"
            q, qs, qe = _safe_quote_for_sentence(sent, redaction, _RE_DM1)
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

        if m_dm2:
            diabetes_type = "DM2"
            q, qs, qe = _safe_quote_for_sentence(sent, redaction, _RE_DM2)
            tail_after_dm2 = sent.norm[m_dm2.start():]
            m_exact = _RE_EXACT_DATE.search(tail_after_dm2)
            m_my = _RE_MONTH_YEAR.search(sent.norm)
            m_rel = _RE_REL_DURATION.search(sent.norm)
            m_yr = _RE_YEAR_ONLY.search(sent.norm)

            exact_date_obj: Optional[date] = None
            if m_exact:
                try:
                    if m_exact.group(1):
                        exact_date_obj = date(int(m_exact.group(3)), int(m_exact.group(2)), int(m_exact.group(1)))
                    else:
                        exact_date_obj = date(int(m_exact.group(4)), int(m_exact.group(5)), int(m_exact.group(6)))
                except ValueError:
                    exact_date_obj = None

            if exact_date_obj is not None:
                if exact_date_obj > reference_date or exact_date_obj.year < 1920:
                    advertencias.append(
                        f"Fecha de diagnóstico atípica/futura ({exact_date_obj.isoformat()} respecto del {reference_date.isoformat()})."
                    )
                    dx_draft = RawCriterionDraft(
                        criterio="diagnostico",
                        estado="sin_info",
                        cita="",
                        valor_extraido=f"Fecha atípica: {exact_date_obj.isoformat()}",
                        justificacion="Fecha de diagnóstico en el futuro o fuera de rango temporal plausible.",
                    )
                    break
                if edad_val is not None and (reference_date.year - exact_date_obj.year) > edad_val:
                    advertencias.append(
                        f"Inconsistencia cronológica: diagnóstico en {exact_date_obj.year} anterior al nacimiento (edad {edad_val} años)."
                    )
                    dx_draft = RawCriterionDraft(
                        criterio="diagnostico",
                        estado="sin_info",
                        cita="",
                        valor_extraido=f"Inconsistencia: {exact_date_obj.year} vs {edad_val}a",
                        justificacion="La fecha de diagnóstico precede al año de nacimiento estimado del paciente.",
                    )
                    break
                try:
                    one_year_ago = date(reference_date.year - 1, reference_date.month, reference_date.day)
                except ValueError:
                    one_year_ago = date(reference_date.year - 1, reference_date.month, 28)
                dx_estado = "cumple" if exact_date_obj <= one_year_ago else "no_cumple"
                dx_draft = RawCriterionDraft(
                    criterio="diagnostico",
                    estado=dx_estado,
                    cita=q,
                    start_char=qs,
                    end_char=qe,
                    valor_extraido=f"DM2 desde {exact_date_obj.isoformat()} (CIE-10: E11)",
                    justificacion=(
                        f"DM2 (CIE-10 E11) diagnosticada el {exact_date_obj.isoformat()} (>= 1 año)."
                        if dx_estado == "cumple"
                        else f"DM2 (CIE-10 E11) diagnosticada el {exact_date_obj.isoformat()} (< 1 año al {reference_date.isoformat()})."
                    ),
                )
            elif m_my:
                month_num = MONTHS_ES[m_my.group(1).lower()]
                year_num = int(m_my.group(2))
                # Plausibilidad cronológica: fecha futura, año < 1920 o anterior al nacimiento
                if (year_num, month_num) > (reference_date.year, reference_date.month) or year_num < 1920:
                    advertencias.append(
                        f"Fecha de diagnóstico atípica/futura ({m_my.group(1)} de {year_num} respecto del {reference_date.isoformat()})."
                    )
                    dx_draft = RawCriterionDraft(
                        criterio="diagnostico",
                        estado="sin_info",
                        cita="",
                        valor_extraido=f"Fecha atípica: {m_my.group(1)} {year_num}",
                        justificacion="Fecha de diagnóstico en el futuro o fuera de rango temporal plausible.",
                    )
                    break
                if edad_val is not None and (reference_date.year - year_num) > edad_val:
                    advertencias.append(
                        f"Inconsistencia cronológica: diagnóstico en {year_num} anterior al nacimiento (edad {edad_val} años)."
                    )
                    dx_draft = RawCriterionDraft(
                        criterio="diagnostico",
                        estado="sin_info",
                        cita="",
                        valor_extraido=f"Inconsistencia: {year_num} vs {edad_val}a",
                        justificacion="La fecha de diagnóstico precede al año de nacimiento estimado del paciente.",
                    )
                    break

                ref_ym = (reference_date.year - 1, reference_date.month)
                if (year_num, month_num) < ref_ym:
                    dx_estado = "cumple"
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
                qty_raw = m_rel.group(1) or m_rel.group(3)
                unit_raw = m_rel.group(2) or m_rel.group(4)
                qty = _to_float(qty_raw)
                unit = unit_raw.lower()
                months_elapsed = qty * 12 if unit.startswith("a") else qty
                if edad_val is not None and months_elapsed / 12.0 > edad_val:
                    advertencias.append("Antigüedad del diagnóstico supera la edad del paciente.")
                    dx_draft = RawCriterionDraft(
                        criterio="diagnostico",
                        estado="sin_info",
                        cita="",
                        justificacion="Inconsistencia cronológica entre antigüedad de DM2 y edad.",
                    )
                else:
                    dx_estado = "cumple" if months_elapsed >= 12 else "no_cumple"
                    dx_draft = RawCriterionDraft(
                        criterio="diagnostico",
                        estado=dx_estado,
                        cita=q,
                        start_char=qs,
                        end_char=qe,
                        valor_extraido=f"DM2 hace {qty_raw} {unit_raw} (CIE-10: E11)",
                        justificacion=f"DM2 con antigüedad declarada de {qty_raw} {unit_raw}.",
                    )
            elif m_yr:
                year_num = int(m_yr.group(1))
                if year_num > reference_date.year or year_num < 1920 or (
                    edad_val is not None and (reference_date.year - year_num) > edad_val
                ):
                    advertencias.append(f"Año de diagnóstico atípico o inconsistente ({year_num}).")
                    dx_draft = RawCriterionDraft(
                        criterio="diagnostico",
                        estado="sin_info",
                        cita="",
                        justificacion=f"Año de diagnóstico inconsistente ({year_num}); requiere verificación.",
                    )
                elif year_num < reference_date.year - 1:
                    dx_draft = RawCriterionDraft(
                        criterio="diagnostico",
                        estado="cumple",
                        cita=q,
                        start_char=qs,
                        end_char=qe,
                        valor_extraido=f"DM2 desde {year_num} (CIE-10: E11)",
                        justificacion=f"DM2 diagnosticada en {year_num} (>= 1 año).",
                    )
                elif year_num >= reference_date.year:
                    dx_draft = RawCriterionDraft(
                        criterio="diagnostico",
                        estado="no_cumple",
                        cita=q,
                        start_char=qs,
                        end_char=qe,
                        valor_extraido=f"DM2 desde {year_num} (CIE-10: E11)",
                        justificacion=f"DM2 diagnosticada en {year_num} (< 1 año).",
                    )
                else:
                    dx_draft = RawCriterionDraft(
                        criterio="diagnostico",
                        estado="sin_info",
                        cita="",
                        valor_extraido=f"DM2 desde {year_num} (CIE-10: E11)",
                        justificacion=f"Solo se informa año {year_num}; sin mes no puede confirmarse >= 1 año.",
                    )
            else:
                dx_draft = RawCriterionDraft(
                    criterio="diagnostico",
                    estado="sin_info",
                    cita="",
                    valor_extraido="DM2 (CIE-10: E11), antigüedad no especificada",
                    justificacion="Se documenta DM2 (CIE-10 E11) pero no se especifica fecha ni antigüedad del diagnóstico.",
                )
            break

    # -------------------------------------------------------------------------
    # 3. HbA1c (Inclusión: 7,5 % a 10,0 % inclusive; plausibilidad: [3.5, 25.0] %)
    # -------------------------------------------------------------------------
    hba1c_draft = RawCriterionDraft(
        criterio="hba1c",
        estado="sin_info",
        justificacion="No se registra valor de HbA1c / hemoglobina glicosilada en la nota.",
    )
    hba1c_hits: List[Tuple[float, str, SentenceSpan]] = []
    hba1c_outlier_detected = False

    for sent in sentences:
        if _RE_HBA1C_SWAPPED_AGE.search(sent.norm):
            hba1c_outlier_detected = True
            hba1c_draft.justificacion = "Unidad incompatible ('años') asociada a HbA1c; requiere verificación."
            continue
        m_mmol = _RE_HBA1C_MMOL.search(sent.norm)
        if m_mmol:
            hba1c_outlier_detected = True
            advertencias.append(
                f"HbA1c informada en unidad IFCC ({m_mmol.group(1)} mmol/mol) en lugar de % NGSP; requiere validación clínica."
            )
            hba1c_draft = RawCriterionDraft(
                criterio="hba1c",
                estado="sin_info",
                cita="",
                valor_extraido=f"{m_mmol.group(1)} mmol/mol (IFCC)",
                justificacion="Unidad IFCC (mmol/mol) requiere conversión/confirmación respecto al umbral porcentual NGSP.",
            )
            break

        found_in_sent = False
        for m in _RE_HBA1C.finditer(sent.norm):
            val = _to_float(m.group(1))
            if 3.5 <= val <= 25.0:
                hba1c_hits.append((val, m.group(1), sent))
                found_in_sent = True
            else:
                hba1c_outlier_detected = True
                advertencias.append(
                    f"Valor atípico fisiológicamente imposible en HbA1c ({m.group(1)} %); posible omisión de coma decimal."
                )
                hba1c_draft = RawCriterionDraft(
                    criterio="hba1c",
                    estado="sin_info",
                    cita="",
                    valor_extraido=f"{m.group(1)} % (outlier)",
                    justificacion=f"HbA1c fuera de escala fisiológica [3,5 %, 25,0 %]: {m.group(1)} %.",
                )

        if not found_in_sent and not hba1c_outlier_detected and "%" in sent.norm:
            sem = retriever.match_sentence(sent.norm, min_score=0.45)
            if sem and sem.criterion == "hba1c":
                m_pct = _RE_GENERIC_PCT_NUM.search(sent.norm)
                if m_pct:
                    val = _to_float(m_pct.group(1))
                    if 3.5 <= val <= 25.0:
                        hba1c_hits.append((val, m_pct.group(1), sent))
                        found_in_sent = True

        if found_in_sent:
            m_curr = _RE_HBA1C_CURRENT.search(sent.norm)
            if m_curr:
                curr_val = _to_float(m_curr.group(1))
                if 3.5 <= curr_val <= 25.0 and all(abs(curr_val - h[0]) > 1e-6 for h in hba1c_hits):
                    hba1c_hits.append((curr_val, m_curr.group(1), sent))

    if len(hba1c_hits) == 1:
        val, raw_num, sent = hba1c_hits[0]
        q, qs, qe = _safe_quote_for_sentence(sent, redaction, _RE_HBA1C)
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
            val, raw_num, sent = hba1c_hits[-1]
            q, qs, qe = _safe_quote_for_sentence(sent, redaction, _RE_HBA1C)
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
        na_quote = demo_quote if demo_quote[0] else (sex_quote if effective_sex == "1" else ("", None, None))
        embarazo_draft = RawCriterionDraft(
            criterio="embarazo",
            estado="no_aplica",
            cita=na_quote[0],
            start_char=na_quote[1],
            end_char=na_quote[2],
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
            if _RE_PREG_NEG.search(sent.norm):
                q, qs, qe = _safe_quote_for_sentence(sent, redaction, _RE_PREG_NEG)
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
            if _RE_PREG_POS.search(sent.norm):
                q, qs, qe = _safe_quote_for_sentence(sent, redaction, _RE_PREG_POS)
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
    # 5. INSUFICIENCIA RENAL GRAVE (Exclusión: VFG < 30; plausibilidad: [1, 250])
    # -------------------------------------------------------------------------
    renal_draft = RawCriterionDraft(
        criterio="renal",
        estado="sin_info",
        justificacion="No se informa VFG ni estado de función renal concluyente en la nota.",
    )
    for sent in sentences:
        if _RE_FAMILY_CONTEXT.search(sent.norm) and "paciente" not in sent.norm.lower():
            continue
        m_vfg = _RE_VFG.search(sent.norm)
        if m_vfg:
            vfg_val = _to_float(m_vfg.group(1))
            if not (1.0 <= vfg_val <= 250.0):
                advertencias.append(
                    f"Valor atípico fisiológicamente imposible en VFG ({m_vfg.group(1)} mL/min); se deriva a revisión."
                )
                renal_draft = RawCriterionDraft(
                    criterio="renal",
                    estado="sin_info",
                    cita="",
                    valor_extraido=f"VFG {m_vfg.group(1)} mL/min (outlier)",
                    justificacion=f"VFG fuera de rango fisiológico [1, 250] mL/min: {m_vfg.group(1)}.",
                )
                break

            q, qs, qe = _safe_quote_for_sentence(sent, redaction, _RE_VFG)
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

    if renal_draft.estado == "sin_info" and not any("VFG" in a for a in advertencias):
        for sent in sentences:
            if _RE_FAMILY_CONTEXT.search(sent.norm) and "paciente" not in sent.norm.lower():
                continue
            if _RE_RENAL_NEG.search(sent.norm):
                q, qs, qe = _safe_quote_for_sentence(sent, redaction, _RE_RENAL_NEG)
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
            if _RE_RENAL_SEVERE.search(sent.norm):
                q, qs, qe = _safe_quote_for_sentence(sent, redaction, _RE_RENAL_SEVERE)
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
        if renal_draft.estado == "sin_info" and _RE_CREATININE_ONLY.search(full_norm):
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
        has_ins_lex = bool(re.search(r"\binsuli?na\b", sent.norm, re.IGNORECASE))
        sem_ins = None
        if not has_ins_lex:
            sem_cand = retriever.match_sentence(sent.norm, min_score=0.52)
            if sem_cand and sem_cand.criterion == "insulina":
                sem_ins = sem_cand

        if not has_ins_lex and sem_ins is None:
            continue

        if _RE_FAMILY_CONTEXT.search(sent.norm) and "paciente" not in sent.norm.lower():
            advertencias.append(
                "Mención de insulina en contexto de antecedente familiar; excluida de atribución al paciente."
            )
            continue
        if _RE_INSULIN_TRANSIENT.search(sent.norm):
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
        if _RE_INSULIN_NEG.search(sent.norm) or (sem_ins and sem_ins.polarity == "neg"):
            q, qs, qe = _safe_quote_for_sentence(sent, redaction, _RE_INSULIN_NEG if has_ins_lex else None)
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
        if _RE_INSULIN_POS.search(sent.norm) or (sem_ins and sem_ins.polarity == "pos"):
            q, qs, qe = _safe_quote_for_sentence(sent, redaction, _RE_INSULIN_POS if has_ins_lex else None)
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
        has_study_lex = "estudio" in sent.norm.lower()
        sem_study = None
        if not has_study_lex:
            sem_cand = retriever.match_sentence(sent.norm, min_score=0.52)
            if sem_cand and sem_cand.criterion == "otro_estudio":
                sem_study = sem_cand

        if not has_study_lex and sem_study is None:
            continue

        if _RE_STUDY_NEG.search(sent.norm) or (sem_study and sem_study.polarity == "neg"):
            q, qs, qe = _safe_quote_for_sentence(sent, redaction, _RE_STUDY_NEG if has_study_lex else None)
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
        if _RE_STUDY_ACTIVE.search(sent.norm):
            q, qs, qe = _safe_quote_for_sentence(sent, redaction, _RE_STUDY_ACTIVE)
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
        m_spast = _RE_STUDY_PAST.search(sent.norm)
        if m_spast:
            month_num = MONTHS_ES[m_spast.group(1).lower()]
            year_num = int(m_spast.group(2))
            if (year_num, month_num) > (reference_date.year, reference_date.month) or year_num < 1950:
                advertencias.append(f"Fecha de término de estudio previo atípica ({m_spast.group(1)} {year_num}).")
                estudio_draft = RawCriterionDraft(
                    criterio="otro_estudio",
                    estado="sin_info",
                    cita="",
                    justificacion="Fecha de estudio previo en el futuro o fuera de rango plausible.",
                )
                break

            cutoff_year = reference_date.year
            cutoff_month = reference_date.month - 6
            if cutoff_month <= 0:
                cutoff_month += 12
                cutoff_year -= 1

            q, qs, qe = _safe_quote_for_sentence(sent, redaction, _RE_STUDY_PAST)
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
        m_srel = _RE_STUDY_REL.search(sent.norm)
        if m_srel:
            qty = int(m_srel.group(1))
            unit = m_srel.group(2).lower()
            months_ago = qty * 12 if unit.startswith("a") else qty
            q, qs, qe = _safe_quote_for_sentence(sent, redaction, _RE_STUDY_REL)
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

    # Si es nota veterinaria, impedir que quede como candidato humano degradando edad a sin_info
    if is_veterinary:
        edad_draft = RawCriterionDraft(
            criterio="edad",
            estado="sin_info",
            cita="",
            justificacion="Registro veterinario fuera de dominio humano; no evaluable para EST-01.",
        )

    criterios: Dict[CriterionKey, RawCriterionDraft] = {
        "edad": edad_draft,
        "diagnostico": dx_draft,
        "hba1c": hba1c_draft,
        "embarazo": embarazo_draft,
        "renal": renal_draft,
        "insulina": insulina_draft,
        "otro_estudio": estudio_draft,
    }

    if all(d.estado in {"sin_info", "no_aplica"} for d in criterios.values()):
        advertencias.append(
            "Texto sin contenido clínico estructurado reconocible para EST-01; verificar origen del documento."
        )

    return EngineOutput(
        criterios=criterios,
        diabetes_type=diabetes_type if not is_veterinary else None,
        motor_usado="neuro_simbolico_local_v2",
        costo_usd=0.0,
        advertencias=advertencias,
    )
