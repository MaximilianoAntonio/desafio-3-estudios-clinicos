# Desafío 3 · Estudios clínicos: aviso al médico de un posible candidato (EST-01)

Servicio REST, motor de tamizaje neuro-simbólico reproducible y hoja clínica de auditoría de costo operativo cero (`USD $0,00 / nota` por defecto) para evaluar notas clínicas en texto libre frente a los **7 criterios del estudio ficticio EST-01** (Diabetes mellitus tipo 2, `CIE-10: E11`), ocultar datos personales antes de cualquier inferencia (`CA3`), citar evidencia textual literal verificada con cruce interactivo `[I1–E4]` (`CA2`), emitir avisos breves (`<= 60 palabras`, `CA6`) al médico tratante y exportar resultados y decisiones médicas en **estándar HL7 (`HL7 FHIR R4` con códigos `LOINC`, `ServiceRequest` y `Provenance`, además de `HL7 v2.5.1 ORU^R01`)**.

> **Aviso de datos ficticios y autoridad clínica:** Todos los registros del paquete oficial, de la suite adversaria y de las baterías de estrés son 100 % ficticios y tienen fines exclusivamente demostrativos. El asistente **solo propone y muestra evidencia auditable**; nunca contacta al paciente y la decisión clínica final corresponde siempre al médico tratante y al equipo científico del estudio.

- **Demo pública online (Hoja clínica + Explorador REST / HL7):** https://strap-stamp-cache-airfare.trycloudflare.com
- **Documentación interactiva Swagger UI:** https://strap-stamp-cache-airfare.trycloudflare.com/docs
- **Esquema OpenAPI:** https://strap-stamp-cache-airfare.trycloudflare.com/openapi.json
- **Resumen ejecutivo para el formulario de entrega (`< 8.000` caracteres):** ver [DECISIONES_Y_USO_IA.md](DECISIONES_Y_USO_IA.md)

---

## 1. Ejecución rápida reproducible (sin servicios pagados)

### Windows (PowerShell)

```powershell
# 1. Crear entorno virtual e instalar dependencias (compatible Python 3.11–3.14)
python -m venv .venv
.\.venv\Scripts\pip.exe install -r requirements.txt
.\.venv\Scripts\pip.exe install --no-deps -e .

# 2. Evaluación completa (60 notas oficiales, 5 modelos en 30 etiquetadas, curva R5, 12 adversarias y 3 fallos)
.\.venv\Scripts\python.exe -m est01.cli evaluate

# 3. Batería de 24 casos distintos de estrés, outliers, fuera de dominio y fallos reales
.\.venv\Scripts\python.exe -m est01.cli stress

# 4. Exportación interoperable en estándar HL7 (FHIR R4 con LOINC/ServiceRequest/Provenance y HL7 v2.5.1)
.\.venv\Scripts\python.exe -m est01.cli export-hl7 --formato fhir --output data/outputs/export_hl7_fhir_muestra.json
.\.venv\Scripts\python.exe -m est01.cli export-hl7 --formato v2 --output data/outputs/export_hl7_v2_muestra.hl7

# 5. Suite completa de 62 pruebas automatizadas (CA1–CA7, privacidad, HL7/LOINC, medicamentos extra, ChileGen OOD, fuzzing, API y UI)
.\.venv\Scripts\pytest.exe -v

# 6. API REST FastAPI (Swagger en /docs) + hoja clínica accesible en http://127.0.0.1:8000
.\.venv\Scripts\python.exe -m est01.cli serve
```

