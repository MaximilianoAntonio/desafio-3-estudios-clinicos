const CRITERION_LABELS = {
  edad: "Edad 40–75 años",
  diagnostico: "DM2 ≥ 1 año (CIE-10 E11)",
  hba1c: "HbA1c 7,5 % – 10,0 %",
  embarazo: "Embarazo (exclusión)",
  renal: "IRC grave · VFG < 30",
  insulina: "Uso de insulina",
  otro_estudio: "Otro estudio < 6 meses",
};

const INCLUSION_KEYS = ["edad", "diagnostico", "hba1c"];
const EXCLUSION_KEYS = ["embarazo", "renal", "insulina", "otro_estudio"];
const CRITERION_ORDER = [...INCLUSION_KEYS, ...EXCLUSION_KEYS];

const SANDBOX_PRESETS = {
  pii_negation: {
    paciente_id: "PAC-988",
    sexo: "1",
    medico: "MED-01",
    texto:
      "Paciente Carlos Fuentes Rojas, RUT 18.456.789-0, correo carlos@ficticio.cl, fono +56 9 5550 1122, hombre de 54 años. Antecedentes familiares: madre con insulina glargina. DM2 diagnosticada en febrero de 2021. HbA1c 8,2 %. VFG estimada 76 mL/min. No usa insulina. No participa en otros estudios clínicos.",
  },
  ca4_missing: {
    paciente_id: "PAC-904",
    sexo: "2",
    medico: "MED-02",
    texto:
      "Mujer de 56 años en control de diabetes mellitus tipo 2 diagnosticada en 2020. Control metabólico pendiente de resultado de laboratorio. Función renal conservada con VFG 81 mL/min. En tratamiento con metformina, sin insulina. No participa en estudios clínicos.",
  },
  ca5_insulin: {
    paciente_id: "PAC-905",
    sexo: "2",
    medico: "MED-03",
    texto:
      "Mujer de 50 años con DM2 desde 2019. HbA1c 8,6 %. VFG 74 mL/min. Inicia esquema con insulina NPH nocturna hace 4 meses. Test de embarazo negativo. Sin participación en otros estudios.",
  },
  outlier_ifcc: {
    paciente_id: "PAC-907",
    sexo: "1",
    medico: "MED-04",
    texto:
      "Hombre de 61 años con DM2 diagnosticada en 2018. Laboratorio informa HbA1c 68 mmol/mol. VFG estimada 79 mL/min. No usa insulina. No participa en otros estudios clínicos.",
  },
  fail_copypaste: {
    paciente_id: "PAC-921",
    sexo: "1",
    medico: "MED-05",
    texto:
      "Hombre de 57 años con DM2 desde 2020. HbA1c 8,4 %. VFG 78 mL/min. Plantilla medicamentos previos: sin insulina. Evolución de hoy: paciente confiesa que desde hace 3 semanas se inyecta NPH prestada por su hermana cada mañana. No participa en otros estudios.",
  },
};

const PIPELINE_STAGES = {
  privacy: {
    title: "Etapa 01 · Firewall de Privacidad Pre-Inferencia (src/est01/privacy.py)",
    body: "Antes de que el motor clínico o un LLM opcional vea la nota, redacta estructuralmente bloques de contacto, nombres propios, teléfonos, correos y RUT/RUN chilenos (incluso con dígito verificador inválido, según LEEME.txt). Guarda offsets en memoria solo para garantizar 0 solapamiento en citas (CA3/R6).",
    guarantee: "Garantía verificada: 10/10 notas con PII ocultadas · 0 fugas en salidas JSON ni payloads externos.",
  },
  engine: {
    title: "Etapa 02 · Motor Neuro-Simbólico + Retriever Semántico Local (local_hybrid.py / ml_models.py)",
    body: "Combina embeddings locales char_wb (3–5) TF-IDF + TruncatedSVD L2 (resistente a typos y ruido OCR), alcance de negación clínica estilo NegEx, diferenciación de antecedentes familiares vs. paciente, codificación CIE-10 (E11/E10), tablas oficiales Norma N°231 y validación de plausibilidad fisiológica/temporal.",
    guarantee: "Garantía verificada: USD 0,00 / nota · U_clin = +1.0000 en 30 notas etiquetadas (vs. -1.4000 regla simple).",
  },
  verifier: {
    title: "Etapa 03 · Verificador Estricto de Citas Literales y Compuerta Conservadora (verifier.py)",
    body: "Comprueba mecánicamente que cada cita exista como subcadena exacta en la nota original (cita in raw_text, CA2), impone cita vacía en sin_info y aplica abstención selectiva hacia «revisar» ante cualquier dato faltante u outlier (R4/R5), evitando descartar candidatos válidos (CA1).",
    guarantee: "Garantía verificada: 408/408 (100 %) citas literales exactas · 0/10 candidatos perdidos.",
  },
  alerts: {
    title: "Etapa 04 · Aviso Médico <= 60 Palabras, Auditoría R7 y Centinela Violeta (alerts.py / remediation.py)",
    body: "Genera el aviso breve usando solo PAC-### con criterios cumplidos y faltantes (<= 60 palabras, CA6), persiste decisiones del médico en JSONL append-only (visto, acepto_evaluar, descarto) y dispara alertas violetas con simulaciones de remediación en 1 clic sin mutar la ficha original.",
    guarantee: "Garantía verificada: máximo 28/60 palabras · 100 % trazabilidad auditable.",
  },
};

const API_ENDPOINTS = [
  {
    id: "health",
    method: "GET",
    path: "/api/health",
    desc: "Estado del servicio, fecha de referencia (2026-12-16), motor activo y costo por nota.",
  },
  {
    id: "evaluar-nota",
    method: "POST",
    path: "/api/evaluar-nota",
    desc: "Tamiza una nota clínica libre con firewall PII, 7 criterios, citas literales y aviso <= 60 palabras.",
    defaultBody: {
      paciente_id: "PAC-999",
      sexo_biologico_codigo: "2",
      medico_id: "MED-01",
      motor: "local",
      texto: SANDBOX_PRESETS.pii_negation.texto,
    },
  },
  {
    id: "notas",
    method: "GET",
    path: "/api/notas",
    desc: "Retorna las 60 notas oficiales tamizadas con citas, offsets, PII y comparación vs. regla simple.",
  },
  {
    id: "datos-faltantes",
    method: "GET",
    path: "/api/datos-faltantes",
    desc: "Bandeja del Equipo Científico (HU3): pacientes con criterios en sin_info para solicitar dato faltante.",
  },
  {
    id: "evaluacion",
    method: "GET",
    path: "/api/evaluacion",
    desc: "Benchmark U_clin de los 5 modelos sobre 30 notas etiquetadas, desglose por criterio y garantías CA1–CA6.",
  },
  {
    id: "adversarias",
    method: "GET",
    path: "/api/adversarias",
    desc: "Evalúa las 12 notas adversarias (negaciones complejas, abreviaturas, CIE-10 E10/E11).",
  },
  {
    id: "casos-estres",
    method: "GET",
    path: "/api/casos-estres",
    desc: "Evalúa la batería de 24 casos de estrés, outliers, texto fuera de dominio y fallos reales.",
  },
  {
    id: "fallos-documentados",
    method: "GET",
    path: "/api/fallos-documentados",
    desc: "Retorna los 3 casos donde el asistente falla a propósito para la defensa del Build Day.",
  },
  {
    id: "decision",
    method: "POST",
    path: "/api/alertas/NOTA-003/decision",
    desc: "Registra la acción auditable del médico tratante (visto, acepto_evaluar o descarto) según R7.",
    defaultBody: {
      estado: "visto",
      medico_id: "MED-04",
      comentario: "Verificado desde Explorador API",
    },
  },
  {
    id: "historial",
    method: "GET",
    path: "/api/alertas/historial",
    desc: "Consulta el registro histórico append-only (JSONL) de decisiones médicas registradas.",
  },
];

