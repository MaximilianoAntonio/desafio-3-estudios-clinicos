# Decisiones Técnicas y Uso de IA — Desafío 3 (EST-01)

> Texto estructurado para el campo **«README: decisiones técnicas y uso de IA»** del formulario de entrega del AI Build Day. Todos los datos son 100 % ficticios y el asistente solo propone evidencia; la decisión clínica final siempre corresponde al médico tratante.

---

## 1. Arquitectura elegida, supuestos y modelo de evaluación

Diseñé un servicio REST en **FastAPI** con un pipeline determinista-híbrido de **4 capas desacopladas** (`USD $0,00 / nota` en local, con adaptador opcional `gemini-4-hydrogen` que degrada automáticamente al motor local si no hay API key o falla la red):

1. **Firewall de privacidad pre-inferencia (`src/est01/privacy.py`, `R6` / `CA3`):** Antes de cualquier extracción o envío a un modelo externo, redacta estructuralmente bloques de contacto, nombres, teléfonos, correos y RUT/RUN (tanto con dígito verificador válido como inválido, conforme a `LEEME.txt`, protegiendo palabras como `"exámenes de rutina"` y códigos `PAC-###`). Al final del flujo, `assert_no_pii_leak` audita todo el JSON y el aviso emitido (`10/10` notas con PII ocultadas, `0` fugas).
2. **Motor neuro-simbólico local (`src/est01/engines/local_hybrid.py` + `src/est01/ml_models.py`):**
   - **Por qué elegí esta arquitectura y no otra:** Evalué empíricamente 5 paradigmas sobre las 30 notas etiquetadas (`etiquetas.csv`) con validación cruzada estratificada `5-Fold OOF` sin *data leakage*. La **Regla Simple de palabras clave** obtuvo `U_clin = -1.4000` (perdió `10/10` candidatos al ignorar negaciones y umbrales). El **ML de texto puro (`TF-IDF + LogisticRegression` OOF)** obtuvo `U_clin = -0.8583` (perdió `4/10` candidatos porque con `N=30` no aprende intervalos continuos como `HbA1c ∈ [7.5, 10.0]` ni aritmética de fechas). Un **LLM puro sin verificador** arriesga parafrasear citas (`CA2`) y tiene costo/latencia externa.
   - El **motor neuro-simbólico** separa la evaluación en los 7 criterios (*TrialGPT*, Jin et al., 2024), combina embeddings locales `char_wb (3–5) TF-IDF + TruncatedSVD L2` (tolerantes a typos y ruido OCR), alcance de negación clínica y atribución de sujeto (*NegEx*, Chapman et al., 2001) para separar antecedentes familiares del paciente, solver numérico/temporal respecto de `2026-12-16`, codificación **CIE-10 (`E11`/`E10`)** y decodificación oficial de la **Norma Técnica N°231** (`UTF-8 BOM`, `;`).
3. **Verificador de citas literales y compuerta de abstención selectiva (`src/est01/verifier.py`, `CA1` / `CA2` / `R5`):** Comprueba mecánicamente `cita in nota_original`, exige `cita == ""` en `sin_info`, recorta sub-cláusulas libres de PII cuando un nombre/RUT comparte oración con un hallazgo y deriva a `revisar` ante cualquier dato ausente u outlier (*Selective Classification*, Geifman & El-Yaniv, 2017).
4. **Aviso médico `<= 60` palabras, auditoría `R7` y bandeja del equipo científico (`src/est01/alerts.py`, `api.py`, `remediation.py`):** Emite avisos solo con `PAC-###` (máximo `28/60` palabras) listando criterios cumplidos y faltantes, registra decisiones del médico (`visto`, `acepto_evaluar`, `descarto`) en JSONL append-only, expone `GET /api/datos-faltantes` para el equipo científico (`HU3`) y activa un centinela de anomalías con simulación segura en 1 clic sin modificar la ficha original.

**Métrica justificada (`R8` / `CA7`):** Usé **Utilidad Clínica Asimétrica (`U_clin`)**, que penaliza `-5.0` perder un candidato (`candidato -> no_candidato`), `-2.0` un falso positivo (`no_candidato -> candidato`), `-1.0` decidir sin información y premia `+0.5` / `+0.25` la abstención segura hacia `revisar` (`+1.0` en la diagonal). Resultados sobre las 30 etiquetadas: **Asistente EST-01 `U_clin = +1.0000` (`30/30`, `0/10` candidatos perdidos)** vs. `GBDT + Abstención OOF +0.6000` (`0/10` perdidos) vs. `Regla + Negación -0.1750` (`2/10`) vs. `ML Texto Puro -0.8583` (`4/10`) vs. **Regla Simple `-1.4000` (`10/10` perdidos)**. En las 60 notas oficiales: `20` candidatos, `12` revisar, `28` no candidatos y **`408/408` citas literales exactas (`100 %`)**.

