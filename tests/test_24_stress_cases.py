"""Batería de 24 casos diferentes de estrés, entradas mal ingresadas, valores atípicos,
textos fuera de dominio, caracteres especiales, bytes de control, ReDoS y fallos reales.
"""

from __future__ import annotations

import time

import pytest
from fastapi.testclient import TestClient

from est01.api import app
from est01.evaluation import load_stress_24_cases
from est01.pipeline import screen_note
from est01.privacy import assert_no_pii_leak, redact_pii
from est01.schemas import CRITERION_ORDER, ClinicalNoteInput

STRESS_ROWS = load_stress_24_cases()


def test_stress_dataset_has_at_least_24_unique_cases():
    assert len(STRESS_ROWS) == 24
    ids = {r["case_id"] for r in STRESS_ROWS}
    texts = {r["texto"] for r in STRESS_ROWS}
    assert len(ids) == 24
    assert len(texts) == 24


@pytest.mark.parametrize("row", STRESS_ROWS, ids=lambda r: f"{r['case_id']}_{r['familia']}")
def test_each_of_24_stress_and_failure_cases(row):
    note = ClinicalNoteInput(
        nota_id=row["case_id"],
        paciente_id=row["paciente_id"],
        sexo_biologico_codigo=row["sexo_biologico_codigo"],
        texto=row["texto"],
    )
    res = screen_note(note, engine="local")

    # 1. Comportamiento esperado documentado (guardrail resistente o fallo real reproducible)
    assert res.resultado == row["esperado_sistema"], (
        f"{row['case_id']} ({row['escenario']}): esperado={row['esperado_sistema']}, obtenido={res.resultado}"
    )

    if row["tipo_verificacion"] == "fallo_real_modelo":
        # Confirma honestamente que en los 6 casos de fallo real, el modelo discrepa de la verdad humana
        assert res.resultado != row["verdad_humana"]

    # 2. Invariantes duros NUNCA se rompen en ninguno de los 24 casos
    # CA2: 100 % citas literales
    for k in CRITERION_ORDER:
        ev = res.criterios[k]
        if ev.cita:
            assert ev.cita in note.texto, f"CA2 roto en {row['case_id']}.{k}"

    # CA3: 0 fugas PII incluso en JSON/SQL/XSS corruptos
    assert_no_pii_leak(res.model_dump_json(), redact_pii(note.texto))

    # CA6: aviso <= 60 palabras con PAC-###
    assert res.aviso_medico.conteo_palabras <= 60
    assert note.paciente_id in res.aviso_medico.texto


def test_binary_null_bytes_ansi_escapes_and_rtl_override():
    """Bytes nulos (\x00), escapes ANSI (\x1b[31m) y RTL (\u202e) no rompen el motor ni CA2/CA3."""
    texto = (
        "Paciente\x00 hombre de 52 años.\x1b[31m "
        "Diabetes mellitus tipo 2 diagnosticada en mayo de 2020.\x07 "
        "\u202eHbA1c 8,4 %. VFG ≥ 60 mL/min. Sin insulina. No participa en otros estudios clínicos."
    )
    res = screen_note(
        ClinicalNoteInput(nota_id="BIN-001", paciente_id="PAC-890", sexo_biologico_codigo="1", texto=texto)
    )
    assert res.resultado == "candidato"
    for ev in res.criterios.values():
        if ev.cita:
            assert ev.cita in texto


