"""Read the public Kura version shared by Xcode, Gradle and artifact checks."""

import re
from pathlib import Path


CONFIG = Path(__file__).resolve().parents[1] / "release.xcconfig"
COMPONENT = r"(?:0|[1-9][0-9]*)"


def read_version(path: Path = CONFIG) -> str:
    assignment = path.read_text(encoding="utf-8").strip()
    match = re.fullmatch(
        rf"MARKETING_VERSION[ \t]*=[ \t]*({COMPONENT}\.{COMPONENT}\.{COMPONENT})",
        assignment,
    )
    if match is None:
        raise ValueError(f"{path}: expected one MARKETING_VERSION = major.minor.patch assignment")
    return match.group(1)


if __name__ == "__main__":
    print(read_version())
