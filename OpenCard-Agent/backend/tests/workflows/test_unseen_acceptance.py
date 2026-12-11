"""Exercise the batch runner with CLI fixtures and no model or SDK calls."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]


@pytest.mark.skipif(
    not shutil.which("bash") or not shutil.which("jq"),
    reason="Acceptance runner requires bash and jq",
)
def test_batch_continues_after_waiting_input_and_skips_processed_requests(tmp_path):
    workflow = tmp_path / "workflows/card-generation"
    workflow.mkdir(parents=True)
    script = workflow / "run-unseen-acceptance.sh"
    shutil.copyfile(ROOT / "workflows/card-generation" / script.name, script)
    case_ids = ("done", "clarify", "failed", "recipe")
    (workflow / "unseen-acceptance.json").write_text(
        json.dumps(
            {
                "cases": [
                    {"id": case, "description": case, "expectation": case, "required": []}
                    for case in case_ids
                ]
            }
        )
    )
    backend = tmp_path / "backend"
    cli = backend / ".venv/bin/python"
    cli.parent.mkdir(parents=True)
    cli.write_text(
        """#!/usr/bin/env python3
import json
import sys
from pathlib import Path

args = sys.argv[1:]
if args[1].endswith(".doctor"):
    sys.exit(0)

database = Path("fixture.json")
states = json.loads(database.read_text())
operation, request = args[args.index("--sdk-root") + 2:][:2]
if operation == "submit":
    request = args[args.index("--idempotency-key") + 1].removeprefix("unseen-first-")
elif operation == "advance":
    assert states[request] == "RECEIVED"
    states[request] = {"clarify": "WAITING_INPUT", "failed": "FAILED"}.get(
        request, "COMPLETED"
    )
    database.write_text(json.dumps(states))
    with Path("advanced.log").open("a") as log:
        print(request, file=log)

state = states[request]
print(json.dumps({"requestId": request, "state": state, "previewReports": []}))
sys.exit({"WAITING_INPUT": 3, "FAILED": 1}.get(state, 0))
"""
    )
    cli.chmod(0o755)
    (backend / "fixture.json").write_text(
        json.dumps({case: "COMPLETED" if case == "done" else "RECEIVED" for case in case_ids})
    )

    def run(mode):
        result = subprocess.run(
            ["bash", str(script), mode], check=True, capture_output=True, text=True, timeout=15
        )
        return [(row["case"], row["state"]) for row in map(json.loads, result.stdout.splitlines())]

    expected = [
        ("done", "COMPLETED"),
        ("clarify", "WAITING_INPUT"),
        ("failed", "FAILED"),
        ("recipe", "COMPLETED"),
    ]
    assert run("advance") == run("status") == run("advance") == expected
    assert (backend / "advanced.log").read_text().splitlines() == ["clarify", "failed", "recipe"]
