"""Entrena, evalúa, aplica compuertas de calidad y versiona el modelo de deterioro por tramo.

Compara un modelo base (regresión logística) contra un Random Forest,
registra todo en MLflow (parámetros, métricas, artefactos y versión en el
Model Registry) y guarda una tarjeta del modelo (model_card.json).
Si el mejor modelo no supera las compuertas, el proceso termina con error
y el pipeline de CI/CD se detiene: no se despliega nada.
"""

import argparse
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import classification_report, confusion_matrix, f1_score, recall_score
from sklearn.model_selection import StratifiedKFold, cross_val_score, train_test_split
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from ml.pipeline import config
from ml.pipeline.validar_datos import huella

NOMBRE_REGISTRO = "urbanos-deterioro-tramos"


def candidatos() -> dict:
    return {
        "baseline_logistica": make_pipeline(
            StandardScaler(), LogisticRegression(max_iter=2000, random_state=config.SEMILLA)
        ),
        "random_forest": RandomForestClassifier(
            n_estimators=300, max_depth=10, min_samples_leaf=3,
            class_weight="balanced", random_state=config.SEMILLA, n_jobs=-1,
        ),
    }


def evaluar(modelo, x_test, y_test) -> dict:
    inicio = time.perf_counter()
    pred = modelo.predict(x_test)
    latencia_ms = (time.perf_counter() - inicio) / len(x_test) * 1000
    return {
        "f1_macro": round(float(f1_score(y_test, pred, average="macro")), 4),
        "recall_rojo": round(float(recall_score(y_test, pred, labels=["rojo"], average="macro")), 4),
        "accuracy": round(float((pred == y_test).mean()), 4),
        "latencia_ms_por_tramo": round(latencia_ms, 4),
        "matriz_confusion": confusion_matrix(y_test, pred, labels=config.CLASES).tolist(),
        "reporte": classification_report(y_test, pred, labels=config.CLASES, output_dict=True, zero_division=0),
    }


def importancia(modelo, x_test, y_test) -> dict:
    r = permutation_importance(modelo, x_test, y_test, scoring="f1_macro", n_repeats=5,
                               random_state=config.SEMILLA)
    pares = zip(config.COLUMNAS_FEATURES, np.round(r.importances_mean, 4).tolist(), strict=True)
    return dict(sorted(pares, key=lambda kv: -kv[1]))


def pasa_compuertas(m: dict) -> list[str]:
    fallas = []
    if m["f1_macro"] < config.F1_MACRO_MINIMO:
        fallas.append(f"F1 macro {m['f1_macro']} < {config.F1_MACRO_MINIMO}")
    if m["recall_rojo"] < config.RECALL_ROJO_MINIMO:
        fallas.append(f"Recall clase rojo {m['recall_rojo']} < {config.RECALL_ROJO_MINIMO}")
    return fallas


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--datos", default=str(config.DIR_DATOS / "tramos_referencia.csv"))
    parser.add_argument("--version", default=os.getenv("MODEL_VERSION", "1.0.0"))
    args = parser.parse_args()

    ruta = Path(args.datos)
    df = pd.read_csv(ruta)
    x, y = df[config.COLUMNAS_FEATURES], df[config.COLUMNA_OBJETIVO]
    x_train, x_test, y_train, y_test = train_test_split(
        x, y, test_size=0.25, stratify=y, random_state=config.SEMILLA
    )

    try:
        import mlflow
        import mlflow.sklearn

        uri = os.getenv("MLFLOW_TRACKING_URI", f"sqlite:///{(config.RAIZ_ML / 'mlflow.db').as_posix()}")
        mlflow.set_tracking_uri(uri)
        mlflow.set_experiment("urbanos-fase3-deterioro-tramos")
    except ImportError:
        mlflow = None

    cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=config.SEMILLA)
    resultados = {}
    for nombre, modelo in candidatos().items():
        cv_f1 = cross_val_score(modelo, x_train, y_train, cv=cv, scoring="f1_macro")
        modelo.fit(x_train, y_train)
        metricas = evaluar(modelo, x_test, y_test)
        metricas["cv_f1_macro_media"] = round(float(cv_f1.mean()), 4)
        metricas["cv_f1_macro_std"] = round(float(cv_f1.std()), 4)
        resultados[nombre] = (modelo, metricas)
        print(f"{nombre}: F1={metricas['f1_macro']} recall_rojo={metricas['recall_rojo']} "
              f"CV={metricas['cv_f1_macro_media']}±{metricas['cv_f1_macro_std']}")
        if mlflow:
            with mlflow.start_run(run_name=f"{nombre}-v{args.version}"):
                mlflow.set_tags({"modelo": nombre, "version": args.version,
                                 "git_sha": os.getenv("GITHUB_SHA", "local"), "datos_huella": huella(ruta)})
                mlflow.log_params({k: v for k, v in modelo.get_params().items()
                                   if isinstance(v, (int, float, str, bool)) and len(str(v)) < 200})
                mlflow.log_metrics({k: v for k, v in metricas.items() if isinstance(v, float)})

    mejor = max(resultados, key=lambda k: resultados[k][1]["f1_macro"])
    modelo, metricas = resultados[mejor]
    fallas = pasa_compuertas(metricas)

    config.DIR_MODELOS.mkdir(parents=True, exist_ok=True)
    config.DIR_REPORTES.mkdir(parents=True, exist_ok=True)
    tarjeta = {
        "nombre": NOMBRE_REGISTRO,
        "version": args.version,
        "modelo_seleccionado": mejor,
        "fecha_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "git_sha": os.getenv("GITHUB_SHA", "local"),
        "datos": {"archivo": ruta.name, "huella_sha256": huella(ruta), "filas": len(df)},
        "metricas": {k: v for k, v in metricas.items() if k != "reporte"},
        "comparacion": {n: {k: m[k] for k in ("f1_macro", "recall_rojo", "cv_f1_macro_media", "latencia_ms_por_tramo")}
                        for n, (_, m) in resultados.items()},
        "importancia_variables": importancia(modelo, x_test, y_test),
        "compuertas": {"f1_macro_minimo": config.F1_MACRO_MINIMO, "recall_rojo_minimo": config.RECALL_ROJO_MINIMO,
                       "fallas": fallas, "aprobado": not fallas},
    }
    ruta_tarjeta = config.DIR_REPORTES / "model_card.json"
    ruta_tarjeta.write_text(json.dumps(tarjeta, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(tarjeta["compuertas"], indent=2, ensure_ascii=False))

    if fallas:
        print("El modelo NO pasa las compuertas de calidad. Se detiene el pipeline.")
        sys.exit(1)

    joblib.dump(modelo, config.DIR_MODELOS / f"deterioro_tramos_v{args.version}.joblib")
    if mlflow:
        with mlflow.start_run(run_name=f"campeon-{mejor}-v{args.version}"):
            mlflow.set_tags({"campeon": "si", "version": args.version})
            mlflow.log_metrics({k: v for k, v in metricas.items() if isinstance(v, float)})
            mlflow.log_artifact(str(config.DIR_REPORTES / "model_card.json"))
            mlflow.sklearn.log_model(modelo, name="modelo", registered_model_name=NOMBRE_REGISTRO,
                                     input_example=x_test.head(3))
    print(f"Modelo campeón: {mejor} v{args.version} guardado y registrado.")


if __name__ == "__main__":
    main()
