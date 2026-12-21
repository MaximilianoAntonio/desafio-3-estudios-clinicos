const CRITERION_LABELS = {
  edad: "Edad 40–75 años",
  diagnostico: "DM2 ≥ 1 año (E11)",
  hba1c: "HbA1c 7,5–10,0 %",
  embarazo: "Embarazo",
  renal: "IRC grave (VFG < 30)",
  insulina: "Uso de insulina",
  otro_estudio: "Otro estudio < 6m",
};

const CRITERION_TAGS = {
  edad: "I1",
  diagnostico: "I2",
  hba1c: "I3",
  embarazo: "E1",
  renal: "E2",
  insulina: "E3",
  otro_estudio: "E4",
};

const CRITERION_LOINC = {
  edad: "30525-0",
  diagnostico: "11348-0",
  hba1c: "4548-4",
  embarazo: "2106-3",
  renal: "62238-1",
  insulina: "10160-0",
  otro_estudio: "11329-0",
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
    title: "privacy.py · Firewall PII pre-inferencia (CA3 / R6)",
    body: "Oculta bloques de contacto, nombres, teléfonos, correos y RUT/RUN chilenos (con dígito verificador válido o inválido) antes de ejecutar el motor clínico o un LLM opcional. 10 de 10 notas con PII ocultadas y 0 fugas.",
  },
  engine: {
    title: "local_hybrid.py + ml_models.py · Motor neuro-simbólico local",
    body: "Combina embeddings locales char_wb (3–5) TF-IDF + TruncatedSVD L2 resistentes a typos, alcance de negación NegEx, atribución paciente vs. familia, CIE-10 (E11/E10) y tablas Norma N°231 a USD 0,00 por nota.",
  },
  verifier: {
    title: "verifier.py · Verificación de citas literales y abstención selectiva (CA1 / CA2)",
    body: "Verifica mecánicamente que toda cita sea subcadena exacta de la nota original (408/408 literales), exige cita vacía en sin_info y deriva a revisar ante cualquier dato faltante u outlier (0/10 candidatos perdidos).",
  },
  alerts: {
    title: "alerts.py + hl7_export.py + remediation.py · Aviso, auditoría y exportación HL7 (CA6 / R7)",
    body: "Redacta el aviso al médico usando solo PAC-### (máx. 29/60 palabras), persiste decisiones médicas en JSONL append-only y exporta en estándar HL7 FHIR R4 (con códigos LOINC y ServiceRequest) y HL7 v2.5.1 dejando constancia explícita de la decisión tomada con 0 PII.",
  },
};

const API_ENDPOINTS = [
  { id: "health", method: "GET", path: "/api/health", desc: "Estado del servicio, motor activo y costo por nota" },
  {
    id: "evaluar-nota",
    method: "POST",
    path: "/api/evaluar-nota",
    desc: "Tamizar una nota clínica libre con firewall PII y 7 criterios",
    defaultBody: {
      paciente_id: "PAC-999",
      sexo_biologico_codigo: "2",
      medico_id: "MED-01",
      motor: "local",
      texto: SANDBOX_PRESETS.pii_negation.texto,
    },
  },
  { id: "notas", method: "GET", path: "/api/notas", desc: "Cohorte oficial de 60 notas tamizadas" },
  { id: "datos-faltantes", method: "GET", path: "/api/datos-faltantes", desc: "Bandeja del equipo científico con códigos LOINC y ServiceRequest (HU3)" },
  { id: "evaluacion", method: "GET", path: "/api/evaluacion", desc: "Benchmark U_clin de 5 modelos, curva de abstención R5 y garantías CA1–CA6" },
  { id: "adversarias", method: "GET", path: "/api/adversarias", desc: "Suite adversaria de 12 notas (negaciones, abreviaturas, CIE-10)" },
  { id: "casos-estres", method: "GET", path: "/api/casos-estres", desc: "Batería de 24 casos de estrés, outliers y fallos reales" },
  { id: "chilegen-estres", method: "GET", path: "/api/chilegen-estres", desc: "Cohorte OOD de 30 casos sintéticos chilenos (ChileGen Clínico MINSAL/CL-Core)" },
  { id: "fallos-documentados", method: "GET", path: "/api/fallos-documentados", desc: "3 fallos reales del asistente para la defensa" },
  {
    id: "decision",
    method: "POST",
    path: "/api/alertas/NOTA-003/decision",
    desc: "Registrar decisión auditable del médico (visto, acepto_evaluar, descarto)",
    defaultBody: { estado: "visto", medico_id: "MED-04", comentario: "Revisado desde API" },
  },
  { id: "historial", method: "GET", path: "/api/alertas/historial", desc: "Historial JSONL de decisiones médicas (R7)" },
  { id: "hl7-fhir", method: "GET", path: "/api/exportar/hl7/NOTA-025?formato=fhir", desc: "Exportar nota en HL7 FHIR R4 (LOINC, ServiceRequest HU3 y Provenance R7)" },
  { id: "hl7-v2", method: "GET", path: "/api/exportar/hl7/NOTA-003?formato=v2", desc: "Exportar nota y decisión médica en HL7 v2.5.1 (ORU^R01, 0 PII)" },
  {
    id: "hl7-custom",
    method: "POST",
    path: "/api/exportar/hl7",
    desc: "Tamizar nota libre y exportar en HL7 FHIR R4 o HL7 v2.5.1 con decisión tomada",
    defaultBody: {
      paciente_id: "PAC-988",
      sexo_biologico_codigo: "1",
      medico_id: "MED-01",
      motor: "local",
      formato: "fhir",
      estado_decision: "acepto_evaluar",
      comentario_decision: "Confirmado para conversar en control",
      texto: SANDBOX_PRESETS.pii_negation.texto,
    },
  },
];

let allNotes = [];
let adversarialNotes = [];
let stressNotes = [];
let chilegenNotes = [];
let documentedFailures = [];
let lastEvalData = null;
let scienceChartMode = "uclin";
let currentDataset = "oficiales";
let currentFilter = "todas";
let selectedDoctor = "";
let searchQuery = "";
let selectedNote = null;
let pinnedCriterionKey = null;
let hoveredCriterionKey = null;
let hoveredMedCita = null;
let drawerFormat = "json";
const drawerHl7Cache = {};
let lastSandboxResult = null;
let lastSandboxRequest = null;
let lastSandboxHl7 = { fhir: null, v2: null };
let sandboxMode = "clinical";
let apiOutputMode = "resp";
let activeEndpoint = API_ENDPOINTS[0];

function escapeHtml(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function fmtSigned(num, decimals = 2) {
  const n = Number(num || 0);
  const absStr = Math.abs(n).toFixed(decimals).replace(".", ",");
  if (n > 0) return `+${absStr}`;
  if (n < 0) return `−${absStr}`;
  return `0,${"0".repeat(decimals)}`;
}

function setVisible(el, visible) {
  if (!el) return;
  el.hidden = !visible;
  el.style.display = visible ? "" : "none";
}

function outcomeDotClass(outcome) {
  if (outcome === "candidato") return "dot dot-green";
  if (outcome === "revisar") return "dot dot-amber";
  return "dot dot-red";
}

function verdictPillClass(outcome) {
  if (outcome === "candidato") return "verdict-pill verdict-green";
  if (outcome === "revisar") return "verdict-pill verdict-amber";
  return "verdict-pill verdict-red";
}

function criterionDotClass(tipo, estado) {
  if (estado === "no_aplica") return "dot dot-blue";
  if (estado === "sin_info") return "dot dot-amber";
  if (tipo === "inclusion") return estado === "cumple" ? "dot dot-green" : "dot dot-red";
  return estado === "no_cumple" ? "dot dot-green" : "dot dot-red";
}

function spanToneClass(tipo, estado) {
  if (estado === "no_aplica") return "tone-blue";
  if (estado === "sin_info") return "";
  if (tipo === "inclusion") return estado === "cumple" ? "tone-green" : "tone-red";
  return estado === "no_cumple" ? "tone-green" : "tone-red";
}

function downloadTextFile(filename, content, mimeType) {
  const blob = new Blob([content], { type: mimeType });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 500);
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
      }, 1300);
    }
  } catch {
    if (btnEl) {
      btnEl.textContent = "Sin permiso";
      setTimeout(() => {
        btnEl.textContent = originalLabel;
      }, 1300);
    }
  }
}

// =========================================================================
// Pestañas accesibles + contexto limpio (oculta KPIs en Nota libre y API)
// =========================================================================
function switchTab(tabName) {
  const tabs = Array.from(document.querySelectorAll(".nav-tab"));
  tabs.forEach((t) => {
    const active = t.getAttribute("data-tab") === tabName;
    t.classList.toggle("active", active);
    t.setAttribute("aria-selected", String(active));
    t.tabIndex = active ? 0 : -1;
    const panel = document.getElementById(t.getAttribute("aria-controls"));
    if (panel) panel.hidden = !active;
  });

  const strips = document.getElementById("global-context-strips");
  setVisible(strips, tabName === "console" || tabName === "science");
}