### Linux / macOS

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pip install --no-deps -e .
python -m est01.cli evaluate
python -m est01.cli stress
python -m est01.cli export-hl7 --formato fhir --output data/outputs/export_hl7_fhir_muestra.json
python -m est01.cli export-hl7 --formato v2 --output data/outputs/export_hl7_v2_muestra.hl7
pytest -v
python -m est01.cli serve
```

### Contenedor Docker (x86_64 y ARM64)

```bash
docker build -t est01-api .
docker run -p 8000:8000 est01-api
```

### Adaptador opcional LLM con respaldo automático

El sistema opera 100 % en local sin llaves externas (`USD $0,00 / nota`). Opcionalmente incluye un adaptador (`src/est01/engines/gemini_adapter.py`) para `google-genai` (`gemini-4-hydrogen`) activable con `--engine gemini` y `GEMINI_API_KEY`, que recibe **únicamente** `texto_sanitizado` (`0` PII), limpia marcadores `[..._OCULTO]` en citas si el LLM los incluyera, registra el costo estimado por nota y degrada automáticamente al motor local (`neuro_simbolico_local_v2`) si la clave no existe o falla la red.

---

## 2. Estructura del repositorio y referencia de la API REST

```text
.
├── README.md                          # Documentación técnica, evaluación, HL7 y matriz de cumplimiento
├── DECISIONES_Y_USO_IA.md             # Respuesta estructurada (Arquitectura, Supuestos, Pruebas, Uso de IA)
├── Dockerfile                         # Imagen Python 3.13 slim lista para despliegue local/cloud/ARM64
├── pyproject.toml / requirements.txt  # Paquete y dependencias limpias multiplataforma (Python 3.11–3.14)
├── data/
│   ├── raw/                           # Paquete oficial intacto (60 notas, 30 etiquetas, Norma N°231)
│   ├── adversarial_notes.csv          # 12 notas adversarias (negaciones, abreviaturas, CIE-10 E10/E11)
│   ├── casos_fallo_asistente.csv      # 3 fallos reales reproducibles para la defensa del Build Day
│   ├── casos_estres_y_fallos_24.csv   # 24 casos de estrés, outliers, inyecciones, XSS y fallos reales
│   ├── chilegen_ood_30.json           # Cohorte OOD de 30 casos sintéticos MINSAL (generados con ChileGen Clínico)
│   └── outputs/                       # tabla_resultados.csv, metricas.json, evaluacion_60_notas.json, muestras HL7
├── notebooks/
│   └── evaluacion_EST01.ipynb         # Notebook ejecutado con 3 gráficos SVG vectoriales y análisis de errores
├── src/est01/
│   ├── privacy.py                     # Firewall PII pre-inferencia (RUN, IPA/IPE Fonasa, adjuntos, lista blanca MINSAL) + guardia post-salida
│   ├── n231.py                        # Decodificador oficial Norma Técnica N°231 + CIE-10 (E11/E10)
│   ├── ml_models.py                   # Embeddings locales char_wb TF-IDF + TruncatedSVD, baselines ML y curva R5
│   ├── engines/local_hybrid.py        # Motor neuro-simbólico (NegEx, umbrales, fechas chilenas, obstetricia, lactantes, outliers)
│   ├── engines/gemini_adapter.py      # Adaptador LLM opcional sobre texto sanitizado con fallback
│   ├── medications.py                 # Extractor complementario de medicamentos activos (extra informativo con cita CA2 y 0 PII)
│   ├── verifier.py                    # Verificador literal de citas (CA2) y compuerta conservadora (CA1)
│   ├── alerts.py                      # Avisos <= 60 palabras solo PAC-### y auditoría JSONL sanitizada (CA6/R7)
│   ├── hl7_export.py                  # Exportación HL7 FHIR R4 (LOINC, ServiceRequest HU3, Provenance) y HL7 v2.5.1
│   ├── remediation.py                 # Centinela de anomalías y simulaciones seguras en 1 clic
│   ├── baseline.py / evaluation.py    # Regla simple, ablaciones, U_clin, curva abstención R5 e IC 95 % bootstrap
│   ├── pipeline.py / cli.py / api.py  # Orquestador, CLI y API FastAPI con 14 endpoints
│   └── static/                        # Hoja clínica WCAG 2.1 AA (unslop), evidencia [I1–E4] + medicamentos extra en hover/clic
└── tests/                             # 62 pruebas automatizadas (CA1–CA7, PII, HL7/LOINC, medicamentos, ChileGen OOD, fuzzing, API)
```

### Catálogo de endpoints REST (`FastAPI` · Swagger `/docs` · ReDoc `/redoc`)

| Método | Ruta | Propósito |
| :--- | :--- | :--- |
| `GET` | `/api/health` | Estado del servicio, fecha de referencia (`2026-12-16`), motor activo y costo (`USD $0,00`) |
| `POST` | `/api/evaluar-nota` | Tamiza una nota libre (firewall PII, 7 criterios con citas literales, aviso `<= 60` palabras) |
| `GET` | `/api/notas` | Lista y tamiza las 60 notas oficiales con comparación contra la regla simple |
| `GET` | `/api/datos-faltantes` | Bandeja del Equipo Científico (`HU3`): criterios en `sin_info` con código **LOINC** y recurso **FHIR `ServiceRequest`** |
| `GET` | `/api/evaluacion` | Benchmark cuantitativo `U_clin` de los 5 modelos, **curva empírica de abstención `R5`** y garantías `CA1–CA6` |
| `GET` | `/api/adversarias` | Evalúa las 12 notas adversarias (negaciones, abreviaturas, CIE-10 `E10`/`E11`) |
| `GET` | `/api/casos-estres` | Evalúa la batería de 24 casos de estrés, outliers, fuera de dominio y fallos reales |
| `GET` | `/api/chilegen-estres` | Evalúa la cohorte OOD de 30 casos sintéticos MINSAL/CL-Core generados con `ChileGen Clínico` |
| `GET` | `/api/fallos-documentados` | Retorna los 3 fallos reales documentados del asistente para la defensa |
| `POST` | `/api/alertas/{nota_id}/decision` | Registra la decisión auditable del médico tratante (`visto`, `acepto_evaluar`, `descarto`) con sanitización PII |
| `GET` | `/api/alertas/historial` | Consulta el registro histórico append-only (JSONL) de decisiones médicas (`R7`) |
| `GET` | `/api/exportar/hl7/{nota_id}` | Exporta la nota y la decisión médica tomada en estándar **HL7 FHIR R4** (`?formato=fhir`) o **HL7 v2.5.1** (`?formato=v2`) |
| `POST` | `/api/exportar/hl7` | Tamiza una nota libre y la exporta en **HL7 FHIR R4** o **HL7 v2.5.1** con `0` PII y constancia de decisión |
| `GET` | `/api/exportar/hl7` | Exporta la cohorte oficial de 60 notas en **HL7 FHIR R4** (`Bundle`) o **HL7 v2.5.1** batch |

Ejemplos de consumo directo:

```bash
# Tamizar una nota libre con firewall PII
curl -s -X POST "https://strap-stamp-cache-airfare.trycloudflare.com/api/evaluar-nota" \
  -H "Content-Type: application/json" \
  -d '{"paciente_id":"PAC-988","sexo_biologico_codigo":"1","medico_id":"MED-01","motor":"local","texto":"Paciente Carlos Fuentes, RUT 18.456.789-0, hombre de 54 años. DM2 de 5 años de evolución. HbA1c 8,2 %. VFG 76 mL/min. No usa insulina. No participa en otros estudios clínicos."}'

