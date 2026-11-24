"""Run unit, PostgreSQL, HTTP, browser and fresh Compose lifecycle checks."""

import argparse
import io
import json
import os
import secrets
import socket
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener
from xml.etree import ElementTree

from local_compose import ROOT, ComposeProject, initialize

REVISION_FILE = "git-sha.txt"
TIMEOUT = "120"
API_CLIENT = build_opener(ProxyHandler({}))


def api(port: int, path: str, *, body: dict | None = None, method: str | None = None, expected: int = 200) -> dict:
    request = Request(
        f"http://127.0.0.1:{port}{path}",
        data=None if body is None else json.dumps(body).encode(),
        headers={"Content-Type": "application/json"},
        method=method,
    )
    try:
        response = API_CLIENT.open(request, timeout=10)
    except HTTPError as error:
        response = error
    with response:
        if response.status != expected:
            raise AssertionError(f"{path} returned {response.status}; expected {expected}")
        return json.load(response)


def free_ports() -> tuple[int, int]:
    with socket.socket() as first, socket.socket() as second:
        first.bind(("127.0.0.1", 0))
        second.bind(("127.0.0.1", 0))
        return first.getsockname()[1], second.getsockname()[1]


def project_for(
    directory: Path, name: str, port: int, report_dir: Path, *, testing: bool = False
) -> ComposeProject:
    env_file = directory / f".env.{name}"
    initialize(env_file, directory / name, name, port, testing=testing, report_dir=report_dir)
    return ComposeProject(env_file, name, testing)


def run_pytest(project: ComposeProject, service: str, phase: str, report_dir: Path) -> None:
    command = ("python", "-m", "pytest") if phase == "acceptance" else (
        "coverage", "run", f"--data-file=/reports/.coverage.{phase}", "-m", "pytest"
    )
    project.run(
        "run", "--rm", "--no-deps", service, *command, f"tests/{phase}", f"--junitxml=/reports/{phase}.xml",
    )
    summary = ElementTree.parse(report_dir / f"{phase}.xml").getroot()
    if any(int(suite.get("skipped", "0")) for suite in summary.iter("testsuite")):
        raise RuntimeError(f"The {phase} suite skipped required tests")


def save_schema(project: ComposeProject, report_dir: Path) -> None:
    export = (
        "from pathlib import Path; from urllib.request import urlopen; "
        "Path('/reports/openapi.json').write_bytes(urlopen('http://api:8000/openapi.json', timeout=5).read())"
    )
    project.run("run", "--rm", "--no-deps", "test", "python", "-c", export)
    version = json.loads((report_dir / "openapi.json").read_bytes())["info"]["version"]
    (report_dir / "app-version.txt").write_text(f"{version}\n", encoding="utf-8")
    print(f"Mini Shop API {version}", flush=True)


def save_fallback_schema(project: ComposeProject, report_dir: Path) -> None:
    if (report_dir / "openapi.json").exists():
        return
    export = (
        "import json; from pathlib import Path; from app.main import app; "
        "Path('/reports/openapi-build.json').write_text(json.dumps(app.openapi()), encoding='utf-8')"
    )
    project.run("run", "--rm", "--no-deps", "test", "python", "-c", export, check=False)


def coverage_report(project: ComposeProject, report_dir: Path) -> None:
    project.run("stop", "api")
    runner = ("run", "--rm", "--no-deps", "test", "coverage")
    database = "--data-file=/reports/.coverage"
    project.run(*runner, "combine", database, "/reports")
    project.run(*runner, "xml", database, "--fail-under=0", "-o", "/reports/coverage.xml")
    coverage_text = report_dir / "coverage.txt"
    with coverage_text.open("w", encoding="utf-8") as report:
        result = project.run(*runner, "report", database, check=False, stdout=report)
    print(coverage_text.read_text(encoding="utf-8"), end="", flush=True)
    result.check_returncode()


def run_suites(project: ComposeProject, report_dir: Path) -> None:
    project.run("build", "test")
    run_pytest(project, "test", "unit", report_dir)
    project.up()
    save_schema(project, report_dir)
    run_pytest(project, "test", "integration", report_dir)
    project.run("build", "acceptance")
    run_pytest(project, "acceptance", "acceptance", report_dir)
    coverage_report(project, report_dir)


