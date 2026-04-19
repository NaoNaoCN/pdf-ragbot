import threading
import uuid

from copy import deepcopy
from datetime import datetime, timezone


RUNNING_JOB_STATUSES = {"queued", "saving", "parsing", "splitting", "embedding", "indexing"}
TERMINAL_JOB_STATUSES = {"completed", "failed"}


def _utc_now_iso() -> str:
  return datetime.now(timezone.utc).isoformat()


class ActiveUploadJobError(Exception):
  def __init__(self, job_id: str):
    super().__init__("An upload job is already running for this client.")
    self.job_id = job_id


class UploadJobManager:
  def __init__(self):
    self._jobs: dict[str, dict] = {}
    self._active_job_by_client: dict[str, str] = {}
    self._lock = threading.Lock()

  def create_job(self, client_id: str, model_provider: str, files: list[str]) -> dict:
    with self._lock:
      active_job_id = self._active_job_by_client.get(client_id)
      if active_job_id:
        active_job = self._jobs.get(active_job_id)
        if active_job and active_job.get("status") in RUNNING_JOB_STATUSES:
          raise ActiveUploadJobError(active_job_id)

      job_id = str(uuid.uuid4())
      now = _utc_now_iso()
      job = {
        "job_id": job_id,
        "client_id": client_id,
        "provider": model_provider,
        "files": list(files),
        "status": "queued",
        "step": "queued",
        "progress": 0,
        "message": "Upload accepted. Processing will start shortly.",
        "error": None,
        "created_at": now,
        "updated_at": now,
        "completed_at": None
      }
      self._jobs[job_id] = job
      self._active_job_by_client[client_id] = job_id
      return self._public_job(job)

  def get_job(self, job_id: str) -> dict | None:
    with self._lock:
      job = self._jobs.get(job_id)
      if not job:
        return None
      return self._public_job(job)

  def update_job(
    self,
    job_id: str,
    *,
    status: str | None = None,
    step: str | None = None,
    progress: int | None = None,
    message: str | None = None,
    error: str | None = None
  ) -> dict | None:
    with self._lock:
      job = self._jobs.get(job_id)
      if not job:
        return None

      if status is not None:
        job["status"] = status
      if step is not None:
        job["step"] = step
      if progress is not None:
        job["progress"] = max(0, min(100, int(progress)))
      if message is not None:
        job["message"] = message
      if error is not None:
        job["error"] = error

      now = _utc_now_iso()
      job["updated_at"] = now

      if job.get("status") in TERMINAL_JOB_STATUSES:
        job["completed_at"] = now
        client_id = job.get("client_id")
        if client_id and self._active_job_by_client.get(client_id) == job_id:
          self._active_job_by_client.pop(client_id, None)

      return self._public_job(job)

  def _public_job(self, job: dict) -> dict:
    data = deepcopy(job)
    data.pop("client_id", None)
    return data


upload_job_manager = UploadJobManager()

