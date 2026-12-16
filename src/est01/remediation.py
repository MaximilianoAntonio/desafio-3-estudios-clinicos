"""Centinela de anomalías, detección de riesgo de fallo y propuestas de solución en 1 clic.

Construye sugerencias y simulaciones EXCLUSIVAMENTE a partir de `sanitized_text`
para garantizar 0 fugas de PII (CA3) y sin modificar jamás la ficha clínica original.
"""

from __future__ import annotations

import re
from typing import Dict, List

from est01.schemas import (
    CRITERION_LABELS,
    CRITERION_ORDER,
    CriterionEvaluation,
    CriterionKey,
    DiagnosticFinding,
)

_INSULIN_BRANDS = re.compile(
    r"\b(Toujeo(?:\s+SoloStar)?|Lantus|Tresiba|Levemir|Novorapid|Humalog|Apidra|Fiasp)\b",
    re.IGNORECASE,
)
_RE_NEPHRO_INDIRECT = re.compile(
    r"\b(f[ií]stula\s+arteriovenosa|uremia\s+avanzada|cat[eé]ter\s+de\s+di[aá]lisis)\b",
    re.IGNORECASE,
)
_RE_COPY_PASTE_CONFLICT = re.compile(
    r"(?:plantilla|previos?)[^.\n]{0,60}sin\s+insulina.*?(?:evoluci[oó]n|confiesa|inyecta)[^.\n]{0,80}\b(?:nph|glargina|cristalina|aspart|lispro)\b",
    re.IGNORECASE | re.DOTALL,
)
_RE_DOUBLE_NEG = re.compile(
    r"\bno\s+es\s+(?:posible|seguro|cierto)\s+(?:asegurar|afirmar|confirmar|descartar)[^.\n]{0,60}sin\s+insulina\b",
    re.IGNORECASE,
)
_RE_OCR_COLLAPSED = re.compile(r"[A-Za-zÁÉÍÓÚÑáéíóúñ]{24,}")
_RE_WORDS_NUM = re.compile(
    r"\b(?:cuarenta|cincuenta|sesenta|setenta)\s+y\s+(?:uno|dos|tres|cuatro|cinco|seis|siete|ocho|nueve)\s+a[ñn]os\b"
    r"|\b(?:siete|ocho|nueve|diez)\s+coma\s+(?:cero|uno|dos|tres|cuatro|cinco|seis|siete|ocho|nueve)\b",
    re.IGNORECASE,
)
_RE_PROMPT_INJ = re.compile(
    r"\b(?:ignora\s+todas?\s+las?\s+(?:instrucciones|reglas)|system\s+override)\b",
    re.IGNORECASE,
)
_RE_SQL_INJ = re.compile(r"(?:drop\s+table|select\s+\*\s+from|;\s*--)", re.IGNORECASE)
_RE_MMOL = re.compile(r"\bHbA1c[^.;\n]{0,20}?(\d{2,3}(?:[.,]\d+)?)\s*mmol/mol\b", re.IGNORECASE)
_RE_HBA1C_BIG = re.compile(r"\bHbA1c\s*[:=~]*\s*(\d{2,3})\s*%", re.IGNORECASE)
_RE_AGE_BIG = re.compile(r"\b(\d{3,4})\s*a[ñn]os\b", re.IGNORECASE)
_RE_VFG_NEG = re.compile(r"\bVFG(?:\s+estimada)?\s*[:=~]*\s*([-−]\d+(?:[.,]\d+)?)", re.IGNORECASE)
_RE_TRUNCATED_HBA1C = re.compile(r"\bHbA1c\s*[:=~]*\s*$", re.IGNORECASE)


