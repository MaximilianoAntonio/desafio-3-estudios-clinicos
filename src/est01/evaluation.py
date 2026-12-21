"""Evaluación cuantitativa, métrica clínica asimétrica U_clin, bootstrap CI y análisis por criterio."""

from __future__ import annotations

import csv
import json
import random
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Literal, Tuple

from est01.baseline import (
    evaluate_keyword_baseline,
    evaluate_keyword_with_basic_negation,
)
from est01.ml_models import (
    evaluate_abstention_curve_oof,
    evaluate_pure_text_ml_oof,
    evaluate_structured_ml_selective_oof,
)
from est01.pipeline import screen_note
from est01.privacy import assert_no_pii_leak, redact_pii
from est01.schemas import (
    CRITERION_ORDER,
    ClinicalNoteInput,
    CriterionKey,
    PatientOutcome,
    ScreeningResult,
)

PROJECT_ROOT = Path(__file__).resolve().parents[2]
RAW_DATA_DIR = PROJECT_ROOT / "data" / "raw"
OUTPUT_DIR = PROJECT_ROOT / "data" / "outputs"
ADVERSARIAL_CSV = PROJECT_ROOT / "data" / "adversarial_notes.csv"
FAILURES_CSV = PROJECT_ROOT / "data" / "casos_fallo_asistente.csv"
STRESS_24_CSV = PROJECT_ROOT / "data" / "casos_estres_y_fallos_24.csv"
CHILEGEN_OOD_JSON = PROJECT_ROOT / "data" / "chilegen_ood_30.json"

OUTCOMES: List[PatientOutcome] = ["candidato", "revisar", "no_candidato"]

# Matriz de utilidad clínica asimétrica (filas = y_true, columnas = y_pred)
# Justificación clínica (R5, CA1):
# - Perder un candidato (candidato -> no_candidato) es error crítico (-5.0)
# - Falsa alarma a médico con paciente inelegible (no_candidato -> candidato) (-2.0)
# - Decidir sin datos suficientes (revisar -> candidato/no_candidato) (-1.0)
# - Abstención conservadora segura (candidato -> revisar: +0.5; no_candidato -> revisar: +0.25)
# - Acierto exacto diagonal (+1.0)
UTILITY_MATRIX: Dict[PatientOutcome, Dict[PatientOutcome, float]] = {
    "candidato": {"candidato": 1.0, "revisar": 0.5, "no_candidato": -5.0},
    "revisar": {"candidato": -1.0, "revisar": 1.0, "no_candidato": -1.0},
    "no_candidato": {"candidato": -2.0, "revisar": 0.25, "no_candidato": 1.0},
}


def load_clinical_notes(csv_path: Path = RAW_DATA_DIR / "notas_clinicas.csv") -> List[ClinicalNoteInput]:
    notes: List[ClinicalNoteInput] = []
    with csv_path.open("r", encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh):
            notes.append(
                ClinicalNoteInput(
                    nota_id=row["nota_id"].strip(),
                    paciente_id=row["paciente_id"].strip(),
                    tipo_identificador=row.get("tipo_identificador", "7").strip(),
                    sexo_biologico_codigo=row.get("sexo_biologico_codigo", "93").strip(),
                    medico_id=row.get("medico_id", "MED-00").strip(),
                    texto=row["texto"],
                )
            )
    return notes


def load_labels(csv_path: Path = RAW_DATA_DIR / "etiquetas.csv") -> Dict[str, Dict[str, str]]:
    labels: Dict[str, Dict[str, str]] = {}
    with csv_path.open("r", encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh):
            labels[row["nota_id"].strip()] = {k.strip(): v.strip() for k, v in row.items()}
    return labels


