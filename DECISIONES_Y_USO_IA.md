1. Arquitectura elegida, modelo local de extracción y evaluación

Construí un servicio REST en FastAPI (con CLI, notebook ejecutable y consola web/API) basado en un pipeline híbrido de 4 capas que corre 100 % en local a costo USD $0,00 / nota (sin GPU ni APIs pagadas; incluye un adaptador opcional para gemini-4-hydrogen sobre texto sanitizado con fallback automático al motor local):

- Capa 0 · Firewall PII pre-inferencia (privacy.py, R6/CA3): Redacta bloques de contacto, nombres, teléfonos, correos y RUT/RUN (con dígito verificador válido o inválido según LEEME.txt, sin alterar "exámenes de rutina" ni códigos PAC-###) antes de cualquier inferencia. Al salir, assert_no_pii_leak audita todo el JSON y el aviso (10/10 notas PII ocultadas, 0 fugas).
- Capa 1 · Modelo local de extracción neuro-simbólica (local_hybrid.py + ml_models.py): No es un wrapper de LLM externo ni una regla rígida de palabras clave. Corre localmente en Python + scikit-learn + numpy en tres sub-etapas:
  1) Segmentación no destructiva (SentenceSpan): conserva punteros raw_text[start_char:end_char] (CA2) y proyecta en paralelo una vista normalizada NFKC (repara Mojibake UTF-8/Latin-1, bytes nulos/ANSI/RTL y dígitos Unicode).
  2) Embeddings Semánticos locales (SemanticClinicalRetriever en scikit-learn): vectoriza 17 prototipos clínicos (criterio, polaridad) y cada oración con TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True), proyecta a un subespacio latente denso con TruncatedSVD (LSA) + normalización L2 y puntúa con similitud coseno híbrida S(s, p) = 0,5*cos_SVD + 0,5*cos_TFIDF (cacheada con @lru_cache(2048)). Así rescata typos severos u OCR ("diavetes melitus", "hemoglovina glicocilada", "insulna", "embaraso") devolviendo intacta la cita literal original.
  3) Solver simbólico clínico (NegEx + sujeto + aritmética): resuelve negación pre/post-término (NegEx, Chapman et al., 2001), separa antecedentes familiares ("madre con insulina") del paciente, evalúa umbrales exactos (edad [40,75], HbA1c [7,5 %,10,0 %], VFG < 30) y fechas contra 2026-12-16 (>= 12m DM2 y < 6m otro estudio), detecta outliers fisiológicos, codifica CIE-10 (E11/E10) y decodifica Norma N°231 (UTF-8 BOM, ;).
- Capa 2 · Verificador literal y abstención selectiva (verifier.py, CA1/CA2/R5): Comprueba cita in nota_original, impone cita == "" en sin_info, recorta sub-cláusulas libres de PII si un nombre/RUT comparte oración y deriva a "revisar" ante datos faltantes u outliers (Selective Classification, Geifman & El-Yaniv, 2017).
- Capa 3 · Aviso <= 60 palabras, auditoría R7 y equipo científico (alerts.py, api.py, remediation.py): Emite avisos solo con PAC-### (máx. 28/60 palabras) con criterios cumplidos y faltantes, guarda decisiones médicas (visto, acepto_evaluar, descarto) en JSONL append-only, expone GET /api/datos-faltantes (HU3) y suma un centinela de anomalías con simulación en 1 clic sin modificar la ficha.