def lifecycle(first: ComposeProject, second: ComposeProject, ports: tuple[int, int]) -> None:
    first.up()
    second.up()
    checks = unittest.TestCase()
    port_a, port_b = ports
    for port in ports:
        checks.assertEqual(api(port, "/health/ready"), {"status": "ready"})
        checks.assertEqual(api(port, "/api/v1/products")["total"], 4)
        api(port, "/health/test-environment", expected=404)

    email = f"lifecycle.{secrets.token_hex(6)}@example.com"
    customer = api(port_a, "/api/v1/customers", body={"name": "Lifecycle Smoke", "email": email}, expected=201)
    customer_path = f"/api/v1/customers/{customer['customerId']}"
    api(port_b, customer_path, expected=404)
    duplicate = api(
        port_a, "/api/v1/customers", body={"name": "Lifecycle Smoke", "email": email}, expected=409
    )
    checks.assertEqual(duplicate["error"]["code"], "EMAIL_ALREADY_EXISTS")
    logs = first.run("logs", "--no-color", "db", "api", capture_output=True, text=True)
    checks.assertTrue(email not in logs.stdout and email not in logs.stderr, "Logs exposed an email")

    manifest = json.loads((ROOT / "app" / "fixtures" / "lab-v1.json").read_bytes())
    cart = next(cart for cart in manifest["carts"] if cart["key"] == "SINGLE_PUT_CART")
    cart_path = f"/api/v1/carts/{cart['id']}"
    baseline = api(port_a, cart_path)
    item = baseline["items"][0]
    amended = api(
        port_a, f"{cart_path}/items/{item['productId']}", body={"quantity": item["quantity"] + 1}, method="PUT"
    )
    checks.assertEqual(amended["totalAmount"], baseline["totalAmount"] + item["unitPrice"])
    checks.assertEqual(api(port_b, cart_path), baseline)

    first.run("restart", "db", "api")
    first.run("up", "-d", "--wait", "--wait-timeout", TIMEOUT, "api")
    first.run("run", "--rm", "--no-deps", "bootstrap")
    checks.assertEqual(api(port_a, customer_path), customer)
    checks.assertEqual(api(port_a, cart_path), amended)

    isolated_customer = api(
        port_b, "/api/v1/customers", body={"name": "Isolated Smoke", "email": email}, expected=201
    )
    isolated_path = f"/api/v1/customers/{isolated_customer['customerId']}"
    first.reset("docker-test-runner")
    api(port_a, customer_path, expected=404)
    checks.assertEqual(api(port_a, "/api/v1/products")["total"], 4)
    checks.assertEqual(api(port_a, cart_path), baseline)
    checks.assertEqual(api(port_b, isolated_path), isolated_customer)


def run_lifecycle(first: ComposeProject, second: ComposeProject, ports: tuple[int, int], report_dir: Path) -> None:
    case = unittest.FunctionTestCase(lambda: lifecycle(first, second, ports), description="Compose lifecycle")
    report = io.StringIO()
    result = unittest.TextTestRunner(stream=report, verbosity=2).run(unittest.TestSuite([case]))
    (report_dir / "lifecycle.txt").write_text(report.getvalue(), encoding="utf-8")
    print(report.getvalue(), end="", flush=True)
    if not result.wasSuccessful():
        raise RuntimeError("Compose lifecycle checks failed")


def report_revision(report_dir: Path) -> None:
    try:
        result = subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, check=True, text=True, capture_output=True
        )
        revision = result.stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        revision = "unknown"
    os.environ["MINISHOP_REVISION"] = revision
    (report_dir / REVISION_FILE).write_text(f"{revision}\n", encoding="utf-8")


def clean_projects(projects: tuple[ComposeProject, ...], report_dir: Path) -> None:
    failures = []
    for project in projects:
        with (report_dir / f"{project.name}.log").open("w", encoding="utf-8") as log:
            project.run("logs", "--no-color", check=False, stdout=log, stderr=subprocess.STDOUT)
        cleanup = project.run("down", "--volumes", check=False)
        if cleanup.returncode != 0:
            failures.append(project.name)
    if failures:
        raise RuntimeError(f"Failed to clean test projects: {', '.join(failures)}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report-dir", type=Path, default=ROOT / "artifacts" / "minishop-test")
    args = parser.parse_args()
    run_id = secrets.token_hex(6)
    report_dir = args.report_dir.resolve() / run_id
    report_dir.mkdir(parents=True)
    report_revision(report_dir)
    print(f"Test artifacts: {report_dir}", flush=True)

    config_dir = ROOT / ".minishop"
    config_dir.mkdir(mode=0o700, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=f"{run_id}-", dir=config_dir) as temporary:
        directory = Path(temporary)
        ports = free_ports()
        test = project_for(directory, f"minishop-test-{run_id}", 8000, report_dir, testing=True)
        first = project_for(directory, f"minishop-lab-a-{run_id}", ports[0], report_dir)
        second = project_for(directory, f"minishop-lab-b-{run_id}", ports[1], report_dir)
        exit_code = 0
        try:
            run_suites(test, report_dir)
            run_lifecycle(first, second, ports, report_dir)
        except (OSError, RuntimeError, ValueError, subprocess.CalledProcessError) as exc:
            print(f"Docker tests failed: {exc}", file=sys.stderr, flush=True)
            save_fallback_schema(test, report_dir)
            exit_code = 1
        finally:
            try:
                clean_projects((test, first, second), report_dir)
            except (OSError, RuntimeError) as exc:
                print(f"Docker cleanup failed: {exc}", file=sys.stderr, flush=True)
                exit_code = 1
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
