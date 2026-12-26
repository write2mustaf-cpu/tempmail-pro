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
import re
import shlex
import shutil
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from datetime import datetime, timezone
from typing import Any, Callable

import httpx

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


def _android_version_code(version: str, log: Callable[[str], None]) -> int:
    notes = config.UPDATES_DIR / f"{version}.json"
    if notes.exists():
        try:
            code = int(json.loads(notes.read_text(encoding="utf-8")).get("versionCode") or 0)
        except (ValueError, TypeError, json.JSONDecodeError) as exc:
            raise DeployError(f"invalid versionCode in {notes}: {exc}") from exc
        if code > 0:
            return code
    build_file = config.BUILD_REPO_DIR / "app" / "build.gradle"
    if build_file.exists():
        match = re.search(r"versionCode\s+(\d+)", build_file.read_text(encoding="utf-8"))
        if match:
            log(f"no updates/{version}.json; reusing versionCode {match.group(1)}")
            return int(match.group(1))
    raise DeployError(
        f"add updates/{version}.json with a versionCode before building Android {version}"
    )


def _android_build_available(log: Callable[[str], None]) -> bool:
    if not config.ANDROID_BUILD_ENABLED:
        log("Android source builds are disabled (ANDROID_BUILD_ENABLED=0)")
        return False
    source = config.BUILD_REPO_DIR / "app" / "build.gradle"
    if not source.is_file():
        log(f"Android source not mounted at {source}; falling back to a published APK")
        return False
    keystore = config.BUILD_REPO_DIR / config.ANDROID_KEYSTORE
    if not keystore.is_file():
        log(f"release keystore missing at {keystore}; falling back to a published APK")
        return False
    if not str(config.HOST_ANDROID_SDK):
        log("Android SDK path is not configured; falling back to a published APK")
        return False
    return True


def _build_android_from_source(version: str, log: Callable[[str], None]) -> pathlib.Path | None:
    if not _android_build_available(log):
        return None
    version_code = _android_version_code(version, log)
    mail_api = f"{config.PUBLIC_BASE_URL}/api/v1/mail"
    command = " ".join(
        [
            "cd /workspace && ./gradlew :app:clean :app:assembleRelease --no-daemon --stacktrace",
            f"-PappVersionCode={version_code}",
            f"-PappVersionName={shlex.quote(version)}",
            f"-PsecurityCertSha256={config.ANDROID_CERT_SHA256}",
            f"-PmailApiBase={shlex.quote(mail_api)}",
            "&& APKSIGNER=$(ls -d /opt/android-sdk/build-tools/*/apksigner | sort -V | tail -1)",
            "&& \"$APKSIGNER\" verify --print-certs app/build/outputs/apk/release/app-release.apk",
        ]
    )
    name = "tempmail-pro-android-builder"
    api = DockerAPI()
    try:
        log(f"building Android {version} (versionCode {version_code}) from source")
        api.pull(config.ANDROID_BUILDER_IMAGE, log)
        api.remove(name)
        body = {
            "Image": config.ANDROID_BUILDER_IMAGE,
            "Cmd": ["bash", "-lc", command],
            "WorkingDir": "/workspace",
            "User": config.ANDROID_BUILD_USER,
            "Env": [
                "HOME=/tmp",
                "GRADLE_USER_HOME=/tmp/gradle",
                "ANDROID_HOME=/opt/android-sdk",
                "ANDROID_SDK_ROOT=/opt/android-sdk",
                f"KS_PASS={config.ANDROID_KEYSTORE_PASSWORD}",
                f"KS_ALIAS={config.ANDROID_KEY_ALIAS}",
            ],
            "HostConfig": {
                "Binds": [
                    f"{config.HOST_REPO_ROOT}:/workspace",
                    f"{config.HOST_ANDROID_SDK}:/opt/android-sdk:ro",
                    f"{config.HOST_ANDROID_GRADLE_HOME}:/tmp/gradle",
                ],
                "AutoRemove": False,
                "NetworkMode": "bridge",
            },
        }
        api.create(name, body)
        api.start(name)
        log(f"builder container {name} started")

        deadline = time.time() + config.ANDROID_BUILD_TIMEOUT
        seen = 0
        state: dict[str, Any] = {}
        while time.time() < deadline:
            time.sleep(3)
            current = api.inspect_container(name) or {}
            state = current.get("State") or {}
            output = api.logs(name, 400)
            lines = output.splitlines()
            if len(lines) > seen:
                for line in lines[seen:]:
                    log("  " + line.rstrip())
                seen = len(lines)
            status = str(state.get("Status") or "")
            if status in {"exited", "dead"}:
                exit_code = int(state.get("ExitCode") or 0)
                if exit_code != 0:
                    raise DeployError(f"Gradle build failed with exit code {exit_code}")
                break
            if status == "created":
                log("  waiting for the builder container to start")
        else:
            raise DeployError(f"Android build timed out after {config.ANDROID_BUILD_TIMEOUT}s")
        if state.get("Status") not in {"exited", "dead"}:
            raise DeployError("builder container did not finish")
    finally:
        try:
            api.remove(name)
        except DeployError:
            pass
        api.close()

    built = config.BUILD_REPO_DIR / "app" / "build" / "outputs" / "apk" / "release" / "app-release.apk"
    if not built.is_file():
        raise DeployError(f"Gradle finished but {built} was not produced")
    destination = config.apk_path(version)
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(built, destination)
    log(f"signed APK copied to {destination.name} ({destination.stat().st_size} bytes)")
    return destination


