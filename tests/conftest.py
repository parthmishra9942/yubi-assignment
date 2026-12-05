import pytest

from yubi_p2.pipeline import build


@pytest.fixture(scope="session")
def world():
    """One fitted 4,000-bond market (seed 11), shared by every test that only reads it."""
    return build(4000, seed=11)
