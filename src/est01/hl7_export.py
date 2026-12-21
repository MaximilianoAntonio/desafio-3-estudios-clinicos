"""Exportador clínico interoperable en estándar HL7 (FHIR R4 y HL7 v2.5.1 ORU^R01).

Decisión arquitectónica:
Se adopta el estándar internacional HL7 en sus dos representaciones hospitalarias
principales (HL7 FHIR R4 JSON Bundle alineado a Core-CL / MINSAL Norma Técnica N°231
y mensajes HL7 v2.5.1 pipe-delimited ORU^R01) para:
1. Interoperar directamente con sistemas HIS/ficha clínica electrónica.
2. Preservar privacidad estricta (CA3/R6): solo código PAC-###, 0 PII verificada
   mediante `assert_no_pii_leak` antes de emitir cualquier artefacto.
3. Transportar las citas literales verificadas (CA2), CIE-10 (E11/E10) y dejar
   constancia explícita en `Provenance` / `OBX-DECISION_MEDICA` de la decisión
   tomada por el médico tratante (visto, acepto_evaluar, descarto o pendiente).
"""

from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Optional, Tuple

from est01.privacy import RedactionResult, assert_no_pii_leak, redact_pii
from est01.schemas import (
    CRITERION_LABELS,
    CRITERION_ORDER,
    CriterionKey,
    DoctorAction,
    DoctorDecisionRecord,
    REFERENCE_DATE,
    ScreeningResult,
)

CRITERION_LOINC_MAP: Dict[CriterionKey, Dict[str, str]] = {
    "edad": {
        "code": "30525-0",
        "display": "Age",
        "order_text": "Verificar fecha de nacimiento / edad exacta en admisión",
    },
    "diagnostico": {
        "code": "11348-0",
        "display": "History of Past illness note",
        "order_text": "Confirmar antigüedad (>= 1 año) de diagnóstico DM2 (CIE-10 E11) en ficha crónica",
    },
    "hba1c": {
        "code": "4548-4",
        "display": "Hemoglobin A1c/Hemoglobin.total in Blood",
        "order_text": "Solicitar examen de laboratorio HbA1c (% NGSP) vigente vía médico tratante",
    },
    "embarazo": {
        "code": "2106-3",
        "display": "Choriogonadotropin (pregnancy test) [Presence] in Urine",
        "order_text": "Solicitar test de embarazo (beta-hCG) vigente vía médico tratante",
    },
    "renal": {
        "code": "62238-1",
        "display": "Glomerular filtration rate/1.73 sq M.predicted (CKD-EPI)",
        "order_text": "Solicitar VFG estimada (CKD-EPI, mL/min) vía médico tratante",
    },
    "insulina": {
        "code": "10160-0",
        "display": "History of Medication use Narrative",
        "order_text": "Confirmar conciliación farmacológica actual (uso o ausencia de insulina) con médico tratante",
    },
    "otro_estudio": {
        "code": "11329-0",
        "display": "History general Narrative",
        "order_text": "Verificar ausencia de participación en otros estudios clínicos (< 6 meses)",
    },
}

DECISION_LABELS: Dict[DoctorAction, str] = {
    "pendiente": "Pendiente de decisión del médico tratante",
    "visto": "Aviso visto por médico tratante",
    "acepto_evaluar": "Aceptó evaluar elegibilidad con el paciente",
    "descarto": "Candidatura descartada por médico tratante",
}


def _escape_hl7_v2(text: str) -> str:
    """Escapa caracteres delimitadores reservados según HL7 v2.5.1 §2.7."""
    if not text:
        return ""
    clean = re.sub(r"[\r\n]+", " ", str(text)).strip()
    return (
        clean.replace("\\", "\\E\\")
        .replace("|", "\\F\\")
        .replace("^", "\\S\\")
        .replace("&", "\\T\\")
        .replace("~", "\\R\\")
    )


def _iso_to_hl7_ts(iso_ts: str) -> str:
    digits = re.sub(r"\D", "", iso_ts or "")
    if len(digits) >= 14:
        return digits[:14]
    return f"{REFERENCE_DATE.strftime('%Y%m%d')}120000"


def _fhir_gender(sexo_codigo: str) -> str:
    if sexo_codigo == "1":
        return "male"
    if sexo_codigo == "2":
        return "female"
    return "unknown"