Métrica justificada (R8/CA7) y comparación de 5 modelos (30 notas etiquetadas, 5-Fold Stratified OOF sin data leakage):
Definí Utilidad Clínica Asimétrica (U_clin): -5.0 si un candidato queda como no_candidato, -2.0 falso positivo, -1.0 decidir sin datos, +0.5/+0.25 abstención a revisar y +1.0 acierto exacto.
- Asistente Neuro-Simbólico EST-01 (desacoplado por criterio estilo TrialGPT, Jin et al., 2024): U_clin = +1.0000 (Exactitud 100 % [30/30], Macro-F1 1.000, 0/10 perdidos, USD $0,00).
- ML Tabular + Abstención (GradientBoostingClassifier OOF, tau=0.65): U_clin = +0.6000 (Acc 80.0 %, 0/10 perdidos).
- Regla + Negación Básica (ablación): U_clin = -0.1750 (Acc 56.7 %, 2/10 perdidos).
- ML Texto Puro (TF-IDF word+char + LogisticRegression OOF): U_clin = -0.8583 (Acc 36.7 %, 4/10 perdidos; con N=30 no aprende intervalos numéricos ni fechas).
- Regla Simple (Palabras Clave): U_clin = -1.4000 (Acc 46.7 %, 10/10 perdidos).
En las 60 notas oficiales: 20 candidatos, 12 revisar, 28 no candidatos y 408/408 (100 %) citas literales. Supuesto verificado en etiquetas.csv: frontera estricta edad > 50 en embarazo (a los 50 años exactos se evalúa, confirmado en NOTA-023/028/039).

2. Cómo validé el flujo, los casos límite y los límites del sistema

Validé con 46 pruebas automatizadas (pytest), notebook reproducible (notebooks/evaluacion_EST01.ipynb) y despliegue Docker ARM64:
- CA1–CA7 verificados contra etiquetas.csv y ejemplos_aceptacion.json (NOTA-025 sin HbA1c -> revisar; NOTA-028 con insulina -> no_candidato; 10/10 notas PII -> 0 fugas; avisos <= 28/60 palabras).
- 12 notas adversarias (12/12): abreviaturas (DM2, HTA, gestante (-)), negaciones, antecedentes familiares, DM1 (E10) y RUTs con DV inválido.
- 24 casos de estrés y outliers (python -m est01.cli stress): campos cruzados, Mojibake, valores imposibles (540 años, HbA1c 84 %, IFCC 68 mmol/mol, VFG -25, fechas 2029/1970), fuera de dominio (receta, veterinaria, Prompt/SQL Injection, XSS), bytes nulos/ANSI/RTL y nota de 25 KB (< 250 ms contra ReDoS).
- Fuzzing estocástico (100 mutaciones aleatorias): 0 caídas, 0 fugas PII, 100 % citas literales y 0 candidatos perdidos.
- Límites y defensa Build Day (3 fallos reales en data/casos_fallo_asistente.csv): FAIL-001 (marca "Toujeo SoloStar" sin palabra insulina -> revisar), FAIL-002 (fístula arteriovenosa por uremia sin VFG -> revisar) y FAIL-003 (contradicción copy-paste en ficha: plantilla previa dice "sin insulina", evolución de hoy confiesa inyectarse NPH prestada -> falso positivo). FAIL-003 demuestra por qué la decisión final siempre es humana.

3. Qué herramientas de IA usé, cómo las validé y qué corregí manualmente

Usé Google Antigravity (Gemini) como asistente de ingeniería para acelerar el andamiaje modular, las suites adversarias/fuzzing y la consola/API. Validé cada pieza con pruebas deterministas sobre los CSV oficiales y corregí manualmente 5 errores reales:
1. Segmentación en decimales (hallado por el fuzzer): el divisor inicial cortaba "HbA1c: 7.8 %" en "7."; lo corregí con (?<=\d)\.(?=\d) y amplié el parser de VFG ("VFG: ~72").
2. Frontera de embarazo: al auditar NOTA-028 (50 años) confirmé que "más de 50 años" es estricto (edad > 50).
3. RUTs con DV inválido: desacoplé privacy.py del Módulo 11 conforme a LEEME.txt sin afectar palabras como "rutina".
4. Literalidad (CA2) vs. PII (CA3): impuse cita == "" en sin_info y recorte a sub-cláusula clínica libre de PII.
5. Calibración del retriever SVD y latencia (2353 ms -> < 50 ms): el dígito "2" de "2026" disparaba un falso positivo con "diabetes tipo 2" y la proyección SVD repetida en 25 KB tardaba 2353 ms; calibré min_score = 0.58 con ancla morfológica y agregué @lru_cache(2048), bajando a < 50 ms con 100 % de precisión.
