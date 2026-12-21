"""Pruebas dedicadas del firewall de privacidad pre-inferencia (R6, CA3)."""

from __future__ import annotations

import pytest

from est01.alerts import DoctorAuditStore
from est01.evaluation import load_clinical_notes
from est01.pipeline import screen_note
from est01.privacy import PrivacyLeakError, assert_no_pii_leak, redact_pii
from est01.schemas import ClinicalNoteInput


def test_redacts_rut_with_invalid_modulo11_check_digit():
    """LEEME.txt indica que los RUT ficticios tienen DV inválido; deben ocultarse igual."""
    texto = (
        "Paciente Rodrigo Morales Silva, RUT 15.234.567-0, correo rodrigo@ficticio.cl, "
        "teléfono +56 9 5550 8877. Hombre de 54 años. DM2 diagnosticada en marzo de 2021. "
        "HbA1c 8,2 %. VFG estimada 80 mL/min. Sin insulina. No participa en otros estudios clínicos. "
        "Se solicitan exámenes de rutina para el próximo control."
    )
    red = redact_pii(texto)
    assert "15.234.567-0" not in red.sanitized_text
    assert "Rodrigo" not in red.sanitized_text
    assert "Morales" not in red.sanitized_text
    assert "rodrigo@ficticio.cl" not in red.sanitized_text
    assert "+56 9 5550 8877" not in red.sanitized_text
    # No debe mutilar 'exámenes de rutina'
    assert "exámenes de rutina" in red.sanitized_text
    assert set(red.summary.tipos_ocultados) >= {"rut", "correo", "telefono", "nombre"}
    assert red.summary.por_tipo.get("rut", 0) >= 1
    assert red.summary.por_tipo.get("correo", 0) >= 1
    assert red.summary.por_tipo.get("telefono", 0) >= 1
    assert red.summary.por_tipo.get("nombre", 0) >= 1

    # Verifica también la salida completa del pipeline (cita libre de PII + literal en raw)
    res = screen_note(
        ClinicalNoteInput(nota_id="PII-T1", paciente_id="PAC-801", sexo_biologico_codigo="1", texto=texto)
    )
    assert res.resultado == "candidato"
    assert res.criterios["edad"].cita in texto
    assert "Rodrigo" not in res.criterios["edad"].cita
    assert "15.234.567-0" not in res.model_dump_json()


def test_redacts_unformatted_rut_without_touching_codes():
    texto = (
        "RUN: 19876543-K. Control ambulatorio de PAC-301. Participa actualmente en el estudio ABC-82."
    )
    red = redact_pii(texto)
    assert "19876543-K" not in red.sanitized_text
    assert "PAC-301" in red.sanitized_text
    assert "ABC-82" in red.sanitized_text


def test_leak_guard_raises_on_residual_pii():
    red = redact_pii("Datos de contacto: Laura Muñoz Vera, correo laura@ejemplo.cl.")
    with pytest.raises(PrivacyLeakError):
        assert_no_pii_leak("Aviso para Laura Muñoz Vera", red)
    with pytest.raises(PrivacyLeakError):
        assert_no_pii_leak("Contacto: laura@ejemplo.cl", red)


def test_clinical_capitalized_diagnoses_are_not_redacted_as_pii():
    """Diagnósticos clínicos en mayúsculas no deben disparar falsos positivos [NOMBRE_OCULTO]."""
    texto = (
        "Control en Policlínico Endocrinología y Medicina Interna. Paciente hombre de 58 años. "
        "Antecedentes: Diabetes Mellitus tipo 2 diagnosticada en marzo de 2020, "
        "Síndrome Metabólico, Insuficiencia Cardíaca, Nefropatía Diabética incipiente, "
        "Hígado Graso y Dislipidemia Mixta. HbA1c 8,2 %. VFG estimada 74 mL/min. "
        "No usa insulina. No participa en otros estudios clínicos."
    )
    red = redact_pii(texto)
    assert red.summary.tiene_pii is False
    assert red.sanitized_text == texto
    res = screen_note(
        ClinicalNoteInput(nota_id="PII-CLIN", paciente_id="PAC-802", sexo_biologico_codigo="1", texto=texto)
    )
    assert res.resultado == "candidato"
    assert res.pii_resumen.tiene_pii is False


def test_all_10_official_pii_notes_populate_por_tipo_breakdown():
    """Cada una de las 10 notas oficiales con PII informa desglose por_tipo no vacío."""
    pii_count = 0
    for note in load_clinical_notes():
        red = redact_pii(note.texto)
        if red.summary.tiene_pii:
            pii_count += 1
            assert red.summary.por_tipo, f"{note.nota_id} sin desglose por_tipo"
            assert sum(red.summary.por_tipo.values()) == red.summary.total_entidades
            assert set(red.summary.por_tipo.keys()) == set(red.summary.tipos_ocultados)
    assert pii_count == 10


def test_audit_store_sanitizes_accidental_pii_in_doctor_comment(tmp_path):
    """Incluso si un médico escribe PII en el comentario de decisión (R7), se oculta antes de guardar."""
    store = DoctorAuditStore(tmp_path / "audit_pii.jsonl")
    rec = store.record(
        nota_id="NOTA-003",
        paciente_id="PAC-303",
        medico_id="MED-04",
        estado="visto",
        comentario="Contactar a Juan Pérez Rojas, RUT 12.345.678-0, fono +56 9 5550 1234",
    )
    assert "Juan Pérez" not in rec.comentario
    assert "12.345.678-0" not in rec.comentario
    assert "5550 1234" not in rec.comentario
    raw_file = (tmp_path / "audit_pii.jsonl").read_text(encoding="utf-8")
    assert "Juan Pérez" not in raw_file
    assert "12.345.678-0" not in raw_file
