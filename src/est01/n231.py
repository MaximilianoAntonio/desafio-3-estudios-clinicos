"""Cargador oficial de tablas Norma Técnica N°231 (DEIS/MINSAL) y codificación CIE-10."""

from __future__ import annotations

import csv
from functools import lru_cache
from pathlib import Path
from typing import Dict, Optional, Tuple

PROJECT_ROOT = Path(__file__).resolve().parents[2]
N231_DIR = PROJECT_ROOT / "data" / "raw" / "codigos_n231"

CIE10_CATALOG: Dict[str, str] = {
    "E10": "Diabetes mellitus tipo 1",
    "E11": "Diabetes mellitus tipo 2",
    "E14": "Diabetes mellitus no especificada",
}


def _load_n231_csv(filename: str) -> Dict[str, str]:
    path = N231_DIR / filename
    if not path.exists():
        return {}
    mapping: Dict[str, str] = {}
    with path.open("r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh, delimiter=";")
        for row in reader:
            code = (row.get("Código") or "").strip()
            val = (row.get("Valor") or "").strip()
            if code:
                mapping[code] = val
    return mapping


@lru_cache(maxsize=1)
def get_sexo_biologico_map() -> Dict[str, str]:
    return _load_n231_csv("sexo_biologico_v1.0.0.csv") or {
        "1": "Hombre",
        "2": "Mujer",
        "3": "Intersexual",
        "93": "No informado",
        "99": "Desconocido",
    }


@lru_cache(maxsize=1)
def get_tipo_identificador_map() -> Dict[str, str]:
    return _load_n231_csv("tipo_identificador_v1.0.0.csv") or {
        "1": "RUN",
        "7": "Número de Historia Clínica",
    }


def decode_sexo_biologico(code: str) -> str:
    return get_sexo_biologico_map().get(str(code).strip(), "Desconocido")


def decode_tipo_identificador(code: str) -> str:
    return get_tipo_identificador_map().get(str(code).strip(), "Desconocido")


def resolve_cie10(diabetes_type: Optional[str]) -> Tuple[Optional[str], Optional[str]]:
    """Asigna código CIE-10 oficial según el tipo de diabetes identificado en la nota."""
    if diabetes_type == "DM2":
        return "E11", CIE10_CATALOG["E11"]
    if diabetes_type == "DM1":
        return "E10", CIE10_CATALOG["E10"]
    if diabetes_type == "DM_UNSPEC":
        return "E14", CIE10_CATALOG["E14"]
    return None, None
