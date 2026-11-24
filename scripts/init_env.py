"""Generate a new Compose environment file and its per-project secrets."""

import argparse
from pathlib import Path

from local_compose import ROOT, check_project, initialize


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--env-file", type=Path)
    parser.add_argument("--no-lab", action="store_true")
    parser.add_argument("--test", action="store_true")
    args = parser.parse_args()
    env_file = args.env_file or Path(".env.test" if args.test else ".env")
    try:
        name = check_project(args.project or ("minishop-test" if args.test else "minishop"))
        if args.test and args.no_lab:
            raise ValueError("Test mode requires the lab fixture")
        initialize(
            ROOT / env_file, ROOT / ".secrets" / name, name, args.port,
            lab=not args.no_lab, testing=args.test,
            report_dir=ROOT / "artifacts" / name if args.test else None,
        )
    except (OSError, ValueError) as exc:
        parser.exit(1, f"Cannot initialize Compose environment: {exc}\n")
    print(f"Created {env_file} with private configuration for {name}.")


if __name__ == "__main__":
    main()
