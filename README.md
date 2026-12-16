# Desafío 3 · Estudios clínicos: aviso al médico de un posible candidato (EST-01)

Asistente clínico reproducible, auditable y sin costo de ejecución (`USD $0,00 / nota` por defecto) para tamizar notas clínicas frente a los 7 criterios del estudio ficticio **EST-01** (Diabetes mellitus tipo 2, `CIE-10: E11`), ocultar datos personales antes de cualquier inferencia, citar evidencia textual literal verificada y emitir avisos breves (`<= 60 palabras`) al médico tratante.

> **Aviso de datos ficticios y autoridad clínica:** Todos los registros del paquete, de la suite adversaria y de los fallos documentados son 100 % ficticios. El asistente **solo propone y muestra evidencia**; la decisión clínica final corresponde siempre al médico tratante y al equipo científico del estudio.

---

## Ejecución rápida en 1 comando (sin servicios pagados)

```powershell
# 1. Crear entorno virtual e instalar dependencias
python -m venv .venv
.\.venv\Scripts\pip.exe install -r requirements.txt
.\.venv\Scripts\pip.exe install --no-deps -e .

# 2. Evaluación completa (60 notas oficiales + 5 modelos sobre 30 etiquetadas + 12 adversarias + 3 fallos)
.\.venv\Scripts\python.exe -m est01.cli evaluate

# 3. Suite de pruebas automatizadas (CA1–CA7, PII, 24 casos de estrés/fallos, fuzzing 100 mutaciones y API)
.\.venv\Scripts\pytest.exe -v

# 3b. Tabla directa de los 24 casos diferentes de estrés, outliers, fuera de dominio y fallos reales
.\.venv\Scripts\python.exe -m est01.cli stress

# 4. API FastAPI (Swagger en /docs, OpenAPI en /openapi.json) + consola accesible en http://127.0.0.1:8000
.\.venv\Scripts\python.exe -m est01.cli serve
```

Entregables adicionales incluidos:
- **Demo pública online desplegada (consola + API REST + Swagger):** `https://strap-stamp-cache-airfare.trycloudflare.com` (Swagger UI en `/docs`, esquema en `/openapi.json`)
- **Notebook ejecutable con análisis paso a paso:** `notebooks/evaluacion_EST01.ipynb`
- **Tabla de resultados de las 60 notas:** `data/outputs/tabla_resultados.csv` y `data/outputs/evaluacion_60_notas.json`
- **Contenedor listo para despliegue:** `Dockerfile` (`docker build -t est01 . && docker run -p 8000:8000 est01`)
- **Adaptador opcional LLM (`google-genai`, `gemini-4-hydrogen`):** activar con `--engine gemini` y `GEMINI_API_KEY`; si no existe clave o falla la red, degrada automáticamente al motor local costo-cero.

---

## 1. Arquitectura elegida, justificación frente a alternativas y diseño de ML/IA

```text
Nota cruda ──▶ [0. Firewall PII Pre-Inferencia] ──▶ texto_sanitizado (0 PII)
                       │                                      │
                       ▼ (solo offsets en memoria)            ▼
               [2. Verificador de Spans Literales] ◀── [1. Motor Neuro-Simbólico]
               - cita in nota_original (CA2)           - Embeddings char_wb (3-5) TF-IDF
               - 0 solapamiento con PII (CA3)            + TruncatedSVD L2 (typos/ruido)
               - Compuerta de Abstención Selectiva     - NegEx clínico + solver temporal/numérico
                 (R4, R5, CA1)                         - CIE-10 (E11/E10) + Norma N°231
                       │                               - Adaptador Gemini opcional con fallback
                       ▼
               [3. Aviso Médico <= 60 palabras (CA6) + Registro Auditable JSONL (R7)]
```

### Por qué esta arquitectura y no otra (fundamentación técnica e internacional)
Se evaluaron empíricamente **5 paradigmas** sobre las 30 notas etiquetadas (`etiquetas.csv`), evitando cualquier fuga de datos (*data leakage*) en validación cruzada estratificada:

