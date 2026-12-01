from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import shutil
import ssl
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
import zipfile

from PyQt6.QtCore import QThread, pyqtSignal

from theme import APP_NAME, APP_VERSION, BASE_DIR, GITHUB_REPO

PROTECTED_NAMES = {
    "market.db",
    "images",
    "product_images",
    ".venv",
    "venv",
    ".git",
    "__pycache__",
}

PROTECTED_SUFFIXES = {".db", ".db-wal", ".db-shm", ".sqlite", ".sqlite3"}


@dataclass
class UpdateInfo:
    version: str
    tag_name: str
    title: str
    release_notes: str
    html_url: str
    download_url: str
    download_kind: str
    asset_name: str = ""
    published_at: str = ""


def get_current_version():
    """Returns the active app version (can be overridden via env var for testing)."""
    override = os.environ.get("STOCKVAULT_CURRENT_VERSION", "").strip()
    return override if override else APP_VERSION


def normalize_version(version_str):
    cleaned = str(version_str or "").strip()
    if cleaned.lower().startswith("v"):
        cleaned = cleaned[1:]
    return cleaned


def parse_version(version_str):
    """Parses semver strings like 'v1.2.3' or '1.2.3-beta.1' into comparable tuples."""
    cleaned = normalize_version(version_str)
    match = re.match(r"^(\d+(?:\.\d+)*)(?:-([0-9A-Za-z.-]+))?", cleaned)
    if not match:
        return ((), 0, ())
    nums = tuple(int(part) for part in match.group(1).split("."))
    prerelease = match.group(2)
    if not prerelease:
        # Final release ranks higher than pre-release of same numeric version
        return (nums, 1, ())
    pre_parts = tuple(
        (0, int(p)) if p.isdigit() else (1, p.lower())
        for p in prerelease.split(".")
    )
    return (nums, 0, pre_parts)


def is_newer_version(latest_version, current_version):
    latest_nums, latest_final, latest_pre = parse_version(latest_version)
    curr_nums, curr_final, curr_pre = parse_version(current_version)
    if not latest_nums:
        return False
    if not curr_nums:
        return True
    max_len = max(len(latest_nums), len(curr_nums))
    l_pad = latest_nums + (0,) * (max_len - len(latest_nums))
    c_pad = curr_nums + (0,) * (max_len - len(curr_nums))
    return (l_pad, latest_final, latest_pre) > (c_pad, curr_final, curr_pre)


def _build_ssl_context():
    try:
        import certifi  # type: ignore

        return ssl.create_default_context(cafile=certifi.where())
    except Exception:
        return ssl.create_default_context()


def _http_get_json(url, timeout=10):
    req = urllib.request.Request(
        url,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": f"{APP_NAME}/{get_current_version()}",
        },
    )
    ctx = _build_ssl_context() if url.lower().startswith("https://") else None
    with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
        data = resp.read().decode("utf-8", errors="replace")
    return json.loads(data)


def _select_download_target(release_data):
    """Selects the best download URL and package kind for the current platform/runtime."""
    assets = release_data.get("assets") or []
    zipball_url = release_data.get("zipball_url") or ""
    frozen = getattr(sys, "frozen", False)

    if frozen and sys.platform == "win32":
        exe_assets = [
            a for a in assets if str(a.get("name", "")).lower().endswith(".exe")
        ]
        if exe_assets:
            # Prefer asset containing app name
            chosen = next(
                (a for a in exe_assets if APP_NAME.lower() in a["name"].lower()),
                exe_assets[0],
            )
            return chosen["browser_download_url"], "windows_exe", chosen["name"]
        if zipball_url:
            return zipball_url, "windows_exe_zip", "source.zip"

    if frozen and sys.platform == "darwin":
        dmg_assets = [
            a for a in assets if str(a.get("name", "")).lower().endswith(".dmg")
        ]
        if dmg_assets:
            chosen = next(
                (a for a in dmg_assets if APP_NAME.lower() in a["name"].lower()),
                dmg_assets[0],
            )
            return chosen["browser_download_url"], "macos_dmg", chosen["name"]
        mac_zips = [
            a
            for a in assets
            if str(a.get("name", "")).lower().endswith(".zip")
            and any(k in a["name"].lower() for k in ("mac", "darwin", "osx", "app"))
        ]
        if mac_zips:
            chosen = mac_zips[0]
            return chosen["browser_download_url"], "macos_zip", chosen["name"]
        if zipball_url:
            return zipball_url, "macos_dmg_zip", "source.zip"

    # Running from Python source (Linux / macOS / Windows source mode)
    if zipball_url:
        return zipball_url, "source_zip", "source.zip"

    # Fallback: check for any .zip asset
    zip_assets = [
        a for a in assets if str(a.get("name", "")).lower().endswith(".zip")
    ]
    if zip_assets:
        chosen = zip_assets[0]
        return chosen["browser_download_url"], "source_zip", chosen["name"]

    return "", "", ""


