import os
from pathlib import Path

from fastapi import FastAPI

from contract import InspectionRequest
from contract import Verdict
from qa import inspect
from qa import judge
from qa.rendering import render


def create_app() -> FastAPI:
    gateway_key = Path(os.environ["GATEWAY_KEY_FILE"]).read_text().strip()
    ai = judge.client(os.environ["GATEWAY_URL"], gateway_key)
    app = FastAPI(title="QA")

    @app.post("/inspections")
    def inspections(request: InspectionRequest) -> Verdict:
        return inspect(
            request.character,
            request.delivery,
            lambda drawing: judge.read(ai, render(drawing)),
        )

    return app
