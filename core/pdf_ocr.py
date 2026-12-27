"""
Reading a scanned PDF with what Windows itself has: its PDF renderer and its text recognition (Windows.Data.Pdf, Windows.Media.Ocr).

Nothing leaves the computer, nothing is installed. The words are what the machine saw, so a digit can be wrong: whoever shows such a text
says that it came from a scan. Where Windows cannot do it (another system, no recognition language), available() is False and the
page stays "no text", as before.
"""
from __future__ import annotations

import json
import os
import subprocess
import threading
from pathlib import Path

MARK = "taranmış"
_lock = threading.Lock()                       # one at a time: it uses every core it finds
_known: dict[str, object] = {}
_HEAD = r"""
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding $false
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null = [Windows.Storage.StorageFile, Windows.Storage, ContentType = WindowsRuntime]
$null = [Windows.Data.Pdf.PdfDocument, Windows.Data.Pdf, ContentType = WindowsRuntime]
$null = [Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType = WindowsRuntime]
$null = [Windows.Graphics.Imaging.BitmapDecoder, Windows.Graphics, ContentType = WindowsRuntime]
$null = [Windows.Storage.Streams.InMemoryRandomAccessStream, Windows.Storage.Streams, ContentType = WindowsRuntime]
$null = [Windows.Globalization.Language, Windows.Globalization, ContentType = WindowsRuntime]
$ways = [System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 }
$withResult = $ways | Where-Object { $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' } | Select-Object -First 1
$without = $ways | Where-Object { $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncAction' } | Select-Object -First 1
function Got($op, $type) { $t = $withResult.MakeGenericMethod($type).Invoke($null, @($op)); $t.Wait(); $t.Result }
function Done($op) { $without.Invoke($null, @($op)).Wait() }
$engine = $null
foreach ($code in 'tr', 'tr-TR') { if (-not $engine) { $engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage((New-Object Windows.Globalization.Language $code)) } }
if (-not $engine) { $engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages() }
if (-not $engine) { $l = [Windows.Media.Ocr.OcrEngine]::AvailableRecognizerLanguages | Select-Object -First 1; if ($l) { $engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage($l) } }
if (-not $engine) { @{ language = '' } | ConvertTo-Json -Compress; exit 0 }
@{ language = $engine.RecognizerLanguage.LanguageTag } | ConvertTo-Json -Compress
"""
_PAGES = r"""
$file = Got ([Windows.Storage.StorageFile]::GetFileFromPathAsync($env:FRIDAY_OCR_FILE)) ([Windows.Storage.StorageFile])
$doc = Got ([Windows.Data.Pdf.PdfDocument]::LoadFromFileAsync($file)) ([Windows.Data.Pdf.PdfDocument])
$most = [Math]::Min(3200, [int][Windows.Media.Ocr.OcrEngine]::MaxImageDimension)
foreach ($n in $env:FRIDAY_OCR_PAGES.Split(',')) {
  $i = [int]$n
  try {
    $page = $doc.GetPage([uint32]($i - 1))
    $scale = [Math]::Min(3.0, $most / [Math]::Max($page.Size.Width, $page.Size.Height))
    $how = New-Object Windows.Data.Pdf.PdfPageRenderOptions
    $how.DestinationWidth = [uint32]($page.Size.Width * $scale)
    $how.DestinationHeight = [uint32]($page.Size.Height * $scale)
    $s = New-Object Windows.Storage.Streams.InMemoryRandomAccessStream
    Done ($page.RenderToStreamAsync($s, $how))
    $decoder = Got ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($s)) ([Windows.Graphics.Imaging.BitmapDecoder])
    $bitmap = Got ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
    $seen = Got ($engine.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult])
    @{ page = $i; lines = @($seen.Lines | ForEach-Object { $_.Text }) } | ConvertTo-Json -Compress
    $bitmap.Dispose(); $s.Dispose(); $page.Dispose()
  } catch { @{ page = $i; error = "$($_.Exception.Message)" } | ConvertTo-Json -Compress }
}
"""

