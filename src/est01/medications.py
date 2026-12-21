"""Extractor complementario de medicamentos activos (información extra fuera de criterios EST-01).

Detecta todos los fármacos que el paciente toma actualmente con su esquema/dosis y cita
literal verificada (CA2) libre de PII (CA3), filtrando negaciones ("sin insulina",
"no usa insulina"), antecedentes familiares ("madre usa insulina") y esquemas
transitorios suspendidos al alta.

Este módulo es estrictamente informativo: jamás modifica los 7 criterios EST-01,
el resultado de elegibilidad ni el aviso médico <= 60 palabras.
"""

from __future__ import annotations

import re
from typing import Dict, List, Tuple

from est01.engines.local_hybrid import (
    _RE_FAMILY_CONTEXT,
    _RE_INSULIN_TRANSIENT,
    _split_sentences,
)
from est01.privacy import RedactionResult, assert_no_pii_leak
from est01.schemas import DetectedMedication, MedicationCategory

# Traducción 1-a-1 que conserva exactamente len(text) para preservar offsets exactos en raw_text.
_FOLD_TABLE = str.maketrans("áéíóúüñÁÉÍÓÚÜÑ", "aeiouunAEIOUUN")


def _fold_same_len(text: str) -> str:
    return text.translate(_FOLD_TABLE).lower()