// Estado de la aplicación
let allNotes = [];
let adversarialNotes = [];
let stressNotes = [];
let documentedFailures = [];
let currentDataset = "oficiales";
let currentFilter = "todas";
let selectedDoctor = "";
let searchQuery = "";
let selectedNote = null;
let activeCriterionKey = null;
let lastSandboxResult = null;
let activeEndpoint = API_ENDPOINTS[0];

function escapeHtml(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function outcomeTagClass(outcome) {
  if (outcome === "candidato") return "tag tag-green";
  if (outcome === "revisar") return "tag tag-amber";
  return "tag tag-red";
}

function criterionTagClass(tipo, estado) {
  if (estado === "no_aplica") return "tag tag-blue";
  if (estado === "sin_info") return "tag tag-amber";
  if (tipo === "inclusion") {
    return estado === "cumple" ? "tag tag-green" : "tag tag-red";
  }
  return estado === "no_cumple" ? "tag tag-green" : "tag tag-red";
}

function markToneClass(tipo, estado) {
  if (estado === "no_aplica") return "mark-blue";
  if (estado === "sin_info") return "";
  if (tipo === "inclusion") return estado === "cumple" ? "mark-green" : "mark-red";
  return estado === "no_cumple" ? "mark-green" : "mark-red";
}

async function copyText(text, btnEl, originalLabel) {
  try {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      await navigator.clipboard.writeText(text);
    }
    if (btnEl) {
      btnEl.textContent = "Copiado";
      setTimeout(() => {
        btnEl.textContent = originalLabel;
      }, 1400);
    }
  } catch {
    if (btnEl) {
      btnEl.textContent = "No disponible";
      setTimeout(() => {
        btnEl.textContent = originalLabel;
      }, 1400);
    }
  }
}

// =========================================================================
// Navegación accesible por pestañas (4 vistas)
// =========================================================================
function switchTab(tabName) {
  const tabs = Array.from(document.querySelectorAll(".nav-tab"));
  tabs.forEach((t) => {
    const active = t.getAttribute("data-tab") === tabName;
    t.classList.toggle("active", active);
    t.setAttribute("aria-selected", String(active));
    t.tabIndex = active ? 0 : -1;
    const panelId = t.getAttribute("aria-controls");
    const panel = document.getElementById(panelId);
    if (panel) panel.hidden = !active;
  });
}

function setupTabs() {
  const tabs = Array.from(document.querySelectorAll(".nav-tab"));
  tabs.forEach((tab, idx) => {
    tab.addEventListener("click", () => switchTab(tab.getAttribute("data-tab")));
    tab.addEventListener("keydown", (e) => {
      let targetIdx = null;
      if (e.key === "ArrowRight") targetIdx = (idx + 1) % tabs.length;
      if (e.key === "ArrowLeft") targetIdx = (idx - 1 + tabs.length) % tabs.length;
      if (e.key === "Home") targetIdx = 0;
      if (e.key === "End") targetIdx = tabs.length - 1;
      if (targetIdx !== null) {
        e.preventDefault();
        tabs[targetIdx].focus();
        switchTab(tabs[targetIdx].getAttribute("data-tab"));
      }
    });
  });
}

// =========================================================================
// Vista 1: Consola del Médico Tratante
// =========================================================================
function getCurrentPool() {
  if (currentDataset === "adversarias") return adversarialNotes;
  if (currentDataset === "estres") return stressNotes;
  return allNotes;
}

function matchesBaseCriteria(n) {
  if (selectedDoctor && currentDataset === "oficiales" && n.medico_id !== selectedDoctor) {
    return false;
  }
  if (searchQuery) {
    const q = searchQuery.toLowerCase();
    const hay = `${n.nota_id} ${n.paciente_id} ${n.medico_id} ${n.descripcion_adversaria || ""}`.toLowerCase();
    if (!hay.includes(q)) return false;
  }
  return true;
}

function getFilteredNotes() {
  const pool = getCurrentPool().filter(matchesBaseCriteria);
  return pool.filter((n) => {
    if (currentFilter === "candidato") return n.resultado === "candidato";
    if (currentFilter === "revisar") return n.resultado === "revisar";
    if (currentFilter === "no_candidato") return n.resultado === "no_candidato";
    if (currentFilter === "pii") return Boolean(n.pii_resumen && n.pii_resumen.tiene_pii);
    if (currentFilter === "etiquetadas") return Boolean(n.es_etiquetada);
    if (currentFilter === "violeta") return Boolean(n.tiene_alerta_fallo);
    return true;
  });
}

function updateFilterCounts() {
  const pool = getCurrentPool().filter(matchesBaseCriteria);
  const counts = {
    todas: pool.length,
    candidato: pool.filter((n) => n.resultado === "candidato").length,
    revisar: pool.filter((n) => n.resultado === "revisar").length,
    no_candidato: pool.filter((n) => n.resultado === "no_candidato").length,
    pii: pool.filter((n) => n.pii_resumen && n.pii_resumen.tiene_pii).length,
    etiquetadas: pool.filter((n) => n.es_etiquetada).length,
    violeta: pool.filter((n) => n.tiene_alerta_fallo).length,
  };
  document.querySelectorAll(".chip-count").forEach((el) => {
    const key = el.getAttribute("data-count");
    if (key in counts) {
      el.textContent = `(${counts[key]})`;
    }
  });
}

function setDataset(ds) {
  currentDataset = ds;
  document.querySelectorAll(".dataset-btn").forEach((b) => {
    const active = b.getAttribute("data-dataset") === ds;
    b.classList.toggle("active", active);
    b.setAttribute("aria-pressed", String(active));
  });
  const docSel = document.getElementById("doctor-filter");
  if (docSel) docSel.disabled = ds !== "oficiales";
  updateFilterCounts();
  const filtered = getFilteredNotes();
  renderNoteList();
  if (filtered.length > 0) selectNote(filtered[0]);
}

function setFilter(flt) {
  currentFilter = flt;
  document.querySelectorAll(".filter-chip").forEach((b) => {
    const active = b.getAttribute("data-filter") === flt;
    b.classList.toggle("active", active);
    b.setAttribute("aria-pressed", String(active));
  });
  const filtered = getFilteredNotes();
  renderNoteList();
  if (filtered.length > 0) selectNote(filtered[0]);
}

