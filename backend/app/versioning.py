"""Project versioning: immutable source snapshots, manifests and diffs."""
from __future__ import annotations

import difflib
import hashlib
import json
import os
import re
import shutil
import subprocess
import uuid
import zipfile
from pathlib import Path
from typing import Any, BinaryIO

import yaml

BACKEND_DIR = Path(__file__).resolve().parent.parent
# Runtime storage lives outside backend/ so `uvicorn --reload` never sees the .py
# files of uploaded snapshots/workspaces (that triggered reloads mid-request).
STORAGE_ROOT = Path(os.getenv("DATATRACE_STORAGE_DIR", str(BACKEND_DIR.parent / ".datatrace-storage"))).resolve()
VERSIONS_ROOT = STORAGE_ROOT / "project_versions"
STAGING_ROOT = STORAGE_ROOT / "staging"
WORKSPACES_ROOT = STORAGE_ROOT / "workspaces"
ARTIFACTS_ROOT = STORAGE_ROOT / "artifacts"

MAX_UPLOAD_BYTES = 200 * 1024 * 1024
MAX_EXTRACTED_BYTES = 500 * 1024 * 1024
MAX_FILES = 20_000
EXCLUDED_DIRS = {".git", "__pycache__", ".venv", "venv", "env", "node_modules", ".ipynb_checkpoints", ".mypy_cache", ".pytest_cache", ".idea", ".vscode", ".datatrace", "__MACOSX"}
EXCLUDED_FILES = {".DS_Store", "Thumbs.db"}
DATA_EXTENSIONS = {".csv", ".tsv", ".parquet", ".feather", ".xlsx", ".jsonl"}
MODEL_EXTENSIONS = {".pkl", ".pickle", ".joblib", ".pt", ".pth", ".h5", ".keras", ".onnx", ".sav", ".model", ".safetensors"}
DEFAULT_PYTHON = "3.11"
ENTRYPOINT_CANDIDATES = ["train.py", "main.py", "run.py", "src/train.py", "src/main.py"]


class VersioningError(ValueError):
    pass


# --------------------------------------------------------------------------- helpers

def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def new_staging_dir() -> Path:
    path = STAGING_ROOT / uuid.uuid4().hex
    path.mkdir(parents=True, exist_ok=False)
    return path


def save_upload(stream: BinaryIO, destination: Path) -> int:
    written = 0
    with destination.open("wb") as out:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            written += len(chunk)
            if written > MAX_UPLOAD_BYTES:
                raise VersioningError("Upload exceeds the 200 MB limit")
            out.write(chunk)
    return written


def safe_extract_zip(zip_path: Path, destination: Path) -> Path:
    """Extract a ZIP while blocking zip-slip, symlinks, absolute paths and zip bombs.

    Sizes are enforced on the bytes actually written, not the (forgeable) header values.
    Returns the project root (unwraps a single top-level folder).
    """
    destination = destination.resolve()
    destination.mkdir(parents=True, exist_ok=True)
    total = 0
    try:
        archive = zipfile.ZipFile(zip_path)
    except zipfile.BadZipFile as error:
        raise VersioningError("File is not a valid ZIP archive") from error
    with archive:
        members = archive.infolist()
        if len(members) > MAX_FILES:
            raise VersioningError(f"ZIP contains more than {MAX_FILES} entries")
        for member in members:
            name = member.filename.replace("\\", "/")
            if not name or name.endswith("/"):
                continue
            if (member.external_attr >> 16) & 0o170000 == 0o120000:
                raise VersioningError(f"ZIP contains a symbolic link: {member.filename}")
            parts = [part for part in name.split("/") if part not in ("", ".")]
            if not parts or name.startswith("/") or ".." in parts or re.match(r"^[A-Za-z]:", parts[0]):
                raise VersioningError(f"Unsafe path in ZIP: {member.filename}")
            target = destination.joinpath(*parts).resolve()
            if not target.is_relative_to(destination):
                raise VersioningError(f"Unsafe path in ZIP: {member.filename}")
            target.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(member) as source, target.open("wb") as out:
                for chunk in iter(lambda: source.read(1024 * 1024), b""):
                    total += len(chunk)
                    if total > MAX_EXTRACTED_BYTES:
                        raise VersioningError("ZIP exceeds the 500 MB extracted size limit")
                    out.write(chunk)
    entries = [entry for entry in destination.iterdir() if entry.name not in EXCLUDED_DIRS | EXCLUDED_FILES]
    if len(entries) == 1 and entries[0].is_dir():
        return entries[0]
    return destination