def _hl7_v2_sex(sexo_codigo: str) -> str:
    if sexo_codigo == "1":
        return "M"
    if sexo_codigo == "2":
        return "F"
    return "U"


def _fhir_research_subject_status(
    resultado: str, decision_estado: DoctorAction
) -> str:
    if decision_estado == "acepto_evaluar":
        return "on-study-screening"
    if decision_estado == "descarto":
        return "ineligible"
    if resultado == "candidato":
        return "candidate"
    if resultado == "revisar":
        return "pending-on-target"
    return "ineligible"


def build_decision_statement(
    result: ScreeningResult,
    decision: Optional[DoctorDecisionRecord] = None,
) -> Dict[str, Any]:
    """Construye la trazabilidad explícita de la decisión tomada por el médico tratante."""
    estado: DoctorAction = (
        decision.estado if decision is not None else result.aviso_medico.estado_revision
    )
    medico_id = (
        decision.medico_id
        if decision is not None and decision.medico_id
        else result.medico_id
    )
    timestamp_utc = (
        decision.timestamp_utc
        if decision is not None and decision.timestamp_utc
        else f"{REFERENCE_DATE.isoformat()}T12:00:00+00:00"
    )
    raw_comment = (decision.comentario.strip() if decision and decision.comentario else "")
    comentario = redact_pii(raw_comment).sanitized_text if raw_comment else ""
    etiqueta = DECISION_LABELS[estado]

    if estado != "pendiente":
        decision_tomada = True
        comment_part = f" Comentario: {comentario}." if comentario else ""
        declaracion = (
            f"Se tomó la decisión médica '{estado}' ({etiqueta}) por {medico_id} "
            f"el {timestamp_utc}.{comment_part} "
            "La decisión clínica final corresponde siempre a las personas."
        )
    else:
        decision_tomada = False
        declaracion = (
            f"Aún no se ha tomado decisión médica definitiva (estado: pendiente para {medico_id}). "
            f"El resultado del asistente ('{result.resultado_display}') es una propuesta auditable; "
            "la decisión clínica final corresponde siempre al médico tratante."
        )

    return {
        "decision_tomada": decision_tomada,
        "estado": estado,
        "etiqueta": etiqueta,
        "medico_id": medico_id,
        "timestamp_utc": timestamp_utc,
        "comentario": comentario,
        "declaracion": declaracion,
    }


def _verify_export_privacy(payload_text: str, redaction: Optional[RedactionResult]) -> None:
    """Garantiza 0 fugas PII (CA3) tanto contra la nota original como estructuralmente."""
    if redaction is not None:
        assert_no_pii_leak(payload_text, redaction)
    else:
        assert_no_pii_leak(payload_text, redact_pii(""))


