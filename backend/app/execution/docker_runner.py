"""Run a project version inside an isolated Docker container.

Image caching: one image per (python_version, requirements content). The first
run builds the image and installs dependencies; later runs with the same
dependency configuration reuse it; changed requirements produce a new tag.
"""
from __future__ import annotations

import hashlib
import json
import shlex
import shutil
import tempfile
import time
from pathlib import Path
from typing import Callable

import docker
from docker.errors import BuildError, ImageNotFound, NotFound, APIError

IMAGE_REPO = "datatrace-runner"
CACHE_SCHEMA = "v2"  # bump to invalidate every cached image
MEM_LIMIT = "2g"
NANO_CPUS = 2_000_000_000
PIDS_LIMIT = 512

LogFn = Callable[[str], None]


def image_tag_for(python_version: str, requirements: bytes) -> str:
    digest = hashlib.sha256(f"{CACHE_SCHEMA}|{python_version}|".encode() + requirements).hexdigest()[:16]
    return f"{IMAGE_REPO}:{digest}"


def get_cached_image(client: docker.DockerClient, python_version: str, requirements: bytes, log: LogFn) -> tuple[str, bool]:
    """Return (image_tag, cache_hit)."""
    tag = image_tag_for(python_version, requirements)
    try:
        client.images.get(tag)
        log(f"[datatrace] Using cached environment image {tag} (dependencies already installed)")
        return tag, True
    except ImageNotFound:
        log(f"[datatrace] Building environment image {tag} for Python {python_version} (first run with these dependencies)")

    build_dir = Path(tempfile.mkdtemp(prefix="datatrace-build-"))
    try:
        (build_dir / "requirements.txt").write_bytes(requirements)
        install = "RUN pip install --no-cache-dir --disable-pip-version-check -r /tmp/requirements.txt" if requirements.strip() else ""
        (build_dir / "Dockerfile").write_text(
            f"FROM python:{python_version}-slim\n"
            "ENV PYTHONDONTWRITEBYTECODE=1 PIP_NO_CACHE_DIR=1 MPLBACKEND=Agg\n"
            "COPY requirements.txt /tmp/requirements.txt\n"
            f"{install}\n"
            "WORKDIR /workspace\n"
        )
        try:
            _, build_logs = client.images.build(path=str(build_dir), tag=tag, rm=True, forcerm=True,
                                                labels={"datatrace.python": python_version, "datatrace.cache": CACHE_SCHEMA})
            for chunk in build_logs:
                text = chunk.get("stream", "").rstrip() if isinstance(chunk, dict) else ""
                if text and ("Successfully installed" in text or text.startswith("Step")):
                    log(f"[build] {text}")
        except BuildError as error:
            lines = [c.get("stream", "") or c.get("error", "") for c in error.build_log if isinstance(c, dict)]
            raise RuntimeError("Environment build failed (dependency installation):\n" + "".join(lines)[-4000:]) from error
        log(f"[datatrace] Environment image built: {tag}")
        return tag, False
    finally:
        shutil.rmtree(build_dir, ignore_errors=True)


def run_project(workspace: Path, config: dict, log: LogFn, on_progress: Callable[[str], None] | None = None) -> dict:
    """Execute config['entrypoint'] inside Docker with resource limits.

    Returns dict(exit_code, logs, image_tag, cache_hit, timed_out, duration_seconds).
    """
    workspace = workspace.resolve()
    client = docker.from_env(timeout=1800)
    container = None
    try:
        requirements = (workspace / config["requirements"]).read_bytes() if config.get("requirements") else b""
        image_tag, cache_hit = get_cached_image(client, config["python_version"], requirements, log)

        entry = shlex.quote(f"/workspace/{config['entrypoint']}")
        script = (
            "mkdir -p /workspace/.datatrace /workspace/artifacts; "
            "python -c \"import json,platform,sys; json.dump({'python_version': platform.python_version(), "
            "'implementation': platform.python_implementation(), 'platform': platform.platform(), "
            "'executable': sys.executable}, open('/workspace/.datatrace/env.json','w'))\"; "
            "pip freeze --disable-pip-version-check > /workspace/.datatrace/pip_freeze.txt 2>/dev/null; "
            f"exec python -u {entry}"
        )
        network = bool(config.get("network"))
        log(f"[datatrace] Starting container: python {config['entrypoint']} (memory {MEM_LIMIT}, 2 CPUs, network {'enabled' if network else 'disabled'})")
        container = client.containers.run(
            image=image_tag,
            command=["sh", "-c", script],
            volumes={str(workspace): {"bind": "/workspace", "mode": "rw"}},
            working_dir="/workspace",
            environment={
                "DATATRACE": "1",
                "DATATRACE_ARTIFACTS_DIR": "/workspace/artifacts",
                "DATATRACE_PARAMS": json.dumps(config.get("params") or {}),
                "PYTHONUNBUFFERED": "1",
                "MPLBACKEND": "Agg",
            },
            detach=True,
            mem_limit=MEM_LIMIT,
            memswap_limit=MEM_LIMIT,
            nano_cpus=NANO_CPUS,
            pids_limit=PIDS_LIMIT,
            cap_drop=["ALL"],
            security_opt=["no-new-privileges"],
            network_mode="bridge" if network else "none",
            labels={"datatrace": "execution"},
        )

        timeout = int(config.get("timeout") or 900)
        started = time.monotonic()
        timed_out = False
        last_flush = 0.0
        while True:
            container.reload()
            if container.status in ("exited", "dead"):
                break
            elapsed = time.monotonic() - started
            if elapsed > timeout:
                timed_out = True
                log(f"[datatrace] Execution exceeded timeout of {timeout}s - stopping container")
                container.kill()
                break
            if on_progress and elapsed - last_flush > 2:
                on_progress(container.logs().decode("utf-8", errors="replace"))
                last_flush = elapsed
            time.sleep(1)

        result = container.wait(timeout=60)
        duration = time.monotonic() - started
        logs = container.logs().decode("utf-8", errors="replace")
        return {
            "exit_code": 124 if timed_out else int(result.get("StatusCode", 1)),
            "logs": logs,
            "image_tag": image_tag,
            "cache_hit": cache_hit,
            "timed_out": timed_out,
            "duration_seconds": round(duration, 2),
        }
    finally:
        if container is not None:
            try:
                container.remove(force=True)
            except (NotFound, APIError):
                pass
        client.close()
