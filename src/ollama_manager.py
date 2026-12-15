"""Ensures a local Ollama server is available before the app uses it for
extraction, and stops it on exit, but only if this app was the one that
started it - if Ollama was already running, it's left alone (Decision 15
in the homework 11 ADR).
"""

import subprocess
import time

import httpx

OLLAMA_URL = "http://localhost:11434"
STARTUP_TIMEOUT_SECONDS = 10
POLL_INTERVAL_SECONDS = 0.5
SHUTDOWN_TIMEOUT_SECONDS = 5


def is_ollama_running() -> bool:
    try:
        response = httpx.get(OLLAMA_URL, timeout=1.0)
        return response.status_code == 200
    except httpx.RequestError:
        return False


class OllamaManager:
    def __init__(self):
        self._process: subprocess.Popen | None = None

    def ensure_running(self) -> None:
        if is_ollama_running():
            return

        self._process = subprocess.Popen(
            ["ollama", "serve"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

        deadline = time.monotonic() + STARTUP_TIMEOUT_SECONDS
        while time.monotonic() < deadline:
            if is_ollama_running():
                return
            time.sleep(POLL_INTERVAL_SECONDS)

        raise RuntimeError("Ollama did not start within the timeout")

    def shutdown(self) -> None:
        if self._process is None:
            return

        self._process.terminate()
        try:
            self._process.wait(timeout=SHUTDOWN_TIMEOUT_SECONDS)
        except subprocess.TimeoutExpired:
            self._process.kill()
            self._process.wait()
        self._process = None