def _build_update_info_from_release(data):
    tag_name = str(data.get("tag_name") or "").strip()
    version = normalize_version(tag_name)
    if not version:
        return None
    download_url, download_kind, asset_name = _select_download_target(data)
    if not download_url:
        return None
    title = str(data.get("name") or "").strip() or f"{APP_NAME} v{version}"
    body = str(data.get("body") or "").strip()
    html_url = str(data.get("html_url") or "").strip()
    published_at = str(data.get("published_at") or "").strip()
    return UpdateInfo(
        version=version,
        tag_name=tag_name,
        title=title,
        release_notes=body,
        html_url=html_url,
        download_url=download_url,
        download_kind=download_kind,
        asset_name=asset_name,
        published_at=published_at,
    )


def check_for_updates(repo=GITHUB_REPO, current_version=None, timeout=10):
    """Checks GitHub Releases (with tag fallback) for a newer StockVault version.

    Returns:
        UpdateInfo if a newer version is available, otherwise None.
    Raises:
        RuntimeError with a user-friendly message on network/API failure.
    """
    curr = normalize_version(current_version or get_current_version())
    custom_api_url = os.environ.get("STOCKVAULT_UPDATE_API_URL", "").strip()
    latest_url = (
        custom_api_url
        if custom_api_url
        else f"https://api.github.com/repos/{repo}/releases/latest"
    )

    release_data = None
    try:
        release_data = _http_get_json(latest_url, timeout=timeout)
    except urllib.error.HTTPError as exc:
        if exc.code == 404 and not custom_api_url:
            # No formal GitHub Release yet; fall back to checking repository tags
            tags_url = f"https://api.github.com/repos/{repo}/tags"
            try:
                tags = _http_get_json(tags_url, timeout=timeout)
            except Exception as tag_exc:
                raise RuntimeError(f"Could not check GitHub tags: {tag_exc}") from tag_exc
            if not isinstance(tags, list) or not tags:
                return None
            valid_tags = [
                t for t in tags if parse_version(t.get("name", ""))[0]
            ]
            if not valid_tags:
                return None
            best_tag = max(valid_tags, key=lambda t: parse_version(t["name"]))
            tag_name = best_tag["name"]
            release_data = {
                "tag_name": tag_name,
                "name": f"{APP_NAME} {tag_name}",
                "body": "A new tagged version is available on GitHub.",
                "html_url": f"https://github.com/{repo}/releases/tag/{tag_name}",
                "zipball_url": best_tag.get("zipball_url")
                or f"https://api.github.com/repos/{repo}/zipball/{tag_name}",
                "assets": [],
            }
        elif exc.code in (403, 429):
            raise RuntimeError("GitHub API rate limit reached. Please try again later.") from exc
        else:
            raise RuntimeError(f"GitHub update check failed (HTTP {exc.code}).") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Unable to reach GitHub: {exc.reason}") from exc
    except Exception as exc:
        raise RuntimeError(f"Update check failed: {exc}") from exc

    if not isinstance(release_data, dict):
        raise RuntimeError("Unexpected response from update server.")

    info = _build_update_info_from_release(release_data)
    if not info:
        return None

    if is_newer_version(info.version, curr):
        return info
    return None


