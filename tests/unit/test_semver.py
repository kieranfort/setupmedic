import pytest

from devsetup_doctor.project.semver import satisfies


@pytest.mark.parametrize(
    ("version", "spec", "expected"),
    [
        ("1.2.3", "^1.2.0", True),
        ("2.0.0", "^1.2.0", False),
        ("0.2.9", "^0.2.3", True),
        ("0.3.0", "^0.2.3", False),
        ("0.0.4", "^0.0.3", False),
        ("0.5.0", "^0", True),
        ("0.0.9", "^0.0", True),
        ("1.2.9", "~1.2.3", True),
        ("1.3.0", "~1.2.3", False),
        ("1.9.0", "~1", True),
        ("20.11.1", ">=18", True),
        ("20.11.1", ">=18 <20", False),
        ("20.11.1", "18 || 20 || >=22", True),
        ("21.0.0", "18 || 20 || >=22", False),
        ("20.11.1", "20", True),
        ("20.11.1", "20.x", True),
        ("20.11.1", "v20.11.1", True),
        ("20.11.1", "*", True),
        ("20.11.1", "", True),
        ("1.5.0", "1.2 - 1.5", True),
        ("1.6.0", "1.2 - 1.5", False),
        ("2.0.0", ">1", True),
        ("1.9.9", ">1", False),
        ("1.9.9", "<=1", True),
        ("1.0.0", "<1", False),
        ("20.0.0", ">= 18.0.0", True),
        ("2.0.0-beta.1", "^1.0.0", False),
        ("2.0.0-beta.1", ">=1.0.0", False),
        ("2.0.0-beta.2", "^2.0.0-beta.1", True),
        ("2.0.0", "^2.0.0-beta.1", True),
        ("20.19.0", "^20.19.0 || >=22.12.0", True),
        ("22.11.0", "^20.19.0 || >=22.12.0", False),
        ("1.0.0", "latest", None),
        ("1.0.0", "workspace:*", None),
        ("1.0.0", "github:user/repo", None),
        ("not-a-version", "^1.0.0", None),
    ],
)
def test_matches_npm(version: str, spec: str, expected: bool | None) -> None:
    assert satisfies(version, spec) is expected
