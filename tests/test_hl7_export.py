"""Pruebas de exportación interoperable en estándar HL7 (FHIR R4 y HL7 v2.5.1 ORU^R01).

Verifica:
1. Estructura FHIR R4 (Bundle, Patient solo PAC-### con Norma N°231, Condition CIE-10,
   7 Observation con citas literales CA2, Communication <=60 palabras CA6, Provenance).
2. Estructura HL7 v2.5.1 (MSH, PID, PV1, DG1, OBR, OBX, NTE) y escape de caracteres reservados.
3. Garantía CA3: 0 fugas PII en las 10 notas oficiales con datos personales y en casos de estrés.
4. Trazabilidad explícita de la decisión médica tomada (visto, acepto_evaluar, descarto).
"""

from __future__ import annotations

import json

from fastapi.testclient import TestClient

from est01.alerts import DoctorAuditStore
from est01.api import app
from est01.evaluation import load_clinical_notes, load_stress_24_cases
from est01.hl7_export import export_to_fhir_r4, export_to_hl7_v2
from est01.pipeline import screen_note
from est01.privacy import assert_no_pii_leak, redact_pii
from est01.schemas import ClinicalNoteInput


def test_fhir_r4_export_structure_codes_and_zero_pii():
    """Las 10 notas oficiales con PII se exportan a HL7 FHIR R4 con 0 fugas PII y citas literales CA2."""
    notes = load_clinical_notes()
    pii_notes_checked = 0

    for note in notes:
        red = redact_pii(note.texto)
        if not red.summary.tiene_pii:
            continue
        pii_notes_checked += 1

        res = screen_note(note, engine="local")
        bundle = export_to_fhir_r4(res, redaction=red)

        assert bundle["resourceType"] == "Bundle"
        assert bundle["type"] == "collection"
        serialized = json.dumps(bundle, ensure_ascii=False)
        assert_no_pii_leak(serialized, red)

        resources = [e["resource"] for e in bundle["entry"]]
        by_type = {}
        for r in resources:
            by_type.setdefault(r["resourceType"], []).append(r)

        assert len(by_type["Patient"]) == 1
        patient = by_type["Patient"][0]
        assert patient["id"] == note.paciente_id
        assert "name" not in patient
        assert "telecom" not in patient
        assert patient["identifier"][0]["type"]["coding"][0]["code"] == "7"

        assert len(by_type["Observation"]) == 7
        for obs in by_type["Observation"]:
            for note_item in obs.get("note", []):
                txt = note_item["text"]
                if "Cita literal verificada (CA2): «" in txt:
                    quote = txt.split("«", 1)[1].rsplit("»", 1)[0]
                    assert quote in note.texto

        assert len(by_type["Condition"]) == 1
        assert by_type["Condition"][0]["code"]["coding"][0]["code"] in {"E11", "E10"}

        assert len(by_type["Communication"]) == 1
        alert_txt = by_type["Communication"][0]["payload"][0]["contentString"]
        assert len(alert_txt.split()) <= 60
        assert note.paciente_id in alert_txt

        assert len(by_type["Provenance"]) == 1
        assert "HL7 FHIR R4" in json.dumps(by_type["Provenance"][0], ensure_ascii=False)

    assert pii_notes_checked == 10


