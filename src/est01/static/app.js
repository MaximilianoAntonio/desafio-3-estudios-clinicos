const CRITERION_LABELS = {
  edad: "Edad 40–75 años",
  diagnostico: "DM2 >= 1 año (CIE-10 E11)",
  hba1c: "HbA1c 7,5 % – 10,0 %",
  embarazo: "Embarazo (exclusión)",
  renal: "IRC grave · VFG < 30 (excl.)",
  insulina: "Uso de insulina (exclusión)",
  otro_estudio: "Otro estudio < 6m (excl.)",
};

const CRITERION_ORDER = [
  "edad",
  "diagnostico",
  "hba1c",
  "embarazo",
  "renal",
  "insulina",
  "otro_estudio",
];

let allNotes = [];
let adversarialNotes = [];
let stressNotes = [];
let currentFilter = "todas";
let searchQuery = "";
let selectedNote = null;
let activeCriterionKey = null;

function escapeHtml(str) {
  return String(str)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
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

function renderSanitizedTextWithHighlight(note, critKey) {
  const text = note.texto_sanitizado || "";
  const piiTokenRe = /(\[(?:CONTACTO|NOMBRE|TELEFONO|CORREO|RUT|PII)_OCULTO\])/g;

  const formatPii = (segment) =>
    escapeHtml(segment).replace(piiTokenRe, '<span class="pii-chip">$1</span>');

  if (!critKey || !note.criterios || !note.criterios[critKey]) {
    return formatPii(text);
  }

  const crit = note.criterios[critKey];
  if (!crit.cita) {
    return formatPii(text);
  }

  const idx = text.indexOf(crit.cita);
  if (idx === -1) {
    return formatPii(text);
  }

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

function getFilteredNotes() {
  const pool =
    currentFilter === "adversarias"
      ? adversarialNotes
      : currentFilter === "estres"
      ? stressNotes
      : allNotes;
  return pool.filter((n) => {
    if (currentFilter === "candidato" && n.resultado !== "candidato") return false;
    if (currentFilter === "revisar" && n.resultado !== "revisar") return false;
    if (currentFilter === "no_candidato" && n.resultado !== "no_candidato") return false;
    if (currentFilter === "pii" && !n.pii_resumen.tiene_pii) return false;
    if (currentFilter === "etiquetadas" && !n.es_etiquetada) return false;
    if (searchQuery) {
      const q = searchQuery.toLowerCase();
      if (
        !n.nota_id.toLowerCase().includes(q) &&
        !n.paciente_id.toLowerCase().includes(q)
      ) {
        return false;
      }
    }
    return true;
  });
}

function renderNoteList() {
  const listEl = document.getElementById("note-list");
  const countEl = document.getElementById("list-count");
  const filtered = getFilteredNotes();
  countEl.textContent = `${filtered.length} notas`;

  if (filtered.length === 0) {
    listEl.innerHTML =
      '<div style="padding:16px" class="muted small">Sin notas para este filtro.</div>';
    return;
  }

  listEl.innerHTML = filtered
    .map((n) => {
      const active = selectedNote && selectedNote.nota_id === n.nota_id ? "active" : "";
      const piiFlag = n.pii_resumen.tiene_pii ? "PII oculto" : "";
      return `
        <button type="button" class="note-row ${active}" data-note-id="${escapeHtml(n.nota_id)}" role="option" aria-selected="${active ? "true" : "false"}">
          <div class="note-row-top">
            <span class="note-row-id">${escapeHtml(n.nota_id)} · ${escapeHtml(n.paciente_id)}</span>
            <span class="${outcomeTagClass(n.resultado)}">${escapeHtml(n.resultado_display)}</span>
          </div>
          <div class="note-row-sub">
            <span>${escapeHtml(n.cie10_codigo || "Sin CIE-10")} · ${escapeHtml(n.sexo_biologico_valor)}</span>
            <span class="mono">${escapeHtml(piiFlag)}</span>
          </div>
        </button>
      `;
    })
    .join("");

  listEl.querySelectorAll(".note-row").forEach((btn) => {
    btn.addEventListener("click", () => {
      const id = btn.getAttribute("data-note-id");
      const found = filtered.find((x) => x.nota_id === id);
      if (found) {
        selectNote(found);
      }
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
  if (note.pii_resumen.tiene_pii) {
    badges.push(
      `<span class="tag tag-blue">PII ocultado (${note.pii_resumen.total_entidades})</span>`
    );
  }
  if (note.etiqueta_real) {
    badges.push(`<span class="tag tag-neutral">Real: ${escapeHtml(note.etiqueta_real)}</span>`);
  }
  document.getElementById("detail-badges").innerHTML = badges.join("");

  const warnEl = document.getElementById("detail-warnings");
  if (note.advertencias && note.advertencias.length > 0) {
    warnEl.hidden = false;
    warnEl.textContent = note.advertencias.join(" ");
  } else {
    warnEl.hidden = true;
  }

  document.getElementById("sanitized-note").innerHTML =
    renderSanitizedTextWithHighlight(note, activeCriterionKey);

  document.getElementById("baseline-compare").textContent = note.baseline_resultado
    ? `Regla simple predijo: ${note.baseline_resultado}`
    : "";

  // Aviso médico
  document.getElementById("alert-text").textContent = note.aviso_medico.texto;
  document.getElementById("alert-word-count").textContent =
    `${note.aviso_medico.conteo_palabras} / 60 palabras`;
  document.getElementById("decision-status").textContent =
    `Estado: ${note.aviso_medico.estado_revision}`;

  const isReadOnlyDemo = currentFilter === "adversarias" || currentFilter === "estres";
  document.querySelectorAll(".decision-buttons button").forEach((b) => {
    const dec = b.getAttribute("data-decision");
    b.classList.toggle("selected", dec === note.aviso_medico.estado_revision);
    b.disabled = isReadOnlyDemo;
  });

  // 7 Criterios
  const critEl = document.getElementById("criteria-list");
  critEl.innerHTML = CRITERION_ORDER.map((k) => {
    const c = note.criterios[k];
    const hl = activeCriterionKey === k ? "highlighted" : "";
    const quoteHtml = c.cita
      ? `<div class="criterion-quote">"${escapeHtml(c.cita)}"</div>`
      : `<div class="criterion-just">Sin cita textual en la nota.</div>`;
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
  }).join("");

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

function renderEvaluationTables(evalData) {
  const g = evalData.garantias_verificadas;
  const asst = evalData.comparacion_modelos.asistente;
  const mlStruct = evalData.comparacion_modelos.ml_estructurado_selectivo;
  const mlText = evalData.comparacion_modelos.ml_texto_puro;
  const bneg = evalData.comparacion_modelos.regla_negacion_basica;
  const base = evalData.comparacion_modelos.regla_simple;

  document.getElementById("kpi-ca1").textContent = `${(asst.retencion_candidatos_ca1 * 100).toFixed(0)} %`;
  document.getElementById("kpi-ca1-sub").textContent = `${g.ca1_candidatos_perdidos} candidatos perdidos de 10`;

  document.getElementById("kpi-uclin").textContent = `+${asst.utilidad_clinica_u_clin.toFixed(2)}`;
  document.getElementById("kpi-uclin-sub").textContent = `Regla simple: ${base.utilidad_clinica_u_clin.toFixed(2)}`;

  document.getElementById("kpi-ca2").textContent = `${(g.ca2_tasa_literalidad * 100).toFixed(0)} %`;
  document.getElementById("kpi-ca3").textContent = `${g.ca3_fugas_pii} fugas`;
  document.getElementById("kpi-ca3-sub").textContent = `${g.ca3_notas_con_pii_detectadas} notas con PII ocultado`;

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

async function submitDoctorDecision(estado) {
  if (!selectedNote || currentFilter === "adversarias") return;
  const statusEl = document.getElementById("decision-status");
  statusEl.textContent = "Guardando registro...";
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
  } catch (err) {
    statusEl.textContent = `Error: ${err.message}`;
  }
}

function setupDialog() {
  const dialog = document.getElementById("custom-dialog");
  const openBtn = document.getElementById("btn-open-custom");
  const form = document.getElementById("custom-form");
  const resultBox = document.getElementById("custom-result");
  const trickyBtn = document.getElementById("btn-load-tricky");

  openBtn.addEventListener("click", () => {
    resultBox.hidden = true;
    dialog.showModal();
  });

  // Fallback para navegadores sin soporte de <dialog closedby="any">
  if (!("closedBy" in HTMLDialogElement.prototype)) {
    dialog.addEventListener("click", (event) => {
      if (event.target !== dialog) return;
      const rect = dialog.getBoundingClientRect();
      const inside =
        rect.top <= event.clientY &&
        event.clientY <= rect.top + rect.height &&
        rect.left <= event.clientX &&
        event.clientX <= rect.left + rect.width;
      if (!inside) dialog.close();
    });
  }

  trickyBtn.addEventListener("click", () => {
    document.getElementById("c-pac").value = "PAC-988";
    document.getElementById("c-sex").value = "1";
    document.getElementById("c-text").value =
      "Paciente Carlos Fuentes Rojas, RUT 18.456.789-0, correo carlos@ficticio.cl, hombre de 54 años. Antecedentes familiares: madre con insulina glargina. DM2 diagnosticada en febrero de 2021. HbA1c 8.2%. VFG estimada 76 mL/min. No usa insulina. No participa en otros estudios clínicos.";
  });

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    resultBox.hidden = false;
    resultBox.innerHTML = '<p class="muted">Evaluando...</p>';
    try {
      const resp = await fetch("/api/evaluar-nota", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          paciente_id: document.getElementById("c-pac").value,
          sexo_biologico_codigo: document.getElementById("c-sex").value,
          texto: document.getElementById("c-text").value,
          motor: "local",
        }),
      });
      if (!resp.ok) throw new Error("Error al evaluar la nota.");
      const data = await resp.json();
      resultBox.innerHTML = `
        <div class="badge-cluster" style="margin-bottom:10px">
          <span class="${outcomeTagClass(data.resultado)}">${escapeHtml(data.resultado_display)}</span>
          <span class="tag tag-neutral mono">CIE-10 ${escapeHtml(data.cie10_codigo || "N/A")}</span>
          <span class="tag tag-blue">PII ocultado: ${data.pii_resumen.total_entidades}</span>
          <span class="tag tag-neutral">Regla simple: ${escapeHtml(data.baseline_resultado || "")}</span>
        </div>
        <p style="margin:0 0 8px 0"><strong>Nota sanitizada:</strong> ${renderSanitizedTextWithHighlight(data, null)}</p>
        <p style="margin:0"><strong>Aviso médico (${data.aviso_medico.conteo_palabras} palabras):</strong> ${escapeHtml(data.aviso_medico.texto)}</p>
      `;
    } catch (err) {
      resultBox.innerHTML = `<p style="color:var(--red-fg)">${escapeHtml(err.message)}</p>`;
    }
  });
}

async function init() {
  const errEl = document.getElementById("global-error");
  try {
    const [notasRes, advRes, stressRes, evalRes] = await Promise.all([
      fetch("/api/notas"),
      fetch("/api/adversarias"),
      fetch("/api/casos-estres"),
      fetch("/api/evaluacion"),
    ]);
    if (!notasRes.ok || !evalRes.ok) {
      throw new Error("No fue posible cargar los datos del servicio EST-01.");
    }
    const notasData = await notasRes.json();
    const advData = advRes.ok ? await advRes.json() : { notas: [] };
    const stressData = stressRes.ok ? await stressRes.json() : { notas: [] };
    const evalData = await evalRes.json();

    allNotes = notasData.notas || [];
    adversarialNotes = advData.notas || [];
    stressNotes = stressData.notas || [];

    renderEvaluationTables(evalData);
    renderNoteList();
    if (allNotes.length > 0) {
      selectNote(allNotes[0]);
    }
  } catch (err) {
    errEl.hidden = false;
    errEl.textContent = `Error al conectar con el backend: ${err.message}`;
  }

  document.querySelectorAll(".filter-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      currentFilter = btn.getAttribute("data-filter");
      document.querySelectorAll(".filter-btn").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      const filtered = getFilteredNotes();
      renderNoteList();
      if (filtered.length > 0) selectNote(filtered[0]);
    });
  });

  document.getElementById("search-input").addEventListener("input", (e) => {
    searchQuery = e.target.value.trim();
    const filtered = getFilteredNotes();
    renderNoteList();
    if (filtered.length > 0) selectNote(filtered[0]);
  });

  document.querySelectorAll(".decision-buttons button").forEach((btn) => {
    btn.addEventListener("click", () => {
      submitDoctorDecision(btn.getAttribute("data-decision"));
    });
  });

  setupDialog();
}

document.addEventListener("DOMContentLoaded", init);
