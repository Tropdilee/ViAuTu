"""Background tasks (QThread), so the interface always stays responsive."""

import os
import shutil
import traceback
from pathlib import Path

from PyQt6.QtCore import QThread, pyqtSignal

from . import analyzer, engine, optimizer, quality
from .engine import Cancelled, FFmpegRunner
from .i18n import tr


def _err(e):
    return str(e) or e.__class__.__name__


class AnalyzeWorker(QThread):
    progress = pyqtSignal(float)
    done = pyqtSignal(object, object, object)       # analysis, recommended settings, findings
    failed = pyqtSignal(str)

    def __init__(self, path):
        super().__init__()
        self.path = path

    def run(self):
        try:
            a = analyzer.analyze(self.path, progress=self.progress.emit)
            s, findings = analyzer.recommend(a)
            self.done.emit(a, s, findings)
        except Exception as e:
            traceback.print_exc()
            self.failed.emit(_err(e))


class TuneWorker(QThread):
    progress = pyqtSignal(float)
    log = pyqtSignal(str)
    done = pyqtSignal(object, object)               # settings, report
    failed = pyqtSignal(str)

    def __init__(self, path, analysis, base):
        super().__init__()
        self.path, self.analysis, self.base = path, analysis, base
        self.cancelled = False

    def cancel(self):
        self.cancelled = True

    def run(self):
        try:
            s, report = optimizer.fine_tune(self.path, self.analysis, self.base, progress=self.progress.emit,
                                            log=self.log.emit, cancelled=lambda: self.cancelled)
            self.done.emit(s, report)
        except Cancelled:
            self.failed.emit(tr("Geannuleerd."))
        except Exception as e:
            traceback.print_exc()
            self.failed.emit(_err(e))


class PreviewWorker(QThread):
    rendered = pyqtSignal(str, str)
    metrics = pyqtSignal(object, object)            # before, after (dicts)
    failed = pyqtSignal(str)

    def __init__(self, path, start, duration, settings, match, outdir, with_metrics=True, monitor=False,
                 dnsmos=True):
        super().__init__()
        self.dnsmos = dnsmos          # off in light mode: the quality model needs up to 1 GB
        self.path, self.start_t, self.duration = path, start, duration
        self.settings, self.match, self.outdir = settings, match, outdir
        self.with_metrics, self.monitor = with_metrics and not monitor, monitor
        self.runner = FFmpegRunner()

    def cancel(self):
        self.runner.cancel()

    def _measure(self, path, wav_for_quality):
        a = analyzer.analyze(path)
        m = {
            "lufs": a.integrated_lufs,
            "snr": a.snr_db,
            "presence": a.presence_deficit_db,
            "spread": a.speech_spread_db,
            "analysis": a,
        }
        if quality.available() and self.dnsmos:
            try:
                m["dnsmos"] = quality.score_file(wav_for_quality)
            except Exception:
                m["dnsmos"] = None
        return m

    def run(self):
        try:
            os.makedirs(self.outdir, exist_ok=True)
            src, proc = engine.render_preview(self.runner, self.path, self.start_t, self.duration,
                                              self.settings, self.outdir, self.match, monitor=self.monitor)
            self.rendered.emit(src, proc)
            if self.with_metrics:
                raw = os.path.join(self.outdir, "a_raw.wav")
                before = self._measure(raw, raw)
                after = self._measure(proc, proc)
                self.metrics.emit(before, after)
        except Cancelled:
            pass
        except Exception as e:
            traceback.print_exc()
            self.failed.emit(_err(e))


class ThumbWorker(QThread):
    done = pyqtSignal(str, str)                     # png path ("" on failure), input it belongs to

    def __init__(self, path, duration, out_png):
        super().__init__()
        self.path, self.duration, self.out_png = path, duration, out_png

    def run(self):
        try:
            res = engine.thumbnail_strip(self.path, self.duration, self.out_png, count=40, height=72)
        except Exception:
            traceback.print_exc()
            res = None
        self.done.emit(res or "", self.path)