def _is_protected_path(rel_path):
    parts = Path(rel_path).parts
    if not parts:
        return True
    if parts[0] in PROTECTED_NAMES:
        return True
    if any(p in PROTECTED_NAMES for p in parts):
        return True
    if Path(rel_path).suffix.lower() in PROTECTED_SUFFIXES:
        return True
    return False


def _locate_python_source_dir(extracted_root):
    """Finds the folder inside an extracted archive that contains main.py."""
    extracted_root = Path(extracted_root)
    if (extracted_root / "main.py").is_file():
        return extracted_root
    if (extracted_root / "Python" / "main.py").is_file():
        return extracted_root / "Python"

    for child in extracted_root.iterdir():
        if child.is_dir():
            if (child / "Python" / "main.py").is_file():
                return child / "Python"
            if (child / "main.py").is_file():
                return child

    for match in extracted_root.rglob("main.py"):
        if "__pycache__" not in match.parts:
            return match.parent

    return None


def apply_source_update(zip_path, target_dir=None):
    """Safely extracts a source zipball and updates application files in target_dir.

    Preserves user database (market.db), images/, .venv/, and rolls back on error.
    """
    target_dir = Path(target_dir) if target_dir else BASE_DIR
    staging_dir = Path(tempfile.mkdtemp(prefix="stockvault_stage_"))
    backup_dir = Path(tempfile.mkdtemp(prefix="stockvault_backup_"))
    copied_files = []
    backed_up_files = []

    try:
        with zipfile.ZipFile(zip_path, "r") as zf:
            bad_member = zf.testzip()
            if bad_member is not None:
                raise RuntimeError(f"Corrupted file in update archive: {bad_member}")
            zf.extractall(staging_dir)

        src_dir = _locate_python_source_dir(staging_dir)
        if not src_dir or not (src_dir / "main.py").is_file():
            raise RuntimeError(
                "Update archive does not contain a valid StockVault Python source folder."
            )

        for item in src_dir.rglob("*"):
            if item.is_dir():
                continue
            rel = item.relative_to(src_dir)
            if _is_protected_path(rel):
                continue

            dest = target_dir / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            if dest.exists():
                bkp = backup_dir / rel
                bkp.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(dest, bkp)
                backed_up_files.append((bkp, dest))
            else:
                copied_files.append(dest)
            shutil.copy2(item, dest)

        # Clear stale bytecode cache so restart loads fresh .py files
        pycache = target_dir / "__pycache__"
        if pycache.is_dir():
            shutil.rmtree(pycache, ignore_errors=True)

        return {
            "mode": "source",
            "cmd": [sys.executable, str(target_dir / "main.py")],
            "cwd": str(target_dir),
        }
    except Exception:
        # Roll back any modified or newly created files
        for bkp, dest in backed_up_files:
            try:
                shutil.copy2(bkp, dest)
            except OSError:
                pass
        for created in copied_files:
            try:
                created.unlink(missing_ok=True)
            except OSError:
                pass
        raise
    finally:
        shutil.rmtree(staging_dir, ignore_errors=True)
        shutil.rmtree(backup_dir, ignore_errors=True)


def _prepare_windows_exe_update(downloaded_file, download_kind):
    current_exe = Path(sys.executable).resolve()
    work_dir = Path(tempfile.mkdtemp(prefix="stockvault_win_upd_"))
    new_exe = work_dir / "StockVault_new.exe"

    if download_kind == "windows_exe_zip":
        with zipfile.ZipFile(downloaded_file, "r") as zf:
            exe_members = [m for m in zf.namelist() if m.lower().endswith(".exe")]
            if not exe_members:
                raise RuntimeError("No Windows executable (.exe) found in release archive.")
            chosen = next(
                (m for m in exe_members if APP_NAME.lower() in m.lower()),
                exe_members[0],
            )
            with zf.open(chosen) as src, open(new_exe, "wb") as dst:
                shutil.copyfileobj(src, dst)
    else:
        shutil.copy2(downloaded_file, new_exe)

    if not new_exe.is_file() or new_exe.stat().st_size < 1024:
        raise RuntimeError("Downloaded Windows executable appears invalid or empty.")

    bat_path = work_dir / "apply_update.bat"
    pid = os.getpid()
    bat_content = (
        "@echo off\r\n"
        "setlocal\r\n"
        f"set PID={pid}\r\n"
        ":waitloop\r\n"
        'tasklist /FI "PID eq %PID%" 2>NUL | find /I "%PID%" >NUL\r\n'
        "if not errorlevel 1 (\r\n"
        "    timeout /t 1 /nobreak >NUL\r\n"
        "    goto waitloop\r\n"
        ")\r\n"
        f'move /Y "{new_exe}" "{current_exe}" >NUL\r\n'
        f'start "" "{current_exe}"\r\n'
        f'rmdir /S /Q "{work_dir}" >NUL 2>&1\r\n'
    )
    bat_path.write_text(bat_content, encoding="utf-8")
    return {
        "mode": "windows_script",
        "cmd": ["cmd", "/c", str(bat_path)],
        "cwd": str(current_exe.parent),
    }