def _find_apksigner() -> str | None:
    if config.ANDROID_APKSIGNER:
        return config.ANDROID_APKSIGNER
    build_tools = config.HOST_ANDROID_SDK / "build-tools"
    candidates = sorted(
        (path / "apksigner" for path in build_tools.glob("*") if (path / "apksigner").is_file()),
        key=lambda path: path.parent.name,
        reverse=True,
    )
    return str(candidates[0]) if candidates else shutil.which("apksigner")


def _normalize_cert_fingerprint(value: str) -> str:
    return re.sub(r"[^0-9a-f]", "", value.lower())


def _signer_fingerprint(output: str) -> str | None:
    match = re.search(r"Signer #1 certificate SHA-256 digest:\s*([0-9a-fA-F:]+)", output)
    return _normalize_cert_fingerprint(match.group(1)) if match else None


def _verify_apk_signature(
    apk: pathlib.Path, expected: str, log: Callable[[str], None]
) -> None:
    signer = _find_apksigner()
    if not signer:
        raise DeployError("apksigner not found; cannot verify the APK signature")
    result = subprocess.run(
        [signer, "verify", "--print-certs", str(apk)],
        capture_output=True,
        text=True,
        timeout=120,
    )
    if result.returncode != 0:
        detail = (result.stderr or result.stdout).strip().splitlines()
        message = detail[-1] if detail else "apksigner error"
        raise DeployError(f"APK signature verification failed: {message}")
    actual = _signer_fingerprint(result.stdout)
    if actual is None:
        raise DeployError("apksigner did not report a signer certificate")
    expected = _normalize_cert_fingerprint(expected)
    if actual != expected:
        raise DeployError(
            f"APK signer mismatch: expected {expected[:16]}…, got {actual[:16]}…"
        )
    log(f"signature verified: {actual}")


def build_android(version: str, log: Callable[[str], None]) -> dict[str, Any]:
    version = config.latest_apk_version() if version in ("latest", "", None) else version
    source = config.apk_path(version)
    if not source.exists() or version == config.DEFAULT_ANDROID_VERSION:
        built = _build_android_from_source(version, log)
        if built is not None:
            source = built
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

    if config.ANDROID_CERT_SHA256:
        _verify_apk_signature(source, config.ANDROID_CERT_SHA256, log)
    else:
        log("ANDROID_CERT_SHA256 is empty; signature verification skipped")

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