def test_hl7_v2_export_segments_escaping_and_zero_pii():
    """Exportación HL7 v2.5.1 ORU^R01 en las 10 notas PII y en casos de estrés con caracteres especiales."""
    pii_checked = 0
    for note in load_clinical_notes():
        red = redact_pii(note.texto)
        if not red.summary.tiene_pii:
            continue
        pii_checked += 1
        res = screen_note(note, engine="local")
        hl7 = export_to_hl7_v2(res, redaction=red)

        assert hl7.startswith("MSH|^~\\&|")
        assert "|ORU^R01^ORU_R01|" in hl7
        assert "|2.5.1|" in hl7
        assert f"\r\nPID|1||{note.paciente_id}^" in hl7
        assert "ANONIMIZADO^SIN_PII_CA3" in hl7
        assert "OBX|1|CWE|RESULTADO^" in hl7
        assert "|DECISION_MEDICA^" in hl7
        assert_no_pii_leak(hl7, red)

    assert pii_checked == 10

    # Casos de estrés con XSS, SQLi, pipes/ampersands y PII
    stress_by_id = {r["case_id"]: r for r in load_stress_24_cases()}
    for cid in ("STRESS-14", "STRESS-15", "STRESS-17"):
        row = stress_by_id[cid]
        note = ClinicalNoteInput(
            nota_id=cid,
            paciente_id=row["paciente_id"],
            sexo_biologico_codigo=row["sexo_biologico_codigo"],
            texto=row["texto"],
        )
        red = redact_pii(note.texto)
        res = screen_note(note, engine="local")
        hl7 = export_to_hl7_v2(res, redaction=red)
        assert_no_pii_leak(hl7, red)
        assert "MSH|" in hl7
        assert "PID|" in hl7


def test_hl7_export_explicitly_records_doctor_decision_taken(tmp_path, monkeypatch):
    """Tras registrar una decisión médica (R7), tanto FHIR R4 como HL7 v2 indican explícitamente que se tomó."""
    monkeypatch.setattr("est01.api._audit_store", DoctorAuditStore(tmp_path / "audit_hl7.jsonl"))
    client = TestClient(app)

    # Registrar decisión médica con PII accidental en comentario para probar sanitización
    r_dec = client.post(
        "/api/alertas/NOTA-003/decision",
        json={
            "estado": "acepto_evaluar",
            "medico_id": "MED-04",
            "comentario": "Acepto conversar en box; ignorar dato Juan Pérez 12.345.678-0",
        },
    )
    assert r_dec.status_code == 200

    # 1. Exportar en HL7 FHIR R4
    r_fhir = client.get("/api/exportar/hl7/NOTA-003?formato=fhir")
    assert r_fhir.status_code == 200
    assert "application/fhir+json" in r_fhir.headers["content-type"]
    bundle = r_fhir.json()
    fhir_str = json.dumps(bundle, ensure_ascii=False)
    assert "Se tomó la decisión médica 'acepto_evaluar'" in fhir_str
    assert "MED-04" in fhir_str
    assert "Juan Pérez" not in fhir_str
    assert "12.345.678-0" not in fhir_str

    subjects = [e["resource"] for e in bundle["entry"] if e["resource"]["resourceType"] == "ResearchSubject"]
    assert len(subjects) == 1
    assert subjects[0]["status"] == "on-study-screening"

    # 2. Exportar en HL7 v2.5.1
    r_v2 = client.get("/api/exportar/hl7/NOTA-003?formato=v2&download=true")
    assert r_v2.status_code == 200
    assert "attachment;" in r_v2.headers.get("content-disposition", "")
    v2_txt = r_v2.text
    assert "DECISION_MEDICA" in v2_txt
    assert "Se tomó la decisión médica 'acepto_evaluar'" in v2_txt
    assert "MED-04" in v2_txt
    assert "Juan Pérez" not in v2_txt

    # 3. Exportar nota libre vía POST /api/exportar/hl7 con PII y decisión 'descarto'
    r_custom = client.post(
        "/api/exportar/hl7",
        json={
            "paciente_id": "PAC-977",
            "sexo_biologico_codigo": "1",
            "medico_id": "MED-09",
            "formato": "fhir",
            "estado_decision": "descarto",
            "comentario_decision": "Descartado en consulta de hoy",
            "texto": (
                "Paciente Pedro Gómez Soto, RUT 14.222.333-0, correo pedro@ficticio.cl, hombre de 58 años. "
                "DM2 hace 3 años. HbA1c 8,5 %. VFG 82 mL/min. No usa insulina. "
                "No participa en otros estudios clínicos."
            ),
        },
    )
    assert r_custom.status_code == 200
    custom_str = r_custom.text
    assert "Se tomó la decisión médica 'descarto'" in custom_str
    assert "MED-09" in custom_str
    assert "Pedro" not in custom_str
    assert "14.222.333-0" not in custom_str
    assert "pedro@ficticio.cl" not in custom_str
    custom_subjects = [
        e["resource"] for e in r_custom.json()["entry"] if e["resource"]["resourceType"] == "ResearchSubject"
    ]
    assert custom_subjects[0]["status"] == "ineligible"