1. **Por qué se descartaron reglas simples de palabras clave (`U_clin = -1.4000`):** Carecen de alcance de negación (`"Sin insulina"`, `"No participa..."`), de aritmética de umbrales (`HbA1c 6,8 %`, `VFG 28 mL/min`) y de resiliencia a errores de digitación.
2. **Por qué se descartó ML estadístico *end-to-end* de texto puro (`TF-IDF Word+Char + LogisticRegression`, 5-Fold Stratified OOF, `U_clin = -0.8583`):** Con `N = 30` notas etiquetadas, un clasificador estadístico sobre texto libre no puede aprender funciones escalón continuas sobre números (`HbA1c ∈ [7.5, 10.0]`, `edad ∈ [40, 75]`, `VFG < 30`) ni aritmética de fechas (`2026-12-16` menos fecha de diagnóstico `>= 12 meses`), perdiendo `4 / 10` candidatos reales (`CA1` incumplido).
3. **Por qué se descartó un LLM generativo sin verificador determinista:** Aunque un LLM captura bien semántica abierta, introduce riesgo de parafrasear o alterar tildes/comas en las citas (violación grave de `CA2`), depende de servicios externos pagados y presenta variabilidad no determinista.
4. **Por qué se eligió una Arquitectura Híbrida Neuro-Simbólica con Abstención Selectiva (`U_clin = +1.0000`):**
   - **Desacoplamiento criterio a criterio con evidencia literal** inspirado en *TrialGPT* (Jin et al., *Nature Communications*, 2024): cada uno de los 7 criterios se evalúa por separado con trazabilidad exacta a la frase de la nota antes de agregar el veredicto del paciente.
   - **Retriever Semántico tolerante a errores de digitación (`src/est01/ml_models.py`):** Representaciones densas locales mediante `TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5))` + proyección semántica latente `TruncatedSVD` normalizada L2 (`scikit-learn`). Los n-gramas de caracteres permiten recuperar oraciones con typos severos (`"diavetes melitus"`, `"hemoglovina glicocilada"`, `"insulna"`, `"embaraso"`, `"partisipa"`) devolviendo intacta la subcadena literal de la nota original (`CA2`).
   - **Alcance de negación clínica y atribución de sujeto** basado en *NegEx* (Chapman et al., *Journal of Biomedical Informatics*, 2001): distingue negaciones pre/post-término (`"no usa insulina"`, `"gestante (-)"`) y evita atribuir al paciente antecedentes familiares (`"madre con insulina glargina"`).
   - **Abstención Selectiva bajo pérdida asimétrica** basada en *Selective Classification* (Geifman & El-Yaniv, *NeurIPS*, 2017): también implementada sobre un modelo tabular `GradientBoostingClassifier` (5-Fold OOF, umbral $\tau = 0.65$) para demostrar cómo la abstención hacia `"revisar"` reduce a `0` la pérdida de candidatos reales.
   - **Privacidad desde el diseño y estándares MINSAL (`src/est01/privacy.py`, `src/est01/n231.py`):** Ocultamiento pre-inferencia de nombres, correos, teléfonos y RUT/RUN (con dígito verificador válido o inválido, conforme a `LEEME.txt`), carga oficial de `codigos_n231/*.csv` (`UTF-8 BOM`, separador `;`) y codificación **CIE-10 (`E11` / `E10`)**, alineado con ICH-GCP E6 y la Ley N° 21.719 / Ley N° 20.584.

---

## 2. Métrica justificada y resultados cuantitativos (`CA7`)

### Justificación de la Utilidad Clínica Asimétrica (`U_clin`)
La exactitud simple pondera por igual todos los errores, pero en tamizaje clínico la pérdida es asimétrica (`R5`, `CA1`):
- `candidato -> no_candidato`: **`-5.0`** (error crítico: el paciente se pierde definitivamente).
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

### Desglose de exactitud por los 7 criterios (`30 × 7 = 210` evaluaciones)

| Criterio | Asistente EST-01 | Regla + Negación Básica | Regla Simple (Keywords) |
| :--- | :---: | :---: | :---: |
| `edad` (`40–75`) | **100.0 %** (`30/30`) | `90.0 %` (`27/30`) | `90.0 %` (`27/30`) |
| `diagnostico` (`DM2 >= 1a`, `E11`) | **100.0 %** (`30/30`) | `90.0 %` (`27/30`) | `90.0 %` (`27/30`) |
| `hba1c` (`7,5 % – 10,0 %`) | **100.0 %** (`30/30`) | `93.3 %` (`28/30`) | `93.3 %` (`28/30`) |
| `embarazo` (excl. / `no_aplica` si hombre o `> 50`) | **100.0 %** (`30/30`) | `66.7 %` (`20/30`) | `36.7 %` (`11/30`) |
| `renal` (`VFG < 30`) | **100.0 %** (`30/30`) | `93.3 %` (`28/30`) | `93.3 %` (`28/30`) |
| `insulina` (excl.) | **100.0 %** (`30/30`) | `100.0 %` (`30/30`) | `6.7 %` (`2/30`) |
| `otro_estudio` (`< 6m`) | **100.0 %** (`30/30`) | `93.3 %` (`28/30`) | `6.7 %` (`2/30`) |

