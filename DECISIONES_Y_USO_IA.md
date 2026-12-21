1. Arquitectura elegida, modelo local de extracción e interoperabilidad HL7

Construí un servicio REST en FastAPI (14 endpoints, CLI, notebook con 3 gráficos SVG y hoja clínica web WCAG 2.1 AA) basado en un pipeline híbrido neuro-simbólico de 4 capas que corre 100 % en local a USD $0,00 / nota (sin GPU ni APIs pagadas; incluye adaptador opcional para gemini-4-hydrogen sobre texto sanitizado con fallback automático):

- Capa 0 · Firewall PII pre-inferencia (privacy.py, R6/CA3): Redacta bloques de contacto, nombres (incluidos Nombre Social Ley 21.120 y personal clínico), teléfonos, correos, RUT/RUN, identificadores provisorios Fonasa IPA/IPE de 9 dígitos y RUN incrustados en adjuntos antes de cualquier inferencia, con desglose por_tipo y lista blanca clínica MINSAL. Al salir, assert_no_pii_leak audita JSON, avisos, auditoría y archivos HL7 (10/10 notas PII oficiales + 30/30 casos ChileGen OOD, 0 fugas).
- Capa 1 · Motor local neuro-simbólico (local_hybrid.py + ml_models.py + medications.py): Corre localmente en Python + scikit-learn + numpy:
  1) Segmentación no destructiva (SentenceSpan): conserva offsets exactos raw_text[start_char:end_char] (CA2) y proyecta vista NFKC tolerante a Mojibake, bytes nulos/ANSI/RTL y dígitos full-width.
  2) Embeddings locales (SemanticClinicalRetriever): vectoriza 17 prototipos clínicos y cada oración con TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True) + TruncatedSVD (LSA) + L2 y puntúa con S(s,p)=0,5*cos_SVD+0,5*cos_TFIDF (@lru_cache(2048)), rescatando typos severos con cita literal intacta.
  3) Solver simbólico clínico (NegEx + sujeto + aritmética): aplica negación clínica (Chapman et al., 2001), separa familia vs. paciente, evalúa umbrales (edad [40,75] incluyendo lactantes 0 años, HbA1c [7,5 %,10,0 %], VFG < 30), jerga chilena ("de X años de evolución", "diagnosticada el 2020", DD/MM/YYYY, preeclampsia/gestante O14.1) contra 2026-12-16, detecta outliers, codifica CIE-10 (E11/E10) y decodifica Norma N°231.
  4) Conciliación farmacológica complementaria (medications.py): detecta como bloque extra informativo —separado de los 7 criterios EST-01— todos los medicamentos activos del paciente con dosis y cita literal CA2 (0 PII, resaltado al hover en UI), excluyendo negaciones, familia y esquemas suspendidos.
- Capa 2 · Verificador literal y abstención selectiva (verifier.py, CA1/CA2/R5): Comprueba cita in nota_original, exige cita == "" en sin_info, recorta sub-cláusulas libres de PII y deriva a revisar ante faltantes u outliers (Geifman & El-Yaniv, 2017).
- Capa 3 · Aviso <= 60 palabras, auditoría R7 y decisión HL7 (alerts.py, hl7_export.py, api.py): Emite avisos solo con PAC-### (máx. 29/60 palabras), persiste decisiones médicas en JSONL sanitizado y expone GET /api/datos-faltantes (HU3). Se decidió implementar exportación interoperable HL7 FHIR R4 (Core-CL/Norma N°231, LOINC 4548-4/62238-1/2106-3, ServiceRequest automáticos para sin_info dirigidos solo al médico y Provenance) y HL7 v2.5.1 ORU^R01 (OBX-DECISION_MEDICA), dejando constancia explícita de la decisión médica tomada con 0 PII.

2. Supuestos clínicos, normativos y de privacidad

- Fecha de referencia fija: 2026-12-16 (LEEME.txt); DM2 >= 1 año contra 2025-12-16 y otro estudio < 6 meses contra 2026-06-16 (mes límite sin día pasa a revisar).
- Frontera exacta de embarazo (edad > 50): verificada en criterios_EST-01.md y etiquetas.csv (NOTA-023/028/039); a los 50 años exactos aplica y pasa a no_aplica solo en hombres o mujeres >= 51 años.
- Abstención conservadora (R5/CA1): "sin información" nunca equivale a "no cumple"; faltantes, ambigüedad u outliers derivan a revisar.
- Privacidad y RUTs sintéticos (R6/CA3): el firewall no depende de Módulo 11 (RUTs con DV inválido en LEEME.txt) y cubre además RUN Módulo 11 e IPA/IPE Fonasa de 9 dígitos.
- Estándares MINSAL y autoridad humana (R7): codigos_n231/, CIE-10 E11/E10, LOINC e HL7; el asistente jamás contacta al paciente ni decide solo.

