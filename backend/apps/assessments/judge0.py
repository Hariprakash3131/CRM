"""Self-hosted Judge0 client (CE 1.13.x API): batch submit, poll, normalise results.

- Code and stdin are base64-encoded both ways (safe for any characters).
- Outputs are compared by us (trailing spaces / blank lines ignored), not by Judge0.
- Limits per problem (CPU time, memory) are capped by the server settings.
- JUDGE0_CGROUPS=false (default) sends per-process limits, so isolate runs without cgroups —
  needed on Docker Desktop / WSL2 with cgroup v2. JVM / V8 languages need cgroups (address-space
  limits break them), so they are offered only when JUDGE0_CGROUPS=true.
- Any transport problem or a Judge0 "Internal Error" raises Judge0Unavailable: the candidate is
  never scored 0 because our runner failed.
"""

from __future__ import annotations

import base64
import json
import time
import urllib.error
import urllib.request
from dataclasses import dataclass

from django.conf import settings

# Judge0 CE 1.13.1 language ids
LANGUAGES: dict[int, dict] = {
    71: {"name": "Python (3.8.1)", "monaco": "python", "needs_cgroups": False},
    54: {"name": "C++ (GCC 9.2.0)", "monaco": "cpp", "needs_cgroups": False},
    50: {"name": "C (GCC 9.2.0)", "monaco": "c", "needs_cgroups": False},
    62: {"name": "Java (OpenJDK 13.0.1)", "monaco": "java", "needs_cgroups": True},
    63: {"name": "JavaScript (Node.js 12.14.0)", "monaco": "javascript", "needs_cgroups": True},
    74: {"name": "TypeScript (3.7.4)", "monaco": "typescript", "needs_cgroups": True},
    51: {"name": "C# (Mono 6.6.0.161)", "monaco": "csharp", "needs_cgroups": True},
    82: {"name": "SQL (SQLite 3.27.2)", "monaco": "sql", "needs_cgroups": False},
}
PENDING = {1, 2}  # In Queue, Processing
ACCEPTED_RUN = 3
VERDICTS = {
    3: "ran",  # we compare the output ourselves
    4: "ran",
    5: "time_limit",
    6: "compile_error",
    7: "runtime_error",
    8: "runtime_error",
    9: "runtime_error",
    10: "runtime_error",
    11: "runtime_error",
    12: "runtime_error",
    13: "internal_error",
    14: "exec_format_error",
}
MAX_CPU_S = 5.0
MAX_MEMORY_KB = 256_000
MAX_CODE_BYTES = 64 * 1024
MAX_OUTPUT_CHARS = 4000


class Judge0Unavailable(Exception):
    """The runner failed (down, slow, internal error). Not the candidate's fault."""


@dataclass
class CaseRun:
    stdin: str
    expected: str


@dataclass
class CaseResult:
    verdict: str  # ran | time_limit | compile_error | runtime_error | ...
    stdout: str
    stderr: str
    time_s: float | None
    memory_kb: int | None
    passed: bool


def available_languages() -> dict[int, dict]:
    cg = settings.JUDGE0_CGROUPS
    return {k: v for k, v in LANGUAGES.items() if cg or not v["needs_cgroups"]}


def _b64(text: str) -> str:
    return base64.b64encode((text or "").encode()).decode()


def _unb64(text: str | None) -> str:
    return base64.b64decode(text).decode(errors="replace") if text else ""


def normalise(output: str) -> str:
    lines = [ln.rstrip() for ln in (output or "").replace("\r\n", "\n").split("\n")]
    while lines and not lines[-1]:
        lines.pop()
    return "\n".join(lines)


def _request(method: str, path: str, body: dict | list | None = None) -> dict | list:
    headers = {"Content-Type": "application/json"}
    if settings.JUDGE0_AUTH_TOKEN:
        headers["X-Auth-Token"] = settings.JUDGE0_AUTH_TOKEN
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(
        f"{settings.JUDGE0_URL.rstrip('/')}{path}", data=data, headers=headers, method=method
    )
    try:
        with urllib.request.urlopen(
            req, timeout=settings.JUDGE0_HTTP_TIMEOUT_S
        ) as resp:  # noqa: S310
            return json.loads(resp.read() or b"{}")
    except urllib.error.HTTPError as exc:
        raise Judge0Unavailable(f"Judge0 HTTP {exc.code}: {exc.read()[:200]!r}") from exc
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        raise Judge0Unavailable(f"Judge0 unreachable: {exc}") from exc


def run_cases(
    code: str,
    language_id: int,
    cases: list[CaseRun],
    *,
    cpu_s: float = 2.0,
    memory_kb: int = 128_000,
    poll_every: float = 0.5,
) -> list[CaseResult]:
    if language_id not in available_languages():
        raise ValueError("This language is not available.")
    if len(code.encode()) > MAX_CODE_BYTES:
        raise ValueError("The code is too long (64 KB max).")
    cpu = min(float(cpu_s), MAX_CPU_S)
    mem = min(int(memory_kb), MAX_MEMORY_KB)
    per_process = not settings.JUDGE0_CGROUPS
    batch = [
        {
            "source_code": _b64(code),
            "language_id": language_id,
            "stdin": _b64(c.stdin),
            "cpu_time_limit": cpu,
            "wall_time_limit": min(cpu * 3, 15),
            "memory_limit": mem,
            "enable_per_process_and_thread_time_limit": per_process,
            "enable_per_process_and_thread_memory_limit": per_process,
        }
        for c in cases
    ]
    created = _request("POST", "/submissions/batch?base64_encoded=true", {"submissions": batch})
    tokens = [t.get("token") for t in created] if isinstance(created, list) else []
    if not tokens or not all(tokens):
        raise Judge0Unavailable(f"Judge0 refused the batch: {str(created)[:200]}")
    fields = "token,status,stdout,stderr,compile_output,message,time,memory"
    deadline = time.monotonic() + settings.JUDGE0_POLL_TIMEOUT_S
    while True:
        got = _request(
            "GET",
            f"/submissions/batch?tokens={','.join(tokens)}" f"&base64_encoded=true&fields={fields}",
        )
        subs = got.get("submissions") if isinstance(got, dict) else None
        if subs and all(s and s["status"]["id"] not in PENDING for s in subs):
            break
        if time.monotonic() > deadline:
            raise Judge0Unavailable("Judge0 did not finish in time.")
        time.sleep(poll_every)
    results = []
    for case, sub in zip(cases, subs, strict=True):
        verdict = VERDICTS.get(sub["status"]["id"], "internal_error")
        if verdict in ("internal_error", "exec_format_error"):
            raise Judge0Unavailable(
                f"Judge0 internal error: {_unb64(sub.get('message')) or sub['status']}"
            )
        stdout = _unb64(sub.get("stdout"))
        stderr = _unb64(sub.get("compile_output")) or _unb64(sub.get("stderr"))
        passed = verdict == "ran" and normalise(stdout) == normalise(case.expected)
        results.append(
            CaseResult(
                verdict=verdict,
                stdout=stdout[:MAX_OUTPUT_CHARS],
                stderr=stderr[:MAX_OUTPUT_CHARS],
                time_s=float(sub["time"]) if sub.get("time") else None,
                memory_kb=int(sub["memory"]) if sub.get("memory") else None,
                passed=passed,
            )
        )
    return results
