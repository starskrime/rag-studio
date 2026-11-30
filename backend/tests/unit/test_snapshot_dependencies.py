"""Dependency versions recorded in a snapshot."""

from importlib import metadata

from app.snapshots import DEPENDENCIES, dependency_versions


def test_dependencies_missing_package_is_null(monkeypatch):
    """A package absent from the image is recorded as null, never an exception."""

    def fake(name):
        raise metadata.PackageNotFoundError(name)

    monkeypatch.setattr(metadata, "version", fake)
    assert dependency_versions() == dict.fromkeys(DEPENDENCIES)


def test_dependencies_name_the_ticket_fourteen():
    """The snapshot lists exactly the fourteen packages the ticket names."""
    assert len(DEPENDENCIES) == 14
    assert dependency_versions()["pydantic"]