function renderSanitizedTextWithHighlight(note, critKey) {
  const text = note.texto_sanitizado || "";
  const piiTokenRe = /(\[(?:CONTACTO|NOMBRE|TELEFONO|CORREO|RUT|PII)_OCULTO\])/g;

  const formatPii = (segment) =>
    escapeHtml(segment).replace(piiTokenRe, '<span class="pii-chip">$1</span>');

  if (!critKey || !note.criterios || !note.criterios[critKey]) {
    return formatPii(text);
  }
  const crit = note.criterios[critKey];
  if (!crit.cita) return formatPii(text);

  const idx = text.indexOf(crit.cita);
  if (idx === -1) return formatPii(text);

  const before = text.slice(0, idx);
  const match = text.slice(idx, idx + crit.cita.length);
  const after = text.slice(idx + crit.cita.length);
  const tone = markToneClass(crit.tipo, crit.estado);

  return (
    formatPii(before) +
    `<mark class="evidence-mark ${tone}">${escapeHtml(match)}</mark>` +
    formatPii(after)
  );
}

function renderNoteList() {
  const listEl = document.getElementById("note-list");
  const countEl = document.getElementById("list-count");
  const filtered = getFilteredNotes();
  countEl.textContent = `${filtered.length} ${filtered.length === 1 ? "nota" : "notas"}`;

  if (filtered.length === 0) {
    listEl.innerHTML = `
      <div class="empty-state">
        <p class="small muted m0">No hay notas que coincidan con los filtros activos.</p>
        <button type="button" id="btn-reset-filters" class="btn-secondary small">Restablecer filtros</button>
      </div>
    `;
    const resetBtn = document.getElementById("btn-reset-filters");
    if (resetBtn) {
      resetBtn.addEventListener("click", () => {
        selectedDoctor = "";
        searchQuery = "";
        const docSel = document.getElementById("doctor-filter");
        const searchIn = document.getElementById("search-input");
        if (docSel) docSel.value = "";
        if (searchIn) searchIn.value = "";
        updateFilterCounts();
        setFilter("todas");
      });
    }
    return;
  }

  listEl.innerHTML = filtered
    .map((n) => {
      const active = selectedNote && selectedNote.nota_id === n.nota_id ? "active" : "";
      const anomClass = n.tiene_alerta_fallo ? "has-anomaly" : "";
      const rightMeta = n.tiene_alerta_fallo
        ? '<span class="tag tag-violet">Violeta</span>'
        : n.pii_resumen && n.pii_resumen.tiene_pii
        ? '<span class="tag tag-blue">PII oculto</span>'
        : `<span class="mono">${escapeHtml(n.medico_id)}</span>`;
      return `
        <button type="button" class="note-row ${active} ${anomClass}" data-note-id="${escapeHtml(n.nota_id)}" role="option" aria-selected="${active ? "true" : "false"}">
          <div class="note-row-top">
            <span class="note-row-id">${escapeHtml(n.nota_id)} · ${escapeHtml(n.paciente_id)}</span>
            <span class="${outcomeTagClass(n.resultado)}">${escapeHtml(n.resultado_display)}</span>
          </div>
          <div class="note-row-sub">
            <span>${escapeHtml(n.cie10_codigo || "Sin CIE-10")} · ${escapeHtml(n.sexo_biologico_valor)}</span>
            ${rightMeta}
          </div>
        </button>
      `;
    })
    .join("");

  listEl.querySelectorAll(".note-row").forEach((btn) => {
    btn.addEventListener("click", () => {
      const id = btn.getAttribute("data-note-id");
      const found = filtered.find((x) => x.nota_id === id);
      if (found) selectNote(found);
    });
  });
}

function selectNote(note) {
  selectedNote = note;
  activeCriterionKey = null;
  renderNoteList();
  renderDetail(note);
}

function renderDetail(note) {
  document.getElementById("detail-meta").textContent =
    `${note.nota_id} · ${note.paciente_id} · ${note.medico_id} · Sexo N°231: ${note.sexo_biologico_valor} (${note.sexo_biologico_codigo}) · ID: ${note.tipo_identificador_valor} (${note.tipo_identificador_codigo})`;

  document.getElementById("detail-title").textContent = note.descripcion_adversaria
    ? `${note.nota_id} — ${note.descripcion_adversaria}`
    : `Nota clínica sanitizada (${note.paciente_id})`;

  const badges = [
    `<span class="${outcomeTagClass(note.resultado)}">${escapeHtml(note.resultado_display)}</span>`,
  ];
  if (note.cie10_codigo) {
    badges.push(`<span class="tag tag-neutral mono">CIE-10 ${escapeHtml(note.cie10_codigo)}</span>`);
  }
  if (note.pii_resumen && note.pii_resumen.tiene_pii) {
    badges.push(`<span class="tag tag-blue">PII ocultado (${note.pii_resumen.total_entidades})</span>`);
  }
  if (note.tiene_alerta_fallo) {
    badges.push('<span class="tag tag-violet">Alerta de fallo / anomalía</span>');
  }
  if (note.etiqueta_real) {
    badges.push(`<span class="tag tag-neutral">Esperado: ${escapeHtml(note.etiqueta_real)}</span>`);
  }
  document.getElementById("detail-badges").innerHTML = badges.join("");

  // Actualizar visor JSON inline si existe
  const endpointLabel =
    currentDataset === "adversarias"
      ? "GET /api/adversarias"
      : currentDataset === "estres"
      ? "GET /api/casos-estres"
      : "GET /api/notas";
  document.getElementById("note-json-endpoint").textContent = endpointLabel;
  document.getElementById("note-json-code").textContent = JSON.stringify(note, null, 2);

  // Banner azul de auditoría PII
  const piiBanner = document.getElementById("pii-banner");
  if (note.pii_resumen && note.pii_resumen.tiene_pii) {
    const breakdown = Object.entries(note.pii_resumen.por_tipo || {})
      .map(([k, v]) => `${v} ${k}`)
      .join(", ");
    piiBanner.hidden = false;
    piiBanner.innerHTML = `
      <span><strong>Firewall PII activo (CA3):</strong> ${note.pii_resumen.total_entidades} entidades bloqueadas antes de inferir (${escapeHtml(breakdown)}).</span>
      <span class="mono small">0 fugas en salida</span>
    `;
  } else {
    piiBanner.hidden = true;
  }

  // Advertencias o Panel Violeta de Remediación
  const warnEl = document.getElementById("detail-warnings");
  const findings = note.hallazgos_diagnosticos || [];
  if (note.advertencias && note.advertencias.length > 0 && findings.length === 0) {
    warnEl.hidden = false;
    warnEl.textContent = note.advertencias.join(" ");
  } else {
    warnEl.hidden = true;
  }

  renderRemediationPanel(document.getElementById("remediation-panel"), note);

  document.getElementById("sanitized-note").innerHTML =
    renderSanitizedTextWithHighlight(note, activeCriterionKey);

  document.getElementById("baseline-compare").textContent = note.baseline_resultado
    ? `Regla simple predijo: ${note.baseline_resultado}`
    : "";

  // Aviso médico (R7 / CA6)
  const words = note.aviso_medico.conteo_palabras;
  const pct = Math.min(100, Math.round((words / 60) * 100));
  document.getElementById("alert-text").textContent = note.aviso_medico.texto;
  document.getElementById("alert-word-count").textContent = `${words} / 60 palabras`;
  document.getElementById("alert-word-bar").style.width = `${pct}%`;
  document.getElementById("decision-status").textContent =
    `Estado: ${note.aviso_medico.estado_revision}`;

  const isReadOnlyDemo = currentDataset !== "oficiales";
  document.querySelectorAll(".decision-buttons button").forEach((b) => {
    const dec = b.getAttribute("data-decision");
    const isSel = dec === note.aviso_medico.estado_revision;
    b.classList.toggle("selected", isSel);
    b.setAttribute("aria-pressed", String(isSel));
    b.disabled = isReadOnlyDemo;
  });

  // 7 Criterios agrupados en Inclusión (3) y Exclusión (4)
  const renderCritGroup = (title, keys) => {
    const items = keys
      .map((k) => {
        const c = note.criterios[k];
        const hl = activeCriterionKey === k ? "highlighted" : "";
        const quoteHtml = c.cita
          ? `<div class="criterion-quote">«${escapeHtml(c.cita)}»</div>`
          : '<div class="criterion-just">Sin cita textual en la nota.</div>';
        return `
          <button type="button" class="criterion-item ${hl}" data-crit="${k}">
            <div class="criterion-top">
              <span class="criterion-name">${escapeHtml(CRITERION_LABELS[k])}</span>
              <span class="${criterionTagClass(c.tipo, c.estado)}">${escapeHtml(c.etiqueta_humana)}</span>
            </div>
            ${quoteHtml}
            <div class="criterion-just">${escapeHtml(c.justificacion)}</div>
          </button>
        `;
      })
      .join("");
    return `<div class="criteria-group-label">${title}</div>${items}`;
  };

  const critEl = document.getElementById("criteria-list");
  critEl.innerHTML =
    renderCritGroup("Inclusión obligatoria (3)", INCLUSION_KEYS) +
    renderCritGroup("Exclusión / descarte (4)", EXCLUSION_KEYS);

  critEl.querySelectorAll(".criterion-item").forEach((btn) => {
    const key = btn.getAttribute("data-crit");
    const activate = () => {
      activeCriterionKey = key;
      document.getElementById("sanitized-note").innerHTML =
        renderSanitizedTextWithHighlight(note, key);
      critEl.querySelectorAll(".criterion-item").forEach((el) => {
        el.classList.toggle("highlighted", el.getAttribute("data-crit") === key);
      });
    };
    btn.addEventListener("mouseenter", activate);
    btn.addEventListener("click", activate);
  });
}

