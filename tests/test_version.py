"""Tests for the project version string (__version__)."""

import re

import clicker

# Strict SemVer 2.0.0 core version: MAJOR.MINOR.PATCH, nothing else.
SEMVER_PATTERN = re.compile(r"^\d+\.\d+\.\d+$")


def test_version_is_valid_semver():
    """__version__ must be a plain MAJOR.MINOR.PATCH triple.

    This catches typos and format drift on every push; the build workflow
    additionally checks that a tagged release matches this value.
    """
    assert SEMVER_PATTERN.match(clicker.__version__), (
        f"__version__ {clicker.__version__!r} must be MAJOR.MINOR.PATCH"
    )