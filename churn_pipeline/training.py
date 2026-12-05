"""Обучение с уже выбранными в ДЗ №7 параметрами, без повторного Random Search."""
import logging
import time

from .preprocessing import make_model


def train_baseline(train, config):
    """Линейная базовая модель на тех же train-признаках."""
    from sklearn.impute import SimpleImputer
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import Pipeline
    from sklearn.preprocessing import StandardScaler

    model = Pipeline([
        ("imputer", SimpleImputer(strategy=config["preprocessing"]["imputation"])),
        ("scaler", StandardScaler()),
        ("clf", LogisticRegression(**config["baseline"], random_state=config["seed"])),
    ])
    model.fit(train[config["features"]], train[config["target"]])
    logging.getLogger(__name__).info("Базовая LogisticRegression обучена на train")
    return model


def train_model(train, config):
    started = time.perf_counter()
    model = make_model(config, train[config["target"]])
    model.fit(train[config["features"]], train[config["target"]])
    logging.getLogger(__name__).info("Обучение завершено за %.3f с", time.perf_counter() - started)
    return model