def export_to_fhir_r4(
    result: ScreeningResult,
    redaction: Optional[RedactionResult] = None,
    decision: Optional[DoctorDecisionRecord] = None,
) -> Dict[str, Any]:
    """Exporta un ScreeningResult y su decisión médica a un Bundle estándar HL7 FHIR R4."""
    dec = build_decision_statement(result, decision)
    nid_slug = re.sub(r"[^a-zA-Z0-9-]", "-", result.nota_id).lower()
    motor_slug = re.sub(r"[^a-zA-Z0-9-]", "-", result.motor_usado).lower()[:48]

    entries: List[Dict[str, Any]] = []

    # 1. Patient (solo PAC-###, Norma Técnica N°231, 0 PII)
    patient_res: Dict[str, Any] = {
        "resourceType": "Patient",
        "id": result.paciente_id,
        "meta": {
            "profile": [
                "https://hl7chile.cl/fhir/ig/clcore/StructureDefinition/CorePacienteCl"
            ]
        },
        "identifier": [
            {
                "use": "official",
                "type": {
                    "coding": [
                        {
                            "system": "https://deis.minsal.cl/norma-tecnica-n231/tipo-identificador",
                            "code": result.tipo_identificador_codigo,
                            "display": result.tipo_identificador_valor,
                        }
                    ]
                },
                "system": "urn:est01:paciente-codigo",
                "value": result.paciente_id,
            }
        ],
        "gender": _fhir_gender(result.sexo_biologico_codigo),
        "extension": [
            {
                "url": "https://deis.minsal.cl/norma-tecnica-n231/sexo-biologico",
                "valueCoding": {
                    "system": "https://deis.minsal.cl/norma-tecnica-n231/sexo-biologico",
                    "code": result.sexo_biologico_codigo,
                    "display": result.sexo_biologico_valor,
                },
            }
        ],
    }
    entries.append(
        {"fullUrl": f"urn:est01:Patient:{result.paciente_id}", "resource": patient_res}
    )

    # 2. Practitioner (médico tratante)
    practitioner_res: Dict[str, Any] = {
        "resourceType": "Practitioner",
        "id": dec["medico_id"],
        "identifier": [
            {"system": "urn:est01:medico-tratante", "value": dec["medico_id"]}
        ],
    }
    entries.append(
        {
            "fullUrl": f"urn:est01:Practitioner:{dec['medico_id']}",
            "resource": practitioner_res,
        }
    )

    # 3. ResearchStudy (EST-01)
    study_res: Dict[str, Any] = {
        "resourceType": "ResearchStudy",
        "id": "EST-01",
        "status": "active",
        "title": "Estudio clínico ficticio EST-01 — Diabetes mellitus tipo 2",
        "condition": [
            {
                "coding": [
                    {
                        "system": "http://hl7.org/fhir/sid/icd-10",
                        "code": "E11",
                        "display": "Diabetes mellitus tipo 2",
                    }
                ]
            }
        ],
    }
    entries.append({"fullUrl": "urn:est01:ResearchStudy:EST-01", "resource": study_res})

    # 4. Condition (CIE-10 E11 / E10 si fue identificado)
    if result.cie10_codigo:
        cond_id = f"cond-{nid_slug}"
        cond_res: Dict[str, Any] = {
            "resourceType": "Condition",
            "id": cond_id,
            "clinicalStatus": {
                "coding": [
                    {
                        "system": "http://terminology.hl7.org/CodeSystem/condition-clinical",
                        "code": "active",
                    }
                ]
            },
            "code": {
                "coding": [
                    {
                        "system": "http://hl7.org/fhir/sid/icd-10",
                        "code": result.cie10_codigo,
                        "display": result.cie10_descripcion or result.cie10_codigo,
                    }
                ],
                "text": f"CIE-10 {result.cie10_codigo}: {result.cie10_descripcion or ''}".strip(),
            },
            "subject": {"reference": f"Patient/{result.paciente_id}"},
        }
        entries.append(
            {"fullUrl": f"urn:est01:Condition:{cond_id}", "resource": cond_res}
        )

    # 5. ResearchSubject (estado de elegibilidad + decisión médica tomada)
    subj_id = f"subj-{nid_slug}"
    subj_res: Dict[str, Any] = {
        "resourceType": "ResearchSubject",
        "id": subj_id,
        "status": _fhir_research_subject_status(result.resultado, dec["estado"]),
        "study": {"reference": "ResearchStudy/EST-01"},
        "individual": {"reference": f"Patient/{result.paciente_id}"},
        "extension": [
            {
                "url": "urn:est01:resultado-asistente",
                "valueCoding": {
                    "system": "urn:est01:resultado-asistente",
                    "code": result.resultado,
                    "display": result.resultado_display,
                },
            },
            {
                "url": "urn:est01:decision-medica",
                "extension": [
                    {"url": "decision_tomada", "valueBoolean": dec["decision_tomada"]},
                    {"url": "estado", "valueCode": dec["estado"]},
                    {"url": "medico_id", "valueString": dec["medico_id"]},
                    {"url": "timestamp_utc", "valueDateTime": dec["timestamp_utc"]},
                    {"url": "declaracion", "valueString": dec["declaracion"]},
                ],
            },
        ],
    }
    entries.append(
        {"fullUrl": f"urn:est01:ResearchSubject:{subj_id}", "resource": subj_res}
    )

    # 6. 7 × Observation (un recurso por criterio con código LOINC y cita literal verificada CA2)
    for key in CRITERION_ORDER:
        ev = result.criterios[key]
        loinc = CRITERION_LOINC_MAP[key]
        obs_id = f"obs-{nid_slug}-{key.replace('_', '-')}"
        notes: List[Dict[str, str]] = []
        if ev.cita:
            notes.append({"text": f"Cita literal verificada (CA2): «{ev.cita}»"})
        if ev.justificacion:
            notes.append({"text": f"Justificación: {ev.justificacion}"})

        obs_res: Dict[str, Any] = {
            "resourceType": "Observation",
            "id": obs_id,
            "status": "final",
            "category": [
                {
                    "coding": [
                        {
                            "system": "urn:est01:tipo-criterio",
                            "code": ev.tipo,
                            "display": (
                                "Criterio de inclusión"
                                if ev.tipo == "inclusion"
                                else "Criterio de exclusión"
                            ),
                        }
                    ]
                }
            ],
            "code": {
                "coding": [
                    {
                        "system": "http://loinc.org",
                        "code": loinc["code"],
                        "display": loinc["display"],
                    },
                    {
                        "system": "urn:est01:criterio",
                        "code": key,
                        "display": CRITERION_LABELS[key],
                    },
                ],
                "text": CRITERION_LABELS[key],
            },
            "subject": {"reference": f"Patient/{result.paciente_id}"},
            "effectiveDateTime": REFERENCE_DATE.isoformat(),
            "valueCodeableConcept": {
                "coding": [
                    {
                        "system": "urn:est01:estado-criterio",
                        "code": ev.estado,
                        "display": ev.etiqueta_humana,
                    }
                ],
                "text": ev.etiqueta_humana,
            },
            "note": notes,
        }
        if ev.valor_extraido:
            obs_res["component"] = [
                {
                    "code": {"text": "valor_extraido"},
                    "valueString": ev.valor_extraido,
                }
            ]
        entries.append(
            {"fullUrl": f"urn:est01:Observation:{obs_id}", "resource": obs_res}
        )

        # 6b. ServiceRequest automático para criterios sin_info (HU3: solicitar dato faltante solo al médico)
        if ev.estado == "sin_info":
            req_id = f"req-{nid_slug}-{key.replace('_', '-')}"
            service_req: Dict[str, Any] = {
                "resourceType": "ServiceRequest",
                "id": req_id,
                "status": "draft",
                "intent": "proposal",
                "priority": "routine",
                "code": {
                    "coding": [
                        {
                            "system": "http://loinc.org",
                            "code": loinc["code"],
                            "display": loinc["display"],
                        }
                    ],
                    "text": loinc["order_text"],
                },
                "subject": {"reference": f"Patient/{result.paciente_id}"},
                "requester": {"display": "Equipo Científico EST-01"},
                "performer": [{"reference": f"Practitioner/{dec['medico_id']}"}],
                "note": [
                    {
                        "text": (
                            f"Solicitud HU3 para {result.paciente_id} dirigida exclusivamente a "
                            f"{dec['medico_id']}. No contacta al paciente (R7)."
                        )
                    }
                ],
            }
            entries.append(
                {"fullUrl": f"urn:est01:ServiceRequest:{req_id}", "resource": service_req}
            )

    # 7. Communication (aviso breve <= 60 palabras R7/CA6)
    comm_id = f"alert-{nid_slug}"
    comm_res: Dict[str, Any] = {
        "resourceType": "Communication",
        "id": comm_id,
        "status": "completed" if dec["decision_tomada"] else "in-progress",
        "subject": {"reference": f"Patient/{result.paciente_id}"},
        "recipient": [{"reference": f"Practitioner/{dec['medico_id']}"}],
        "payload": [{"contentString": result.aviso_medico.texto}],
    }
    entries.append(
        {"fullUrl": f"urn:est01:Communication:{comm_id}", "resource": comm_res}
    )

    # 8. Provenance (constancia explícita HL7 de la decisión médica tomada y decisión técnica)
    prov_id = f"prov-decision-{nid_slug}"
    prov_res: Dict[str, Any] = {
        "resourceType": "Provenance",
        "id": prov_id,
        "target": [
            {"reference": f"ResearchSubject/{subj_id}"},
            {"reference": f"Communication/{comm_id}"},
        ],
        "recorded": dec["timestamp_utc"],
        "activity": {
            "coding": [
                {
                    "system": "urn:est01:decision-medica-r7",
                    "code": dec["estado"],
                    "display": dec["etiqueta"],
                }
            ],
            "text": dec["declaracion"],
        },
        "reason": [
            {"text": dec["declaracion"]},
            {
                "text": (
                    "Decisión técnica de interoperabilidad: exportación emitida en estándar "
                    "HL7 FHIR R4 alineado con MINSAL Norma Técnica N°231 y CIE-10, "
                    "con firewall PII pre-inferencia (CA3: 0 datos personales)."
                )
            },
        ],
        "agent": [
            {
                "type": {
                    "coding": [
                        {
                            "system": "http://terminology.hl7.org/CodeSystem/provenance-participant-type",
                            "code": "attester" if dec["decision_tomada"] else "verifier",
                            "display": (
                                "Médico tratante (decisión tomada)"
                                if dec["decision_tomada"]
                                else "Médico tratante (revisión pendiente)"
                            ),
                        }
                    ]
                },
                "who": {"reference": f"Practitioner/{dec['medico_id']}"},
            },
            {
                "type": {
                    "coding": [
                        {
                            "system": "http://terminology.hl7.org/CodeSystem/provenance-participant-type",
                            "code": "assembler",
                            "display": "Asistente de tamizaje EST-01 (solo sugerencia auditable)",
                        }
                    ]
                },
                "who": {"display": f"Device/est01-{motor_slug} (USD {result.costo_usd:.4f}/nota)"},
            },
        ],
    }
    entries.append(
        {"fullUrl": f"urn:est01:Provenance:{prov_id}", "resource": prov_res}
    )

    bundle: Dict[str, Any] = {
        "resourceType": "Bundle",
        "id": f"est01-hl7-fhir-{nid_slug}",
        "meta": {
            "lastUpdated": dec["timestamp_utc"],
            "profile": ["http://hl7.org/fhir/StructureDefinition/Bundle"],
            "security": [
                {
                    "system": "http://terminology.hl7.org/CodeSystem/v3-Confidentiality",
                    "code": "R",
                    "display": "Restricted — 0 PII (CA3 verificada)",
                }
            ],
            "tag": [
                {
                    "system": "urn:est01:interoperabilidad",
                    "code": "HL7-FHIR-R4",
                    "display": "Decisión técnica: exportación estándar HL7 FHIR R4",
                }
            ],
        },
        "type": "collection",
        "timestamp": dec["timestamp_utc"],
        "total": len(entries),
        "entry": entries,
    }

    _verify_export_privacy(json.dumps(bundle, ensure_ascii=False), redaction)
    return bundle


