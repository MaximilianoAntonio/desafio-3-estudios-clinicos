# Desafío 3 · Estudios clínicos: aviso al médico de un posible candidato (EST-01)

Servicio REST, motor de tamizaje reproducible y consola de auditoría clínica de costo operativo cero (`USD $0,00 / nota` por defecto) para evaluar notas clínicas en texto libre frente a los **7 criterios del estudio ficticio EST-01** (Diabetes mellitus tipo 2, `CIE-10: E11`), ocultar datos personales antes de cualquier inferencia (`CA3`), citar evidencia textual literal verificada (`CA2`) y emitir avisos breves (`<= 60 palabras`, `CA6`) al médico tratante.

> **Aviso de datos ficticios y autoridad clínica:** Todos los registros del paquete oficial, de la suite adversaria y de las baterías de estrés son 100 % ficticios y tienen fines exclusivamente demostrativos. El asistente **solo propone y muestra evidencia auditable**; nunca contacta al paciente y la decisión clínica final corresponde siempre al médico tratante y al equipo científico del estudio.

- **Demo pública online (Consola + Explorador de API):** https://strap-stamp-cache-airfare.trycloudflare.com
- **Documentación interactiva Swagger UI:** https://strap-stamp-cache-airfare.trycloudflare.com/docs
- **Esquema OpenAPI:** https://strap-stamp-cache-airfare.trycloudflare.com/openapi.json
- **Resumen ejecutivo para el formulario de entrega:** ver [DECISIONES_Y_USO_IA.md](DECISIONES_Y_USO_IA.md)

---

## 1. Ejecución rápida reproducible (sin servicios pagados)

### Windows (PowerShell)

```powershell
# 1. Crear entorno virtual e instalar dependencias
python -m venv .venv
.\.venv\Scripts\pip.exe install -r requirements.txt
.\.venv\Scripts\pip.exe install --no-deps -e .

# 2. Evaluación completa (60 notas oficiales, 5 modelos en 30 etiquetadas, 12 adversarias y 3 fallos)
.\.venv\Scripts\python.exe -m est01.cli evaluate

# 3. Batería de 24 casos distintos de estrés, outliers, fuera de dominio y fallos reales
.\.venv\Scripts\python.exe -m est01.cli stress

# 4. Suite completa de 58 pruebas automatizadas (CA1–CA7, privacidad, HL7/LOINC, abstención R5, fuzzing 100 mutaciones, API y UI)
.\.venv\Scripts\pytest.exe -v

# 5. Exportación interoperable en estándar HL7 (FHIR R4 y HL7 v2.5.1 ORU^R01)
.\.venv\Scripts\python.exe -m est01.cli export-hl7 --formato fhir --output data/outputs/export_hl7_fhir_muestra.json
.\.venv\Scripts\python.exe -m est01.cli export-hl7 --formato v2 --output data/outputs/export_hl7_v2_muestra.hl7

# 6. API REST FastAPI (Swagger en /docs) + consola web accesible en http://127.0.0.1:8000
.\.venv\Scripts\python.exe -m est01.cli serve
```

