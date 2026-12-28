"""Offline, automated native UI check for a packaged executable."""

from pathlib import Path
import time

from PySide6.QtWidgets import QApplication

from serum2vital.desktop import Window


def exercise(fixtures, folder):
    app = QApplication([])
    app.setStyle("Fusion")
    window = Window()
    window.show()
    app.processEvents()
    destination = Path(folder)
    window.destination = destination
    window.add([Path(fixtures) / "serum1" / "00 init.fxp", Path(fixtures) / "5.SerumPreset"])

    def wait():
        deadline = time.monotonic() + 30
        while window.task and time.monotonic() < deadline:
            app.processEvents()
            time.sleep(0.01)
        app.processEvents()
        return not window.task and not window.error

    if not wait() or window.list.count() != 2:
        return 1
    window.convert.click()
    if not wait() or not window.completed or len(window.results) != 2:
        return 2
    window.format.group.button(1).click()
    window.convert.click()
    if not wait() or not window.completed or not (destination / "Serum Converted.zip").is_file():
        return 3
    window.close()
    return 0