class DockerAPI:
    """Minimal Docker Engine client over the Unix socket.

    The platform runs inside Compose but still owns the backend container. The
    socket is mounted read-write and access is restricted to platform admins by
    the API token, so the dashboard can pull and recreate the backend without a
    Docker CLI inside the image.
    """

    def __init__(self) -> None:
        self.client = httpx.Client(
            transport=httpx.HTTPTransport(uds=config.BACKEND_DOCKER_SOCKET),
            base_url="http://docker",
            timeout=httpx.Timeout(60.0, connect=10.0),
        )

    def close(self) -> None:
        self.client.close()

    def _request(
        self,
        method: str,
        path: str,
        *,
        ok_statuses: tuple[int, ...] = (),
        **kwargs: Any,
    ) -> httpx.Response:
        try:
            response = self.client.request(method, path, **kwargs)
        except (httpx.HTTPError, OSError) as exc:
            raise DeployError(
                f"cannot reach Docker at {config.BACKEND_DOCKER_SOCKET}: {exc}"
            ) from exc
        if response.status_code >= 400 and response.status_code not in ok_statuses:
            try:
                detail = response.json().get("message")
            except (ValueError, AttributeError):
                detail = response.text[:500]
            raise DeployError(
                f"Docker API {method} {path} failed ({response.status_code}): {detail}"
            )
        return response

    def inspect_container(self, name: str) -> dict[str, Any] | None:
        path = f"/containers/{urllib.parse.quote(name, safe='')}/json"
        response = self._request("GET", path, ok_statuses=(404,))
        return None if response.status_code == 404 else response.json()

    def pull(self, image: str, log: Callable[[str], None]) -> None:
        if "@" in image:
            repository, tag = image.split("@", 1)
            params = {"fromImage": repository}
        else:
            tail = image.rsplit("/", 1)[-1]
            if ":" in tail:
                repository, tag = image.rsplit(":", 1)
            else:
                repository, tag = image, "latest"
            params = {"fromImage": repository, "tag": tag}
        log(f"pulling image {repository}:{tag}")
        last = ""
        try:
            with self.client.stream("POST", "/images/create", params=params) as response:
                if response.status_code >= 400:
                    detail = response.read().decode("utf-8", "replace")[:500]
                    raise DeployError(
                        f"Docker pull failed ({response.status_code}): {detail}"
                    )
                for raw in response.iter_lines():
                    if not raw:
                        continue
                    try:
                        event = json.loads(raw)
                    except ValueError:
                        continue
                    status = str(event.get("status") or "").strip()
                    progress = str(event.get("progress") or "").strip()
                    line = f"{status} {progress}".strip()
                    if line and line != last:
                        log("  " + line)
                        last = line
        except (httpx.HTTPError, OSError) as exc:
            raise DeployError(f"cannot pull {image}: {exc}") from exc
        log("image pull complete")

    def stop(self, name: str, timeout: int = 10) -> None:
        self._request(
            "POST",
            f"/containers/{urllib.parse.quote(name, safe='')}/stop",
            ok_statuses=(204, 304, 404),
            params={"t": str(timeout)},
        )

    def remove(self, name: str) -> None:
        self._request(
            "DELETE",
            f"/containers/{urllib.parse.quote(name, safe='')}",
            ok_statuses=(204, 404),
            params={"force": "1", "v": "0"},
        )

    def create(self, name: str, body: dict[str, Any]) -> str:
        response = self._request(
            "POST", "/containers/create", params={"name": name}, json=body
        )
        payload = response.json()
        container_id = payload.get("Id")
        if not container_id:
            raise DeployError(f"Docker did not return a container id: {payload}")
        return str(container_id)

    def start(self, name: str) -> None:
        self._request(
            "POST",
            f"/containers/{urllib.parse.quote(name, safe='')}/start",
            ok_statuses=(204, 304),
        )

    def logs(self, name: str, tail: int = 200) -> str:
        response = self._request(
            "GET",
            f"/containers/{urllib.parse.quote(name, safe='')}/logs",
            params={"stdout": "1", "stderr": "1", "tail": str(tail)},
        )
        data = response.content
        if not data:
            return ""
        output = bytearray()
        index = 0
        while index + 8 <= len(data):
            frame_type = data[index]
            size = int.from_bytes(data[index + 4:index + 8], "big")
            if frame_type not in (0, 1, 2) or size > len(data) - index - 8:
                output = bytearray(data)
                break
            output.extend(data[index + 8:index + 8 + size])
            index += 8 + size
        else:
            if index < len(data):
                output.extend(data[index:])
        return output.decode("utf-8", "replace")

    def image_digest(self, image: str) -> str | None:
        try:
            response = self._request(
                "GET", f"/images/{urllib.parse.quote(image, safe='')}/json"
            )
        except DeployError:
            return None
        payload = response.json()
        digests = payload.get("RepoDigests") or []
        return str(digests[0]) if digests else None