# Exportar NOTA-025 (CA4 sin HbA1c -> ServiceRequest LOINC 4548-4 + Provenance R7) en HL7 FHIR R4 y HL7 v2.5.1
curl -s "https://strap-stamp-cache-airfare.trycloudflare.com/api/exportar/hl7/NOTA-025?formato=fhir"
curl -s "https://strap-stamp-cache-airfare.trycloudflare.com/api/exportar/hl7/NOTA-003?formato=v2"
```

---

## 3. Arquitectura elegida, modelo local de extracción, interoperabilidad HL7 y diseño `unslop`

```text
Nota cruda ──▶ [0. Firewall PII Pre-Inferencia] ──▶ texto_sanitizado (0 PII)
                       │                                      │
                       ▼ (solo offsets en memoria)            ▼
               [2. Verificador de Spans Literales] ◀── [1. Motor Neuro-Simbólico Local]
               - cita in nota_original (CA2)           - Embeddings char_wb (3–5) TF-IDF
               - 0 solapamiento con PII (CA3)            + TruncatedSVD L2 (typos/OCR)
               - Compuerta de Abstención Selectiva     - NegEx clínico + atribución sujeto
                 (R4, R5, CA1)                         - Solver numérico/fechas + CIE-10
                       │                               - Adaptador Gemini opcional + fallback
                       ▼
               [3. Aviso <= 60 palabras (CA6) + Auditoría JSONL (R7) + Exportación HL7 (FHIR R4 / v2.5.1 + LOINC) + Centinela]