function renderRemediationPanel(panelEl, note, prefix = "main") {
  if (!panelEl) return;
  const findings = note.hallazgos_diagnosticos || [];
  if (findings.length === 0) {
    panelEl.hidden = true;
    panelEl.innerHTML = "";
    return;
  }

  panelEl.hidden = false;
  panelEl.innerHTML = findings
    .map((f, idx) => {
      const isMissingOnly = f.tipo_alerta === "dato_faltante";
      const badgeLabel =
        f.tipo_alerta === "riesgo_modelo"
          ? "Riesgo de fallo del modelo"
          : f.tipo_alerta === "anomalia_ingreso"
          ? "Anomalía de ingreso"
          : "Dato faltante";
      const tagCls = isMissingOnly ? "tag tag-amber" : "tag tag-violet";
      return `
        <div class="finding-card ${isMissingOnly ? "finding-missing" : ""}">
          <div class="finding-top">
            <span class="finding-title">${escapeHtml(f.titulo)}</span>
            <span class="${tagCls} mono">${escapeHtml(badgeLabel)} · ${escapeHtml(f.codigo)}</span>
          </div>
          <p class="finding-text"><strong>Qué ocurrió:</strong> ${escapeHtml(f.diagnostico)}</p>
          <p class="finding-text"><strong>Cómo solucionarlo:</strong> ${escapeHtml(f.solucion_propuesta)}</p>
          <div class="finding-actions">
            <button type="button" class="btn-remediate" data-finding-idx="${idx}">${escapeHtml(f.accion_boton)}</button>
            <span class="mono small muted" id="finding-status-${prefix}-${idx}" role="status" aria-live="polite"></span>
          </div>
          <div id="finding-preview-${prefix}-${idx}" class="sim-preview" hidden></div>
        </div>
      `;
    })
    .join("");

  panelEl.querySelectorAll(".btn-remediate").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const idx = Number(btn.getAttribute("data-finding-idx"));
      const f = findings[idx];
      const statusEl = document.getElementById(`finding-status-${prefix}-${idx}`);
      const previewEl = document.getElementById(`finding-preview-${prefix}-${idx}`);

      if (f.texto_corregido_simulacion) {
        statusEl.textContent = "Ejecutando simulación segura…";
        previewEl.hidden = false;
        previewEl.innerHTML = '<span class="muted">Re-evaluando texto sugerido vía API…</span>';
        try {
          const resp = await fetch("/api/evaluar-nota", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              paciente_id: note.paciente_id,
              sexo_biologico_codigo: note.sexo_biologico_codigo,
              medico_id: note.medico_id,
              texto: f.texto_corregido_simulacion,
              motor: "local",
            }),
          });
          if (!resp.ok) throw new Error("Error al simular corrección.");
          const sim = await resp.json();
          statusEl.textContent = "Simulación completada (la nota original no fue modificada).";
          previewEl.innerHTML = `
            <div class="sim-preview-head">
              <strong>Resultado simulado tras aplicar la sugerencia</strong>
              <div class="badge-cluster">
                <span class="${outcomeTagClass(note.resultado)}">Antes: ${escapeHtml(note.resultado_display)}</span>
                <span class="mono muted">&rarr;</span>
                <span class="${outcomeTagClass(sim.resultado)}">Simulado: ${escapeHtml(sim.resultado_display)}</span>
              </div>
            </div>
            <div class="small muted"><strong>Texto simulado:</strong> ${escapeHtml(sim.texto_sanitizado)}</div>
            <div class="small"><strong>Nuevo aviso (${sim.aviso_medico.conteo_palabras} palabras):</strong> ${escapeHtml(sim.aviso_medico.texto)}</div>
          `;
        } catch (err) {
          statusEl.textContent = `Error: ${err.message}`;
        }
      } else if (f.solicitud_clinica_sugerida) {
        previewEl.hidden = false;
        previewEl.innerHTML = `
          <strong>Mensaje sugerido para el equipo clínico:</strong>
          <div class="mono small">${escapeHtml(f.solicitud_clinica_sugerida)}</div>
        `;
        await copyText(f.solicitud_clinica_sugerida, null, "");
        statusEl.textContent = "Solicitud lista y copiada al portapapeles.";
      }
    });
  });
}