def validate_github_url(url: str) -> str:
    from urllib.parse import urlparse

    parsed = urlparse(url.strip())
    if parsed.scheme != "https" or parsed.hostname != "github.com" or parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise VersioningError("Expected a public repository URL like https://github.com/owner/repo")
    parts = parsed.path.strip("/").split("/")
    if len(parts) != 2 or not all(parts):
        raise VersioningError("Expected URL format: https://github.com/owner/repo")
    owner, repo = parts
    if repo.endswith(".git"):
        repo = repo[:-4]
    pattern = re.compile(r"^[A-Za-z0-9_.-]+$")
    if not pattern.match(owner) or not pattern.match(repo) or repo in {".", ".."}:
        raise VersioningError("Invalid repository name")
    return f"https://github.com/{owner}/{repo}.git"


def clone_github(url: str, destination: Path, branch: str | None = None) -> str:
    repo_url = validate_github_url(url)
    command = ["git", "clone", "--depth", "1"]
    if branch:
        if not re.match(r"^[A-Za-z0-9_./-]+$", branch) or branch.startswith("-"):
            raise VersioningError("Invalid branch name")
        command += ["--branch", branch]
    command += ["--", repo_url, str(destination)]
    try:
        subprocess.run(command, check=True, capture_output=True, text=True, timeout=180,
                       env={"GIT_TERMINAL_PROMPT": "0", **_base_env()})
    except subprocess.CalledProcessError as error:
        raise VersioningError(f"git clone failed: {(error.stderr or '').strip()[-500:]}") from error
    except subprocess.TimeoutExpired as error:
        raise VersioningError("git clone timed out") from error
    return git_head(destination) or ""


def _base_env() -> dict[str, str]:
    return {key: value for key, value in os.environ.items() if key.upper() in {"PATH", "SYSTEMROOT", "HOME", "USERPROFILE", "TEMP", "TMP", "APPDATA", "LOCALAPPDATA", "PROGRAMDATA"}}


def _read_git_head(git_dir: Path) -> str | None:
    """Resolve HEAD by reading .git files directly (no git binary/env needed)."""
    try:
        head = (git_dir / "HEAD").read_text().strip()
        if not head.startswith("ref:"):
            return head if re.fullmatch(r"[0-9a-f]{40}", head) else None
        ref = head.split(":", 1)[1].strip()
        ref_file = git_dir / ref
        if ref_file.is_file():
            return ref_file.read_text().strip() or None
        packed = git_dir / "packed-refs"
        if packed.is_file():
            for line in packed.read_text().splitlines():
                parts = line.split()
                if len(parts) == 2 and parts[1] == ref:
                    return parts[0]
    except OSError:
        return None
    return None


def git_head(path: Path) -> str | None:
    git_dir = path / ".git"
    if not git_dir.is_dir():
        return None
    commit = _read_git_head(git_dir)
    if commit:
        return commit
    try:
        return subprocess.run(["git", "-C", str(path), "rev-parse", "HEAD"], check=True, capture_output=True, text=True, timeout=20).stdout.strip() or None
    except Exception:
        return None


# --------------------------------------------------------------------------- manifests