```

### Cómo funciona exactamente el modelo local de extracción (sin LLM externo por defecto)

El motor por defecto (`neuro_simbolico_local_v2`) **corre 100 % en local en Python + `scikit-learn` + `numpy`**, sin GPU ni llamadas a APIs pagadas (`USD $0,00 / nota`). No es un *wrapper* de un LLM externo ni una lista ingenua de expresiones regulares: es una **arquitectura híbrida neuro-simbólica** que desacopla la comprensión tolerante a ruido de la aritmética clínica y la verificación literal en 4 etapas internas (`src/est01/ml_models.py`, `src/est01/engines/local_hybrid.py`, `src/est01/verifier.py`):

1. **Segmentación no destructiva con doble vista (`SentenceSpan`):** Divide la nota en oraciones con *lookbehind/lookahead* numérico (`(?<=\d)\.(?=\d)`) para no cortar decimales (`HbA1c: 7.8 %`). Conserva intactos los punteros exactos `raw_text[start_char:end_char]` (requisito de literalidad `CA2`) y genera en paralelo una vista normalizada `NFKC` (repara Mojibake UTF-8/Latin-1, limpia bytes de control/ANSI/RTL y normaliza dígitos Unicode) usada solo para matching.
2. **Modelo local de Embeddings Semánticos (`SemanticClinicalRetriever`, `scikit-learn`):**
   - Indexa un banco de **17 prototipos clínicos en español** etiquetados por `(criterio, polaridad)` (p. ej. `insulina:neg`, `insulina:pos`, `embarazo:neg`, `embarazo:pos`, `hba1c:present`, `renal:vfg`, `renal:severe`, `otro_estudio:past`).
   - Vectoriza sub-palabras con **`TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True)`** y las proyecta a un espacio semántico latente denso mediante **Descomposición en Valores Singulares Truncada (`TruncatedSVD` / LSA, `random_state=42`) + normalización `L2`**.
   - Para cada oración calcula un puntaje híbrido de similitud coseno `S(s, p) = 0,5 · cos_SVD(s, p) + 0,5 · cos_TFIDF(s, p)` (cacheado con `@lru_cache(maxsize=2048)`). Gracias a los n-gramas de caracteres y a la proyección latente, cuando una nota contiene errores severos de digitación u OCR (`"diavetes melitus"`, `"hemoglovina glicocilada"`, `"insulna"`, `"embaraso"`, `"partisipa"`), el modelo identifica el criterio y la polaridad correctos devolviendo intacta la subcadena literal de `raw_text`.
3. **Solver simbólico clínico (`NegEx` + sujeto + aritmética + fraseología chilena):** Sobre las oraciones candidatas aplica alcance de negación clínica pre/post-término (*NegEx*, Chapman et al., 2001: `"no usa insulina"`, `"gestante (-)"`), separa antecedentes familiares (`"madre con insulina glargina"`) del paciente, evalúa intervalos numéricos exactos (`edad ∈ [40, 75]`, `HbA1c ∈ [7,5 %, 10,0 %]`, `VFG < 30`) y ventanas temporales contra `2026-12-16` incluyendo fraseología habitual en fichas chilenas (`"DM2 de 6 años de evolución"`, `"diagnosticada el 2020"`, fechas `DD/MM/YYYY` y `YYYY-MM-DD`, protegiendo `edad` contra `"de X años de evolución"`), valida plausibilidad fisiológica/cronológica (outliers como `540 años`, `84 %`, `68 mmol/mol`) y codifica **CIE-10 (`E11`/`E10`)** + **Norma Técnica N°231**.
4. **Modelos supervisados locales de contraste y Abstención Selectiva (`5-Fold Stratified Out-of-Fold`, `0` data leakage):**
   - **ML Texto Puro:** `FeatureUnion(word 1–2 + char_wb 3–5 TF-IDF) + LogisticRegression(class_weight="balanced")` ajustado estrictamente dentro de cada fold (`U_clin = -0.8583`).
   - **ML Tabular con Clasificación Selectiva:** `GradientBoostingClassifier(n_estimators=60, max_depth=3, learning_rate=0.08)` con compuerta de abstención `max_c P(y=c|x) < tau -> "revisar"` (Geifman & El-Yaniv, *NeurIPS*, 2017), logrando `U_clin = +0.6000` y `0/10` candidatos perdidos en $\tau = 0,65$, junto con la curva completa $\tau \in [0.40, 0.92]$.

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
- **Interoperabilidad real (`LOINC` + `CIE-10` + `Norma N°231`):** `Patient` / `PID` transportan el código `PAC-###` con `tipo_identificador = 7` y `sexo_biologico` oficial; `Condition` / `DG1` codifican el diagnóstico en **CIE-10 (`E11`/`E10`)**; los 7 criterios viajan como `Observation` / `OBX` codificados en **LOINC** (`4548-4` HbA1c, `62238-1` VFG CKD-EPI, `2106-3` beta-hCG, `30525-0` edad, `10160-0` medicamentos, `11348-0` antecedentes, `11329-0` historia general) con sus **citas literales verificadas (`CA2`)**; y cada criterio `sin_info` genera automáticamente un recurso **`ServiceRequest` HL7 FHIR R4** (y segmento `OBX` `SOLICITUD_HU3_*` en HL7 v2) dirigido exclusivamente al médico tratante (`HU3`, sin contactar al paciente `R7`).
- **Trazabilidad explícita de la decisión tomada (`R7`):** Cada exportación consulta el historial de auditoría y registra de forma explícita en `Provenance` + `ResearchSubject.status` (`FHIR R4`) y en `OBX|10|TX|DECISION_MEDICA` (`HL7 v2.5.1`) que **se tomó la decisión médica** (`acepto_evaluar`, `visto`, `descarto`, quién la tomó y cuándo) o que permanece `pendiente`, dejando constancia de que la decisión final siempre corresponde a las personas.
- **Privacidad garantizada (`CA3`):** Todo artefacto HL7 pasa por `assert_no_pii_leak()` antes de emitirse (`0` nombres, teléfonos, correos ni RUT; muestras reproducibles en `data/outputs/export_hl7_fhir_muestra.json` y `data/outputs/export_hl7_v2_muestra.hl7`).

### Interfaz de auditoría clínica (`unslop` · WCAG 2.1 AA)
La consola (`src/est01/static/`) sigue la dirección *Hoja Clínica & Instrumento* (`IBM Plex Sans` + `IBM Plex Mono`, rampa neutra papel médico `#F7F7F5`/`#FFFFFF`, un único acento clínico `#0F766E`, grilla estricta `4 px` y cero púrpura/violeta de plantillas IA):
- **Evidencia bidireccional instantánea (`[I1–E4]`):** todas las citas literales verificadas se subrayan en la hoja clínica con etiquetas `I1–I3` / `E1–E4`; **pasar el mouse (*hover*) o hacer clic** sobre cualquier criterio del panel derecho resalta de inmediato la frase exacta detectada en el texto (y viceversa), mostrando además el código `LOINC` y el rango de caracteres `chars start–end` (`CA2`).
- **Conciliación farmacológica complementaria (`medicamentos_detectados` — extra informativo):** `src/est01/medications.py` extrae todos los fármacos activos que toma el paciente (con dosis/esquema, cita literal verificada `CA2` y `0` PII `CA3`), descartando negaciones (`"Sin insulina"`, `"No usa insulina"`), antecedentes familiares y esquemas transitorios suspendidos al alta. Se muestra en un bloque separado (**Extra · fuera de criterios EST-01**) tanto en la consola (con resaltado `MED` al pasar el mouse) como en *Nota libre*, sin modificar jamás los 7 criterios oficiales, el resultado ni el límite de 60 palabras del aviso.
- **Sello de decisión + Exportación HL7 en vivo:** al pulsar `Visto`, `Aceptar evaluar` o `Descartar`, el sello de decisión y el panel `Exportar HL7` (`FHIR R4` / `HL7 v2.5.1`) se actualizan en vivo y permiten descarga directa (`.fhir.json` / `.hl7`).

