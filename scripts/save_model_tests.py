"""Runs a model test and saves the result as the one that comes with the code.

Run it from the backend folder:  python ../scripts/save_model_tests.py forecast
                            or:  python ../scripts/save_model_tests.py agent
The agent test uses the daily requests of the Groq keys. If they run out, start it again later: it goes on.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.api.v1.agent.services.groq_client import get_client  # noqa: E402
from app.core.clock import real_now  # noqa: E402
from app.api.v1.estimates.services.chronos_forecast import chronos  # noqa: E402
from app.api.v1.proof.services.agent_test import run_cases  # noqa: E402
from app.api.v1.proof.services.agent_score import summary  # noqa: E402
from app.api.v1.proof.services.forecast_test import compare, simple  # noqa: E402
from app.api.v1.proof.services.proof_run import SAVED, shipped  # noqa: E402


def write(kind: str, result: dict, note: str = "") -> None:
    SAVED.mkdir(exist_ok=True)
    (SAVED / f"{kind}.json").write_text(json.dumps(
        {"at": real_now().isoformat(), "run_by": "the CLEM team, before release", "note": note, "result": result},
        indent=1, ensure_ascii=False), encoding="utf-8")


def forecast() -> None:
    chronos.load()
    if not chronos.ready:
        raise SystemExit(chronos.problem)
    write("forecast", compare(simple() | {chronos.name: chronos.forecast}))


def agent() -> None:
    client = get_client()
    if client is None:
        raise SystemExit("No Groq key was found.")
    before = shipped("agent")
    done = before["result"]["cases"] if before else []
    done = [] if len(done) == summary(done)["total"] else done

    def save(rows: list[dict]) -> None:
        write("agent", {"cases": rows, "summary": summary(rows)})
        print(f"{len(rows)}: {rows[-1]['key']}, right: {rows[-1]['right']}", flush=True)

    print("Finished" if run_cases(client, done, save) else "Stopped: no requests left. Run it again later.")


{"forecast": forecast, "agent": agent}[sys.argv[1] if len(sys.argv) > 1 else "forecast"]()
