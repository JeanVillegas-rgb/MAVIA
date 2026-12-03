"""One call that both records a trace event and prints it; and where a run's detailed lines go."""

import logging
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path

from django.conf import settings
from django.db.models import Max

from .models import GenerationEvent

logger = logging.getLogger(__name__)

_details = ContextVar("question_details", default=None)


@contextmanager
def details_file(name):
    """While a run lasts, send its detailed lines to traces/<name>.txt instead of the terminal."""
    folder = Path(settings.PIPELINE_TRACE_DIR)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{name}.txt"
    with open(path, "w", encoding="utf-8") as file:
        token = _details.set({"path": path, "file": file})
        try:
            yield path
        finally:
            _details.reset(token)


def say(text):
    """A terminal line, also kept in the run's details file when one is open."""
    print(text)
    current = _details.get()
    if current is not None:
        current["file"].write(f"{text}\n")
        current["file"].flush()


def detail(text):
    """A detailed line: into the run's details file, or printed when no file is open."""
    current = _details.get()
    if current is None:
        print(text)
        return
    current["file"].write(f"{text}\n")
    current["file"].flush()


def details_note():
    """"  (details: <path>)" while a details file is open, else ""."""
    current = _details.get()
    return f"  (details: {current['path']})" if current else ""


def run_tracer(run, *, label=None):
    """Return record(event_type, message, **data) bound to one run."""
    prefix = label or run.get_kind_display()
    highest = run.events.aggregate(highest=Max("seq"))["highest"] or 0
    seq = {"n": highest}

    def record(event_type, message="", **data):
        seq["n"] += 1
        GenerationEvent.objects.create(
            run=run,
            seq=seq["n"],
            event_type=event_type,
            message=message,
            data=data or None,
        )
        line = f"[{prefix}] run {run.id}  {message or event_type}{_progress_suffix(data)}"
        if event_type == "error" or event_type.endswith("_failed"):
            logger.warning("%s", line)
        else:
            print(line)
        return seq["n"]

    return record


def _progress_suffix(data):
    """" (3/12)" when the caller gave a position."""
    index, total = data.get("index"), data.get("total")
    if index is None or total is None:
        return ""
    return f"  ({index} of {total})"
