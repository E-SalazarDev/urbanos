"""Configuración central del pipeline MLOps de UrbanOS (deterioro vial por tramos)."""

from pathlib import Path

RAIZ_ML = Path(__file__).resolve().parents[1]
DIR_DATOS = RAIZ_ML / "data" / "pipeline"
DIR_MODELOS = RAIZ_ML / "models"
DIR_REPORTES = RAIZ_ML / "reports"

SEMILLA = 42
N_TRAMOS_REFERENCIA = 1200
N_TRAMOS_LOTE_NUEVO = 400

COLUMNAS_FEATURES = [
    "n_d00_longitudinal",
    "n_d10_transversal",
    "n_d20_piel_cocodrilo",
    "n_d40_bache",
    "area_danada_m2",
    "confianza_media",
    "trafico_diario",
    "antiguedad_pavimento_anios",
]
COLUMNA_OBJETIVO = "nivel_deterioro"
CLASES = ["verde", "amarillo", "rojo"]

# Límites aproximados del municipio de Tlaxcala (para validar GPS)
LAT_MIN, LAT_MAX = 19.26, 19.36
LON_MIN, LON_MAX = -98.28, -98.18

# Compuertas de calidad (quality gates) del modelo
F1_MACRO_MINIMO = 0.80
RECALL_ROJO_MINIMO = 0.85

# Reglas de datos
PROPORCION_MIN_POR_CLASE = 0.15
MAX_NULOS = 0.0

# Monitoreo de drift (PSI)
PSI_ALERTA = 0.10
PSI_CRITICO = 0.25