def _backend_probe_url() -> str:
    if config.BACKEND_INTERNAL_URL:
        return f"{config.BACKEND_INTERNAL_URL}/healthz"
    return f"http://127.0.0.1:{config.BACKEND_HOST_PORT}/healthz"


_DEFAULT_DOCKER_NETWORKS = {"bridge", "host", "none", "default"}


def _network_scoped_aliases(
    network_name: str, existing: list[str], *wanted: str
) -> list[str]:
    if network_name.strip().lower() in _DEFAULT_DOCKER_NETWORKS:
        return []
    aliases = list(existing)
    for alias in wanted:
        if alias not in aliases:
            aliases.append(alias)
    return aliases


def _restore_backend(
    api: DockerAPI,
    name: str,
    old_config: dict[str, Any],
    old_host: dict[str, Any],
    log: Callable[[str], None],
) -> None:
    try:
        if api.inspect_container(name) is not None:
            api.remove(name)
        host = dict(old_host)
        host["RestartPolicy"] = {"Name": "always", "MaximumRetryCount": 0}
        body: dict[str, Any] = {
            "Image": old_config.get("Image"),
            "Env": list(old_config.get("Env") or []),
            "Labels": dict(old_config.get("Labels") or {}),
            "ExposedPorts": dict(old_config.get("ExposedPorts") or {"80/tcp": {}}),
            "HostConfig": host,
        }
        api.create(name, body)
        api.start(name)
        log("previous backend container restored after the failed replacement")
    except Exception as exc:  # pragma: no cover - last-resort recovery path
        log(f"WARNING: could not restore the previous backend: {exc}")