def export_to_hl7_v2(
    result: ScreeningResult,
    redaction: Optional[RedactionResult] = None,
    decision: Optional[DoctorDecisionRecord] = None,
) -> str:
    """Exporta un ScreeningResult y su decisión médica a un mensaje HL7 v2.5.1 (ORU^R01)."""
    dec = build_decision_statement(result, decision)
    ts_hl7 = _iso_to_hl7_ts(dec["timestamp_utc"])
    ref_day = REFERENCE_DATE.strftime("%Y%m%d")

    segments: List[str] = [
        (
            f"MSH|^~\\&|EST01_ASISTENTE|CENTRO_CLINICO_FICTICIO|HIS_RECEPTOR|ESTUDIO_EST01|"
            f"{ts_hl7}||ORU^R01^ORU_R01|MSG-{_escape_hl7_v2(result.nota_id)}|P|2.5.1|||AL|NE||UNICODE UTF-8"
        ),
        (
            f"PID|1||{_escape_hl7_v2(result.paciente_id)}^^^MINSAL_N231_TIPO_{_escape_hl7_v2(result.tipo_identificador_codigo)}^HC"
            f"||ANONIMIZADO^SIN_PII_CA3|||{_hl7_v2_sex(result.sexo_biologico_codigo)}"
        ),
        f"PV1|1|O|||||{_escape_hl7_v2(dec['medico_id'])}^Medico^Tratante",
    ]

    if result.cie10_codigo:
        segments.append(
            f"DG1|1|I10|{_escape_hl7_v2(result.cie10_codigo)}^{_escape_hl7_v2(result.cie10_descripcion or '')}^I10||{ref_day}|W"
        )

    segments.append(
        f"OBR|1||{_escape_hl7_v2(result.nota_id)}^EST01|EST-01^Tamizaje Elegibilidad Estudio Clinico DM2^LOCAL|||{ref_day}|||||||{ref_day}||{_escape_hl7_v2(dec['medico_id'])}"
    )

    segments.append(
        f"OBX|1|CWE|RESULTADO^Resultado Tamizaje EST-01^EST01||"
        f"{_escape_hl7_v2(result.resultado)}^{_escape_hl7_v2(result.resultado_display)}^EST01||||||F"
    )

    seq = 2
    missing_orders: List[Tuple[CriterionKey, Dict[str, str]]] = []
    for key in CRITERION_ORDER:
        ev = result.criterios[key]
        loinc = CRITERION_LOINC_MAP[key]
        segments.append(
            f"OBX|{seq}|CWE|{key.upper()}^{_escape_hl7_v2(CRITERION_LABELS[key])}^EST01^"
            f"{loinc['code']}^{_escape_hl7_v2(loinc['display'])}^LN||"
            f"{_escape_hl7_v2(ev.estado)}^{_escape_hl7_v2(ev.etiqueta_humana)}^EST01||||||F"
        )
        if ev.cita:
            segments.append(f"NTE|1|L|Cita literal verificada (CA2): {_escape_hl7_v2(ev.cita)}")
        else:
            segments.append(f"NTE|1|L|Sin cita literal ({ev.estado}): {_escape_hl7_v2(ev.justificacion)}")
        if ev.estado == "sin_info":
            missing_orders.append((key, loinc))
        seq += 1

    for mkey, mloinc in missing_orders:
        segments.append(
            f"OBX|{seq}|CWE|SOLICITUD_HU3_{mkey.upper()}^Orden Dato Faltante (HU3)^EST01||"
            f"{mloinc['code']}^{_escape_hl7_v2(mloinc['order_text'])} "
            f"(solo via {_escape_hl7_v2(dec['medico_id'])}, sin contactar paciente)^LN||||||I"
        )
        seq += 1

    segments.append(
        f"OBX|{seq}|TX|AVISO_MEDICO^Aviso al Medico Tratante (R7 <=60 palabras)^EST01||"
        f"{_escape_hl7_v2(result.aviso_medico.texto)}||||||F"
    )
    seq += 1
    segments.append(
        f"OBX|{seq}|TX|DECISION_MEDICA^Decision Tomada por Medico Tratante (R7)^EST01||"
        f"{_escape_hl7_v2(dec['declaracion'])}||||||F"
    )
    segments.append(
        "NTE|1|L|Decision tecnica: exportacion interoperable en estandar HL7 v2.5.1 (ORU^R01) "
        "alineada a MINSAL Norma N231 y CIE-10, con 0 PII (CA3), citas literales (CA2) "
        "y trazabilidad explicita de la decision tomada por el medico tratante."
    )

    hl7_text = "\r\n".join(segments) + "\r\n"
    _verify_export_privacy(hl7_text, redaction)
    return hl7_text