# Catálogo farmacológico ordenado de mayor a menor especificidad.
# Cada entrada: (nombre_canonico, categoria, es_insulina, regex_en_texto_plegado)
_MED_CATALOG: List[Tuple[str, MedicationCategory, bool, re.Pattern[str]]] = [
    # --- Insulinas específicas y marcas comerciales ---
    ("Insulina Glargina", "insulina", True, re.compile(r"\binsuli?na\s+glargi?na\b")),
    ("Insulina NPH", "insulina", True, re.compile(r"\binsuli?na\s+nph\b|\bnph\b")),
    ("Insulina Cristalina", "insulina", True, re.compile(r"\binsuli?na\s+(?:cristalina|rapida)\b")),
    ("Insulina Aspart", "insulina", True, re.compile(r"\binsuli?na\s+aspart\b")),
    ("Insulina Lispro", "insulina", True, re.compile(r"\binsuli?na\s+lispro\b")),
    ("Insulina Detemir", "insulina", True, re.compile(r"\binsuli?na\s+detemir\b")),
    ("Insulina Degludec", "insulina", True, re.compile(r"\binsuli?na\s+degludec\b")),
    ("Insulina Basal/Lenta", "insulina", True, re.compile(r"\binsuli?na\s+(?:basal|lenta)\b")),
    ("Toujeo SoloStar (Insulina Glargina U300)", "insulina", True, re.compile(r"\btoujeo(?:\s+solostar)?\b")),
    ("Lantus (Insulina Glargina)", "insulina", True, re.compile(r"\blantus\b")),
    ("Tresiba (Insulina Degludec)", "insulina", True, re.compile(r"\btresiba(?:\s+flextouch)?\b")),
    ("Levemir (Insulina Detemir)", "insulina", True, re.compile(r"\blevemir\b")),
    ("NovoRapid (Insulina Aspart)", "insulina", True, re.compile(r"\bnovorapid\b")),
    ("Humalog (Insulina Lispro)", "insulina", True, re.compile(r"\bhumalog\b")),
    ("Apidra (Insulina Glulisina)", "insulina", True, re.compile(r"\bapidra\b")),
    ("Fiasp (Insulina Aspart)", "insulina", True, re.compile(r"\bfiasp\b")),
    # Genérica solo si aparece con uso/dosis activa (evita capturas huérfanas)
    ("Insulina", "insulina", True, re.compile(r"\binsuli?na\b")),
    # --- Antidiabéticos no insulínicos ---
    ("Metformina", "antidiabetico_no_insulinico", False, re.compile(r"\bmetformina\b")),
    ("Linagliptina", "antidiabetico_no_insulinico", False, re.compile(r"\blinagliptina\b")),
    ("Sitagliptina", "antidiabetico_no_insulinico", False, re.compile(r"\bsitagliptina\b")),
    ("Vildagliptina", "antidiabetico_no_insulinico", False, re.compile(r"\bvildagliptina\b")),
    ("Saxagliptina", "antidiabetico_no_insulinico", False, re.compile(r"\bsaxagliptina\b")),
    ("Empagliflozina", "antidiabetico_no_insulinico", False, re.compile(r"\bempagliflozina\b")),
    ("Dapagliflozina", "antidiabetico_no_insulinico", False, re.compile(r"\bdapagliflozina\b")),
    ("Canagliflozina", "antidiabetico_no_insulinico", False, re.compile(r"\bcanagliflozina\b")),
    ("Semaglutida", "antidiabetico_no_insulinico", False, re.compile(r"\bsemaglutida\b")),
    ("Liraglutida", "antidiabetico_no_insulinico", False, re.compile(r"\bliraglutida\b")),
    ("Dulaglutida", "antidiabetico_no_insulinico", False, re.compile(r"\bdulaglutida\b")),
    ("Glibenclamida", "antidiabetico_no_insulinico", False, re.compile(r"\bglibenclamida\b")),
    ("Glimepirida", "antidiabetico_no_insulinico", False, re.compile(r"\bglimepirida\b")),
    ("Gliclazida", "antidiabetico_no_insulinico", False, re.compile(r"\bgliclazida\b")),
    ("Pioglitazona", "antidiabetico_no_insulinico", False, re.compile(r"\bpioglitazona\b")),
    # --- Cardiovasculares / antihipertensivos / antitrombóticos ---
    ("Losartán", "cardiovascular_antihipertensivo", False, re.compile(r"\blosartan\b")),
    ("Valsartán", "cardiovascular_antihipertensivo", False, re.compile(r"\bvalsartan\b")),
    ("Telmisartán", "cardiovascular_antihipertensivo", False, re.compile(r"\btelmisartan\b")),
    ("Candesartán", "cardiovascular_antihipertensivo", False, re.compile(r"\bcandesartan\b")),
    ("Enalapril", "cardiovascular_antihipertensivo", False, re.compile(r"\benalapril\b")),
    ("Lisinopril", "cardiovascular_antihipertensivo", False, re.compile(r"\blisinopril\b")),
    ("Amlodipino", "cardiovascular_antihipertensivo", False, re.compile(r"\bamlodipino\b")),
    ("Nifedipino", "cardiovascular_antihipertensivo", False, re.compile(r"\bnifedipino\b")),
    ("Hidroclorotiazida", "cardiovascular_antihipertensivo", False, re.compile(r"\bhidroclorotiazida\b")),
    ("Furosemida", "cardiovascular_antihipertensivo", False, re.compile(r"\bfurosemida\b")),
    ("Espironolactona", "cardiovascular_antihipertensivo", False, re.compile(r"\bespironolactona\b")),
    ("Carvedilol", "cardiovascular_antihipertensivo", False, re.compile(r"\bcarvedilol\b")),
    ("Bisoprolol", "cardiovascular_antihipertensivo", False, re.compile(r"\bbisoprolol\b")),
    ("Atenolol", "cardiovascular_antihipertensivo", False, re.compile(r"\batenolol\b")),
    ("Labetalol", "cardiovascular_antihipertensivo", False, re.compile(r"\blabetalol(?:\s+clorhidrato)?\b")),
    ("Aspirina (AAS)", "cardiovascular_antihipertensivo", False, re.compile(r"\baspirina(?:\s*\([^)]{1,35}\))?|\bacido\s+acetilsalicilico\b")),
    ("Clopidogrel", "cardiovascular_antihipertensivo", False, re.compile(r"\bclopidogrel\b")),
    ("Enoxaparina", "cardiovascular_antihipertensivo", False, re.compile(r"\benoxaparina(?:\s+(?:sodica|profilactica))?\b")),
    ("Heparina No Fraccionada", "cardiovascular_antihipertensivo", False, re.compile(r"\bheparina(?:\s+no\s+fraccionada)?\b")),
    ("Noradrenalina", "cardiovascular_antihipertensivo", False, re.compile(r"\bnoradrenalina\b")),
    ("Nitroglicerina", "cardiovascular_antihipertensivo", False, re.compile(r"\bnitroglicerina\b")),
    # --- Hipolipemiantes ---
    ("Atorvastatina", "hipolipemiante", False, re.compile(r"\batorvastatina\b")),
    ("Rosuvastatina", "hipolipemiante", False, re.compile(r"\brosuvastatina\b")),
    ("Simvastatina", "hipolipemiante", False, re.compile(r"\bsimvastatina\b")),
    ("Fenofibrato", "hipolipemiante", False, re.compile(r"\bfenofibrato\b")),
    ("Ezetimiba", "hipolipemiante", False, re.compile(r"\bezetimiba\b")),
    # --- Soporte hospitalario / antibióticos / analgesia / endocrino ---
    ("Ceftriaxona", "hospitalario_soporte", False, re.compile(r"\bceftriaxona\b")),
    ("Vancomicina", "hospitalario_soporte", False, re.compile(r"\bvancomicina\b")),
    ("Meropenem", "hospitalario_soporte", False, re.compile(r"\bmeropenem\b")),
    ("Metronidazol", "hospitalario_soporte", False, re.compile(r"\bmetronidazol\b")),
    ("Cefazolina", "hospitalario_soporte", False, re.compile(r"\bcefazolina\b")),
    ("Amoxicilina", "hospitalario_soporte", False, re.compile(r"\bamoxicilina(?:\s*/\s*acido\s+clavulanico)?\b")),
    ("Ciprofloxacino", "hospitalario_soporte", False, re.compile(r"\bciprofloxacino\b")),
    ("Fentanilo", "hospitalario_soporte", False, re.compile(r"\bfentanilo\b")),
    ("Midazolam", "hospitalario_soporte", False, re.compile(r"\bmidazolam\b")),
    ("Morfina", "hospitalario_soporte", False, re.compile(r"\bmorfina(?:\s+clorhidrato)?\b")),
    ("Tramadol", "hospitalario_soporte", False, re.compile(r"\btramadol(?:\s+clorhidrato)?\b")),
    ("Ketoprofeno", "hospitalario_soporte", False, re.compile(r"\bketoprofeno\b")),
    ("Ketorolaco", "hospitalario_soporte", False, re.compile(r"\bketorolaco(?:\s+trometamol)?\b")),
    ("Paracetamol", "hospitalario_soporte", False, re.compile(r"\bparacetamol(?:\s+jarabe(?:\s+\d+mg/\d+ml)?)?\b")),
    ("Metamizol", "hospitalario_soporte", False, re.compile(r"\bmetamizol\b")),
    ("Haloperidol", "hospitalario_soporte", False, re.compile(r"\bhaloperidol(?:\s+gotas)?\b")),
    ("Metoclopramida", "hospitalario_soporte", False, re.compile(r"\bmetoclopramida\b")),
    ("Bromuro de Ipratropio", "hospitalario_soporte", False, re.compile(r"\bbromuro\s+de\s+ipratropio\b|\bipratropio\b")),
    ("Salbutamol", "hospitalario_soporte", False, re.compile(r"\bsalbutamol(?:\s+en\s+aerosol)?\b")),
    ("Sulfato de Magnesio", "hospitalario_soporte", False, re.compile(r"\bsulfato\s+de\s+magnesio\b")),
    ("Betametasona", "hospitalario_soporte", False, re.compile(r"\bbetametasona\b")),
    ("Prednisona", "hospitalario_soporte", False, re.compile(r"\bprednisona\b")),
    ("Omeprazol", "hospitalario_soporte", False, re.compile(r"\bomeprazol\b")),
    ("Levotiroxina", "otro", False, re.compile(r"\blevotiroxina\b")),
]