def _prepare_macos_app_update(downloaded_file, download_kind):
    exe_path = Path(sys.executable).resolve()
    if exe_path.parent.name != "MacOS" or exe_path.parent.parent.name != "Contents":
        raise RuntimeError("Cannot determine macOS .app bundle path for automatic update.")
    app_bundle = exe_path.parents[2]
    work_dir = Path(tempfile.mkdtemp(prefix="stockvault_mac_upd_"))
    payload_path = work_dir / Path(downloaded_file).name

    if download_kind == "macos_dmg_zip":
        with zipfile.ZipFile(downloaded_file, "r") as zf:
            dmg_members = [m for m in zf.namelist() if m.lower().endswith(".dmg")]
            if not dmg_members:
                raise RuntimeError("No macOS .dmg installer found in release archive.")
            chosen = dmg_members[0]
            payload_path = work_dir / "StockVault_update.dmg"
            with zf.open(chosen) as src, open(payload_path, "wb") as dst:
                shutil.copyfileobj(src, dst)
    else:
        shutil.copy2(downloaded_file, payload_path)

    pid = os.getpid()
    script_path = work_dir / "apply_update.sh"
    if str(payload_path).lower().endswith(".dmg"):
        mount_dir = work_dir / "mnt"
        script_content = f"""#!/bin/sh
set -e
while kill -0 {pid} 2>/dev/null; do
    sleep 1
done
mkdir -p "{mount_dir}"
hdiutil attach "{payload_path}" -mountpoint "{mount_dir}" -nobrowse -quiet
SRC_APP=$(find "{mount_dir}" -maxdepth 2 -name "*.app" | head -n 1)
if [ -n "$SRC_APP" ]; then
    rm -rf "{app_bundle}"
    ditto "$SRC_APP" "{app_bundle}"
fi
hdiutil detach "{mount_dir}" -quiet || true
open "{app_bundle}"
rm -rf "{work_dir}"
"""
    else:
        extract_dir = work_dir / "unzipped"
        script_content = f"""#!/bin/sh
set -e
while kill -0 {pid} 2>/dev/null; do
    sleep 1
done
mkdir -p "{extract_dir}"
ditto -xk "{payload_path}" "{extract_dir}"
SRC_APP=$(find "{extract_dir}" -maxdepth 3 -name "*.app" | head -n 1)
if [ -n "$SRC_APP" ]; then
    rm -rf "{app_bundle}"
    ditto "$SRC_APP" "{app_bundle}"
fi
open "{app_bundle}"
rm -rf "{work_dir}"
"""
    script_path.write_text(script_content, encoding="utf-8")
    os.chmod(script_path, 0o755)
    return {
        "mode": "macos_script",
        "cmd": ["/bin/sh", str(script_path)],
        "cwd": str(app_bundle.parent),
    }


def launch_restart(restart_spec):
    """Spawns the updated application (or platform swap script) in a detached process."""
    cmd = restart_spec["cmd"]
    cwd = restart_spec.get("cwd")
    kwargs = {"cwd": cwd}
    if sys.platform == "win32":
        creation_flags = (
            getattr(subprocess, "DETACHED_PROCESS", 0)
            | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
            | getattr(subprocess, "CREATE_NO_WINDOW", 0)
        )
        kwargs["creationflags"] = creation_flags
    else:
        kwargs["start_new_session"] = True
        kwargs["stdout"] = subprocess.DEVNULL
        kwargs["stderr"] = subprocess.DEVNULL
        kwargs["stdin"] = subprocess.DEVNULL
    subprocess.Popen(cmd, **kwargs)
    return True