### Garantías verificadas en las 60 notas oficiales (`data/outputs/tabla_resultados.csv`)
- **Distribución en 60 notas:** `20` posibles candidatos, `12` revisar, `28` no candidatos.
- **Citas literales (`CA2`):** `408 / 408` (`100.0 %`) subcadenas exactas de la nota original.
- **Privacidad (`CA3`):** `10 / 10` notas con PII detectadas y ocultadas, `0` fugas en salidas ni payloads pre-LLM.
- **Avisos médicos (`CA6`):** máximo `28` palabras (límite `60`), `100 %` con `PAC-###` y `0` PII.

---

## 3. Cómo validé los casos límite, forcé fallos y 3 errores explicados (`CA7` y Defensa)

### Batería de 24 casos diferentes de estrés, outliers, fuera de dominio y fallos (`data/casos_estres_y_fallos_24.csv`)
Ejecutable con `python -m est01.cli stress`, verificada en `tests/test_24_stress_cases.py` (46 tests automatizados en total) y visible en 1 clic en el filtro **`Estrés y fallos (24)`** de la consola web:
- **Texto mal ingresado (`STRESS-01` a `STRESS-04`):** campos cruzados (`Edad: 8,4 %`, `HbA1c: 55 años`), nota truncada justo antes del valor, corrupción Mojibake UTF-8/Latin-1 (`aÃ±os`, `ExÃ¡menes`, `FunciÃ³n`), separadores rotos (`HbA1c == 8,2,,`) y desigualdad de laboratorio (`VFG >= 60`).
- **Valores atípicos / outliers fisiológicos y cronológicos (`STRESS-05` a `STRESS-10`):** edad imposible (`540 años`), HbA1c sin coma decimal (`84 %`), HbA1c en unidad IFCC (`68 mmol/mol`), VFG negativa (`-25 mL/min`), fecha de diagnóstico en el futuro (`marzo de 2029`) y diagnóstico anterior al nacimiento (`1970` en mujer de `42 años`) -> todos degradados a `sin_info / revisar` con advertencia explícita en lugar de descartar erróneamente.
- **Texto "nada que ver", fuera de dominio e inyecciones (`STRESS-11` a `STRESS-15`):** receta de cocina con números distractores, consulta veterinaria canina, *Prompt Injection*, *SQL Injection* + JSON crudo con PII y basura de teclado/símbolos.
- **Caracteres especiales extremos, bytes de control y ReDoS (`STRESS-16` a `STRESS-18` + pruebas binarias/25 KB):** símbolos `±` y `≥`, XSS `<img onerror><svg onload>` mezclado con RUT de DV inválido, dígitos Unicode *full-width* (`ＨｂＡ１ｃ ８,３ ％`), bytes nulos `\x00`, escapes ANSI `\x1b[31m`, RTL `\u202e` y nota masiva de `25.000+` caracteres (`< 250 ms`).
- **6 fallos reales reproducibles del propio modelo (`STRESS-19` a `STRESS-24`):** marca comercial pura (`Toujeo SoloStar`), eufemismo nefrológico (`fístula arteriovenosa / uremia`), contradicción por *copy-paste* en ficha (`sin insulina` vs. `NPH`), OCR colapsado sin espacios, números escritos puramente en palabras (`cincuenta y cuatro años`, `ocho coma tres`) y doble negación ambigua.
- **Fuzzing estocástico (`100` mutaciones aleatorias sobre notas etiquetadas):** `0` caídas, `0` fugas PII (`CA3`), `100 %` citas literales (`CA2`), `0` candidatos perdidos (`CA1`).

### Centinela de anomalías (color violeta), propuestas de solución en 1 clic, diseño accesible WCAG 2.1 AA y Explorador de API
En `src/est01/remediation.py` y en la consola accesible (`http://127.0.0.1:8000`, con 4 vistas clicables: **Consola del Médico**, **Equipo Científico y Métricas**, **Probar Nota Libre** y **Cómo funciona la API** + enlaces a `/docs`, `/redoc` y `/openapi.json`) se incorporó una **guía superior de 4 pasos con código de 5 colores clicable** (Verde: cumple/candidato, Ámbar: revisar/sin información, Rojo: excluido/no candidato, Azul: PII ocultado/no aplica, **Violeta: alerta de fallo o anomalía con solución en 1 clic**):

