"""CLI reproducible para evaluar EST-01, tamizar una nota o levantar la micro-consola."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from est01.alerts import DoctorAuditStore
from est01.evaluation import load_clinical_notes, load_stress_24_cases, run_full_evaluation
from est01.hl7_export import (
    export_cohort_fhir_bundle,
    export_cohort_hl7_v2,
    export_to_fhir_r4,
    export_to_hl7_v2,
)
from est01.pipeline import screen_note
from est01.privacy import redact_pii
from est01.schemas import ClinicalNoteInput


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser(
        prog="est01",
        description="Asistente clínico de elegibilidad EST-01 (evaluación, tamizaje y visor).",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_eval = sub.add_parser("evaluate", help="Ejecuta la evaluación completa sobre las 60 notas y guarda salidas.")
    p_eval.add_argument("--engine", choices=["local", "gemini"], default="local")

    p_screen = sub.add_parser("screen", help="Evalúa una nota clínica individual desde CLI.")
    p_screen.add_argument("--texto", required=True)
    p_screen.add_argument("--paciente-id", default="PAC-999")
    p_screen.add_argument("--sexo", default="2", help="Código Norma N°231 (1=Hombre, 2=Mujer)")
    p_screen.add_argument("--engine", choices=["local", "gemini"], default="local")

    p_serve = sub.add_parser("serve", help="Levanta API FastAPI + micro-consola de evidencia.")
    p_serve.add_argument("--host", default="127.0.0.1")
    p_serve.add_argument("--port", type=int, default=8000)

    sub.add_parser("stress", help="Ejecuta la batería de 24 casos de estrés, outliers, fuera de dominio y fallos reales.")

    p_hl7 = sub.add_parser(
        "export-hl7",
        help="Exporta notas y decisiones médicas tomadas en estándar HL7 (FHIR R4 o HL7 v2.5.1).",
    )
    p_hl7.add_argument("--nota-id", default=None, help="ID de nota puntual (ej. NOTA-003). Si se omite, exporta las notas con decisión registrada.")
    p_hl7.add_argument("--all", action="store_true", help="Exporta las 60 notas oficiales completas.")
    p_hl7.add_argument("--formato", choices=["fhir", "v2"], default="fhir")
    p_hl7.add_argument("--output", default=None, help="Ruta de archivo para guardar la exportación HL7.")

    args = parser.parse_args()

    if args.command == "evaluate":
        rep = run_full_evaluation(engine=args.engine, save_outputs=True)
        asst = rep["comparacion_modelos"]["asistente"]
        ml_s = rep["comparacion_modelos"]["ml_estructurado_selectivo"]
        ml_t = rep["comparacion_modelos"]["ml_texto_puro"]
        base = rep["comparacion_modelos"]["regla_simple"]
        bneg = rep["comparacion_modelos"]["regla_negacion_basica"]
        g = rep["garantias_verificadas"]
        print("=== EVALUACIÓN DESAFÍO 3 · EST-01 ===")
        print(f"Notas procesadas: {rep['total_notas_paquete']} | Distribución: {rep['distribucion_60_notas']}")
        print(f"CA1 Candidatos perdidos: {g['ca1_candidatos_perdidos']} | Retención: {asst['retencion_candidatos_ca1']*100:.1f}%")
        print(f"CA2 Citas literales: {g['ca2_citas_literales']}/{g['ca2_citas_totales']} ({g['ca2_tasa_literalidad']*100:.1f}%)")
        print(f"CA3 Notas con PII: {g['ca3_notas_con_pii_detectadas']} | Fugas PII: {g['ca3_fugas_pii']}")
        print(f"CA6 Máx palabras aviso: {g['ca6_max_palabras_aviso']} / 60")
        print("-" * 105)
        for m in (asst, ml_s, ml_t, bneg, base):
            print(
                f"{m['modelo']:<48} | U_clin={m['utilidad_clinica_u_clin']:+.4f} "
                f"IC95={str(m['u_clin_ic95']):<18} | Acc={m['exactitud_paciente']*100:5.1f}% "
                f"| MacroF1={m['macro_f1']:.3f} | CA1_perd={m['candidatos_perdidos_ca1']}"
            )
        adv = rep["suite_adversaria"]
        print(f"Suite adversaria (robustez): {adv['aciertos']}/{adv['total']} ({adv['exactitud']*100:.1f}%)")
        fails = rep["fallos_documentados_asistente"]
        print(f"Fallos reales documentados del asistente (defensa): {sum(1 for f in fails if f['es_error_real'])}/{len(fails)}")
    elif args.command == "screen":
        note = ClinicalNoteInput(
            nota_id="CLI-001",
            paciente_id=args.paciente_id,
            sexo_biologico_codigo=args.sexo,
            texto=args.texto,
        )
        res = screen_note(note, engine=args.engine)
        print(json.dumps(res.model_dump(), ensure_ascii=False, indent=2))
    elif args.command == "serve":
        import uvicorn

        uvicorn.run("est01.api:app", host=args.host, port=args.port, reload=False)
    elif args.command == "stress":
        rows = load_stress_24_cases()
        print(f"=== BATERÍA DE ESTRÉS Y FALLOS ({len(rows)} CASOS DIFERENTES) ===")
        print(f"{'ID':<10} | {'Familia':<22} | {'Tipo':<18} | {'Humano':<12} | {'Sistema':<12} | {'OK'}")
        print("-" * 92)
        ok_count = 0
        for row in rows:
            note = ClinicalNoteInput(
                nota_id=row["case_id"],
                paciente_id=row["paciente_id"],
                sexo_biologico_codigo=row["sexo_biologico_codigo"],
                texto=row["texto"],
            )
            res = screen_note(note, engine="local")
            matches = res.resultado == row["esperado_sistema"]
            if matches:
                ok_count += 1
            print(
                f"{row['case_id']:<10} | {row['familia']:<22} | {row['tipo_verificacion']:<18} | "
                f"{row['verdad_humana']:<12} | {res.resultado:<12} | {'PASS' if matches else 'DIFF'}"
            )
        print("-" * 92)
        print(f"Verificados según comportamiento esperado: {ok_count}/{len(rows)}")
    elif args.command == "export-hl7":
        notes = load_clinical_notes()
        notes_by_id = {n.nota_id: n for n in notes}
        audit_store = DoctorAuditStore()
        latest_decisions = audit_store.latest_by_note()

        if args.nota_id:
            if args.nota_id not in notes_by_id:
                raise SystemExit(f"Error: nota {args.nota_id} no encontrada.")
            n = notes_by_id[args.nota_id]
            dec = latest_decisions.get(n.nota_id)
            rev = dec.estado if dec else "pendiente"
            red = redact_pii(n.texto)
            res = screen_note(n, engine="local", estado_revision=rev)
            if args.formato == "v2":
                out_text = export_to_hl7_v2(res, redaction=red, decision=dec)
            else:
                out_text = json.dumps(
                    export_to_fhir_r4(res, redaction=red, decision=dec),
                    ensure_ascii=False,
                    indent=2,
                )
        else:
            if args.all:
                selected_notes = notes
            else:
                decided_ids = list(latest_decisions.keys())
                selected_notes = [notes_by_id[nid] for nid in decided_ids if nid in notes_by_id] or notes[:3]
            items = []
            for n in selected_notes:
                dec = latest_decisions.get(n.nota_id)
                rev = dec.estado if dec else "pendiente"
                red = redact_pii(n.texto)
                res = screen_note(n, engine="local", estado_revision=rev)
                items.append((res, red, dec))
            if args.formato == "v2":
                out_text = export_cohort_hl7_v2(items)
            else:
                out_text = json.dumps(
                    export_cohort_fhir_bundle(items),
                    ensure_ascii=False,
                    indent=2,
                )

        if args.output:
            out_path = Path(args.output)
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_text(out_text, encoding="utf-8")
            print(f"Exportación HL7 ({args.formato.upper()}) guardada en {out_path} ({len(out_text)} bytes, 0 PII).")
        else:
            print(out_text)


if __name__ == "__main__":
    main()