---

## 2. Cómo validé el flujo, los casos límite y los límites del sistema

Validé todo de extremo a extremo con **46 pruebas automatizadas (`pytest`)**, un notebook reproducible (`notebooks/evaluacion_EST01.ipynb`) y despliegue online en vivo (`https://strap-stamp-cache-airfare.trycloudflare.com` + Swagger `/docs`):

- **Criterios oficiales `CA1–CA7`:** verificados contra `etiquetas.csv` y `ejemplos_aceptacion.json` (`NOTA-025` sin HbA1c -> `revisar`, `NOTA-028` con insulina -> `no_candidato`, `10/10` notas PII con `0` fugas).
- **12 notas adversarias (`12/12`):** abreviaturas (`DM2`, `HTA`, `gestante (-)`), antecedentes familiares (`madre con insulina`), DM tipo 1 (`E10`) y RUTs con DV inválido.
- **24 casos de estrés, outliers e inyecciones (`python -m est01.cli stress`):** campos cruzados, Mojibake UTF-8/Latin-1, outliers imposibles (`540 años`, `HbA1c 84 %`, `68 mmol/mol` IFCC, `VFG -25`, fecha `2029` o `1970`), textos fuera de dominio (receta, veterinaria, *Prompt/SQL Injection*, XSS `<img onerror>`), bytes nulos/ANSI/RTL y nota de `25 KB` (`< 250 ms` contra ReDoS).
- **Fuzzing estocástico de 100 mutaciones aleatorias:** `0` caídas, `0` fugas PII, `100 %` citas literales y `0` candidatos perdidos.
- **Límites documentados para la defensa del Build Day (`FAIL-001` a `FAIL-003`):** forcé 3 fallos reales del propio asistente — marca comercial sin genérico (`Toujeo SoloStar`), eufemismo nefrológico (`fístula arteriovenosa / uremia`) y contradicción por *copy-paste* en ficha (`"sin insulina"` en plantilla previa vs. `"se inyecta NPH"` en evolución de hoy, falso positivo). Este último caso demuestra por qué la IA solo propone evidencia y la decisión final siempre corresponde al médico tratante.

---

## 3. Qué herramientas de IA usé, cómo las validé y qué corregí manualmente

Utilicé **Google Antigravity (Gemini)** como asistente de ingeniería para acelerar la estructura modular, las baterías de pruebas adversarias/fuzzing y la consola web accesible de auditoría. Nunca acepté salidas sin validación determinista; mediante auditoría de datos, pruebas y revisión manual detecté y corregí **5 problemas reales**:

1. **Bug de segmentación en decimales (hallado por el fuzzer):** el divisor inicial cortaba oraciones en puntos decimales (`HbA1c: 7.8 %` quedaba como `"HbA1c: 7."`), descartando candidatos válidos. Lo corregí con *lookbehind/lookahead* numérico `(?<=\d)\.(?=\d)` y reforcé el parser de `VFG` ante separadores múltiples (`VFG: ~72`).
2. **Frontera exacta de embarazo (`edad > 50`):** al auditar `etiquetas.csv` (`NOTA-028`) confirmé que a los `50` años exactos el criterio aplica (`no_cumple`, no `no_aplica`) y ajusté la regla estricta a `edad > 50`.
3. **RUTs ficticios con dígito verificador inválido:** desacoplé el firewall PII del algoritmo Módulo 11 conforme a `LEEME.txt` para ocultar RUTs sintéticos sin dañar términos clínicos (`"exámenes de rutina"`).
4. **Citas literales vs. `sin_info` y PII:** impuse `cita == ""` en `sin_info` y recorte por sub-cláusula libre de PII cuando una oración mezcla nombre/RUT con un dato clínico.
5. **UI/UX accesible y bug CSS `[hidden]`:** simplifiqué la consola web con principios de baja saturación visual y contraste WCAG 2.1 AA, añadí un explorador REST en vivo para los 10 endpoints y corregí un bug de especificidad CSS donde `.error-banner { display: flex; }` y `.notice-line` sobreescribían `hidden` mostrando barras vacías (añadiendo `[hidden] { display: none !important; }`, `Cache-Control: no-cache` y cache-busting `?v=...`).
