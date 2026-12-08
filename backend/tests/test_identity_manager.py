"""Все значения синтетические. Дубликаты пациента/визита допустимы, измерения — нет."""
import pandas as pd
import pytest

from core.identity_manager import IdentityManager, audit_identifiers, validate_spec
from core.project_storage import ConflictError, ProjectStorage


def fixture_data(tmp_path):
    s = ProjectStorage(tmp_path)
    p = s.create_project("Синтетические пациенты")
    frame = pd.DataFrame({"patient_key": ["001", "001", "002", "002"],
                          "visit": ["A", "A", "A", "B"],
                          "test": [1, 2, 1, 1], "S": [1.2, 2.1, 0.8, 3.9]})
    d = s.add_dataset(p["id"], "patients.csv", frame.to_csv(index=False).encode(), frame)
    return s, p["id"], d["id"], frame


def test_multilevel_ids_stable_after_reorder_and_reopen(tmp_path):
    storage, pid, did, frame = fixture_data(tmp_path)
    manager = IdentityManager(storage)
    spec = {"patient": ["patient_key"], "visit": ["visit"], "measurement": ["test"]}
    info = manager.save(pid, did, spec, 1)
    assert info["valid"] and (info["patients"], info["visits"], info["measurements"]) == (2, 3, 4)
    before = manager.export_with_ids(pid, did)
    assert before["__stobr_patient_id"].nunique() == 2
    assert before["__stobr_visit_id"].nunique() == 3
    assert before["__stobr_measurement_id"].nunique() == 4
    assert frame.columns.tolist() == ["patient_key", "visit", "test", "S"]
    again = IdentityManager(ProjectStorage(tmp_path)).export_with_ids(pid, did)
    pd.testing.assert_frame_equal(before, again)
    changed = frame.iloc[[3, 0, 2, 1]].reset_index(drop=True)
    storage.commit_dataset(pid, did, changed, "Изменён порядок", 1)
    assert manager.get(pid, did)["stale"]
    with pytest.raises(ConflictError):
        manager.export_with_ids(pid, did)
    manager.save(pid, did, spec, 2)
    after = manager.export_with_ids(pid, did)
    assert set(after["__stobr_measurement_id"]) == set(before["__stobr_measurement_id"])
    assert after.loc[after["patient_key"] == "001", "__stobr_patient_id"].nunique() == 1


def test_invalid_patient_or_measurement_keys_do_not_save(tmp_path):
    s, p, d, frame = fixture_data(tmp_path)
    manager = IdentityManager(s)
    spec = {"patient": ["patient_key"], "visit": ["visit"], "measurement": ["test"]}
    bad = frame.copy()
    bad.loc[0, "patient_key"] = " "
    s.commit_dataset(p, d, bad, "Неполный ключ", 1)
    audit = audit_identifiers(bad, spec)
    assert not audit["valid"] and audit["missing_patient"] == 1
    with pytest.raises(ValueError):
        manager.save(p, d, spec, 2)
    assert manager.get(p, d) is None
    bad.loc[0, "patient_key"] = "001"
    bad.loc[1, "test"] = 1  # identical measurement within same visit
    s.commit_dataset(p, d, bad, "Дублирующий ID измерения", 2)
    assert audit_identifiers(bad, spec)["duplicate_measurements"] == 1
    with pytest.raises(ValueError):
        manager.save(p, d, spec, 3)


def test_missing_secret_causes_failure_not_regeneration(tmp_path):
    s, p, d, _ = fixture_data(tmp_path)
    manager = IdentityManager(s)
    manager.save(p, d, {"patient": ["patient_key"], "visit": [], "measurement": []}, 1)
    key = s._project_dir(p) / ".identity_key"
    key.unlink()
    with pytest.raises(RuntimeError, match="Секрет идентификаторов отсутствует"):
        manager.export_with_ids(p, d)


def test_validation_scopes_conflicts_and_invalid_config(tmp_path):
    s, p, d, df = fixture_data(tmp_path)
    p2 = s.create_project("Другой проект")
    im = IdentityManager(s)
    with pytest.raises(KeyError):
        im.get(p2["id"], d)
    with pytest.raises(ValueError):
        validate_spec(df, {"patient": [], "visit": ["visit"]})
    with pytest.raises(ValueError):
        validate_spec(df, {"patient": ["patient_key"], "visit": [], "measurement": ["test"]})
    with pytest.raises(ValueError):
        validate_spec(df, {"patient": ["patient_key"], "visit": ["patient_key"]})
    with pytest.raises(ValueError):
        validate_spec(df, {"patient": ["unknown"]})
    with pytest.raises(ConflictError):
        im.save(p, d, {"patient": ["patient_key"]}, expected_version=2)
    assert im.get(p, d) is None


def test_existing_secret_cannot_be_silently_rotated(tmp_path):
    s, p, d, _ = fixture_data(tmp_path)
    manager = IdentityManager(s)
    spec = {"patient": ["patient_key"], "visit": [], "measurement": []}
    manager.save(p, d, spec, 1)
    secret_file = s._project_dir(p) / ".identity_key"
    secret_file.unlink()
    with pytest.raises(RuntimeError, match="Утрачен секрет"):
        manager.save(p, d, spec, 1)
    assert not secret_file.exists()


def test_key_types_and_leading_zeros_are_preserved(tmp_path):
    s = ProjectStorage(tmp_path)
    p = s.create_project("Типы ключей")
    df = pd.DataFrame({"id": ["001", "1", " 003 "], "v": ["x", "x", "x"]})
    d = s.add_dataset(p["id"], "id.csv", df.to_csv(index=False).encode(), df)
    im = IdentityManager(s)
    im.save(p["id"], d["id"], {"patient": ["id"], "visit": [], "measurement": []}, 1)
    enriched = im.export_with_ids(p["id"], d["id"])
    assert enriched["__stobr_patient_id"].nunique() == 3
    assert enriched["id"].tolist() == ["001", "1", " 003 "]