---

## 4. Resguardos de privacidad desde el diseño (`R6` · `CA3`)

Implementados en `src/est01/privacy.py` y verificados por `tests/test_privacy_firewall.py`, `tests/test_hl7_export.py` y `tests/test_criterios_aceptacion.py`:
- **Redacción pre-inferencia con desglose `por_tipo` y lista blanca clínica:** Antes de cualquier extracción o llamada a un LLM externo, se ocultan bloques `Datos de contacto:`, nombres propios tras encabezados clínicos, correos electrónicos, teléfonos chilenos e internacionales y RUT/RUN (con o sin puntos/guion y **con dígito verificador válido o inválido**, ya que `LEEME.txt` advierte que los RUT ficticios son sintéticos). La lista blanca clínica ampliada evita falsos positivos sobre diagnósticos capitalizados (`"Síndrome Metabólico"`, `"Insuficiencia Cardíaca"`, `"Nefropatía Diabética"`, `"Hígado Graso"`, `"exámenes de rutina"`) y preserva códigos `PAC-###`.
- **Compatibilidad simultánea `CA2` + `CA3`:** Cuando un dato personal comparte oración con un hallazgo clínico (por ejemplo `"Paciente Juan Pérez, RUT 12.345.678-0, hombre de 62 años."`), el extractor recorta la sub-cláusula clínica libre de PII (`"hombre de 62 años."`), asegurando a la vez que la cita aparezca literalmente en la nota original (`CA2`) y que tenga `0` solapamiento de caracteres con los spans PII (`CA3`).
- **Guardia post-inferencia (`assert_no_pii_leak`) y auditoría sanitizada:** Toda respuesta JSON, aviso médico, comentario registrado en `audit_medico.jsonl`, simulación y archivo **HL7 FHIR R4 / HL7 v2.5.1** se valida antes de emitirse. Resultado verificado: **`10 / 10` notas con PII ocultadas, `0` fugas**.

---

## 5. Métrica justificada (`U_clin`), curva de abstención `R5` y análisis por criterio (`R8` · `CA7`)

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

### Curva empírica Cobertura vs. Utilidad Clínica (`R5` / `CA1`)
Expuesta en `GET /api/evaluacion` (`curva_abstencion_selectiva`), visualizada en el gráfico SVG principal de la pestaña *Equipo científico* y graficada como 3er SVG embebido en `notebooks/evaluacion_EST01.ipynb`: al variar el umbral de confianza $\tau \in [0.40, 0.92]$ sobre el GBDT 5-Fold OOF, la abstención selectiva hacia `revisar` elimina la pérdida de candidatos reales (`CA1 = 0/10`), mientras el **Asistente Neuro-Simbólico EST-01** alcanza el óptimo exacto (`20 %` derivado a revisar —las 6 notas con datos faltantes—, `80 %` cobertura decidida, `U_clin = +1.0000` y `0/10` candidatos perdidos).

### Análisis de errores por los 7 criterios (`30 × 7 = 210` evaluaciones) y códigos `LOINC`

| Criterio | Código `LOINC` | Asistente EST-01 | Regla + Negación Básica | Regla Simple (Keywords) |
| :--- | :---: | :---: | :---: | :---: |
| `edad` (`40–75` años) | `30525-0` | **100.0 %** (`30/30`) | `90.0 %` (`27/30`) | `90.0 %` (`27/30`) |
| `diagnostico` (`DM2 >= 1a`, `CIE-10 E11`) | `11348-0` | **100.0 %** (`30/30`) | `90.0 %` (`27/30`) | `90.0 %` (`27/30`) |
| `hba1c` (`7,5 % – 10,0 %`) | `4548-4` | **100.0 %** (`30/30`) | `93.3 %` (`28/30`) | `93.3 %` (`28/30`) |
| `embarazo` (excl. / `no_aplica` si hombre o `> 50`) | `2106-3` | **100.0 %** (`30/30`) | `66.7 %` (`20/30`) | `3.3 %` (`1/30`) |
| `renal` (`VFG < 30 mL/min` / ERC grave) | `62238-1` | **100.0 %** (`30/30`) | `93.3 %` (`28/30`) | `93.3 %` (`28/30`) |
| `insulina` (excl.) | `10160-0` | **100.0 %** (`30/30`) | `100.0 %` (`30/30`) | `10.0 %` (`3/30`) |
| `otro_estudio` (`< 6` meses) | `11329-0` | **100.0 %** (`30/30`) | `93.3 %` (`28/30`) | `10.0 %` (`3/30`) |

