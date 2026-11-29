import json
from datetime import datetime, timezone
from uuid import uuid4
from uuid import UUID

from app.experiment_schemas import ExperimentRequest
from app.services import get_preparation
from data_pipeline.preprocessing import BACKEND


def create_experiment(request: ExperimentRequest):
    preparation = get_preparation(request.preparation_id)

    if preparation["status"] != "completed":
        raise ValueError("Preparation must be completed")

    experiment_id = str(uuid4())
    folder = BACKEND / "generated" / "experiments" / experiment_id
    folder.mkdir(parents=True, exist_ok=False)

    record = {
        **request.model_dump(mode="json"),
        "id": experiment_id,
        "status": "configured",
        "execution_supported": False,
        "scientific_metadata_status": "provisional",
        "created_utc": datetime.now(timezone.utc).isoformat(),
    }

    (folder / "configuration.json").write_text(
        json.dumps(record, indent=2),
        encoding="utf-8",
    )
    return record


def get_experiment(experiment_id: UUID):
    path = (
        BACKEND / "generated" / "experiments"
        / str(experiment_id) / "configuration.json"
    )
    if not path.is_file():
        raise FileNotFoundError("Experiment not found")

    return json.loads(path.read_text(encoding="utf-8"))