function setupTabs() {
  const tabs = Array.from(document.querySelectorAll(".nav-tab"));
  tabs.forEach((tab, idx) => {
    tab.addEventListener("click", () => switchTab(tab.getAttribute("data-tab")));
    tab.addEventListener("keydown", (e) => {
      let next = null;
      if (e.key === "ArrowRight") next = (idx + 1) % tabs.length;
      if (e.key === "ArrowLeft") next = (idx - 1 + tabs.length) % tabs.length;
      if (e.key === "Home") next = 0;
      if (e.key === "End") next = tabs.length - 1;
      if (next !== null) {
        e.preventDefault();
        tabs[next].focus();
        switchTab(tabs[next].getAttribute("data-tab"));
      }
    });
  });
}

// =========================================================================
// Momento 1: Evidencia Bidireccional en Vivo [I1–E4] sobre Hoja Clínica
// =========================================================================
function renderSanitizedTextWithEvidence(note, focusedKey, medCita = null) {
  const text = note.texto_sanitizado || "";
  const piiTokenRe = /(\[(?:CONTACTO|NOMBRE|TELEFONO|CORREO|RUT|PII)_OCULTO\])/g;
  const formatPlain = (seg) => escapeHtml(seg).replace(piiTokenRe, '<span class="pii-chip">$1</span>');

  if (medCita) {
    const mIdx = text.indexOf(medCita);
    if (mIdx !== -1) {
      return (
        formatPlain(text.slice(0, mIdx)) +
        `<mark class="evidence-span tone-med is-focused" title="Medicamento activo detectado (extra informativo)">${formatPlain(text.slice(mIdx, mIdx + medCita.length))}<sup class="evidence-tag mono">MED</sup></mark>` +
        formatPlain(text.slice(mIdx + medCita.length))
      );
    }
  }

  if (!note || !note.criterios) return formatPlain(text);

  const rawHits = [];
  for (const key of CRITERION_ORDER) {
    const c = note.criterios[key];
    if (!c || !c.cita) continue;
    const idx = text.indexOf(c.cita);
    if (idx === -1) continue;
    rawHits.push({ start: idx, end: idx + c.cita.length, key, tipo: c.tipo, estado: c.estado });
  }
  if (rawHits.length === 0) return formatPlain(text);

  rawHits.sort((a, b) => a.start - b.start || b.end - a.end);

  // Fusionar intervalos idénticos o solapados (ej. edad [I1] + embarazo no_aplica [E1] en misma oración)
  const merged = [];
  for (const h of rawHits) {
    const prev = merged[merged.length - 1];
    if (prev && h.start < prev.end) {
      prev.end = Math.max(prev.end, h.end);
      if (!prev.keys.includes(h.key)) prev.keys.push(h.key);
      // Priorizar tono de fallo (rojo) > inclusión/exclusión cumplida (verde) > no_aplica (azul)
      const rank = { "tone-red": 3, "tone-green": 2, "tone-blue": 1, "": 0 };
      const candTone = spanToneClass(h.tipo, h.estado);
      if (rank[candTone] > rank[prev.tone]) prev.tone = candTone;
    } else {
      merged.push({
        start: h.start,
        end: h.end,
        keys: [h.key],
        tone: spanToneClass(h.tipo, h.estado),
      });
    }
  }

  let out = "";
  let cursor = 0;
  for (const sp of merged) {
    out += formatPlain(text.slice(cursor, sp.start));
    const isFocused = Boolean(focusedKey && sp.keys.includes(focusedKey));
    const tags = sp.keys.map((k) => CRITERION_TAGS[k]).join("·");
    const segHtml = formatPlain(text.slice(sp.start, sp.end));
    out += `<mark class="evidence-span ${sp.tone}${isFocused ? " is-focused" : ""}" tabindex="0" role="button" data-crit-keys="${escapeHtml(sp.keys.join(","))}" title="Evidencia literal [${escapeHtml(tags)}] · clic para enfocar criterio">${segHtml}<sup class="evidence-tag mono">${escapeHtml(tags)}</sup></mark>`;
    cursor = sp.end;
  }
  out += formatPlain(text.slice(cursor));
  return out;
}

function effectiveCriterionKey() {
  return hoveredCriterionKey || pinnedCriterionKey;
}

function syncEvidenceHighlight(scrollRight = false) {
  const key = effectiveCriterionKey();
  const noteEl = document.getElementById("sanitized-note");
  if (noteEl) {
    noteEl.classList.toggle("has-active-focus", Boolean(key));
    noteEl.querySelectorAll(".evidence-span").forEach((mark) => {
      const keys = (mark.getAttribute("data-crit-keys") || "").split(",").filter(Boolean);
      mark.classList.toggle("is-focused", Boolean(key && keys.includes(key)));
    });
  }

  const critEl = document.getElementById("criteria-list");
  if (critEl) {
    critEl.querySelectorAll(".criterion-item").forEach((el) => {
      const active = Boolean(key && el.getAttribute("data-crit") === key);
      el.classList.toggle("highlighted", active);
      if (active && scrollRight) {
        el.scrollIntoView({ behavior: "smooth", block: "nearest" });
      }
    });
  }
}

function bindEvidenceSpanEvents(containerEl, note) {
  if (!containerEl) return;
  containerEl.querySelectorAll(".evidence-span").forEach((mark) => {
    const keys = (mark.getAttribute("data-crit-keys") || "").split(",").filter(Boolean);
    if (keys.length === 0) return;
    const handleActivate = () => {
      const currentIdx = keys.indexOf(pinnedCriterionKey);
      pinnedCriterionKey = currentIdx === -1 ? keys[0] : keys[(currentIdx + 1) % keys.length];
      hoveredCriterionKey = null;
      syncEvidenceHighlight(true);
    };
    mark.addEventListener("mouseenter", () => {
      hoveredCriterionKey = keys[0];
      syncEvidenceHighlight(false);
    });
    mark.addEventListener("mouseleave", () => {
      hoveredCriterionKey = null;
      syncEvidenceHighlight(false);
    });
    mark.addEventListener("click", handleActivate);
    mark.addEventListener("keydown", (e) => {
      if (e.key === "Enter" || e.key === " ") {
        e.preventDefault();
        handleActivate();
      }
    });
  });
}

function setFocusedCriterion(note, key, scrollRight = false) {
  pinnedCriterionKey = key;
  hoveredCriterionKey = null;
  syncEvidenceHighlight(scrollRight);
}

// =========================================================================
// Vista 1: Consola del Médico
// =========================================================================
function getCurrentPool() {
  if (currentDataset === "adversarias") return adversarialNotes;
  if (currentDataset === "estres") return stressNotes;
  if (currentDataset === "chilegen") return chilegenNotes;
  return allNotes;
}

function getFilteredNotes() {
  return getCurrentPool().filter((n) => {
    if (selectedDoctor && currentDataset === "oficiales" && n.medico_id !== selectedDoctor) {
      return false;
    }
    if (searchQuery) {
      const q = searchQuery.toLowerCase();
      const hay = `${n.nota_id} ${n.paciente_id} ${n.medico_id} ${n.descripcion_adversaria || ""}`.toLowerCase();
      if (!hay.includes(q)) return false;
    }
    if (currentFilter === "candidato") return n.resultado === "candidato";
    if (currentFilter === "revisar") return n.resultado === "revisar";
    if (currentFilter === "no_candidato") return n.resultado === "no_candidato";
    if (currentFilter === "pii") return Boolean(n.pii_resumen && n.pii_resumen.tiene_pii);
    if (currentFilter === "violeta") return Boolean(n.tiene_alerta_fallo);
    return true;
  });
}

function setDataset(ds) {
  currentDataset = ds;
  document.querySelectorAll(".segmented .seg-btn[data-dataset]").forEach((b) => {
    const active = b.getAttribute("data-dataset") === ds;
    b.classList.toggle("active", active);
    b.setAttribute("aria-pressed", String(active));
  });
  const docSel = document.getElementById("doctor-filter");
  if (docSel) docSel.disabled = ds !== "oficiales";
  const filtered = getFilteredNotes();
  renderNoteList();
  if (filtered.length > 0) selectNote(filtered[0]);
}

function setFilter(flt) {
  currentFilter = flt;
  document.querySelectorAll(".filter-link").forEach((b) => {
    const active = b.getAttribute("data-filter") === flt;
    b.classList.toggle("active", active);
    b.setAttribute("aria-pressed", String(active));
  });
  const filtered = getFilteredNotes();
  renderNoteList();
  if (filtered.length > 0) selectNote(filtered[0]);
}

