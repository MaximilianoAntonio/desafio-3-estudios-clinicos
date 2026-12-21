1. Arquitectura elegida, modelo local de extracción e interoperabilidad HL7

Construí un servicio REST en FastAPI (con CLI, notebook ejecutable con 3 gráficos SVG y hoja clínica web WCAG 2.1 AA) basado en un pipeline híbrido neuro-simbólico de 4 capas que corre 100 % en local a costo USD $0,00 / nota (sin GPU ni servicios pagados; incluye un adaptador opcional para gemini-4-hydrogen sobre texto sanitizado con fallback automático al motor local):

- Capa 0 · Firewall PII pre-inferencia (privacy.py, R6/CA3): Redacta bloques de contacto, nombres, teléfonos, correos y RUT/RUN antes de cualquier inferencia, registrando el desglose por_tipo sin afectar términos médicos capitalizados ("Síndrome Metabólico", "exámenes de rutina") ni códigos PAC-###. Al salir, assert_no_pii_leak audita todo el JSON, el aviso, la auditoría y las exportaciones HL7 (10/10 notas PII ocultadas, 0 fugas).
- Capa 1 · Motor local neuro-simbólico (local_hybrid.py + ml_models.py): Corre localmente en Python + scikit-learn + numpy en tres sub-etapas:
  1) Segmentación no destructiva (SentenceSpan): conserva offsets exactos raw_text[start_char:end_char] (CA2) y proyecta en paralelo una vista NFKC que repara Mojibake UTF-8/Latin-1, bytes nulos/ANSI/RTL y dígitos full-width.
  2) Embeddings semánticos locales (SemanticClinicalRetriever): vectoriza 17 prototipos clínicos (criterio, polaridad) y cada oración con TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True), proyecta a espacio latente con TruncatedSVD (LSA) + normalización L2 y puntúa con S(s, p) = 0,5*cos_SVD + 0,5*cos_TFIDF (cacheado con @lru_cache(2048)). Así rescata typos severos ("diavetes melitus", "hemoglovina glicocilada", "insulna", "embaraso") devolviendo intacta la cita literal.
  3) Solver simbólico clínico (NegEx + sujeto + aritmética): aplica negación pre/post-término (Chapman et al., 2001), separa antecedentes familiares ("madre con insulina") del paciente, evalúa umbrales exactos (edad [40,75], HbA1c [7,5 %,10,0 %], VFG < 30), fechas chilenas/relativas ("de X años de evolución", "diagnosticada el 2020", DD/MM/YYYY) contra 2026-12-16, detecta outliers fisiológicos, codifica CIE-10 (E11/E10) y decodifica Norma N°231.
- Capa 2 · Verificador literal y abstención selectiva (verifier.py, CA1/CA2/R5): Comprueba cita in nota_original, exige cita == "" en sin_info, recorta sub-cláusulas libres de PII si un nombre/RUT comparte oración y deriva a "revisar" ante datos faltantes u outliers (Selective Classification, Geifman & El-Yaniv, 2017).
- Capa 3 · Aviso <= 60 palabras, auditoría R7, equipo científico y decisión de exportación HL7 (alerts.py, hl7_export.py, api.py, remediation.py): Emite avisos solo con PAC-### (máx. 29/60 palabras), persiste decisiones médicas (visto, acepto_evaluar, descarto) en JSONL append-only con sanitización PII y expone GET /api/datos-faltantes (HU3). Se tomó la decisión arquitectónica de implementar exportación interoperable en estándar HL7 (HL7 FHIR R4 Bundle alineado a Core-CL/Norma N°231 y HL7 v2.5.1 ORU^R01 vía /api/exportar/hl7 y CLI export-hl7), con 0 PII (CA3), citas literales (CA2), CIE-10 (E11/E10), códigos LOINC (4548-4 HbA1c, 62238-1 VFG, 2106-3 beta-hCG), recursos ServiceRequest automáticos para criterios sin_info dirigidos solo al médico y constancia explícita en Provenance / OBX-DECISION_MEDICA de la decisión tomada.

2. Supuestos clínicos, normativos y de privacidad

- Fecha de referencia fija: 2026-12-16 (LEEME.txt); >= 1 año de DM2 se evalúa contra 2025-12-16 y < 6 meses en otro estudio contra 2026-06-16 (si solo se indica el mes límite sin día, pasa conservadoramente a revisar).
- Frontera estricta en embarazo (edad > 50): verificada en criterios_EST-01.md y etiquetas.csv (NOTA-023/028/039); a los 50 años exactos el criterio aplica y pasa a no_aplica solo en hombres o mujeres de 51 años o más.
- Abstención conservadora (R5/CA1): "sin información" nunca equivale a "no cumple"; ante ausencia de dato, ambigüedad o outlier fisiológico se deriva a revisar.
- Privacidad y RUTs sintéticos (R6/CA3): los RUT ficticios tienen dígito verificador inválido (LEEME.txt), por lo que el firewall no depende de Módulo 11.
- Estándares MINSAL y autoridad humana (R7): listas oficiales codigos_n231/ (UTF-8 BOM, ;), CIE-10 E11/E10, LOINC e HL7; el asistente jamás contacta al paciente ni decide solo.

