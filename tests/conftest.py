"""Shared fixtures. Every test uses synthetic documents only (see docuflow.samples)."""

from pathlib import Path

import pytest

from docuflow.config import Settings
from docuflow.pipeline import Pipeline
from docuflow.samples import write_samples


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


@pytest.fixture
def copy_of(tmp_path: Path, samples: dict[str, Path]):  # type: ignore[no-untyped-def]
    """A fresh copy of a sample, so a test may move or change it."""

    def make(name: str) -> Path:
        target = tmp_path / "in" / name
        target.parent.mkdir(exist_ok=True)
        target.write_bytes(samples[name].read_bytes())
        return target

    return make


def process(pipeline: Pipeline, path: Path) -> int:
    doc_id = pipeline.ingest(path).document_id
    pipeline.process(doc_id)
    return doc_id