_PICTURE = r"""
$null = [Windows.Storage.Streams.IRandomAccessStream, Windows.Storage.Streams, ContentType = WindowsRuntime]
$file = Got ([Windows.Storage.StorageFile]::GetFileFromPathAsync($env:FRIDAY_OCR_FILE)) ([Windows.Storage.StorageFile])
$s = Got ($file.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream])
$decoder = Got ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($s)) ([Windows.Graphics.Imaging.BitmapDecoder])
$bitmap = Got ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
$seen = Got ($engine.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult])
@{ page = 1; lines = @($seen.Lines | ForEach-Object { $_.Text }) } | ConvertTo-Json -Compress
"""
_SIDE = 2560                                   # Windows takes no picture larger than this on some computers


def _run(script: str, env: dict | None = None, timeout: float = 60) -> list[dict]:
    from core.redact import clean_env
    # Windows PowerShell 5.1 and not pwsh: only the old one can reach these parts of Windows by itself
    exe = Path(os.environ.get("SystemRoot") or r"C:\Windows") / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"
    out = subprocess.run([str(exe), "-NoProfile", "-NonInteractive", "-Command", script],
                         stdin=subprocess.DEVNULL, capture_output=True, timeout=timeout, env=clean_env(**(env or {})), creationflags=subprocess.CREATE_NO_WINDOW)
    rows = []
    for line in out.stdout.decode("utf-8", "replace").splitlines():
        if line.lstrip().startswith("{"):
            rows.append(json.loads(line))
    if not rows:
        raise RuntimeError("Windows yazı tanıma çalışmadı: " + " ".join(out.stderr.decode("utf-8", "replace").split())[:200])
    return rows


def language() -> str:
    """The recognition language Windows offers ("tr", "en-US"), or '' when it has none or this is not Windows. Asked once a run."""
    if os.name != "nt":
        return ""
    with _lock:
        if "language" not in _known:
            try:
                _known["language"] = str(_run(_HEAD)[0].get("language") or "")
            except Exception as exc:
                print(f"[OCR] {exc}")
                _known["language"] = ""
        return str(_known["language"])


def available() -> bool:
    return bool(language())


def read_picture(picture, timeout: float = 25) -> str:
    """What is written in a picture (bytes of one, or a Pillow image), "" when nothing is or this computer cannot read it. It does not
    wait for a long scan that is being read: whoever asks is in the middle of a conversation."""
    if not available():
        return ""
    import io
    import tempfile

    from PIL import Image
    fd, name = tempfile.mkstemp(suffix=".png", prefix="friday-yazi-")
    os.close(fd)
    try:
        im = Image.open(io.BytesIO(picture)) if isinstance(picture, (bytes, bytearray)) else picture
        im = im.convert("RGB")
        if min(im.size) < 40:                                      # Windows refuses the very small ones
            return ""
        im.thumbnail((_SIDE, _SIDE))
        im.save(name, compress_level=1)
        rows = _run(_HEAD + _PICTURE, {"FRIDAY_OCR_FILE": str(Path(name).resolve())}, timeout=timeout)
        return "\n".join(str(x) for row in rows if "page" in row for x in row.get("lines") or [])
    except Exception as exc:                                       # a picture nobody can read is one without words
        print(f"[OCR] {str(exc)[:160]}")
        return ""
    finally:
        try:
            os.unlink(name)
        except OSError as exc:
            print(f"[OCR] {exc}")


_PLACES = r"""
$null = [Windows.Storage.Streams.IRandomAccessStream, Windows.Storage.Streams, ContentType = WindowsRuntime]
while ($null -ne ($path = [Console]::In.ReadLine())) {
  try {
    $file = Got ([Windows.Storage.StorageFile]::GetFileFromPathAsync($path)) ([Windows.Storage.StorageFile])
    $s = Got ($file.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream])
    $decoder = Got ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($s)) ([Windows.Graphics.Imaging.BitmapDecoder])
    $bitmap = Got ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
    $seen = Got ($engine.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult])
    $lines = @($seen.Lines | ForEach-Object {
      $l = 1e9; $t = 1e9; $r = 0; $b = 0
      foreach ($w in $_.Words) { $q = $w.BoundingRect; $l = [Math]::Min($l, $q.X); $t = [Math]::Min($t, $q.Y); $r = [Math]::Max($r, $q.X + $q.Width); $b = [Math]::Max($b, $q.Y + $q.Height) }
      @{ text = $_.Text; box = @([int]$l, [int]$t, [int]($r - $l), [int]($b - $t)) } })
    @{ lines = $lines } | ConvertTo-Json -Compress -Depth 4
    $bitmap.Dispose(); $s.Dispose()
  } catch { @{ error = "$($_.Exception.Message)" } | ConvertTo-Json -Compress }
}
"""


