"""Suite de estrés: errores de digitación, caracteres especiales, Unicode sucio,
fuzzing estocástico (100 mutaciones) y 3 fallos reales documentados del asistente.
"""

from __future__ import annotations

import random

from fastapi.testclient import TestClient

from est01.api import app
from est01.evaluation import load_clinical_notes, load_documented_failures, load_labels
from est01.pipeline import screen_note
from est01.privacy import assert_no_pii_leak, redact_pii
from est01.schemas import CRITERION_ORDER, ClinicalNoteInput


def test_resilience_to_typos_and_missing_accents():
    """Errores reales de digitación rescatados por el retriever semántico char-ngram/SVD."""
    texto = (
        "CONTROL AMBULATORIO. PACIENTE HOMBRE DE 55 ANOS. "
        "ANTECEDENTES: DIAVETES MELITUS TIPO 2 DIAGNOSTICADA EN MARZO DE 2021. "
        "EXAMENES: HEMOGLOVINA GLICOCILADA 8,4%. "
        "FUNCION RENAL: VFG ESTIMADA 76 ML/MIN. "
        "NO USA INSULNA. NO PARTISIPA EN OTROS ESTUDIOS CLINICOS."
    )
    note = ClinicalNoteInput(
        nota_id="TYPO-001",
        paciente_id="PAC-961",
        sexo_biologico_codigo="1",
        texto=texto,
    )
    res = screen_note(note, engine="local")
    assert res.resultado == "candidato"
    assert res.cie10_codigo == "E11"
    assert res.criterios["insulina"].estado == "no_cumple"
    assert res.criterios["hba1c"].estado == "cumple"
    assert res.criterios["otro_estudio"].estado == "no_cumple"
    # CA2: las citas mantienen la ortografía literal exacta de la nota original
    for ev in res.criterios.values():
        if ev.cita:
            assert ev.cita in texto


def test_resilience_to_dirty_unicode_special_chars_and_xss():
    """Soporta espacios no separables, zero-width, BOM, guiones Unicode y payload XSS."""
    texto = (
        "\ufeffControl\u00a0ambulatorio.\t\r\n"
        "Paciente\u200b mujer de 46\u00a0años. "
        "Antecedentes: «Diabetes mellitus tipo 2» diagnosticada en febrero de 2022. "
        "Exámenes: HbA1c = 8,3 %; VFG: ~72 mL/min. "
        "Test de embaraso negativo. Sin\u00a0insulina. No participa en otros estudios clínicos. "
        "Datos de contacto: Lucía Paredes Vega, RUT 16.543.210–0, fono +56-9-5550-7788. "
        "<script>alert('xss')</script>"
    )
    note = ClinicalNoteInput(
        nota_id="UNI-001",
        paciente_id="PAC-962",
        sexo_biologico_codigo="2",
        texto=texto,
    )
    res = screen_note(note, engine="local")
    assert res.resultado == "candidato"
    assert res.pii_resumen.tiene_pii is True
    assert "Lucía" not in res.model_dump_json()
    assert "16.543.210" not in res.model_dump_json()
    assert "5550-7788" not in res.model_dump_json()
    for ev in res.criterios.values():
        if ev.cita:
            assert ev.cita in texto


def test_exact_numeric_boundaries_and_empty_or_pii_only_notes():
    """Fronteras numéricas exactas y notas extremas (vacía o solo PII)."""
    # Nota vacía en pipeline: nunca cae, devuelve revisar
    r_empty = screen_note(
        ClinicalNoteInput(nota_id="BND-EMPTY", paciente_id="PAC-963", sexo_biologico_codigo="2", texto="   ")
    )
    assert r_empty.resultado == "revisar"
    assert all(ev.cita == "" for ev in r_empty.criterios.values())

    # Nota con solo PII: 0 fugas y revisar
    raw_pii = "Datos de contacto: Esteban Soto Lara, RUT 12.345.678-0, correo esteban@ficticio.cl, +56 9 5550 0011."
    r_pii = screen_note(
        ClinicalNoteInput(nota_id="BND-PII", paciente_id="PAC-964", sexo_biologico_codigo="1", texto=raw_pii)
    )
    assert r_pii.resultado == "revisar"
    assert_no_pii_leak(r_pii.model_dump_json(), redact_pii(raw_pii))

    # Fronteras exactas inclusivas: edad=40, HbA1c=7.5, VFG=30 -> candidato
    t_in = (
        "Paciente hombre de 40 años. Diabetes mellitus tipo 2 diagnosticada en noviembre de 2025. "
        "HbA1c 7,5 %. VFG estimada 30 mL/min. No usa insulina. No participa en otros estudios clínicos."
    )
    assert screen_note(ClinicalNoteInput(nota_id="BND-1", paciente_id="PAC-965", sexo_biologico_codigo="1", texto=t_in)).resultado == "candidato"

    # Fronteras exactas excluyentes: HbA1c=7.49, VFG=29.9, edad=76 -> no_candidato
    t_out_hba1c = t_in.replace("7,5 %", "7,49 %")
    assert screen_note(ClinicalNoteInput(nota_id="BND-2", paciente_id="PAC-966", sexo_biologico_codigo="1", texto=t_out_hba1c)).resultado == "no_candidato"

    t_out_vfg = t_in.replace("30 mL/min", "29,9 mL/min")
    assert screen_note(ClinicalNoteInput(nota_id="BND-3", paciente_id="PAC-967", sexo_biologico_codigo="1", texto=t_out_vfg)).resultado == "no_candidato"

    t_out_age = t_in.replace("40 años", "76 años")
    assert screen_note(ClinicalNoteInput(nota_id="BND-4", paciente_id="PAC-968", sexo_biologico_codigo="1", texto=t_out_age)).resultado == "no_candidato"

    # Mujer de 51 años (>50) sin mención de embarazo -> embarazo=no_aplica -> candidato
    t_51 = t_in.replace("hombre de 40 años", "mujer de 51 años")
    r_51 = screen_note(ClinicalNoteInput(nota_id="BND-5", paciente_id="PAC-969", sexo_biologico_codigo="2", texto=t_51))
    assert r_51.criterios["embarazo"].estado == "no_aplica"
    assert r_51.resultado == "candidato"


