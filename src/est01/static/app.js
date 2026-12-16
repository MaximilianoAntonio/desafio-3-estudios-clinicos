const CRITERION_LABELS = {
  edad: "Edad 40–75 años",
  diagnostico: "DM2 ≥ 1 año (E11)",
  hba1c: "HbA1c 7,5–10,0 %",
  embarazo: "Embarazo",
  renal: "IRC grave (VFG < 30)",
  insulina: "Uso de insulina",
  otro_estudio: "Otro estudio < 6m",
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
    title: "alerts.py + remediation.py · Aviso <= 60 palabras y centinela violeta (CA6 / R7)",
    body: "Redacta el aviso al médico usando solo PAC-### (máx. 28/60 palabras), persiste decisiones médicas en JSONL append-only y propone simulaciones en 1 clic ante anomalías sin alterar la nota original.",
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
  { id: "datos-faltantes", method: "GET", path: "/api/datos-faltantes", desc: "Bandeja del equipo científico (criterios sin_info · HU3)" },
  { id: "evaluacion", method: "GET", path: "/api/evaluacion", desc: "Benchmark U_clin de 5 modelos y garantías CA1–CA6" },
  { id: "adversarias", method: "GET", path: "/api/adversarias", desc: "Suite adversaria de 12 notas (negaciones, abreviaturas, CIE-10)" },
  { id: "casos-estres", method: "GET", path: "/api/casos-estres", desc: "Batería de 24 casos de estrés, outliers y fallos reales" },
  { id: "fallos-documentados", method: "GET", path: "/api/fallos-documentados", desc: "3 fallos reales del asistente para la defensa" },
  {
    id: "decision",
    method: "POST",
    path: "/api/alertas/NOTA-003/decision",
    desc: "Registrar decisión auditable del médico (visto, acepto_evaluar, descarto)",
    defaultBody: { estado: "visto", medico_id: "MED-04", comentario: "Revisado desde API" },
  },
  { id: "historial", method: "GET", path: "/api/alertas/historial", desc: "Historial JSONL de decisiones médicas (R7)" },
];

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
// Pestañas accesibles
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
// Vista 1: Consola del Médico
// =========================================================================
function getCurrentPool() {
  if (currentDataset === "adversarias") return adversarialNotes;
  if (currentDataset === "estres") return stressNotes;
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

function renderSanitizedTextWithHighlight(note, critKey) {
  const text = note.texto_sanitizado || "";
  const piiTokenRe = /(\[(?:CONTACTO|NOMBRE|TELEFONO|CORREO|RUT|PII)_OCULTO\])/g;
  const formatPii = (seg) => escapeHtml(seg).replace(piiTokenRe, '<span class="pii-chip">$1</span>');

  if (!critKey || !note.criterios || !note.criterios[critKey]) return formatPii(text);
  const crit = note.criterios[critKey];
  if (!crit.cita) return formatPii(text);

  const idx = text.indexOf(crit.cita);
  if (idx === -1) return formatPii(text);

  return (
    formatPii(text.slice(0, idx)) +
    `<mark class="evidence-mark ${markToneClass(crit.tipo, crit.estado)}">${escapeHtml(text.slice(idx, idx + crit.cita.length))}</mark>` +
    formatPii(text.slice(idx + crit.cita.length))
  );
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
      const dotCls = n.tiene_alerta_fallo ? "dot dot-violet" : outcomeDotClass(n.resultado);
      const rightHint = n.tiene_alerta_fallo
        ? "alerta"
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
  activeCriterionKey = null;
  renderNoteList();
  renderDetail(note);
}

function renderDetail(note) {
  const cie = note.cie10_codigo ? `CIE-10 ${note.cie10_codigo}` : "Sin CIE-10";
  document.getElementById("detail-meta").textContent =
    `${note.nota_id} · ${note.paciente_id} · ${note.medico_id} · ${note.sexo_biologico_valor} · ${cie}`;

  document.getElementById("detail-title").textContent =
    note.descripcion_adversaria || `Nota clínica sanitizada`;

  document.getElementById("detail-verdict").innerHTML =
    `<span class="${verdictPillClass(note.resultado)}"><span class="${outcomeDotClass(note.resultado)}" aria-hidden="true"></span>${escapeHtml(note.resultado_display)}</span>`;

  const epLabel =
    currentDataset === "adversarias"
      ? "GET /api/adversarias"
      : currentDataset === "estres"
      ? "GET /api/casos-estres"
      : "GET /api/notas";
  document.getElementById("note-json-endpoint").textContent = epLabel;
  document.getElementById("note-json-code").textContent = JSON.stringify(note, null, 2);

  const piiBanner = document.getElementById("pii-banner");
  if (note.pii_resumen && note.pii_resumen.tiene_pii) {
    const breakdown = Object.entries(note.pii_resumen.por_tipo || {})
      .map(([k, v]) => `${v} ${k}`)
      .join(", ");
    piiBanner.innerHTML = `<span>Firewall PII: ${note.pii_resumen.total_entidades} entidades ocultadas (${escapeHtml(breakdown)})</span><span class="mono small">0 fugas</span>`;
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

  document.getElementById("sanitized-note").innerHTML =
    renderSanitizedTextWithHighlight(note, activeCriterionKey);

  document.getElementById("baseline-compare").textContent = note.baseline_resultado
    ? `Regla simple: ${note.baseline_resultado}`
    : "";

  document.getElementById("alert-text").textContent = note.aviso_medico.texto;
  document.getElementById("alert-word-count").textContent =
    `${note.aviso_medico.conteo_palabras} / 60 palabras`;
  document.getElementById("decision-status").textContent = note.aviso_medico.estado_revision;

  const isReadOnly = currentDataset !== "oficiales";
  document.querySelectorAll(".decision-buttons button").forEach((b) => {
    const sel = b.getAttribute("data-decision") === note.aviso_medico.estado_revision;
    b.classList.toggle("selected", sel);
    b.setAttribute("aria-pressed", String(sel));
    b.disabled = isReadOnly;
  });

  const renderGroup = (label, keys) => {
    const rows = keys
      .map((k) => {
        const c = note.criterios[k];
        const hl = activeCriterionKey === k ? "highlighted" : "";
        const quote = c.cita
          ? `<div class="criterion-quote">«${escapeHtml(c.cita)}»</div>`
          : `<div class="criterion-just">${escapeHtml(c.justificacion)}</div>`;
        return `
          <button type="button" class="criterion-item ${hl}" data-crit="${k}">
            <div class="criterion-top">
              <span class="criterion-name"><span class="${criterionDotClass(c.tipo, c.estado)}" aria-hidden="true"></span>${escapeHtml(CRITERION_LABELS[k])}</span>
              <span class="criterion-state">${escapeHtml(c.etiqueta_humana)}</span>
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
    renderGroup("Inclusión (3)", INCLUSION_KEYS) +
    renderGroup("Exclusión (4)", EXCLUSION_KEYS);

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
        statusEl.textContent = "Simulando…";
        previewEl.hidden = false;
        previewEl.textContent = "Re-evaluando vía POST /api/evaluar-nota…";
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
  statusEl.textContent = "Guardando…";
  try {
    const res = await fetch(`/api/alertas/${encodeURIComponent(selectedNote.nota_id)}/decision`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ estado, medico_id: selectedNote.medico_id }),
    });
    if (!res.ok) throw new Error("Error al guardar");
    const rec = await res.json();
    selectedNote.aviso_medico.estado_revision = rec.estado;
    renderDetail(selectedNote);
    await refreshDoctorHistory();
  } catch (err) {
    statusEl.textContent = err.message;
  }
}

// =========================================================================
// Vista 2: Equipo Científico (Gráfico U_clin con 1 acento + tablas limpias)
// =========================================================================
function renderEvaluationTables(evalData) {
  const g = evalData.garantias_verificadas;
  const asst = evalData.comparacion_modelos.asistente;
  const mlStruct = evalData.comparacion_modelos.ml_estructurado_selectivo;
  const mlText = evalData.comparacion_modelos.ml_texto_puro;
  const bneg = evalData.comparacion_modelos.regla_negacion_basica;
  const base = evalData.comparacion_modelos.regla_simple;

  document.getElementById("kpi-ca1").textContent = `${(asst.retencion_candidatos_ca1 * 100).toFixed(0)} %`;
  document.getElementById("kpi-ca1-sub").textContent = `${10 - g.ca1_candidatos_perdidos} de 10 retenidos`;

  document.getElementById("kpi-uclin").textContent = `+${asst.utilidad_clinica_u_clin.toFixed(2)}`;
  document.getElementById("kpi-uclin-sub").textContent = `vs ${base.utilidad_clinica_u_clin.toFixed(2)} regla simple`;

  document.getElementById("kpi-ca2").textContent = `${(g.ca2_tasa_literalidad * 100).toFixed(0)} %`;
  document.getElementById("kpi-ca3").textContent = `${g.ca3_fugas_pii}`;
  document.getElementById("kpi-ca3-sub").textContent = `${g.ca3_notas_con_pii_detectadas} notas sanitizadas`;

  // Gráfico de barras U_clin (normalizado sobre rango [-1.5, +1.0] -> 0..100 %)
  const models = [asst, mlStruct, bneg, mlText, base].filter(Boolean);
  document.getElementById("uclin-bars").innerHTML = models
    .map((m, idx) => {
      const pct = Math.max(4, Math.min(100, Math.round(((m.utilidad_clinica_u_clin + 1.5) / 2.5) * 100)));
      const sign = m.utilidad_clinica_u_clin >= 0 ? "+" : "";
      return `
        <div class="bar-row">
          <div class="bar-meta">
            <span>${escapeHtml(m.modelo)}</span>
            <span class="mono tabular">${sign}${m.utilidad_clinica_u_clin.toFixed(3)} · ${(m.exactitud_paciente * 100).toFixed(0)} % · CA1 perd. ${m.candidatos_perdidos_ca1}</span>
          </div>
          <div class="bar-track" aria-hidden="true">
            <div class="bar-fill ${idx === 0 ? "lead" : ""}" style="width:${pct}%"></div>
          </div>
        </div>
      `;
    })
    .join("");

  document.getElementById("tbody-criteria").innerHTML = CRITERION_ORDER.map((k) => {
    const a = (asst.por_criterio[k].exactitud * 100).toFixed(0);
    const n1 = (bneg.por_criterio[k].exactitud * 100).toFixed(0);
    const b0 = (base.por_criterio[k].exactitud * 100).toFixed(0);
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

function renderDefenseCards() {
  const wrap = document.getElementById("defense-cards");
  const stressMap = { "FAIL-001": "STRESS-19", "FAIL-002": "STRESS-20", "FAIL-003": "STRESS-21" };
  wrap.innerHTML = documentedFailures
    .map(
      (f) => `
      <div class="clean-list-row">
        <div class="min-w-0">
          <div class="mono small muted">${escapeHtml(f.nota_id)} · Real: ${escapeHtml(f.etiqueta_real)} · Asistente: ${escapeHtml(f.resultado_display)}</div>
          <div style="font-weight:500;margin:2px 0">${escapeHtml(f.categoria_adversaria || f.nota_id)}</div>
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
            const missingStr = item.criterios_sin_verificar.map((c) => c.nombre).join(", ");
            return `
              <tr>
                <th scope="row" class="mono">${escapeHtml(item.nota_id)} · ${escapeHtml(item.paciente_id)}</th>
                <td class="mono">${escapeHtml(item.medico_id)}</td>
                <td><span class="${outcomeDotClass(item.resultado)}" style="margin-right:6px" aria-hidden="true"></span>${escapeHtml(item.resultado_display)}</td>
                <td>${escapeHtml(missingStr)}</td>
                <td class="num">
                  <button type="button" class="quiet-btn btn-copy-req" data-req="${escapeHtml(item.accion_sugerida)}">Copiar</button>
                  <button type="button" class="btn-secondary small btn-open-missing" data-note-id="${escapeHtml(item.nota_id)}">Abrir</button>
                </td>
              </tr>
            `;
          })
          .join("");

  tbody.querySelectorAll(".btn-copy-req").forEach((btn) => {
    btn.addEventListener("click", () => copyText(btn.getAttribute("data-req"), btn, "Copiar"));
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
      ? '<tr><td colspan="4" class="muted small">Sin decisiones registradas aún</td></tr>'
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
// Vista 3: Nota libre (conmutador Vista clínica | JSON)
// =========================================================================
function updateSandboxMode(mode) {
  sandboxMode = mode;
  document.getElementById("btn-sb-view-clinical").classList.toggle("active", mode === "clinical");
  document.getElementById("btn-sb-view-clinical").setAttribute("aria-pressed", String(mode === "clinical"));
  document.getElementById("btn-sb-view-json").classList.toggle("active", mode === "json");
  document.getElementById("btn-sb-view-json").setAttribute("aria-pressed", String(mode === "json"));
  if (!lastSandboxResult) return;
  setVisible(document.getElementById("sandbox-clinical-view"), mode === "clinical");
  setVisible(document.getElementById("sandbox-json-view"), mode === "json");
}

function renderSandboxResult(data) {
  setVisible(document.getElementById("sandbox-empty"), false);
  setVisible(document.getElementById("btn-copy-sandbox-json"), true);

  const clinEl = document.getElementById("sandbox-clinical-view");
  const critRows = CRITERION_ORDER.map((k) => {
    const c = data.criterios[k];
    const quote = c.cita ? ` «${escapeHtml(c.cita)}»` : "";
    return `
      <div class="clean-list-row" style="padding:8px 0">
        <div>
          <span class="${criterionDotClass(c.tipo, c.estado)}" style="margin-right:8px" aria-hidden="true"></span>
          <span style="font-weight:500">${escapeHtml(CRITERION_LABELS[k])}</span>
          <span class="small muted">${quote}</span>
        </div>
        <span class="small muted">${escapeHtml(c.etiqueta_humana)}</span>
      </div>
    `;
  }).join("");

  clinEl.innerHTML = `
    <div class="inline-actions" style="margin-bottom:12px">
      <span class="${verdictPillClass(data.resultado)}"><span class="${outcomeDotClass(data.resultado)}" aria-hidden="true"></span>${escapeHtml(data.resultado_display)}</span>
      <span class="mono small muted">CIE-10 ${escapeHtml(data.cie10_codigo || "N/A")}</span>
      <span class="mono small muted">PII ocultado: ${data.pii_resumen.total_entidades}</span>
    </div>
    <div id="sandbox-remediation" class="remediation-stack" style="margin-bottom:12px" hidden></div>
    <div class="clinical-prose" style="margin-bottom:16px">${renderSanitizedTextWithHighlight(data, null)}</div>
    <p class="alert-copy" style="padding:12px 0;border-top:1px solid var(--hairline);border-bottom:1px solid var(--hairline);margin-bottom:12px">
      <strong style="font-weight:500;color:var(--text-primary)">Aviso (${data.aviso_medico.conteo_palabras}/60 palabras):</strong> ${escapeHtml(data.aviso_medico.texto)}
    </p>
    <div class="clean-list">${critRows}</div>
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
  document.getElementById("btn-copy-sandbox-json").addEventListener("click", (e) => {
    if (lastSandboxResult) copyText(JSON.stringify(lastSandboxResult, null, 2), e.currentTarget, "Copiar JSON");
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
    submitBtn.textContent = "Evaluando…";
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
      const ms = (performance.now() - t0).toFixed(1);
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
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
// Vista 4: API (conmutador Respuesta JSON | cURL)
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
      bodyEl.textContent = "Corrija la sintaxis del JSON antes de ejecutar.";
      setApiOutputMode("resp");
      return;
    }
    opts.headers["Content-Type"] = "application/json";
    opts.body = payloadInput.value;
    document.getElementById("api-curl-preview").textContent = buildCurl(ep, payloadInput.value);
  }

  btn.disabled = true;
  btn.textContent = "Ejecutando…";
  const t0 = performance.now();
  try {
    const resp = await fetch(ep.path, opts);
    const ms = (performance.now() - t0).toFixed(1);
    const data = await resp.json();
    statusEl.textContent = `HTTP ${resp.status}`;
    timeEl.textContent = `${ms} ms`;
    bodyEl.textContent = JSON.stringify(data, null, 2);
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
    const [notasRes, advRes, stressRes, failRes, evalRes, missingRes, histRes] = await Promise.all([
      fetch("/api/notas"),
      fetch("/api/adversarias"),
      fetch("/api/casos-estres"),
      fetch("/api/fallos-documentados"),
      fetch("/api/evaluacion"),
      fetch("/api/datos-faltantes"),
      fetch("/api/alertas/historial"),
    ]);
    if (!notasRes.ok || !evalRes.ok) throw new Error("Sin conexión con el servicio FastAPI");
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
          if (first) {
            activeCriterionKey = first;
            renderDetail(selectedNote);
          }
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
  jsonToggle.addEventListener("click", () => {
    const open = jsonDrawer.hidden;
    jsonDrawer.hidden = !open;
    jsonToggle.setAttribute("aria-expanded", String(open));
    jsonToggle.textContent = open ? "Ocultar JSON" : "JSON";
  });

  document.getElementById("btn-copy-note-json").addEventListener("click", (e) => {
    if (selectedNote) copyText(JSON.stringify(selectedNote, null, 2), e.currentTarget, "Copiar");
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
