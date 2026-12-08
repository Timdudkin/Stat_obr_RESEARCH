"""Все редактирования проходят через этот шлюз и создают новую версию.

В частности, 'Отменить' НЕ удаляет историю: восстановление версии — новая
операция, которая не затрагивает сохранённые исследовательские результаты.
"""
from __future__ import annotations
import pandas as pd
from .project_storage import ProjectStorage


class OperationManager:
    def __init__(self, storage: ProjectStorage):
        self.storage = storage

    def apply(self, project_id: str, dataset_id: str, frame: pd.DataFrame,
              description: str, expected_version: int) -> int:
        return self.storage.commit_dataset(project_id, dataset_id, frame, description, expected_version)

    def restore(self, project_id: str, dataset_id: str, version_to_restore: int,
                expected_version: int) -> int:
        earlier = self.storage.load_dataset(project_id, dataset_id, version_to_restore)
        return self.apply(project_id, dataset_id, earlier,
                          f"Восстановлена версия {version_to_restore}", expected_version)