function renderNoteList() {
  const listEl = document.getElementById("note-list");
  const countEl = document.getElementById("list-count");
  const filtered = getFilteredNotes();
  countEl.textContent = String(filtered.length);

  if (filtered.length === 0) {
    listEl.innerHTML = `
      <div class="empty-state">
        <p class="small muted m0">Sin notas para este filtro</p>
        <button type="button" id="btn-reset-filters" class="btn-secondary small">Restablecer</button>
      </div>
    `;
    document.getElementById("btn-reset-filters")?.addEventListener("click", () => {
      selectedDoctor = "";
      searchQuery = "";
      document.getElementById("doctor-filter").value = "";
      document.getElementById("search-input").value = "";
      setFilter("todas");
    });
    return;
  }

  listEl.innerHTML = filtered
    .map((n) => {
      const active = selectedNote && selectedNote.nota_id === n.nota_id ? "active" : "";
      const dotCls = n.tiene_alerta_fallo ? "dot dot-sentinel" : outcomeDotClass(n.resultado);
      const rightHint = n.tiene_alerta_fallo
        ? "centinela"
        : n.pii_resumen && n.pii_resumen.tiene_pii
        ? "PII"
        : n.medico_id;
      return `
        <button type="button" class="note-row ${active}" data-note-id="${escapeHtml(n.nota_id)}" role="option" aria-selected="${active ? "true" : "false"}">
          <div class="note-row-top">
            <span class="note-row-id"><span class="${dotCls}" aria-hidden="true"></span>${escapeHtml(n.nota_id)}</span>
            <span class="mono muted small">${escapeHtml(n.paciente_id)}</span>
          </div>
          <div class="note-row-sub">
            <span>${escapeHtml(n.resultado_display)}</span>
            <span class="mono">${escapeHtml(rightHint)}</span>
          </div>
        </button>
      `;
    })
    .join("");

  listEl.querySelectorAll(".note-row").forEach((btn) => {
    btn.addEventListener("click", () => {
      const found = filtered.find((x) => x.nota_id === btn.getAttribute("data-note-id"));
      if (found) selectNote(found);
    });
  });
}

function selectNote(note) {
  selectedNote = note;
  pinnedCriterionKey = null;
  hoveredCriterionKey = null;
  hoveredMedCita = null;
  renderNoteList();
  renderDetail(note);
}

async function refreshNoteDrawerContent(note) {
  if (!note) return;
  const epEl = document.getElementById("note-json-endpoint");
  const codeEl = document.getElementById("note-json-code");

  if (drawerFormat === "json") {
    const epLabel =
      currentDataset === "adversarias"
        ? "GET /api/adversarias"
        : currentDataset === "estres"
        ? "GET /api/casos-estres"
        : currentDataset === "chilegen"
        ? "GET /api/chilegen-estres"
        : "GET /api/notas";
    epEl.textContent = epLabel;
    codeEl.textContent = JSON.stringify(note, null, 2);
    return;
  }

  const fmt = drawerFormat;
  const path = `/api/exportar/hl7/${encodeURIComponent(note.nota_id)}?formato=${fmt}`;
  epEl.textContent = `GET ${path}`;
  const cacheKey = `${note.nota_id}:${fmt}`;
  if (drawerHl7Cache[cacheKey]) {
    codeEl.textContent = drawerHl7Cache[cacheKey];
    return;
  }

  codeEl.textContent = `Generando exportación estándar HL7 (${fmt.toUpperCase()})`;
  try {
    const resp = await fetch(path);
    if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
    const content = fmt === "fhir" ? JSON.stringify(await resp.json(), null, 2) : await resp.text();
    drawerHl7Cache[cacheKey] = content;
    if (selectedNote && selectedNote.nota_id === note.nota_id && drawerFormat === fmt) {
      codeEl.textContent = content;
    }
  } catch (err) {
    codeEl.textContent = `Error al exportar HL7: ${err.message}`;
  }
}

function setDrawerFormat(fmt) {
  drawerFormat = fmt;
  document.querySelectorAll("[data-drawer-fmt]").forEach((b) => {
    const active = b.getAttribute("data-drawer-fmt") === fmt;
    b.classList.toggle("active", active);
    b.setAttribute("aria-pressed", String(active));
  });
  if (selectedNote) refreshNoteDrawerContent(selectedNote);
}

function renderDetail(note) {
  const cie = note.cie10_codigo ? `CIE-10 ${note.cie10_codigo}` : "Sin CIE-10";
  document.getElementById("detail-meta").textContent =
    `${note.nota_id} · ${note.paciente_id} · ${note.medico_id} · ${note.sexo_biologico_valor} · ${cie}`;

  document.getElementById("detail-title").textContent =
    note.descripcion_adversaria || "Hoja clínica sanitizada";

  document.getElementById("detail-verdict").innerHTML =
    `<span class="${verdictPillClass(note.resultado)}"><span class="${outcomeDotClass(note.resultado)}" aria-hidden="true"></span>${escapeHtml(note.resultado_display)}</span>`;

  refreshNoteDrawerContent(note);

  const piiBanner = document.getElementById("pii-banner");
  if (note.pii_resumen && note.pii_resumen.tiene_pii) {
    const porTipoEntries = Object.entries(note.pii_resumen.por_tipo || {});
    const breakdown = porTipoEntries.length > 0
      ? porTipoEntries.map(([k, v]) => `${v} ${k}`).join(", ")
      : (note.pii_resumen.tipos_ocultados || []).join(", ");
    const detailSuffix = breakdown ? ` (${escapeHtml(breakdown)})` : "";
    piiBanner.innerHTML = `<span>Firewall PII: ${note.pii_resumen.total_entidades} entidades ocultadas${detailSuffix}</span><span class="mono small">0 fugas</span>`;
    setVisible(piiBanner, true);
  } else {
    piiBanner.innerHTML = "";
    setVisible(piiBanner, false);
  }

  const warnEl = document.getElementById("detail-warnings");
  const findings = note.hallazgos_diagnosticos || [];
  if (note.advertencias && note.advertencias.length > 0 && findings.length === 0) {
    warnEl.textContent = note.advertencias.join(" ");
    setVisible(warnEl, true);
  } else {
    warnEl.textContent = "";
    setVisible(warnEl, false);
  }

  renderRemediationPanel(document.getElementById("remediation-panel"), note);

  const noteEl = document.getElementById("sanitized-note");
  noteEl.innerHTML = renderSanitizedTextWithEvidence(note, effectiveCriterionKey());
  bindEvidenceSpanEvents(noteEl, note);

  document.getElementById("baseline-compare").textContent = note.baseline_resultado
    ? `Regla simple: ${note.baseline_resultado}`
    : "";

  document.getElementById("alert-text").textContent = note.aviso_medico.texto;
  document.getElementById("alert-word-count").textContent =
    `${note.aviso_medico.conteo_palabras} / 60 palabras`;

  const rev = note.aviso_medico.estado_revision || "pendiente";
  document.getElementById("decision-status").textContent = rev;
  const sealEl = document.getElementById("decision-seal");
  if (sealEl) {
    const isDecided = rev !== "pendiente";
    sealEl.classList.toggle("is-decided", isDecided);
    sealEl.textContent = isDecided
      ? `Decisión tomada: ${rev} · ${note.medico_id}`
      : "Pendiente de decisión médica";
  }

  const isReadOnly = currentDataset !== "oficiales";
  document.querySelectorAll(".decision-buttons button").forEach((b) => {
    const sel = b.getAttribute("data-decision") === rev;
    b.classList.toggle("selected", sel);
    b.setAttribute("aria-pressed", String(sel));
    b.disabled = isReadOnly;
  });

  const renderGroup = (label, keys) => {
    const rows = keys
      .map((k) => {
        const c = note.criterios[k];
        const hl = effectiveCriterionKey() === k ? "highlighted" : "";
        const tag = CRITERION_TAGS[k];
        const loinc = CRITERION_LOINC[k];
        const spanMeta =
          c.cita && c.start_char !== null && c.start_char !== undefined
            ? `chars ${c.start_char}–${c.end_char}`
            : c.estado === "sin_info"
            ? "ServiceRequest HU3"
            : "";
        const quote = c.cita
          ? `<div class="criterion-quote">«${escapeHtml(c.cita)}»</div>`
          : `<div class="criterion-just">${escapeHtml(c.justificacion)}</div>`;
        return `
          <button type="button" class="criterion-item ${hl}" data-crit="${k}">
            <div class="criterion-top">
              <span class="criterion-name">
                <span class="${criterionDotClass(c.tipo, c.estado)}" aria-hidden="true"></span>
                <span class="crit-code-tag">${escapeHtml(tag)}</span>
                <span>${escapeHtml(CRITERION_LABELS[k])}</span>
              </span>
              <span class="criterion-state">${escapeHtml(c.etiqueta_humana)}</span>
            </div>
            <div class="criterion-meta-row">
              <span>LOINC ${escapeHtml(loinc)}</span>
              <span>${escapeHtml(spanMeta)}</span>
            </div>
            ${quote}
          </button>
        `;
      })
      .join("");
    return `<div class="criteria-group-label">${label}</div>${rows}`;
  };

  const critEl = document.getElementById("criteria-list");
  critEl.innerHTML =
    renderGroup("Inclusión (I1–I3)", INCLUSION_KEYS) +
    renderGroup("Exclusión (E1–E4)", EXCLUSION_KEYS);

  critEl.onmouseleave = () => {
    hoveredCriterionKey = null;
    syncEvidenceHighlight(false);
  };

  critEl.querySelectorAll(".criterion-item").forEach((btn) => {
    const key = btn.getAttribute("data-crit");
    btn.addEventListener("mouseenter", () => {
      hoveredCriterionKey = key;
      syncEvidenceHighlight(false);
    });
    btn.addEventListener("focus", () => {
      hoveredCriterionKey = key;
      syncEvidenceHighlight(false);
    });
    btn.addEventListener("blur", () => {
      if (hoveredCriterionKey === key) {
        hoveredCriterionKey = null;
        syncEvidenceHighlight(false);
      }
    });
    btn.addEventListener("click", () => {
      pinnedCriterionKey = pinnedCriterionKey === key ? null : key;
      hoveredCriterionKey = null;
      syncEvidenceHighlight(false);
      if (pinnedCriterionKey) {
        const focusedMark = document.querySelector("#sanitized-note .evidence-span.is-focused");
        focusedMark?.scrollIntoView({ behavior: "smooth", block: "nearest" });
      }
    });
  });

  syncEvidenceHighlight(false);
  renderMedicationsExtra(note);
}