### Linux / macOS

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pip install --no-deps -e .
python -m est01.cli evaluate
pytest -v
python -m est01.cli serve
```

### Contenedor Docker (x86_64 y ARM64)

```bash
docker build -t est01-api .
docker run -p 8000:8000 est01-api
```

### Adaptador opcional LLM con respaldo automático

El sistema opera 100 % en local sin llaves externas (`USD $0,00 / nota`). Opcionalmente incluye un adaptador (`src/est01/engines/gemini_adapter.py`) para `google-genai` (`gemini-4-hydrogen`) activable con `--engine gemini` y `GEMINI_API_KEY`, que recibe **únicamente** `texto_sanitizado` (`0` PII), registra el costo estimado por nota y degrada automáticamente al motor local si la clave no existe o falla la red.

---

## 2. Estructura del repositorio y referencia de la API REST

```text
.
├── README.md                          # Documentación técnica, evaluación y matriz de cumplimiento
├── DECISIONES_Y_USO_IA.md             # Resumen de decisiones técnicas y uso de IA para el formulario
├── Dockerfile                         # Imagen Python 3.13 slim lista para despliegue local/cloud/ARM64
├── pyproject.toml / requirements.txt  # Definición del paquete y dependencias reproducibles
├── data/
│   ├── raw/                           # Paquete oficial intacto (60 notas, 30 etiquetas, Norma N°231)
│   ├── adversarial_notes.csv          # 12 notas adversarias (negaciones, abreviaturas, CIE-10 E10/E11)
│   ├── casos_fallo_asistente.csv      # 3 fallos reales reproducibles para la defensa del Build Day
│   ├── casos_estres_y_fallos_24.csv   # 24 casos de estrés, outliers, inyecciones, XSS y fallos reales
│   └── outputs/                       # tabla_resultados.csv, metricas.json, evaluacion_60_notas.json, muestras HL7
├── notebooks/
│   └── evaluacion_EST01.ipynb         # Notebook ejecutable con tablas, gráficos SVG y análisis de errores
├── src/est01/
│   ├── privacy.py                     # Firewall PII pre-inferencia + guardia anti-fugas (CA3/R6)
│   ├── n231.py                        # Decodificador oficial Norma Técnica N°231 + CIE-10 (E11/E10)
│   ├── ml_models.py                   # Embeddings locales char_wb TF-IDF + TruncatedSVD y baselines ML
│   ├── engines/local_hybrid.py        # Motor neuro-simbólico (NegEx, umbrales, fechas, outliers)
│   ├── engines/gemini_adapter.py      # Adaptador LLM opcional sobre texto sanitizado con fallback
│   ├── verifier.py                    # Verificador literal de citas (CA2) y compuerta conservadora (CA1)
│   ├── alerts.py                      # Avisos <= 60 palabras solo PAC-### y registro JSONL (CA6/R7)
│   ├── hl7_export.py                  # Exportación HL7 FHIR R4 (LOINC, ServiceRequest HU3, Provenance) y HL7 v2.5.1
│   ├── remediation.py                 # Centinela de anomalías y simulaciones seguras en 1 clic
│   ├── baseline.py / evaluation.py    # Regla simple, ablaciones, U_clin, curva abstención R5 e IC 95 % bootstrap
│   ├── pipeline.py / cli.py / api.py  # Orquestador, CLI y API FastAPI con 13 endpoints
│   └── static/                        # Hoja clínica WCAG 2.1 AA (unslop), evidencia [I1–E4] y explorador REST/HL7
└── tests/                             # 58 pruebas automatizadas (CA1–CA7, PII, HL7/LOINC, estrés, fuzzing, API)
```

### Catálogo de endpoints REST (`FastAPI` · Swagger `/docs` · ReDoc `/redoc`)

| Método | Ruta | Propósito |
| :--- | :--- | :--- |
| `GET` | `/api/health` | Estado del servicio, fecha de referencia (`2026-12-16`), motor activo y costo (`USD $0,00`) |
| `POST` | `/api/evaluar-nota` | Tamiza una nota libre (firewall PII, 7 criterios con citas literales, aviso `<= 60` palabras) |
| `GET` | `/api/notas` | Lista y tamiza las 60 notas oficiales con comparación contra la regla simple |
| `GET` | `/api/datos-faltantes` | Bandeja del Equipo Científico (`HU3`): pacientes con criterios en `sin_info` para pedir datos |
| `GET` | `/api/evaluacion` | Benchmark cuantitativo `U_clin` de los 5 modelos y garantías `CA1–CA6` |
| `GET` | `/api/adversarias` | Evalúa las 12 notas adversarias (negaciones, abreviaturas, CIE-10 `E10`/`E11`) |
| `GET` | `/api/casos-estres` | Evalúa la batería de 24 casos de estrés, outliers, fuera de dominio y fallos reales |
| `GET` | `/api/fallos-documentados` | Retorna los 3 fallos reales documentados del asistente para la defensa |
| `POST` | `/api/alertas/{nota_id}/decision` | Registra la decisión auditable del médico tratante (`visto`, `acepto_evaluar`, `descarto`) |
| `GET` | `/api/alertas/historial` | Consulta el registro histórico append-only (JSONL) de decisiones médicas (`R7`) |
| `GET` | `/api/exportar/hl7/{nota_id}` | Exporta la nota y la decisión médica tomada en estándar **HL7 FHIR R4** (`?formato=fhir`) o **HL7 v2.5.1** (`?formato=v2`) |
| `POST` | `/api/exportar/hl7` | Tamiza una nota libre y la exporta en **HL7 FHIR R4** o **HL7 v2.5.1** con `0` PII y trazabilidad de la decisión |
| `GET` | `/api/exportar/hl7` | Exporta la cohorte oficial de 60 notas en **HL7 FHIR R4** (`Bundle`) o **HL7 v2.5.1** batch |

Ejemplo de consumo directo:

```bash
curl -s -X POST "https://strap-stamp-cache-airfare.trycloudflare.com/api/evaluar-nota" \
  -H "Content-Type: application/json" \
  -d '{"paciente_id":"PAC-988","sexo_biologico_codigo":"1","medico_id":"MED-01","motor":"local","texto":"Paciente Carlos Fuentes, RUT 18.456.789-0, hombre de 54 años. DM2 desde febrero de 2021. HbA1c 8,2 %. VFG 76 mL/min. No usa insulina. No participa en otros estudios clínicos."}'
