"""Shared local Compose commands and per-project configuration."""

import os
import re
import secrets
import subprocess
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENV_FILE_SETTINGS = {
    "COMPOSE_PROJECT_NAME", "APP_PORT", "LAB_MODE", "MINISHOP_REPORT_DIR", "MINISHOP_TEST_UID",
    "MINISHOP_TEST_GID", "PROVISION_PASSWORD_FILE", "OWNER_PASSWORD_FILE", "RUNTIME_PASSWORD_FILE",
    "TEST_PASSWORD_FILE",
}


def check_project(project: str) -> str:
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]*", project):
        raise ValueError("Compose project names must use lowercase letters, numbers, hyphens or underscores")
    return project


def write_secret(path: Path) -> None:
    # Compose bind-mounts the individual file for the non-root container user.
    # The Unix containing directory is private and restricts host access.
    mode = 0o444 if os.name == "posix" else 0o600
    descriptor = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, mode)
    with os.fdopen(descriptor, "w", encoding="ascii") as output:
        output.write(f"{secrets.token_urlsafe(36)}\n")


def initialize(
    env_file: Path,
    secret_dir: Path,
    project: str,
    port: int,
    *,
    lab: bool = True,
    testing: bool = False,
    report_dir: Path | None = None,
) -> None:
    check_project(project)
    if not 1 <= port <= 65535:
        raise ValueError("Port must be in the range 1–65535")
    if env_file.exists() or secret_dir.exists():
        raise ValueError("Environment file or project secret directory already exists")
    secret_dir.mkdir(mode=0o700, parents=True)
    password_roles = ("provision", "owner", "runtime", "test") if testing else ("provision", "owner", "runtime")
    values = {"COMPOSE_PROJECT_NAME": project, "APP_PORT": str(port), "LAB_MODE": str(int(lab))}
    for role in password_roles:
        secret_file = secret_dir / role
        write_secret(secret_file)
        values[f"{role.upper()}_PASSWORD_FILE"] = os.path.relpath(secret_file, ROOT)
    if testing and report_dir is not None:
        report_dir.mkdir(parents=True, exist_ok=True)
        values["MINISHOP_REPORT_DIR"] = os.path.relpath(report_dir, ROOT)
        if hasattr(os, "getuid"):
            values["MINISHOP_TEST_UID"] = str(os.getuid())
            values["MINISHOP_TEST_GID"] = str(os.getgid())
    with env_file.open("x", encoding="utf-8", newline="\n") as output:
        for key, value in values.items():
            path = value.replace("\\", "/")
            if "'" in path or "\n" in path:
                raise ValueError("Compose configuration paths cannot contain a quote or newline")
            output.write(f"{key}='{path}'\n")


@dataclass(frozen=True)
class ComposeProject:
    env_file: Path
    name: str
    testing: bool = False

    def command(self, *arguments: str) -> list[str]:
        base = ["docker", "compose", "-p", self.name, "--env-file", str(self.env_file), "-f", "compose.yaml"]
        if self.testing:
            base += ["-f", "compose.test.yaml"]
        return base + list(arguments)

    def run(self, *arguments: str, check: bool = True, **options) -> subprocess.CompletedProcess:
        environment = {key: value for key, value in os.environ.items() if key not in ENV_FILE_SETTINGS}
        return subprocess.run(self.command(*arguments), cwd=ROOT, check=check, env=environment, **options)

    def up(self) -> None:
        self.run("up", "-d", "--build", "--wait", "--wait-timeout", "120", "api")

    def maintenance(self, action: str, actor: str) -> None:
        self.run(
            "run", "--rm", "--no-deps", "bootstrap", "python", "-m", "app.bootstrap", action,
            "--project", self.name, "--actor", actor,
        )

    def reset(self, actor: str) -> None:
        self.maintenance("check-reset", actor)
        self.run("stop", "api")
        self.maintenance("reset", actor)
        self.run("up", "-d", "--wait", "--wait-timeout", "120", "api")
