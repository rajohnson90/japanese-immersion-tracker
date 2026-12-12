import subprocess
from unittest.mock import MagicMock, patch

import httpx
import pytest

from src import ollama_manager
from src.ollama_manager import OllamaManager

# --- is_ollama_running ---


def test_is_ollama_running_true_on_200_response():
    fake_response = MagicMock(status_code=200)
    with patch("src.ollama_manager.httpx.get", return_value=fake_response):
        assert ollama_manager.is_ollama_running() is True


def test_is_ollama_running_false_on_non_200_response():
    fake_response = MagicMock(status_code=500)
    with patch("src.ollama_manager.httpx.get", return_value=fake_response):
        assert ollama_manager.is_ollama_running() is False


def test_is_ollama_running_false_when_connection_fails():
    with patch("src.ollama_manager.httpx.get", side_effect=httpx.RequestError("down")):
        assert ollama_manager.is_ollama_running() is False


# --- OllamaManager.ensure_running ---


def test_ensure_running_does_not_launch_a_process_when_already_running():
    with (
        patch("src.ollama_manager.is_ollama_running", return_value=True),
        patch("src.ollama_manager.subprocess.Popen") as mock_popen,
    ):
        manager = OllamaManager()
        manager.ensure_running()

    mock_popen.assert_not_called()
    assert manager._process is None


def test_ensure_running_launches_ollama_serve_when_not_running():
    running_sequence = iter([False, True])
    fake_process = MagicMock()

    with (
        patch(
            "src.ollama_manager.is_ollama_running",
            side_effect=lambda: next(running_sequence),
        ),
        patch(
            "src.ollama_manager.subprocess.Popen", return_value=fake_process
        ) as mock_popen,
        patch("src.ollama_manager.time.sleep"),
    ):
        manager = OllamaManager()
        manager.ensure_running()

    mock_popen.assert_called_once_with(
        ["ollama", "serve"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
    )
    assert manager._process is fake_process


def test_ensure_running_raises_if_server_never_comes_up():
    with (
        patch("src.ollama_manager.is_ollama_running", return_value=False),
        patch("src.ollama_manager.subprocess.Popen"),
        patch("src.ollama_manager.time.sleep"),
        patch("src.ollama_manager.time.monotonic", side_effect=[0, 1, 999]),
    ):
        manager = OllamaManager()
        with pytest.raises(RuntimeError):
            manager.ensure_running()


# --- OllamaManager.shutdown ---


def test_shutdown_is_a_no_op_when_this_app_did_not_start_ollama():
    manager = OllamaManager()
    manager.shutdown()  # should not raise


def test_shutdown_terminates_the_process_it_started():
    fake_process = MagicMock()
    manager = OllamaManager()
    manager._process = fake_process

    manager.shutdown()

    fake_process.terminate.assert_called_once()
    fake_process.wait.assert_called_once()
    assert manager._process is None


def test_shutdown_kills_the_process_if_terminate_times_out():
    fake_process = MagicMock()
    fake_process.wait.side_effect = [
        subprocess.TimeoutExpired(cmd="ollama", timeout=5),
        None,
    ]
    manager = OllamaManager()
    manager._process = fake_process

    manager.shutdown()

    fake_process.terminate.assert_called_once()
    fake_process.kill.assert_called_once()
    assert fake_process.wait.call_count == 2