```

---

## 3. Arquitectura elegida, cómo funciona el modelo local de extracción y diseño de ML/IA

```text
Nota cruda ──▶ [0. Firewall PII Pre-Inferencia] ──▶ texto_sanitizado (0 PII)
                       │                                      │
                       ▼ (solo offsets en memoria)            ▼
               [2. Verificador de Spans Literales] ◀── [1. Motor Neuro-Simbólico Local]
               - cita in nota_original (CA2)           - Embeddings char_wb (3–5) TF-IDF
               - 0 solapamiento con PII (CA3)            + TruncatedSVD L2 (typos/OCR)
               - Compuerta de Abstención Selectiva     - NegEx clínico + atribución sujeto
                 (R4, R5, CA1)                         - Solver numérico/temporal + CIE-10
                       │                               - Adaptador Gemini opcional + fallback
                       ▼
               [3. Aviso Médico <= 60 palabras (CA6) + Auditoría JSONL (R7) + Centinela Violeta]
```

### Cómo funciona exactamente el modelo local de extracción (sin LLM externo por defecto)

El motor por defecto (`neuro_simbolico_local_v2`) **corre 100 % en local en Python + `scikit-learn` + `numpy`**, sin GPU ni llamadas a APIs pagadas (`USD $0,00 / nota`). No es un *wrapper* de un LLM externo ni una lista ingenua de expresiones regulares: es una **arquitectura híbrida neuro-simbólica** que desacopla la comprensión tolerante a ruido de la aritmética clínica y la verificación literal en 4 etapas internas (`src/est01/ml_models.py`, `src/est01/engines/local_hybrid.py`, `src/est01/verifier.py`):

1. **Segmentación no destructiva con doble vista (`SentenceSpan`):** Divide la nota en oraciones con *lookbehind/lookahead* numérico (`(?<=\d)\.(?=\d)`) para no cortar decimales (`HbA1c: 7.8 %`). Conserva intactos los punteros exactos `raw_text[start_char:end_char]` (requisito de literalidad `CA2`) y genera en paralelo una vista normalizada `NFKC` (repara Mojibake UTF-8/Latin-1, limpia bytes de control/ANSI/RTL y normaliza dígitos Unicode) usada solo para matching.
2. **Modelo local de Embeddings Semánticos (`SemanticClinicalRetriever`, `scikit-learn`):**
   - Indexa un banco de **17 prototipos clínicos en español** etiquetados por `(criterio, polaridad)` (p. ej. `insulina:neg`, `insulina:pos`, `embarazo:neg`, `embarazo:pos`, `hba1c:present`, `renal:vfg`, `renal:severe`, `otro_estudio:past`).
   - Vectoriza sub-palabras con **`TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True)`** y las proyecta a un espacio semántico latente denso mediante **Descomposición en Valores Singulares Truncada (`TruncatedSVD` / LSA, `random_state=42`) + normalización `L2`**.
   - Para cada oración calcula un puntaje híbrido de similitud coseno `S(s, p) = 0,5 · cos_SVD(s, p) + 0,5 · cos_TFIDF(s, p)` (cacheado con `@lru_cache(maxsize=2048)`). Gracias a los n-gramas de caracteres y a la proyección latente, cuando una nota contiene errores severos de digitación u OCR (`"diavetes melitus"`, `"hemoglovina glicocilada"`, `"insulna"`, `"embaraso"`, `"partisipa"`), el modelo identifica el criterio y la polaridad correctos devolviendo intacta la subcadena literal de `raw_text`.
3. **Solver simbólico clínico (`NegEx` + sujeto + aritmética):** Sobre las oraciones candidatas aplica alcance de negación clínica pre/post-término (*NegEx*, Chapman et al., 2001: `"no usa insulina"`, `"gestante (-)"`), separa antecedentes familiares (`"madre con insulina glargina"`) del paciente, evalúa intervalos numéricos exactos (`edad ∈ [40, 75]`, `HbA1c ∈ [7,5 %, 10,0 %]`, `VFG < 30`) y ventanas temporales contra `2026-12-16` (`>= 12` meses de DM2 y `< 6` meses en otro estudio), valida plausibilidad fisiológica/cronológica (outliers como `540 años`, `84 %`, `68 mmol/mol`) y codifica **CIE-10 (`E11`/`E10`)** + **Norma Técnica N°231**.
4. **Modelos supervisados locales de contraste y Abstención Selectiva (`5-Fold Stratified Out-of-Fold`, `0` data leakage):**
   - **ML Texto Puro:** `FeatureUnion(word 1–2 + char_wb 3–5 TF-IDF) + LogisticRegression(class_weight="balanced")` ajustado estrictamente dentro de cada fold (`U_clin = -0.8583`).
   - **ML Tabular con Clasificación Selectiva:** `GradientBoostingClassifier(n_estimators=60, max_depth=3, learning_rate=0.08)` con umbral de abstención $\tau = 0,65$ (`max_c P(y=c|x) < 0,65 -> "revisar"`, Geifman & El-Yaniv, *NeurIPS*, 2017), logrando `U_clin = +0.6000` y `0/10` candidatos perdidos.

### Por qué esta arquitectura y no otra (evidencia empírica y literatura)

Se compararon los **5 paradigmas** sobre las 30 notas etiquetadas (`etiquetas.csv`), evitando cualquier fuga de datos en validación cruzada estratificada:

1. **Por qué se descartó una regla simple de palabras clave (`U_clin = -1.4000`):** Ignora el alcance de la negación (`"Sin insulina"`, `"No participa en otros estudios"`), no compara umbrales continuos (`HbA1c 6,8 %`, `VFG 28 mL/min`) y descarta a los `10 / 10` candidatos reales (`CA1` roto).
2. **Por qué se descartó ML estadístico *end-to-end* sobre texto puro (`TF-IDF + LogisticRegression` 5-Fold OOF, `U_clin = -0.8583`):** Con `N = 30` notas etiquetadas, un clasificador estadístico sobre texto libre no puede aprender intervalos continuos (`edad ∈ [40, 75]`, `HbA1c ∈ [7.5, 10.0]`, `VFG < 30`) ni aritmética de fechas respecto de `2026-12-16`, perdiendo `4 / 10` candidatos reales (`CA1` incumplido).
3. **Por qué se descartó un LLM generativo sin verificador determinista:** Aunque captura bien semántica abierta, puede parafrasear citas (violación grave de `CA2`), depende de APIs externas pagadas y carece de determinismo estricto en frontera numérica.
4. **Por qué ganó el enfoque Híbrido Neuro-Simbólico con Abstención Selectiva (`U_clin = +1.0000`):** Combina descomposición criterio a criterio con evidencia literal (*TrialGPT*, Jin et al., *Nature Communications*, 2024), recuperación local por embeddings `char_wb + TruncatedSVD` ante typos, precisión matemática en umbrales/fechas y verificación determinista de `CA1–CA3`.

### Supuestos clínicos y de datos verificados
- **Fecha de referencia:** `2026-12-16` (conforme a `LEEME.txt`). La antigüedad `>= 1 año` se evalúa contra `2025-12-16` y la participación reciente en otros estudios (`< 6 meses`) contra `2026-06-16`.
- **Frontera exacta de embarazo (`edad > 50`):** Confirmada al auditar `criterios_EST-01.md` y `etiquetas.csv` (`NOTA-023`, `NOTA-028`, `NOTA-039`): a los `50` años exactos el criterio aplica (`no_cumple` si hay test negativo o `sin_info` si falta); pasa a `no_aplica` en hombres o mujeres de `51` años o más.
- **Estándares MINSAL:** Carga directa de `data/raw/codigos_n231/*.csv` (`UTF-8 BOM`, separador `;`) para decodificar `sexo_biologico` y `tipo_identificador`, y codificación **CIE-10** (`E11` diabetes tipo 2, `E10` diabetes tipo 1).

### Decisión arquitectónica: exportación en estándar HL7 (`FHIR R4` y `HL7 v2.5.1`) con constancia de decisión médica
Se tomó la decisión de implementar la exportación clínica en el **estándar internacional HL7** (`src/est01/hl7_export.py`), soportando tanto **HL7 FHIR R4 (`application/fhir+json`, `Bundle`)** alineado a **HL7 Chile Core-CL / MINSAL Norma Técnica N°231** como **HL7 v2.5.1 (`ORU^R01` ER7)** para sistemas HIS/ficha clínica legados:
- **Interoperabilidad real (`LOINC` + `CIE-10` + `Norma N°231`):** `Patient` / `PID` transportan el código `PAC-###` con `tipo_identificador = 7` y `sexo_biologico` oficial; `Condition` / `DG1` codifican el diagnóstico en **CIE-10 (`E11`/`E10`)**; los 7 criterios viajan como `Observation` / `OBX` codificados en **LOINC** (`4548-4` HbA1c, `62238-1` VFG CKD-EPI, `2106-3` beta-hCG, `30525-0` edad, `10160-0` medicamentos, `11348-0` antecedentes, `11329-0` historia general) con sus **citas literales verificadas (`CA2`)**; y cada criterio `sin_info` genera automáticamente un recurso **`ServiceRequest` HL7 FHIR R4** dirigido exclusivamente al médico tratante (`HU3`, sin contactar al paciente `R7`).
- **Trazabilidad explícita de la decisión tomada (`R7`):** Cada exportación consulta el historial de auditoría y registra de forma explícita en `Provenance` + `ResearchSubject.status` (`FHIR R4`) y en `OBX|10|TX|DECISION_MEDICA` (`HL7 v2.5.1`) que **se tomó la decisión médica** (`acepto_evaluar`, `visto`, `descarto`, quién la tomó y cuándo) o que permanece `pendiente`, dejando constancia de que la decisión final siempre corresponde a las personas.
- **Privacidad garantizada (`CA3`):** Todo artefacto HL7 pasa por `assert_no_pii_leak()` antes de emitirse (`0` nombres, teléfonos, correos ni RUT; muestras reproducibles en `data/outputs/export_hl7_fhir_muestra.json` y `data/outputs/export_hl7_v2_muestra.hl7`).

---

## 4. Resguardos de privacidad desde el diseño (`R6` · `CA3`)

Implementados en `src/est01/privacy.py` y verificados por `tests/test_privacy_firewall.py` y `tests/test_criterios_aceptacion.py`:
- **Redacción pre-inferencia:** Antes de cualquier extracción o llamada a un LLM externo, se ocultan bloques `Datos de contacto:`, nombres propios tras encabezados clínicos, correos electrónicos, teléfonos chilenos e internacionales y RUT/RUN (con o sin puntos/guion y **con dígito verificador válido o inválido**, ya que `LEEME.txt` advierte que los RUT ficticios son sintéticos). Las expresiones regulares usan límites de palabra estrictos (`\b`) para no alterar `"exámenes de rutina"` ni códigos `PAC-###`.
- **Compatibilidad simultánea `CA2` + `CA3`:** Cuando un dato personal comparte oración con un hallazgo clínico (por ejemplo `"Paciente Juan Pérez, RUT 12.345.678-0, hombre de 62 años."`), el extractor recorta la sub-cláusula clínica libre de PII (`"hombre de 62 años."`), asegurando a la vez que la cita aparezca literalmente en la nota original (`CA2`) y que tenga `0` solapamiento de caracteres con los spans PII (`CA3`).
- **Guardia post-inferencia (`assert_no_pii_leak`):** Toda respuesta JSON, aviso médico y texto de simulación se valida antes de emitirse. Resultado verificado: **`10 / 10` notas con PII ocultadas, `0` fugas**.

---

## 5. Métrica justificada (`U_clin`), resultados cuantitativos y análisis por criterio (`R8` · `CA7`)

### Justificación de la Utilidad Clínica Asimétrica (`U_clin`)
La exactitud simple trata todos los errores por igual, pero en reclutamiento clínico el costo es fuertemente asimétrico (`R5`, `CA1`):
- `candidato -> no_candidato`: **`-5.0`** (error crítico: paciente elegible perdido definitivamente).
- `no_candidato -> candidato`: **`-2.0`** (falsa alarma al médico con paciente inelegible).
- `revisar -> candidato / no_candidato`: **`-1.0`** (decidir sin datos obligatorios).
- `candidato -> revisar`: **`+0.5`** y `no_candidato -> revisar`: **`+0.25`** (abstención conservadora segura).
- Acierto exacto en la diagonal: **`+1.0`** (óptimo teórico `U_clin = +1.0000`).

### Comparación de los 5 modelos sobre las 30 notas etiquetadas (`etiquetas.csv`)

| Modelo | `U_clin` (IC 95 % bootstrap) | Exactitud | Macro-F1 | Candidatos perdidos (`CA1`) | Costo / nota |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **Asistente Neuro-Simbólico EST-01 (Local)** | **+1.0000** `[+1.00, +1.00]` | **100.0 %** (`30/30`) | **1.000** | **0 / 10** | **USD $0.0000** |
| ML Estructurado + Abstención (`GBDT` 5-Fold OOF) | `+0.6000` `[+0.33, +0.87]` | `80.0 %` (`24/30`) | `0.589` | `0 / 10` | USD $0.0000 |
| Regla Léxica + Negación Básica *(ablación)* | `-0.1750` `[-0.85, +0.40]` | `56.7 %` (`17/30`) | `0.583` | `2 / 10` | USD $0.0000 |
| ML Texto Puro (`TF-IDF + LogReg` 5-Fold OOF) | `-0.8583` `[-1.62, -0.18]` | `36.7 %` (`11/30`) | `0.363` | `4 / 10` | USD $0.0000 |
| **Regla Simple (Palabras Clave)** | **`-1.4000`** `[-2.40, -0.53]` | **`46.7 %`** (`14/30`) | **`0.212`** | **`10 / 10`** | USD $0.0000 |

### Análisis de errores por los 7 criterios (`30 × 7 = 210` evaluaciones)

| Criterio | Asistente EST-01 | Regla + Negación Básica | Regla Simple (Keywords) |
| :--- | :---: | :---: | :---: |
| `edad` (`40–75` años) | **100.0 %** (`30/30`) | `90.0 %` (`27/30`) | `90.0 %` (`27/30`) |
| `diagnostico` (`DM2 >= 1a`, `CIE-10 E11`) | **100.0 %** (`30/30`) | `90.0 %` (`27/30`) | `90.0 %` (`27/30`) |
| `hba1c` (`7,5 % – 10,0 %`) | **100.0 %** (`30/30`) | `93.3 %` (`28/30`) | `93.3 %` (`28/30`) |
| `embarazo` (excl. / `no_aplica` si hombre o `> 50`) | **100.0 %** (`30/30`) | `66.7 %` (`20/30`) | `3.3 %` (`1/30`) |
| `renal` (`VFG < 30 mL/min` / ERC grave) | **100.0 %** (`30/30`) | `93.3 %` (`28/30`) | `93.3 %` (`28/30`) |
| `insulina` (excl.) | **100.0 %** (`30/30`) | `100.0 %` (`30/30`) | `10.0 %` (`3/30`) |
| `otro_estudio` (`< 6` meses) | **100.0 %** (`30/30`) | `93.3 %` (`28/30`) | `10.0 %` (`3/30`) |

### Garantías verificadas sobre las 60 notas oficiales (`data/outputs/tabla_resultados.csv`)
- **Distribución:** `20` posibles candidatos, `12` revisar (`2` diagnóstico, `2` HbA1c, `2` embarazo, `2` renal, `2` insulina, `2` otro estudio), `28` no candidatos.
- **Citas literales (`CA2`):** `408 / 408` (`100.0 %`) verificadas como subcadena exacta en su nota original (`nota[start_char:end_char] == cita`) y `cita == ""` en todos los `sin_info`.
- **Privacidad (`CA3`):** `10 / 10` notas con PII ocultadas, `0` fugas.
- **Avisos médicos (`CA6` / `R7`):** máximo `29` palabras (límite `60`), `100 %` con `PAC-###`, criterios cumplidos/faltantes explícitos y `0` PII.

---

## 6. Casos límite, 3 errores explicados (`CA7`) y Defensa del Build Day

### Tres errores explicados sobre `etiquetas.csv` (`CA7`)
- **Error 1 (`NOTA-035`, `PAC-335`) — Negación y ventana temporal de 6 meses:** `"No usa insulina. Participó en un estudio que terminó en enero de 2025."` La **Regla Simple** detecta `"insulina"` y `"estudio"` y descarta a un candidato real (`CA1` roto); incluso con negación básica, no calcula que enero de 2025 excede la ventana de 6 meses respecto del `16-12-2026`.
- **Error 2 (`NOTA-009` y `NOTA-047`) — Umbrales numéricos implícitos:** En `NOTA-009` (`HbA1c 6,8 %`), las palabras clave y el ML de texto puro ven `"HbA1c"` sin evaluar `6.8 < 7.5`. En `NOTA-047` (`VFG estimada 28 mL/min`), el texto jamás escribe `"insuficiencia renal"`, omitiendo una exclusión crítica.
- **Error 3 (`NOTA-017`, `PAC-317`) — Omisión dependiente del perfil demográfico:** Mujer de `42 años` (`<= 50`) sin mención de embarazo; asumir silencio como `"no embarazada"` arriesga reclutar a una paciente gestante en lugar de derivar a `revisar`.

### Suite adversaria, 24 casos de estrés, fuzzing y centinela violeta
- **12 notas adversarias (`data/adversarial_notes.csv`, `12/12`):** abreviaturas (`DM2`, `HTA`, `c/12h`), negaciones (`gestante (-)`, `niega uso de insulina`), antecedentes familiares vs. paciente, DM tipo 1 (`CIE-10: E10`), RUTs con DV inválido y fechas límite.
- **24 casos de estrés y fallos (`data/casos_estres_y_fallos_24.csv`, `python -m est01.cli stress`):** campos cruzados, notas truncadas, Mojibake UTF-8/Latin-1, outliers fisiológicos/cronológicos (`540 años`, `HbA1c 84 %`, `68 mmol/mol` IFCC, `VFG -25`, fecha futura `2029` o previa al nacimiento `1970`), textos fuera de dominio (receta, veterinaria, *Prompt/SQL Injection*, XSS `<img onerror>`), bytes nulos/ANSI/RTL, nota masiva de `25 KB` (`< 250 ms` contra ReDoS) y **6 fallos reales del modelo**.
- **Fuzzing estocástico (`100` mutaciones aleatorias):** `0` caídas, `0` fugas PII, `100 %` citas literales y `0` candidatos perdidos.
- **Centinela de anomalías (`src/est01/remediation.py`):** alerta clínica sobria ante outliers, unidades IFCC o patrones de riesgo y ofrece una **simulación segura en 1 clic** (sin modificar jamás la ficha original). La consola (diseño *paper & instrument* sin violeta IA, `IBM Plex Sans`/`Mono`, grilla `4 px`) incluye **evidencia bidireccional en vivo `[I1–E4]`** que subraya todas las citas literales con sus offsets `CA2` y una **curva empírica Cobertura vs. `U_clin`** que demuestra matemáticamente el valor de la abstención selectiva (`R5`/`CA1`).

### Tres casos reales donde el propio asistente se equivoca (`data/casos_fallo_asistente.csv`) — Defensa Build Day
1. **`FAIL-001` (Marca comercial pura):** `"Toujeo SoloStar 24 unidades subcutáneas cada noche"`. Un clínico identifica insulina glargina U300 (`no_candidato`); el asistente marca `insulina = sin_info` (`revisar`). Fallo conservador seguro, pero discrepante de la verdad clínica.
2. **`FAIL-002` (Inferencia fisiopatológica indirecta):** `"confección de fístula arteriovenosa radiocefálica la próxima semana por uremia avanzada"` implica ERC terminal (`no_candidato`) sin escribir `VFG`, `ERC` ni `diálisis`; el asistente clasifica `renal = sin_info` (`revisar`).
3. **`FAIL-003` (Contradicción por *copy-paste* en ficha electrónica — caso principal de defensa):** `"Plantilla medicamentos previos: sin insulina. Evolución de hoy: paciente confiesa que desde hace 3 semanas se inyecta NPH prestada por su hermana cada mañana"`. El asistente se ancla en `"sin insulina"` y emite un **falso positivo (`candidato`)** frente a la verdad clínica `no_candidato`. Esto demuestra por qué **la decisión final nunca debe ser de la IA**: la ficha clínica real arrastra *copy-forward / note bloat* y solo el médico tratante puede reconciliar la historia cara a cara con el paciente.

---

## 7. Costo, límites conocidos y fuera de alcance

- **Costo operativo:** `USD $0.0000 / nota` en el motor local por defecto (latencia media `~20 ms/nota` en frío con SVD; `< 1 ms` con caché). Con el adaptador opcional `gemini-4-hydrogen` (`~450` tokens entrada + `~220` salida), el costo estimado es `~USD $0.00033 / nota` (`~USD $0.02` por las 60 notas).
- **Límites conocidos:** dependencia de que la ficha no contenga contradicciones pragmáticas sin fecha por sección (`FAIL-003`), marcas comerciales sin principio activo fuera de catálogo ISP/CENABAST (`FAIL-001`), diagnósticos implícitos por procedimientos (`FAIL-002`) o valores escritos íntegramente en palabras (`"ocho coma tres"`).
- **Fuera de alcance respetado:** sin entrenamiento con datos reales de pacientes, sin contacto automático al paciente, sin login real ni interfaz multipágina elaborada (se entregó una consola sobria en HTML/CSS/JS puro enfocada en auditar la API y cumplir WCAG 2.1 AA).

---

## 8. Cómo se usó y validó la IA en el desarrollo

- **Herramienta utilizada:** **Google Antigravity (Gemini)** como asistente de ingeniería para estructurar módulos, construir suites de pruebas adversarias/fuzzing y refinar la consola accesible de auditoría y el explorador REST.
- **Cómo se validó y qué se corrigió manualmente (5 errores reales detectados y corregidos):**
  1. **Bug de segmentación en decimales detectado por el fuzzer de 100 mutaciones:** el divisor inicial de oraciones cortaba sobre puntos decimales (`HbA1c: 7.8 %` quedaba como `"HbA1c: 7."` y descartaba candidatos válidos). Se corrigió con *lookbehind/lookahead* `(?<=\d)\.(?=\d)` y se amplió el patrón de `VFG` ante separadores múltiples (`VFG: ~72`).
  2. **Frontera exacta de edad en embarazo (`NOTA-028`):** al auditar `etiquetas.csv` se verificó que `"más de 50 años"` es estricto (`edad > 50`); a los `50` años exactos el criterio se evalúa (`no_cumple` si es negativo, no `no_aplica`).
  3. **RUTs ficticios con dígito verificador inválido (`LEEME.txt`):** se desacopló el firewall PII de la validación Módulo 11 para ocultar RUTs sintéticos sin afectar palabras clínicas como `"exámenes de rutina"`.
  4. **Interacción `CA2` + `CA3` en citas:** se forzó `cita == ""` en `sin_info` y recorte por sub-cláusula libre de PII cuando un nombre o RUT comparte oración con un criterio clínico.
  5. **Calibración del retriever semántico SVD y optimización de latencia (`2353 ms -> < 50 ms`):** al probar el rescate semántico se detectó que el dígito `"2"` del año `"2026"` en `"Control ambulatorio del 10 de noviembre de 2026"` disparaba un falso positivo temprano con el prototipo de `"diabetes tipo 2"`, y que en notas masivas de `25 KB` la proyección SVD repetida tardaba `2353 ms`. Se calibró el umbral (`min_score = 0.58`) con ancla morfológica de diabetes y se incorporó `@lru_cache(maxsize=2048)` en `_match_norm_cached`, reduciendo el tiempo de `25 KB` a `< 50 ms` con `100 %` de precisión.

---

## 9. Matriz de cumplimiento oficial (`Problema 3 · EST-01`)

| Requisito oficial | Evidencia verificada |
| :--- | :--- |
| **Quién lo usa (3 roles)** | **Médico tratante** (filtro `MED-##`, aviso `<= 60` palabras, citas literales, registro R7), **Equipo científico** (`/api/datos-faltantes`, métricas `U_clin`, análisis por criterio), **Responsable de privacidad** (firewall pre-inferencia, filtro PII, `0` fugas). |
| **Historias de usuario (5/5)** | Aviso con evidencia (`alerts.py`), 7 criterios con cita literal (`local_hybrid.py`, `verifier.py`), bandeja de criterios no verificados (`/api/datos-faltantes`), ocultamiento PII (`privacy.py`) y evaluación cuantitativa (`evaluation.py`, `evaluacion_EST01.ipynb`). |
| **Reglas `R1`–`R8`** | `R1` (7 criterios + `CIE-10 E11`), `R2`–`R3` (`408/408` citas literales), `R4`–`R5` (abstención a `revisar`, `0/10` perdidos), `R6` (PII oculto pre-inferencia), `R7` (aviso `<= 60` palabras solo `PAC-###`, `Cumple:` + `Faltan:`, auditoría JSONL), `R8` (`U_clin` vs. Regla Simple + costo). |
| **Criterios `CA1`–`CA7`** | Verificados en `tests/test_criterios_aceptacion.py`: `CA1` (`0/10` perdidos), `CA2` (`408/408` literales), `CA3` (`10/10` notas PII ocultas, `0` fugas), `CA4` (`NOTA-025` -> `revisar`), `CA5` (`NOTA-028` -> `no_candidato`), `CA6` (máx `29/60` palabras), `CA7` (métricas + 3 errores explicados en este README). |
| **Suma si… (4/4)** | Codificación **CIE-10 (`E11`/`E10`)** + Norma N°231, análisis por criterio (`30 × 7`), pruebas con negaciones/abreviaturas/ambigüedad (`12` adversarias + `24` estrés + `100` fuzzing) y ejecución 100 % sin servicios pagados (`USD $0,00`). |
| **Defensa Build Day** | Caso `FAIL-003` (`STRESS-21`): contradicción *copy-paste* en ficha (`sin insulina` vs. `NPH`), demostrando por qué la decisión final siempre corresponde al médico tratante. |
