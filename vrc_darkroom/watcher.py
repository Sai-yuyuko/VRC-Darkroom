"""Asynchronous folder watcher with VRCX settle delay and (path, size, mtime) dedup."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import queue
import threading
import time
from pathlib import Path
from typing import Callable, Optional

from PIL import Image
from watchdog.events import FileSystemEventHandler
from watchdog.observers import Observer

from .config import OptimizerConfig
from .engine import PRESET_DISPLAY_LABELS, VALID_EXTENSIONS, ImageOptimizer


_SCENE_LABELS = {
    "zh": {"illuminated_night": "灯光夜景", "dusk": "黄昏", "daylight": "日间", "sunset": "夕阳逆光", "backlit": "逆光",
           "night": "夜景", "neon": "霓虹", "high_key": "高调",
           "haze": "低对比", "cutout": "透明立绘"},
    "ja": {"illuminated_night": "夜間照明", "dusk": "薄暮", "daylight": "日中", "sunset": "夕景", "backlit": "逆光",
           "night": "夜景", "neon": "ネオン", "high_key": "ハイキー",
           "haze": "低コントラスト", "cutout": "切り抜き"},
}


def wait_until_file_ready(
    file_path: Path,
    timeout: float = 15.0,
    settle_seconds: float = 1.2,
) -> bool:
    """Wait until file size and mtime_ns settle and Pillow verifies the image.

    The settle window ensures external tools such as VRCX finish appending PNG
    metadata after VRChat writes the initial image file.
    """
    deadline = time.monotonic() + timeout
    last_sig: Optional[tuple[int, int]] = None
    stable_since: Optional[float] = None

    while time.monotonic() < deadline:
        if not file_path.exists():
            return False
        try:
            st = file_path.stat()
            sig = (st.st_size, st.st_mtime_ns)
            if st.st_size > 0 and sig == last_sig:
                if stable_since is None:
                    stable_since = time.monotonic()
                if time.monotonic() - stable_since >= settle_seconds:
                    with Image.open(file_path) as img:
                        img.verify()
                    return True
            else:
                last_sig = sig
                stable_since = time.monotonic() if st.st_size > 0 else None
        except Exception:
            stable_since = None
        time.sleep(0.25)
    return False


class _WatchdogHandler(FileSystemEventHandler):
    """Watchdog event adapter that filters extensions and prevents output loops."""

    def __init__(self, enqueue_fn: Callable[[Path], None], output_dir: Path):
        self._enqueue = enqueue_fn
        self._output_dir = output_dir.resolve()

    def _maybe_enqueue(self, path_str: str) -> None:
        path = Path(path_str)
        if path.suffix.lower() not in VALID_EXTENSIONS:
            return
        try:
            resolved = path.resolve()
            if resolved == self._output_dir or resolved.is_relative_to(
                self._output_dir
            ):
                return
        except OSError:
            return
        self._enqueue(path)

    def on_created(self, event) -> None:
        if not event.is_directory:
            self._maybe_enqueue(event.src_path)

    def on_moved(self, event) -> None:
        if not event.is_directory:
            self._maybe_enqueue(event.dest_path)


class VRChatPhotoWatcher:
    """Background folder watcher and asynchronous image-processing queue."""

    def __init__(
        self,
        config: OptimizerConfig,
        on_event: Optional[Callable[[str, str], None]] = None,
        on_processed: Optional[Callable[[int], None]] = None,
    ):
        self.config = config
        self.optimizer = ImageOptimizer(config)
        self._on_event = on_event or (lambda level, msg: print(f"[{level}] {msg}"))
        self._on_processed = on_processed
        self._waiters = None
        self._queue: queue.Queue[Optional[tuple[Path, str, tuple[int, int]]]] = queue.Queue()
        self._in_flight: set[str] = set()
        self._processed: dict[str, tuple[int, int, float]] = {}
        self._stop_lock = threading.Lock()
        self._state_lock = threading.Lock()
        self._observer: Optional[Observer] = None
        self._worker: Optional[threading.Thread] = None
        self._running = False
        self.processed_count = 0

    @property
    def is_running(self) -> bool:
        return self._running

    def _emit(self, level: str, message: str) -> None:
        self._on_event(level, message)

    def _enqueue(self, path: Path) -> None:
        try:
            key = str(path.resolve())
        except OSError:
            return
        with self._state_lock:
            if key in self._in_flight:
                return
            self._in_flight.add(key)
            if self._waiters is None:
                self._in_flight.discard(key)
                return
            self._waiters.submit(self._prepare, path, key)

    def _prepare(self, path: Path, key: str) -> None:
        try:
            if wait_until_file_ready(path, self.config.file_ready_timeout,
                                     self.config.settle_seconds):
                st = path.stat()
                self._queue.put((path, key, (st.st_size, st.st_mtime_ns)))
                return
            self._emit("WARN", f"Timed out waiting for file: {path.name}")
        except Exception as exc:
            self._emit("ERROR", f"Cannot read {path.name}: {exc}")
        with self._state_lock:
            self._in_flight.discard(key)

    def _emit_skip(self, filename: str, batch: bool = False) -> None:
        if self.optimizer.last_skip_reason == "no_op":
            if self.optimizer.last_watermark_warning:
                self._emit("WARN", self.optimizer.last_watermark_warning)
            lang = self.optimizer.config.language
            msg = {
                "zh": f"未启用任何处理项，已跳过: {filename}",
                "ja": f"処理オプションが未設定のためスキップしました: {filename}",
            }.get(lang, f"No processing options enabled, skipped: {filename}")
            self._emit("SKIP", msg)
            return
        prefix = "Batch skipped (size): " if batch else f"Resolution mismatch (expected {self.config.target_size}): "
        self._emit("SKIP", f"{prefix}{filename}")

    def _report_scene(self) -> None:
        scene = self.optimizer.last_scene
        cfg = self.optimizer.config
        if scene:
            factor = scene.strength if cfg.auto_strength else 1
            name = _SCENE_LABELS.get(cfg.language, {}).get(scene.name, scene.name)
            dark, bright = {"zh": ("暗部", "高光"), "ja": ("暗部", "ハイライト")}.get(
                cfg.language, ("shadows", "highlights"))
            protection = scene.protection(cfg)
            label = {"zh": "强光保护", "ja": "ハイライト保護"}.get(cfg.language, "Highlight protection")
            suffix = f" | {label} {protection:.0%}" if protection >= .005 else ""
            self._emit("INFO", f"Airy v3.8 · {PRESET_DISPLAY_LABELS[cfg.style]} | {name} | "
                       f"{factor * cfg.strength_scale:.2f}x | "
                       f"{dark} {scene.shadows:.0%} | {bright} {scene.highlights:.0%}{suffix}")

    def _worker_loop(self) -> None:
        while True:
            item = self._queue.get()
            if item is None:
                self._queue.task_done()
                break

            item, key, verified = item
            try:
                st = item.stat()
                if (st.st_size, st.st_mtime_ns) != verified:
                    if not wait_until_file_ready(item, self.config.file_ready_timeout,
                                                 self.config.settle_seconds):
                        self._emit("WARN", f"File changed again: {item.name}")
                        continue
                    st = item.stat()
                now = time.monotonic()
                with self._state_lock:
                    self._processed = {
                        k: v for k, v in self._processed.items() if now - v[2] < 300.0
                    }
                    prev = self._processed.get(key)
                    if (
                        prev is not None
                        and prev[0] == st.st_size
                        and prev[1] == st.st_mtime_ns
                        and (now - prev[2]) < 60.0
                    ):
                        continue

                self.optimizer.config = self.config
                outputs = self.optimizer.process_file(item)
                with self._state_lock:
                    self._processed[key] = (st.st_size, st.st_mtime_ns, time.monotonic())

                if outputs is None:
                    self._emit_skip(item.name)
                else:
                    self._report_scene()
                    if self.optimizer.last_watermark_warning:
                        self._emit("WARN", self.optimizer.last_watermark_warning)
                    self.processed_count += 1
                    if self._on_processed is not None:
                        self._on_processed(self.processed_count)
                    names = ", ".join(str(p) for p in outputs)
                    self._emit("OK", f"Optimized -> {names}")
            except Exception as exc:
                self._emit("ERROR", f"Failed to process ({item.name}): {exc}")
            finally:
                with self._state_lock:
                    self._in_flight.discard(key)
                self._queue.task_done()

    def start(self) -> None:
        """Start the background worker thread and watchdog observer."""
        if self._running:
            return
        if self.config.watch_dir.resolve().is_relative_to(self.config.output_dir.resolve()):
            raise ValueError("Output cannot contain or equal the watch folder")
        if not self.config.watch_dir.is_dir():
            raise FileNotFoundError(
                f"Watch directory does not exist: {self.config.watch_dir}"
            )
        self.config.output_dir.mkdir(parents=True, exist_ok=True)

        self._waiters = ThreadPoolExecutor(max_workers=8, thread_name_prefix="settle")
        self._running = True
        self._worker = threading.Thread(target=self._worker_loop, daemon=True)
        self._worker.start()

        handler = _WatchdogHandler(self._enqueue, self.config.output_dir)
        self._observer = Observer()
        self._observer.schedule(handler, str(self.config.watch_dir), recursive=True)
        try:
            self._observer.start()
        except Exception:
            self._observer = None
            self.stop()
            raise
        self._emit(
            "INFO",
            (
                f"Watching: {self.config.watch_dir} | Style: {self.config.style} | "
                f"Target size: {self.config.target_size or 'All'}"
            ),
        )

    def stop(self) -> None:
        """Stop the watchdog observer and drain the worker thread."""
        with self._stop_lock:
            self._drain()

    def _drain(self) -> None:
        if not self._running:
            return
        if self._observer:
            self._observer.stop()
            self._observer.join()
            self._observer = None
        with self._state_lock:
            waiters, self._waiters = self._waiters, None
        waiters.shutdown(wait=True)
        self._queue.put(None)
        if self._worker:
            self._worker.join()
            self._worker = None
        self._running = False
        self._emit("INFO", "Watcher stopped.")

    def process_single_file(self, src_path: Path) -> Optional[list[Path]]:
        """Synchronously process a single photo (used for manual testing)."""
        try:
            outputs = self.optimizer.process_file(src_path)
        except (OSError, ValueError) as exc:
            self._emit("ERROR", f"Failed to process {src_path.name}: {exc}")
            return None
        if outputs is None:
            self._emit_skip(src_path.name)
        else:
            self._report_scene()
            if self.optimizer.last_watermark_warning:
                self._emit("WARN", self.optimizer.last_watermark_warning)
            self.processed_count += 1
            if self._on_processed is not None:
                self._on_processed(self.processed_count)
            names = ", ".join(str(p) for p in outputs)
            self._emit("OK", f"Optimized -> {names}")
        return outputs

    def batch_process_folder(
        self,
        folder: Path,
        on_progress: Optional[Callable[[int, int], None]] = None,
    ) -> tuple[int, int]:
        """Batch-process all matching images inside ``folder`` recursively."""
        output_resolved = self.config.output_dir.resolve()
        files = [
            p
            for p in folder.rglob("*")
            if p.is_file()
            and p.suffix.lower() in VALID_EXTENSIONS
            and not p.resolve().is_relative_to(output_resolved)
        ]
        total = len(files)
        processed = 0
        for idx, file_path in enumerate(files, start=1):
            try:
                outputs = self.optimizer.process_file(file_path)
                if outputs is not None:
                    processed += 1
                    self._report_scene()
                    if self.optimizer.last_watermark_warning:
                        self._emit("WARN", self.optimizer.last_watermark_warning)
                    self.processed_count += 1
                    if self._on_processed is not None:
                        self._on_processed(self.processed_count)
                    self._emit("OK", f"Batch optimized: {file_path.name}")
                else:
                    self._emit_skip(file_path.name, batch=True)
            except Exception as exc:
                self._emit("ERROR", f"Batch error ({file_path.name}): {exc}")
            if on_progress is not None:
                on_progress(idx, total)
        self._emit("INFO", f"Batch complete: {processed}/{total} photos optimized.")
        return processed, total