function renderMedicationsExtra(note) {
  const listEl = document.getElementById("meds-extra-list");
  const badgeEl = document.getElementById("meds-extra-badge");
  if (!listEl) return;

  const meds = note.medicamentos_detectados || [];
  if (badgeEl) {
    badgeEl.textContent = meds.length > 0 ? `${meds.length} · extra (no evalúa EST-01)` : "Extra · fuera de criterios";
  }

  if (meds.length === 0) {
    listEl.innerHTML = `<div class="meds-extra-empty small muted">Sin fármacos activos mencionados en la nota</div>`;
    return;
  }

  listEl.innerHTML = meds
    .map((m, idx) => {
      const dotCls = m.es_insulina ? "dot dot-red" : "dot dot-med";
      const insTag = m.es_insulina ? `<span class="med-ins-tag mono">Insulina</span>` : "";
      const dose = m.dosis_esquema
        ? `<div class="med-extra-dose mono">${escapeHtml(m.dosis_esquema)}</div>`
        : "";
      return `
        <button type="button" class="med-extra-item" data-med-idx="${idx}" title="Pase el mouse para resaltar «${escapeHtml(m.cita)}» en la hoja">
          <div class="med-extra-top">
            <span class="med-extra-name"><span class="${dotCls}" aria-hidden="true"></span>${escapeHtml(m.nombre)}</span>
            ${insTag}
          </div>
          ${dose}
        </button>
      `;
    })
    .join("");

  const applyMedHover = (medObj) => {
    hoveredMedCita = medObj ? medObj.cita : null;
    const noteEl = document.getElementById("sanitized-note");
    if (!noteEl) return;
    if (hoveredMedCita) {
      noteEl.innerHTML = renderSanitizedTextWithEvidence(note, null, hoveredMedCita);
      noteEl.classList.add("has-active-focus");
    } else {
      noteEl.innerHTML = renderSanitizedTextWithEvidence(note, effectiveCriterionKey(), null);
      bindEvidenceSpanEvents(noteEl, note);
      syncEvidenceHighlight(false);
    }
  };

  listEl.onmouseleave = () => {
    if (hoveredMedCita) {
      listEl.querySelectorAll(".med-extra-item.highlighted").forEach((x) => x.classList.remove("highlighted"));
      applyMedHover(null);
    }
  };

  listEl.querySelectorAll(".med-extra-item").forEach((btn) => {
    const idx = Number(btn.getAttribute("data-med-idx"));
    const med = meds[idx];
    btn.addEventListener("mouseenter", () => {
      listEl.querySelectorAll(".med-extra-item.highlighted").forEach((x) => x.classList.remove("highlighted"));
      btn.classList.add("highlighted");
      applyMedHover(med);
    });
    btn.addEventListener("focus", () => {
      listEl.querySelectorAll(".med-extra-item.highlighted").forEach((x) => x.classList.remove("highlighted"));
      btn.classList.add("highlighted");
      applyMedHover(med);
    });
    btn.addEventListener("blur", () => {
      btn.classList.remove("highlighted");
      applyMedHover(null);
    });
    btn.addEventListener("click", () => {
      applyMedHover(med);
      const mark = document.querySelector("#sanitized-note .evidence-span.tone-med");
      mark?.scrollIntoView({ behavior: "smooth", block: "nearest" });
    });
  });
}

function renderRemediationPanel(panelEl, note, prefix = "main") {
  if (!panelEl) return;
  const findings = note.hallazgos_diagnosticos || [];
  if (findings.length === 0) {
    panelEl.innerHTML = "";
    setVisible(panelEl, false);
    return;
  }
  setVisible(panelEl, true);
  panelEl.innerHTML = findings
    .map((f, idx) => {
      const isMissing = f.tipo_alerta === "dato_faltante";
      return `
        <div class="finding-card ${isMissing ? "finding-missing" : ""}">
          <div class="finding-top">
            <span class="finding-title">${escapeHtml(f.titulo)}</span>
            <span class="mono small muted">${escapeHtml(f.codigo)}</span>
          </div>
          <p class="finding-text">${escapeHtml(f.diagnostico)} ${escapeHtml(f.solucion_propuesta)}</p>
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
        statusEl.textContent = "Simulando";
        previewEl.hidden = false;
        previewEl.textContent = "Re-evaluando vía POST /api/evaluar-nota";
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
          if (!resp.ok) throw new Error("Error en simulación");
          const sim = await resp.json();
          statusEl.textContent = "Simulación completada (nota original intacta)";
          previewEl.innerHTML = `
            <div><strong>${escapeHtml(note.resultado_display)} &rarr; ${escapeHtml(sim.resultado_display)}</strong></div>
            <div class="muted">${escapeHtml(sim.texto_sanitizado)}</div>
            <div><strong>Aviso (${sim.aviso_medico.conteo_palabras} palabras):</strong> ${escapeHtml(sim.aviso_medico.texto)}</div>
          `;
        } catch (err) {
          statusEl.textContent = err.message;
        }
      } else if (f.solicitud_clinica_sugerida) {
        previewEl.hidden = false;
        previewEl.innerHTML = `<div class="mono">${escapeHtml(f.solicitud_clinica_sugerida)}</div>`;
        await copyText(f.solicitud_clinica_sugerida, null, "");
        statusEl.textContent = "Solicitud copiada";
      }
    });
  });
}

async function submitDoctorDecision(estado) {
  if (!selectedNote || currentDataset !== "oficiales") return;
  const statusEl = document.getElementById("decision-status");
  statusEl.textContent = "Guardando";
  try {
    const res = await fetch(`/api/alertas/${encodeURIComponent(selectedNote.nota_id)}/decision`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ estado, medico_id: selectedNote.medico_id }),
    });
    if (!res.ok) throw new Error("Error al guardar");
    const rec = await res.json();
    selectedNote.aviso_medico.estado_revision = rec.estado;
    delete drawerHl7Cache[`${selectedNote.nota_id}:fhir`];
    delete drawerHl7Cache[`${selectedNote.nota_id}:v2`];
    renderDetail(selectedNote);
    await refreshDoctorHistory();
  } catch (err) {
    statusEl.textContent = err.message;
  }
}

// =========================================================================
// Momento 2: Gráfico SVG principal en Equipo Científico (U_clin | Abstención R5)
// =========================================================================
function renderUclinSvg(evalData) {
  const models = [
    evalData.comparacion_modelos.asistente,
    evalData.comparacion_modelos.ml_estructurado_selectivo,
    evalData.comparacion_modelos.regla_negacion_basica,
    evalData.comparacion_modelos.ml_texto_puro,
    evalData.comparacion_modelos.regla_simple,
  ].filter(Boolean);

  const w = 760;
  const h = 288;
  const xLeft = 280;
  const xRight = 640;
  const vMin = -2.5;
  const vMax = 1.15;
  const sx = (v) => xLeft + ((v - vMin) / (vMax - vMin)) * (xRight - xLeft);
  const x0 = sx(0);

  let svg = `<svg viewBox="0 0 ${w} ${h}" role="img" aria-label="Comparación de utilidad clínica U_clin con intervalos de confianza al 95 %">`;
  svg += `<text x="12" y="22" font-size="12" font-weight="500" fill="#171716">Utilidad clínica asimétrica U_clin (30 notas etiquetadas · IC 95 % bootstrap)</text>`;

  for (const t of [-2.0, -1.0, 0.0, 1.0]) {
    const tx = sx(t);
    const stroke = t === 0 ? "#4f4f4c" : "#e5e5e0";
    const dash = t === 0 ? ' stroke-dasharray="4,3"' : "";
    svg += `<line x1="${tx.toFixed(1)}" y1="40" x2="${tx.toFixed(1)}" y2="252" stroke="${stroke}" stroke-width="1"${dash}/>`;
    svg += `<text x="${tx.toFixed(1)}" y="272" text-anchor="middle" font-family="IBM Plex Mono,monospace" font-size="11" fill="#6b6b66">${fmtSigned(t, 1)}</text>`;
  }

  models.forEach((m, i) => {
    const cy = 66 + i * 42;
    const u = Number(m.utilidad_clinica_u_clin);
    const [lo, hi] = m.u_clin_ic95 || [u, u];
    const bx = Math.min(x0, sx(u));
    const bw = Math.max(3, Math.abs(sx(u) - x0));
    const fill = i === 0 ? "#0f766e" : "#a3a39e";
    const shortName = m.modelo.replace(" (Local)", "").replace(" (Ablación)", "");

    svg += `<text x="268" y="${cy + 4}" text-anchor="end" font-size="12" font-weight="${i === 0 ? "500" : "400"}" fill="${i === 0 ? "#171716" : "#4f4f4c"}">${escapeHtml(shortName)}</text>`;
    svg += `<rect x="${bx.toFixed(1)}" y="${cy - 10}" width="${bw.toFixed(1)}" height="20" rx="4" fill="${fill}"/>`;

    const xLo = sx(lo);
    const xHi = sx(hi);
    svg += `<line x1="${xLo.toFixed(1)}" y1="${cy}" x2="${xHi.toFixed(1)}" y2="${cy}" stroke="#171716" stroke-width="1.4"/>`;
    svg += `<line x1="${xLo.toFixed(1)}" y1="${cy - 4}" x2="${xLo.toFixed(1)}" y2="${cy + 4}" stroke="#171716" stroke-width="1.4"/>`;
    svg += `<line x1="${xHi.toFixed(1)}" y1="${cy - 4}" x2="${xHi.toFixed(1)}" y2="${cy + 4}" stroke="#171716" stroke-width="1.4"/>`;

    svg += `<text x="652" y="${cy + 4}" font-family="IBM Plex Mono,monospace" font-size="11" fill="${i === 0 ? "#0f766e" : "#4f4f4c"}">${fmtSigned(u, 2)} · CA1 ${m.candidatos_perdidos_ca1}</text>`;
  });

  svg += `</svg>`;
  return svg;
}