3. Cómo probé el flujo, evaluación cuantitativa (U_clin), estrés OOD con ChileGen Clínico y límites

Definí Utilidad Clínica Asimétrica (U_clin) para reflejar R5/CA1: -5.0 candidato->no_candidato, -2.0 falso positivo, -1.0 decidir sin datos, +0.5/+0.25 abstenerse a revisar y +1.0 acierto exacto. Benchmark de 5 modelos sobre las 30 notas etiquetadas (5-Fold Stratified OOF sin fuga de datos):
- Asistente Neuro-Simbólico EST-01 (estilo TrialGPT, Jin et al., 2024): U_clin = +1.0000 (Acc 100 % [30/30], Macro-F1 1.000, 0/10 perdidos, USD $0,00).
- ML Tabular + Abstención (GBDT OOF, tau=0.65): U_clin = +0.6000 (Acc 80.0 %, 0/10 perdidos) + curva empírica de abstención R5 (tau 0.40–0.92).
- Regla + Negación Básica: U_clin = -0.1750 (Acc 56.7 %, 2/10 perdidos).
- ML Texto Puro (TF-IDF + LogReg OOF): U_clin = -0.8583 (Acc 36.7 %, 4/10 perdidos).
- Regla Simple (Palabras Clave): U_clin = -1.4000 (Acc 46.7 %, 10/10 perdidos).

Validación integral (62 pruebas pytest, notebook con 3 SVG y Docker ARM64):
- 60 notas oficiales: 20 candidatos, 12 revisar, 28 no candidatos, 408/408 citas literales (CA2), 10/10 PII ocultadas con 0 fugas (CA3), CA4 (NOTA-025->revisar + ServiceRequest 4548-4), CA5 (NOTA-028->no_candidato) y avisos <= 29/60 palabras (CA6).
- Estrés fuera de distribución (OOD) con proyecto autónomo previo (ChileGen Clínico): evalué 120 episodios hospitalarios sintéticos MINSAL/CL-Core y congelé 30 casos reproducibles en data/chilegen_ood_30.json (GET /api/chilegen-estres, 0 fugas PII, 0 errores CA2). Además validé los exports HL7 de EST-01 en el validador CL-Core de ChileGen (19 reglas FHIR / 16 HL7 v2), confirmando que su único rechazo fue PAC-303 sin RUN Módulo 11 ni nombre real: prueba externa de seudonimización CA3.
- Robustez adicional: 12 adversarias (12/12), 24 casos de estrés/outliers/XSS/SQLi/25 KB ReDoS (< 250 ms) y 100 mutaciones de fuzzing (0 caídas, 0 fugas).
- Defensa Build Day (casos_fallo_asistente.csv): FAIL-001 ("Toujeo SoloStar" sin palabra insulina -> revisar), FAIL-002 (fístula AV sin VFG -> revisar) y FAIL-003 (copy-paste en ficha: "sin insulina" previo vs. NPH prestada hoy -> falso positivo). FAIL-003 demuestra por qué la decisión final siempre es humana.

4. Qué parte hice con ayuda de IA, cómo la validé y qué corregí manualmente

Usé Google Antigravity (Gemini) como asistente de ingeniería para estructurar módulos, suites adversarias/OOD, conciliación farmacológica extra, exportador HL7/LOINC y pulido visual (unslop, hover bidireccional [I1–E4] y MED). Validé todo con tests deterministas y corregí manualmente 8 fallos reales:
1. Segmentación en decimales (fuzzer): "HbA1c: 7.8 %" se cortaba en "7."; corregido con (?<=\d)\.(?=\d) y parser VFG ("VFG: ~72").
2. Frontera embarazo NOTA-028 (50 años): confirmé edad > 50 estricto.
3. RUTs sin DV válido y términos médicos: desacoplé privacy.py de Módulo 11 y amplié la lista blanca médica.
4. Literalidad CA2 vs. PII CA3: impuse cita == "" en sin_info, recorte sin PII y desglose por_tipo.
5. Retriever SVD y latencia (2353 ms -> < 50 ms): calibré min_score=0.58 con ancla de diabetes y @lru_cache(2048).
6. Fraseología chilena y avisos: protegí edad contra "DM2 de 6 años de evolución" y cambié "embarazo" a "sin embarazo" en avisos de mujeres elegibles <= 50 años.
7. 4 casos borde destapados por ChileGen Clínico: añadí IPA/IPE 9 dígitos y RUN en adjuntos PDF, lista blanca MINSAL/Isapre + barrido residual de tokens (17->0 bloqueos, 83->0 fugas), preeclampsia/gestante O14.1 y lactantes de 0 años.
8. Reproducibilidad: limpié requirements.txt para Python 3.11–3.14 y revalidé 62/62 tests en local y producción.
