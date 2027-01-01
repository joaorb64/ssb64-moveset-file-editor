"""Looks for a newer release and downloads it. Adapted from TournamentStreamHelper.

The release is only downloaded here. scripts/launch.py installs it after the program has
closed, so no file is replaced while in use."""
import json
import os
import re
import subprocess
import sys
import threading
import urllib.request
import zipfile
from pathlib import Path

from PySide6.QtCore import QCoreApplication, QObject, QUrl, Qt, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QDialog, QHBoxLayout, QLabel, QMessageBox, QProgressDialog, QPushButton, QTextBrowser, QVBoxLayout,
)

REPO = "joaorb64/ssb64-moveset-file-editor"
ASSET = "SSB64MovesetEditor.zip"
RELEASES_PAGE = f"https://github.com/{REPO}/releases/latest"
ROOT = Path(__file__).resolve().parent
UPDATE_DIR = ROOT / "update_download"


def current_version():
    """The release this installation came from, or None (a git checkout or a source download)."""
    try:
        return (ROOT / "VERSION").read_text(encoding="utf-8").strip() or None
    except OSError:
        return None


def version_key(version):
    return tuple(int(n) for n in re.findall(r"\d+", str(version)))


def can_self_update():
    """Only an installation started by run.bat / run.sh. A git checkout is updated with git."""
    return bool(os.environ.get("MSE_UV")) and not (ROOT / ".git").exists()


def _open(url, timeout):
    return urllib.request.urlopen(
        urllib.request.Request(url, headers={"User-Agent": "ssb64-moveset-editor"}), timeout=timeout)


def newer_releases(current):
    """The releases after `current`, newest first."""
    with _open(f"https://api.github.com/repos/{REPO}/releases?per_page=30", 15) as response:
        releases = json.load(response)
    releases = [r for r in releases
                if not r.get("draft") and not r.get("prerelease")
                and version_key(r.get("tag_name")) > version_key(current)]
    return sorted(releases, key=lambda r: version_key(r.get("tag_name")), reverse=True)


def release_notes(releases):
    return "\n\n".join(f"# {r.get('tag_name')}\n\n{r.get('body') or ''}" for r in releases)


def download(release, parent):
    """Downloads the release and marks it to be installed. True if it is ready."""
    url = next((a["browser_download_url"] for a in release.get("assets", []) if a["name"] == ASSET), None)
    if not url:
        return False
    UPDATE_DIR.mkdir(parents=True, exist_ok=True)
    pending = UPDATE_DIR / "pending.json"
    pending.unlink(missing_ok=True)
    zip_path = UPDATE_DIR / "release.zip"

    progress = QProgressDialog(f"Downloading {release['tag_name']}...", "Cancel", 0, 100, parent)
    progress.setWindowModality(Qt.WindowModality.WindowModal)
    progress.setMinimumDuration(0)
    try:
        with _open(url, 30) as response, open(zip_path, "wb") as out:
            total = int(response.headers.get("Content-Length") or 0)
            done = 0
            while chunk := response.read(1 << 14):
                out.write(chunk)
                done += len(chunk)
                progress.setValue(min(99, done * 100 // total) if total else 0)
                QCoreApplication.processEvents()
                if progress.wasCanceled():
                    return False
        with zipfile.ZipFile(zip_path) as archive:
            names = {n.split("/", 1)[-1] for n in archive.namelist()}
            if "scripts/launch.py" not in names or archive.testzip() is not None:
                return False
    except (OSError, zipfile.BadZipFile) as e:
        print(f"The update could not be downloaded: {e}")
        return False
    finally:
        progress.close()
    pending.write_text(json.dumps({"version": release["tag_name"]}), encoding="utf-8")
    return True


def restart_into_update():
    command = [os.environ["MSE_UV"], "run", "--no-project", str(ROOT / "scripts" / "launch.py"),
               "--wait", str(os.getpid())]
    if sys.platform == "win32":
        subprocess.Popen(command, cwd=ROOT, creationflags=subprocess.CREATE_NEW_CONSOLE)
    else:
        subprocess.Popen(command, cwd=ROOT, start_new_session=True)
    QCoreApplication.quit()


class UpdateDialog(QDialog):
    def __init__(self, current, releases, may_close, parent=None):
        super().__init__(parent)
        self.release = releases[0]
        self.may_close = may_close          # asks about unsaved work
        self.setWindowTitle("Updater")
        self.setWindowModality(Qt.WindowModality.WindowModal)
        self.resize(640, 480)

        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(f"New version available: {current} → {self.release['tag_name']}"))

        notes = QTextBrowser()
        notes.setOpenExternalLinks(True)
        notes.setMarkdown(release_notes(releases))
        layout.addWidget(notes)

        label = QLabel(
            "Updating restarts the program. Replaced files are saved in backup_before_update."
            if can_self_update() else
            "This installation can't update itself. Download the new version from the releases page.")
        label.setWordWrap(True)
        layout.addWidget(label)

        buttons = QHBoxLayout()
        layout.addLayout(buttons)
        buttons.addStretch(1)
        if can_self_update():
            update = QPushButton("Update")
            update.setDefault(True)
            update.clicked.connect(self.update_now)
            buttons.addWidget(update)
        page = QPushButton("Open releases page")
        page.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(RELEASES_PAGE)))
        buttons.addWidget(page)
        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.reject)
        buttons.addWidget(cancel)

    def update_now(self):
        if not self.may_close():
            return
        if download(self.release, self):
            self.accept()
            restart_into_update()
        else:
            QMessageBox.warning(self, "Updater", "The update could not be downloaded.")


class UpdateChecker(QObject):
    """Asks GitHub in the background, then shows the dialog if there is something newer."""
    checked = Signal(object, bool)      # releases or None on failure, asked by the user

    def __init__(self, parent, may_close):
        super().__init__(parent)
        self.may_close = may_close
        self.checked.connect(self._show)

    def check(self, asked_by_user=False):
        current = current_version()
        if not current:
            if asked_by_user:
                QMessageBox.information(
                    self.parent(), "Updater",
                    "This copy has no release version (a git checkout or a source download).")
            return

        def work():
            try:
                releases = newer_releases(current)
            except (OSError, ValueError):
                releases = None
            self.checked.emit(releases, asked_by_user)

        threading.Thread(target=work, daemon=True).start()

    def _show(self, releases, asked_by_user):
        if releases:
            UpdateDialog(current_version(), releases, self.may_close, self.parent()).exec()
        elif asked_by_user:
            QMessageBox.information(
                self.parent(), "Updater",
                "Could not check for updates." if releases is None else "You have the latest version.")
