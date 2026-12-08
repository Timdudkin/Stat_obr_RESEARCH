"""Менеджер наборов данных; проверяет качество входа до сохранения проекта."""
from __future__ import annotations
import pandas as pd
from .project_storage import ProjectStorage


class DatasetManager:
    def __init__(self, storage: ProjectStorage):
        self.storage = storage

    def register(self, project_id: str, filename: str, raw: bytes, frame: pd.DataFrame) -> dict:
        # В будущем сюда добавится аудит схемы и выбор листа Excel.
        if frame.columns.has_duplicates:
            raise ValueError("Одинаковые имена столбцов: переименуйте их перед загрузкой")
        return self.storage.add_dataset(project_id, filename, raw, frame)

    def load(self, project_id: str, dataset_id: str, version: int | None = None) -> pd.DataFrame:
        return self.storage.load_dataset(project_id, dataset_id, version)