class UpdateCheckWorker(QThread):
    """Background worker that queries GitHub for newer releases."""

    update_available = pyqtSignal(object)
    up_to_date = pyqtSignal(str)
    check_failed = pyqtSignal(str)

    def __init__(self, repo=GITHUB_REPO, manual=False, parent=None):
        super().__init__(parent)
        self.repo = repo
        self.manual = manual

    def run(self):
        try:
            info = check_for_updates(repo=self.repo)
            if info is not None:
                self.update_available.emit(info)
            else:
                self.up_to_date.emit(get_current_version())
        except Exception as exc:
            self.check_failed.emit(str(exc))


class UpdateDownloadWorker(QThread):
    """Background worker that downloads, verifies, and applies a GitHub update."""

    progress = pyqtSignal(int, str)
    ready_to_restart = pyqtSignal(dict)
    failed = pyqtSignal(str)

    def __init__(self, update_info: UpdateInfo, target_dir=None, parent=None):
        super().__init__(parent)
        self.update_info = update_info
        self.target_dir = target_dir
        self._cancelled = False

    def cancel(self):
        self._cancelled = True

    def run(self):
        tmp_dir = Path(tempfile.mkdtemp(prefix="stockvault_dl_"))
        try:
            self.progress.emit(0, f"Connecting to GitHub for v{self.update_info.version}...")
            req = urllib.request.Request(
                self.update_info.download_url,
                headers={
                    "User-Agent": f"{APP_NAME}/{get_current_version()}",
                },
            )
            ctx = (
                _build_ssl_context()
                if self.update_info.download_url.lower().startswith("https://")
                else None
            )

            filename = self.update_info.asset_name or "update_payload.zip"
            download_path = tmp_dir / filename

            with urllib.request.urlopen(req, timeout=30, context=ctx) as resp:
                total_header = resp.headers.get("Content-Length")
                total_bytes = int(total_header) if total_header and total_header.isdigit() else 0
                downloaded = 0
                chunk_size = 16384

                with open(download_path, "wb") as out_f:
                    while True:
                        if self._cancelled:
                            raise RuntimeError("Update cancelled.")
                        chunk = resp.read(chunk_size)
                        if not chunk:
                            break
                        out_f.write(chunk)
                        downloaded += len(chunk)
                        if total_bytes > 0:
                            pct = min(85, int((downloaded / total_bytes) * 85))
                            mb_done = downloaded / (1024 * 1024)
                            mb_tot = total_bytes / (1024 * 1024)
                            self.progress.emit(
                                pct,
                                f"Downloading v{self.update_info.version}... ({mb_done:.1f} / {mb_tot:.1f} MB)",
                            )
                        else:
                            kb_done = downloaded / 1024
                            self.progress.emit(
                                -1,
                                f"Downloading v{self.update_info.version}... ({kb_done:.0f} KB)",
                            )

            if self._cancelled:
                raise RuntimeError("Update cancelled.")

            self.progress.emit(90, "Verifying and applying update...")
            kind = self.update_info.download_kind
            if kind == "source_zip":
                restart_spec = apply_source_update(download_path, target_dir=self.target_dir)
            elif kind in ("windows_exe", "windows_exe_zip"):
                restart_spec = _prepare_windows_exe_update(download_path, kind)
            elif kind in ("macos_dmg", "macos_dmg_zip", "macos_zip"):
                restart_spec = _prepare_macos_app_update(download_path, kind)
            else:
                raise RuntimeError(f"Unsupported update package format: {kind}")

            self.progress.emit(100, "Update installed! Restarting StockVault...")
            self.ready_to_restart.emit(restart_spec)
        except Exception as exc:
            self.failed.emit(str(exc))
        finally:
            shutil.rmtree(tmp_dir, ignore_errors=True)