def test_cohort_hl7_endpoint_exports_all_60_notes_cleanly():
    """GET /api/exportar/hl7 exporta las 60 notas oficiales en FHIR R4 y HL7 v2.5.1 sin fugas PII."""
    client = TestClient(app)

    r_fhir = client.get("/api/exportar/hl7?formato=fhir")
    assert r_fhir.status_code == 200
    body = r_fhir.json()
    assert body["resourceType"] == "Bundle"
    assert body["total"] == 60
    assert "Fernanda Vergara" not in r_fhir.text
    assert "@correo-ficticio.cl" not in r_fhir.text

    r_v2 = client.get("/api/exportar/hl7?formato=v2")
    assert r_v2.status_code == 200
    assert r_v2.text.count("MSH|^~\\&|") == 60
    assert "Fernanda Vergara" not in r_v2.text


def test_loinc_codes_and_servicerequest_for_missing_data_hu3():
    """Verifica códigos LOINC en Observation y ServiceRequest automático en sin_info (NOTA-025 vs NOTA-003)."""
    notes = {n.nota_id: n for n in load_clinical_notes()}

    # NOTA-025 (CA4: falta HbA1c) -> genera ServiceRequest con LOINC 4548-4 dirigido al médico sin contactar paciente
    n25 = notes["NOTA-025"]
    b25 = export_to_fhir_r4(screen_note(n25, engine="local"), redaction=redact_pii(n25.texto))
    obs25 = [e["resource"] for e in b25["entry"] if e["resource"]["resourceType"] == "Observation"]
    assert len(obs25) == 7
    for obs in obs25:
        systems = {c["system"] for c in obs["code"]["coding"]}
        assert "http://loinc.org" in systems

    reqs25 = [e["resource"] for e in b25["entry"] if e["resource"]["resourceType"] == "ServiceRequest"]
    assert len(reqs25) == 1
    assert reqs25[0]["code"]["coding"][0]["system"] == "http://loinc.org"
    assert reqs25[0]["code"]["coding"][0]["code"] == "4548-4"
    assert reqs25[0]["performer"][0]["reference"] == f"Practitioner/{n25.medico_id}"
    assert "No contacta al paciente" in reqs25[0]["note"][0]["text"]

    # HL7 v2 para NOTA-025 incluye LOINC 4548-4 y solicitud HU3
    v2_25 = export_to_hl7_v2(screen_note(n25, engine="local"), redaction=redact_pii(n25.texto))
    assert "4548-4^" in v2_25
    assert "SOLICITUD_HU3_HBA1C" in v2_25

    # NOTA-003 (candidato completo sin sin_info) -> 0 ServiceRequest
    n03 = notes["NOTA-003"]
    b03 = export_to_fhir_r4(screen_note(n03, engine="local"), redaction=redact_pii(n03.texto))
    reqs03 = [e["resource"] for e in b03["entry"] if e["resource"]["resourceType"] == "ServiceRequest"]
    assert len(reqs03) == 0

    # Endpoint /api/datos-faltantes expone loinc_codigo 4548-4 para NOTA-025
    client = TestClient(app)
    r_miss = client.get("/api/datos-faltantes")
    assert r_miss.status_code == 200
    n25_row = next(x for x in r_miss.json()["notas"] if x["nota_id"] == "NOTA-025")
    hb_item = next(c for c in n25_row["criterios_sin_verificar"] if c["criterio"] == "hba1c")
    assert hb_item["loinc_codigo"] == "4548-4"
    assert hb_item["fhir_recurso"] == "ServiceRequest"
