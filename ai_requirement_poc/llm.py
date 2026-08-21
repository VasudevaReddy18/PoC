"""LLM integration layer.

Provides a single function, `generate_response()`, that sends a prompt to a
locally running Ollama model via the `ollama` CLI (subprocess) and returns
the model's text reply. No cloud APIs and no HTTP calls are used - Ollama
must already be running locally with the configured model created (see
`Modelfile`; create it with `ollama create <name> -f Modelfile`).

The CLI is invoked with `--nowordwrap` (prevents cursor-movement escape
codes from leaking into piped output) and `--format json` (constrains the
model's output to syntactically valid JSON).

Configuration (read from environment variables / `.env`):
    OLLAMA_MODEL        - name of the local Ollama model to run (required,
                          no default - never hardcoded here).
    LLM_TIMEOUT_SECONDS - optional subprocess timeout in seconds (default: 600).

The system prompt is read fresh from `models/system_prompt.txt` on every call.
"""

import os
import re
import shutil
import subprocess

from dotenv import load_dotenv

load_dotenv()

SYSTEM_PROMPT_PATH = os.path.join(os.path.dirname(__file__), "models", "system_prompt.txt")

# Matches ANSI/terminal escape sequences (e.g. cursor-movement codes like
# "\x1b[3D\x1b[K") that `ollama run` can emit as part of its interactive
# word-wrap redraw behavior, even when stdout is piped rather than a TTY.
_ANSI_ESCAPE_RE = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")


class LLMError(Exception):
    """Raised when the local Ollama model cannot be run or fails to respond."""


def _read_system_prompt(path: str = SYSTEM_PROMPT_PATH) -> str:
    """Read the system prompt from disk.

    Raises:
        LLMError: if the file is missing or empty.
    """
    if not os.path.exists(path):
        raise LLMError(f"System prompt file not found: {path}")
    with open(path, "r", encoding="utf-8") as f:
        content = f.read().strip()
    if not content:
        raise LLMError(f"System prompt file is empty: {path}")
    return content


def generate_response(user_prompt: str) -> str:
    """Send `user_prompt` (with the system prompt prepended) to the locally
    configured Ollama model and return its text response.

    Reads the model name from the `OLLAMA_MODEL` environment variable and the
    system prompt from `models/system_prompt.txt`, then runs
    `ollama run <model>` via subprocess, piping the combined prompt to stdin.

    Args:
        user_prompt: The user's natural-language request.

    Returns:
        The model's response text (stdout), stripped of surrounding whitespace.

    Raises:
        ValueError: if `user_prompt` is empty or not a string.
        LLMError: if OLLAMA_MODEL is not set, the `ollama` CLI is not found,
            the system prompt cannot be read, or the Ollama command fails,
            times out, or returns an empty response.
    """
    if not isinstance(user_prompt, str) or not user_prompt.strip():
        raise ValueError("`user_prompt` must be a non-empty string")

    model_name = os.environ.get("OLLAMA_MODEL", "").strip()
    if not model_name:
        raise LLMError(
            "Environment variable OLLAMA_MODEL is not set. Set it in .env to the "
            "name used with `ollama create <name> -f Modelfile`."
        )

    if shutil.which("ollama") is None:
        raise LLMError("Ollama CLI 'ollama' not found on PATH. Make sure Ollama is installed.")

    system_prompt = _read_system_prompt()
    combined_prompt = f"{system_prompt}\n\n{user_prompt}\n"

    timeout_raw = os.environ.get("LLM_TIMEOUT_SECONDS", "600").strip()
    try:
        timeout_seconds = float(timeout_raw)
    except ValueError:
        timeout_seconds = 600.0

    try:
        proc = subprocess.run(
            [
                "ollama",
                "run",
                model_name,
                "--nowordwrap",
                "--format",
                "json",
            ],
            input=combined_prompt,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            timeout=timeout_seconds,
        )
    except subprocess.TimeoutExpired as exc:
        raise LLMError(f"Ollama timed out after {timeout_seconds}s running model '{model_name}'.") from exc
    except OSError as exc:
        raise LLMError(f"Failed to execute the Ollama CLI: {exc}") from exc

    stdout = _ANSI_ESCAPE_RE.sub("", proc.stdout or "").strip()
    stderr = (proc.stderr or "").strip()

    if proc.returncode != 0:
        raise LLMError(
            f"Ollama exited with code {proc.returncode} running model '{model_name}'. "
            f"stderr: {stderr or '(empty)'}"
        )

    if not stdout:
        raise LLMError(
            f"Ollama returned an empty response for model '{model_name}'. stderr: {stderr or '(empty)'}"
        )

    return stdout


if __name__ == "__main__":
    # Quick manual smoke test - run with: python llm.py
    # Verifies that the configured local Ollama model is reachable and
    # responding, using the same code path the rest of the app will use.
    try:
        reply = generate_response("Reply with exactly one word: OK")
        print("LLM check OK. Response:\n", reply)
    except (ValueError, LLMError) as exc:
        print(f"LLM check failed ({type(exc).__name__}): {exc}")


