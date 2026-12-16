# Desafío 3 · Estudios clínicos: aviso al médico de un posible candidato (EST-01)

Solución reproducible, anónima y de costo cero (`USD $0,00 / nota` por defecto) para tamizar notas clínicas frente a los 7 criterios del estudio ficticio **EST-01** (Diabetes mellitus tipo 2, `CIE-10: E11`), ocultar datos personales antes de cualquier inferencia, citar evidencia literal verificada y emitir avisos breves (`<= 60 palabras`) al médico tratante.

> **Aviso de datos ficticios:** Todos los registros del paquete y de la suite adversaria son 100 % ficticios. La decisión clínica final siempre corresponde al médico tratante y al equipo científico del estudio.

---

## 1. Ejecución rápida (sin servicios pagados)

```powershell
# 1. Crear entorno virtual e instalar dependencias
python -m venv .venv
.\.venv\Scripts\pip.exe install -r requirements.txt
.\.venv\Scripts\pip.exe install --no-deps -e .

# 2. Ejecutar evaluación completa (60 notas oficiales + 30 etiquetadas + 12 adversarias)
.\.venv\Scripts\python.exe -m est01.cli evaluate

# 3. Correr suite de pruebas automatizadas (CA1–CA7, firewall PII, adversarias y API)
.\.venv\Scripts\pytest.exe -v

# 4. Levantar API + micro-consola minimalista de evidencia clínica en http://127.0.0.1:8000
.\.venv\Scripts\python.exe -m est01.cli serve
```

También incluye:
- **Notebook ejecutable con análisis paso a paso:** `notebooks/evaluacion_EST01.ipynb`
- **Contenedor listo para demo:** `docker build -t est01-asistente . && docker run -p 8000:8000 est01-asistente`
- **Adaptador opcional LLM (`google-genai`, `gemini-4-hydrogen`):** activar con `--engine gemini` y `GEMINI_API_KEY`; si no existe clave o falla la red, degrada automáticamente al motor local costo-cero.

---

## 2. Arquitectura y decisiones de diseño

```text
Nota cruda ──▶ [0. Firewall PII Pre-Inferencia] ──▶ texto_sanitizado (0 PII)
                       │                                      │
                       ▼ (solo offsets en memoria)            ▼
               [2. Verificador de Spans Literales] ◀── [1. Motor Clínico]
               - cita in nota_original (CA2)           - Local híbrido (default, $0)
               - 0 solapamiento con PII (CA3)          - Gemini 4 Hydrogen (opcional)
               - Compuerta conservadora (R4/R5/CA1)    - CIE-10 (E11/E10) + N°231
                       │
                       ▼
               [3. Aviso Médico <= 60 palabras (CA6) + Registro Auditable (R7)]
```

1. **Firewall de privacidad pre-inferencia (`src/est01/privacy.py`):** Oculta bloques `Datos de contacto:`, correos, teléfonos, nombres propios y **RUT/RUN tanto con dígito verificador válido como inválido** (siguiendo `LEEME.txt`), respetando límites de palabra (`\b`) para no alterar `"exámenes de rutina"` ni códigos `PAC-###`/`ABC-##`. Un verificador independiente (`assert_no_pii_leak`) bloquea cualquier fuga antes de invocar un LLM y antes de serializar la respuesta.
2. **Interacción entre `CA2` (citas literales) y `CA3` (cero PII):** Si una frase clínica conviviera con un nombre o RUT (como en `ADV-003`), el alineador recorta al sub-span clínico exacto libre de PII, garantizando simultáneamente `cita in nota_original` y `0` PII. Cuando un criterio es `sin_info`, `cita` se mantiene vacía (`""`) para jamás inventar texto.
3. **Regla exacta de aplicabilidad en embarazo (`criterios_EST-01.md`):** *"Si la persona es hombre o tiene más de 50 años, este criterio no aplica"* (`edad > 50`, es decir `51+`). A los `50` años exactos (`NOTA-028`, `NOTA-023`, `NOTA-039`, `ADV-006`) el criterio sí aplica.
4. **Estándares oficiales (`src/est01/n231.py`):** Decodifica `codigos_n231/sexo_biologico_v1.0.0.csv` y `tipo_identificador_v1.0.0.csv` (`UTF-8 con BOM`, separador `;`) y codifica el diagnóstico en **CIE-10** (`E11` Diabetes tipo 2, `E10` Diabetes tipo 1).