async function submitDoctorDecision(estado) {
  if (!selectedNote || currentDataset !== "oficiales") return;
  const statusEl = document.getElementById("decision-status");
  statusEl.textContent = "Guardando registro…";
  try {
    const res = await fetch(`/api/alertas/${encodeURIComponent(selectedNote.nota_id)}/decision`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        estado,
        medico_id: selectedNote.medico_id,
      }),
    });
    if (!res.ok) throw new Error("No se pudo registrar la decisión.");
    const rec = await res.json();
    selectedNote.aviso_medico.estado_revision = rec.estado;
    renderDetail(selectedNote);
    statusEl.textContent = `Registrado: ${rec.estado}`;
    await refreshDoctorHistory();
  } catch (err) {
    statusEl.textContent = `Error: ${err.message}`;
  }
}

// =========================================================================
// Vista 2: Equipo Científico, Defensa Build Day y Auditoría R7
// =========================================================================
function renderDefenseCards() {
  const wrap = document.getElementById("defense-cards");
  if (!wrap) return;
  const stressMap = { "FAIL-001": "STRESS-19", "FAIL-002": "STRESS-20", "FAIL-003": "STRESS-21" };
  wrap.innerHTML = documentedFailures
    .map(
      (f) => `
      <article class="defense-card">
        <div>
          <div class="badge-cluster" style="margin-bottom:8px">
            <span class="tag tag-violet mono">${escapeHtml(f.nota_id)}</span>
            <span class="tag tag-neutral">Real: ${escapeHtml(f.etiqueta_real)}</span>
            <span class="${outcomeTagClass(f.resultado)}">Asistente: ${escapeHtml(f.resultado_display)}</span>
          </div>
          <h3>${escapeHtml(f.categoria_adversaria || f.nota_id)}</h3>
          <p style="margin-top:6px">${escapeHtml(f.descripcion_adversaria || "")}</p>
        </div>
        <button type="button" class="btn-secondary small btn-inspect-fail" data-stress-id="${escapeHtml(stressMap[f.nota_id] || "STRESS-19")}">Inspeccionar fallo y solución en consola</button>
      </article>
    `
    )
    .join("");

  wrap.querySelectorAll(".btn-inspect-fail").forEach((btn) => {
    btn.addEventListener("click", () => {
      const targetId = btn.getAttribute("data-stress-id");
      switchTab("console");
      setDataset("estres");
      setFilter("todas");
      const found = stressNotes.find((x) => x.nota_id === targetId);
      if (found) selectNote(found);
      window.scrollTo({ top: 0, behavior: "smooth" });
    });
  });
}

function renderEvaluationTables(evalData) {
  const g = evalData.garantias_verificadas;
  const asst = evalData.comparacion_modelos.asistente;
  const mlStruct = evalData.comparacion_modelos.ml_estructurado_selectivo;
  const mlText = evalData.comparacion_modelos.ml_texto_puro;
  const bneg = evalData.comparacion_modelos.regla_negacion_basica;
  const base = evalData.comparacion_modelos.regla_simple;

  document.getElementById("kpi-ca1").textContent = `${(asst.retencion_candidatos_ca1 * 100).toFixed(0)} %`;
  document.getElementById("kpi-ca1-sub").textContent = `${g.ca1_candidatos_perdidos} candidatos perdidos de 10 · Ver tabla`;

  document.getElementById("kpi-uclin").textContent = `+${asst.utilidad_clinica_u_clin.toFixed(2)}`;
  document.getElementById("kpi-uclin-sub").textContent = `Regla simple: ${base.utilidad_clinica_u_clin.toFixed(2)} · Ver benchmark`;

  document.getElementById("kpi-ca2").textContent = `${(g.ca2_tasa_literalidad * 100).toFixed(0)} %`;
  document.getElementById("kpi-ca3").textContent = `${g.ca3_fugas_pii} fugas`;
  document.getElementById("kpi-ca3-sub").textContent = `${g.ca3_notas_con_pii_detectadas} notas con PII · Clic para filtrar`;

  const tbodyM = document.getElementById("tbody-models");
  tbodyM.innerHTML = [asst, mlStruct, mlText, bneg, base]
    .filter(Boolean)
    .map(
      (m) => `
      <tr>
        <th scope="row">${escapeHtml(m.modelo)}</th>
        <td class="num">${m.utilidad_clinica_u_clin.toFixed(3)} [${m.u_clin_ic95[0].toFixed(2)}, ${m.u_clin_ic95[1].toFixed(2)}]</td>
        <td class="num">${(m.exactitud_paciente * 100).toFixed(1)} %</td>
        <td class="num">${m.macro_f1.toFixed(3)}</td>
        <td class="num">${m.candidatos_perdidos_ca1}</td>
      </tr>
    `
    )
    .join("");

  const tbodyC = document.getElementById("tbody-criteria");
  tbodyC.innerHTML = CRITERION_ORDER.map((k) => {
    const a = (asst.por_criterio[k].exactitud * 100).toFixed(1);
    const n1 = (bneg.por_criterio[k].exactitud * 100).toFixed(1);
    const b0 = (base.por_criterio[k].exactitud * 100).toFixed(1);
    return `
      <tr>
        <th scope="row">${escapeHtml(CRITERION_LABELS[k])}</th>
        <td class="num">${a} %</td>
        <td class="num">${n1} %</td>
        <td class="num">${b0} %</td>
      </tr>
    `;
  }).join("");
}

function renderMissingCriteriaTable(missingData) {
  const tbody = document.getElementById("tbody-missing");
  const chips = document.getElementById("missing-summary-chips");
  const tabCount = document.getElementById("count-tab-science");
  if (!tbody) return;

  const rows = (missingData && missingData.notas) || [];
  if (tabCount) tabCount.textContent = String(rows.length);

  if (chips && missingData && missingData.resumen_por_criterio) {
    chips.innerHTML = Object.entries(missingData.resumen_por_criterio)
      .filter(([, count]) => count > 0)
      .map(([k, count]) => `<span class="tag tag-amber mono">${escapeHtml(k)}: ${count}</span>`)
      .join("");
  }

  if (rows.length === 0) {
    tbody.innerHTML =
      '<tr><td colspan="5" class="muted small">Sin criterios pendientes por verificar.</td></tr>';
    return;
  }

  tbody.innerHTML = rows
    .map((item) => {
      const missingStr = item.criterios_sin_verificar.map((c) => c.nombre).join(", ");
      return `
        <tr>
          <th scope="row" class="mono">${escapeHtml(item.nota_id)} · ${escapeHtml(item.paciente_id)}</th>
          <td class="mono">${escapeHtml(item.medico_id)}</td>
          <td><span class="${outcomeTagClass(item.resultado)}">${escapeHtml(item.resultado_display)}</span></td>
          <td>${escapeHtml(missingStr)}</td>
          <td class="num">
            <div class="inline-actions" style="justify-content:flex-end">
              <button type="button" class="btn-ghost small btn-copy-req" data-req="${escapeHtml(item.accion_sugerida)}">Copiar solicitud</button>
              <button type="button" class="btn-secondary small btn-open-missing" data-note-id="${escapeHtml(item.nota_id)}">Abrir nota</button>
            </div>
          </td>
        </tr>
      `;
    })
    .join("");

  tbody.querySelectorAll(".btn-copy-req").forEach((btn) => {
    btn.addEventListener("click", () => {
      copyText(btn.getAttribute("data-req"), btn, "Copiar solicitud");
    });
  });

  tbody.querySelectorAll(".btn-open-missing").forEach((btn) => {
    btn.addEventListener("click", () => {
      const noteId = btn.getAttribute("data-note-id");
      const found = allNotes.find((x) => x.nota_id === noteId);
      if (found) {
        switchTab("console");
        setDataset("oficiales");
        setFilter("todas");
        selectNote(found);
        window.scrollTo({ top: 0, behavior: "smooth" });
      }
    });
  });
}

