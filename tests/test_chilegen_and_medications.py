"""Pruebas del extractor complementario de medicamentos activos y cohorte OOD ChileGen Clínico."""

from __future__ import annotations

import json

from fastapi.testclient import TestClient

from est01.api import app
from est01.evaluation import load_chilegen_ood_cases, load_clinical_notes
from est01.hl7_export import export_to_fhir_r4, export_to_hl7_v2
from est01.pipeline import screen_note
from est01.privacy import assert_no_pii_leak, redact_pii
from est01.schemas import ClinicalNoteInput


def test_active_medications_extraction_and_negation_filtering():
    """Detecta medicamentos activos como extra informativo con cita literal CA2 y excluye negaciones/familia."""
    notes = {n.nota_id: n for n in load_clinical_notes()}

    # NOTA-001: metformina, linagliptina, losartán; "Sin insulina." NO debe aparecer como medicamento activo
    r01 = screen_note(notes["NOTA-001"], engine="local")
    names01 = [m.nombre for m in r01.medicamentos_detectados]
    assert names01 == ["Metformina", "Linagliptina", "Losartán"]
    assert all(not m.es_insulina for m in r01.medicamentos_detectados)
    for m in r01.medicamentos_detectados:
        assert notes["NOTA-001"].texto[m.start_char:m.end_char] == m.cita
        assert m.dosis_esquema

    # NOTA-016: incluye Insulina Glargina 20 UI cada noche
    r16 = screen_note(notes["NOTA-016"], engine="local")
    by_name16 = {m.nombre: m for m in r16.medicamentos_detectados}
    assert "Insulina Glargina" in by_name16
    assert by_name16["Insulina Glargina"].es_insulina is True
    assert "20 UI" in by_name16["Insulina Glargina"].dosis_esquema
    assert notes["NOTA-016"].texto[by_name16["Insulina Glargina"].start_char:by_name16["Insulina Glargina"].end_char] == by_name16["Insulina Glargina"].cita

    # NOTA-040: sin medicamentos mencionados -> lista vacía sin afectar criterios
    r40 = screen_note(notes["NOTA-040"], engine="local")
    assert r40.medicamentos_detectados == []

    # Negación, antecedente familiar e insulina transitoria suspendida al alta -> NO incluidos
    t_neg = (
        "Control ambulatorio. Paciente hombre de 58 años. "
        "Antecedentes familiares: madre usa insulina glargina 20 UI. "
        "Recibió insulina cristalina por 24 horas durante hospitalización, suspendida al alta. "
        "DM2 diagnosticada en marzo de 2020. HbA1c 8,2 %. VFG 80 mL/min. "
        "Medicamentos: metformina 850 mg cada 12 horas, losartán 50 mg diarios. No usa insulina. "
        "No participa en otros estudios clínicos."
    )
    r_neg = screen_note(ClinicalNoteInput(nota_id="MED-NEG", paciente_id="PAC-951", sexo_biologico_codigo="1", texto=t_neg))
    med_names = [m.nombre for m in r_neg.medicamentos_detectados]
    assert med_names == ["Metformina", "Losartán"]
    assert not any(m.es_insulina for m in r_neg.medicamentos_detectados)
    assert r_neg.aviso_medico.conteo_palabras <= 60


def test_medications_extra_literal_and_zero_pii_across_all_60_official_notes():
    """En las 60 notas oficiales toda cita de medicamento es literal (CA2), libre de PII (CA3) y respeta CA6."""
    for note in load_clinical_notes():
        red = redact_pii(note.texto)
        res = screen_note(note, engine="local")
        assert res.aviso_medico.conteo_palabras <= 60
        for m in res.medicamentos_detectados:
            assert note.texto[m.start_char:m.end_char] == m.cita
            assert not red.overlaps_pii(m.start_char, m.end_char)
            assert_no_pii_leak(m.cita, red)