---

## 3. Métrica justificada y resultados cuantitativos (`CA7`)

### Por qué no basta `Accuracy`: Utilidad Clínica Asimétrica (`U_clin`)
En reclutamiento para un estudio clínico los errores tienen costos muy distintos (`R5`, `CA1`):
- **Descartar un candidato real (`candidato -> no_candidato`):** error crítico (`-5.0`), porque el médico jamás recibe el aviso y el paciente pierde la oportunidad.
- **Falsa alarma inelegible (`no_candidato -> candidato`):** penalización `-2.0` (fatiga de alerta y riesgo de protocolo).
- **Decidir sin información (`revisar -> candidato / no_candidato`):** penalización `-1.0`.
- **Abstención segura (`candidato -> revisar`: `+0.5`, `no_candidato -> revisar`: `+0.25`):** conserva al paciente para revisión humana sin provocar pérdida irreversible.
- **Acierto exacto:** `+1.0` (óptimo teórico `U_clin = +1.0000`).

### Comparación sobre las 30 notas etiquetadas (`etiquetas.csv`)

| Modelo | `U_clin` (IC 95 % bootstrap) | Exactitud paciente | Macro-F1 | Candidatos perdidos (`CA1`) | Costo / nota |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **Asistente Híbrido EST-01 (Local)** | **+1.0000** `[+1.00, +1.00]` | **100.0 %** (`30/30`) | **1.000** | **0 / 10** | **USD $0.0000** |
| Regla Léxica + Negación Básica *(ablación)* | `-0.1750` `[-0.85, +0.40]` | `56.7 %` (`17/30`) | `0.583` | `2 / 10` | USD $0.0000 |
| **Regla Simple (Palabras Clave)** | **`-1.4000`** `[-2.40, -0.53]` | **`46.7 %`** (`14/30`) | **`0.212`** | **`10 / 10`** | USD $0.0000 |

### Desglose de exactitud por los 7 criterios (`30 × 7 = 210` evaluaciones)

| Criterio | Asistente EST-01 | Regla + Negación Básica | Regla Simple (Keywords) |
| :--- | :---: | :---: | :---: |
| `edad` (`40–75`) | **100.0 %** (`30/30`) | `90.0 %` (`27/30`) | `90.0 %` (`27/30`) |
| `diagnostico` (`DM2 >= 1a`, `E11`) | **100.0 %** (`30/30`) | `90.0 %` (`27/30`) | `90.0 %` (`27/30`) |
| `hba1c` (`7,5 % – 10,0 %`) | **100.0 %** (`30/30`) | `93.3 %` (`28/30`) | `93.3 %` (`28/30`) |
| `embarazo` (excl. / `no_aplica`) | **100.0 %** (`30/30`) | `66.7 %` (`20/30`) | `36.7 %` (`11/30`) |
| `renal` (`VFG < 30`) | **100.0 %** (`30/30`) | `93.3 %` (`28/30`) | `93.3 %` (`28/30`) |
| `insulina` (excl.) | **100.0 %** (`30/30`) | `100.0 %` (`30/30`) | `6.7 %` (`2/30`) |
| `otro_estudio` (`< 6m`) | **100.0 %** (`30/30`) | `93.3 %` (`28/30`) | `6.7 %` (`2/30`) |

### Garantías verificadas en las 60 notas oficiales y 12 notas adversarias
- **Distribución en 60 notas:** `20` posibles candidatos, `12` revisar, `28` no candidatos (`data/outputs/tabla_resultados.csv`).
- **Citas literales (`CA2`):** `408 / 408` (`100.0 %`) subcadenas literales exactas.
- **Privacidad (`CA3`):** `10 / 10` notas con PII detectadas y ocultadas, `0` fugas.
- **Avisos médicos (`CA6`):** máximo `28` palabras (límite `60`), `100 %` con `PAC-###`.
- **Suite adversaria (`data/adversarial_notes.csv`):** `12 / 12` (`100 %`) cubriendo abreviaturas (`DM2`, `DM1`, `ERC etapa 4`), negaciones (`gestante (-)`, `no usa insulina`), RUT con DV inválido y casos límite clínicos.

---

## 4. Tres errores explicados y límites clínicos (`CA7` y Defensa)

