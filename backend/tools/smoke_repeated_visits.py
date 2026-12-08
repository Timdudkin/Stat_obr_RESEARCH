"""Offline smoke: four-visit study → SQLite → report links → ZIP → replay.

Run: python -m tools.smoke_repeated_visits
Uses only synthetic data and temporary directories, no Streamlit or pyarrow.
"""
from __future__ import annotations

import json
import tempfile
from pathlib import Path

import pandas as pd

from core.identity_manager import IdentityManager
from core.project_storage import ProjectStorage
from core.repeated_visits_manager import RepeatedVisitsManager
from core.study_manager import StudyManager
from core.workspace_backup import WorkspaceArchive


def main():
    with tempfile.TemporaryDirectory(prefix="stobr_v09_") as tmp:
        root = Path(tmp)
        original = ProjectStorage(root / "projects")
        project = original.create_project("Synthetic 4 visits")["id"]
        sample = Path(__file__).resolve().parents[1] / "examples" / "demo_multiple_visits.csv"
        frame = pd.read_csv(sample, dtype={"patient": "string", "visit": "string", "measurement": "string"})
        dataset = original.add_dataset(project, sample.name, sample.read_bytes(), frame)["id"]
        IdentityManager(original).save(project, dataset, {
            "patient": ["patient"], "visit": ["visit"], "measurement": ["measurement"]}, 1)
        plan = {"method": "friedman", "outcome": "score", "visits": [["V1"], ["V2"], ["V3"], ["V4"]],
                "posthoc": True}
        manager = RepeatedVisitsManager(original)
        run_id = manager.save(project, dataset, 1, plan)
        study_id = StudyManager(original).save(project, dataset, 1, {
            "name": "Synthetic study", "question": "Difference between four visits?",
            "design": "repeated", "repeated_ids": [run_id]})
        backup = root / "backup.zip"
        WorkspaceArchive(original).create(backup)
        WorkspaceArchive.restore(backup, root / "restored")
        restored = ProjectStorage(root / "restored")
        reproduction = RepeatedVisitsManager(restored).replay(project, dataset, run_id)
        assert reproduction["reproduced"]
        assert StudyManager(restored).list(project, dataset)[0]["id"] == study_id
        print(json.dumps({"success": True, "patients": reproduction["result"]["n_complete_patients"],
                          "visits": reproduction["result"]["n_visits"],
                          "statistic": reproduction["result"]["statistic"],
                          "p": reproduction["result"]["p"],
                          "posthoc_pairs": len(reproduction["result"]["posthoc"])},
                         ensure_ascii=False))


if __name__ == "__main__":
    main()
