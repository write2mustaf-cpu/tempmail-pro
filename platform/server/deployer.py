"""Real build and deploy operations for the three delivery targets.

Nothing here is simulated: the web target is assembled into a versioned
artifact, the Android target is verified against the repository checksums and
published, and the backend target is an actual Docker container whose health is
polled before a deployment is reported as successful.
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import shutil
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from datetime import datetime, timezone
from typing import Any, Callable

from . import config, db


class DeployError(RuntimeError):
    pass


def _utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _log_path(deployment_id: int) -> pathlib.Path:
    config.ensure_dirs()
    return config.LOGS_DIR / f"deploy-{deployment_id}.log"


def _writer(deployment_id: int) -> Callable[[str], None]:
    path = _log_path(deployment_id)

    def write(message: str) -> None:
        line = f"[{datetime.now(timezone.utc).strftime('%H:%M:%S')}] {message}\n"
        with path.open("a", encoding="utf-8") as handle:
            handle.write(line)

    return write


def read_log(deployment_id: int) -> str:
    path = _log_path(deployment_id)
    if not path.exists():
        return ""
    return path.read_text(encoding="utf-8", errors="replace")


def _sha256(path: pathlib.Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _tree_digest(root: pathlib.Path) -> str:
    digest = hashlib.sha256()
    for path in sorted(p for p in root.rglob("*") if p.is_file()):
        digest.update(path.relative_to(root).as_posix().encode())
        digest.update(b"\0")
        digest.update(_sha256(path).encode())
        digest.update(b"\n")
    return digest.hexdigest()


_docker_prefix: list[str] | None = None


def docker_prefix() -> list[str]:
    global _docker_prefix
    if _docker_prefix is not None:
        return _docker_prefix
    for prefix in (["docker"], ["sudo", "-n", "docker"]):
        try:
            result = subprocess.run(
                prefix + ["info", "--format", "{{.ServerVersion}}"],
                capture_output=True, text=True, timeout=20,
            )
        except (OSError, subprocess.TimeoutExpired):
            continue
        if result.returncode == 0:
            _docker_prefix = prefix
            return prefix
    raise DeployError("docker daemon is not reachable")


def _run(
    command: list[str],
    log: Callable[[str], None],
    *,
    timeout: int = 900,
    check: bool = True,
) -> subprocess.CompletedProcess:
    log("$ " + " ".join(command))
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        raise DeployError(f"command timed out after {timeout}s: {' '.join(command)}") from exc
    for stream in (result.stdout, result.stderr):
        for line in (stream or "").splitlines():
            if line.strip():
                log("  " + line.rstrip())
    if check and result.returncode != 0:
        raise DeployError(
            f"command failed ({result.returncode}): {' '.join(command)}\n"
            f"{(result.stderr or result.stdout or '').strip()[:800]}"
        )
    return result


# --------------------------------------------------------------------------- web


def build_web(version: str, log: Callable[[str], None]) -> dict[str, Any]:
    source = config.WEB_SOURCE_DIR
    if not (source / "index.html").exists():
        raise DeployError(f"web source missing index.html in {source}")

    target = config.ARTIFACTS_DIR / "web" / version
    staging = target.with_name(target.name + ".staging")
    if staging.exists():
        shutil.rmtree(staging)
    staging.mkdir(parents=True)
    log(f"assembling web artifact from {source.relative_to(config.REPO_ROOT)}")
    shutil.copytree(source, staging, dirs_exist_ok=True)

    build = {
        "version": version,
        "buildId": datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S"),
        "builtAt": _utc(),
        "apiBase": f"{config.PUBLIC_BASE_URL}/api/v1",
        "siteUrl": config.site_url(),
        "target": "web",
    }
    (staging / "build.json").write_text(json.dumps(build, indent=2) + "\n", encoding="utf-8")

    index = (staging / "index.html").read_text(encoding="utf-8")
    parsed_api = urllib.parse.urlsplit(build["apiBase"])
    api_origin = (
        f"{parsed_api.scheme}://{parsed_api.netloc}"
        if parsed_api.scheme and parsed_api.netloc
        else "'self'"
    )
    (staging / "index.html").write_text(
        index.replace("__BUILD_VERSION__", version)
        .replace("__BUILD_ID__", build["buildId"])
        .replace("__SITE_URL__", build["siteUrl"])
        .replace("__API_ORIGIN__", api_origin),
        encoding="utf-8",
    )

    required = [
        "index.html",
        "assets/app.css",
        "assets/app.js",
        "assets/icon-32.png",
        "manifest.webmanifest",
        "sw.js",
    ]
    missing = [name for name in required if not (staging / name).exists()]
    if missing:
        shutil.rmtree(staging, ignore_errors=True)
        raise DeployError(f"web artifact incomplete, missing: {', '.join(missing)}")

    pages = sum(1 for _ in staging.rglob("*.html"))
    assets = sum(1 for _ in staging.rglob("*") if _.is_file())
    log(f"validated {pages} page(s) and {assets} file(s)")

    if target.exists():
        shutil.rmtree(target)
    staging.rename(target)

    manifest = {
        **build,
        "files": assets,
        "digest": _tree_digest(target),
        "sizeBytes": sum(p.stat().st_size for p in target.rglob("*") if p.is_file()),
    }
    (target / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    log(f"web artifact ready: {target.relative_to(config.REPO_ROOT)} ({manifest['sizeBytes']} bytes)")
    log(f"tree digest {manifest['digest']}")
    return {
        "artifact_path": str(target),
        "checksum": manifest["digest"],
        "size_bytes": manifest["sizeBytes"],
        "public_url": config.site_url(),
        "detail": f"{assets} files, build {build['buildId']}",
    }


# ----------------------------------------------------------------------- android


def _expected_apk_digest(version: str) -> str | None:
    sums = config.DIST_DIR / "SHA256SUMS"
    if not sums.exists():
        return None
    for line in sums.read_text(encoding="utf-8").splitlines():
        parts = line.split()
        if len(parts) == 2 and parts[1].lstrip("*") == f"TempMailPro-{version}.apk":
            return parts[0]
    return None


def build_android(version: str, log: Callable[[str], None]) -> dict[str, Any]:
    version = config.latest_apk_version() if version in ("latest", "", None) else version
    source = config.apk_path(version)
    if not source.exists():
        available = ", ".join(config.apk_versions()) or "none"
        raise DeployError(f"APK {source.name} not found in dist/ (available: {available})")

    log(f"selected signed package {source.name} ({source.stat().st_size} bytes)")
    digest = _sha256(source)
    log(f"sha256 {digest}")
    expected = _expected_apk_digest(version)
    if expected:
        if expected != digest:
            raise DeployError(f"checksum mismatch for {source.name}: expected {expected}")
        log("checksum matches dist/SHA256SUMS")
    else:
        log("no checksum entry in dist/SHA256SUMS; recording the computed digest")

    with zipfile.ZipFile(source) as archive:
        names = set(archive.namelist())
        for required in ("AndroidManifest.xml", "classes.dex", "resources.arsc"):
            if required not in names:
                raise DeployError(f"{source.name} is not a valid APK: {required} missing")
        log(f"package structure verified ({len(names)} entries)")

    target = config.ARTIFACTS_DIR / "android" / version
    target.mkdir(parents=True, exist_ok=True)
    published = target / source.name
    shutil.copy2(source, published)
    if _sha256(published) != digest:
        raise DeployError("copy verification failed")

    public_url = f"{config.PUBLIC_BASE_URL}/downloads/android/{source.name}"
    manifest = {
        "version": version,
        "publishedAt": _utc(),
        "sha256": digest,
        "sizeBytes": source.stat().st_size,
        "apkUrl": public_url,
        "package": "com.bhnsoftech.tempmailpro",
    }
    (target / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    log(f"APK published at {public_url}")
    return {
        "artifact_path": str(published),
        "checksum": digest,
        "size_bytes": source.stat().st_size,
        "public_url": public_url,
        "detail": f"signed APK {version}, structure verified",
    }


# ----------------------------------------------------------------------- backend


def _http_ok(url: str, timeout: float = 5.0) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=timeout) as response:
            return 200 <= response.status < 400
    except (urllib.error.URLError, OSError):
        return False


def backend_env() -> dict[str, str]:
    raw = db.get_setting("backend_env", "{}") or "{}"
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return {}
    return {str(k): str(v) for k, v in data.items()} if isinstance(data, dict) else {}


def deploy_backend(version: str, log: Callable[[str], None]) -> dict[str, Any]:
    if config.BACKEND_MANAGED_EXTERNALLY:
        raise DeployError(
            "الخدمة الخلفية تُدار بواسطة Docker Compose. حدّث خدمة backend عبر "
            "`docker compose pull backend && docker compose up -d backend`."
        )
    docker = docker_prefix()
    image = db.get_setting("backend_image", config.BACKEND_IMAGE) or config.BACKEND_IMAGE
    if version not in ("latest", "", None) and ":" in image:
        image = f"{image.rsplit(':', 1)[0]}:{version}"
    name = config.BACKEND_CONTAINER
    host_port = config.BACKEND_HOST_PORT

    log(f"deploying backend image {image} as container {name} on port {host_port}")
    _run(docker + ["pull", image], log, timeout=900)

    _run(docker + ["rm", "-f", name], log, check=False)
    environment = backend_env()
    log(f"environment variables: {', '.join(sorted(environment)) or 'none'}")

    command = docker + [
        "run", "-d", "--name", name, "--restart", "unless-stopped",
        "-p", f"{host_port}:80",
        "--label", "com.tempmailpro.managed=platform",
        "--label", f"com.tempmailpro.version={version or 'latest'}",
    ]
    for key, value in environment.items():
        command += ["-e", f"{key}={value}"]
    command.append(image)
    _run(command, log, timeout=120)

    log("waiting for the container health check")
    healthy = False
    for attempt in range(30):
        time.sleep(2)
        state = _run(
            docker + ["inspect", "--format", "{{.State.Status}} {{if .State.Health}}{{.State.Health.Status}}{{end}}", name],
            lambda _line: None, timeout=30, check=False,
        )
        status = (state.stdout or "").strip()
        if attempt % 5 == 0:
            log(f"  state: {status or 'unknown'}")
        if status.startswith("running healthy"):
            healthy = True
            break
        if status.startswith("exited") or status.startswith("dead"):
            logs = _run(docker + ["logs", "--tail", "60", name], lambda _line: None, check=False)
            raise DeployError(f"container exited during startup\n{(logs.stdout or '')[-800:]}")

    probe = _http_ok(f"http://127.0.0.1:{host_port}/healthz")
    if not probe:
        raise DeployError("container is up but /healthz did not answer")
    log("health probe /healthz answered 200")

    image_info = _run(
        docker + ["image", "inspect", "--format", "{{index .RepoDigests 0}}", image],
        lambda _line: None, check=False,
    )
    digest = (image_info.stdout or "").strip() or None
    log(f"image digest {digest or 'unknown'}")
    if not healthy:
        log("warning: health status was not reported; HTTP probe succeeded")

    return {
        "artifact_path": image,
        "checksum": digest,
        "size_bytes": None,
        "public_url": config.BACKEND_PUBLIC_URL,
        "detail": f"container {name} on host port {host_port}",
    }


def container_status() -> dict[str, Any]:
    info: dict[str, Any] = {
        "container": config.BACKEND_CONTAINER,
        "hostPort": config.BACKEND_HOST_PORT,
        "publicUrl": config.BACKEND_PUBLIC_URL,
        "image": db.get_setting("backend_image", config.BACKEND_IMAGE),
        "running": False,
    }
    if config.BACKEND_MANAGED_EXTERNALLY:
        base = config.BACKEND_INTERNAL_URL or config.BACKEND_PUBLIC_URL
        healthy = _http_ok(f"{base}/healthz")
        info.update(
            running=healthy,
            status="running" if healthy else "unavailable",
            health="healthy" if healthy else "unhealthy",
            detail="managed by Docker Compose",
        )
        return info
    try:
        docker = docker_prefix()
    except DeployError as exc:
        info["error"] = str(exc)
        return info
    result = _run(
        docker + ["inspect", "--format", "{{json .State}}", config.BACKEND_CONTAINER],
        lambda _line: None, timeout=30, check=False,
    )
    if result.returncode != 0:
        info["error"] = "container not created yet"
        return info
    try:
        state = json.loads(result.stdout)
    except json.JSONDecodeError:
        info["error"] = "unreadable container state"
        return info
    info.update(
        status=state.get("Status"),
        running=bool(state.get("Running")),
        startedAt=state.get("StartedAt"),
        restartCount=state.get("RestartCount"),
        health=(state.get("Health") or {}).get("Status"),
    )
    return info


def container_logs(tail: int = 200) -> str:
    if config.BACKEND_MANAGED_EXTERNALLY:
        return (
            "الخدمة الخلفية تُدار بواسطة Docker Compose.\n"
            "اعرض السجلات بالأمر: docker compose logs --tail=200 backend"
        )
    try:
        docker = docker_prefix()
    except DeployError as exc:
        return str(exc)
    result = _run(
        docker + ["logs", "--tail", str(tail), config.BACKEND_CONTAINER],
        lambda _line: None, timeout=30, check=False,
    )
    return (result.stdout or "") + (result.stderr or "")


# -------------------------------------------------------------------------- main


def _version_for(target: str, requested: str | None) -> str:
    if requested:
        return requested
    if target == "web":
        return db.get_setting("web_version", config.DEFAULT_WEB_VERSION) or config.DEFAULT_WEB_VERSION
    if target == "android":
        return db.get_setting("android_version", config.latest_apk_version()) or config.latest_apk_version()
    if target == "backend":
        image = db.get_setting("backend_image", config.BACKEND_IMAGE) or config.BACKEND_IMAGE
        return image.rsplit(":", 1)[-1] if ":" in image else "latest"
    raise DeployError(f"unknown target: {target}")


def deploy(deployment_id: int, target: str, requested_version: str | None = None) -> None:
    log = _writer(deployment_id)
    version = _version_for(target, requested_version)
    db.update_deployment(deployment_id, status="running", stage="starting", version=version)
    log(f"=== {target} deployment #{deployment_id} (version {version}) started at {_utc()} ===")
    try:
        if target == "web":
            db.update_deployment(deployment_id, stage="building")
            result = build_web(version, log)
            db.set_setting("web_version", version)
            db.set_setting("active_web_version", version)
        elif target == "android":
            db.update_deployment(deployment_id, stage="packaging")
            result = build_android(version, log)
            db.set_setting("android_version", version)
            db.set_setting("active_android_version", version)
        elif target == "backend":
            db.update_deployment(deployment_id, stage="starting-container")
            result = deploy_backend(version, log)
            db.set_setting("backend_version", version)
        else:
            raise DeployError(f"unknown target: {target}")

        db.update_deployment(
            deployment_id,
            status="success",
            stage="published",
            finished_at=_utc(),
            version=version,
            **result,
        )
        log(f"=== {target} deployment #{deployment_id} succeeded: {result['public_url']} ===")
    except Exception as exc:  # noqa: BLE001 - every failure must be recorded, not raised
        message = str(exc)
        db.update_deployment(
            deployment_id,
            status="failed",
            stage="failed",
            finished_at=_utc(),
            detail=message[:900],
        )
        log(f"!!! {target} deployment #{deployment_id} failed: {message}")
        raise
