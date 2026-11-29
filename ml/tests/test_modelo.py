"""Pruebas del modelo y del monitoreo: compuertas de calidad y detección de drift."""

import numpy as np
import pandas as pd

from ml.pipeline import config
from ml.pipeline.entrenar import candidatos, evaluar, pasa_compuertas
from ml.pipeline.generar_datos import generar_tramos
from ml.pipeline.monitoreo import estado, psi


def test_modelo_supera_compuertas():
    df = generar_tramos(900, semilla=11)
    x, y = df[config.COLUMNAS_FEATURES], df[config.COLUMNA_OBJETIVO]
    modelo = candidatos()["baseline_logistica"].fit(x.iloc[:700], y.iloc[:700])
    metricas = evaluar(modelo, x.iloc[700:], y.iloc[700:])
    assert pasa_compuertas(metricas) == []


def test_modelo_predice_solo_clases_validas():
    df = generar_tramos(300, semilla=3)
    modelo = candidatos()["baseline_logistica"].fit(df[config.COLUMNAS_FEATURES], df[config.COLUMNA_OBJETIVO])
    assert set(modelo.predict(df[config.COLUMNAS_FEATURES])) <= set(config.CLASES)


def test_compuertas_rechazan_modelo_malo():
    fallas = pasa_compuertas({"f1_macro": 0.5, "recall_rojo": 0.4})
    assert len(fallas) == 2


def test_psi_sin_cambio_es_estable():
    serie = pd.Series(np.random.default_rng(0).normal(0, 1, 2000))
    assert estado(psi(serie, serie)) == "estable"


def test_psi_detecta_drift():
    rng = np.random.default_rng(0)
    ref, actual = pd.Series(rng.normal(0, 1, 2000)), pd.Series(rng.normal(1.5, 1, 2000))
    assert estado(psi(ref, actual)) == "critico"