function renderDoctorHistory(historyData) {
  const tbody = document.getElementById("tbody-history");
  if (!tbody) return;
  const rows = (historyData && historyData.registros) || [];
  if (rows.length === 0) {
    tbody.innerHTML =
      '<tr><td colspan="4" class="muted small">Aún no se registran decisiones médicas. En la pestaña «1. Consola del Médico» puede marcar visto, aceptar evaluar o descartar un aviso.</td></tr>';
    return;
  }
  tbody.innerHTML = rows
    .slice()
    .reverse()
    .map(
      (r) => `
      <tr>
        <th scope="row" class="mono">${escapeHtml(r.nota_id)} · ${escapeHtml(r.paciente_id)}</th>
        <td class="mono">${escapeHtml(r.medico_id)}</td>
        <td><span class="tag tag-neutral">${escapeHtml(r.estado)}</span></td>
        <td class="num">${escapeHtml(String(r.timestamp_utc || "").slice(0, 19).replace("T", " "))}</td>
      </tr>
    `
    )
    .join("");
}

async function refreshDoctorHistory() {
  try {
    const res = await fetch("/api/alertas/historial");
    if (res.ok) renderDoctorHistory(await res.json());
  } catch {
    // non-blocking
  }
}

// =========================================================================
// Vista 3: Sandbox Interactivo
// =========================================================================
function setupSandbox() {
  document.querySelectorAll(".preset-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      const key = btn.getAttribute("data-preset");
      const p = SANDBOX_PRESETS[key];
      if (!p) return;
      document.getElementById("s-pac").value = p.paciente_id;
      document.getElementById("s-sex").value = p.sexo;
      document.getElementById("s-med").value = p.medico;
      document.getElementById("s-text").value = p.texto;
      document.getElementById("s-error").hidden = true;
    });
  });

  const form = document.getElementById("sandbox-form");
  const submitBtn = document.getElementById("btn-run-sandbox");
  const errEl = document.getElementById("s-error");
  const latEl = document.getElementById("sandbox-latency");

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const texto = document.getElementById("s-text").value;
    if (!texto.trim()) {
      errEl.hidden = false;
      errEl.textContent = "Ingrese el texto de una nota clínica antes de ejecutar el tamizaje.";
      document.getElementById("s-text").focus();
      return;
    }
    errEl.hidden = true;
    submitBtn.disabled = true;
    submitBtn.textContent = "Evaluando nota…";
    latEl.textContent = "";

    const t0 = performance.now();
    try {
      const resp = await fetch("/api/evaluar-nota", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          paciente_id: document.getElementById("s-pac").value.trim() || "PAC-999",
          sexo_biologico_codigo: document.getElementById("s-sex").value,
          medico_id: document.getElementById("s-med").value.trim() || "MED-01",
          texto,
          motor: "local",
        }),
      });
      const elapsed = (performance.now() - t0).toFixed(1);
      if (!resp.ok) throw new Error(`HTTP ${resp.status}: no fue posible evaluar la nota.`);
      const data = await resp.json();
      lastSandboxResult = data;
      latEl.textContent = `HTTP 200 OK · ${elapsed} ms`;
      renderSandboxResult(data);
    } catch (err) {
      errEl.hidden = false;
      errEl.textContent = err.message;
    } finally {
      submitBtn.disabled = false;
      submitBtn.textContent = "Ejecutar tamizaje vía POST /api/evaluar-nota";
    }
  });

  document.getElementById("btn-copy-sandbox-json").addEventListener("click", (e) => {
    if (lastSandboxResult) {
      copyText(JSON.stringify(lastSandboxResult, null, 2), e.currentTarget, "Copiar JSON");
    }
  });
}

function renderSandboxResult(data) {
  const outWrap = document.getElementById("sandbox-output");
  const card = document.getElementById("sandbox-clinical-card");
  outWrap.hidden = false;

  const critRows = CRITERION_ORDER.map((k) => {
    const c = data.criterios[k];
    const quote = c.cita ? `<span class="mono small muted"> «${escapeHtml(c.cita)}»</span>` : "";
    return `
      <div class="criterion-item" style="cursor:default">
        <div class="criterion-top">
          <span class="criterion-name">${escapeHtml(CRITERION_LABELS[k])}</span>
          <span class="${criterionTagClass(c.tipo, c.estado)}">${escapeHtml(c.etiqueta_humana)}</span>
        </div>
        <div class="criterion-just">${escapeHtml(c.justificacion)}${quote}</div>
      </div>
    `;
  }).join("");

  card.innerHTML = `
    <div class="card-head">
      <h3 class="panel-title">Resultado clínico estructurado</h3>
      <div class="badge-cluster">
        <span class="${outcomeTagClass(data.resultado)}">${escapeHtml(data.resultado_display)}</span>
        <span class="tag tag-neutral mono">CIE-10 ${escapeHtml(data.cie10_codigo || "N/A")}</span>
        <span class="tag tag-blue">PII ocultado: ${data.pii_resumen.total_entidades}</span>
        ${data.tiene_alerta_fallo ? '<span class="tag tag-violet">Alerta violeta</span>' : ""}
      </div>
    </div>
    <div id="sandbox-remediation" class="remediation-panel" hidden></div>
    <div class="note-body" style="margin-bottom:12px">${renderSanitizedTextWithHighlight(data, null)}</div>
    <p class="alert-text"><strong>Aviso (${data.aviso_medico.conteo_palabras} / 60 palabras):</strong> ${escapeHtml(data.aviso_medico.texto)}</p>
    <div class="panel-surface">${critRows}</div>
  `;

  renderRemediationPanel(document.getElementById("sandbox-remediation"), data, "sandbox");
  document.getElementById("sandbox-json-code").textContent = JSON.stringify(data, null, 2);
}