function renderAbstentionSvg(evalData) {
  const curve = evalData.curva_abstencion_selectiva;
  if (!curve) return renderUclinSvg(evalData);

  const pts = curve.puntos_umbral_gbdt_oof || [];
  const asstPt = curve.punto_asistente_est01;
  const basePt = curve.punto_regla_simple;

  const w = 760;
  const h = 288;
  const xL = 72;
  const xR = 716;
  const yT = 44;
  const yB = 232;
  const sx = (revRate) => xL + Math.max(0, Math.min(1, revRate)) * (xR - xL);
  const sy = (u) => yB - ((u - -1.6) / (1.2 - -1.6)) * (yB - yT);

  let svg = `<svg viewBox="0 0 ${w} ${h}" role="img" aria-label="Curva de abstención selectiva R5: porcentaje derivado a revisar versus utilidad clínica U_clin">`;
  svg += `<text x="12" y="22" font-size="12" font-weight="500" fill="#171716">Curva de abstención selectiva (R5/CA1): % derivado a revisar vs. utilidad clínica U_clin</text>`;

  for (const uTick of [-1.5, -1.0, -0.5, 0.0, 0.5, 1.0]) {
    const yy = sy(uTick);
    const stroke = uTick === 0 ? "#4f4f4c" : "#e5e5e0";
    const dash = uTick === 0 ? ' stroke-dasharray="4,3"' : "";
    svg += `<line x1="${xL}" y1="${yy.toFixed(1)}" x2="${xR}" y2="${yy.toFixed(1)}" stroke="${stroke}" stroke-width="1"${dash}/>`;
    svg += `<text x="${xL - 8}" y="${(yy + 4).toFixed(1)}" text-anchor="end" font-family="IBM Plex Mono,monospace" font-size="11" fill="#6b6b66">${fmtSigned(uTick, 1)}</text>`;
  }

  for (const rTick of [0, 0.2, 0.4, 0.6, 0.8, 1.0]) {
    const xx = sx(rTick);
    svg += `<line x1="${xx.toFixed(1)}" y1="${yT}" x2="${xx.toFixed(1)}" y2="${yB}" stroke="#efefec" stroke-width="1"/>`;
    svg += `<text x="${xx.toFixed(1)}" y="${yB + 18}" text-anchor="middle" font-family="IBM Plex Mono,monospace" font-size="11" fill="#6b6b66">${Math.round(rTick * 100)} %</text>`;
  }
  svg += `<text x="${(xL + xR) / 2}" y="${h - 8}" text-anchor="middle" font-size="11" fill="#6b6b66">Proporción derivada conservadoramente a «revisar»</text>`;

  if (pts.length > 1) {
    const sorted = [...pts].sort((a, b) => a.tasa_revision - b.tasa_revision);
    const pathD = sorted
      .map((p, idx) => `${idx === 0 ? "M" : "L"} ${sx(p.tasa_revision).toFixed(1)} ${sy(p.utilidad_clinica_u_clin).toFixed(1)}`)
      .join(" ");
    svg += `<path d="${pathD}" fill="none" stroke="#73736e" stroke-width="2"/>`;

    sorted.forEach((p) => {
      const cx = sx(p.tasa_revision);
      const cy = sy(p.utilidad_clinica_u_clin);
      svg += `<circle cx="${cx.toFixed(1)}" cy="${cy.toFixed(1)}" r="4" fill="#ffffff" stroke="#52524e" stroke-width="2"/>`;
      svg += `<text x="${cx.toFixed(1)}" y="${(cy - 9).toFixed(1)}" text-anchor="middle" font-family="IBM Plex Mono,monospace" font-size="10" fill="#6b6b66">τ=${String(p.tau).replace(".", ",")}</text>`;
    });
  }

  if (asstPt) {
    const ax = sx(asstPt.tasa_revision);
    const ay = sy(asstPt.utilidad_clinica_u_clin);
    svg += `<circle cx="${ax.toFixed(1)}" cy="${ay.toFixed(1)}" r="6" fill="#0f766e"/>`;
    svg += `<text x="${(ax + 10).toFixed(1)}" y="${(ay + 4).toFixed(1)}" font-family="IBM Plex Mono,monospace" font-size="11" font-weight="500" fill="#0f766e">Asistente EST-01 (+1,00 · 20 % rev · CA1:0)</text>`;
  }

  if (basePt) {
    const bx = sx(basePt.tasa_revision);
    const by = sy(basePt.utilidad_clinica_u_clin);
    svg += `<circle cx="${bx.toFixed(1)}" cy="${by.toFixed(1)}" r="5" fill="#b91c1c"/>`;
    svg += `<text x="${(bx + 10).toFixed(1)}" y="${(by + 4).toFixed(1)}" font-family="IBM Plex Mono,monospace" font-size="11" fill="#991b1b">Regla simple (−1,40 · 0 % rev · CA1:10)</text>`;
  }

  svg += `</svg>`;
  return svg;
}

function renderScienceMainChart() {
  if (!lastEvalData) return;
  const stage = document.getElementById("science-svg-stage");
  if (!stage) return;
  stage.innerHTML =
    scienceChartMode === "abstention"
      ? renderAbstentionSvg(lastEvalData)
      : renderUclinSvg(lastEvalData);
}

function setScienceChartMode(mode) {
  scienceChartMode = mode;
  document.getElementById("btn-chart-uclin")?.classList.toggle("active", mode === "uclin");
  document.getElementById("btn-chart-uclin")?.setAttribute("aria-pressed", String(mode === "uclin"));
  document.getElementById("btn-chart-abstention")?.classList.toggle("active", mode === "abstention");
  document.getElementById("btn-chart-abstention")?.setAttribute("aria-pressed", String(mode === "abstention"));
  renderScienceMainChart();
}

function renderEvaluationTables(evalData) {
  lastEvalData = evalData;
  const g = evalData.garantias_verificadas;
  const asst = evalData.comparacion_modelos.asistente;
  const bneg = evalData.comparacion_modelos.regla_negacion_basica;
  const base = evalData.comparacion_modelos.regla_simple;

  document.getElementById("kpi-ca1").textContent = `${(asst.retencion_candidatos_ca1 * 100).toFixed(0)} %`;
  document.getElementById("kpi-ca1-sub").textContent = `${10 - g.ca1_candidatos_perdidos} de 10 retenidos`;

  document.getElementById("kpi-uclin").textContent = fmtSigned(asst.utilidad_clinica_u_clin, 2);
  document.getElementById("kpi-uclin-sub").textContent = `vs ${fmtSigned(base.utilidad_clinica_u_clin, 2)} regla simple`;

  document.getElementById("kpi-ca2").textContent = `${(g.ca2_tasa_literalidad * 100).toFixed(0)} %`;
  document.getElementById("kpi-ca3").textContent = `${g.ca3_fugas_pii}`;
  document.getElementById("kpi-ca3-sub").textContent = `${g.ca3_notas_con_pii_detectadas} notas sanitizadas`;

  renderScienceMainChart();

  document.getElementById("tbody-criteria").innerHTML = CRITERION_ORDER.map((k) => {
    const a = (asst.por_criterio[k].exactitud * 100).toFixed(0);
    const n1 = (bneg.por_criterio[k].exactitud * 100).toFixed(0);
    const b0 = (base.por_criterio[k].exactitud * 100).toFixed(0);
    return `
      <tr>
        <th scope="row">
          <div>${escapeHtml(CRITERION_LABELS[k])}</div>
          <span class="loinc-pill">LOINC ${escapeHtml(CRITERION_LOINC[k])}</span>
        </th>
        <td class="num">${a} %</td>
        <td class="num">${n1} %</td>
        <td class="num">${b0} %</td>
      </tr>
    `;
  }).join("");
}

