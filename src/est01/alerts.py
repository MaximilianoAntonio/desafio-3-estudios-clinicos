"""Generador de avisos al médico (<= 60 palabras, R7/CA6) y registro auditable de decisiones."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional

from est01.privacy import RedactionResult, assert_no_pii_leak, redact_pii
from est01.schemas import (
    CRITERION_ORDER,
    CRITERION_TYPES,
    CriterionEvaluation,
    CriterionKey,
    DoctorAction,
    DoctorAlert,
    DoctorDecisionRecord,
    PatientOutcome,
)

SHORT_NAMES: Dict[CriterionKey, str] = {
    "edad": "edad",
    "diagnostico": "DM2>=1a",
    "hba1c": "HbA1c",
    "embarazo": "sin embarazo",
    "renal": "VFG>=30",
    "insulina": "sin insulina",
    "otro_estudio": "sin otro estudio",
}

MISSING_NAMES: Dict[CriterionKey, str] = {
    "edad": "edad",
    "diagnostico": "antigüedad DM2",
    "hba1c": "HbA1c",
    "embarazo": "embarazo",
    "renal": "función renal (VFG)",
    "insulina": "uso de insulina",
    "otro_estudio": "otros estudios",
}

FAIL_NAMES: Dict[CriterionKey, str] = {
    "edad": "edad fuera de rango",
    "diagnostico": "DM2 <1a o tipo 1",
    "hba1c": "HbA1c fuera de rango",
    "embarazo": "embarazo activo",
    "renal": "VFG <30 mL/min",
    "insulina": "usa insulina",
    "otro_estudio": "otro estudio <6m",
}

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_AUDIT_PATH = PROJECT_ROOT / "data" / "outputs" / "audit_medico.jsonl"


def build_doctor_alert(
    paciente_id: str,
    medico_id: str,
    resultado: PatientOutcome,
    criterios: Dict[CriterionKey, CriterionEvaluation],
    cie10_codigo: Optional[str],
    redaction: RedactionResult,
    estado_revision: DoctorAction = "pendiente",
) -> DoctorAlert:
    """Construye aviso al médico <= 60 palabras, usando solo PAC-### y 0 PII."""
    cumplidos: List[str] = []
    faltantes: List[str] = []
    incumplidos: List[str] = []

    for k in CRITERION_ORDER:
        ev = criterios[k]
        if CRITERION_TYPES[k] == "inclusion":
            if ev.estado == "cumple":
                cumplidos.append(SHORT_NAMES[k])
            elif ev.estado == "sin_info":
                faltantes.append(MISSING_NAMES[k])
            elif ev.estado == "no_cumple":
                incumplidos.append(FAIL_NAMES[k])
        else:
            if ev.estado in {"no_cumple", "no_aplica"}:
                if ev.estado == "no_cumple":
                    cumplidos.append(SHORT_NAMES[k])
            elif ev.estado == "sin_info":
                faltantes.append(MISSING_NAMES[k])
            elif ev.estado == "cumple":
                incumplidos.append(FAIL_NAMES[k])

    cie_tag = f" ({cie10_codigo})" if cie10_codigo else ""
    cumplidos_str = ", ".join(cumplidos) if cumplidos else "ninguno confirmado"

    if resultado == "candidato":
        requiere_aviso = True
        texto = (
            f"EST-01 {paciente_id}{cie_tag}: Posible candidato. "
            f"Cumple: {cumplidos_str}. Faltan: ninguno. "
            "Validar criterios en consulta antes de conversar con el paciente."
        )
    elif resultado == "revisar":
        requiere_aviso = True
        falt_str = ", ".join(faltantes)
        texto = (
            f"EST-01 {paciente_id}{cie_tag}: Revisar elegibilidad. "
            f"Cumple: {cumplidos_str}. Falta verificar: {falt_str}. "
            "Decisión final corresponde al médico tratante."
        )
    else:
        requiere_aviso = False
        inc_str = ", ".join(incumplidos)
        falt_str = ", ".join(faltantes) if faltantes else "ninguno"
        texto = (
            f"EST-01 {paciente_id}{cie_tag}: No candidato. "
            f"Motivo: {inc_str}. Cumple: {cumplidos_str}. Faltan: {falt_str}. "
            "Sin aviso activo al paciente."
        )

    words = texto.split()
    if len(words) > 60:
        texto = " ".join(words[:60])
        words = texto.split()

    assert len(words) <= 60, f"Violación CA6: aviso supera 60 palabras ({len(words)})"
    assert paciente_id in texto, "Violación CA6: falta PAC-### en el aviso"
    assert_no_pii_leak(texto, redaction)

    return DoctorAlert(
        requiere_aviso=requiere_aviso,
        paciente_id=paciente_id,
        medico_id=medico_id,
        texto=texto,
        conteo_palabras=len(words),
        criterios_cumplidos=cumplidos,
        criterios_faltantes=faltantes,
        estado_revision=estado_revision,
    )


class DoctorAuditStore:
    """Registro append-only JSONL de decisiones médicas (visto, acepto_evaluar, descarto)."""

    def __init__(self, path: Path = DEFAULT_AUDIT_PATH) -> None:
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def record(
        self,
        nota_id: str,
        paciente_id: str,
        medico_id: str,
        estado: DoctorAction,
        comentario: str = "",
    ) -> DoctorDecisionRecord:
        raw_comment = comentario.strip()
        clean_comment = redact_pii(raw_comment).sanitized_text if raw_comment else ""
        rec = DoctorDecisionRecord(
            nota_id=nota_id,
            paciente_id=paciente_id,
            medico_id=medico_id,
            estado=estado,
            comentario=clean_comment,
            timestamp_utc=datetime.now(timezone.utc).isoformat(),
        )
        with self.path.open("a", encoding="utf-8") as fh:
            fh.write(rec.model_dump_json() + "\n")
        return rec

    def list_records(self) -> List[DoctorDecisionRecord]:
        if not self.path.exists():
            return []
        records: List[DoctorDecisionRecord] = []
        with self.path.open("r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if line:
                    records.append(DoctorDecisionRecord.model_validate_json(line))
        return records

    def latest_by_note(self) -> Dict[str, DoctorDecisionRecord]:
        latest: Dict[str, DoctorDecisionRecord] = {}
        for rec in self.list_records():
            latest[rec.nota_id] = rec
        return latest