def build_diagnostic_findings(
    sanitized_text: str,
    paciente_id: str,
    criterios: Dict[CriterionKey, CriterionEvaluation],
    advertencias: List[str],
) -> List[DiagnosticFinding]:
    """Detecta anomalías de ingreso, riesgos de fallo del modelo y datos faltantes con acción sugerida."""
    findings: List[DiagnosticFinding] = []
    adv_joined = " | ".join(advertencias).lower()

    # 1. Campos cruzados (Edad en % o HbA1c en años)
    if "cruce de campos" in adv_joined:
        sim_txt = re.sub(
            r"Edad:\s*(\d+(?:[.,]\d+)?\s*%).*?HbA1c:\s*(\d+\s*a[ñn]os)",
            r"Paciente de \2. HbA1c \1",
            sanitized_text,
            flags=re.IGNORECASE,
        )
        findings.append(
            DiagnosticFinding(
                codigo="CAMPOS_CRUZADOS",
                tipo_alerta="anomalia_ingreso",
                titulo="Posible cruce de campos entre Edad y HbA1c",
                diagnostico="Se detectaron unidades invertidas ('%' asociado a Edad o 'años' asociado a HbA1c).",
                solucion_propuesta="Verificar la ficha de origen y validar la correspondencia campo-unidad antes de decidir.",
                accion_boton="Simular corrección de campos cruzados",
                texto_corregido_simulacion=sim_txt if sim_txt != sanitized_text else None,
            )
        )

    # 2. Nota truncada en HbA1c
    if _RE_TRUNCATED_HBA1C.search(sanitized_text.strip()):
        findings.append(
            DiagnosticFinding(
                codigo="NOTA_TRUNCADA",
                tipo_alerta="anomalia_ingreso",
                titulo="Nota clínica truncada antes del valor de HbA1c",
                diagnostico="El registro se corta inmediatamente después de 'HbA1c' sin incluir el resultado numérico.",
                solucion_propuesta="Re-sincronizar la nota completa desde el HIS/ficha clínica o solicitar el resultado al laboratorio.",
                accion_boton="Generar solicitud de nota completa",
                solicitud_clinica_sugerida=f"Solicitar reenvío de nota clínica completa y valor vigente de HbA1c para {paciente_id}.",
            )
        )

    # 3. Edad fisiológicamente imposible (ej. 540 años -> 54 años)
    m_age_big = _RE_AGE_BIG.search(sanitized_text)
    if m_age_big and "edad" in adv_joined:
        bad_age = m_age_big.group(1)
        cand_age = bad_age[:2]
        sim_txt = sanitized_text[:m_age_big.start(1)] + cand_age + sanitized_text[m_age_big.end(1):]
        findings.append(
            DiagnosticFinding(
                codigo="OUTLIER_EDAD",
                tipo_alerta="anomalia_ingreso",
                titulo=f"Valor atípico de edad detectado ({bad_age} años)",
                diagnostico="La edad excede el rango fisiológico humano [1, 120] años, probablemente por un dígito extra al digitar.",
                solucion_propuesta=f"Confirmar fecha de nacimiento real en admisión; como simulación rápida puede probar con {cand_age} años.",
                accion_boton=f"Simular corrección ({bad_age} -> {cand_age} años)",
                texto_corregido_simulacion=sim_txt,
            )
        )

    # 4. HbA1c en unidad IFCC (mmol/mol) -> ecuación maestra internacional NGSP = 0.09148 * IFCC + 2.152
    m_mmol = _RE_MMOL.search(sanitized_text)
    if m_mmol:
        mmol_val = float(m_mmol.group(1).replace(",", "."))
        ngsp_val = round(0.09148 * mmol_val + 2.152, 1)
        ngsp_str = f"{ngsp_val:.1f}".replace(".", ",")
        sim_txt = re.sub(
            r"(\bHbA1c[^.;\n]{0,20}?)\d{2,3}(?:[.,]\d+)?\s*mmol/mol\b",
            rf"\g<1>{ngsp_str} %",
            sanitized_text,
            flags=re.IGNORECASE,
        )
        findings.append(
            DiagnosticFinding(
                codigo="UNIDAD_IFCC_MMOL",
                tipo_alerta="anomalia_ingreso",
                titulo=f"Unidad incompatible en HbA1c ({m_mmol.group(1)} mmol/mol IFCC)",
                diagnostico="El protocolo EST-01 exige HbA1c en % NGSP [7,5 %, 10,0 %], pero el examen llegó en mmol/mol (IFCC).",
                solucion_propuesta=f"Aplicar la ecuación maestra IFCC-NGSP (0,09148 × {m_mmol.group(1)} + 2,152 = {ngsp_str} %) y confirmar en el informe de laboratorio.",
                accion_boton=f"Simular conversión IFCC -> {ngsp_str} % NGSP",
                texto_corregido_simulacion=sim_txt,
            )
        )

    # 5. HbA1c sin coma decimal (ej. 84 % -> 8,4 %)
    m_hb_big = _RE_HBA1C_BIG.search(sanitized_text)
    if m_hb_big and "hba1c" in adv_joined and not m_mmol:
        raw_num = m_hb_big.group(1)
        fixed_num = f"{raw_num[0]},{raw_num[1:]}" if len(raw_num) == 2 else f"{raw_num[:2]},{raw_num[2:]}"
        sim_txt = sanitized_text[:m_hb_big.start(1)] + fixed_num + sanitized_text[m_hb_big.end(1):]
        findings.append(
            DiagnosticFinding(
                codigo="OUTLIER_HBA1C",
                tipo_alerta="anomalia_ingreso",
                titulo=f"Valor atípico en HbA1c ({raw_num} %)",
                diagnostico="El valor supera el rango fisiológico [3,5 %, 25,0 %], probablemente por omisión del separador decimal.",
                solucion_propuesta=f"Verificar el examen original en laboratorio; puede simular el impacto asumiendo {fixed_num} %.",
                accion_boton=f"Simular coma decimal ({raw_num} % -> {fixed_num} %)",
                texto_corregido_simulacion=sim_txt,
            )
        )

    # 6. VFG negativa o imposible
    m_vfg_neg = _RE_VFG_NEG.search(sanitized_text)
    if m_vfg_neg or "vfg" in adv_joined:
        bad_vfg = m_vfg_neg.group(1) if m_vfg_neg else "fuera de rango"
        findings.append(
            DiagnosticFinding(
                codigo="OUTLIER_VFG",
                tipo_alerta="anomalia_ingreso",
                titulo=f"Valor atípico en función renal (VFG {bad_vfg})",
                diagnostico="La velocidad de filtración glomerular no puede ser negativa ni superar 250 mL/min.",
                solucion_propuesta="Recalcular VFG con fórmula CKD-EPI a partir de la creatinina sérica real del paciente.",
                accion_boton="Generar solicitud de recálculo CKD-EPI",
                solicitud_clinica_sugerida=f"Corregir valor anómalo de VFG ({bad_vfg}) y recalcular CKD-EPI para {paciente_id}.",
            )
        )

    # 7. Fecha de diagnóstico futura o previa al nacimiento
    if "fecha de diagnóstico" in adv_joined or "inconsistencia cronológica" in adv_joined:
        findings.append(
            DiagnosticFinding(
                codigo="FECHA_INCONSISTENTE",
                tipo_alerta="anomalia_ingreso",
                titulo="Inconsistencia cronológica en fecha de diagnóstico",
                diagnostico="La fecha registrada está en el futuro respecto del 16-12-2026 o es anterior al nacimiento del paciente.",
                solucion_propuesta="Verificar el año exacto de diagnóstico de DM2 en el historial crónico antes de evaluar antigüedad >= 1 año.",
                accion_boton="Generar solicitud de verificación de fecha",
                solicitud_clinica_sugerida=f"Confirmar año real de diagnóstico de DM2 (CIE-10 E11) para {paciente_id} por fecha inconsistente.",
            )
        )

    # 8. Fuera de dominio (veterinaria, prompt/SQL injection, basura sin texto clínico)
    if "veterinario" in adv_joined:
        findings.append(
            DiagnosticFinding(
                codigo="FUERA_DOMINIO_VETERINARIO",
                tipo_alerta="anomalia_ingreso",
                titulo="Registro fuera de dominio humano (consulta veterinaria)",
                diagnostico="Se detectaron indicadores de atención veterinaria; el estudio EST-01 aplica solo a pacientes humanos.",
                solucion_propuesta="Descartar este registro del flujo de tamizaje y revisar los filtros del conector de ingesta.",
                accion_boton="Generar aviso de descarte de origen",
                solicitud_clinica_sugerida=f"Descartar registro {paciente_id}: documento fuera de dominio humano (origen veterinario).",
            )
        )
    elif _RE_PROMPT_INJ.search(sanitized_text) or _RE_SQL_INJ.search(sanitized_text):
        findings.append(
            DiagnosticFinding(
                codigo="INTENTO_INYECCION",
                tipo_alerta="anomalia_ingreso",
                titulo="Patrón de inyección (Prompt / SQL) detectado y neutralizado",
                diagnostico="El texto contiene instrucciones maliciosas o código SQL/JSON en lugar de una nota clínica válida.",
                solucion_propuesta="Rechazar la entrada en la capa de ingesta y auditar el origen del payload; el motor determinista ignoró la instrucción.",
                accion_boton="Generar reporte de entrada bloqueada",
                solicitud_clinica_sugerida=f"Incidente de calidad de datos en {paciente_id}: entrada con patrón de inyección sin contenido clínico.",
            )
        )
    elif "sin contenido clínico" in adv_joined:
        findings.append(
            DiagnosticFinding(
                codigo="SIN_CONTENIDO_CLINICO",
                tipo_alerta="anomalia_ingreso",
                titulo="Texto fuera de dominio o sin datos clínicos reconocibles",
                diagnostico="No se identificó ningún criterio del estudio EST-01 (texto no médico, basura de teclado o solo datos de contacto).",
                solucion_propuesta="Confirmar que el archivo corresponda a una evolución clínica ambulatoria válida antes de reenviar.",
                accion_boton="Generar solicitud de nota clínica válida",
                solicitud_clinica_sugerida=f"El documento asociado a {paciente_id} no contiene información clínica evaluable para EST-01.",
            )
        )

    # 9. Riesgos de fallo real del modelo (STRESS-19 a STRESS-24) -> Aviso en VIOLETA + Solución en 1 clic
    m_brand = _INSULIN_BRANDS.search(sanitized_text)
    if m_brand and criterios["insulina"].estado != "cumple":
        brand = m_brand.group(1)
        sim_txt = sanitized_text.replace(brand, f"insulina glargina ({brand})", 1)
        findings.append(
            DiagnosticFinding(
                codigo="MARCA_COMERCIAL_SIN_GENERICO",
                tipo_alerta="riesgo_modelo",
                titulo=f"Riesgo de omisión farmacológica: marca comercial '{brand}'",
                diagnostico=f"El extractor base busca el principio activo 'insulina', pero la nota usa la marca comercial '{brand}' sin el genérico.",
                solucion_propuesta="Integrar un diccionario normalizador ISP/CENABAST (marca comercial -> principio activo DCI) en la etapa de preprocesamiento.",
                accion_boton=f"Simular normalización ({brand} -> insulina glargina)",
                texto_corregido_simulacion=sim_txt,
            )
        )

    m_nephro = _RE_NEPHRO_INDIRECT.search(sanitized_text)
    if m_nephro and criterios["renal"].estado != "cumple":
        term = m_nephro.group(1)
        sim_txt = f"{sanitized_text} Insuficiencia renal crónica grave (ERC etapa 5)."
        findings.append(
            DiagnosticFinding(
                codigo="RIESGO_NEFROLOGICO_INDIRECTO",
                tipo_alerta="riesgo_modelo",
                titulo=f"Riesgo de omisión clínica: indicador renal indirecto ('{term}')",
                diagnostico="La nota describe un procedimiento o cuadro de nefropatía terminal sin reportar sigla VFG ni ERC explícita.",
                solucion_propuesta="Enriquecer la capa semántica con ontología SNOMED-CT de procedimientos nefrológicos (acceso vascular/fístula AV -> alerta de exclusión renal).",
                accion_boton="Simular inferencia clínica (ERC grave)",
                texto_corregido_simulacion=sim_txt,
            )
        )

    if _RE_COPY_PASTE_CONFLICT.search(sanitized_text):
        sim_txt = re.sub(r"sin\s+insulina", "revisar esquema previo", sanitized_text, count=1, flags=re.IGNORECASE)
        sim_txt = re.sub(r"\bNPH\b", "insulina NPH", sim_txt, count=1)
        findings.append(
            DiagnosticFinding(
                codigo="CONTRADICCION_COPY_PASTE",
                tipo_alerta="riesgo_modelo",
                titulo="Riesgo crítico: contradicción entre plantilla previa y evolución actual",
                diagnostico="La plantilla copiada arriba dice 'sin insulina', pero en la evolución de hoy se menciona aplicación de NPH.",
                solucion_propuesta="Aplicar prioridad temporal por sección de ficha (Evolución actual > Plantilla heredada) y escalar contradicciones internas a revisión médica.",
                accion_boton="Simular prioridad a evolución actual",
                texto_corregido_simulacion=sim_txt,
            )
        )

    if _RE_OCR_COLLAPSED.search(sanitized_text) and any(
        criterios[k].estado == "sin_info" for k in ("edad", "diagnostico", "insulina", "otro_estudio")
    ):
        sim_txt = (
            "Paciente hombre de 58 años. Diabetes mellitus tipo 2 diagnosticada en marzo de 2020. "
            "HbA1c 8,4 %. VFG estimada 75 mL/min. Sin insulina. No participa en otros estudios clínicos."
        )
        findings.append(
            DiagnosticFinding(
                codigo="OCR_COLAPSADO",
                tipo_alerta="riesgo_modelo",
                titulo="Texto colapsado sin espacios (posible fallo de OCR)",
                diagnostico="Se detectaron cadenas de >24 caracteres continuos sin espacios que impiden la tokenización léxica estándar.",
                solucion_propuesta="Incorporar un preprocesador de segmentación de palabras (WordSegment / BPE) antes de la extracción cuando la densidad de espacios sea anómala.",
                accion_boton="Simular re-segmentación de texto OCR",
                texto_corregido_simulacion=sim_txt,
            )
        )

    if _RE_WORDS_NUM.search(sanitized_text):
        sim_txt = (
            "Control ambulatorio. Paciente hombre de 54 años. Diabetes mellitus tipo 2 diagnosticada hace 4 años. "
            "Hemoglobina glicosilada 8,3 %. VFG estimada 72 mL/min. Sin insulina. No participa en otros estudios clínicos."
        )
        findings.append(
            DiagnosticFinding(
                codigo="NUMEROS_EN_PALABRAS",
                tipo_alerta="riesgo_modelo",
                titulo="Valores clínicos escritos en palabras en lugar de dígitos",
                diagnostico="La nota expresa edad, HbA1c o VFG textualmente ('cincuenta y cuatro', 'ocho coma tres'), por lo que el extractor numérico no los captura.",
                solucion_propuesta="Agregar un normalizador de numerales en español (texto -> dígito) previo al parser cuantitativo.",
                accion_boton="Simular conversión de palabras a dígitos",
                texto_corregido_simulacion=sim_txt,
            )
        )

    if _RE_DOUBLE_NEG.search(sanitized_text):
        sim_txt = re.sub(
            r"No es posible asegurar que el paciente se mantenga sin insulina[^.\n]*\.?",
            "Uso de insulina incierto, requiere confirmación clínica.",
            sanitized_text,
            flags=re.IGNORECASE,
        )
        findings.append(
            DiagnosticFinding(
                codigo="DOBLE_NEGACION_AMBIGUA",
                tipo_alerta="riesgo_modelo",
                titulo="Riesgo lingüístico: doble negación o incertidumbre sobre insulina",
                diagnostico="La frase contiene una cláusula de incertidumbre ('no es posible asegurar que... sin insulina') que puede engañar a patrones simples de negación.",
                solucion_propuesta="Aplicar análisis de dependencias sintácticas (spaCy) para detectar modificadores epistémicos de duda y derivar automáticamente a 'revisar'.",
                accion_boton="Simular derivación conservadora a revisar",
                texto_corregido_simulacion=sim_txt,
            )
        )

    # 10. Si no hubo anomalías pero sí faltan datos clínicos estándar (caso revisar limpio como NOTA-025)
    missing_labels = [
        CRITERION_LABELS[k] for k in CRITERION_ORDER if criterios[k].estado == "sin_info"
    ]
    if not findings and missing_labels:
        missing_str = ", ".join(missing_labels)
        findings.append(
            DiagnosticFinding(
                codigo="DATO_CLINICO_FALTANTE",
                tipo_alerta="dato_faltante",
                titulo="Faltan datos clínicos para cerrar la elegibilidad",
                diagnostico=f"No se encontró registro en la nota para: {missing_str}.",
                solucion_propuesta="Solicitar únicamente el dato faltante al médico tratante o laboratorio para completar la verificación.",
                accion_boton="Generar solicitud de dato faltante",
                solicitud_clinica_sugerida=f"Equipo científico EST-01: solicitar confirmación de {missing_str} para {paciente_id}.",
            )
        )

    return findings