### Garantías verificadas sobre las 60 notas oficiales (`data/outputs/tabla_resultados.csv`)
- **Distribución:** `20` posibles candidatos, `12` revisar (`2` diagnóstico, `2` HbA1c, `2` embarazo, `2` renal, `2` insulina, `2` otro estudio), `28` no candidatos.
- **Citas literales (`CA2`):** `408 / 408` (`100.0 %`) verificadas como subcadena exacta en su nota original (`nota[start_char:end_char] == cita`) y `cita == ""` en todos los `sin_info`.
- **Privacidad (`CA3`):** `10 / 10` notas con PII ocultadas, `0` fugas en API, auditoría y exportaciones HL7.
- **Avisos médicos (`CA6` / `R7`):** máximo `29` palabras (límite `60`), `100 %` con `PAC-###`, redacción inequívoca (`"sin embarazo"`, `"sin insulina"`, `"sin otro estudio"`), criterios cumplidos/faltantes explícitos y `0` PII.

---

## 6. Casos límite, 3 errores explicados (`CA7`) y Defensa del Build Day

### Tres errores explicados sobre `etiquetas.csv` (`CA7`)
- **Error 1 (`NOTA-035`, `PAC-335`) — Negación y ventana temporal de 6 meses:** `"No usa insulina. Participó en un estudio que terminó en enero de 2025."` La **Regla Simple** detecta `"insulina"` y `"estudio"` y descarta a un candidato real (`CA1` roto); incluso con negación básica, no calcula que enero de 2025 excede la ventana de 6 meses respecto del `16-12-2026`.
- **Error 2 (`NOTA-009` y `NOTA-047`) — Umbrales numéricos implícitos:** En `NOTA-009` (`HbA1c 6,8 %`), las palabras clave y el ML de texto puro ven `"HbA1c"` sin evaluar `6.8 < 7.5`. En `NOTA-047` (`VFG estimada 28 mL/min`), el texto jamás escribe `"insuficiencia renal"`, omitiendo una exclusión crítica.
- **Error 3 (`NOTA-017`, `PAC-317`) — Omisión dependiente del perfil demográfico:** Mujer de `42 años` (`<= 50`) sin mención de embarazo; asumir silencio como `"no embarazada"` arriesga reclutar a una paciente gestante en lugar de derivar a `revisar`.

### Suite adversaria, 24 casos de estrés, prueba OOD con `ChileGen Clínico`, fuzzing y centinela de anomalías
- **12 notas adversarias (`data/adversarial_notes.csv`, `12/12`):** abreviaturas (`DM2`, `HTA`, `c/12h`), negaciones (`gestante (-)`, `niega uso de insulina`), antecedentes familiares vs. paciente, DM tipo 1 (`CIE-10: E10`), RUTs con DV inválido y fechas límite.
- **24 casos de estrés y fallos (`data/casos_estres_y_fallos_24.csv`, `python -m est01.cli stress`):** campos cruzados, notas truncadas, Mojibake UTF-8/Latin-1, outliers fisiológicos/cronológicos (`540 años`, `HbA1c 84 %`, `68 mmol/mol` IFCC, `VFG -25`, fecha futura `2029` o previa al nacimiento `1970`), textos fuera de dominio (receta, veterinaria, *Prompt/SQL Injection*, XSS `<img onerror>`), bytes nulos/ANSI/RTL, nota masiva de `25 KB` (`< 250 ms` contra ReDoS) y **6 fallos reales del modelo**.
- **Prueba de estrés fuera de distribución (OOD) y validación cruzada HL7 con proyecto autónomo previo (`ChileGen Clínico`):** sometimos `EST-01` a `120` episodios hospitalarios sintéticos generados con nuestro motor previo `ChileGen Clínico` (estándares MINSAL, RUN Módulo 11, identificadores provisorios `IPA`/`IPE`, Ley 21.120 `Nombre Social`, Fonasa/Isapre, 11 arquetipos clínicos) y congelamos una cohorte reproducible de **30 casos (`data/chilegen_ood_30.json`, `GET /api/chilegen-estres`, pestaña `ChileGen 30`)** sin requerir Node.js para ejecutar `pytest`. Esta prueba OOD permitió descubrir y corregir **4 casos borde reales del ecosistema chileno**: (1) identificadores provisorios Fonasa `IPA`/`IPE` de 9 dígitos y `runLimpio` incrustado en nombres de PDF (`_194596537.pdf`); (2) colisiones *fail-closed* de glosas MINSAL/aseguradoras en *Title Case* (`Isapre Cruz Blanca`, `Isapre Consalud`, `Fonasa`, `Virus Respiratorio Sincicial`), resueltas con lista blanca MINSAL y barrido residual de tokens de nombres confirmados (`17 -> 0` bloqueos, `83 -> 0` fugas); (3) jerga obstétrica hospitalaria (`Preeclampsia severa`, `CIE-10 O14.1`, `Gestante`); y (4) lactantes de `0 años` / meses de vida (`no_cumple`). Además, al validar nuestros bundles HL7 con el validador `CL-Core` de `ChileGen`, se verificaron **19 reglas FHIR R4** y **16 reglas HL7 v2.5.1**; los únicos rechazos fueron `PAC-303` sin RUN Módulo 11 y ausencia de `Patient.name`, confirmando de forma independiente que nuestra seudonimización `R6/CA3` elimina la identidad civil real antes de exportar.
- **Fuzzing estocástico (`100` mutaciones aleatorias):** `0` caídas, `0` fugas PII, `100 %` citas literales y `0` candidatos perdidos.
- **Centinela de anomalías (`src/est01/remediation.py`):** alerta clínica sobria ante outliers, unidades IFCC o patrones de riesgo y ofrece una **simulación segura en 1 clic** (sin modificar jamás la ficha original).

