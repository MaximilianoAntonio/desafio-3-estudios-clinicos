"""Esquemas Pydantic estrictos para el asistente clínico EST-01."""

from __future__ import annotations

from datetime import date
from typing import Dict, List, Literal, Optional
from pydantic import BaseModel, Field

CriterionKey = Literal[
    "edad",
    "diagnostico",
    "hba1c",
    "embarazo",
    "renal",
    "insulina",
    "otro_estudio",
]

CriterionType = Literal["inclusion", "exclusion"]
CriterionStatus = Literal["cumple", "no_cumple", "sin_info", "no_aplica"]
PatientOutcome = Literal["candidato", "no_candidato", "revisar"]
DoctorAction = Literal["pendiente", "visto", "acepto_evaluar", "descarto"]
Hl7Format = Literal["fhir", "v2"]
MedicationCategory = Literal[
    "antidiabetico_no_insulinico",
    "insulina",
    "cardiovascular_antihipertensivo",
    "hipolipemiante",
    "hospitalario_soporte",
    "otro",
]

CRITERION_ORDER: List[CriterionKey] = [
    "edad",
    "diagnostico",
    "hba1c",
    "embarazo",
    "renal",
    "insulina",
    "otro_estudio",
]

CRITERION_TYPES: Dict[CriterionKey, CriterionType] = {
    "edad": "inclusion",
    "diagnostico": "inclusion",
    "hba1c": "inclusion",
    "embarazo": "exclusion",
    "renal": "exclusion",
    "insulina": "exclusion",
    "otro_estudio": "exclusion",
}

CRITERION_LABELS: Dict[CriterionKey, str] = {
    "edad": "Edad 40–75 años",
    "diagnostico": "DM2 diagnosticada >= 1 año",
    "hba1c": "HbA1c 7,5 % – 10,0 %",
    "embarazo": "Embarazo (exclusión)",
    "renal": "Insuficiencia renal grave (VFG < 30)",
    "insulina": "Uso de insulina (exclusión)",
    "otro_estudio": "Otro estudio en últimos 6 meses",
}

STATUS_DISPLAY: Dict[CriterionStatus, str] = {
    "cumple": "cumple",
    "no_cumple": "no cumple",
    "sin_info": "sin información",
    "no_aplica": "no aplica",
}

OUTCOME_DISPLAY: Dict[PatientOutcome, str] = {
    "candidato": "posible candidato",
    "no_candidato": "no candidato",
    "revisar": "revisar",
}

REFERENCE_DATE = date(2026, 12, 16)


class ClinicalNoteInput(BaseModel):
    nota_id: str
    paciente_id: str
    tipo_identificador: str = "7"
    sexo_biologico_codigo: str = "93"
    medico_id: str = "MED-00"
    texto: str


class PiiSummary(BaseModel):
    tiene_pii: bool = False
    tipos_ocultados: List[str] = Field(default_factory=list)
    por_tipo: Dict[str, int] = Field(default_factory=dict)
    total_entidades: int = 0


class CriterionEvaluation(BaseModel):
    criterio: CriterionKey
    tipo: CriterionType
    estado: CriterionStatus
    etiqueta_humana: str
    cita: str = ""
    start_char: Optional[int] = None
    end_char: Optional[int] = None
    valor_extraido: Optional[str] = None
    justificacion: str = ""


class DoctorAlert(BaseModel):
    requiere_aviso: bool
    paciente_id: str
    medico_id: str
    texto: str
    conteo_palabras: int
    criterios_cumplidos: List[str] = Field(default_factory=list)
    criterios_faltantes: List[str] = Field(default_factory=list)
    estado_revision: DoctorAction = "pendiente"


class DiagnosticFinding(BaseModel):
    codigo: str
    tipo_alerta: Literal["anomalia_ingreso", "riesgo_modelo", "dato_faltante"]
    titulo: str
    diagnostico: str
    solucion_propuesta: str
    accion_boton: str
    texto_corregido_simulacion: Optional[str] = None
    solicitud_clinica_sugerida: Optional[str] = None


class DetectedMedication(BaseModel):
    """Fármaco activo detectado como información complementaria (no altera criterios EST-01)."""

    nombre: str
    dosis_esquema: str = ""
    categoria: MedicationCategory = "otro"
    es_insulina: bool = False
    cita: str
    start_char: int
    end_char: int


class ScreeningResult(BaseModel):
    nota_id: str
    paciente_id: str
    medico_id: str
    tipo_identificador_codigo: str
    tipo_identificador_valor: str
    sexo_biologico_codigo: str
    sexo_biologico_valor: str
    cie10_codigo: Optional[str] = None
    cie10_descripcion: Optional[str] = None
    resultado: PatientOutcome
    resultado_display: str
    criterios: Dict[CriterionKey, CriterionEvaluation]
    texto_sanitizado: str
    pii_resumen: PiiSummary
    aviso_medico: DoctorAlert
    motor_usado: str
    latencia_ms: float
    costo_usd: float = 0.0
    advertencias: List[str] = Field(default_factory=list)
    tiene_alerta_fallo: bool = False
    hallazgos_diagnosticos: List[DiagnosticFinding] = Field(default_factory=list)
    medicamentos_detectados: List[DetectedMedication] = Field(default_factory=list)
    baseline_resultado: Optional[PatientOutcome] = None


class DoctorDecisionRequest(BaseModel):
    estado: Literal["visto", "acepto_evaluar", "descarto"]
    medico_id: str = "MED-01"
    comentario: str = ""


class DoctorDecisionRecord(BaseModel):
    nota_id: str
    paciente_id: str
    medico_id: str
    estado: DoctorAction
    comentario: str = ""
    timestamp_utc: str


class CustomNoteRequest(BaseModel):
    texto: str
    paciente_id: str = "PAC-999"
    sexo_biologico_codigo: str = "2"
    medico_id: str = "MED-01"
    motor: Literal["local", "gemini"] = "local"


class Hl7CustomExportRequest(CustomNoteRequest):
    formato: Hl7Format = "fhir"
    estado_decision: DoctorAction = "pendiente"
    comentario_decision: str = ""
