"""Pruebas automatizadas de datos: el validador debe aprobar datos sanos y rechazar datos malos."""

import numpy as np
import pytest

from ml.pipeline.generar_datos import generar_tramos
from ml.pipeline.validar_datos import validar


@pytest.fixture
def tramos():
    return generar_tramos(300, semilla=7)


def test_datos_sanos_pasan(tramos):
    assert validar(tramos) == []


def test_detecta_nulos(tramos):
    tramos.loc[0, "area_danada_m2"] = np.nan
    assert any("nulos" in e for e in validar(tramos))


def test_detecta_gps_fuera_del_municipio(tramos):
    tramos.loc[0, "latitud"] = 25.0
    assert any("Latitudes" in e for e in validar(tramos))


def test_detecta_duplicados(tramos):
    tramos.loc[1, "tramo_id"] = tramos.loc[0, "tramo_id"]
    assert any("duplicados" in e for e in validar(tramos))


def test_detecta_confianza_invalida(tramos):
    tramos.loc[0, "confianza_media"] = 1.5
    assert any("Confianza" in e for e in validar(tramos))


def test_detecta_desbalance(tramos):
    tramos["nivel_deterioro"] = "verde"
    assert any("desbalance" in e for e in validar(tramos))


def test_detecta_columna_faltante(tramos):
    assert any("Faltan columnas" in e for e in validar(tramos.drop(columns=["n_d40_bache"])))


def test_generacion_reproducible():
    assert generar_tramos(50, semilla=1).equals(generar_tramos(50, semilla=1))