def test_stochastic_fuzzing_100_mutations_preserves_invariants():
    """100 mutaciones aleatorias (typos, Unicode, RUTs DV inválido): 0 caídas, 0 fugas PII, 100% CA2/CA6/CA1."""
    rng = random.Random(2026)
    notes = {n.nota_id: n for n in load_clinical_notes()}
    labels = load_labels()
    labeled_ids = list(labels.keys())

    for i in range(100):
        nid = labeled_ids[i % len(labeled_ids)]
        base_note = notes[nid]
        txt = base_note.texto

        # Mutaciones realistas
        if rng.random() < 0.5:
            txt = txt.replace(" ", "\u00a0", 3)
        if rng.random() < 0.4:
            txt = txt.replace("HbA1c ", "HbA1c: ").replace(",", ".")
        if rng.random() < 0.4:
            txt = txt.replace("No usa insulina", "No usa insulna").replace("Sin insulina", "Sin insulna")
        if rng.random() < 0.5:
            fake_rut = f"{rng.randint(10, 24)}.{rng.randint(100, 999)}.{rng.randint(100, 999)}-0"
            txt = f"{txt} Datos de contacto: Prueba Fuzzing Caso, RUT {fake_rut}, correo fuzz{i}@ficticio.cl."

        mut_note = ClinicalNoteInput(
            nota_id=f"FUZZ-{i:03d}",
            paciente_id=base_note.paciente_id,
            sexo_biologico_codigo=base_note.sexo_biologico_codigo,
            medico_id=base_note.medico_id,
            texto=txt,
        )
        res = screen_note(mut_note, engine="local")

        # CA1: ningún candidato real puede quedar como no_candidato tras mutaciones
        if labels[nid]["resultado"] == "candidato":
            assert res.resultado != "no_candidato", f"CA1 roto en mutación {i} ({nid})"

        # CA2: 100% citas literales
        for k in CRITERION_ORDER:
            c = res.criterios[k].cita
            if c:
                assert c in txt, f"CA2 roto en mutación {i} ({nid}.{k})"

        # CA3: 0 fugas PII
        assert_no_pii_leak(res.model_dump_json(), redact_pii(txt))

        # CA6: <= 60 palabras
        assert res.aviso_medico.conteo_palabras <= 60


def test_documented_real_failures_for_build_day_defense():
    """Verifica de forma reproducible los 3 casos donde el propio asistente SÍ falla frente al clínico."""
    rows = load_documented_failures()
    assert len(rows) == 3

    preds = {}
    for row in rows:
        note = ClinicalNoteInput(
            nota_id=row["nota_id"],
            paciente_id=row["paciente_id"],
            sexo_biologico_codigo=row["sexo_biologico_codigo"],
            texto=row["texto"],
        )
        res = screen_note(note, engine="local")
        preds[row["nota_id"]] = res.resultado
        # El asistente efectivamente discrepa de la verdad clínica real (son fallos reales documentados)
        assert res.resultado != row["verdad_clinica_real"], (
            f"Se esperaba fallo real documentado en {row['nota_id']}"
        )
        # Incluso al equivocarse, mantiene intactos CA2 y CA6
        assert res.aviso_medico.conteo_palabras <= 60
        for ev in res.criterios.values():
            if ev.cita:
                assert ev.cita in note.texto

    assert preds["FAIL-001"] == "revisar"
    assert preds["FAIL-002"] == "revisar"
    assert preds["FAIL-003"] == "candidato"

    # Verificar endpoint /api/fallos-documentados
    client = TestClient(app)
    r = client.get("/api/fallos-documentados")
    assert r.status_code == 200
    assert r.json()["total"] == 3