def export_cohort_fhir_bundle(
    items: List[Tuple[ScreeningResult, Optional[RedactionResult], Optional[DoctorDecisionRecord]]],
) -> Dict[str, Any]:
    """Empaqueta múltiples evaluaciones como un Bundle FHIR R4 maestro (type='collection')."""
    entries: List[Dict[str, Any]] = []
    for res, red, dec in items:
        sub_bundle = export_to_fhir_r4(res, redaction=red, decision=dec)
        entries.append(
            {
                "fullUrl": f"urn:est01:Bundle:{sub_bundle['id']}",
                "resource": sub_bundle,
            }
        )
    master: Dict[str, Any] = {
        "resourceType": "Bundle",
        "id": "est01-hl7-fhir-cohorte",
        "meta": {
            "lastUpdated": f"{REFERENCE_DATE.isoformat()}T12:00:00+00:00",
            "tag": [
                {
                    "system": "urn:est01:interoperabilidad",
                    "code": "HL7-FHIR-R4",
                    "display": "Decisión técnica: exportación cohorte en estándar HL7 FHIR R4 (0 PII)",
                }
            ],
        },
        "type": "collection",
        "total": len(entries),
        "entry": entries,
    }
    return master


def export_cohort_hl7_v2(
    items: List[Tuple[ScreeningResult, Optional[RedactionResult], Optional[DoctorDecisionRecord]]],
) -> str:
    """Concatena múltiples mensajes HL7 v2.5.1 ORU^R01 listos para ingesta batch HIS."""
    msgs = [export_to_hl7_v2(res, redaction=red, decision=dec) for res, red, dec in items]
    return "\r\n".join(m.strip("\r\n") for m in msgs) + ("\r\n" if msgs else "")