### Tres casos reales donde el propio asistente se equivoca (`data/casos_fallo_asistente.csv`) — Defensa Build Day
1. **`FAIL-001` (Marca comercial pura):** `"Toujeo SoloStar 24 unidades subcutáneas cada noche"`. Un clínico identifica insulina glargina U300 (`no_candidato`); el asistente marca `insulina = sin_info` (`revisar`). Fallo conservador seguro, pero discrepante de la verdad clínica.
2. **`FAIL-002` (Inferencia fisiopatológica indirecta):** `"confección de fístula arteriovenosa radiocefálica la próxima semana por uremia avanzada"` implica ERC terminal (`no_candidato`) sin escribir `VFG`, `ERC` ni `diálisis`; el asistente clasifica `renal = sin_info` (`revisar`).
3. **`FAIL-003` (Contradicción por *copy-paste* en ficha electrónica — caso principal de defensa):** `"Plantilla medicamentos previos: sin insulina. Evolución de hoy: paciente confiesa que desde hace 3 semanas se inyecta NPH prestada por su hermana cada mañana"`. El asistente se ancla en `"sin insulina"` y emite un **falso positivo (`candidato`)** frente a la verdad clínica `no_candidato`. Esto demuestra por qué **la decisión final nunca debe ser de la IA**: la ficha clínica real arrastra *copy-forward / note bloat* y solo el médico tratante puede reconciliar la historia cara a cara con el paciente.

---

## 7. Costo, límites conocidos y fuera de alcance

- **Costo operativo:** `USD $0.0000 / nota` en el motor local por defecto (latencia media `~20 ms/nota` en frío con SVD; `< 1 ms` con caché). Con el adaptador opcional `gemini-4-hydrogen` (`~450` tokens entrada + `~220` salida), el costo estimado es `~USD $0.00033 / nota` (`~USD $0.02` por las 60 notas).
- **Límites conocidos:** dependencia de que la ficha no contenga contradicciones pragmáticas sin fecha por sección (`FAIL-003`), marcas comerciales sin principio activo fuera de catálogo ISP/CENABAST (`FAIL-001`), diagnósticos implícitos por procedimientos (`FAIL-002`) o valores escritos íntegramente en palabras (`"ocho coma tres"`).
- **Fuera de alcance respetado:** sin entrenamiento con datos reales de pacientes, sin contacto automático al paciente, sin login real ni interfaz multipágina elaborada (se entregó una hoja clínica sobria en HTML/CSS/JS puro enfocada en auditar la API, exportar HL7 y cumplir WCAG 2.1 AA).

---

## 8. Cómo se usó y validó la IA en el desarrollo