class ExportWorker(QThread):
    progress = pyqtSignal(float)
    stage = pyqtSignal(str)
    log = pyqtSignal(str)
    done = pyqtSignal(str, list)
    failed = pyqtSignal(str)

    def __init__(self, path, output, settings, ts, cuts=None):
        super().__init__()
        self.path, self.output, self.settings, self.ts, self.cuts = path, output, settings, ts, cuts
        self.runner = FFmpegRunner(log=self.log.emit)

    def cancel(self):
        self.runner.cancel()

    def run(self):
        try:
            out, transcripts = engine.process_video(self.runner, self.path, self.output, self.settings, self.ts,
                                                    progress=self.progress.emit, stage=self.stage.emit,
                                                    cuts=self.cuts)
            self.done.emit(out, transcripts)
        except Cancelled:
            self.failed.emit(tr("Geannuleerd."))
        except Exception as e:
            traceback.print_exc()
            self.failed.emit(_err(e))


class BatchWorker(QThread):
    row_status = pyqtSignal(int, str, str)          # row, status, colour level
    row_progress = pyqtSignal(int, float)
    overall = pyqtSignal(float)
    log = pyqtSignal(str)
    finished_all = pyqtSignal(int, int)             # succeeded, failed

    def __init__(self, jobs, base, ts, auto=True, fine=False, skip_existing=True):
        super().__init__()
        self.jobs, self.base, self.ts = jobs, base, ts
        self.auto, self.fine, self.skip_existing = auto, fine, skip_existing
        self.cancelled = False
        self.runner = FFmpegRunner(log=self.log.emit)

    def cancel(self):
        self.cancelled = True
        self.runner.cancel()

    def run(self):
        ok = fail = 0
        total = len(self.jobs)
        for n, (row, src, out) in enumerate(self.jobs):
            if self.cancelled:
                self.row_status.emit(row, tr("Overgeslagen"), "info")
                continue
            base_frac = n / total
            try:
                if self.skip_existing and Path(out).exists():
                    self.row_status.emit(row, tr("Bestaat al"), "info")
                    self.row_progress.emit(row, 1.0)
                    continue
                self.log.emit(f"── {Path(src).name}")
                self.row_status.emit(row, tr("Analyseren…"), "info")
                a = analyzer.analyze(src)
                rec, _ = analyzer.recommend(a)
                s = rec if self.auto else analyzer.adapt_levels(self.base, rec)
                s.sample_rate, s.audio_bitrate_k = self.base.sample_rate, self.base.audio_bitrate_k
                if self.fine:
                    self.row_status.emit(row, tr("AI-afstemming…"), "info")
                    s, report = optimizer.fine_tune(
                        src, a, s, progress=lambda f: self.row_progress.emit(row, f * 0.4),
                        cancelled=lambda: self.cancelled)
                    self.log.emit(tr("AI-afstemming: {a} → {b}").format(a=f"{report.start['ovrl']:.2f}",
                                                                         b=f"{report.final['ovrl']:.2f}"))
                self.row_status.emit(row, tr("Verwerken…"), "info")
                offset = 0.4 if self.fine else 0.0

                def prog(f, row=row, offset=offset, base_frac=base_frac):
                    frac = offset + f * (1 - offset)
                    self.row_progress.emit(row, frac)
                    self.overall.emit(base_frac + frac / total)

                engine.process_video(self.runner, src, out, s, self.ts, progress=prog)
                lufs = f"{a.integrated_lufs:.0f} → {s.target_lufs:.0f} LUFS" if a.integrated_lufs else tr("klaar")
                self.row_status.emit(row, f"✓ {lufs}", "ok")
                self.row_progress.emit(row, 1.0)
                ok += 1
            except Cancelled:
                self.row_status.emit(row, tr("Geannuleerd"), "warn")
            except Exception as e:
                traceback.print_exc()
                self.row_status.emit(row, tr("Fout: {e}").format(e=_err(e).splitlines()[0][:80]), "bad")
                self.log.emit(tr("Fout bij {name}: {e}").format(name=Path(src).name, e=_err(e)))
                fail += 1
        self.overall.emit(1.0)
        self.finished_all.emit(ok, fail)


def cleanup_dir(path):
    shutil.rmtree(path, ignore_errors=True)