class _Reader:
    """Windows' text recognition kept open: starting it takes a second or more, one picture a fraction of that."""

    def __init__(self):
        self.proc, self.lines, self.mu = None, None, threading.Lock()

    def _start(self) -> None:
        import queue

        from core.redact import clean_env
        exe = Path(os.environ.get("SystemRoot") or r"C:\Windows") / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"
        proc = subprocess.Popen([str(exe), "-NoProfile", "-NonInteractive", "-Command", _HEAD + _PLACES], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                env=clean_env(), creationflags=subprocess.CREATE_NO_WINDOW)
        lines: queue.Queue = queue.Queue()

        def pump():
            for raw in proc.stdout:
                text = raw.decode("utf-8", "replace").strip()
                if text.startswith("{"):
                    lines.put(json.loads(text))
                elif text:
                    print(f"[OCR] {text[:160]}")
            lines.put(None)
        threading.Thread(target=pump, name="friday-ocr", daemon=True).start()
        self.proc, self.lines = proc, lines
        if not (lines.get(timeout=20) or {}).get("language"):
            self.close()
            raise RuntimeError("Windows'ta yazı tanıma dili yok")

    def ask(self, path: str, timeout: float) -> list[dict]:
        with self.mu:
            if self.proc is None or self.proc.poll() is not None:
                self._start()
            try:
                self.proc.stdin.write((path + "\n").encode("utf-8"))
                self.proc.stdin.flush()
                got = self.lines.get(timeout=timeout)
            except Exception:                              # late or gone: its answer would be taken for the next one's
                self.close()
                raise
        if not got or got.get("error"):
            raise RuntimeError(str((got or {}).get("error") or "yazı tanıma kapandı"))
        return got.get("lines") or []

    def close(self) -> None:
        proc, self.proc = self.proc, None
        if proc is not None:
            proc.kill()
            proc.wait(5)


_reader = _Reader()


def places(picture, timeout: float = 4.0) -> list[tuple[str, tuple[int, int, int, int]]]:
    """The lines written in a Pillow image and where they stand: [(text, (left, top, width, height))] in its pixels; [] when it cannot be read."""
    if not available():
        return []
    import tempfile
    fd, name = tempfile.mkstemp(suffix=".bmp", prefix="friday-ekran-")
    os.close(fd)
    try:
        im = picture.convert("RGB")
        k = min(1.0, _SIDE / max(im.size))
        if k < 1:
            im = im.resize((int(im.width * k), int(im.height * k)))
        im.save(name)
        rows = _reader.ask(str(Path(name).resolve()), timeout)
        return [(str(r["text"]), tuple(int(v / k) for v in r["box"])) for r in rows if str(r.get("text") or "").strip() and len(r.get("box") or ()) == 4]
    except Exception as exc:                                       # noqa: BLE001 - the picture itself still goes to the model
        print(f"[OCR] {type(exc).__name__}: {str(exc)[:160]}")
        return []
    finally:
        try:
            os.unlink(name)
        except OSError as exc:
            print(f"[OCR] {exc}")


def close_reader() -> None:
    _reader.close()


def read(path: Path, pages: list[int]) -> dict[int, str]:
    """{page number from 1: what is written on it}; a page that could not be read is left out."""
    if not pages or not available():
        return {}
    out, problems = {}, []
    with _lock:
        for k in range(0, len(pages), 10):                         # a stuck page costs ten, not the document
            part = pages[k:k + 10]
            try:
                rows = _run(_HEAD + _PAGES, {"FRIDAY_OCR_FILE": str(Path(path).resolve()), "FRIDAY_OCR_PAGES": ",".join(map(str, part))}, timeout=40 + 15 * len(part))
            except (RuntimeError, ValueError, OSError, subprocess.TimeoutExpired) as exc:
                problems.append(str(exc)[:160])
                continue
            for row in rows:
                if row.get("error"):
                    problems.append(f"sayfa {row.get('page')}: {row['error'][:120]}")
                elif "page" in row:
                    out[int(row["page"])] = "\n".join(str(x) for x in row.get("lines") or [])
    if problems:
        print("[OCR] " + "; ".join(problems[:3]))
    return out