function renderDefenseCards() {
  const wrap = document.getElementById("defense-cards");
  const stressMap = { "FAIL-001": "STRESS-19", "FAIL-002": "STRESS-20", "FAIL-003": "STRESS-21" };
  wrap.innerHTML = documentedFailures
    .map(
      (f) => `
      <div class="clean-list-row">
        <div class="min-w-0">
          <div class="mono small muted">${escapeHtml(f.nota_id)} · Real: ${escapeHtml(f.etiqueta_real)} · Asistente: ${escapeHtml(f.resultado_display)}</div>
          <div style="font-weight:500;margin:4px 0">${escapeHtml(f.categoria_adversaria || f.nota_id)}</div>
          <div class="small muted">${escapeHtml(f.descripcion_adversaria || "")}</div>
        </div>
        <button type="button" class="btn-secondary small btn-inspect-fail" data-stress-id="${escapeHtml(stressMap[f.nota_id] || "STRESS-19")}">Abrir caso</button>
      </div>
    `
    )
    .join("");

  wrap.querySelectorAll(".btn-inspect-fail").forEach((btn) => {
    btn.addEventListener("click", () => {
      switchTab("console");
      setDataset("estres");
      setFilter("todas");
      const found = stressNotes.find((x) => x.nota_id === btn.getAttribute("data-stress-id"));
      if (found) selectNote(found);
      window.scrollTo({ top: 0, behavior: "smooth" });
    });
  });
}