_RE_NEGATION_BEFORE = re.compile(
    r"(?:\bsin(?:\s+uso\s+de)?|\bno\s+(?:usa|utiliza|toma|recibe|requiere|se\s+inyecta|indica)"
    r"|\bniega(?:\s+uso\s+de)?|\bnunca\s+ha\s+usado|\bsuspendid[oa]|\bsuspendio"
    r"|\balergi\w*|\bintolerancia|\bdescart[ao]\w*|\bno\s+es\s+posible\s+asegurar\b[^.;,]{0,40}\bsin)\s*$",
    re.IGNORECASE,
)
_RE_NEGATION_IN_WINDOW = re.compile(
    r"\b(?:sin(?:\s+uso\s+de)?|no\s+(?:usa|utiliza|toma|recibe|requiere)|niega(?:\s+uso\s+de)?|"
    r"suspendid[oa]|alergi\w*|intolerancia)\b",
    re.IGNORECASE,
)
_RE_TRAILING_NEG = re.compile(r"^\s*\([-–−]\)")
_RE_CLAUSE_HEADER = re.compile(
    r"^\s*(?:medicamentos|farmacos(?:\s+activos)?|tratamiento(?:\s+actual)?|esquema(?:\s+actual)?)\s*:\s*",
    re.IGNORECASE,
)
_RE_DOSAGE_TAIL = re.compile(
    r"^\s*((?:bolo\s+)?(?:\d+(?:[.,]\d+)?\s*(?:mg|mcg|ug|g|gr|ui|unidades|ml|cc|puff|gotas)"
    r"(?:/(?:kg(?:/min)?|h|hr|24\s*h(?:oras)?|dia|ml))?)"
    r"(?:[^,;.\n()]{0,45})?)",
    re.IGNORECASE,
)
_RE_ACTIVE_INSULIN_HINT = re.compile(
    r"\b(?:usa|utiliza|recibe|tratamiento|inyecta|usuario|usuaria|medicamentos|farmacos|\d+\s*(?:ui|unidades))\b",
    re.IGNORECASE,
)