def build_manifest(root: Path) -> list[dict[str, Any]]:
    root = root.resolve()
    files: list[dict[str, Any]] = []
    for path in sorted(root.rglob("*")):
        relative = path.relative_to(root)
        if any(part in EXCLUDED_DIRS for part in relative.parts):
            continue
        if path.is_symlink() or not path.is_file() or path.name in EXCLUDED_FILES or path.suffix == ".pyc":
            continue
        files.append({"path": relative.as_posix(), "sha256": sha256_file(path), "size": path.stat().st_size})
        if len(files) > MAX_FILES:
            raise VersioningError(f"Project contains more than {MAX_FILES} files")
    return files


def manifest_hash(manifest: list[dict[str, Any]]) -> str:
    digest = hashlib.sha256()
    for item in manifest:
        digest.update(f"{item['path']}\0{item['sha256']}\n".encode())
    return digest.hexdigest()


def copy_snapshot(root: Path, manifest: list[dict[str, Any]], destination: Path) -> None:
    destination.mkdir(parents=True, exist_ok=False)
    for item in manifest:
        target = destination / item["path"]
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(root / item["path"], target)


# --------------------------------------------------------------------------- config

def _python_version(value: Any) -> str:
    if value is None:
        return DEFAULT_PYTHON
    if isinstance(value, float):  # YAML turns 3.10 into 3.1
        value = "3.10" if value == 3.1 else str(value)
    value = str(value).strip()
    if not re.match(r"^3\.\d{1,2}(\.\d{1,2})?$", value):
        raise VersioningError(f"Unsupported python_version: {value}")
    return value


def _relative_file(root: Path, value: Any, field: str, required: bool = True) -> str | None:
    if value in (None, ""):
        return None
    if not isinstance(value, str):
        raise VersioningError(f"{field} must be a string path")
    path = Path(value)
    if path.is_absolute() or ".." in path.parts:
        raise VersioningError(f"{field} must be a relative path inside the project: {value}")
    resolved = (root / path).resolve()
    if not resolved.is_relative_to(root.resolve()):
        raise VersioningError(f"{field} escapes the project: {value}")
    if required and not resolved.is_file():
        raise VersioningError(f"{field} not found: {value}")
    return path.as_posix()


def detect_config(root: Path) -> tuple[dict[str, Any], str | None]:
    """Read datatrace.yaml (or infer sensible defaults). Returns (config, error)."""
    config: dict[str, Any] = {"python_version": DEFAULT_PYTHON, "entrypoint": None, "requirements": None, "network": False, "timeout": 900, "params": {}, "source": "inferred"}
    raw: dict[str, Any] = {}
    config_file = root / "datatrace.yaml"
    if not config_file.is_file():
        config_file = root / "datatrace.yml"
    try:
        if config_file.is_file():
            raw = yaml.safe_load(config_file.read_text(encoding="utf-8")) or {}
            if not isinstance(raw, dict):
                raise VersioningError("datatrace.yaml must be a mapping")
            config["source"] = config_file.name
        config["python_version"] = _python_version(raw.get("python_version"))
        entrypoint = raw.get("entrypoint") or next((c for c in ENTRYPOINT_CANDIDATES if (root / c).is_file()), None)
        if not entrypoint:
            raise VersioningError("No entrypoint: add datatrace.yaml with `entrypoint:` or include train.py/main.py")
        config["entrypoint"] = _relative_file(root, entrypoint, "entrypoint")
        if not config["entrypoint"].endswith(".py"):
            raise VersioningError("entrypoint must be a .py file")
        requirements = raw.get("requirements") or ("requirements.txt" if (root / "requirements.txt").is_file() else None)
        config["requirements"] = _relative_file(root, requirements, "requirements")
        config["network"] = bool(raw.get("network", False))
        config["timeout"] = max(30, min(int(raw.get("timeout", 900)), 3600))
        params = raw.get("params") or {}
        config["params"] = params if isinstance(params, dict) else {}
        dataset = raw.get("dataset") or raw.get("datasets")
        if dataset:
            config["datasets"] = [d for d in ([dataset] if isinstance(dataset, str) else dataset) if isinstance(d, str)]
        return config, None
    except (VersioningError, yaml.YAMLError, ValueError, TypeError) as error:
        return config, str(error)


# --------------------------------------------------------------------------- dependencies

