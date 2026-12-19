"""Desktop window: pick folders, review each group of copies, move the extras away."""

from __future__ import annotations

import sys
import threading
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QSettings, QSize, Qt, QThread, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QIcon, QImageReader, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from doublon.actions import MoveResult, human_size, move_to_folder, move_to_trash, write_report
from doublon.cache import HashCache, default_cache_path
from doublon.grouping import PRESETS, Group, find_groups, keeper_rank
from doublon.photo import Photo
from doublon.scan import ScanResult, scan

MATCH_CHOICES = [
    ("exact", "Copies exactes"),
    ("strict", "Très proches"),
    ("normal", "Proches (conseillé)"),
    ("loose", "Larges"),
]
KIND_LABELS = {"exact": "copies exactes", "similar": "photos proches"}

STYLE = """
QMainWindow, QWidget#root { background: #f5f6f8; }
QWidget { font-size: 13px; color: #1d2430; }
QLabel#title { font-size: 20px; font-weight: 700; }
QLabel#subtitle, QLabel.muted { color: #667085; }
QLabel#sectionTitle { font-size: 11px; font-weight: 700; color: #667085; letter-spacing: 1px; }
QFrame#panel, QFrame#card { background: white; border: 1px solid #e4e7ec; border-radius: 12px; }
QFrame#card[keeper="true"] { border: 2px solid #0f766e; }
QListWidget { background: white; border: 1px solid #e4e7ec; border-radius: 12px; padding: 6px; outline: 0; }
QListWidget::item { padding: 8px; border-radius: 8px; }
QListWidget::item:selected { background: #e6f4f1; color: #1d2430; }
QPushButton { background: white; border: 1px solid #d0d5dd; border-radius: 8px; padding: 7px 14px; font-weight: 600; }
QPushButton:hover { border-color: #0f766e; }
QPushButton:disabled { color: #98a2b3; border-color: #e4e7ec; }
QPushButton#primary { background: #0f766e; color: white; border-color: #0f766e; }
QPushButton#primary:disabled { background: #9cc9c3; border-color: #9cc9c3; }
QPushButton#danger { color: #b42318; border-color: #f4c7c3; }
QPushButton#danger:disabled { color: #98a2b3; border-color: #e4e7ec; }
QPushButton#link { border: 0; background: transparent; color: #0f766e; padding: 2px 0; }
QComboBox { background: white; border: 1px solid #d0d5dd; border-radius: 8px; padding: 6px 10px; }
QProgressBar { background: #e4e7ec; border: 0; border-radius: 4px; height: 8px; }
QProgressBar::chunk { background: #0f766e; border-radius: 4px; }
QLabel#badge {
    background: #0f766e; color: white; border-radius: 6px; padding: 2px 8px; font-weight: 700; font-size: 11px;
}
QLabel#thumb { background: #eef0f3; border-radius: 8px; }
QScrollArea { border: 0; background: transparent; }
QWidget#detail { background: #f5f6f8; }
"""

_thumbnails: dict[tuple[Path, int], QPixmap] = {}


def thumbnail(path: Path, edge: int) -> QPixmap:
    key = (path, edge)
    if key not in _thumbnails:
        reader = QImageReader(str(path))
        reader.setAutoTransform(True)
        size = reader.size()
        if size.isValid():
            size.scale(QSize(edge, edge), Qt.AspectRatioMode.KeepAspectRatio)
            reader.setScaledSize(size)
        _thumbnails[key] = QPixmap.fromImage(reader.read())
    return _thumbnails[key]


class ScanThread(QThread):
    progressed = Signal(int, int)
    completed = Signal(object)

    def __init__(self, roots: list[Path]) -> None:
        super().__init__()
        self.roots = roots
        self._stop = threading.Event()

    def cancel(self) -> None:
        self._stop.set()

    def run(self) -> None:
        cache = HashCache(default_cache_path())
        try:
            result = scan(self.roots, cache=cache, progress=self.progressed.emit, cancelled=self._stop.is_set)
        finally:
            cache.close()
        self.completed.emit(result)


