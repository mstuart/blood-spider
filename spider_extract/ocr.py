"""Opt-in fallback for PDF pages with no text. Run only in the Linux parser worker."""

import os
import re
import resource
import signal
import subprocess
import tempfile
import time

from .common import evidence

MAX_PAGES = 8
MAX_SIDE = 2048
MAX_RASTER = MAX_SIDE**2 + 64
MAX_TEXT = 64 * 1024
TOTAL_SECONDS = 8
COMMAND_SECONDS = 4


class OcrError(Exception):
    """A fixed diagnostic with no text from the input or subprocess."""


def command(args, data, maximum, deadline):
    # This worker is single-threaded. Limit the child's output file before
    # exec so no oversized raster or transcript reaches disk or memory.
    soft, hard = resource.getrlimit(resource.RLIMIT_FSIZE)
    cap = maximum + 1 if soft == resource.RLIM_INFINITY else min(soft, maximum + 1)

    def bound_output():
        resource.setrlimit(resource.RLIMIT_FSIZE, (cap, hard))

    if deadline <= time.monotonic():
        raise OcrError("skipped after the time limit")
    name = args[0]
    with tempfile.TemporaryFile() as output:
        try:
            with subprocess.Popen(
                args,
                stdin=subprocess.PIPE,
                stdout=output,
                stderr=subprocess.DEVNULL,
                env=dict(os.environ, OMP_THREAD_LIMIT="1", OMP_NUM_THREADS="1"),
                start_new_session=True,
                preexec_fn=bound_output,
            ) as process:
                try:
                    remaining = max(0, deadline - time.monotonic())
                    process.communicate(data, timeout=min(COMMAND_SECONDS, remaining))
                except subprocess.TimeoutExpired:
                    # Include any child processes launched by a tool wrapper.
                    os.killpg(process.pid, signal.SIGKILL)
                    raise OcrError(f"timed out running {name}") from None
        except (FileNotFoundError, PermissionError):
            raise OcrError(f"requires {name} on PATH with execute permission") from None
        except (OSError, subprocess.SubprocessError):
            raise OcrError(f"could not run {name}") from None
        # A single write can stop at an inherited limit without failing
        # the process. Reserve a sentinel byte even under a lower limit.
        if os.fstat(output.fileno()).st_size >= cap:
            raise OcrError(f"exceeded the {name} output limit")
        if process.returncode:
            raise OcrError(f"failed running {name}")
        output.seek(0)
        return output.read(maximum)


class PdfOcr:
    def __init__(self, data):
        self.data = data
        self.deadline = time.monotonic() + TOTAL_SECONDS
        self.attempts = 0

    def recognize(self, page):
        if self.attempts >= MAX_PAGES:
            raise OcrError("skipped after the page limit")
        if self.deadline <= time.monotonic():
            raise OcrError("skipped after the time limit")
        self.attempts += 1
        raster = command(
            [
                "pdftoppm", "-f", str(page), "-l", str(page), "-singlefile",
                "-scale-to", str(MAX_SIDE), "-gray", "-cropbox", "-hide-annotations", "-",
            ],
            self.data,
            MAX_RASTER,
            self.deadline,
        )
        # Pass only a complete, bounded grayscale PGM to Tesseract.
        header = re.match(rb"P5\n([0-9]{1,4}) ([0-9]{1,4})\n255\n", raster)
        if header is None:
            raise OcrError("received invalid image data from pdftoppm")
        width, height = int(header[1]), int(header[2])
        bounded = 0 < width <= MAX_SIDE and 0 < height <= MAX_SIDE
        if not bounded or len(raster) != header.end() + width * height:
            raise OcrError("received invalid image dimensions from pdftoppm")
        raw = command(["tesseract", "stdin", "stdout", "-l", "eng"], raster, MAX_TEXT, self.deadline)
        try:
            return raw.decode("utf-8").strip()
        except UnicodeDecodeError:
            raise OcrError("received invalid text from tesseract") from None

    def page(self, doc, page):
        try:
            text = self.recognize(page)
        except OcrError as error:
            issue = str(error)
        except OSError:
            issue = "could not use temporary storage"
        else:
            if text:
                doc.block(
                    text,
                    evidence(f"page[{page}]", "PDF OCR", 35, "Tesseract English on a Poppler page image"),
                )
                issue = "returned text that needs review"
            else:
                issue = "returned no text"
        doc.result["issues"].append(f"page {page} OCR {issue}")