_REQ_NAME = re.compile(r"^([A-Za-z0-9][A-Za-z0-9._-]*)(\[[^\]]*\])?\s*(.*)$")


def parse_requirements(text: str) -> dict[str, str]:
    packages: dict[str, str] = {}
    for line in text.splitlines():
        line = line.split(" #", 1)[0].strip()
        if not line or line.startswith(("#", "-")):
            continue
        match = _REQ_NAME.match(line)
        if not match:
            continue
        name = re.sub(r"[-_.]+", "-", match.group(1)).lower()
        packages[name] = match.group(3).split(";", 1)[0].strip() or "*"
    return packages


def dependency_diff(old_text: str, new_text: str) -> dict[str, Any]:
    old, new = parse_requirements(old_text or ""), parse_requirements(new_text or "")
    return {
        "added": [{"name": n, "spec": new[n]} for n in sorted(new.keys() - old.keys())],
        "removed": [{"name": n, "spec": old[n]} for n in sorted(old.keys() - new.keys())],
        "changed": [{"name": n, "from": old[n], "to": new[n]} for n in sorted(old.keys() & new.keys()) if old[n] != new[n]],
        "unchanged": len([n for n in old.keys() & new.keys() if old[n] == new[n]]),
    }


# --------------------------------------------------------------------------- diffs

def manifest_diff(old: list[dict[str, Any]], new: list[dict[str, Any]]) -> dict[str, Any]:
    old_map = {item["path"]: item for item in old}
    new_map = {item["path"]: item for item in new}
    return {
        "added": [{"path": p, "size": new_map[p]["size"]} for p in sorted(new_map.keys() - old_map.keys())],
        "deleted": [{"path": p, "size": old_map[p]["size"]} for p in sorted(old_map.keys() - new_map.keys())],
        "modified": [{"path": p, "old_size": old_map[p]["size"], "new_size": new_map[p]["size"]} for p in sorted(old_map.keys() & new_map.keys()) if old_map[p]["sha256"] != new_map[p]["sha256"]],
        "unchanged": len([p for p in old_map.keys() & new_map.keys() if old_map[p]["sha256"] == new_map[p]["sha256"]]),
    }


def config_diff(old: dict[str, Any], new: dict[str, Any]) -> list[dict[str, Any]]:
    keys = sorted((set(old) | set(new)) - {"source"})
    return [{"key": k, "from": old.get(k), "to": new.get(k)} for k in keys if old.get(k) != new.get(k)]


def summarize(changes: dict[str, Any]) -> str:
    files, deps = changes.get("files", {}), changes.get("dependencies", {})
    parts = [f"{len(files.get(k, []))} {k}" for k in ("added", "modified", "deleted") if files.get(k)]
    dep_count = sum(len(deps.get(k, [])) for k in ("added", "removed", "changed"))
    if dep_count:
        parts.append(f"{dep_count} dependency change{'s' if dep_count != 1 else ''}")
    return ", ".join(parts) or "No changes"


def compute_changes(parent: Any | None, manifest: list[dict[str, Any]], requirements_text: str, config: dict[str, Any]) -> dict[str, Any]:
    if parent is None:
        changes = {"parent_version_number": None, "files": {"added": [{"path": m["path"], "size": m["size"]} for m in manifest], "modified": [], "deleted": [], "unchanged": 0}, "dependencies": dependency_diff("", requirements_text), "config": []}
        changes["summary"] = f"Initial version · {len(manifest)} files"
        return changes
    changes = {
        "parent_version_number": parent.version_number,
        "files": manifest_diff(json.loads(parent.manifest_json or "[]"), manifest),
        "dependencies": dependency_diff(parent.requirements_text or "", requirements_text),
        "config": config_diff(json.loads(parent.config_json or "{}"), config),
    }
    changes["summary"] = summarize(changes)
    return changes