### Errores estructurales observados en las reglas simples sobre el set oficial
- **Error 1 — Ceguera a la negación y ventana temporal (`NOTA-035`, `PAC-335`):** La nota dice `"No usa insulina. Participó en un estudio que terminó en enero de 2025."` La regla simple detecta `"insulina"` y `"estudio"` y descarta a un candidato válido (`candidato -> no_candidato`, violando `CA1`). Incluso con negación básica, `"enero de 2025"` queda erróneamente como exclusión porque no calcula que supera el corte de 6 meses (`2026-06-16`).
- **Error 2 — Ceguera a umbrales numéricos y medidas implícitas (`NOTA-009` y `NOTA-047`):** En `NOTA-009`, `"HbA1c 6,8 %"` contiene la palabra `"HbA1c"` pero está bajo `7,5 %`. En `NOTA-047`, `"VFG estimada 28 mL/min"` jamás escribe las palabras `"insuficiencia renal"`, por lo que una regla léxica no detecta la exclusión renal grave (`VFG < 30`).
- **Error 3 — Omisión dependiente del perfil demográfico (`NOTA-017`, `PAC-317`):** Mujer de `42 años` (`<= 50`) cuya nota no menciona embarazo. Una regla ingenua interpreta la ausencia de la palabra `"embarazo"` como `"no embarazada"` (`candidato`) en vez de `sin_info -> revisar`, arriesgando incluir a una paciente gestante sin verificar.

### Límites reales donde el propio asistente requiere juicio humano (por qué la decisión nunca es suya)
En `data/adversarial_notes.csv` (`ADV-010`, `ADV-011`, `ADV-012`) se modelan tres escenarios clínicos reales que demuestran por qué el asistente **solo propone**:
1. **Uso intrahospitalario transitorio de insulina (`ADV-011`):** Una nota refiere insulina cristalina por 48 h durante una neumonía ya resuelta. Determinar si el protocolo excluye insulina transitoria intrahospitalaria o solo terapia crónica ambulatoria exige interpretación médica del investigador principal.
2. **Laboratorios seriados y creatinina sin VFG (`ADV-012`):** Ante una creatinina aislada (`1,9 mg/dL`) sin VFG estimada (ej. paciente con sarcopenia o variación aguda) o valores evolutivos discordantes de HbA1c, el texto no basta: el médico debe verificar la fecha de toma y la estabilidad renal real.
3. **Contexto clínico no escrito y responsabilidad ética (ICH-GCP / Ley 20.584):** El consentimiento informado, la adherencia real, comorbilidades no codificadas y el balance riesgo-beneficio son actos médicos indelegables.

---

## 5. Costo por nota, privacidad y alcance

- **Costo por nota:** `USD $0.0000` en modo local por defecto (latencia `< 1 ms/nota`). Si se habilita el adaptador opcional `gemini-4-hydrogen` (`~450` tokens entrada + `~220` tokens salida por nota), el costo estimado es **`~USD $0.00033 / nota`** (`~$0.02` por las 60 notas), reportado automáticamente desde `interaction.usage`.
- **Qué se dejó fuera de alcance:** Autenticación/login real, envío real de correos/SMS al paciente, entrenamiento con datos reales de pacientes e interfaces multi-pantalla elaboradas (la consola incluida es un visor auditivo de una sola pantalla sobre la misma API).

---

## 6. Cómo se usó y validó la IA en el desarrollo

La IA se utilizó como apoyo para estructurar el esqueleto modular, redactar casos de prueba adversarios y construir la micro-consola de inspección, aplicando **validación determinista estricta** sobre cada componente:
1. **Inspección previa del dataset real:** Se verificaron las 60 notas y 30 etiquetas antes de codificar, detectando la regla exacta `edad > 50` en embarazo (`NOTA-028` tiene 50 años y requiere `no_cumple`, no `no_aplica`) y que los RUT ficticios tienen dígito verificador inválido (`LEEME.txt`).
2. **Invariantes ejecutables (`pytest`):** Se bloquearon posibles alucinaciones o errores silenciosos con pruebas automáticas de literalidad de citas (`CA2`), 0 fugas de PII (`CA3`), límite de 60 palabras (`CA6`) y 0 candidatos perdidos (`CA1`).
3. **Reproducibilidad sin dependencias pagadas:** Toda la evaluación, el notebook y las pruebas corren localmente en CPU sin claves externas.