// =========================================================================
// Vista 4: Cómo funciona la API y Explorador REST en Vivo
// =========================================================================
function renderPipelineStage(stageKey) {
  const stage = PIPELINE_STAGES[stageKey];
  if (!stage) return;
  document.querySelectorAll(".pipe-node").forEach((n) => {
    const active = n.getAttribute("data-stage") === stageKey;
    n.classList.toggle("active", active);
    n.setAttribute("aria-pressed", String(active));
  });
  document.getElementById("pipeline-detail").innerHTML = `
    <strong style="color:var(--text-primary);display:block;margin-bottom:4px">${escapeHtml(stage.title)}</strong>
    <p class="m0" style="margin-bottom:6px">${escapeHtml(stage.body)}</p>
    <span class="tag tag-green">${escapeHtml(stage.guarantee)}</span>
  `;
}

function buildCurlCommand(ep, bodyText) {
  const origin = window.location.origin;
  if (ep.method === "GET") {
    return `curl -s "${origin}${ep.path}"`;
  }
  const compact = (bodyText || "{}").replace(/\s+/g, " ").trim();
  return `curl -s -X POST "${origin}${ep.path}" \\\n  -H "Content-Type: application/json" \\\n  -d '${compact}'`;
}

function selectApiEndpoint(ep) {
  activeEndpoint = ep;
  document.querySelectorAll(".endpoint-item").forEach((b) => {
    const active = b.getAttribute("data-ep-id") === ep.id;
    b.classList.toggle("active", active);
    b.setAttribute("aria-selected", String(active));
  });

  const methodEl = document.getElementById("api-active-method");
  methodEl.textContent = ep.method;
  methodEl.className = `method-badge mono ${ep.method === "POST" ? "method-post" : "method-get"}`;
  document.getElementById("api-active-path").textContent = ep.path;
  document.getElementById("api-active-desc").textContent = ep.desc;

  const payloadWrap = document.getElementById("api-payload-wrap");
  const payloadInput = document.getElementById("api-payload-input");
  if (ep.method === "POST") {
    payloadWrap.hidden = false;
    payloadInput.value = JSON.stringify(ep.defaultBody || {}, null, 2);
  } else {
    payloadWrap.hidden = true;
    payloadInput.value = "";
  }

  document.getElementById("api-curl-preview").textContent = buildCurlCommand(ep, payloadInput.value);
}

async function executeActiveEndpoint() {
  const ep = activeEndpoint;
  const btn = document.getElementById("btn-exec-api");
  const statusTag = document.getElementById("api-resp-status");
  const timeEl = document.getElementById("api-resp-time");
  const bodyEl = document.getElementById("api-resp-body");
  const payloadInput = document.getElementById("api-payload-input");

  const opts = { method: ep.method, headers: {} };
  if (ep.method === "POST") {
    try {
      JSON.parse(payloadInput.value);
    } catch {
      statusTag.className = "tag tag-red mono";
      statusTag.textContent = "JSON inválido";
      bodyEl.textContent = "Corrija la sintaxis del JSON en el cuerpo de la solicitud antes de ejecutar.";
      return;
    }
    opts.headers["Content-Type"] = "application/json";
    opts.body = payloadInput.value;
    document.getElementById("api-curl-preview").textContent = buildCurlCommand(ep, payloadInput.value);
  }

  btn.disabled = true;
  btn.textContent = "Ejecutando…";
  const t0 = performance.now();
  try {
    const resp = await fetch(ep.path, opts);
    const ms = (performance.now() - t0).toFixed(1);
    const data = await resp.json();
    statusTag.className = resp.ok ? "tag tag-green mono" : "tag tag-red mono";
    statusTag.textContent = `HTTP ${resp.status} ${resp.ok ? "OK" : "Error"}`;
    timeEl.textContent = `${ms} ms`;
    bodyEl.textContent = JSON.stringify(data, null, 2);
    if (ep.id === "decision" && resp.ok) {
      await refreshDoctorHistory();
    }
  } catch (err) {
    statusTag.className = "tag tag-red mono";
    statusTag.textContent = "Error de red";
    bodyEl.textContent = err.message;
  } finally {
    btn.disabled = false;
    btn.textContent = "Ejecutar petición en vivo";
  }
}

function setupApiExplorer() {
  document.querySelectorAll(".pipe-node").forEach((node) => {
    node.addEventListener("click", () => renderPipelineStage(node.getAttribute("data-stage")));
  });
  renderPipelineStage("privacy");

  const listEl = document.getElementById("api-endpoint-list");
  listEl.innerHTML = API_ENDPOINTS.map(
    (ep) => `
      <button type="button" class="endpoint-item" data-ep-id="${escapeHtml(ep.id)}" role="option" aria-selected="false">
        <div class="endpoint-item-top">
          <span class="method-badge mono ${ep.method === "POST" ? "method-post" : "method-get"}">${ep.method}</span>
          <span class="mono small" style="font-weight:500;word-break:break-all">${escapeHtml(ep.path)}</span>
        </div>
        <span class="small muted">${escapeHtml(ep.desc)}</span>
      </button>
    `
  ).join("");

  listEl.querySelectorAll(".endpoint-item").forEach((btn) => {
    btn.addEventListener("click", () => {
      const ep = API_ENDPOINTS.find((x) => x.id === btn.getAttribute("data-ep-id"));
      if (ep) selectApiEndpoint(ep);
    });
  });

  document.getElementById("api-payload-input").addEventListener("input", (e) => {
    document.getElementById("api-curl-preview").textContent = buildCurlCommand(activeEndpoint, e.target.value);
  });

  document.getElementById("btn-exec-api").addEventListener("click", executeActiveEndpoint);
  document.getElementById("btn-copy-curl").addEventListener("click", (e) => {
    copyText(document.getElementById("api-curl-preview").textContent, e.currentTarget, "Copiar cURL");
  });
  document.getElementById("btn-copy-api-resp").addEventListener("click", (e) => {
    copyText(document.getElementById("api-resp-body").textContent, e.currentTarget, "Copiar respuesta");
  });

  selectApiEndpoint(API_ENDPOINTS[0]);
}

// =========================================================================
// Inicialización general y accesos rápidos
// =========================================================================
function populateDoctorFilter(notes) {
  const select = document.getElementById("doctor-filter");
  if (!select) return;
  const doctors = Array.from(new Set(notes.map((n) => n.medico_id).filter(Boolean))).sort();
  select.innerHTML =
    '<option value="">Todos los médicos</option>' +
    doctors.map((d) => `<option value="${escapeHtml(d)}">${escapeHtml(d)}</option>`).join("");
}

