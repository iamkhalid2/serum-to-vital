"""Native offline converter for macOS and Windows. No HTTP client or server."""

from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import QStandardPaths, QThread, QUrl, Qt, Signal
from PySide6.QtGui import QDesktopServices, QIcon, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFileDialog,
    QListWidget,
    QListWidgetItem,
    QProgressBar,
    QSizePolicy,
    QStackedWidget,
    QTextEdit,
    QWidget,
)

from . import __version__
from .art import mark, Scope
from .batch import Batch, Report, discover
from .controls import STYLE, Choice, FileRow, box, button, glyph, label, panel, row, rule


class Task(QThread):
    progress = Signal(object)
    scanned = Signal(object)
    failed = Signal(str)

    def __init__(self, work, parent):
        super().__init__(parent)
        self.work = work

    def run(self):
        try:
            if isinstance(self.work, Batch):
                self.work.run(self.progress.emit, self.isInterruptionRequested)
            else:
                self.scanned.emit(discover(self.work, self.isInterruptionRequested))
        except Exception as exc:
            self.failed.emit(str(exc) or type(exc).__name__)


def plural(n, word="preset"):
    return f"{n:,} {word}" + ("" if n == 1 else "s")


class Window(QWidget):
    def __init__(self):
        super().__init__()
        self.setObjectName("window")
        self.setWindowTitle("Serum to Vital")
        self.setWindowIcon(QIcon(mark()))
        self.setAcceptDrops(True)
        self.setMinimumSize(880, 606)
        self.resize(1024, 674)
        self.task = None
        self.closing = False
        self.files = {}
        self.results = {}
        self.waves = {}
        self.saved_to = None
        self.error = ""
        self.completed = False
        self.destination = (
            Path(QStandardPaths.writableLocation(QStandardPaths.MusicLocation) or Path.home())
            / "Serum Converted"
            / "Presets"
        )
        outer = box(self, margin=(26, 18, 26, 14))
        header = row(gap=12)
        logo = label()
        logo.setPixmap(
            mark(108).scaled(36 * 2, 36 * 2, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        )
        logo.setFixedSize(36, 36)
        logo.setScaledContents(True)
        header.addWidget(logo)
        header.addWidget(label("Serum to Vital", "brand"))
        header.addStretch()
        header.addWidget(glyph("shield", "#83e8c3", 16))
        header.addWidget(label("Local only", "offline"))
        header.addSpacing(5)
        header.addWidget(button(" Help", self.help, "help", "soft", 32))
        outer.addLayout(header)
        outer.addSpacing(21)
        middle = row(gap=18)
        self.stack = QStackedWidget()
        self.welcome = self.empty_page()
        self.queue = self.queue_page()
        self.stack.addWidget(self.welcome)
        self.stack.addWidget(self.queue)
        middle.addWidget(self.stack, 1)
        middle.addWidget(self.settings())
        outer.addLayout(middle, 1)
        outer.addSpacing(12)
        statusbar = row(gap=8)
        statusbar.addWidget(glyph("wave", "#b6a2ff", 17))
        self.status = label("Ready for Serum 1 and 2 presets", "status")
        self.status.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        self.progress.setFixedSize(130, 5)
        self.progress.hide()
        statusbar.addWidget(self.status, 1)
        statusbar.addWidget(self.progress)
        self.reveal = button(" Open output folder", self.open_output, "open", "soft", 30)
        self.reveal.hide()
        statusbar.addWidget(self.reveal)
        self.again = button(" Export again", self.options_changed, "back", "soft", 30)
        statusbar.addWidget(self.again)
        statusbar.addWidget(label("v" + __version__, "hint"))
        outer.addLayout(statusbar)
        self.setStyleSheet(STYLE)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setFocus()
        for key, fn in [
            (QKeySequence.Open, self.pick_files),
            ("Ctrl+Shift+O", self.pick_folder),
            ("Ctrl+Return", self.start),
            ("Escape", self.cancel),
            ("Delete", self.remove),
            ("Backspace", self.remove),
        ]:
            QShortcut(QKeySequence(key), self, activated=fn)
        self.refresh()

    def empty_page(self):
        area = panel("area")
        layout = box(area, margin=(18, 20, 18, 20))
        layout.addStretch(1)
        layout.addWidget(Scope(), 7)
        layout.addSpacing(9)
        layout.addWidget(label("Drop Serum presets here", "title", True))
        layout.addSpacing(9)
        layout.addWidget(label(".fxp, .SerumPreset or a whole folder", "body", True))
        layout.addSpacing(25)
        actions = row(gap=12)
        actions.addStretch()
        actions.addWidget(button(" Add files", self.pick_files, "plus", "primary", 45))
        actions.addWidget(button(" Add folder", self.pick_folder, "folder", "large", 45))
        actions.addStretch()
        layout.addLayout(actions)
        layout.addStretch(2)
        return area

    def queue_page(self):
        area = panel()
        layout = box(area, margin=(17, 16, 17, 15), gap=10)
        head = row(gap=6)
        self.count = label("Presets", "heading")
        head.addWidget(self.count)
        head.addStretch()
        self.add_more = button(" Files", self.pick_files, "plus", "soft", 32)
        self.add_folder = button(" Folder", self.pick_folder, "folder", "soft", 32)
        self.clear_btn = button("Clear", self.clear, None, "soft", 32, "Clear the queue and WAVs")
        for control in [self.add_more, self.add_folder, self.clear_btn]:
            head.addWidget(control)
        layout.addLayout(head)
        layout.addWidget(rule())
        self.list = QListWidget()
        self.list.setAccessibleName("Preset queue")
        self.list.setItemDelegate(FileRow(self.list))
        self.list.setUniformItemSizes(True)
        self.list.setMouseTracking(True)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.list.setVerticalScrollMode(QListWidget.ScrollPerPixel)
        self.list.currentRowChanged.connect(self.inspect)
        self.list.itemDoubleClicked.connect(self.report)
        layout.addWidget(self.list, 1)
        layout.addWidget(rule())
        detail = row(gap=11)
        self.preview = Scope(True)
        detail.addWidget(self.preview)
        summary = box(gap=5)
        self.filename = label("", "detail")
        self.info = label()
        for lbl in (self.filename, self.info):
            lbl.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
            summary.addWidget(lbl)
        detail.addLayout(summary, 1)
        self.details_btn = button("Report", self.report, role="soft", height=32)
        self.remove_btn = button("", self.remove, "x", "soft", 32, "Remove selected preset")
        detail.addWidget(self.details_btn)
        detail.addWidget(self.remove_btn)
        detail.setContentsMargins(4, 0, 0, 0)
        layout.addLayout(detail)
        return area

    def settings(self):
        area = panel()
        area.setFixedWidth(322)
        layout = box(area, margin=(22, 21, 22, 21))
        head = row(gap=9)
        head.addWidget(glyph("adjust", "#b6a2ff", 21))
        head.addWidget(label("Export settings", "heading"))
        head.addStretch()
        layout.addLayout(head)
        layout.addSpacing(19)
        layout.addWidget(rule())
        layout.addStretch()
        layout.addSpacing(13)
        layout.addWidget(label("Output format", "field"))
        layout.addSpacing(9)
        self.format = Choice([("Vital files", "files"), ("ZIP pack", "archive")], 0)
        self.format.group.idClicked.connect(self.options_changed)
        layout.addWidget(self.format)
        layout.addSpacing(17)
        layout.addWidget(label("Wavetable detail", "field"))
        layout.addSpacing(9)
        self.frames = Choice([("16", None), ("64", None), ("256", None)], 2)
        self.frames.group.idClicked.connect(self.options_changed)
        layout.addWidget(self.frames)
        layout.addSpacing(7)
        self.detail_hint = label("Full detail · up to 256 frames", "hint")
        layout.addWidget(self.detail_hint)
        layout.addSpacing(18)
        location = row()
        location.addWidget(label("Save to", "field"))
        location.addStretch()
        self.change = button("Change", self.pick_destination, role="soft", height=24)
        location.addWidget(self.change)
        layout.addLayout(location)
        layout.addSpacing(6)
        self.path = button("", self.pick_destination, "folder", "path", 40)
        self.path.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        layout.addWidget(self.path)
        layout.addSpacing(14)
        wav = row()
        wav.addWidget(label("Extra WAVs", "field"))
        wav.addStretch()
        self.wav_btn = button(" Add WAVs", self.pick_waves, "plus", "soft", 30)
        self.reset_wav = button("", self.reset_waves, "x", "soft", 30, "Remove all extra WAVs")
        wav.addWidget(self.wav_btn)
        wav.addWidget(self.reset_wav)
        layout.addLayout(wav)
        self.wav_count = label("Optional wavetables and noise samples", "hint")
        layout.addWidget(self.wav_count)
        layout.addStretch()
        layout.addSpacing(17)
        layout.addWidget(rule())
        layout.addSpacing(17)
        self.convert = button("Convert presets", self.action, role="primary", height=47)
        layout.addWidget(self.convert)
        return area

    def refresh(self):
        busy = self.task is not None
        n = len(self.files)
        self.count.setText(plural(n).capitalize())
        self.stack.setCurrentIndex(int(bool(n)))
        self.reset_wav.setVisible(bool(self.waves))
        self.wav_count.setText(
            plural(len(self.waves), "WAV") + " available"
            if self.waves
            else "Optional wavetables and noise samples"
        )
        self.wav_count.setToolTip("\n".join(str(x) for x in list(self.waves.values())[:25]))
        self.detail_hint.setText(
            (
                "Small files · up to 16 frames",
                "Balanced · up to 64 frames",
                "Full detail · up to 256 frames",
            )[self.frames.index]
        )
        dest = str(self.destination)
        if self.destination.is_relative_to(Path.home()):
            dest = str(Path("~") / self.destination.relative_to(Path.home()))
        self.path.setText("  " + self.path.fontMetrics().elidedText(dest, Qt.ElideMiddle, 211))
        self.path.setToolTip(str(self.destination))
        self.again.setVisible(self.completed and not busy)
        self.reveal.setVisible(bool(self.saved_to) and not busy and not self.completed)
        for control in (
            self.add_more,
            self.add_folder,
            self.clear_btn,
            self.remove_btn,
            self.welcome,
            self.format,
            self.frames,
            self.change,
            self.path,
            self.wav_btn,
            self.reset_wav,
        ):
            control.setEnabled(not busy)
        self.convert.setEnabled(busy or n > 0)
        action = "Export ZIP" if self.format.index else "Convert"
        if busy:
            text = "Cancel"
        elif self.completed:
            text = "Open output folder"
        elif n:
            text = action + ("  ·  " if self.format.index else " ") + plural(n) + "   →"
        else:
            text = "Convert presets"
        self.convert.setText(text)
        self.progress.setVisible(busy)
        self.inspect()

    def info_line(self, message):
        self.status.setText(
            self.status.fontMetrics().elidedText(
                message, Qt.ElideRight, max(300, self.status.width() - 6)
            )
        )
        self.status.setToolTip(message)

    def options_changed(self):
        if self.completed:
            self.info_line("Ready to export again. Existing files will be kept.")
        self.completed = False
        self.refresh()

    def pick_files(self):
        if self.task:
            return
        names, _ = QFileDialog.getOpenFileNames(
            self,
            "Add presets and WAVs",
            "",
            "Serum presets and audio (*.fxp *.FXP *.SerumPreset *.serumpreset *.wav *.WAV);;All files (*)",
        )
        self.add(names)

    def pick_folder(self):
        if self.task:
            return
        name = QFileDialog.getExistingDirectory(self, "Add a folder of presets or WAVs")
        if name:
            self.add([name])

    def pick_waves(self):
        names, _ = QFileDialog.getOpenFileNames(
            self, "Add wavetables or noise samples", "", "WAV (*.wav *.WAV)"
        )
        self.add(names)

    def reset_waves(self):
        self.waves.clear()
        self.options_changed()
        self.info_line("Removed extra WAVs from the queue.")

    def pick_destination(self):
        name = QFileDialog.getExistingDirectory(
            self, "Save converted files to", str(self.destination)
        )
        if name:
            self.destination = Path(name)
            self.options_changed()

    def open_output(self):
        if self.saved_to and not QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.saved_to))):
            self.show_text("Output folder", str(self.saved_to))

    def dragEnterEvent(self, event):
        if not self.task and any(u.isLocalFile() for u in event.mimeData().urls()):
            event.acceptProposedAction()
            self.highlight(True)

    def highlight(self, active):
        target = self.stack.currentWidget()
        target.setProperty("drag", active)
        target.style().unpolish(target)
        target.style().polish(target)
        target.update()

    def dragLeaveEvent(self, event):
        self.highlight(False)

    def dropEvent(self, event):
        self.highlight(False)
        if not self.task:
            self.add([url.toLocalFile() for url in event.mimeData().urls() if url.isLocalFile()])
            event.acceptProposedAction()

    def add(self, names):
        if not names or self.task:
            return
        self.info_line("Looking for Serum presets and WAVs…")
        self.run([Path(path) for path in names])

    def insert(self, found):
        files, waves = found
        previous = len(self.files)
        self.waves.update(waves)
        self.list.setUpdatesEnabled(False)
        for path in files:
            if path in self.files:
                continue
            item = QListWidgetItem()
            self.files[path] = item
            self.row_data(path, "Ready", "#bdbed0")
            self.list.addItem(item)
        self.list.setUpdatesEnabled(True)
        if previous < len(self.files):
            self.list.setCurrentRow(previous)
        if waves or files:
            self.completed = False
        self.info_line(
            "Added " + plural(len(self.files) - previous) + " and " + plural(len(waves), "WAV")
            if files or waves
            else "No supported files found. Choose .fxp, .SerumPreset or .wav files."
        )

    def row_data(self, path, text, color):
        item = self.files[path]
        fmt = "S1" if path.suffix.lower() == ".fxp" else "S2"
        item.setData(Qt.UserRole, (path.name, fmt, text, color))
        item.setData(Qt.UserRole + 1, str(path))
        item.setData(Qt.AccessibleTextRole, path.name + ", " + text)
        item.setToolTip(str(path))

    def selected(self):
        item = self.list.currentItem()
        return Path(item.data(Qt.UserRole + 1)) if item is not None else None

    def remove(self):
        path = self.selected()
        if self.task or not path:
            return
        self.files.pop(path)
        self.results.pop(path, None)
        self.list.takeItem(self.list.currentRow())
        self.completed = False
        self.refresh()
        self.info_line(plural(len(self.files)) + " in queue")

    def clear(self):
        if self.task:
            return
        self.list.clear()
        self.files.clear()
        self.results.clear()
        self.waves.clear()
        self.saved_to = None
        self.completed = False
        self.refresh()
        self.info_line("Ready for Serum 1 and 2 presets")

    def inspect(self):
        source = self.selected()
        if not source:
            return
        result = self.results.get(source)
        self.details_btn.setVisible(result is not None)
        self.preview.wave = result.wave if result else b""
        self.preview.setVisible(bool(self.preview.wave))
        self.preview.setToolTip("First frame of the first active wavetable")
        self.preview.update()
        title = source.name
        text = str(source.parent)
        if result:
            title = result.output.rsplit("/", 1)[-1] or source.name
            text = (
                result.error
                or ("Needs " + ", ".join(result.missing) if result.missing else "")
                or next(iter(result.oscillators), "Converted")
            )
        width = max(155, self.stack.width() - (291 if self.preview.wave else 164))
        for lbl, full in ((self.filename, title), (self.info, text)):
            lbl.setText(lbl.fontMetrics().elidedText(full, Qt.ElideMiddle, width))
            lbl.setToolTip(full)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "list"):
            self.inspect()

    def report(self):
        result = self.results.get(self.selected())
        if not result:
            return
        lines = [result.source.name]
        if result.error:
            lines += ["", "Could not convert", result.error]
        else:
            lines += ["Saved as " + result.output, "", *result.oscillators]
            if result.missing:
                lines += ["", "Add these WAV files and convert again", *result.missing]
            lines += ["", "Conversion notes", *(result.notes or ["No additional notes."])]
        self.show_text("Conversion report", "\n".join(lines))

    def help(self):
        self.show_text(
            "Using Serum to Vital",
            "Drop Serum 1 (.fxp) or Serum 2 (.SerumPreset) files into the window. A folder adds all "
            "nested presets and WAVs. Select a row and press Delete to remove it.\n\n"
            "Choose Vital files to write separate presets, or a ZIP pack to get a Serum Converted/Presets folder. "
            "Use 256 frames for full wavetable detail. Existing files are kept and duplicates get a number.\n\n"
            "Select a converted preset and open Report for approximations or missing sounds. "
            "Use Add WAVs to supply them, then convert again. WAVs match by filename.\n\n"
            "In Vital, open the .vital file or move the pack to your Vital data folder. "
            "Filters, effects and unsupported features may sound different.\n\n"
            "All processing is offline. No account, server or telemetry. Your source files stay untouched.\n\n"
            "Serum to Vital "
            + __version__
            + "   ·   GPL-3.0-or-later\nBased on btesser/serum2vital. "
            "Independent of Xfer Records and Vital Audio.",
        )

    def show_text(self, title, text):
        dialog = QDialog(self)
        dialog.setWindowTitle(title)
        dialog.resize(520, 410)
        layout = box(dialog, margin=20, gap=16)
        layout.addWidget(label(title, "heading"))
        body = QTextEdit()
        body.setReadOnly(True)
        body.setPlainText(text)
        layout.addWidget(body, 1)
        layout.addWidget(button("Done", dialog.accept, role="primary"), 0, Qt.AlignRight)
        dialog.exec()

    def action(self):
        if self.task:
            self.cancel()
        elif self.completed:
            self.open_output()
        else:
            self.start()

    def start(self):
        if self.task or not self.files or self.completed:
            return
        self.results.clear()
        self.saved_to = None
        for src in self.files:
            self.row_data(src, "Queued", "#a4a6b9")
        self.info_line("Converting " + plural(len(self.files)) + "…")
        self.run(
            Batch(
                list(self.files),
                self.destination,
                (16, 64, 256)[self.frames.index],
                dict(self.waves),
                bool(self.format.index),
            )
        )

    def run(self, work):
        self.error = ""
        self.task = Task(work, self)
        self.task.scanned.connect(self.insert)
        self.task.progress.connect(self.converted)
        self.task.failed.connect(self.fail)
        self.task.finished.connect(self.finished)
        self.progress.setRange(0, len(self.files) if isinstance(work, Batch) else 0)
        self.progress.setValue(0)
        self.refresh()
        self.task.start()

    def converted(self, result: Report):
        self.results[result.source] = result
        if result.error:
            self.row_data(result.source, "Failed", "#ff998b")
        elif result.missing:
            self.row_data(result.source, "Missing WAV", "#f2bd76")
        elif result.notes:
            self.row_data(result.source, "With notes", "#c5b6ff")
        else:
            self.row_data(result.source, "Converted", "#83e8c3")
        self.progress.setValue(len(self.results))
        self.info_line(f"Processed {len(self.results):,} of {len(self.files):,}")
        if self.selected() == result.source:
            self.inspect()

    def fail(self, message):
        self.error = message

    def finished(self):
        task, self.task = self.task, None
        task.deleteLater()
        if self.closing:
            self.close()
            return
        if isinstance(task.work, Batch):
            batch = task.work
            if self.error and batch.archive:
                self.results.clear()
            saved = sum(bool(r.output) for r in self.results.values())
            failed = len(self.results) - saved
            missing = sum(bool(r.missing) for r in self.results.values())
            remaining = len(self.files) - len(self.results)
            for path in self.files:
                if path not in self.results:
                    self.row_data(path, "Not saved", "#bdbed0")
            if saved:
                self.saved_to = batch.destination
                self.completed = not (self.error or failed or remaining)
            outcome = [f"{saved:,} saved"]
            if failed:
                outcome.append(f"{failed:,} failed")
            if missing:
                outcome.append(f"{missing:,} missing WAVs")
            if remaining:
                outcome.append(f"{remaining:,} skipped")
            if batch.archive_path:
                outcome.append(batch.archive_path.name)
            self.info_line("   ·   ".join(outcome))
        if self.error:
            self.info_line("Could not finish. " + self.error)
            self.show_text("Could not finish", self.error)
        self.refresh()

    def cancel(self):
        if self.task:
            self.task.requestInterruption()
            self.convert.setEnabled(False)
            self.info_line("Stopping after the current file…")

    def closeEvent(self, event):
        if self.task:
            self.closing = True
            self.cancel()
            event.ignore()
        else:
            super().closeEvent(event)


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("Serum to Vital")
    app.setApplicationVersion(__version__)
    app.setStyle("Fusion")
    window = Window()
    window.show()
    if len(sys.argv) > 1:
        window.add(sys.argv[1:])
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
