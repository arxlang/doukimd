"""
title: Reusable integration projects.
"""

from __future__ import annotations

import shutil

from importlib.metadata import EntryPoint
from pathlib import Path

import pytest

from doukimd.runtime import typechecked


@pytest.fixture
@typechecked
def project(tmp_path: Path) -> Path:
    """
    title: Create a minimal documentation project.
    parameters:
      tmp_path:
        description: Temporary directory provided by pytest.
    returns:
      description: Temporary project directory with minimal documentation.
    """
    (tmp_path / 'doukimd.yaml').write_text(
        'site:\n  title: Test docs\nproject:\n  name: test\n',
        encoding='utf-8',
    )
    (tmp_path / 'docs').mkdir()
    (tmp_path / 'docs/index.md').write_text('# Home\n', encoding='utf-8')
    return tmp_path


@pytest.fixture
@typechecked
def example(tmp_path: Path) -> Path:
    """
    title: Copy the runnable example without build output.
    parameters:
      tmp_path:
        description: Temporary directory provided by pytest.
    returns:
      description: Temporary copy of the runnable example project.
    """
    source = Path(__file__).parents[1] / 'examples/basic'
    shutil.copytree(
        source,
        tmp_path,
        dirs_exist_ok=True,
        ignore=shutil.ignore_patterns('build', '__pycache__'),
    )
    return tmp_path


@pytest.fixture
@typechecked
def analytics(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """
    title: Load the offline example through its Python entry point.
    parameters:
      tmp_path: Isolated site root.
      monkeypatch: Restore discovery and the module search path.
    returns: Path to the runnable dashboard project.
    """
    source = Path(__file__).parents[1] / 'examples/analytics'
    shutil.copytree(
        source,
        tmp_path,
        dirs_exist_ok=True,
        ignore=shutil.ignore_patterns('build', 'dist', '.venv', '__pycache__'),
    )
    monkeypatch.syspath_prepend(str(tmp_path))
    entry = EntryPoint(
        'analytics', 'doukimd_analytics_demo', 'doukimd.plugins'
    )
    monkeypatch.setattr(
        'doukimd.plugins.entry_points', lambda **kwargs: [entry]
    )
    return tmp_path