async function loadAllData() {
  const errEl = document.getElementById("global-error");
  const errText = document.getElementById("global-error-text");
  errEl.hidden = true;
  try {
    const [notasRes, advRes, stressRes, failRes, evalRes, missingRes, histRes] = await Promise.all([
      fetch("/api/notas"),
      fetch("/api/adversarias"),
      fetch("/api/casos-estres"),
      fetch("/api/fallos-documentados"),
      fetch("/api/evaluacion"),
      fetch("/api/datos-faltantes"),
      fetch("/api/alertas/historial"),
    ]);
    if (!notasRes.ok || !evalRes.ok) {
      throw new Error("No fue posible conectar con el servicio FastAPI de EST-01.");
    }
    const [notasData, advData, stressData, failData, evalData, missingData, histData] =
      await Promise.all([
        notasRes.json(),
        advRes.ok ? advRes.json() : { notas: [] },
        stressRes.ok ? stressRes.json() : { notas: [] },
        failRes.ok ? failRes.json() : { notas: [] },
        evalRes.json(),
        missingRes.ok ? missingRes.json() : { notas: [] },
        histRes.ok ? histRes.json() : { registros: [] },
      ]);

    allNotes = notasData.notas || [];
    adversarialNotes = advData.notas || [];
    stressNotes = stressData.notas || [];
    documentedFailures = failData.notas || [];

    populateDoctorFilter(allNotes);
    updateFilterCounts();
    renderEvaluationTables(evalData);
    renderDefenseCards();
    renderMissingCriteriaTable(missingData);
    renderDoctorHistory(histData);
    renderNoteList();
    if (allNotes.length > 0) selectNote(allNotes[0]);
  } catch (err) {
    errEl.hidden = false;
    errText.textContent = `Error al cargar datos del backend: ${err.message}`;
  }
}

function setupInteractions() {
  setupTabs();
  setupSandbox();
  setupApiExplorer();

  // Botones de cabecera
  document.getElementById("btn-go-sandbox").addEventListener("click", () => switchTab("sandbox"));
  document.getElementById("btn-api-status").addEventListener("click", () => {
    switchTab("api");
    selectApiEndpoint(API_ENDPOINTS[0]);
    executeActiveEndpoint();
  });
  document.getElementById("btn-retry-init").addEventListener("click", loadAllData);

  // Guía rápida desplegable
  const toggleGuide = document.getElementById("btn-toggle-guide");
  const guideBody = document.getElementById("guide-body");
  toggleGuide.addEventListener("click", () => {
    const hidden = !guideBody.hidden;
    guideBody.hidden = hidden;
    toggleGuide.setAttribute("aria-expanded", String(!hidden));
    toggleGuide.textContent = hidden ? "Mostrar guía" : "Ocultar guía";
  });

  // Leyenda de 5 colores clicable -> aplica filtro real
  document.querySelectorAll(".legend-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      const action = btn.getAttribute("data-legend-action");
      switchTab("console");
      if (action === "violeta") {
        setDataset("estres");
        setFilter("violeta");
      } else {
        setDataset("oficiales");
        setFilter(action);
      }
    });
  });

  // 4 KPIs clicables
  document.querySelectorAll(".kpi-card").forEach((card) => {
    card.addEventListener("click", () => {
      const action = card.getAttribute("data-kpi-action");
      if (action === "science-models") {
        switchTab("science");
      } else if (action === "filter-pii") {
        switchTab("console");
        setDataset("oficiales");
        setFilter("pii");
      } else if (action === "highlight-quote") {
        switchTab("console");
        if (selectedNote) {
          const firstQuoted = CRITERION_ORDER.find((k) => selectedNote.criterios[k]?.cita);
          if (firstQuoted) {
            activeCriterionKey = firstQuoted;
            renderDetail(selectedNote);
          }
        }
      }
    });
  });

  // Datasets y filtros de Vista 1
  document.querySelectorAll(".dataset-btn").forEach((btn) => {
    btn.addEventListener("click", () => setDataset(btn.getAttribute("data-dataset")));
  });

  document.querySelectorAll(".filter-chip").forEach((btn) => {
    btn.addEventListener("click", () => setFilter(btn.getAttribute("data-filter")));
  });

  document.getElementById("doctor-filter").addEventListener("change", (e) => {
    selectedDoctor = e.target.value;
    updateFilterCounts();
    const filtered = getFilteredNotes();
    renderNoteList();
    if (filtered.length > 0) selectNote(filtered[0]);
  });

  document.getElementById("search-input").addEventListener("input", (e) => {
    searchQuery = e.target.value.trim();
    updateFilterCounts();
    const filtered = getFilteredNotes();
    renderNoteList();
    if (filtered.length > 0) selectNote(filtered[0]);
  });

  // Atajo '/' para enfocar búsqueda + flechas ↑/↓ en lista de notas
  document.addEventListener("keydown", (e) => {
    if (
      e.key === "/" &&
      !["INPUT", "TEXTAREA", "SELECT"].includes(document.activeElement.tagName)
    ) {
      e.preventDefault();
      switchTab("console");
      document.getElementById("search-input").focus();
    }
  });

  document.getElementById("note-list").addEventListener("keydown", (e) => {
    if (e.key !== "ArrowDown" && e.key !== "ArrowUp") return;
    const filtered = getFilteredNotes();
    if (filtered.length === 0) return;
    e.preventDefault();
    const curIdx = selectedNote
      ? filtered.findIndex((x) => x.nota_id === selectedNote.nota_id)
      : -1;
    const nextIdx =
      e.key === "ArrowDown"
        ? (curIdx + 1) % filtered.length
        : (curIdx - 1 + filtered.length) % filtered.length;
    selectNote(filtered[nextIdx]);
  });

  // Visor inline JSON de nota
  const jsonDrawer = document.getElementById("note-json-drawer");
  const jsonToggle = document.getElementById("btn-toggle-json");
  jsonToggle.addEventListener("click", () => {
    const open = jsonDrawer.hidden;
    jsonDrawer.hidden = !open;
    jsonToggle.setAttribute("aria-expanded", String(open));
    jsonToggle.textContent = open ? "{ } Ocultar JSON" : "{ } Ver JSON";
  });

  document.getElementById("btn-copy-note-json").addEventListener("click", (e) => {
    if (selectedNote) {
      copyText(JSON.stringify(selectedNote, null, 2), e.currentTarget, "Copiar JSON");
    }
  });

  document.getElementById("btn-open-note-in-api").addEventListener("click", () => {
    switchTab("api");
    const ep = API_ENDPOINTS.find((x) => x.id === "evaluar-nota");
    if (ep && selectedNote) {
      selectApiEndpoint(ep);
      document.getElementById("api-payload-input").value = JSON.stringify(
        {
          paciente_id: selectedNote.paciente_id,
          sexo_biologico_codigo: selectedNote.sexo_biologico_codigo,
          medico_id: selectedNote.medico_id,
          motor: "local",
          texto: selectedNote.texto_sanitizado,
        },
        null,
        2
      );
      document.getElementById("api-curl-preview").textContent = buildCurlCommand(
        ep,
        document.getElementById("api-payload-input").value
      );
    }
  });

  // Decisiones médicas R7
  document.querySelectorAll(".decision-buttons button").forEach((btn) => {
    btn.addEventListener("click", () => submitDoctorDecision(btn.getAttribute("data-decision")));
  });

  document.getElementById("btn-jump-audit").addEventListener("click", () => {
    switchTab("science");
    document.getElementById("audit-history-card").scrollIntoView({ behavior: "smooth" });
  });

  document.getElementById("btn-open-all-stress").addEventListener("click", () => {
    switchTab("console");
    setDataset("estres");
    setFilter("todas");
  });

  document.getElementById("btn-refresh-history").addEventListener("click", refreshDoctorHistory);
}

document.addEventListener("DOMContentLoaded", () => {
  setupInteractions();
  loadAllData();
});
