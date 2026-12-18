"""Синхронный запуск, фоновые задания и выдача сформированных отчётов."""

import json
import logging
import subprocess
import sys
import time
from pathlib import Path
from threading import Condition, Lock, Thread, Timer
from uuid import uuid4

from flask import Blueprint, Response, jsonify, request, send_file

from settings import OUTPUT_DIR, ROOT
from worker import parse_request

api = Blueprint("jobs", __name__, url_prefix="/api")
TIMEOUT = 3600
jobs = {}
jobs_lock = Lock()


def execute(data, progress):
    """У процесса один канал событий. stderr остаётся в журнале сервера."""
    with subprocess.Popen(
        [sys.executable, "-u", str(ROOT / "worker.py")],
        cwd=ROOT,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
        encoding="utf-8",
    ) as process:
        timer = Timer(TIMEOUT, process.kill)
        timer.daemon = True
        timer.start()
        result = None
        try:
            process.stdin.write(json.dumps(data, ensure_ascii=False))
            process.stdin.close()
            for line in process.stdout:
                try:
                    event = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if not isinstance(event, dict):
                    continue
                if event.get("completed") or event.get("error"):
                    result = event
                elif "progress" in event:
                    progress(event)
            code = process.wait()
        finally:
            timer.cancel()
    if code < 0:
        return {"error": "Выполнение прервано. Лимит анализа — 60 минут."}
    if result and (result.get("error") or code == 0):
        return result
    return {"error": "Анализ завершился без отчёта"}


class Job:
    """Каждый SSE-клиент видит актуальное состояние, включая повторное подключение."""

    def __init__(self):
        self.condition = Condition()
        self.latest = {"progress": 0, "status": "Запуск анализа"}
        self.finished_at = None

    def publish(self, event):
        with self.condition:
            self.latest = event
            if event.get("completed") or event.get("error"):
                self.finished_at = time.monotonic()
            self.condition.notify_all()

    def run(self, data):
        try:
            self.publish(execute(data, self.publish))
        except Exception:
            logging.exception("Ошибка запуска анализа")
            self.publish({"error": "Не удалось запустить анализ"})

    def stream(self):
        previous = None
        while True:
            with self.condition:
                self.condition.wait_for(lambda previous=previous: self.latest is not previous, timeout=1)
                event, done = self.latest, self.finished_at is not None
            if event is previous:
                yield 'event: ping\ndata: {"heartbeat": true}\n\n'
            else:
                yield f"data: {json.dumps(event)}\n\n"
                previous = event
            if done:
                return


@api.post("/execute-script-with-progress")
def start():
    data = request.get_json(silent=True)
    parse_request(data)
    task_id, job = str(uuid4()), Job()
    with jobs_lock:
        cutoff = time.monotonic() - TIMEOUT
        for key, old in list(jobs.items()):
            if old.finished_at is not None and old.finished_at < cutoff:
                del jobs[key]
        jobs[task_id] = job
    Thread(target=job.run, args=(data,), daemon=True).start()
    return jsonify(success=True, task_id=task_id)


@api.get("/inquiries-progress/<task_id>")
def progress_stream(task_id):
    with jobs_lock:
        job = jobs.get(task_id)
    stream = job.stream() if job else 'data: {"error":"Task not found"}\n\n'
    return Response(
        stream,
        mimetype="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@api.post("/execute-script")
def execute_script():
    data = request.get_json(silent=True)
    parse_request(data)
    result = execute(data, lambda event: None)
    if "error" in result:
        return jsonify(success=False, **result), 500
    return send_file(OUTPUT_DIR / result["file_path"], as_attachment=True)


@api.get("/view-csi-report", defaults={"view": True})
@api.get("/download-inquiries-report", defaults={"view": False})
def download(view):
    name = request.args.get("name" if view else "path") or request.args.get("file", "")
    if (
        not name
        or Path(name).name != name
        or "\\" in name
        or "\0" in name
        or Path(name).suffix.lower() != ".html"
    ):
        raise ValueError("Некорректное имя отчёта")
    path = OUTPUT_DIR / name
    if path.is_symlink() or not path.is_file():
        raise FileNotFoundError("Отчёт не найден")
    inline = view or request.args.get("inline", "").lower() in {"1", "true", "yes"}
    response = send_file(path, as_attachment=not inline)
    response.headers["Cache-Control"] = "no-store"
    return response
