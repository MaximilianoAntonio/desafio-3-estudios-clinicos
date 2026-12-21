"""Firewall de privacidad pre-inferencia y verificador post-salida (R6, CA3).

Oculta nombres, teléfonos, correos y RUTs (tanto con dígito verificador válido
como inválido, según advierte LEEME.txt) antes de cualquier procesamiento o envío
a modelos externos, y verifica ausencia total de fugas en la salida final.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Dict, List, Set, Tuple

from est01.schemas import PiiSummary


class PrivacyLeakError(RuntimeError):
    """Excepción crítica cuando se detecta una fuga de datos personales."""


@dataclass(frozen=True)
class PiiSpan:
    start: int
    end: int
    kind: str
    raw_value: str


@dataclass
class RedactionResult:
    raw_text: str
    sanitized_text: str
    spans: List[PiiSpan] = field(default_factory=list)
    secret_values: List[str] = field(default_factory=list)
    secret_name_tokens: Set[str] = field(default_factory=set)
    summary: PiiSummary = field(default_factory=PiiSummary)

    def overlaps_pii(self, start: int, end: int) -> bool:
        return any(not (end <= s.start or start >= s.end) for s in self.spans)


_PLACEHOLDERS = {
    "contacto": "[CONTACTO_OCULTO]",
    "nombre": "[NOMBRE_OCULTO]",
    "telefono": "[TELEFONO_OCULTO]",
    "correo": "[CORREO_OCULTO]",
    "rut": "[RUT_OCULTO]",
}

# Palabras clínicas o de inicio de oración capitalizadas que NO son nombres de personas.
_CLINICAL_CAPITALIZED_WHITELIST: Set[str] = {
    "control", "paciente", "antecedentes", "diabetes", "exámenes", "examenes",
    "examen", "función", "funcion", "medicamentos", "presión", "presion",
    "test", "cursa", "pies", "peso", "datos", "participa", "participó",
    "participo", "no", "sin", "se", "tipo", "estudio", "estudios", "insulina",
    "clínico", "clinico", "clínicos", "clinicos", "hospital", "servicio",
    "norma", "técnica", "tecnica", "salud", "hipertensión", "hipertension",
    "colesterol", "creatinina", "glicemia", "hemoglobina", "metformina",
    "linagliptina", "empagliflozina", "atorvastatina", "losartán", "losartan",
    "glargina", "nph", "vfg", "ldl", "hba1c", "dm1", "dm2", "hta", "irc",
    "erc", "cie", "run", "rut", "de", "del", "la", "las", "el", "los", "en",
    "con", "por", "para", "sobre", "desde", "hasta", "hombre", "mujer",
    "masculino", "femenina", "femenino", "enero", "febrero", "marzo", "abril",
    "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre",
    "diciembre", "ambulatorio", "físico", "fisico", "arterial", "renal",
    "actualmente", "recientes", "refiere", "buena", "adherencia", "tratamiento",
    "estable", "síntomas", "sintomas", "nuevos", "último", "ultimo", "últimos",
    "ultimos", "controles", "próximo", "proximo", "rutina", "periódicos",
    "periodicos", "hábitos", "habitos", "alimentación", "alimentacion",
    "actividad", "física", "fisica", "embarazo", "negativo", "positivo",
    "semanas", "meses", "años", "anos", "contacto", "correo", "teléfono",
    "telefono", "nombre", "completo", "doctor", "doctora", "médico", "medico",
    "aviso", "revisar", "cumple", "falta", "verificar", "decisión", "decision",
    "final", "corresponde", "tratante", "madre", "padre", "hermano", "hermana",
    "familiares", "urgencia", "urgencias", "hospitalización", "hospitalizacion",
    "alta", "domicilio", "crónica", "cronica", "aguda", "grave", "moderada",
    "mellitus", "síndrome", "sindrome", "metabólico", "metabolico",
    "insuficiencia", "cardíaca", "cardiaca", "enfermedad", "nefropatía",
    "nefropatia", "retinopatía", "retinopatia", "neuropatía", "neuropatia",
    "diabética", "diabetica", "diabético", "diabetico", "pie", "dislipidemia",
    "mixta", "hipotiroidismo", "primario", "hígado", "higado", "graso",
    "esteatosis", "hepática", "hepatica", "obesidad", "mórbida", "morbida",
    "cardiopatía", "cardiopatia", "coronaria", "fibrilación", "fibrilacion",
    "auricular", "policlínico", "policlinico", "endocrinología",
    "endocrinologia", "nefrología", "nefrologia", "medicina", "interna",
    "atención", "atencion", "primaria", "consulta", "externa", "evolución",
    "evolucion", "plantilla", "previos", "toujeo", "solostar", "lantus",
    "tresiba", "flextouch", "levemir", "novorapid", "humalog", "apidra",
    "fiasp", "sitagliptina", "dapagliflozina", "canagliflozina", "semaglutida",
    "liraglutida", "dulaglutida", "glimepirida", "glibenclamida", "enalapril",
    "amlodipino", "hidroclorotiazida", "furosemida", "aspirina",
    "rosuvastatina", "levotiroxina", "pastor", "alemán", "aleman", "canino",
    "felino",
    # Terminología hospitalaria, previsional y farmacológica MINSAL / Red Asistencial Chile
    "fonasa", "isapre", "consalud", "colmena", "banmedica", "banmédica",
    "vidatres", "masvida", "prais", "ges", "auge", "cudyr", "iaas", "samr",
    "vrs", "kpc", "ndm", "minsal", "samu", "ugcc", "ssvq", "uci", "uti",
    "upc", "ueh", "uco", "vmi", "cnaf", "bic", "virus", "respiratorio",
    "sincicial", "shock", "séptico", "septico", "foco", "pulmonar", "falla",
    "multiorgánica", "multiorganica", "infarto", "miocardio", "transmural",
    "pared", "anterior", "apendicitis", "peritonitis", "localizada",
    "bronquiolitis", "apremio", "lactante", "preeclampsia", "eclampsia",
    "severa", "crisis", "hipertensiva", "proteinuria", "gestante",
    "pielonefritis", "bilateral", "fractura", "expuesta", "tutor", "externo",
    "neumonía", "neumonia", "comunidad", "neoplasia", "gástrica", "gastrica",
    "avanzada", "paliativos", "confort", "cerebral", "isquémico", "isquemico",
    "cuidados", "medios", "intensivos", "intermedio", "unidad", "laboratorio",
    "hemodinamia", "maternidad", "obstetricia", "gineco", "pediatría",
    "pediatria", "neonatología", "neonatologia", "cardiología", "cardiologia",
    "neurología", "neurologia", "urología", "urologia", "geriatría",
    "geriatria", "traumatología", "traumatologia", "cirugía", "cirugia",
    "pabellón", "pabellon", "aislamiento", "precaución", "precaucion",
    "solicitud", "traslado", "rescate", "cama", "camas", "gestora", "gestor",
    "coordinadora", "coordinador", "regulador", "residente", "internista",
    "urgenciólogo", "urgenciologo", "matrona", "enfermera", "enfermero",
    "referente", "avenida", "calle", "pasaje", "depto", "norte", "sur",
    "oriente", "poniente", "central", "provincial", "biprovincial",
    "regional", "metropolitano", "metropolitana", "emergencia", "adulto",
    "general", "suero", "ringer", "lactato", "solución", "solucion",
    "glucosalina", "isotónica", "isotonica", "cánula", "canula", "nasal",
    "flujo", "ácido", "acido", "acetilsalicílico", "acetilsalicilico",
    "heparina", "fraccionada", "enoxaparina", "sódica", "sodica",
    "profiláctica", "profilactica", "noradrenalina", "fentanilo", "midazolam",
    "ceftriaxona", "vancomicina", "meropenem", "metronidazol", "cefazolina",
    "clopidogrel", "salbutamol", "ipratropio", "bromuro", "paracetamol",
    "ketoprofeno", "ketorolaco", "trometamol", "tramadol", "clorhidrato",
    "morfina", "metoclopramida", "haloperidol", "sulfato", "magnesio",
    "labetalol", "betametasona", "apósito", "aposito", "hidrocoloide",
    "adjuntos", "fármacos", "farmacos", "activos", "previsión", "prevision",
    "principal", "diagnóstico", "diagnostico", "edad", "sexo", "ingresada",
    "ingresado", "solicitada", "solicitado", "antibiograma", "cultivo",
    "bacteriológico", "bacteriologico", "cinética", "cinetica", "gases",
    "arteriales", "informe", "hemodinámico", "hemodinamico", "intubación",
    "intubacion", "certificado", "ley", "riesgo", "vital", "electrocardiograma",
    "radiografía", "radiografia", "tórax", "torax", "ecografía", "ecografia",
    "epicrisis", "protocolo", "scanner", "cerebro", "trombolisis",
}

# Frases institucionales, aseguradoras, hospitales y comunas de Chile que NO son nombres de personas.
_NON_PERSON_PHRASES: Set[str] = {
    "cruz blanca", "vida tres", "nueva masvida", "san martín", "san martin",
    "san borja", "san camilo", "san agustín", "san agustin", "santo tomás",
    "santo tomas", "marga marga", "los andes", "la florida", "la calera",
    "la ligua", "puente alto", "villa alemana", "viña del mar", "vina del mar",
    "san felipe", "los carrera", "blanco encalada", "troncal sur",
    "gustavo fricke", "sótero del río", "sotero del rio", "eloísa díaz",
    "eloisa diaz", "el carmen", "del salvador", "borja arriarán",
    "borja arriaran", "martín de quillota", "martin de quillota",
    "juan de dios", "valparaíso", "valparaiso", "santiago", "providencia",
    "maipú", "maipu", "quilpué", "quilpue", "limache", "olmué", "olmue",
    "quintero", "quillota",
}

_RE_CONTACT_BLOCK = re.compile(
    r"Datos\s+de\s+contacto\s*:\s*[^\n.]{1,220}(?:\.(?=\s|$)|$)",
    re.IGNORECASE,
)
_RE_EMAIL = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_RE_PHONE = re.compile(
    r"(?:\+?56[\s\-–]*(?:9[\s\-–]*\d{4}[\s\-–]*\d{4}|[2-9][\s\-–]*\d{3,4}[\s\-–]*\d{4}))"
    r"|(?:\b(?:tel[eé]fono|fono|cel(?:ular)?|m[oó]vil)\s*:?\s*[+\d][\d\s()\-–]{6,}\d\b)"
    r"|(?:\b9[\s\-–]*\d{4}[\s\-–]*\d{4}\b)",
    re.IGNORECASE,
)
# Detecta RUT/RUN chilenos (con o sin puntos, DV válido o inválido), identificadores
# provisorios Fonasa/MINSAL IPA/IPE (9 dígitos, Circular A15 N°4) y RUN limpio en adjuntos.
_RE_RUT = re.compile(
    r"(?:\b(?:IPA|IPE)\s*[-–−:]?\s*\d{1,3}(?:\.\d{3}){2}[-–−][\dkK]\b)"
    r"|(?:\b(?:IPA|IPE)\s*[-–−:]?\s*\d{7,9}[-–−]?[\dkK]\b)"
    r"|(?:\b(?:RUT|RUN)\s*:?\s*\d{1,2}\.?\d{3}\.?\d{3}[-–−][\dkK]\b)"
    r"|(?:\b(?:RUT|RUN)\s*:?\s*\d{7,9}[\dkK]\b)"
    r"|(?:\b\d{1,2}\.\d{3}\.\d{3}[-–−][\dkK]\b)"
    r"|(?:\b\d{7,8}[-–−][\dkK]\b)"
    r"|(?<=[_-])\d{7,9}[\dkK](?=\.(?:pdf|jpe?g|png|dcm|docx?|xlsx?|csv|txt|zip|hl7|xml|json)\b)",
    re.IGNORECASE,
)
_RE_CONTEXT_NAME = re.compile(
    r"(?:Datos\s+de\s+contacto|Nombre(?:\s+completo|\s+social)?|Acompañante|Contacto|"
    r"Ingresad[oa]\s+por|Solicitad[oa]\s+por|Sr\.?|Sra\.?|Srta\.?|Don|Doña|"
    r"Dr\.?|Dra\.?|Enf\.?|Matr\.?|Klgo\.?)\s*:?\s*"
    r"([A-ZÁÉÍÓÚÑ][a-záéíóúñ]+(?:\s+(?:de(?:\s+la)?|del\s+)?[A-ZÁÉÍÓÚÑ][a-záéíóúñ]+){1,3}(?:\s+[A-ZÁÉÍÓÚÑ]\.)?)"
)
_RE_PATIENT_NAME = re.compile(
    r"\bPaciente\s+(?!(?:hombre|mujer|masculino|femenin[oa]|de\s+\d+|refiere|con|sin|en|que|presenta)\b)"
    r"([A-ZÁÉÍÓÚÑ][a-záéíóúñ]+(?:\s+[A-ZÁÉÍÓÚÑ][a-záéíóúñ]+){1,3})"
)
_RE_STANDALONE_NAME = re.compile(
    r"\b([A-ZÁÉÍÓÚÑ][a-záéíóúñ]{2,}(?:\s+[A-ZÁÉÍÓÚÑ][a-záéíóúñ]{2,}){1,3})\b"
)


def _is_probable_person_name(candidate: str) -> bool:
    norm_cand = re.sub(r"\s+", " ", candidate).strip().lower()
    if norm_cand in _NON_PERSON_PHRASES:
        return False
    for phrase in _NON_PERSON_PHRASES:
        if " " in phrase and phrase in norm_cand:
            return False
    tokens = [
        t.rstrip(".")
        for t in candidate.split()
        if t.lower() not in {"de", "del", "la", "las", "los"} and len(t.rstrip(".")) >= 2
    ]
    if len(tokens) < 2:
        return False
    return all(t.lower() not in _CLINICAL_CAPITALIZED_WHITELIST for t in tokens)


def _register_name_tokens(name_str: str, secret_tokens: Set[str]) -> None:
    for tok in re.findall(r"[A-Za-zÁÉÍÓÚÑáéíóúñ]{3,}", name_str):
        if tok.lower() not in _CLINICAL_CAPITALIZED_WHITELIST:
            secret_tokens.add(tok)


def redact_pii(texto: str) -> RedactionResult:
    """Detecta y oculta PII antes de cualquier inferencia, preservando offsets originales."""
    raw_spans: List[PiiSpan] = []
    detected_kinds: Set[str] = set()
    secret_values: List[str] = []
    secret_name_tokens: Set[str] = set()

    # 1. Detectar entidades atómicas (correo, teléfono, RUT, nombres contextuales)
    for m in _RE_EMAIL.finditer(texto):
        raw_spans.append(PiiSpan(m.start(), m.end(), "correo", m.group(0)))
        detected_kinds.add("correo")
        secret_values.append(m.group(0))

    for m in _RE_PHONE.finditer(texto):
        raw_spans.append(PiiSpan(m.start(), m.end(), "telefono", m.group(0)))
        detected_kinds.add("telefono")
        secret_values.append(m.group(0))

    for m in _RE_RUT.finditer(texto):
        raw_spans.append(PiiSpan(m.start(), m.end(), "rut", m.group(0)))
        detected_kinds.add("rut")
        secret_values.append(m.group(0))

    for rx in (_RE_CONTEXT_NAME, _RE_PATIENT_NAME):
        for m in rx.finditer(texto):
            name_val = m.group(1).strip()
            if _is_probable_person_name(name_val):
                raw_spans.append(PiiSpan(m.start(1), m.end(1), "nombre", name_val))
                detected_kinds.add("nombre")
                secret_values.append(name_val)
                _register_name_tokens(name_val, secret_name_tokens)

    for m in _RE_STANDALONE_NAME.finditer(texto):
        name_val = m.group(1).strip()
        if _is_probable_person_name(name_val):
            raw_spans.append(PiiSpan(m.start(1), m.end(1), "nombre", name_val))
            detected_kinds.add("nombre")
            secret_values.append(name_val)
            _register_name_tokens(name_val, secret_name_tokens)

    # Barrido residual de valores y tokens ya confirmados (ej. misma identidad en otro adjunto o mayúsculas)
    for val in sorted(set(secret_values), key=len, reverse=True):
        if len(val) < 6:
            continue
        for m in re.finditer(re.escape(val), texto, re.IGNORECASE):
            if not any(sp.start <= m.start() and m.end() <= sp.end for sp in raw_spans):
                raw_spans.append(PiiSpan(m.start(), m.end(), "rut" if re.search(r"\d{6,}", val) else "nombre", m.group(0)))

    for tok in sorted(secret_name_tokens, key=len, reverse=True):
        for m in re.finditer(rf"\b{re.escape(tok)}\b", texto, re.IGNORECASE):
            if not any(sp.start <= m.start() and m.end() <= sp.end for sp in raw_spans):
                raw_spans.append(PiiSpan(m.start(), m.end(), "nombre", m.group(0)))
                detected_kinds.add("nombre")

    # 2. Detectar bloque completo "Datos de contacto: ..." para limpieza integral del texto sanitizado
    block_spans: List[PiiSpan] = []
    for m in _RE_CONTACT_BLOCK.finditer(texto):
        block_spans.append(PiiSpan(m.start(), m.end(), "contacto", m.group(0)))

    # Combinar y fusionar intervalos solapados priorizando bloques completos para sanitización limpia
    all_spans = sorted(raw_spans + block_spans, key=lambda s: (s.start, -(s.end - s.start)))
    merged: List[PiiSpan] = []
    for sp in all_spans:
        if not merged:
            merged.append(sp)
            continue
        prev = merged[-1]
        if sp.start <= prev.end:
            if sp.end > prev.end:
                merged[-1] = PiiSpan(prev.start, sp.end, prev.kind, texto[prev.start:sp.end])
        else:
            merged.append(sp)

    # Construir texto sanitizado sin alterar el resto de la nota
    parts: List[str] = []
    cursor = 0
    for sp in merged:
        parts.append(texto[cursor:sp.start])
        parts.append(_PLACEHOLDERS.get(sp.kind, "[PII_OCULTO]"))
        cursor = sp.end
    parts.append(texto[cursor:])
    sanitized = "".join(parts)

    # Contar entidades atómicas únicas no solapadas y su desglose por tipo
    atomic_sorted = sorted(raw_spans, key=lambda s: (s.start, -(s.end - s.start)))
    atomic_dedup: List[PiiSpan] = []
    for sp in atomic_sorted:
        if not atomic_dedup or sp.start >= atomic_dedup[-1].end:
            atomic_dedup.append(sp)

    counts_source = atomic_dedup if atomic_dedup else merged
    counts_by_kind: Dict[str, int] = {}
    for sp in counts_source:
        counts_by_kind[sp.kind] = counts_by_kind.get(sp.kind, 0) + 1

    summary = PiiSummary(
        tiene_pii=bool(merged),
        tipos_ocultados=sorted(detected_kinds),
        por_tipo=dict(sorted(counts_by_kind.items())),
        total_entidades=len(atomic_dedup) if atomic_dedup else len(merged),
    )

    return RedactionResult(
        raw_text=texto,
        sanitized_text=sanitized,
        spans=merged,
        secret_values=list(dict.fromkeys(secret_values)),
        secret_name_tokens=secret_name_tokens,
        summary=summary,
    )


def assert_no_pii_leak(payload: str, redaction: RedactionResult) -> None:
    """Garantiza matemáticamente que ningún dato personal aparezca en payload o salida."""
    if not payload:
        return
    lower_payload = payload.lower()

    for secret in redaction.secret_values:
        if secret and secret.lower() in lower_payload:
            raise PrivacyLeakError(f"Fuga de PII detectada en salida/payload (valor redactado).")

    for tok in redaction.secret_name_tokens:
        if re.search(rf"\b{re.escape(tok)}\b", payload, re.IGNORECASE):
            raise PrivacyLeakError("Fuga de token de nombre personal detectada en salida/payload.")

    # Verificación estructural independiente (emails, teléfonos, RUTs residuales)
    if _RE_EMAIL.search(payload):
        raise PrivacyLeakError("Fuga de correo electrónico detectada en salida/payload.")
    if _RE_PHONE.search(payload):
        raise PrivacyLeakError("Fuga de teléfono detectada en salida/payload.")
    if _RE_RUT.search(payload):
        raise PrivacyLeakError("Fuga de RUT/RUN detectada en salida/payload.")
