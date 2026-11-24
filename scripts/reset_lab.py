"""Stop one confirmed Compose lab, restore its fixture, and bring the API back up."""

import argparse
import subprocess
from pathlib import Path

from local_compose import ROOT, ComposeProject, check_project


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", required=True)
    parser.add_argument("--confirm-project", required=True)
    parser.add_argument("--actor", required=True)
    parser.add_argument("--env-file", type=Path, default=ROOT / ".env")
    args = parser.parse_args()
    try:
        name = check_project(args.project)
        if args.confirm_project != name or not args.actor.strip():
            raise ValueError("Reset requires an exact project confirmation and a nonempty operator identity")
        ComposeProject(args.env_file.resolve(), name).reset(args.actor)
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        parser.exit(1, f"Lab reset failed: {exc}\n")


if __name__ == "__main__":
    main()