def text_diff(old_path: Path, new_path: Path, name: str, max_bytes: int = 256 * 1024, max_lines: int = 400) -> str | None:
    try:
        if old_path.stat().st_size > max_bytes or new_path.stat().st_size > max_bytes:
            return None
        old_lines = old_path.read_text(encoding="utf-8").splitlines(keepends=True)
        new_lines = new_path.read_text(encoding="utf-8").splitlines(keepends=True)
    except (OSError, UnicodeDecodeError):
        return None
    lines = list(difflib.unified_diff(old_lines, new_lines, fromfile=f"a/{name}", tofile=f"b/{name}", n=3))
    if len(lines) > max_lines:
        lines = lines[:max_lines] + [f"\n... diff truncated ({len(lines) - max_lines} more lines)\n"]
    return "".join(lines)


READ_FUNCTIONS = {"read_csv", "read_table", "read_parquet", "read_feather", "read_excel", "read_json", "loadtxt", "genfromtxt", "open"}
MAX_SCANNED_SOURCE_BYTES = 512 * 1024


def clean_input_path(value: str) -> str | None:
    """Normalise a project-relative data path; None if it is unsafe or not a data file."""
    value = str(value or "").strip().replace("\\", "/").removeprefix("./").removeprefix("/workspace/")
    path = Path(value)
    if not value or "://" in value or value.startswith("/") or re.match(r"^[A-Za-z]:", value) or ".." in path.parts:
        return None
    if path.suffix.lower() not in DATA_EXTENSIONS or path.parts[0] in {"artifacts", ".datatrace"}:
        return None
    return path.as_posix()


def _read_paths_in_source(source: str) -> set[str]:
    """String paths a Python file passes to a data-reading call, directly or through a module-level constant.

    Only reads count (pd.read_csv("x.csv"), open("x.csv") without a write mode, DATA = "x.csv" ... read_csv(DATA)),
    so output files such as df.to_csv("predictions.csv") are not mistaken for inputs."""
    import ast

    try:
        tree = ast.parse(source)
    except (SyntaxError, ValueError):
        return set()
    constants: dict[str, str] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    constants[target.id] = node.value.value
    found: set[str] = set()
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or not node.args:
            continue
        func = node.func
        name = func.attr if isinstance(func, ast.Attribute) else func.id if isinstance(func, ast.Name) else None
        if name not in READ_FUNCTIONS:
            continue
        if name == "open":
            mode = node.args[1] if len(node.args) > 1 else next((k.value for k in node.keywords if k.arg == "mode"), None)
            if isinstance(mode, ast.Constant) and isinstance(mode.value, str) and any(c in mode.value for c in "wax+"):
                continue
        arg = node.args[0]
        if isinstance(arg, ast.Call) and getattr(arg.func, "id", getattr(arg.func, "attr", None)) == "Path" and arg.args:
            arg = arg.args[0]  # Path("data/x.csv")
        value = arg.value if isinstance(arg, ast.Constant) else constants.get(arg.id) if isinstance(arg, ast.Name) else None
        if isinstance(value, str):
            found.add(value)
    return found


def detect_inputs(root: Path, manifest: list[dict[str, Any]], config: dict[str, Any]) -> list[dict[str, Any]]:
    """Data files the project needs: declared in datatrace.yaml (`datasets:`) or read by its Python code.

    Each item says whether the file ships inside the version itself (`in_version`)."""
    present = {item["path"] for item in manifest}
    found: dict[str, str] = {}
    for value in config.get("datasets") or []:
        path = clean_input_path(value)
        if path:
            found.setdefault(path, "declared")
    for item in manifest:
        if not item["path"].endswith(".py") or item["size"] > MAX_SCANNED_SOURCE_BYTES:
            continue
        try:
            source = (root / item["path"]).read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for value in _read_paths_in_source(source):
            path = clean_input_path(value)
            if path:
                found.setdefault(path, "detected")
    return [{"path": path, "source": source, "in_version": path in present} for path, source in sorted(found.items())]


def data_files(manifest: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [m for m in manifest if Path(m["path"]).suffix.lower() in DATA_EXTENSIONS and not m["path"].startswith("artifacts/")]
