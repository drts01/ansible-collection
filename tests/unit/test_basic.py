"""Test the filter directly from a source checkout without collection installation."""

import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location(
    "sample_filter",
    Path(__file__).resolve().parents[2] / "plugins/filter/sample_filter.py",
)
sample_filter = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sample_filter)


def test_sample_filter_output() -> None:
    """Preserve greetings for ordinary, empty, and Unicode input."""
    assert sample_filter.sample_filter("world") == "Hello, world"
    assert sample_filter.sample_filter("") == "Hello, "
    assert sample_filter.sample_filter("世界") == "Hello, 世界"


def test_sample_filter_mapping() -> None:
    """Expose the tested callable under its Ansible filter name."""
    filters = sample_filter.FilterModule().filters()
    assert filters == {"sample_filter": sample_filter.sample_filter}
    assert filters["sample_filter"]("ansible-creator") == "Hello, ansible-creator"