- **Herramienta utilizada:** **Google Antigravity (Gemini)** como asistente de ingeniería para estructurar módulos, construir suites adversarias/fuzzing, implementar el exportador HL7/LOINC y pulir la consola accesible (`unslop`) y el notebook SVG.
- **Cómo se validó y qué se corrigió manualmente (7 fallos reales detectados y corregidos):**
  1. **Bug de segmentación en decimales detectado por el fuzzer de 100 mutaciones:** el divisor inicial de oraciones cortaba sobre puntos decimales (`HbA1c: 7.8 %` quedaba como `"HbA1c: 7."` y descartaba candidatos válidos). Se corrigió con *lookbehind/lookahead* `(?<=\d)\.(?=\d)` y se amplió el patrón de `VFG` ante separadores múltiples (`VFG: ~72`).
  2. **Frontera exacta de edad en embarazo (`NOTA-028`):** al auditar `etiquetas.csv` se verificó que `"más de 50 años"` es estricto (`edad > 50`); a los `50` años exactos el criterio se evalúa (`no_cumple` si es negativo, no `no_aplica`).
  3. **RUTs ficticios con DV inválido y falsos positivos médicos (`LEEME.txt`):** se desacopló `privacy.py` de la validación Módulo 11 y se amplió la lista blanca clínica para no redactar términos médicos capitalizados (`"Síndrome Metabólico"`, `"Insuficiencia Cardíaca"`, `"exámenes de rutina"`).
  4. **Interacción `CA2` + `CA3` y desglose `por_tipo`:** se forzó `cita == ""` en `sin_info`, recorte por sub-cláusula libre de PII y cálculo de `por_tipo` en `PiiSummary` (corrigiendo paréntesis vacíos en el banner PII de la consola).
  5. **Calibración del retriever semántico SVD y optimización de latencia (`2353 ms -> < 50 ms`):** el dígito `"2"` de `"2026"` disparaba un falso positivo con `"diabetes tipo 2"`, y en `25 KB` la proyección SVD repetida tardaba `2353 ms`. Se calibró `min_score = 0.58` con ancla morfológica y se añadió `@lru_cache(maxsize=2048)`, bajando a `< 50 ms` con `100 %` de precisión.
  6. **Fraseología clínica chilena y claridad del aviso médico:** se protegió la extracción de edad contra expresiones previas como `"DM2 de 6 años de evolución"` (evitando falsos descartes `CA1`), se soportaron `"diagnosticada el 2020"` y fechas `DD/MM/YYYY`, y se corrigió `"embarazo"` por `"sin embarazo"` en avisos de mujeres elegibles `<= 50` años.
  7. **Reproducibilidad multiplataforma y ergonomía de revisión:** se reemplazó el `pip freeze` rígido en `requirements.txt` por dependencias limpias compatibles con Python `3.11–3.14` (Windows, Linux y macOS), se eliminó el violeta IA en la UI (`unslop`) y se restauró el resaltado instantáneo al pasar el mouse (*hover*) entre criterios y texto clínico.

---

## 9. Matriz de cumplimiento oficial (`Problema 3 · EST-01`)

| Requisito oficial | Evidencia verificada |
| :--- | :--- |
| **Quién lo usa (3 roles)** | **Médico tratante** (filtro `MED-##`, aviso `<= 60` palabras, evidencia `[I1–E4]` en hover/clic, registro `R7` y exportación HL7), **Equipo científico** (`/api/datos-faltantes` con `LOINC`/`ServiceRequest`, métricas `U_clin`, curva `R5`, análisis por criterio), **Responsable de privacidad** (firewall pre-inferencia, desglose `por_tipo`, `0` fugas). |
| **Historias de usuario (5/5)** | Aviso con evidencia (`alerts.py`), 7 criterios con cita literal (`local_hybrid.py`, `verifier.py`), bandeja de criterios no verificados con órdenes `LOINC` / `ServiceRequest` (`/api/datos-faltantes`), ocultamiento PII (`privacy.py`) y evaluación cuantitativa con 3 gráficos SVG (`evaluation.py`, `evaluacion_EST01.ipynb`). |
| **Reglas `R1`–`R8`** | `R1` (7 criterios + `CIE-10 E11`), `R2`–`R3` (`408/408` citas literales), `R4`–`R5` (abstención a `revisar`, curva `R5`, `0/10` perdidos), `R6` (PII oculto pre-inferencia en API, auditoría y HL7), `R7` (aviso `<= 60` palabras solo `PAC-###`, auditoría JSONL y `Provenance`/`OBX-DECISION_MEDICA` en HL7), `R8` (`U_clin` vs. Regla Simple + costo). |
| **Criterios `CA1`–`CA7`** | Verificados en `tests/test_criterios_aceptacion.py` (62 tests totales): `CA1` (`0/10` perdidos), `CA2` (`408/408` literales), `CA3` (`10/10` notas PII ocultas + `30/30` casos `ChileGen OOD`, `0` fugas), `CA4` (`NOTA-025` -> `revisar` + `ServiceRequest LOINC 4548-4`), `CA5` (`NOTA-028` -> `no_candidato`), `CA6` (máx `29/60` palabras), `CA7` (métricas + 3 errores explicados en este README). |
| **Suma si… + Interoperabilidad** | Codificación **CIE-10 (`E11`/`E10`)** + **Norma N°231** + **LOINC** + **HL7 FHIR R4 / HL7 v2.5.1**, conciliación farmacológica complementaria (`medicamentos_detectados`), análisis por criterio (`30 × 7`), pruebas con negaciones/abreviaturas/OOD (`12` adversarias + `24` estrés + `30` `ChileGen` OOD + `100` fuzzing) y ejecución 100 % sin servicios pagados (`USD $0,00`). |
| **Defensa Build Day** | Caso `FAIL-003` (`STRESS-21`): contradicción *copy-paste* en ficha (`sin insulina` vs. `NPH`), demostrando por qué la decisión final siempre corresponde al médico tratante. |
