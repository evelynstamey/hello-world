from fastapi import FastAPI

from contract import InspectionRequest
from contract import Verdict
from qa import inspect

app = FastAPI(title="QA")


@app.post("/inspections")
def inspections(request: InspectionRequest) -> Verdict:
    return inspect(request.character, request.delivery)
