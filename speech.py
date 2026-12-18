"""Speech to text on this PC, on the processor, so the graphics card is left to the game.

Model: NVIDIA Parakeet TDT 0.6B v2 (English). It was chosen by testing it on
recordings of accented speakers against Whisper base and small.
"""
import hashlib
import math
import time
import urllib.error
import urllib.request

import numpy as np

from paths import DATA, HOME, PORTABLE

RATE = 16000
# One exact version of the model. Every file is checked, so nothing else can be loaded.
SOURCE = "https://huggingface.co/istupakov/parakeet-tdt-0.6b-v2-onnx/resolve/41d4fb3bd557d47b9d48e0af8160f2fe7d3c05b9/"
FILES = {
    "config.json": (221, "eaab520009b972fb278a2ecdadb80661031aac7d14cda8b23b6a89eefe1ddd1c"),
    "vocab.txt": (9384, "ec182b70dd42113aff6c5372c75cac58c952443eb22322f57bbd7f53977d497d"),
    "nemo128.onnx": (138778, "52a876971ab68a567d3654ae5790234601146ca2808381204e00fdc5b99a3c07"),
    "decoder_joint-model.int8.onnx": (16218774, "17de74bc12c87e81556d22d811a836cdab8ff271ea4aedb66c8122422e692804"),
    "encoder-model.int8.onnx": (636386400, "cae99be49f7c3534ca5325aa268a824cea7892041683d52e2827d6797b1da93f"),
}
TOTAL = sum(size for size, _ in FILES.values())
CHUNK = 1 << 18


def _complete(folder):
    return all((folder / f).is_file() and (folder / f).stat().st_size == size for f, (size, _) in FILES.items())


def model_folder():
    """Next to the app, unless this PC already has the model from running the source code."""
    folder, old = DATA / "models" / "parakeet-v2", HOME / "models" / "parakeet-v2"
    return old if PORTABLE and not _complete(folder) and _complete(old) else folder


def have_model():
    return _complete(model_folder())


class Stopped(Exception):
    """The player stopped the download."""


def download(progress=lambda done, total: None, stopped=lambda: False, source=SOURCE):
    """Gets what is missing, goes on where it stopped, and checks every file."""
    folder, finished = DATA / "models" / "parakeet-v2", 0
    folder.mkdir(parents=True, exist_ok=True)
    for name, (size, sha) in FILES.items():
        if not ((folder / name).is_file() and (folder / name).stat().st_size == size):
            _fetch(source + name, folder / name, size, sha, lambda n, before=finished: progress(before + n, TOTAL), stopped)
        finished += size
        progress(finished, TOTAL)


def _fetch(url, path, size, sha, progress, stopped):
    part, failures = path.with_name(path.name + ".part"), 0
    while (have := part.stat().st_size if part.exists() else 0) < size:
        try:
            request = urllib.request.Request(url, headers={"User-Agent": "SquadRadioCoach", "Range": f"bytes={have}-"})
            with urllib.request.urlopen(request, timeout=20) as answer, part.open("ab" if answer.status == 206 else "wb") as f:
                have = f.tell()
                while data := answer.read(CHUNK):
                    if stopped():
                        raise Stopped
                    f.write(data)
                    have += len(data)
                    failures = 0
                    progress(min(have, size))
            if have < size:
                raise OSError("the connection was cut")
        except (OSError, urllib.error.URLError) as e:
            if getattr(e, "winerror", None) == 112 or getattr(e, "errno", None) == 28:
                raise OSError("The disk is full. The speech model needs about 700 MB.") from e
            if isinstance(e, PermissionError):
                raise
            failures += 1
            if failures >= 4:
                raise OSError(f"No connection to the download ({getattr(e, 'reason', e)}).") from e
            for _ in range(failures * 20):                # a short cut in the connection: try again
                if stopped():
                    raise Stopped
                time.sleep(0.1)
    with part.open("rb") as f:
        good = have == size and hashlib.file_digest(f, "sha256").hexdigest() == sha
    if not good:
        part.unlink()
        raise OSError("The download was damaged. Please try again.")
    part.replace(path)


MIN_CONFIDENCE = 0.6


class Transcriber:
    def __init__(self, threads):
        import onnx_asr
        import onnxruntime as rt
        options = rt.SessionOptions()
        options.intra_op_num_threads = threads
        self.model = onnx_asr.load_model(
            "nemo-parakeet-tdt-0.6b-v2", model_folder(), quantization="int8",
            sess_options=options, providers=["CPUExecutionProvider"]).with_timestamps()
        # The first run is slow; do it now instead of on the first real call.
        self.model.recognize(np.zeros(RATE, np.float32), sample_rate=RATE)

    def text(self, audio):
        """Returns what was said, or "" when it is quiet or the model is unsure."""
        if len(audio) < 0.3 * RATE or float(np.sqrt(np.mean(audio ** 2))) < 0.002:
            return ""
        audio = audio * min(0.9 / float(np.max(np.abs(audio))), 10.0)
        result = self.model.recognize(audio.astype(np.float32), sample_rate=RATE)
        if not result.logprobs or math.exp(float(np.mean(result.logprobs))) < MIN_CONFIDENCE:
            return ""
        return result.text.strip()