function renderMissingCriteriaTable(missingData) {
  const tbody = document.getElementById("tbody-missing");
  const chips = document.getElementById("missing-summary-chips");
  const rows = (missingData && missingData.notas) || [];

  if (chips && missingData && missingData.resumen_por_criterio) {
    chips.textContent = Object.entries(missingData.resumen_por_criterio)
      .filter(([, count]) => count > 0)
      .map(([k, count]) => `${k}: ${count}`)
      .join(" · ");
  }

  tbody.innerHTML =
    rows.length === 0
      ? '<tr><td colspan="5" class="muted small">Sin criterios pendientes</td></tr>'
      : rows
          .map((item) => {
            const missingHtml = item.criterios_sin_verificar
              .map(
                (c) =>
                  `${escapeHtml(c.nombre)} <span class="loinc-pill">LOINC ${escapeHtml(c.loinc_codigo || CRITERION_LOINC[c.criterio] || "")}</span>`
              )
              .join(" ");
            return `
              <tr>
                <th scope="row" class="mono">${escapeHtml(item.nota_id)} · ${escapeHtml(item.paciente_id)}</th>
                <td class="mono">${escapeHtml(item.medico_id)}</td>
                <td><span class="${outcomeDotClass(item.resultado)}" style="margin-right:8px" aria-hidden="true"></span>${escapeHtml(item.resultado_display)}</td>
                <td>${missingHtml}</td>
                <td class="num">
                  <button type="button" class="quiet-btn btn-copy-req" data-req="${escapeHtml(item.accion_sugerida)}">Copiar</button>
                  <button type="button" class="quiet-btn btn-open-hl7-req" data-note-id="${escapeHtml(item.nota_id)}">HL7 FHIR</button>
                  <button type="button" class="btn-secondary small btn-open-missing" data-note-id="${escapeHtml(item.nota_id)}">Abrir</button>
                </td>
              </tr>
            `;
          })
          .join("");

  tbody.querySelectorAll(".btn-copy-req").forEach((btn) => {
    btn.addEventListener("click", () => copyText(btn.getAttribute("data-req"), btn, "Copiar"));
  });
  tbody.querySelectorAll(".btn-open-hl7-req").forEach((btn) => {
    btn.addEventListener("click", () => {
      const found = allNotes.find((x) => x.nota_id === btn.getAttribute("data-note-id"));
      if (found) {
        switchTab("console");
        setDataset("oficiales");
        setFilter("todas");
        selectNote(found);
        document.getElementById("note-json-drawer").hidden = false;
        setDrawerFormat("fhir");
        window.scrollTo({ top: 0, behavior: "smooth" });
      }
    });
  });
  tbody.querySelectorAll(".btn-open-missing").forEach((btn) => {
    btn.addEventListener("click", () => {
      const found = allNotes.find((x) => x.nota_id === btn.getAttribute("data-note-id"));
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
  const rows = (historyData && historyData.registros) || [];
  tbody.innerHTML =
    rows.length === 0
      ? '<tr><td colspan="4" class="muted small">Sin decisiones registradas</td></tr>'
      : rows
          .slice()
          .reverse()
          .map(
            (r) => `
          <tr>
            <th scope="row" class="mono">${escapeHtml(r.nota_id)} · ${escapeHtml(r.paciente_id)}</th>
            <td class="mono">${escapeHtml(r.medico_id)}</td>
            <td>${escapeHtml(r.estado)}</td>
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
// Vista 3: Nota libre (Vista clínica | JSON | HL7 FHIR | HL7 v2)
// =========================================================================
async function fetchSandboxHl7(fmt) {
  if (!lastSandboxRequest) return "";
  if (lastSandboxHl7[fmt]) return lastSandboxHl7[fmt];
  const decision = document.getElementById("s-decision")?.value || "pendiente";
  const resp = await fetch("/api/exportar/hl7", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      ...lastSandboxRequest,
      formato: fmt,
      estado_decision: decision,
    }),
  });
  if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
  const txt = fmt === "fhir" ? JSON.stringify(await resp.json(), null, 2) : await resp.text();
  lastSandboxHl7[fmt] = txt;
  return txt;
}

async function updateSandboxMode(mode) {
  sandboxMode = mode;
  const map = {
    clinical: "btn-sb-view-clinical",
    json: "btn-sb-view-json",
    fhir: "btn-sb-view-fhir",
    v2: "btn-sb-view-v2",
  };
  Object.entries(map).forEach(([k, id]) => {
    const el = document.getElementById(id);
    if (el) {
      el.classList.toggle("active", k === mode);
      el.setAttribute("aria-pressed", String(k === mode));
    }
  });
  if (!lastSandboxResult) return;

  const clinEl = document.getElementById("sandbox-clinical-view");
  const codeEl = document.getElementById("sandbox-json-view");
  setVisible(clinEl, mode === "clinical");
  setVisible(codeEl, mode !== "clinical");

  if (mode === "json") {
    codeEl.textContent = JSON.stringify(lastSandboxResult, null, 2);
  } else if (mode === "fhir" || mode === "v2") {
    codeEl.textContent = `Generando exportación estándar HL7 (${mode.toUpperCase()})`;
    try {
      const hl7Text = await fetchSandboxHl7(mode);
      if (sandboxMode === mode) codeEl.textContent = hl7Text;
    } catch (err) {
      codeEl.textContent = `Error al exportar HL7: ${err.message}`;
    }
  }
}

function renderSandboxResult(data) {
  setVisible(document.getElementById("sandbox-empty"), false);
  setVisible(document.getElementById("btn-copy-sandbox-json"), true);
  setVisible(document.getElementById("btn-download-sandbox-hl7"), true);

  const clinEl = document.getElementById("sandbox-clinical-view");
  const critRows = CRITERION_ORDER.map((k) => {
    const c = data.criterios[k];
    const quote = c.cita ? ` «${escapeHtml(c.cita)}»` : "";
    return `
      <div class="clean-list-row" style="padding:8px 0">
        <div>
          <span class="${criterionDotClass(c.tipo, c.estado)}" style="margin-right:8px" aria-hidden="true"></span>
          <span class="crit-code-tag" style="margin-right:6px">${escapeHtml(CRITERION_TAGS[k])}</span>
          <span style="font-weight:500">${escapeHtml(CRITERION_LABELS[k])}</span>
          <span class="small muted">${quote}</span>
        </div>
        <span class="small muted">${escapeHtml(c.etiqueta_humana)}</span>
      </div>
    `;
  }).join("");

  const medsExtra = data.medicamentos_detectados || [];
  const medsHtml =
    medsExtra.length > 0
      ? `
        <div class="sandbox-meds-extra">
          <div class="sandbox-meds-head">
            <span class="section-label">Medicamentos activos detectados (${medsExtra.length})</span>
            <span class="mono small muted">Extra · fuera de criterios EST-01</span>
          </div>
          <div class="sandbox-meds-chips">
            ${medsExtra
              .map(
                (m) =>
                  `<span class="med-chip${m.es_insulina ? " is-insulin" : ""}"><strong>${escapeHtml(m.nombre)}</strong>${m.dosis_esquema ? ` <span class="mono">${escapeHtml(m.dosis_esquema)}</span>` : ""}</span>`
              )
              .join("")}
          </div>
        </div>
      `
      : `
        <div class="sandbox-meds-extra">
          <div class="sandbox-meds-head">
            <span class="section-label">Medicamentos activos detectados</span>
            <span class="mono small muted">Extra · fuera de criterios EST-01</span>
          </div>
          <p class="small muted m0">Sin fármacos activos mencionados en la nota</p>
        </div>
      `;

  clinEl.innerHTML = `
    <div class="inline-actions" style="margin-bottom:12px">
      <span class="${verdictPillClass(data.resultado)}"><span class="${outcomeDotClass(data.resultado)}" aria-hidden="true"></span>${escapeHtml(data.resultado_display)}</span>
      <span class="mono small muted">CIE-10 ${escapeHtml(data.cie10_codigo || "N/A")}</span>
      <span class="mono small muted">PII ocultado: ${data.pii_resumen.total_entidades}</span>
    </div>
    <div id="sandbox-remediation" class="remediation-stack" style="margin-bottom:12px" hidden></div>
    <div class="clinical-prose" style="margin-bottom:16px">${renderSanitizedTextWithEvidence(data, null)}</div>
    <p class="alert-copy" style="padding:12px 0;border-top:1px solid var(--hairline);border-bottom:1px solid var(--hairline);margin-bottom:12px">
      <strong style="font-weight:500;color:var(--text-primary)">Aviso (${data.aviso_medico.conteo_palabras}/60 palabras):</strong> ${escapeHtml(data.aviso_medico.texto)}
    </p>
    <div class="clean-list">${critRows}</div>
    ${medsHtml}
  `;

  renderRemediationPanel(document.getElementById("sandbox-remediation"), data, "sandbox");
  document.getElementById("sandbox-json-view").textContent = JSON.stringify(data, null, 2);
  updateSandboxMode(sandboxMode);
}

function setupSandbox() {
  document.querySelectorAll(".preset-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      const p = SANDBOX_PRESETS[btn.getAttribute("data-preset")];
      if (!p) return;
      document.getElementById("s-pac").value = p.paciente_id;
      document.getElementById("s-sex").value = p.sexo;
      document.getElementById("s-med").value = p.medico;
      document.getElementById("s-text").value = p.texto;
      document.getElementById("s-error").hidden = true;
    });
  });

  document.getElementById("btn-sb-view-clinical").addEventListener("click", () => updateSandboxMode("clinical"));
  document.getElementById("btn-sb-view-json").addEventListener("click", () => updateSandboxMode("json"));
  document.getElementById("btn-sb-view-fhir").addEventListener("click", () => updateSandboxMode("fhir"));
  document.getElementById("btn-sb-view-v2").addEventListener("click", () => updateSandboxMode("v2"));
  document.getElementById("s-decision")?.addEventListener("change", () => {
    lastSandboxHl7 = { fhir: null, v2: null };
    if (lastSandboxResult && (sandboxMode === "fhir" || sandboxMode === "v2")) {
      updateSandboxMode(sandboxMode);
    }
  });
  document.getElementById("btn-copy-sandbox-json").addEventListener("click", (e) => {
    if (!lastSandboxResult) return;
    const text =
      sandboxMode === "clinical"
        ? JSON.stringify(lastSandboxResult, null, 2)
        : document.getElementById("sandbox-json-view").textContent;
    copyText(text, e.currentTarget, "Copiar");
  });
  document.getElementById("btn-download-sandbox-hl7").addEventListener("click", async () => {
    if (!lastSandboxResult || !lastSandboxRequest) return;
    const fmt = sandboxMode === "v2" ? "v2" : "fhir";
    const content = await fetchSandboxHl7(fmt);
    const pac = lastSandboxRequest.paciente_id || "PAC-999";
    const ext = fmt === "v2" ? "hl7" : "fhir.json";
    const mime = fmt === "v2" ? "text/plain;charset=utf-8" : "application/fhir+json;charset=utf-8";
    downloadTextFile(`EST01_${pac}.${ext}`, content, mime);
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
      errEl.textContent = "Ingrese el texto de una nota clínica";
      document.getElementById("s-text").focus();
      return;
    }
    errEl.hidden = true;
    submitBtn.disabled = true;
    submitBtn.textContent = "Evaluando";
    const reqPayload = {
      paciente_id: document.getElementById("s-pac").value.trim() || "PAC-999",
      sexo_biologico_codigo: document.getElementById("s-sex").value,
      medico_id: document.getElementById("s-med").value.trim() || "MED-01",
      texto,
      motor: "local",
    };
    const t0 = performance.now();
    try {
      const resp = await fetch("/api/evaluar-nota", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(reqPayload),
      });
      const ms = (performance.now() - t0).toFixed(1).replace(".", ",");
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
      lastSandboxRequest = reqPayload;
      lastSandboxHl7 = { fhir: null, v2: null };
      lastSandboxResult = await resp.json();
      latEl.textContent = `200 OK · ${ms} ms`;
      renderSandboxResult(lastSandboxResult);
    } catch (err) {
      errEl.hidden = false;
      errEl.textContent = err.message;
    } finally {
      submitBtn.disabled = false;
      submitBtn.textContent = "Evaluar nota";
    }
  });
}

// =========================================================================
// Vista 4: API (Respuesta | cURL)
// =========================================================================
function renderPipelineStage(stageKey) {
  const s = PIPELINE_STAGES[stageKey];
  if (!s) return;
  document.querySelectorAll(".pipe-btn").forEach((b) => {
    const active = b.getAttribute("data-stage") === stageKey;
    b.classList.toggle("active", active);
    b.setAttribute("aria-pressed", String(active));
  });
  document.getElementById("pipeline-detail").innerHTML =
    `<strong style="font-weight:500;color:var(--text-primary);display:block;margin-bottom:4px">${escapeHtml(s.title)}</strong>${escapeHtml(s.body)}`;
}

function buildCurl(ep, bodyText) {
  const origin = window.location.origin;
  if (ep.method === "GET") return `curl -s "${origin}${ep.path}"`;
  const compact = (bodyText || "{}").replace(/\s+/g, " ").trim();
  return `curl -s -X POST "${origin}${ep.path}" \\\n  -H "Content-Type: application/json" \\\n  -d '${compact}'`;
}

function setApiOutputMode(mode) {
  apiOutputMode = mode;
  document.getElementById("btn-api-tab-resp").classList.toggle("active", mode === "resp");
  document.getElementById("btn-api-tab-resp").setAttribute("aria-pressed", String(mode === "resp"));
  document.getElementById("btn-api-tab-curl").classList.toggle("active", mode === "curl");
  document.getElementById("btn-api-tab-curl").setAttribute("aria-pressed", String(mode === "curl"));
  document.getElementById("api-resp-body").hidden = mode !== "resp";
  document.getElementById("api-curl-preview").hidden = mode !== "curl";
}

function selectApiEndpoint(ep) {
  activeEndpoint = ep;
  document.querySelectorAll(".endpoint-item").forEach((b) => {
    const active = b.getAttribute("data-ep-id") === ep.id;
    b.classList.toggle("active", active);
    b.setAttribute("aria-selected", String(active));
  });

  const mEl = document.getElementById("api-active-method");
  mEl.textContent = ep.method;
  mEl.className = `method-tag mono ${ep.method === "POST" ? "is-post" : ""}`;
  document.getElementById("api-active-path").textContent = ep.path;
  document.getElementById("api-active-desc").textContent = ep.desc;

  const wrap = document.getElementById("api-payload-wrap");
  const input = document.getElementById("api-payload-input");
  if (ep.method === "POST") {
    wrap.hidden = false;
    input.value = JSON.stringify(ep.defaultBody || {}, null, 2);
  } else {
    wrap.hidden = true;
    input.value = "";
  }
  document.getElementById("api-curl-preview").textContent = buildCurl(ep, input.value);
}

async function executeActiveEndpoint() {
  const ep = activeEndpoint;
  const btn = document.getElementById("btn-exec-api");
  const statusEl = document.getElementById("api-resp-status");
  const timeEl = document.getElementById("api-resp-time");
  const bodyEl = document.getElementById("api-resp-body");
  const payloadInput = document.getElementById("api-payload-input");

  const opts = { method: ep.method, headers: {} };
  if (ep.method === "POST") {
    try {
      JSON.parse(payloadInput.value);
    } catch {
      statusEl.textContent = "JSON inválido";
      bodyEl.textContent = "Corrija la sintaxis del JSON antes de ejecutar";
      setApiOutputMode("resp");
      return;
    }
    opts.headers["Content-Type"] = "application/json";
    opts.body = payloadInput.value;
    document.getElementById("api-curl-preview").textContent = buildCurl(ep, payloadInput.value);
  }

  btn.disabled = true;
  btn.textContent = "Ejecutando";
  const t0 = performance.now();
  try {
    const resp = await fetch(ep.path, opts);
    const ms = (performance.now() - t0).toFixed(1).replace(".", ",");
    const ct = (resp.headers.get("content-type") || "").toLowerCase();
    const formatted = ct.includes("json")
      ? JSON.stringify(await resp.json(), null, 2)
      : await resp.text();
    statusEl.textContent = `HTTP ${resp.status}`;
    timeEl.textContent = `${ms} ms`;
    bodyEl.textContent = formatted;
    setApiOutputMode("resp");
    if (ep.id === "decision" && resp.ok) await refreshDoctorHistory();
  } catch (err) {
    statusEl.textContent = "Error";
    bodyEl.textContent = err.message;
  } finally {
    btn.disabled = false;
    btn.textContent = "Ejecutar";
  }
}

function setupApiExplorer() {
  document.querySelectorAll(".pipe-btn").forEach((b) => {
    b.addEventListener("click", () => renderPipelineStage(b.getAttribute("data-stage")));
  });
  renderPipelineStage("privacy");

  const listEl = document.getElementById("api-endpoint-list");
  listEl.innerHTML = API_ENDPOINTS.map(
    (ep) => `
      <button type="button" class="endpoint-item" data-ep-id="${escapeHtml(ep.id)}" role="option" aria-selected="false">
        <div class="endpoint-item-top">
          <span class="method-tag mono ${ep.method === "POST" ? "is-post" : ""}">${ep.method}</span>
          <span class="mono small" style="word-break:break-all">${escapeHtml(ep.path)}</span>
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
    document.getElementById("api-curl-preview").textContent = buildCurl(activeEndpoint, e.target.value);
  });

  document.getElementById("btn-exec-api").addEventListener("click", executeActiveEndpoint);
  document.getElementById("btn-api-tab-resp").addEventListener("click", () => setApiOutputMode("resp"));
  document.getElementById("btn-api-tab-curl").addEventListener("click", () => setApiOutputMode("curl"));
  document.getElementById("btn-copy-api-active").addEventListener("click", (e) => {
    const txt =
      apiOutputMode === "curl"
        ? document.getElementById("api-curl-preview").textContent
        : document.getElementById("api-resp-body").textContent;
    copyText(txt, e.currentTarget, "Copiar");
  });

  selectApiEndpoint(API_ENDPOINTS[0]);
}

// =========================================================================
// Carga e interacciones globales
// =========================================================================
function populateDoctorFilter(notes) {
  const select = document.getElementById("doctor-filter");
  const doctors = Array.from(new Set(notes.map((n) => n.medico_id).filter(Boolean))).sort();
  select.innerHTML =
    '<option value="">Todos los médicos</option>' +
    doctors.map((d) => `<option value="${escapeHtml(d)}">${escapeHtml(d)}</option>`).join("");
}

async function loadAllData() {
  const errEl = document.getElementById("global-error");
  setVisible(errEl, false);
  try {
    const [notasRes, advRes, stressRes, chilegenRes, failRes, evalRes, missingRes, histRes] = await Promise.all([
      fetch("/api/notas"),
      fetch("/api/adversarias"),
      fetch("/api/casos-estres"),
      fetch("/api/chilegen-estres"),
      fetch("/api/fallos-documentados"),
      fetch("/api/evaluacion"),
      fetch("/api/datos-faltantes"),
      fetch("/api/alertas/historial"),
    ]);
    if (!notasRes.ok || !evalRes.ok) throw new Error("Sin conexión con el servicio FastAPI");
    const [notasData, advData, stressData, chilegenData, failData, evalData, missingData, histData] =
      await Promise.all([
        notasRes.json(),
        advRes.ok ? advRes.json() : { notas: [] },
        stressRes.ok ? stressRes.json() : { notas: [] },
        chilegenRes.ok ? chilegenRes.json() : { notas: [] },
        failRes.ok ? failRes.json() : { notas: [] },
        evalRes.json(),
        missingRes.ok ? missingRes.json() : { notas: [] },
        histRes.ok ? histRes.json() : { registros: [] },
      ]);

    allNotes = notasData.notas || [];
    adversarialNotes = advData.notas || [];
    stressNotes = stressData.notas || [];
    chilegenNotes = chilegenData.notas || [];
    documentedFailures = failData.notas || [];

    populateDoctorFilter(allNotes);
    renderEvaluationTables(evalData);
    renderDefenseCards();
    renderMissingCriteriaTable(missingData);
    renderDoctorHistory(histData);
    renderNoteList();
    if (allNotes.length > 0) selectNote(allNotes[0]);
  } catch (err) {
    document.getElementById("global-error-text").textContent = err.message;
    setVisible(errEl, true);
  }
}

function setupInteractions() {
  setupTabs();
  setupSandbox();
  setupApiExplorer();

  document.getElementById("btn-go-sandbox").addEventListener("click", () => switchTab("sandbox"));
  document.getElementById("btn-retry-init").addEventListener("click", loadAllData);
  document.getElementById("btn-chart-uclin")?.addEventListener("click", () => setScienceChartMode("uclin"));
  document.getElementById("btn-chart-abstention")?.addEventListener("click", () => setScienceChartMode("abstention"));

  const toggleGuide = document.getElementById("btn-toggle-guide");
  const guideDrawer = document.getElementById("guide-drawer");
  toggleGuide.addEventListener("click", () => {
    const open = guideDrawer.hidden;
    guideDrawer.hidden = !open;
    toggleGuide.setAttribute("aria-expanded", String(open));
    toggleGuide.textContent = open ? "Ocultar" : "Cómo funciona";
  });

  document.querySelectorAll(".legend-item").forEach((btn) => {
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

  document.querySelectorAll(".metric-cell").forEach((cell) => {
    cell.addEventListener("click", () => {
      const act = cell.getAttribute("data-kpi-action");
      if (act === "science-models") switchTab("science");
      else if (act === "filter-pii") {
        switchTab("console");
        setDataset("oficiales");
        setFilter("pii");
      } else if (act === "highlight-quote") {
        switchTab("console");
        if (selectedNote) {
          const first = CRITERION_ORDER.find((k) => selectedNote.criterios[k]?.cita);
          if (first) setFocusedCriterion(selectedNote, first, true);
        }
      }
    });
  });

  document.querySelectorAll(".seg-btn[data-dataset]").forEach((btn) => {
    btn.addEventListener("click", () => setDataset(btn.getAttribute("data-dataset")));
  });
  document.querySelectorAll(".filter-link").forEach((btn) => {
    btn.addEventListener("click", () => setFilter(btn.getAttribute("data-filter")));
  });

  document.getElementById("doctor-filter").addEventListener("change", (e) => {
    selectedDoctor = e.target.value;
    const filtered = getFilteredNotes();
    renderNoteList();
    if (filtered.length > 0) selectNote(filtered[0]);
  });

  document.getElementById("search-input").addEventListener("input", (e) => {
    searchQuery = e.target.value.trim();
    const filtered = getFilteredNotes();
    renderNoteList();
    if (filtered.length > 0) selectNote(filtered[0]);
  });

  document.addEventListener("keydown", (e) => {
    if (e.key === "/" && !["INPUT", "TEXTAREA", "SELECT"].includes(document.activeElement.tagName)) {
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
    const idx = selectedNote ? filtered.findIndex((x) => x.nota_id === selectedNote.nota_id) : -1;
    const next = e.key === "ArrowDown" ? (idx + 1) % filtered.length : (idx - 1 + filtered.length) % filtered.length;
    selectNote(filtered[next]);
  });

  const jsonDrawer = document.getElementById("note-json-drawer");
  const jsonToggle = document.getElementById("btn-toggle-json");
  const hl7Toggle = document.getElementById("btn-toggle-hl7");

  const syncDrawerButtons = () => {
    const open = !jsonDrawer.hidden;
    jsonToggle.setAttribute("aria-expanded", String(open && drawerFormat === "json"));
    hl7Toggle.setAttribute("aria-expanded", String(open && drawerFormat !== "json"));
    jsonToggle.textContent = open && drawerFormat === "json" ? "Ocultar JSON" : "JSON";
    hl7Toggle.textContent = open && drawerFormat !== "json" ? "Ocultar HL7" : "Exportar HL7";
  };

  jsonToggle.addEventListener("click", () => {
    if (!jsonDrawer.hidden && drawerFormat === "json") {
      jsonDrawer.hidden = true;
    } else {
      jsonDrawer.hidden = false;
      setDrawerFormat("json");
    }
    syncDrawerButtons();
  });

  hl7Toggle.addEventListener("click", () => {
    if (!jsonDrawer.hidden && drawerFormat !== "json") {
      jsonDrawer.hidden = true;
    } else {
      jsonDrawer.hidden = false;
      setDrawerFormat("fhir");
    }
    syncDrawerButtons();
  });

  document.querySelectorAll("[data-drawer-fmt]").forEach((btn) => {
    btn.addEventListener("click", () => {
      setDrawerFormat(btn.getAttribute("data-drawer-fmt"));
      syncDrawerButtons();
    });
  });

  document.getElementById("btn-copy-note-json").addEventListener("click", (e) => {
    const txt = document.getElementById("note-json-code").textContent;
    if (txt) copyText(txt, e.currentTarget, "Copiar");
  });

  document.getElementById("btn-download-export").addEventListener("click", async () => {
    if (!selectedNote) return;
    if (drawerFormat === "json") {
      downloadTextFile(
        `EST01_${selectedNote.nota_id}.json`,
        JSON.stringify(selectedNote, null, 2),
        "application/json;charset=utf-8"
      );
      return;
    }
    await refreshNoteDrawerContent(selectedNote);
    const content = document.getElementById("note-json-code").textContent;
    const ext = drawerFormat === "v2" ? "hl7" : "fhir.json";
    const mime =
      drawerFormat === "v2" ? "text/plain;charset=utf-8" : "application/fhir+json;charset=utf-8";
    downloadTextFile(`EST01_${selectedNote.nota_id}.${ext}`, content, mime);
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
      document.getElementById("api-curl-preview").textContent = buildCurl(
        ep,
        document.getElementById("api-payload-input").value
      );
    }
  });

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