class PhotoCard(QFrame):
    toggled = Signal(Path, bool)
    keep_requested = Signal(Path)

    def __init__(self, photo: Photo, *, keeper: bool, marked: bool) -> None:
        super().__init__()
        self.setObjectName("card")
        self.setProperty("keeper", keeper)
        self.setFixedWidth(276)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(6)

        image = QLabel()
        image.setObjectName("thumb")
        image.setFixedSize(250, 188)
        image.setAlignment(Qt.AlignmentFlag.AlignCenter)
        image.setPixmap(thumbnail(photo.path, 250))
        image.setCursor(Qt.CursorShape.PointingHandCursor)
        image.setToolTip("Ouvrir la photo")
        image.mousePressEvent = lambda _e: QDesktopServices.openUrl(QUrl.fromLocalFile(str(photo.path)))
        layout.addWidget(image)

        top = QHBoxLayout()
        name = QLabel(self.fontMetrics().elidedText(photo.path.name, Qt.TextElideMode.ElideMiddle, 160))
        name.setStyleSheet("font-weight: 700;")
        top.addWidget(name, 1)
        if keeper:
            badge = QLabel("À garder")
            badge.setObjectName("badge")
            top.addWidget(badge)
        layout.addLayout(top)

        taken = datetime.fromtimestamp(photo.mtime).strftime("%d/%m/%Y")
        details = QLabel(f"{photo.width} × {photo.height} · {human_size(photo.size)} · {taken}")
        details.setProperty("class", "muted")
        layout.addWidget(details)
        folder = QLabel(self.fontMetrics().elidedText(str(photo.path.parent), Qt.TextElideMode.ElideLeft, 228))
        folder.setProperty("class", "muted")
        folder.setToolTip(str(photo.path))
        layout.addWidget(folder)

        if not keeper:
            row = QHBoxLayout()
            check = QCheckBox("Retirer")
            check.setChecked(marked)
            check.toggled.connect(lambda on: self.toggled.emit(photo.path, on))
            row.addWidget(check)
            row.addStretch(1)
            keep = QPushButton("Garder celle-ci")
            keep.setObjectName("link")
            keep.clicked.connect(lambda: self.keep_requested.emit(photo.path))
            row.addWidget(keep)
            layout.addLayout(row)


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Doublon")
        self.resize(1280, 820)
        self.setAcceptDrops(True)
        self.settings = QSettings("Doublon", "Doublon")
        self.roots: list[Path] = [Path(p) for p in self.settings.value("folders", [], list) if Path(p).is_dir()]
        self.photos: list[Photo] = []
        self.errors: list[tuple[Path, str]] = []
        self.groups: list[Group] = []
        self.marked: set[Path] = set()
        self.thread: ScanThread | None = None

        root = QWidget()
        root.setObjectName("root")
        self.setCentralWidget(root)
        outer = QVBoxLayout(root)
        outer.setContentsMargins(20, 18, 20, 16)
        outer.setSpacing(14)
        outer.addLayout(self._header())
        outer.addWidget(self._folders_panel())
        outer.addWidget(self._body(), 1)
        outer.addLayout(self._footer())
        self._refresh_folders()
        self._refresh_all()

    def _header(self) -> QHBoxLayout:
        row = QHBoxLayout()
        title = QLabel("Doublon")
        title.setObjectName("title")
        subtitle = QLabel("Retrouvez les photos en double, même redimensionnées ou recompressées.")
        subtitle.setObjectName("subtitle")
        column = QVBoxLayout()
        column.setSpacing(2)
        column.addWidget(title)
        column.addWidget(subtitle)
        row.addLayout(column, 1)
        return row

    def _folders_panel(self) -> QFrame:
        panel = QFrame()
        panel.setObjectName("panel")
        layout = QHBoxLayout(panel)
        layout.setContentsMargins(14, 12, 14, 12)

        left = QVBoxLayout()
        label = QLabel("DOSSIERS À ANALYSER")
        label.setObjectName("sectionTitle")
        left.addWidget(label)
        self.folder_label = QLabel()
        self.folder_label.setWordWrap(True)
        left.addWidget(self.folder_label)
        layout.addLayout(left, 1)

        add = QPushButton("Ajouter un dossier")
        add.clicked.connect(self._add_folder)
        self.clear_button = QPushButton("Vider")
        self.clear_button.clicked.connect(self._clear_folders)
        self.match = QComboBox()
        for key, text in MATCH_CHOICES:
            self.match.addItem(text, key)
        self.match.setCurrentIndex(2)
        self.match.currentIndexChanged.connect(self._regroup)
        self.scan_button = QPushButton("Analyser")
        self.scan_button.setObjectName("primary")
        self.scan_button.clicked.connect(self._start_scan)
        for widget in (add, self.clear_button, QLabel("Ressemblance"), self.match, self.scan_button):
            layout.addWidget(widget)

        self.progress_box = QWidget()
        progress_layout = QHBoxLayout(self.progress_box)
        progress_layout.setContentsMargins(0, 0, 0, 0)
        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        self.progress.setFixedWidth(160)
        self.progress_text = QLabel()
        cancel = QPushButton("Annuler")
        cancel.clicked.connect(self._cancel_scan)
        for widget in (self.progress, self.progress_text, cancel):
            progress_layout.addWidget(widget)
        self.progress_box.hide()
        layout.addWidget(self.progress_box)
        return panel

    def _body(self) -> QSplitter:
        splitter = QSplitter()
        splitter.setChildrenCollapsible(False)
        self.group_list = QListWidget()
        self.group_list.setIconSize(QSize(48, 48))
        self.group_list.setMinimumWidth(270)
        self.group_list.currentRowChanged.connect(self._show_group)
        splitter.addWidget(self.group_list)

        self.detail = QScrollArea()
        self.detail.setWidgetResizable(True)
        splitter.addWidget(self.detail)
        splitter.setSizes([300, 980])
        return splitter

    def _footer(self) -> QHBoxLayout:
        row = QHBoxLayout()
        self.summary = QLabel()
        row.addWidget(self.summary, 1)
        self.export_button = QPushButton("Exporter le rapport")
        self.export_button.clicked.connect(self._export)
        self.move_button = QPushButton("Déplacer vers un dossier…")
        self.move_button.clicked.connect(self._move_marked)
        self.trash_button = QPushButton("Mettre à la corbeille")
        self.trash_button.setObjectName("danger")
        self.trash_button.clicked.connect(self._trash_marked)
        for widget in (self.export_button, self.move_button, self.trash_button):
            row.addWidget(widget)
        return row

    def dragEnterEvent(self, event) -> None:
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event) -> None:
        for url in event.mimeData().urls():
            path = Path(url.toLocalFile())
            if path.is_dir():
                self._add_root(path)

    def _add_folder(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Choisir un dossier de photos")
        if folder:
            self._add_root(Path(folder))

    def _add_root(self, path: Path) -> None:
        path = path.resolve()
        if path not in self.roots:
            self.roots.append(path)
            self._refresh_folders()

    def _clear_folders(self) -> None:
        self.roots.clear()
        self._refresh_folders()

    def _refresh_folders(self) -> None:
        self.settings.setValue("folders", [str(p) for p in self.roots])
        if self.roots:
            self.folder_label.setText("   ·   ".join(str(p) for p in self.roots))
        else:
            self.folder_label.setText("Aucun dossier. Ajoutez-en un ou glissez-le dans la fenêtre.")
        idle = self.thread is None
        self.scan_button.setEnabled(bool(self.roots) and idle)
        self.clear_button.setEnabled(bool(self.roots) and idle)

    def _start_scan(self) -> None:
        self.thread = ScanThread(list(self.roots))
        self.thread.progressed.connect(self._on_progress)
        self.thread.completed.connect(self._on_scanned)
        self.progress.setRange(0, 0)
        self.progress_text.setText("Recherche des photos…")
        self.progress_box.show()
        self._refresh_folders()
        self.thread.start()

    def _cancel_scan(self) -> None:
        if self.thread:
            self.thread.cancel()

    def _on_progress(self, done: int, total: int) -> None:
        self.progress.setRange(0, max(total, 1))
        self.progress.setValue(done)
        self.progress_text.setText(f"{done} / {total} photos")

    def _on_scanned(self, result: ScanResult) -> None:
        if self.thread:
            self.thread.wait()
        self.thread = None
        self.progress_box.hide()
        self._refresh_folders()
        self.photos, self.errors = result.photos, result.errors
        self._regroup()
        if result.cancelled:
            self.summary.setText(self.summary.text() + "   ·   analyse interrompue")

    def _regroup(self, *_args) -> None:
        key = self.match.currentData()
        self.groups = find_groups(self.photos, None if key == "exact" else PRESETS[key])
        self.marked = {p.path for g in self.groups for p in g.extras}
        self._refresh_all()

    def _refresh_all(self, keep_row: int = 0) -> None:
        self.group_list.blockSignals(True)
        self.group_list.clear()
        for group in self.groups:
            text = f"{len(group.photos)} {KIND_LABELS[group.kind]}\n{human_size(group.reclaimable)} à libérer"
            item = QListWidgetItem(QIcon(thumbnail(group.keeper.path, 96)), text)
            self.group_list.addItem(item)
        self.group_list.blockSignals(False)
        if self.groups:
            self.group_list.setCurrentRow(min(keep_row, len(self.groups) - 1))
        else:
            self._show_group(-1)
        self._refresh_summary()

    def _refresh_summary(self) -> None:
        marked = [p for g in self.groups for p in g.extras if p.path in self.marked]
        parts = []
        if self.photos:
            parts.append(f"{len(self.photos)} photos analysées")
            parts.append(f"{len(self.groups)} groupes")
            parts.append(f"{len(marked)} à retirer ({human_size(sum(p.size for p in marked))})")
        if self.errors:
            parts.append(f"{len(self.errors)} fichiers ignorés")
            self.summary.setToolTip("\n".join(f"{p}: {reason}" for p, reason in self.errors[:30]))
        self.summary.setText("   ·   ".join(parts))
        for button in (self.move_button, self.trash_button):
            button.setEnabled(bool(marked))
        self.export_button.setEnabled(bool(self.groups))

    def _show_group(self, row: int) -> None:
        container = QWidget()
        container.setObjectName("detail")
        layout = QVBoxLayout(container)
        layout.setContentsMargins(16, 4, 4, 4)
        if row < 0 or row >= len(self.groups):
            layout.addStretch(1)
            empty = QLabel(self._empty_text())
            empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
            empty.setProperty("class", "muted")
            empty.setWordWrap(True)
            layout.addWidget(empty)
            layout.addStretch(2)
            self.detail.setWidget(container)
            return

        group = self.groups[row]
        heading = QLabel(f"{len(group.photos)} {KIND_LABELS[group.kind]}")
        heading.setStyleSheet("font-size: 16px; font-weight: 700;")
        hint = QLabel(
            "La meilleure version est gardée : plus grande résolution, puis fichier le moins compressé. "
            "Cochez ce qui doit partir."
        )
        hint.setProperty("class", "muted")
        hint.setWordWrap(True)
        layout.addWidget(heading)
        layout.addWidget(hint)

        grid = QGridLayout()
        grid.setSpacing(14)
        columns = max(1, (self.detail.viewport().width() - 20) // 290)
        for index, photo in enumerate(group.photos):
            card = PhotoCard(photo, keeper=index == 0, marked=photo.path in self.marked)
            card.toggled.connect(self._toggle)
            card.keep_requested.connect(lambda path, r=row: self._make_keeper(r, path))
            grid.addWidget(card, index // columns, index % columns, Qt.AlignmentFlag.AlignTop)
        grid.setColumnStretch(columns, 1)
        layout.addLayout(grid)
        layout.addStretch(1)
        self.detail.setWidget(container)

    def _empty_text(self) -> str:
        if self.thread:
            return "Analyse en cours…"
        if self.photos:
            return "Aucun doublon trouvé dans ces dossiers."
        return "Ajoutez un dossier de photos puis lancez l'analyse.\nRien n'est supprimé sans votre accord."

    def _toggle(self, path: Path, on: bool) -> None:
        (self.marked.add if on else self.marked.discard)(path)
        self._refresh_summary()

    def _make_keeper(self, row: int, path: Path) -> None:
        group = self.groups[row]
        chosen = next(p for p in group.photos if p.path == path)
        rest = sorted((p for p in group.photos if p is not chosen), key=keeper_rank)
        group.photos = [chosen, *rest]
        self.marked.discard(path)
        self.marked |= {p.path for p in rest}
        self._show_group(row)
        self._refresh_summary()

    def _marked_photos(self) -> list[Photo]:
        return [p for g in self.groups for p in g.extras if p.path in self.marked]

    def _confirm(self, text: str) -> bool:
        answer = QMessageBox.question(self, "Doublon", text, QMessageBox.Yes | QMessageBox.Cancel)
        return answer == QMessageBox.Yes

    def _trash_marked(self) -> None:
        photos = self._marked_photos()
        size = human_size(sum(p.size for p in photos))
        if self._confirm(f"Mettre {len(photos)} photos à la corbeille ({size}) ?\nVous pourrez les y récupérer."):
            self._apply(move_to_trash(p.path for p in photos))

    def _move_marked(self) -> None:
        target = QFileDialog.getExistingDirectory(self, "Où déplacer les doublons ?")
        if not target:
            return
        photos = self._marked_photos()
        if self._confirm(f"Déplacer {len(photos)} photos vers {target} ?\nLeurs sous-dossiers sont conservés."):
            self._apply(move_to_folder((p.path for p in photos), Path(target), self.roots))

    def _apply(self, result: MoveResult) -> None:
        gone = {source for source, _ in result.moved}
        self.photos = [p for p in self.photos if p.path not in gone]
        self.marked -= gone
        row = self.group_list.currentRow()
        key = self.match.currentData()
        self.groups = find_groups(self.photos, None if key == "exact" else PRESETS[key])
        self._refresh_all(keep_row=max(row, 0))
        if result.errors:
            details = "\n".join(f"{p.name}: {reason}" for p, reason in result.errors[:10])
            QMessageBox.warning(
                self, "Doublon", f"{len(result.errors)} photos n'ont pas pu être retirées.\n\n{details}"
            )

    def _export(self) -> None:
        target, _ = QFileDialog.getSaveFileName(self, "Exporter le rapport", "doublons.csv", "CSV (*.csv)")
        if target:
            with open(target, "w", newline="", encoding="utf-8") as out:
                write_report(self.groups, out)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if self.groups:
            self._show_group(self.group_list.currentRow())

    def closeEvent(self, event) -> None:
        if self.thread:
            self.thread.cancel()
            self.thread.wait()
        super().closeEvent(event)


def main() -> None:
    app = QApplication(sys.argv)
    app.setApplicationName("Doublon")
    app.setStyleSheet(STYLE)
    window = MainWindow()
    window.show()
    sys.exit(app.exec())
