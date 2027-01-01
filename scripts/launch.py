"""Applies a downloaded update, installs the dependencies and starts the moveset editor.

run.bat and run.sh run this with `uv run --no-project`, so it uses the standard library only.
The program is closed while it runs, so no file of it is in use. Adapted from TournamentStreamHelper.

    launch.py [--wait PID] [--console] [--check]
"""
import argparse
import filecmp
import json
import os
import shutil
import subprocess
import sys
import time
import zipfile
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parent.parent
UPDATE_DIR = ROOT / "update_download"
BACKUP_DIR = ROOT / "backup_before_update"
MANIFEST = ROOT / "installed_files.json"

def wait_for(pid, timeout=60):
    """Waits for the process to end. False if it is still running after the timeout."""
    if os.name == "nt":
        import ctypes
        kernel = ctypes.windll.kernel32
        handle = kernel.OpenProcess(0x00100000, False, pid)  # SYNCHRONIZE
        if not handle:
            return True
        try:
            return kernel.WaitForSingleObject(handle, timeout * 1000) == 0
        finally:
            kernel.CloseHandle(handle)
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return True
        time.sleep(0.2)
    return False


def release_files(archive):
    """{relative path: zip entry} of a GitHub source zip, which has one top folder."""
    files = {}
    for info in archive.infolist():
        parts = PurePosixPath(info.filename).parts[1:]
        if info.is_dir() or not parts:
            continue
        if ".." in parts or "\\" in info.filename or ":" in info.filename:
            raise ValueError(f"Unsafe path in the update: {info.filename}")
        files["/".join(parts)] = info
    missing = {"Main.py", "pyproject.toml", "scripts/launch.py"} - set(files)
    if missing:
        raise ValueError(f"Not a release this updater can install, it lacks: {', '.join(sorted(missing))}")
    return files


def install(zip_path, root=ROOT, backup=BACKUP_DIR, manifest=MANIFEST):
    """Copies the release over the installation. Every file it replaces or removes is kept in
    `backup`. If anything fails, the installation is put back as it was."""
    try:
        previous = set(json.loads(manifest.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        previous = set()

    shutil.rmtree(backup, ignore_errors=True)
    added, saved = [], []

    def save(relative):
        target = backup / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(root / relative, target)
        saved.append(relative)

    staging = zip_path.parent / "new"
    shutil.rmtree(staging, ignore_errors=True)
    try:
        with zipfile.ZipFile(zip_path) as archive:
            files = release_files(archive)
            for relative, info in files.items():
                new = staging / relative
                new.parent.mkdir(parents=True, exist_ok=True)
                new.write_bytes(archive.read(info))

        for relative in files:
            new, old = staging / relative, root / relative
            if old.exists():
                if filecmp.cmp(new, old, shallow=False):
                    continue
                save(relative)
            else:
                added.append(relative)
                old.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(new, old)
            if relative.endswith(".sh"):
                old.chmod(old.stat().st_mode | 0o111)

        # Files the previous release had and this one doesn't
        for relative in sorted(previous - set(files)):
            if (root / relative).is_file():
                save(relative)
                (root / relative).unlink()

        manifest.write_text(json.dumps(sorted(files), indent=1), encoding="utf-8")
    except BaseException:
        for relative in added:
            (root / relative).unlink(missing_ok=True)
        for relative in saved:
            shutil.copy2(backup / relative, root / relative)
        raise
    finally:
        shutil.rmtree(staging, ignore_errors=True)


def apply_pending_update():
    pending = UPDATE_DIR / "pending.json"
    if not pending.exists():
        return
    try:
        version = json.loads(pending.read_text(encoding="utf-8")).get("version")
        print(f"Updating to {version}...", flush=True)
        install(UPDATE_DIR / "release.zip")
        print(f"Updated. Replaced files are in {BACKUP_DIR}", flush=True)
    except Exception as e:
        print(f"The update could not be installed, keeping the current version: {e}", flush=True)
        time.sleep(5)
    shutil.rmtree(UPDATE_DIR, ignore_errors=True)


def venv_python(console):
    if os.name == "nt":
        return ROOT / ".venv" / "Scripts" / ("python.exe" if console else "pythonw.exe")
    return ROOT / ".venv" / "bin" / "python"


def main():
    parser = argparse.ArgumentParser(description="Start the moveset editor")
    parser.add_argument("--wait", type=int, help="first wait for this process to end")
    parser.add_argument("--console", action="store_true", help="keep the program's output in this window")
    parser.add_argument("--check", action="store_true", help="install everything, then exit")
    args = parser.parse_args()
    os.chdir(ROOT)

    if args.wait and not wait_for(args.wait):
        print("The editor is still running: close it and start it again.")
        time.sleep(10)
        return 1

    # A git checkout is updated with git
    if not (ROOT / ".git").exists():
        apply_pending_update()

    uv = os.environ.get("MSE_UV") or shutil.which("uv")
    if not uv:
        print("uv was not found. Start the editor with run.bat (Windows) or run.sh.")
        return 1
    os.environ["MSE_UV"] = uv  # for the updater inside the program

    print("Checking dependencies...", flush=True)
    if subprocess.run([uv, "sync", "--frozen"]).returncode:
        if not venv_python(args.console).exists():
            print("The dependencies could not be installed. Check your internet connection.")
            return 1
        print("The dependencies could not be checked: starting with the installed ones.")

    python = str(venv_python(args.console or args.check))
    if args.check:
        return subprocess.run([python, "-c", "import Main"]).returncode
    if os.name != "nt":
        os.execv(python, [python, "Main.py"])
    if args.console:
        return subprocess.run([python, "Main.py"]).returncode
    subprocess.Popen([python, "Main.py"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
