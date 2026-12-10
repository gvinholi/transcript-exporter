
from threading import Lock


lock = Lock()

progress = {
    "status": "idle",
    "message": "Aguardando extração",
    "total_blocks": 0,
    "collected_blocks": 0,
    "percentage": None,
    "result": None
}


def reset_progress():
    with lock:
        progress.update({
            "status": "running",
            "message": "Iniciando navegador...",
            "total_blocks": 0,
            "collected_blocks": 0,
            "percentage": None,
            "result": None
        })


def update_progress(**kwargs):
    with lock:
        progress.update(kwargs)

        total = progress["total_blocks"]
        collected = progress["collected_blocks"]
        status = progress["status"]

        if status == "completed":
            progress["percentage"] = 100.0

        elif total > 0:
            percentage = (collected / total) * 100

            limit = 99 if status == "running" else 100

            progress["percentage"] = round(
                min(percentage, limit),
                2
            )

        else:
            progress["percentage"] = None


def get_progress():
    with lock:
        return progress.copy()
