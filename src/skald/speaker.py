"""En process håller Piper-rösterna i minnet. En JSON-rad in, en JSON-rad ut."""

from __future__ import annotations

from skald.i18n import set_request, t

import json
import queue
import sys
import threading

from skald.tts import render_speech, speak, stop_speech

_write_lock = threading.Lock()
_generation = 0


def _reply(payload: dict) -> None:
    line = json.dumps(payload, ensure_ascii=False) + "\n"
    with _write_lock:
        sys.stdout.write(line)
        sys.stdout.flush()


def main() -> int:
    global _generation
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    jobs: queue.Queue[dict | None] = queue.Queue()

    def listen() -> None:
        global _generation
        for line in sys.stdin:
            text = line.strip()
            if not text:
                continue
            try:
                job = json.loads(text)
            except json.JSONDecodeError:
                _reply({"ok": False, "error": t("cli.bad_line")})
                continue
            if not isinstance(job, dict):
                _reply({"ok": False, "error": t("cli.bad_line")})
                continue
            command = str(job.get("cmd") or "speak")
            if command == "stop":
                stop_speech()
                _generation += 1
                _reply({"ok": True, "id": job.get("id"), "stopped": True})
                continue
            if command == "quit":
                stop_speech()
                jobs.put(None)
                _reply({"ok": True, "id": job.get("id")})
                return
            job["gen"] = _generation
            jobs.put(job)
        jobs.put(None)

    threading.Thread(target=listen, daemon=True).start()
    while True:
        job = jobs.get()
        if job is None:
            return 0
        set_request(job.get("ui_lang"))
        if job.get("gen") != _generation:
            _reply({"ok": False, "id": job.get("id"), "error": t("speaker.cancelled")})
            continue
        try:
            rate = job.get("rate")
            volume = job.get("volume")
            tempo = job.get("tempo")
            pace = 1.0 if tempo is None else float(tempo)
            if str(job.get("cmd") or "") == "render":
                wav = render_speech(
                    str(job.get("text") or ""),
                    str(job.get("voice") or job.get("voice_name") or ""),
                    0 if rate is None else int(rate),
                    85 if volume is None else int(volume),
                    str(job.get("emotion") or "calm"),
                    str(job.get("language") or "sv"),
                    pace,
                )
                _reply({"ok": True, "id": job.get("id"), "wav": str(wav)})
                continue
            code = speak(
                str(job.get("text") or ""),
                str(job.get("voice") or job.get("voice_name") or ""),
                0 if rate is None else int(rate),
                85 if volume is None else int(volume),
                str(job.get("emotion") or "calm"),
                str(job.get("language") or "sv"),
                pace,
            )
        except Exception as exc:
            _reply({"ok": False, "id": job.get("id"), "error": str(exc)})
            continue
        message = "" if code == 0 else t("speaker.failed")
        _reply({"ok": code == 0, "id": job.get("id"), "error": message})


if __name__ == "__main__":
    raise SystemExit(main())