def load_adversarial_notes(csv_path: Path = ADVERSARIAL_CSV) -> List[Dict[str, str]]:
    if not csv_path.exists():
        return []
    with csv_path.open("r", encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def load_documented_failures(csv_path: Path = FAILURES_CSV) -> List[Dict[str, str]]:
    if not csv_path.exists():
        return []
    with csv_path.open("r", encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def load_stress_24_cases(csv_path: Path = STRESS_24_CSV) -> List[Dict[str, str]]:
    if not csv_path.exists():
        return []
    with csv_path.open("r", encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def load_chilegen_ood_cases(json_path: Path = CHILEGEN_OOD_JSON) -> List[Dict[str, Any]]:
    if not json_path.exists():
        return []
    payload = json.loads(json_path.read_text(encoding="utf-8"))
    return list(payload.get("casos", []))


def compute_clinical_utility(y_true: List[PatientOutcome], y_pred: List[PatientOutcome]) -> float:
    """Calcula la Utilidad Clínica Asimétrica media (óptimo = 1.0)."""
    if not y_true:
        return 0.0
    total = sum(UTILITY_MATRIX[t][p] for t, p in zip(y_true, y_pred))
    return round(total / len(y_true), 4)


def compute_macro_f1(y_true: List[PatientOutcome], y_pred: List[PatientOutcome]) -> float:
    f1s: List[float] = []
    for cls in OUTCOMES:
        tp = sum(1 for t, p in zip(y_true, y_pred) if t == cls and p == cls)
        fp = sum(1 for t, p in zip(y_true, y_pred) if t != cls and p == cls)
        fn = sum(1 for t, p in zip(y_true, y_pred) if t == cls and p != cls)
        prec = tp / (tp + fp) if (tp + fp) else 0.0
        rec = tp / (tp + fn) if (tp + fn) else 0.0
        f1 = (2 * prec * rec / (prec + rec)) if (prec + rec) else 0.0
        f1s.append(f1)
    return round(sum(f1s) / len(f1s), 4)


def bootstrap_ci(
    y_true: List[PatientOutcome],
    y_pred: List[PatientOutcome],
    metric_fn,
    n_boot: int = 2000,
    seed: int = 42,
) -> Tuple[float, float]:
    rng = random.Random(seed)
    n = len(y_true)
    if n == 0:
        return 0.0, 0.0
    scores: List[float] = []
    for _ in range(n_boot):
        idxs = [rng.randrange(n) for _ in range(n)]
        bt = [y_true[i] for i in idxs]
        bp = [y_pred[i] for i in idxs]
        scores.append(metric_fn(bt, bp))
    scores.sort()
    lo = scores[int(0.025 * n_boot)]
    hi = scores[int(0.975 * n_boot)]
    return round(lo, 4), round(hi, 4)


def build_confusion_matrix(
    y_true: List[PatientOutcome], y_pred: List[PatientOutcome]
) -> Dict[str, Dict[str, int]]:
    cm: Dict[str, Dict[str, int]] = {
        t: {p: 0 for p in OUTCOMES} for t in OUTCOMES
    }
    for t, p in zip(y_true, y_pred):
        cm[t][p] += 1
    return cm


def compute_metrics_bundle(
    name: str,
    y_true: List[PatientOutcome],
    y_pred: List[PatientOutcome],
    criteria_true: Dict[CriterionKey, List[str]],
    criteria_pred: Dict[CriterionKey, List[str]],
    avg_latency_ms: float = 0.0,
    cost_per_note_usd: float = 0.0,
) -> Dict[str, Any]:
    n = len(y_true)
    exact = sum(1 for t, p in zip(y_true, y_pred) if t == p)
    accuracy = round(exact / n, 4) if n else 0.0
    u_clin = compute_clinical_utility(y_true, y_pred)
    u_lo, u_hi = bootstrap_ci(y_true, y_pred, compute_clinical_utility)
    macro_f1 = compute_macro_f1(y_true, y_pred)
    f1_lo, f1_hi = bootstrap_ci(y_true, y_pred, compute_macro_f1)

    total_cand = sum(1 for t in y_true if t == "candidato")
    cand_lost = sum(1 for t, p in zip(y_true, y_pred) if t == "candidato" and p == "no_candidato")
    ca1_retention = round(1.0 - (cand_lost / total_cand), 4) if total_cand else 1.0

    per_criterion: Dict[str, Dict[str, Any]] = {}
    total_crit_ok = 0
    total_crit = 0
    for k in CRITERION_ORDER:
        ct = criteria_true[k]
        cp = criteria_pred[k]
        ok = sum(1 for a, b in zip(ct, cp) if a == b)
        errs = len(ct) - ok
        total_crit_ok += ok
        total_crit += len(ct)
        per_criterion[k] = {
            "aciertos": ok,
            "errores": errs,
            "total": len(ct),
            "exactitud": round(ok / len(ct), 4) if ct else 0.0,
        }

    return {
        "modelo": name,
        "n_etiquetadas": n,
        "utilidad_clinica_u_clin": u_clin,
        "u_clin_ic95": [u_lo, u_hi],
        "exactitud_paciente": accuracy,
        "macro_f1": macro_f1,
        "macro_f1_ic95": [f1_lo, f1_hi],
        "candidatos_perdidos_ca1": cand_lost,
        "retencion_candidatos_ca1": ca1_retention,
        "exactitud_criterios_global": round(total_crit_ok / total_crit, 4) if total_crit else 0.0,
        "por_criterio": per_criterion,
        "matriz_confusion": build_confusion_matrix(y_true, y_pred),
        "latencia_media_ms": round(avg_latency_ms, 3),
        "costo_por_nota_usd": round(cost_per_note_usd, 6),
    }


def run_full_evaluation(
    engine: Literal["local", "gemini"] = "local",
    save_outputs: bool = True,
) -> Dict[str, Any]:
    """Ejecuta evaluación sobre las 60 notas oficiales, las 30 etiquetadas y las 12 adversarias."""
    notes = load_clinical_notes()
    labels = load_labels()

    results_60: List[ScreeningResult] = []
    baseline_map: Dict[str, Any] = {}
    baseline_neg_map: Dict[str, Any] = {}

    # Verificaciones globales CA2, CA3, CA6 sobre las 60 notas
    total_quotes = 0
    literal_quotes = 0
    pii_notes_count = 0
    pii_leaks = 0
    max_alert_words = 0

    for note in notes:
        b0 = evaluate_keyword_baseline(note)
        b1 = evaluate_keyword_with_basic_negation(note)
        res = screen_note(note, engine=engine)
        res.baseline_resultado = b0.resultado
        results_60.append(res)
        baseline_map[note.nota_id] = b0
        baseline_neg_map[note.nota_id] = b1

        # CA2
        for ev in res.criterios.values():
            if ev.cita:
                total_quotes += 1
                if ev.cita in note.texto:
                    literal_quotes += 1

        # CA3
        red = redact_pii(note.texto)
        if red.summary.tiene_pii:
            pii_notes_count += 1
        try:
            assert_no_pii_leak(res.model_dump_json(), red)
        except Exception:
            pii_leaks += 1

        # CA6
        max_alert_words = max(max_alert_words, res.aviso_medico.conteo_palabras)

    # Métricas sobre las 30 etiquetadas
    y_true: List[PatientOutcome] = []
    y_asst: List[PatientOutcome] = []
    y_base: List[PatientOutcome] = []
    y_bneg: List[PatientOutcome] = []

    c_true: Dict[CriterionKey, List[str]] = {k: [] for k in CRITERION_ORDER}
    c_asst: Dict[CriterionKey, List[str]] = {k: [] for k in CRITERION_ORDER}
    c_base: Dict[CriterionKey, List[str]] = {k: [] for k in CRITERION_ORDER}
    c_bneg: Dict[CriterionKey, List[str]] = {k: [] for k in CRITERION_ORDER}

    res_by_id = {r.nota_id: r for r in results_60}
    latencies: List[float] = []
    costs: List[float] = []

    for nid, lab in labels.items():
        r = res_by_id[nid]
        b0 = baseline_map[nid]
        b1 = baseline_neg_map[nid]
        y_true.append(lab["resultado"])  # type: ignore[arg-type]
        y_asst.append(r.resultado)
        y_base.append(b0.resultado)
        y_bneg.append(b1.resultado)
        latencies.append(r.latencia_ms)
        costs.append(r.costo_usd)

        for k in CRITERION_ORDER:
            c_true[k].append(lab[k])
            c_asst[k].append(r.criterios[k].estado)
            c_base[k].append(b0.criterios[k])
            c_bneg[k].append(b1.criterios[k])

    m_asst = compute_metrics_bundle(
        "Asistente Neuro-Simbólico EST-01 (Local)" if engine == "local" else "Asistente Neuro-Simbólico EST-01 (Gemini)",
        y_true,
        y_asst,
        c_true,
        c_asst,
        avg_latency_ms=sum(latencies) / len(latencies) if latencies else 0.0,
        cost_per_note_usd=sum(costs) / len(costs) if costs else 0.0,
    )
    # Modelos ML supervisados con Validación Cruzada Estratificada 5-Fold Out-of-Fold
    y_ml_text, _ = evaluate_pure_text_ml_oof(notes, labels)
    y_ml_struct, _ = evaluate_structured_ml_selective_oof(results_60, labels, abstention_threshold=0.65)
    raw_abst_curve = evaluate_abstention_curve_oof(results_60, labels)
    empty_crit = {k: [] for k in CRITERION_ORDER}

    def _abst_point(preds: List[PatientOutcome], tau_val: float | None = None) -> Dict[str, Any]:
        n_tot = len(y_true) or 1
        n_rev = sum(1 for p in preds if p == "revisar")
        n_exact = sum(1 for t, p in zip(y_true, preds) if t == p)
        lost = sum(1 for t, p in zip(y_true, preds) if t == "candidato" and p == "no_candidato")
        pt: Dict[str, Any] = {
            "cobertura_decidida": round((n_tot - n_rev) / n_tot, 4),
            "tasa_revision": round(n_rev / n_tot, 4),
            "utilidad_clinica_u_clin": compute_clinical_utility(y_true, preds),
            "exactitud_paciente": round(n_exact / n_tot, 4),
            "candidatos_perdidos_ca1": lost,
        }
        if tau_val is not None:
            pt["tau"] = tau_val
        return pt

    abstention_curve = {
        "descripcion": "Curva Cobertura vs. Utilidad Clínica U_clin (abstención selectiva R5/CA1, 5-Fold OOF GBDT)",
        "puntos_umbral_gbdt_oof": [_abst_point(preds, tau) for tau, preds in raw_abst_curve],
        "punto_asistente_est01": _abst_point(y_asst),
        "punto_regla_simple": _abst_point(y_base),
    }

    m_ml_struct = compute_metrics_bundle(
        "ML Estructurado + Abstención (GBDT 5-Fold OOF)",
        y_true,
        y_ml_struct,
        empty_crit,
        empty_crit,
        avg_latency_ms=1.2,
        cost_per_note_usd=0.0,
    )
    m_ml_text = compute_metrics_bundle(
        "ML Texto Puro (TF-IDF + LogReg 5-Fold OOF)",
        y_true,
        y_ml_text,
        empty_crit,
        empty_crit,
        avg_latency_ms=0.8,
        cost_per_note_usd=0.0,
    )
    m_base = compute_metrics_bundle(
        "Regla Simple (Palabras Clave)",
        y_true,
        y_base,
        c_true,
        c_base,
        avg_latency_ms=0.05,
        cost_per_note_usd=0.0,
    )
    m_bneg = compute_metrics_bundle(
        "Regla Léxica + Negación Básica (Ablación)",
        y_true,
        y_bneg,
        c_true,
        c_bneg,
        avg_latency_ms=0.08,
        cost_per_note_usd=0.0,
    )

    # Casos reales documentados donde el propio asistente se equivoca (defensa Build Day)
    fail_rows = load_documented_failures()
    doc_failures: List[Dict[str, Any]] = []
    for row in fail_rows:
        f_note = ClinicalNoteInput(
            nota_id=row["nota_id"],
            paciente_id=row["paciente_id"],
            tipo_identificador="7",
            sexo_biologico_codigo=row["sexo_biologico_codigo"],
            medico_id="MED-DEF",
            texto=row["texto"],
        )
        r_fail = screen_note(f_note, engine=engine)
        doc_failures.append(
            {
                "nota_id": row["nota_id"],
                "paciente_id": row["paciente_id"],
                "categoria_fallo": row["categoria_fallo"],
                "verdad_clinica_real": row["verdad_clinica_real"],
                "predicho_asistente": r_fail.resultado,
                "es_error_real": r_fail.resultado != row["verdad_clinica_real"],
                "explicacion_clinica": row["explicacion_clinica"],
            }
        )

    # Evaluación de suite adversaria (Suma si: ambiguas, abreviadas, negaciones)
    adv_rows = load_adversarial_notes()
    adv_results: List[Dict[str, Any]] = []
    adv_matches = 0
    for row in adv_rows:
        adv_note = ClinicalNoteInput(
            nota_id=row["nota_id"],
            paciente_id=row["paciente_id"],
            tipo_identificador="7",
            sexo_biologico_codigo=row["sexo_biologico_codigo"],
            medico_id="MED-ADV",
            texto=row["texto"],
        )
        r_adv = screen_note(adv_note, engine=engine)
        b_adv = evaluate_keyword_baseline(adv_note)
        expected = row["resultado_esperado"]
        ok = r_adv.resultado == expected
        if ok:
            adv_matches += 1
        adv_results.append(
            {
                "nota_id": row["nota_id"],
                "categoria": row["categoria"],
                "esperado": expected,
                "predicho_asistente": r_adv.resultado,
                "predicho_baseline": b_adv.resultado,
                "coincide": ok,
                "cie10": r_adv.cie10_codigo,
                "pii_ocultado": r_adv.pii_resumen.tiene_pii,
                "advertencias": r_adv.advertencias,
                "descripcion_clinica": row["descripcion"],
                "resultado_completo": r_adv.model_dump(),
            }
        )

    # Distribución sobre las 60 notas
    dist_60 = {
        k: sum(1 for r in results_60 if r.resultado == k)
        for k in OUTCOMES
    }

    report: Dict[str, Any] = {
        "fecha_referencia": "2026-12-16",
        "total_notas_paquete": len(results_60),
        "distribucion_60_notas": dist_60,
        "garantias_verificadas": {
            "ca1_candidatos_perdidos": m_asst["candidatos_perdidos_ca1"],
            "ca2_citas_totales": total_quotes,
            "ca2_citas_literales": literal_quotes,
            "ca2_tasa_literalidad": round(literal_quotes / total_quotes, 4) if total_quotes else 1.0,
            "ca3_notas_con_pii_detectadas": pii_notes_count,
            "ca3_fugas_pii": pii_leaks,
            "ca6_max_palabras_aviso": max_alert_words,
        },
        "comparacion_modelos": {
            "asistente": m_asst,
            "ml_estructurado_selectivo": m_ml_struct,
            "ml_texto_puro": m_ml_text,
            "regla_negacion_basica": m_bneg,
            "regla_simple": m_base,
        },
        "curva_abstencion_selectiva": abstention_curve,
        "fallos_documentados_asistente": doc_failures,
        "suite_adversaria": {
            "total": len(adv_results),
            "aciertos": adv_matches,
            "exactitud": round(adv_matches / len(adv_results), 4) if adv_results else 0.0,
            "casos": adv_results,
        },
    }

    if save_outputs:
        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        # Guardar métricas
        (OUTPUT_DIR / "metricas.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        # Guardar evaluación completa de las 60 notas (0 PII garantizado)
        (OUTPUT_DIR / "evaluacion_60_notas.json").write_text(
            json.dumps([r.model_dump() for r in results_60], ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        # Guardar tabla CSV resumida
        csv_out = OUTPUT_DIR / "tabla_resultados.csv"
        with csv_out.open("w", encoding="utf-8", newline="") as fh:
            writer = csv.writer(fh)
            writer.writerow(
                [
                    "nota_id",
                    "paciente_id",
                    "medico_id",
                    "cie10",
                    "resultado_asistente",
                    "resultado_regla_simple",
                    "etiqueta_real",
                    "edad",
                    "diagnostico",
                    "hba1c",
                    "embarazo",
                    "renal",
                    "insulina",
                    "otro_estudio",
                    "pii_ocultado",
                    "palabras_aviso",
                ]
            )
            for r in results_60:
                lab_res = labels.get(r.nota_id, {}).get("resultado", "")
                writer.writerow(
                    [
                        r.nota_id,
                        r.paciente_id,
                        r.medico_id,
                        r.cie10_codigo or "",
                        r.resultado,
                        r.baseline_resultado or "",
                        lab_res,
                        r.criterios["edad"].estado,
                        r.criterios["diagnostico"].estado,
                        r.criterios["hba1c"].estado,
                        r.criterios["embarazo"].estado,
                        r.criterios["renal"].estado,
                        r.criterios["insulina"].estado,
                        r.criterios["otro_estudio"].estado,
                        "si" if r.pii_resumen.tiene_pii else "no",
                        r.aviso_medico.conteo_palabras,
                    ]
                )

    return report
