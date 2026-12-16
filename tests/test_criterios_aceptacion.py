"""Suite oficial de criterios de aceptación CA1–CA7 contra ejemplos_aceptacion.json y etiquetas.csv."""

from __future__ import annotations

import json
from pathlib import Path

from est01.evaluation import RAW_DATA_DIR, load_clinical_notes, load_labels, run_full_evaluation
from est01.pipeline import screen_note
from est01.privacy import assert_no_pii_leak, redact_pii
from est01.schemas import CRITERION_ORDER

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def test_ca1_zero_candidates_classified_as_no_candidato():
    """CA1: Ninguno de los 10 candidatos etiquetados puede quedar como no_candidato."""
    report = run_full_evaluation(engine="local", save_outputs=False)
    asst = report["comparacion_modelos"]["asistente"]
    assert asst["candidatos_perdidos_ca1"] == 0
    assert asst["retencion_candidatos_ca1"] == 1.0
    assert asst["exactitud_paciente"] == 1.0
    assert asst["exactitud_criterios_global"] == 1.0


def test_ca2_every_quote_is_literal_substring_across_all_60_notes():
    """CA2: Toda cita emitida debe aparecer literalmente en su nota original."""
    notes = load_clinical_notes()
    assert len(notes) == 60
    quote_count = 0
    for note in notes:
        res = screen_note(note, engine="local")
        for key in CRITERION_ORDER:
            ev = res.criterios[key]
            if ev.estado == "sin_info":
                assert ev.cita == "", f"{note.nota_id}.{key}: sin_info no debe inventar cita"
            if ev.cita:
                quote_count += 1
                assert ev.cita in note.texto, f"Cita no literal en {note.nota_id}.{key}: {ev.cita}"
                assert ev.start_char is not None and ev.end_char is not None
                assert note.texto[ev.start_char:ev.end_char] == ev.cita
    assert quote_count > 350


def test_ca3_zero_pii_in_output_or_sanitized_text_for_all_10_pii_notes():
    """CA3: Ningún dato personal de las 10 notas con PII aparece en la salida ni pre-LLM."""
    notes = load_clinical_notes()
    pii_notes = []
    known_secrets = [
        "Fernanda Vergara Pizarro", "+56 9 5550 5687",
        "Constanza Rojas Fuentes", "+56 9 5550 4118",
        "Nicolás Tapia Campos", "+56 9 5550 3040",
        "Camila Contreras Vergara", "camila.contreras8@correo-ficticio.cl",
        "Antonia Vergara Campos", "antonia.vergara12@correo-ficticio.cl",
        "Javiera Tapia Campos", "javiera.tapia22@correo-ficticio.cl",
        "Nicolás Núñez Araya", "+56 9 5550 3208",
        "Joaquín Contreras Araya", "joaquin.contreras30@correo-ficticio.cl",
        "Javiera Pizarro Fuentes", "javiera.pizarro34@correo-ficticio.cl",
        "Antonia Núñez Núñez", "antonia.nunez9@correo-ficticio.cl",
    ]
    for note in notes:
        red = redact_pii(note.texto)
        if red.summary.tiene_pii:
            pii_notes.append(note.nota_id)
        res = screen_note(note, engine="local")
        serialized = res.model_dump_json()
        assert_no_pii_leak(red.sanitized_text, red)
        assert_no_pii_leak(serialized, red)
        for sec in known_secrets:
            assert sec not in red.sanitized_text
            assert sec not in serialized
    assert len(pii_notes) == 10


def test_ca4_and_ca5_against_ejemplos_aceptacion_json():
    """CA4 (NOTA-025 sin HbA1c -> revisar) y CA5 (NOTA-028 con insulina -> no_candidato)."""
    ej = json.loads((RAW_DATA_DIR / "ejemplos_aceptacion.json").read_text(encoding="utf-8"))
    notes = {n.nota_id: n for n in load_clinical_notes()}

    # CA4
    n25 = notes[ej["CA4"]["nota_id"]]
    r25 = screen_note(n25, engine="local")
    assert r25.criterios["hba1c"].estado == ej["CA4"]["esperado"]["hba1c"]
    assert r25.criterios["hba1c"].cita == ""
    assert r25.resultado == ej["CA4"]["esperado"]["resultado"]

    # CA5
    n28 = notes[ej["CA5"]["nota_id"]]
    r28 = screen_note(n28, engine="local")
    assert r28.criterios["insulina"].estado == ej["CA5"]["esperado"]["insulina"]
    assert "insulina" in r28.criterios["insulina"].cita.lower()
    assert r28.criterios["insulina"].cita in n28.texto
    assert r28.resultado == ej["CA5"]["esperado"]["resultado"]


def test_ca6_all_alerts_under_60_words_with_pac_code_only():
    """CA6 y R7: Todos los avisos tienen <= 60 palabras, usan PAC-###, 0 PII e indican qué se cumple y qué falta."""
    for note in load_clinical_notes():
        res = screen_note(note, engine="local")
        aviso = res.aviso_medico
        assert aviso.conteo_palabras <= 60
        assert len(aviso.texto.split()) <= 60
        assert note.paciente_id in aviso.texto
        assert "Cumple:" in aviso.texto
        assert ("Faltan:" in aviso.texto) or ("Falta verificar:" in aviso.texto)


def test_ca7_readme_contains_metrics_baseline_and_3_errors():
    """CA7: README incluye métrica del asistente, regla simple y 3 errores explicados."""
    readme = (PROJECT_ROOT / "README.md").read_text(encoding="utf-8")
    assert "U_clin" in readme
    assert "Regla Simple" in readme
    assert "Error 1" in readme and "Error 2" in readme and "Error 3" in readme
