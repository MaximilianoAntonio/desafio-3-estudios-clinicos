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


def test_chilean_clinical_phrasings_and_evolution_order():
    """Soporta 'DM2 de X años de evolución' antes de la edad, 'diagnosticada el 2020' y fechas DD/MM/YYYY."""
    t_evol = (
        "Control crónico. Diabetes mellitus tipo 2 de 6 años de evolución. "
        "Paciente hombre de 58 años. HbA1c 8,2 %. VFG estimada 78 mL/min. "
        "Sin insulina. No participa en otros estudios clínicos."
    )
    r_evol = screen_note(
        ClinicalNoteInput(nota_id="CL-001", paciente_id="PAC-931", sexo_biologico_codigo="1", texto=t_evol)
    )
    assert r_evol.criterios["edad"].estado == "cumple"
    assert r_evol.criterios["edad"].valor_extraido == "58 años"
    assert r_evol.criterios["diagnostico"].estado == "cumple"
    assert r_evol.resultado == "candidato"

    t_el_year = (
        "Paciente masculino. Edad: 60 años. DM2 diagnosticada el 2020. "
        "HbA1c 8,0 %. VFG 85 mL/min. No usa insulina. No participa en otros estudios."
    )
    r_el = screen_note(
        ClinicalNoteInput(nota_id="CL-002", paciente_id="PAC-932", sexo_biologico_codigo="1", texto=t_el_year)
    )
    assert r_el.resultado == "candidato"
    assert r_el.criterios["embarazo"].estado == "no_aplica"
    assert r_el.criterios["embarazo"].cita in t_el_year

    t_dmy = (
        "Control del 15/12/2026. Paciente mujer de 46 años. DM2 diagnosticada el 15/03/2021. "
        "HbA1c 8,4 %. VFG 74 mL/min. Test de embarazo negativo. Sin insulina. "
        "No participa en otros estudios clínicos."
    )
    r_dmy = screen_note(
        ClinicalNoteInput(nota_id="CL-003", paciente_id="PAC-933", sexo_biologico_codigo="2", texto=t_dmy)
    )
    assert r_dmy.resultado == "candidato"
    assert r_dmy.criterios["diagnostico"].estado == "cumple"
    assert "sin embarazo" in r_dmy.aviso_medico.texto
    assert r_dmy.aviso_medico.conteo_palabras <= 60


def test_doctor_alert_uses_sin_embarazo_for_negative_pregnancy_test():
    """En mujeres <= 50 años con test negativo, el aviso dice 'sin embarazo' (sin ambigüedad clínica)."""
    t = (
        "Paciente mujer de 43 años. Diabetes mellitus tipo 2 diagnosticada en enero de 2024. "
        "HbA1c 9,7 %. VFG estimada 67 mL/min. Sin insulina. Test de embarazo negativo. "
        "No participa en otros estudios clínicos."
    )
    res = screen_note(
        ClinicalNoteInput(nota_id="EMB-001", paciente_id="PAC-332", sexo_biologico_codigo="2", texto=t)
    )
    assert res.resultado == "candidato"
    assert "sin embarazo" in res.aviso_medico.texto
    assert res.aviso_medico.conteo_palabras <= 60