def test_chilegen_ood_30_stress_suite_zero_pii_and_hl7_exports():
    """Valida los 30 casos OOD de ChileGen Clínico (IPA/IPE, Isapre, preeclampsia O14.1, 0 años y DM2)."""
    cases = load_chilegen_ood_cases()
    assert len(cases) == 30

    checked_obstetric = 0
    checked_infant_zero = 0
    checked_ipa_ipe = 0

    for row in cases:
        note = ClinicalNoteInput(
            nota_id=row["nota_id"],
            paciente_id=row["paciente_id"],
            tipo_identificador=row["tipo_identificador"],
            sexo_biologico_codigo=row["sexo_biologico_codigo"],
            medico_id=row["medico_id"],
            texto=row["texto"],
        )
        red = redact_pii(note.texto)
        res = screen_note(note, engine="local")
        fhir = export_to_fhir_r4(res, redaction=red)
        v2 = export_to_hl7_v2(res, redaction=red)

        assert res.resultado == row["resultado_esperado"], (
            f"{row['nota_id']} ({row['arquetipo_id']}): esperado {row['resultado_esperado']}, obtuvo {res.resultado}"
        )
        assert res.aviso_medico.conteo_palabras <= 60
        assert len(res.medicamentos_detectados) >= 2

        if row["arquetipo_id"] == "obstetrico-urgencia":
            checked_obstetric += 1
            assert res.criterios["embarazo"].estado == "cumple"
            assert res.resultado == "no_candidato"
        if "Edad 0 años" in row["texto"]:
            checked_infant_zero += 1
            assert res.criterios["edad"].estado == "no_cumple"
            assert res.resultado == "no_candidato"
        if "IPA-" in row["texto"] or "IPE-" in row["texto"]:
            checked_ipa_ipe += 1

        # Verificar citas literales CA2 tanto en criterios como en medicamentos extra
        for c in res.criterios.values():
            if c.cita:
                assert c.cita in note.texto
        for m in res.medicamentos_detectados:
            assert note.texto[m.start_char:m.end_char] == m.cita

        # Barrera CA3 contra el ground-truth PII completo de ChileGen (RUN, IPA/IPE, PDF runLimpio, nombres, fono)
        full_output_blob = (
            res.texto_sanitizado
            + "\n"
            + res.aviso_medico.texto
            + "\n"
            + json.dumps(fhir, ensure_ascii=False)
            + "\n"
            + v2
        )
        for secret in row["pii_ground_truth"]:
            assert secret not in full_output_blob, (
                f"Fuga PII detectada en {row['nota_id']}: {secret!r}"
            )

    assert checked_obstetric >= 2
    assert checked_infant_zero >= 1
    assert checked_ipa_ipe >= 2


def test_api_chilegen_endpoint_and_hl7_export_for_chilegen_case():
    """GET /api/chilegen-estres entrega 30 casos sin PII y permite exportar HL7 FHIR R4 y v2.5.1."""
    client = TestClient(app)

    r_cg = client.get("/api/chilegen-estres")
    assert r_cg.status_code == 200
    body = r_cg.json()
    assert body["total"] == 30
    assert len(body["notas"]) == 30
    assert "pii_ground_truth" not in r_cg.text
    assert "IPA-104.512.339-2" not in r_cg.text
    assert "IPE-108.321.445-K" not in r_cg.text
    assert len(body["notas"][0]["medicamentos_detectados"]) >= 2

    # Exportar un caso ChileGen a HL7 FHIR R4 y HL7 v2.5.1
    r_fhir = client.get("/api/exportar/hl7/CGEN-001?formato=fhir")
    assert r_fhir.status_code == 200
    assert "application/fhir+json" in r_fhir.headers["content-type"]

    r_v2 = client.get("/api/exportar/hl7/CGEN-023?formato=v2")
    assert r_v2.status_code == 200
    assert "MSH|^~\\&|" in r_v2.text
    assert "DECISION_MEDICA" in r_v2.text
