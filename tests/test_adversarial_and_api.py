"""Pruebas de suite adversaria (negaciones, abreviaturas, CIE-10, Norma N°231) y API FastAPI."""

from __future__ import annotations

from fastapi.testclient import TestClient

from est01.alerts import DoctorAuditStore
from est01.api import app
from est01.evaluation import load_adversarial_notes
from est01.n231 import decode_sexo_biologico, decode_tipo_identificador
from est01.pipeline import screen_note
from est01.schemas import ClinicalNoteInput


def test_n231_official_decoders():
    assert decode_sexo_biologico("1") == "Hombre"
    assert decode_sexo_biologico("2") == "Mujer"
    assert decode_tipo_identificador("7") == "Número de Historia Clínica"


def test_adversarial_suite_negations_abbreviations_and_cie10():
    rows = load_adversarial_notes()
    assert len(rows) == 12
    for row in rows:
        note = ClinicalNoteInput(
            nota_id=row["nota_id"],
            paciente_id=row["paciente_id"],
            sexo_biologico_codigo=row["sexo_biologico_codigo"],
            texto=row["texto"],
        )
        res = screen_note(note, engine="local")
        assert res.resultado == row["resultado_esperado"], (
            f"{row['nota_id']} ({row['categoria']}): esperado {row['resultado_esperado']}, "
            f"obtenido {res.resultado}"
        )
        # Verificar CA2 y CA6 en todas las adversarias
        assert res.aviso_medico.conteo_palabras <= 60
        for ev in res.criterios.values():
            if ev.cita:
                assert ev.cita in note.texto

        if row["nota_id"] == "ADV-001":
            assert res.cie10_codigo == "E11"
            assert res.criterios["insulina"].estado == "no_cumple"
        if row["nota_id"] == "ADV-007":
            assert res.cie10_codigo == "E10"
            assert res.criterios["diagnostico"].estado == "no_cumple"


def test_api_endpoints_and_doctor_decision_flow(tmp_path, monkeypatch):
    monkeypatch.setattr("est01.api._audit_store", DoctorAuditStore(tmp_path / "audit_test.jsonl"))
    client = TestClient(app)

    r_root = client.get("/")
    assert r_root.status_code == 200
    assert "EST-01" in r_root.text

    r_health = client.get("/api/health")
    assert r_health.status_code == 200
    assert r_health.json()["costo_por_nota_usd"] == 0.0
    assert r_health.json()["motor_por_defecto"] == "neuro_simbolico_local_v2"

    r_notas = client.get("/api/notas")
    assert r_notas.status_code == 200
    assert r_notas.json()["total"] == 60

    r_eval = client.get("/api/evaluacion")
    assert r_eval.status_code == 200
    assert r_eval.json()["garantias_verificadas"]["ca1_candidatos_perdidos"] == 0

    r_missing = client.get("/api/datos-faltantes")
    assert r_missing.status_code == 200
    missing_body = r_missing.json()
    assert missing_body["total_notas_con_faltantes"] >= 12
    nota25 = next((x for x in missing_body["notas"] if x["nota_id"] == "NOTA-025"), None)
    assert nota25 is not None
    assert any(c["criterio"] == "hba1c" for c in nota25["criterios_sin_verificar"])
    # 0 PII en la bandeja del equipo científico
    assert "Fernanda Vergara" not in r_missing.text
    assert "@correo-ficticio.cl" not in r_missing.text

    r_custom = client.post(
        "/api/evaluar-nota",
        json={
            "paciente_id": "PAC-777",
            "sexo_biologico_codigo": "1",
            "texto": (
                "Paciente Pedro Gómez Soto, RUT 14.222.333-0, hombre de 58 años. "
                "DM2 hace 3 años. HbA1c 8.5%. VFG 82 mL/min. No usa insulina. "
                "No participa en otros estudios clínicos."
            ),
            "motor": "local",
        },
    )
    assert r_custom.status_code == 200
    body = r_custom.json()
    assert body["resultado"] == "candidato"
    assert body["cie10_codigo"] == "E11"
    assert "Pedro" not in body["texto_sanitizado"]
    assert "14.222.333-0" not in body["texto_sanitizado"]

    r_dec = client.post(
        "/api/alertas/NOTA-003/decision",
        json={"estado": "acepto_evaluar", "medico_id": "MED-04", "comentario": "Revisar en box"},
    )
    assert r_dec.status_code == 200
    assert r_dec.json()["estado"] == "acepto_evaluar"

    r_hist = client.get("/api/alertas/historial")
    assert r_hist.status_code == 200
    assert r_hist.json()["total"] == 1
    assert r_hist.json()["registros"][0]["nota_id"] == "NOTA-003"


def test_ui_accessibility_landmarks_and_openapi_docs():
    """Verifica landmarks WCAG 2.1 AA, las 4 vistas clicables y la documentación OpenAPI/Swagger."""
    client = TestClient(app)

    r_html = client.get("/")
    assert r_html.status_code == 200
    html = r_html.text
    for marker in (
        'class="skip-link"',
        'role="tablist"',
        'id="tab-console"',
        'id="tab-science"',
        'id="tab-sandbox"',
        'id="tab-api"',
        'href="/docs"',
        'href="/openapi.json"',
        'id="main-content"',
    ):
        assert marker in html, f"Falta marcador accesible/UI en index.html: {marker}"

    r_docs = client.get("/docs")
    assert r_docs.status_code == 200

    r_css = client.get("/static/styles.css")
    assert r_css.status_code == 200
    assert "[hidden]" in r_css.text and "display: none !important" in r_css.text

    r_openapi = client.get("/openapi.json")
    assert r_openapi.status_code == 200
    spec = r_openapi.json()
    tag_names = {t["name"] for t in spec.get("tags", [])}
    assert "Tamizaje Clínico" in tag_names
    assert "Equipo Científico y Evaluación" in tag_names
    assert "/api/evaluar-nota" in spec["paths"]
    assert "/api/datos-faltantes" in spec["paths"]