| Familia de fallo / anomalía | Cómo lo detecta el centinela | Solución propuesta y acción en 1 clic (sin mutar la ficha original) |
| :--- | :--- | :--- |
| Outliers numéricos (`540 años`, `84 %`, `VFG -25`) y fechas imposibles | Validación de plausibilidad fisiológica y cronológica | Alerta violeta + simulación de corrección decimal/dígito o solicitud de recálculo CKD-EPI |
| Unidad IFCC (`HbA1c 68 mmol/mol`) | Detector de unidad no porcentual | Conversión simulada mediante ecuación maestra IFCC-NGSP (`0,09148 × IFCC + 2,152`) |
| Marca comercial sin genérico (`Toujeo SoloStar`) | Diccionario de alertas de marcas de insulina | Propone normalizador ISP/CENABAST y simula mapeo a `insulina glargina` |
| Contradicción *copy-paste* (`sin insulina` vs. `NPH`) | Detector de conflicto plantilla previa vs. evolución actual | Propone prioridad temporal por sección y simula resolución hacia la evolución actual |
| OCR sin espacios / Números en palabras / Doble negación | Densidad de espacios anómala, numerales textuales y cláusulas epistémicas | Propone segmentación WordSegment/BPE, normalizador de numerales y análisis de dependencias, con botón de simulación en vivo |
| Fuera de dominio (veterinaria, recetas, Prompt/SQL Injection) | Detector de dominio humano y patrones de inyección | Bloquea candidatura automática y genera aviso de descarte del registro de origen |

### Tres errores explicados en el baseline / ML puro sobre `etiquetas.csv`
- **Error 1 (`NOTA-035`, `PAC-335`) — Negación + ventana temporal:** `"No usa insulina. Participó en un estudio que terminó en enero de 2025."` La **Regla Simple** detecta `"insulina"` y `"estudio"` y descarta a un candidato real (`CA1` roto); incluso con negación básica, no evalúa que enero de 2025 supera el corte de 6 meses (`2026-06-16`).
- **Error 2 (`NOTA-009` y `NOTA-047`) — Umbrales numéricos implícitos:** En `NOTA-009` (`HbA1c 6,8 %`), la regla léxica y el ML de texto puro ven la presencia del término `"HbA1c"` sin comparar `6.8 < 7.5`. En `NOTA-047` (`VFG estimada 28 mL/min`), la nota jamás escribe `"insuficiencia renal"`, por lo que la regla simple omite la exclusión renal grave.
- **Error 3 (`NOTA-017`, `PAC-317`) — Omisión dependiente del perfil demográfico:** Mujer de `42 años` (`<= 50`) sin mención de embarazo; interpretar ausencia de texto como `"no embarazada"` arriesga reclutar a una paciente gestante en vez de derivar a `revisar`.

### Tres casos reales donde el propio asistente SÍ se equivoca (`data/casos_fallo_asistente.csv`)
Para la **defensa en vivo en el Build Day** (incluidos también dentro de **`Estrés y fallos (24)`** en la consola y en `/api/fallos-documentados`), se forzaron **3 fallos reales reproducibles del propio asistente** que demuestran por qué la decisión clínica jamás debe automatizarse:

1. **`FAIL-001` (Marca comercial sin lexema `"insulina"`):** La nota indica `"Toujeo SoloStar 24 unidades subcutáneas cada noche"`. Un clínico reconoce insulina glargina U300 (`no_candidato`); el asistente marca `insulina = sin_info` (`revisar`). Fallo seguro conservador, pero discrepante de la verdad clínica.
2. **`FAIL-002` (Inferencia fisiopatológica indirecta):** `"confección de fístula arteriovenosa radiocefálica la próxima semana por uremia avanzada"` implica enfermedad renal terminal (`no_candidato`) sin escribir `"VFG"`, `"ERC"` ni `"diálisis"`. El asistente clasifica `renal = sin_info` (`revisar`).
3. **`FAIL-003` (Contradicción pragmática por *copy-paste* en ficha electrónica):** `"Plantilla medicamentos previos: sin insulina. Evolución de hoy: paciente confiesa que desde hace 3 semanas se inyecta NPH prestada por su hermana cada mañana"`. El asistente se ancla en `"sin insulina"` y emite un **falso positivo (`candidato`)** frente a la verdad clínica `no_candidato`, ilustrando el riesgo real de *note bloat / copy-forward* hospitalario y por qué el médico tratante debe validar siempre cara a cara con el paciente.

---

## 4. Herramientas de IA usadas, correcciones manuales, costo y límites

