from pathlib import Path

import pytest

from docsorter.config import Settings
from docsorter.pipeline import Pipeline
from docsorter.samples import write_samples


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(data_dir=tmp_path / "data", providers="rules", _env_file=None)


@pytest.fixture
def pipeline(settings: Settings) -> Pipeline:
    return Pipeline(settings)


@pytest.fixture(scope="session")
def samples(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Path]:
    directory = tmp_path_factory.mktemp("samples")
    return {p.name: p for p in write_samples(directory)}