def test_gemini_adapter_fallback_and_mocked_privacy_guard(monkeypatch):
    """Verifica fallback limpio sin API key y mock del cliente Gemini (0 PII en prompt, costo y citas)."""
    import json
    import sys
    import types

    texto = (
        "Paciente Carlos Fuentes Rojas, RUT 18.456.789-0, hombre de 54 años. "
        "Diabetes mellitus tipo 2 diagnosticada en febrero de 2021. "
        "HbA1c 8,2 %. VFG estimada 76 mL/min. No usa insulina. "
        "No participa en otros estudios clínicos."
    )
    note = ClinicalNoteInput(
        nota_id="GEM-001", paciente_id="PAC-940", sexo_biologico_codigo="1", texto=texto
    )

    # 1. Sin GEMINI_API_KEY -> fallback automático al motor local v2
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    r_fb = screen_note(note, engine="gemini")
    assert r_fb.resultado == "candidato"
    assert r_fb.motor_usado == "neuro_simbolico_local_v2 (fallback_sin_api_key)"
    assert r_fb.costo_usd == 0.0

    # 2. Con cliente google.genai simulado -> 0 PII en el prompt y limpieza de placeholders en citas
    captured_prompts = []

    class _FakeUsage:
        input_tokens = 450
        output_tokens = 220

    class _FakeInteraction:
        usage = _FakeUsage()
        output_text = json.dumps(
            {
                "diabetes_type": "DM2",
                "edad": {
                    "estado": "cumple",
                    "cita": "Paciente [NOMBRE_OCULTO], [RUT_OCULTO], hombre de 54 años.",
                    "valor_extraido": "54 años",
                    "justificacion": "Edad en rango.",
                },
                "diagnostico": {
                    "estado": "cumple",
                    "cita": "Diabetes mellitus tipo 2 diagnosticada en febrero de 2021.",
                    "valor_extraido": "DM2 desde febrero 2021",
                    "justificacion": ">= 1 año.",
                },
                "hba1c": {
                    "estado": "cumple",
                    "cita": "HbA1c 8,2 %.",
                    "valor_extraido": "8,2 %",
                    "justificacion": "En rango.",
                },
                "embarazo": {
                    "estado": "no_aplica",
                    "cita": "hombre de 54 años.",
                    "valor_extraido": "No aplica",
                    "justificacion": "Sexo masculino.",
                },
                "renal": {
                    "estado": "no_cumple",
                    "cita": "VFG estimada 76 mL/min.",
                    "valor_extraido": "VFG 76 mL/min",
                    "justificacion": ">= 30.",
                },
                "insulina": {
                    "estado": "no_cumple",
                    "cita": "No usa insulina.",
                    "valor_extraido": "No usa insulina",
                    "justificacion": "Descartado.",
                },
                "otro_estudio": {
                    "estado": "no_cumple",
                    "cita": "No participa en otros estudios clínicos.",
                    "valor_extraido": "Sin otros estudios",
                    "justificacion": "Descartado.",
                },
            },
            ensure_ascii=False,
        )

    class _FakeInteractions:
        def create(self, **kwargs):
            captured_prompts.append(kwargs["input"])
            return _FakeInteraction()

    class _FakeClient:
        def __init__(self, api_key=None):
            self.interactions = _FakeInteractions()

    fake_genai = types.SimpleNamespace(Client=_FakeClient)
    fake_google = types.ModuleType("google")
    fake_google.genai = fake_genai
    monkeypatch.setitem(sys.modules, "google", fake_google)
    monkeypatch.setitem(sys.modules, "google.genai", fake_genai)
    monkeypatch.setenv("GEMINI_API_KEY", "test-key-mock")

    r_mock = screen_note(note, engine="gemini")
    assert r_mock.resultado == "candidato"
    assert r_mock.motor_usado == "gemini:gemini-4-hydrogen"
    assert r_mock.costo_usd > 0.0
    assert captured_prompts and "Carlos" not in captured_prompts[0]
    assert "18.456.789-0" not in captured_prompts[0]
    assert r_mock.criterios["edad"].cita == "hombre de 54 años."
    assert r_mock.criterios["edad"].cita in texto


def test_abstention_curve_in_evaluation_and_unslop_css_invariants():
    """Verifica curva de abstención selectiva R5 en /api/evaluacion e invariantes unslop en styles.css."""
    client = TestClient(app)

    r_eval = client.get("/api/evaluacion")
    assert r_eval.status_code == 200
    curve = r_eval.json()["curva_abstencion_selectiva"]
    assert len(curve["puntos_umbral_gbdt_oof"]) == 7
    assert curve["punto_asistente_est01"]["utilidad_clinica_u_clin"] == 1.0
    assert curve["punto_asistente_est01"]["candidatos_perdidos_ca1"] == 0
    assert curve["punto_asistente_est01"]["tasa_revision"] == 0.2
    assert curve["punto_regla_simple"]["candidatos_perdidos_ca1"] == 10

    css = client.get("/static/styles.css").text
    assert "IBM Plex Sans" in css
    assert "#0f766e" in css
    assert "#5b21b6" not in css.lower()
    assert "#6d28d9" not in css.lower()
    assert "#f5f3ff" not in css.lower()