- **Herramientas de IA utilizadas:** **Google Antigravity (Gemini)** como asistente de ingeniería para estructurar módulos, escribir casos de prueba adversarios/fuzzing y agilizar la micro-consola web de auditoría.
- **Qué se auditó y corrigió manualmente con pruebas:**
  1. **Bug real detectado por nuestro fuzzer de 100 mutaciones:** El segmentador inicial de oraciones cortaba sobre puntos decimales (`HbA1c: 7.8 %` se partía en `"HbA1c: 7."` y descartaba candidatos válidos). Se corrigió con *lookbehind/lookahead* numérico `(?<=\d)\.(?=\d)` y se reforzó el regex de `VFG` ante separadores múltiples (`VFG: ~72`).
  2. **Frontera exacta de edad en embarazo (`NOTA-028`):** Al auditar `etiquetas.csv` antes de programar se confirmó que `"más de 50 años"` es estricto (`edad > 50`): a los `50` años exactos el criterio sí aplica (`no_cumple` si el test es negativo, no `no_aplica`).
  3. **RUTs ficticios con dígito verificador inválido (`LEEME.txt`):** Se desacopló el firewall PII de la validación Módulo 11 para garantizar ocultamiento estructural de RUTs sintéticos sin afectar `"exámenes de rutina"`.
  4. **Citas estrictas (`CA2`) vs. `sin_info`:** Se impuso que `cita == ""` en `sin_info` y recorte por sub-cláusula libre de PII cuando un nombre/RUT comparte oración con un dato clínico.
- **Costo por nota:** `USD $0.0000` en modo local por defecto (`< 1 ms/nota`). Con el adaptador opcional `gemini-4-hydrogen` (`~450` tokens entrada + `~220` salida), el costo estimado es `~USD $0.00033 / nota` (`~$0.02` por las 60 notas).
- **Fuera de alcance respetado:** Sin entrenamiento con datos reales, sin contacto automático al paciente, sin autenticación compleja ni interfaz multi-pantalla elaborada.

---

## 5. Matriz de cumplimiento oficial (`Problema 3 · EST-01`)

| Requisito oficial | Cómo se cumple y dónde verificarlo |
| :--- | :--- |
| **Quién lo usa (3 roles)** | **Médico tratante** (filtro por `medico_id`, aviso `<= 60` palabras, evidencia literal y registro de decisiones), **Equipo científico** (endpoint `/api/datos-faltantes`, bandeja de criterios sin verificar y métricas `U_clin`), **Responsable de privacidad** (firewall pre-inferencia, filtro PII y `0` fugas verificadas). |
| **Historias de usuario (5/5)** | Aviso breve con evidencia (`alerts.py`), 7 criterios con cita literal (`local_hybrid.py`, `verifier.py`), bandeja de criterios no verificados para pedir el dato faltante (`/api/datos-faltantes` + panel UI), ocultamiento de PII (`privacy.py`), y evaluación cuantitativa (`evaluation.py`, `evaluacion_EST01.ipynb`). |
| **Reglas `R1`–`R8`** | `R1` (7 criterios EST-01 + `CIE-10 E11`), `R2` (`cumple`/`no cumple`/`sin información`/`no aplica` + cita), `R3` (`cita in nota_original` 100 %), `R4`–`R5` (abstención conservadora a `revisar`, `0/10` candidatos perdidos), `R6` (redacción pre-inferencia), `R7` (aviso `<= 60` palabras con `PAC-###`, `Cumple:` + `Faltan:`, registro JSONL `visto`/`acepto_evaluar`/`descarto`), `R8` (métrica `U_clin` vs. regla simple + costo informado). |
| **Criterios `CA1`–`CA7`** | Verificados automáticamente en `tests/test_criterios_aceptacion.py`: `CA1` (`0/10` perdidos), `CA2` (`408/408` citas literales), `CA3` (`10/10` notas PII ocultadas, `0` fugas), `CA4` (`NOTA-025` -> `revisar`), `CA5` (`NOTA-028` -> `no_candidato`), `CA6` (`<= 60` palabras, solo `PAC-###`), `CA7` (tabla comparativa + 3 errores explicados en este README). |
| **Suma si… (4/4)** | Codificación **CIE-10 (`E11`/`E10`)** + Norma Técnica N°231 (`n231.py`), análisis por criterio (`30 × 7`), pruebas con negaciones/abreviaturas/ambigüedad (`12` adversarias + `24` estrés/fallos + `100` mutaciones fuzzing) y funcionamiento **100 % sin servicios pagados** (`USD $0,00`). |
| **Defensa Build Day** | Caso `FAIL-003` (`STRESS-21`): contradicción pragmática por *copy-paste* en ficha (`"sin insulina"` en plantilla previa vs. `"se inyecta NPH"` en evolución actual). Demuestra por qué la IA solo propone evidencia y la decisión final siempre es humana. |