def _trim_span(raw_text: str, start: int, end: int) -> Tuple[int, int]:
    while start < end and raw_text[start] in " \t\r\n,;:":
        start += 1
    while end > start and raw_text[end - 1] in " \t\r\n,;:.":
        end -= 1
    return start, end


def extract_active_medications(redaction: RedactionResult) -> List[DetectedMedication]:
    """Extrae medicamentos activos del paciente con cita literal CA2 y 0 PII CA3."""
    raw_text = redaction.raw_text
    sentences = _split_sentences(raw_text)
    found_by_name: Dict[str, DetectedMedication] = {}
    ordered_names: List[str] = []

    for sent in sentences:
        sent_folded = _fold_same_len(sent.text)

        # Ignorar menciones exclusivas de antecedentes familiares sin atribución al paciente
        if _RE_FAMILY_CONTEXT.search(sent.norm) and not re.search(
            r"\b(?:paciente|medicamentos|farmacos)\b", sent.norm, re.IGNORECASE
        ):
            continue

        # Ignorar menciones de insulina transitoria suspendida al alta hospitalaria
        is_transient_sent = bool(_RE_INSULIN_TRANSIENT.search(sent.norm))

        # Dividir en sub-cláusulas por coma o punto y coma preservando offsets exactos
        for cl_m in re.finditer(r"[^,;]+", sent.text):
            cl_raw = cl_m.group(0)
            cl_abs_start = sent.start + cl_m.start()

            # Quitar encabezado "Medicamentos:" / "Fármacos activos:" al inicio de la cláusula
            hdr = _RE_CLAUSE_HEADER.match(_fold_same_len(cl_raw))
            if hdr:
                cl_raw = cl_raw[hdr.end():]
                cl_abs_start += hdr.end()

            cl_folded = _fold_same_len(cl_raw)
            if not cl_folded.strip():
                continue

            covered_ranges: List[Tuple[int, int]] = []

            for canonical_name, category, is_insulin, pattern in _MED_CATALOG:
                for m in pattern.finditer(cl_folded):
                    ms, me = m.start(), m.end()
                    if any(not (me <= cs or ms >= ce) for cs, ce in covered_ranges):
                        continue

                    if is_insulin and is_transient_sent:
                        continue

                    before_ctx = cl_folded[max(0, ms - 48):ms]
                    after_ctx = cl_folded[me:min(len(cl_folded), me + 60)]

                    if _RE_NEGATION_BEFORE.search(before_ctx) or _RE_NEGATION_IN_WINDOW.search(before_ctx[-28:]):
                        continue
                    if _RE_TRAILING_NEG.search(after_ctx):
                        continue

                    # Para la entrada genérica "Insulina", exigir contexto activo o dosis
                    if canonical_name == "Insulina":
                        if not (
                            _RE_ACTIVE_INSULIN_HINT.search(sent_folded)
                            or _RE_DOSAGE_TAIL.search(after_ctx)
                        ):
                            continue

                    # Determinar dosis/esquema dentro de la misma sub-cláusula
                    tail_raw = cl_raw[me:]
                    dosis = ""
                    quote_rel_end = me

                    # Si hay '+' (ej. "Ceftriaxona + Vancomicina 2g EV"), cortar esquema antes de otro fármaco
                    next_plus = tail_raw.find("+")
                    tail_for_dose = tail_raw[:next_plus] if next_plus != -1 else tail_raw
                    m_dose = _RE_DOSAGE_TAIL.search(_fold_same_len(tail_for_dose))
                    if m_dose:
                        dosis_raw = tail_for_dose[m_dose.start(1):m_dose.end(1)].strip(" ,;:.")
                        dosis = re.sub(r"\s+", " ", dosis_raw)
                        quote_rel_end = me + m_dose.end(1)
                    else:
                        # Capturar esquemas frecuentes sin número inmediato (ej. "en la mañana", "cada noche", "BIC")
                        m_freq = re.match(
                            r"^\s*((?:cada\s+\d+\s*(?:h|horas|dias)|c/\d+h|en\s+la\s+(?:manana|noche)|"
                            r"diarios?|nocturn[oa]|(?:EV|VO|SC|BIC|inhalatoria)\b)[^,;.\n+]{0,30})",
                            _fold_same_len(tail_for_dose),
                            re.IGNORECASE,
                        )
                        if m_freq:
                            dosis = re.sub(r"\s+", " ", tail_for_dose[m_freq.start(1):m_freq.end(1)].strip(" ,;:."))
                            quote_rel_end = me + m_freq.end(1)

                    abs_start, abs_end = _trim_span(raw_text, cl_abs_start + ms, cl_abs_start + quote_rel_end)
                    if abs_end <= abs_start:
                        continue

                    # Garantía CA3: jamás incluir un span que solape con PII
                    if redaction.overlaps_pii(abs_start, abs_end):
                        abs_start, abs_end = _trim_span(raw_text, cl_abs_start + ms, cl_abs_start + me)
                        dosis = ""
                        if abs_end <= abs_start or redaction.overlaps_pii(abs_start, abs_end):
                            continue

                    cita = raw_text[abs_start:abs_end]
                    try:
                        assert_no_pii_leak(cita, redaction)
                    except Exception:  # noqa: BLE001
                        continue

                    covered_ranges.append((ms, me))

                    item = DetectedMedication(
                        nombre=canonical_name,
                        dosis_esquema=dosis,
                        categoria=category,
                        es_insulina=is_insulin,
                        cita=cita,
                        start_char=abs_start,
                        end_char=abs_end,
                    )
                    if canonical_name not in found_by_name:
                        found_by_name[canonical_name] = item
                        ordered_names.append(canonical_name)
                    elif not found_by_name[canonical_name].dosis_esquema and item.dosis_esquema:
                        found_by_name[canonical_name] = item

    return [found_by_name[n] for n in ordered_names]
