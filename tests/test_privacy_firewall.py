"""Pruebas dedicadas del firewall de privacidad pre-inferencia (R6, CA3)."""

from __future__ import annotations

import pytest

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
