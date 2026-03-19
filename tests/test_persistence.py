from pathlib import Path

from models import AppInputs
from utils import (
    load_last_scenario,
    load_scenario_from_json,
    persist_last_scenario,
    save_scenario_to_json,
)


def test_save_and_load_scenario_json(tmp_path: Path) -> None:
    inputs = AppInputs()
    inputs.spouse_a.gross_annual_salary = 123456.0
    target = tmp_path / "scenario.json"
    saved_path = save_scenario_to_json(inputs, str(target))
    loaded = load_scenario_from_json(str(saved_path))
    assert loaded.spouse_a.gross_annual_salary == 123456.0


def test_persist_and_load_last_scenario(tmp_path: Path) -> None:
    inputs = AppInputs()
    inputs.household.number_of_children = 3
    path = tmp_path / ".last_scenario.json"
    persist_last_scenario(inputs, path=path)
    loaded = load_last_scenario(path=path)
    assert loaded is not None
    assert loaded.household.number_of_children == 3