3. Cómo probé el flujo, evaluación cuantitativa (U_clin) y límites

Definí Utilidad Clínica Asimétrica (U_clin) para reflejar R5/CA1: -5.0 candidato->no_candidato, -2.0 falso positivo, -1.0 decidir sin datos, +0.5/+0.25 abstenerse a revisar y +1.0 acierto exacto. Comparación de 5 modelos sobre las 30 notas etiquetadas (5-Fold Stratified OOF sin data leakage):
- Asistente Neuro-Simbólico EST-01 (estilo TrialGPT, Jin et al., 2024): U_clin = +1.0000 (Acc 100 % [30/30], Macro-F1 1.000, 0/10 perdidos, USD $0,00).
- ML Tabular + Abstención (GBDT OOF, tau=0.65): U_clin = +0.6000 (Acc 80.0 %, 0/10 perdidos) + curva empírica de abstención R5 (tau 0.40–0.92).
- Regla + Negación Básica (ablación): U_clin = -0.1750 (Acc 56.7 %, 2/10 perdidos).
- ML Texto Puro (TF-IDF + LogReg OOF): U_clin = -0.8583 (Acc 36.7 %, 4/10 perdidos).
- Regla Simple (Palabras Clave): U_clin = -1.4000 (Acc 46.7 %, 10/10 perdidos).

Validación integral (58 pruebas pytest, notebook con 3 gráficos SVG y Docker ARM64):
- 60 notas oficiales: 20 candidatos, 12 revisar, 28 no candidatos, 408/408 (100 %) citas literales (CA2), 10/10 PII ocultadas con 0 fugas (CA3), CA4 (NOTA-025->revisar + ServiceRequest LOINC 4548-4), CA5 (NOTA-028->no_candidato) y avisos <= 29/60 palabras (CA6).
- Robustez: 12 adversarias (12/12), 24 casos de estrés/outliers/inyecciones/25 KB ReDoS (< 250 ms), 100 mutaciones de fuzzing (0 caídas, 0 fugas PII) y pruebas HL7 FHIR R4 / v2.5.1.
- Límites y defensa Build Day (data/casos_fallo_asistente.csv): FAIL-001 (marca comercial "Toujeo SoloStar" sin palabra insulina -> revisar), FAIL-002 (fístula AV por uremia sin VFG -> revisar) y FAIL-003 (contradicción copy-paste en ficha: plantilla previa dice "sin insulina", evolución de hoy confiesa NPH prestada -> falso positivo). FAIL-003 prueba por qué la decisión final siempre es humana.

4. Qué parte hice con ayuda de IA, cómo la validé y qué corregí manualmente

Usé Google Antigravity (Gemini) como asistente de ingeniería para estructurar módulos, suites adversarias/fuzzing, exportador HL7/LOINC y pulido visual de la hoja clínica (unslop, evidencia bidireccional [I1–E4]). Validé todo con pruebas deterministas contra los CSV oficiales y corregí manualmente 7 fallos reales:
1. Segmentación en decimales (hallado por el fuzzer): "HbA1c: 7.8 %" se cortaba en "7."; corregido con (?<=\d)\.(?=\d) y parser de VFG ("VFG: ~72").
2. Frontera de embarazo en NOTA-028 (50 años): confirmé edad > 50 estricto.
3. RUTs con DV inválido y términos médicos: desacoplé privacy.py de Módulo 11 y amplié la lista blanca clínica para no redactar "Síndrome Metabólico" ni "rutina".
4. Literalidad (CA2) vs. PII (CA3): impuse cita == "" en sin_info, recorte sin PII y desglose por_tipo en el banner PII.
5. Retriever SVD y latencia (2353 ms -> < 50 ms): calibré min_score=0.58 con ancla morfológica de diabetes y @lru_cache(2048).
6. Fraseología clínica chilena y avisos: protegí edad contra "DM2 de 6 años de evolución" y cambié "embarazo" a "sin embarazo" en avisos de mujeres elegibles <= 50 años.
7. Reproducibilidad multiplataforma: limpié requirements.txt para compatibilidad Python 3.11–3.14 en Windows, Linux y macOS.