def _deploy_backend_external(version: str, log: Callable[[str], None]) -> dict[str, Any]:
    api = DockerAPI()
    try:
        old = api.inspect_container(config.BACKEND_CONTAINER)
        if old is None:
            raise DeployError(
                f"container {config.BACKEND_CONTAINER} does not exist; start the Compose "
                "backend once before using the dashboard deploy button"
            )
        old_config = old.get("Config") or {}
        old_host = old.get("HostConfig") or {}
        networks = (old.get("NetworkSettings") or {}).get("Networks") or {}
        network_name = next(iter(networks), None)
        if not network_name:
            raise DeployError("backend container is not attached to a Docker network")
        aliases = _network_scoped_aliases(
            network_name,
            list((networks.get(network_name) or {}).get("Aliases") or []),
            config.BACKEND_CONTAINER,
            "backend",
        )

        environment: dict[str, str] = {}
        for item in old_config.get("Env") or []:
            if "=" in item:
                key, value = item.split("=", 1)
                environment[key] = value
        environment.update(backend_env())
        labels = dict(old_config.get("Labels") or {})
        labels.update(
            {
                "com.tempmailpro.managed": "platform",
                "com.tempmailpro.version": version or "latest",
            }
        )
        port_bindings = old_host.get("PortBindings") or {
            "80/tcp": [{"HostIp": "", "HostPort": str(config.BACKEND_HOST_PORT)}]
        }
        exposed = old_config.get("ExposedPorts") or {"80/tcp": {}}
        restart = old_host.get("RestartPolicy") or {
            "Name": "unless-stopped",
            "MaximumRetryCount": 0,
        }

        image = db.get_setting("backend_image", config.BACKEND_IMAGE) or config.BACKEND_IMAGE
        if version not in ("latest", "", None) and ":" in image:
            image = f"{image.rsplit(':', 1)[0]}:{version}"
        log(f"deploying backend image {image} as container {config.BACKEND_CONTAINER}")
        api.pull(image, log)

        log("stopping and replacing the existing backend container")
        api.stop(config.BACKEND_CONTAINER)
        api.remove(config.BACKEND_CONTAINER)

        body: dict[str, Any] = {
            "Image": image,
            "Env": [f"{key}={value}" for key, value in sorted(environment.items())],
            "Labels": labels,
            "ExposedPorts": exposed,
            "HostConfig": {
                "PortBindings": port_bindings,
                "RestartPolicy": restart,
                "NetworkMode": old_host.get("NetworkMode") or network_name,
                "AutoRemove": False,
            },
        }
        if aliases:
            body["NetworkingConfig"] = {
                "EndpointsConfig": {network_name: {"Aliases": aliases}}
            }
        try:
            api.create(config.BACKEND_CONTAINER, body)
            api.start(config.BACKEND_CONTAINER)
            log(f"container started on network {network_name}")

            healthy = False
            for attempt in range(30):
                time.sleep(2)
                current = api.inspect_container(config.BACKEND_CONTAINER) or {}
                state = current.get("State") or {}
                status = str(state.get("Status") or "")
                health = str((state.get("Health") or {}).get("Status") or "")
                if attempt % 5 == 0:
                    log(f"  state: {status} {health}".strip())
                if status == "running" and health == "healthy":
                    healthy = True
                    break
                if status in {"exited", "dead"}:
                    raise DeployError(
                        "backend container exited during startup\n"
                        + api.logs(config.BACKEND_CONTAINER, 60)[-1200:]
                    )

            probe_url = _backend_probe_url()
            if not _http_ok(probe_url):
                raise DeployError(f"backend health probe failed: {probe_url}")
            log(f"health probe answered 200: {probe_url}")
            digest = api.image_digest(image)
            log(f"image digest {digest or 'unknown'}")
            if not healthy:
                log("warning: health status was not reported; HTTP probe succeeded")

            return {
                "artifact_path": image,
                "checksum": digest,
                "size_bytes": None,
                "public_url": config.BACKEND_PUBLIC_URL,
                "detail": f"container {config.BACKEND_CONTAINER} on Docker network {network_name}",
            }
        except Exception:
            log("replacement failed; restoring the previous backend container")
            _restore_backend(
                api,
                config.BACKEND_CONTAINER,
                old_config,
                old_host,
                log,
            )
            raise
    finally:
        api.close()


def backend_env() -> dict[str, str]:
    raw = db.get_setting("backend_env", "{}") or "{}"
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return {}
    return {str(k): str(v) for k, v in data.items()} if isinstance(data, dict) else {}


def deploy_backend(version: str, log: Callable[[str], None]) -> dict[str, Any]:
    if config.BACKEND_MANAGED_EXTERNALLY:
        return _deploy_backend_external(version, log)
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
            detail="managed through the platform Docker socket",
        )
        try:
            api = DockerAPI()
            try:
                current = api.inspect_container(config.BACKEND_CONTAINER)
            finally:
                api.close()
            if current:
                state = current.get("State") or {}
                info.update(
                    status=state.get("Status") or info.get("status"),
                    running=bool(state.get("Running")),
                    startedAt=state.get("StartedAt"),
                    restartCount=state.get("RestartCount"),
                    health=(state.get("Health") or {}).get("Status") or info.get("health"),
                    image=(current.get("Config") or {}).get("Image") or info.get("image"),
                    containerId=(current.get("Id") or "")[:12],
                )
        except DeployError as exc:
            info["dockerError"] = str(exc)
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
        try:
            api = DockerAPI()
            try:
                return api.logs(config.BACKEND_CONTAINER, tail)
            finally:
                api.close()
        except DeployError as exc:
            return (
                "تعذّر قراءة سجلات Docker من المنصة.\n"
                f"{exc}\n"
                "اعرض السجلات على المضيف بالأمر: docker compose logs --tail=200 backend"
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
