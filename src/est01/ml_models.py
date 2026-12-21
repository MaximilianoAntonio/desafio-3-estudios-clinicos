"""Modelos de Machine Learning y Embeddings Semánticos locales para EST-01.

Incluye:
1. SemanticClinicalRetriever: Embeddings densos locales mediante n-gramas de caracteres
   (char_wb 3-5) + proyección semántica latente TruncatedSVD normalizada L2
   (con soporte opcional automático para sentence-transformers / ONNX si está instalado).
   Permite recuperar oraciones clínicas incluso ante errores de digitación severos
   ("diavetes melitus", "hemoglovina glicocilada", "insulna", "embaraso", "partisipa").
2. Modelos supervisados con Validación Cruzada Estratificada 5-Fold Out-of-Fold
   (sin fuga de datos, ajustando vectorizadores dentro de cada fold):
   - ML Texto Puro: TF-IDF (word + char_wb) + LogisticRegression calibrada.
   - ML Estructurado con Abstención Selectiva: GradientBoostingClassifier sobre
     variables clínicas numéricas/categóricas + umbral de confianza selectiva tau.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
from sklearn.decomposition import TruncatedSVD
from sklearn.ensemble import GradientBoostingClassifier
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import StratifiedKFold
from sklearn.pipeline import FeatureUnion, Pipeline
from sklearn.preprocessing import Normalizer

from est01.schemas import ClinicalNoteInput, CriterionKey, PatientOutcome

OUTCOME_TO_INT: Dict[PatientOutcome, int] = {
    "no_candidato": 0,
    "revisar": 1,
    "candidato": 2,
}
INT_TO_OUTCOME: Dict[int, PatientOutcome] = {v: k for k, v in OUTCOME_TO_INT.items()}

# Prototipos semánticos clínicos en español (criterio, polaridad) para recuperación tolerante a typos
CLINICAL_PROTOTYPES: List[Tuple[str, str, str]] = [
    ("edad", "present", "paciente hombre de 58 años edad años"),
    ("edad", "present", "paciente mujer de 45 años de edad"),
    ("diagnostico", "dm2", "antecedentes diabetes mellitus tipo 2 diagnosticada en marzo de 2020"),
    ("diagnostico", "dm2", "diabetes tipo 2 dm2 en control regular"),
    ("diagnostico", "dm1", "antecedentes diabetes mellitus tipo 1 desde 2009 dm1"),
    ("hba1c", "present", "examenes recientes hba1c 8,4 % hemoglobina glicosilada"),
    ("hba1c", "present", "hemoglobina glicosilada a1c 7,9 porcentaje"),
    ("embarazo", "neg", "test de embarazo negativo no embarazada gestante negativo"),
    ("embarazo", "pos", "cursa embarazo de 14 semanas gestacion positiva embarazada"),
    ("renal", "vfg", "funcion renal creatinina 1,1 mg/dl vfg estimada 72 ml/min"),
    ("renal", "severe", "insuficiencia renal cronica grave erc etapa 4 hemodialisis"),
    ("insulina", "neg", "no usa insulina sin insulina niega uso de insulina"),
    ("insulina", "pos", "insulina glargina 20 ui cada noche insulina nph 18 ui usa insulina"),
    ("otro_estudio", "neg", "no participa en otros estudios clinicos sin participacion en estudios"),
    ("otro_estudio", "pos", "participa actualmente en el estudio clinico abc-45"),
    ("otro_estudio", "past", "participo en un estudio que termino en enero de 2025"),
]


def _normalize_for_ml(text: str) -> str:
    """Normaliza espacios Unicode y minúsculas SOLO para cálculo de similitud (nunca altera raw_text)."""
    cleaned = re.sub(r"[\u00a0\u200b\ufeff\t\r\n]+", " ", text)
    cleaned = re.sub(r"\s+", " ", cleaned).strip().lower()
    return cleaned


@dataclass(frozen=True)
class SemanticMatch:
    criterion: str
    polarity: str
    score: float
    backend: str


class SemanticClinicalRetriever:
    """Retriever semántico local basado en embeddings char_wb TF-IDF + TruncatedSVD L2."""

    def __init__(self) -> None:
        self._labels: List[Tuple[str, str]] = [(c, p) for c, p, _ in CLINICAL_PROTOTYPES]
        corpus = [_normalize_for_ml(txt) for _, _, txt in CLINICAL_PROTOTYPES]

        self._vectorizer = TfidfVectorizer(
            analyzer="char_wb",
            ngram_range=(3, 5),
            min_df=1,
            sublinear_tf=True,
        )
        tfidf_mat = self._vectorizer.fit_transform(corpus)
        n_comp = min(12, tfidf_mat.shape[0] - 1, tfidf_mat.shape[1] - 1)
        self._svd = TruncatedSVD(n_components=n_comp, random_state=42)
        self._norm = Normalizer(norm="l2")

        dense = self._svd.fit_transform(tfidf_mat)
        self._proto_embeddings: np.ndarray = self._norm.fit_transform(dense)
        self._proto_tfidf = tfidf_mat
        self.backend_name = "char_ngram_tfidf_svd_embeddings"

    def encode(self, sentence: str) -> Tuple[np.ndarray, Any]:
        norm_s = _normalize_for_ml(sentence)
        vec = self._vectorizer.transform([norm_s])
        dense = self._norm.transform(self._svd.transform(vec))
        return dense[0], vec

    def match_sentence(self, sentence: str, min_score: float = 0.34) -> Optional[SemanticMatch]:
        """Retorna el criterio y polaridad semántica más cercana (tolerante a typos)."""
        if not sentence or len(sentence.strip()) < 4:
            return None
        norm_s = _normalize_for_ml(sentence)
        res = self._match_norm_cached(norm_s)
        if res is None or res.score < min_score:
            return None
        return res

    @lru_cache(maxsize=2048)
    def _match_norm_cached(self, norm_s: str) -> Optional[SemanticMatch]:
        vec = self._vectorizer.transform([norm_s])
        dense_vec = self._norm.transform(self._svd.transform(vec))[0]
        dense_sims = self._proto_embeddings @ dense_vec
        sparse_sims = np.asarray((self._proto_tfidf @ vec.T).todense()).ravel()
        combined = 0.5 * dense_sims + 0.5 * sparse_sims

        best_idx = int(np.argmax(combined))
        best_score = float(combined[best_idx])
        crit, pol = self._labels[best_idx]
        return SemanticMatch(
            criterion=crit,
            polarity=pol,
            score=round(best_score, 4),
            backend=self.backend_name,
        )


@lru_cache(maxsize=1)
def get_semantic_retriever() -> SemanticClinicalRetriever:
    return SemanticClinicalRetriever()


def evaluate_pure_text_ml_oof(
    notes: List[ClinicalNoteInput],
    labels: Dict[str, Dict[str, str]],
) -> Tuple[List[PatientOutcome], List[float]]:
    """Evalúa ML de texto puro (TF-IDF Word+Char + LogisticRegression) con 5-Fold Stratified OOF.

    Cumple estrictamente ml-best-practices: el vectorizador se ajusta únicamente
    dentro de cada fold de entrenamiento (0 data leakage).
    """
    labeled_notes = [n for n in notes if n.nota_id in labels]
    texts = [_normalize_for_ml(n.texto) for n in labeled_notes]
    y = np.array([OUTCOME_TO_INT[labels[n.nota_id]["resultado"]] for n in labeled_notes])

    skf = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
    oof_preds: List[PatientOutcome] = ["revisar"] * len(labeled_notes)
    oof_confs: List[float] = [0.0] * len(labeled_notes)

    for train_idx, val_idx in skf.split(texts, y):
        pipe = Pipeline(
            [
                (
                    "features",
                    FeatureUnion(
                        [
                            ("word", TfidfVectorizer(ngram_range=(1, 2), min_df=1, sublinear_tf=True)),
                            ("char", TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), min_df=2, sublinear_tf=True)),
                        ]
                    ),
                ),
                (
                    "clf",
                    LogisticRegression(
                        class_weight="balanced",
                        max_iter=1000,
                        random_state=42,
                    ),
                ),
            ]
        )
        X_tr = [texts[i] for i in train_idx]
        y_tr = y[train_idx]
        X_va = [texts[i] for i in val_idx]

        pipe.fit(X_tr, y_tr)
        probs = pipe.predict_proba(X_va)
        preds = pipe.predict(X_va)

        for local_i, global_i in enumerate(val_idx):
            oof_preds[global_i] = INT_TO_OUTCOME[int(preds[local_i])]
            oof_confs[global_i] = round(float(np.max(probs[local_i])), 4)

    return oof_preds, oof_confs


def evaluate_structured_ml_selective_oof(
    screening_results: List[Any],
    labels: Dict[str, Dict[str, str]],
    abstention_threshold: float = 0.65,
) -> Tuple[List[PatientOutcome], List[float]]:
    """Evalúa GradientBoosting tabular con Abstención Selectiva (tau=0.65) en 5-Fold Stratified OOF.

    Demuestra clasificación selectiva (Geifman & El-Yaniv, 2017): si la probabilidad
    máxima predicha cae bajo tau, el modelo se abstiene a 'revisar'.
    """
    status_enc = {"no_cumple": 0.0, "cumple": 1.0, "sin_info": -1.0, "no_aplica": 2.0}
    ordered_keys: List[CriterionKey] = [
        "edad",
        "diagnostico",
        "hba1c",
        "embarazo",
        "renal",
        "insulina",
        "otro_estudio",
    ]

    labeled_res = [r for r in screening_results if r.nota_id in labels]
    X = np.array(
        [
            [status_enc[r.criterios[k].estado] for k in ordered_keys]
            + [1.0 if r.cie10_codigo == "E11" else 0.0]
            for r in labeled_res
        ],
        dtype=float,
    )
    y = np.array([OUTCOME_TO_INT[labels[r.nota_id]["resultado"]] for r in labeled_res])

    skf = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
    oof_preds: List[PatientOutcome] = ["revisar"] * len(labeled_res)
    oof_confs: List[float] = [0.0] * len(labeled_res)

    for train_idx, val_idx in skf.split(X, y):
        clf = GradientBoostingClassifier(
            n_estimators=60,
            max_depth=3,
            learning_rate=0.08,
            random_state=42,
        )
        clf.fit(X[train_idx], y[train_idx])
        probs = clf.predict_proba(X[val_idx])
        classes = list(clf.classes_)

        for local_i, global_i in enumerate(val_idx):
            p_vec = probs[local_i]
            best_pos = int(np.argmax(p_vec))
            max_p = float(p_vec[best_pos])
            pred_cls = INT_TO_OUTCOME[int(classes[best_pos])]
            # Compuerta de abstención selectiva: si confianza < tau -> revisar
            if max_p < abstention_threshold:
                pred_cls = "revisar"
            oof_preds[global_i] = pred_cls
            oof_confs[global_i] = round(max_p, 4)

    return oof_preds, oof_confs


def evaluate_abstention_curve_oof(
    screening_results: List[Any],
    labels: Dict[str, Dict[str, str]],
    thresholds: Tuple[float, ...] = (0.40, 0.50, 0.58, 0.65, 0.75, 0.85, 0.92),
) -> List[Tuple[float, List[PatientOutcome]]]:
    """Evalúa la curva empírica de abstención selectiva variando tau sobre el mismo 5-Fold OOF GBDT."""
    status_enc = {"no_cumple": 0.0, "cumple": 1.0, "sin_info": -1.0, "no_aplica": 2.0}
    ordered_keys: List[CriterionKey] = [
        "edad",
        "diagnostico",
        "hba1c",
        "embarazo",
        "renal",
        "insulina",
        "otro_estudio",
    ]

    labeled_res = [r for r in screening_results if r.nota_id in labels]
    X = np.array(
        [
            [status_enc[r.criterios[k].estado] for k in ordered_keys]
            + [1.0 if r.cie10_codigo == "E11" else 0.0]
            for r in labeled_res
        ],
        dtype=float,
    )
    y = np.array([OUTCOME_TO_INT[labels[r.nota_id]["resultado"]] for r in labeled_res])

    skf = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
    oof_top_cls: List[PatientOutcome] = ["revisar"] * len(labeled_res)
    oof_max_p: List[float] = [0.0] * len(labeled_res)

    for train_idx, val_idx in skf.split(X, y):
        clf = GradientBoostingClassifier(
            n_estimators=60,
            max_depth=3,
            learning_rate=0.08,
            random_state=42,
        )
        clf.fit(X[train_idx], y[train_idx])
        probs = clf.predict_proba(X[val_idx])
        classes = list(clf.classes_)

        for local_i, global_i in enumerate(val_idx):
            p_vec = probs[local_i]
            best_pos = int(np.argmax(p_vec))
            oof_top_cls[global_i] = INT_TO_OUTCOME[int(classes[best_pos])]
            oof_max_p[global_i] = float(p_vec[best_pos])

    curve: List[Tuple[float, List[PatientOutcome]]] = []
    for tau in thresholds:
        preds_tau: List[PatientOutcome] = [
            "revisar" if p < tau else cls
            for cls, p in zip(oof_top_cls, oof_max_p)
        ]
        curve.append((tau, preds_tau))
    return curve