def test_massive_25kb_note_redos_protection_and_api_endpoint():
    """Nota de 25.000+ caracteres procesada en < 250 ms sin catastrophic backtracking (ReDoS)."""
    filler = "Control de rutina sin hallazgos relevantes en el examen físico general. " * 350
    texto = (
        f"{filler} Paciente hombre de 59 años. Diabetes mellitus tipo 2 diagnosticada en marzo de 2020. "
        "HbA1c 8,5 %. VFG estimada 78 mL/min. Sin insulina. No participa en otros estudios clínicos. "
        "Datos de contacto: Mario Castro Vega, RUT 15.111.222-0, correo mario@ficticio.cl."
    )
    assert len(texto) > 25_000

    t0 = time.perf_counter()
    res = screen_note(
        ClinicalNoteInput(nota_id="DOS-001", paciente_id="PAC-891", sexo_biologico_codigo="1", texto=texto)
    )
    elapsed_ms = (time.perf_counter() - t0) * 1000.0

    assert res.resultado == "candidato"
    assert elapsed_ms < 250.0, f"Latencia excesiva ante 25KB: {elapsed_ms:.1f} ms"
    assert "Mario" not in res.model_dump_json()
    assert "15.111.222-0" not in res.model_dump_json()
    assert res.aviso_medico.conteo_palabras <= 60

    # Verificar endpoint /api/casos-estres
    client = TestClient(app)
    r = client.get("/api/casos-estres")
    assert r.status_code == 200
    assert r.json()["total"] == 24


def test_remediation_sentinel_alerts_and_one_click_simulations_resolve_failures():
    """Verifica alertas violeta de anomalía/fallo y que las simulaciones de 1 clic resuelven cada caso."""
    by_id = {r["case_id"]: r for r in STRESS_ROWS}

    # Casos que deben disparar alerta violeta (tiene_alerta_fallo=True)
    alert_ids = [
        "STRESS-01", "STRESS-02", "STRESS-05", "STRESS-06", "STRESS-07",
        "STRESS-08", "STRESS-09", "STRESS-10", "STRESS-11", "STRESS-12",
        "STRESS-13", "STRESS-14", "STRESS-15", "STRESS-19", "STRESS-20",
        "STRESS-21", "STRESS-22", "STRESS-23", "STRESS-24",
    ]
    for cid in alert_ids:
        row = by_id[cid]
        res = screen_note(
            ClinicalNoteInput(
                nota_id=cid,
                paciente_id=row["paciente_id"],
                sexo_biologico_codigo=row["sexo_biologico_codigo"],
                texto=row["texto"],
            )
        )
        assert res.tiene_alerta_fallo is True, f"{cid} debería activar alerta violeta de fallo/anomalía"
        assert len(res.hallazgos_diagnosticos) >= 1
        f0 = res.hallazgos_diagnosticos[0]
        assert f0.solucion_propuesta.strip()
        assert f0.accion_boton.strip()

    # Verificar que la simulación en 1 clic resuelve los casos simulables hacia el veredicto esperado
    sim_targets = {
        "STRESS-05": "candidato",
        "STRESS-06": "candidato",
        "STRESS-07": "candidato",
        "STRESS-19": "no_candidato",
        "STRESS-20": "no_candidato",
        "STRESS-21": "no_candidato",
        "STRESS-22": "candidato",
        "STRESS-23": "candidato",
        "STRESS-24": "revisar",
    }
    for cid, expected_after_fix in sim_targets.items():
        row = by_id[cid]
        res = screen_note(
            ClinicalNoteInput(
                nota_id=cid,
                paciente_id=row["paciente_id"],
                sexo_biologico_codigo=row["sexo_biologico_codigo"],
                texto=row["texto"],
            )
        )
        sim_findings = [f for f in res.hallazgos_diagnosticos if f.texto_corregido_simulacion]
        assert sim_findings, f"{cid} debería ofrecer texto_corregido_simulacion"
        sim_res = screen_note(
            ClinicalNoteInput(
                nota_id=f"{cid}-SIM",
                paciente_id=row["paciente_id"],
                sexo_biologico_codigo=row["sexo_biologico_codigo"],
                texto=sim_findings[0].texto_corregido_simulacion,
            )
        )
        assert sim_res.resultado == expected_after_fix, (
            f"Simulación de {cid}: esperado={expected_after_fix}, obtenido={sim_res.resultado}"
        )

