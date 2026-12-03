"""Opt-in CPU inference for the separately trained FSD50K DyMN10 model."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import os
import sys
import threading
import time
from contextlib import redirect_stdout
from pathlib import Path

import numpy as np
import soundfile as sf
import torch
import torchaudio


BACKEND_DIR = Path(__file__).resolve().parents[1]
PACKAGE_DIR = Path(os.environ.get(
    "NATURE_DYMN10_PACKAGE_DIR",
    BACKEND_DIR / "Models/nature_dymn10_v2_20261128",
)).resolve()
MODEL_FILE = PACKAGE_DIR / "model_state.pt"
METADATA_FILE = PACKAGE_DIR / "metadata.json"
VOCABULARY_FILE = PACKAGE_DIR / "vocabulary.csv"
EFFICIENTAT_DIR = PACKAGE_DIR / "vendor" / "EfficientAT"
MODEL_VERSION = "dymn10-fsd50k-v2-20261128-epoch7"
EXPECTED_PACKAGE_SHA256 = "2f4cb2f6b21ebe8f3c177363a3d33b91d014a5ef56db6e834ddb31d8c6b09e1a"
EXPECTED_SOURCE_CHECKPOINT_SHA256 = "1c26fce12882f6d8e459edf0c4508254d044e08f35c9da373a3dca6261535562"
SAMPLE_RATE = 32000
CLASS_COUNT = 200
MAX_DURATION_SECONDS = float(os.environ.get("NATURE_DYMN10_MAX_DURATION_SECONDS", "120"))
CPU_THREADS = max(1, int(os.environ.get("NATURE_DYMN10_CPU_THREADS", "2")))


class NatureDymnError(Exception):
    """Base class for safe Nature DyMN10 API errors."""


class NatureDymnInvalidAudio(NatureDymnError):
    """The upload cannot be decoded or does not meet input limits."""


class NatureDymnDurationLimit(NatureDymnInvalidAudio):
    """The recording exceeds the configured model-serving duration limit."""


class NatureDymnUnavailable(NatureDymnError):
    """The opt-in model package is unavailable or invalid."""


class NatureDymnBusy(NatureDymnError):
    """A bounded single-process inference slot is already occupied."""


_model = None
_mel_frontend = None
_vocabulary = None
_metadata = None
_load_lock = threading.Lock()
_inference_lock = threading.Lock()


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(4 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def is_enabled() -> bool:
    return os.environ.get("NATURE_DYMN10_ENABLED", "").strip().lower() in {"1", "true", "yes"}


def is_available() -> bool:
    package_files = (MODEL_FILE, METADATA_FILE, VOCABULARY_FILE)
    model_source = EFFICIENTAT_DIR / "models" / "dymn" / "model.py"
    return all(path.is_file() for path in package_files) and model_source.is_file()


def model_status() -> dict:
    return {
        "enabled": is_enabled(),
        "available": is_available(),
        "loaded": _model is not None,
        "model_version": MODEL_VERSION,
        "class_count": CLASS_COUNT,
        "score_semantics": "uncalibrated sigmoid activation of raw multi-label logits",
    }


def _load_model() -> None:
    global _model, _mel_frontend, _vocabulary, _metadata
    if _model is not None:
        return
    with _load_lock:
        if _model is not None:
            return
        if not is_available():
            raise NatureDymnUnavailable("The experimental DyMN10 model package is unavailable.")
        try:
            metadata = json.loads(METADATA_FILE.read_text(encoding="utf-8"))
            actual_hash = _sha256(MODEL_FILE)
            if actual_hash != EXPECTED_PACKAGE_SHA256:
                raise ValueError("Inference weights do not match the packaged SHA-256.")
            if metadata.get("class_count") != CLASS_COUNT or metadata.get("model_version") != MODEL_VERSION:
                raise ValueError("Model metadata does not match this service version.")
            if metadata.get("source_checkpoint_sha256") != EXPECTED_SOURCE_CHECKPOINT_SHA256:
                raise ValueError("Packaged source checkpoint provenance does not match this service version.")
            if metadata.get("inference_state_sha256") != EXPECTED_PACKAGE_SHA256:
                raise ValueError("Packaged inference checkpoint metadata has an unexpected SHA-256.")
            if metadata.get("vocabulary_sha256") != _sha256(VOCABULARY_FILE):
                raise ValueError("The class vocabulary does not match package metadata.")

            rows = []
            with VOCABULARY_FILE.open(newline="", encoding="utf-8-sig") as stream:
                for row in csv.DictReader(stream):
                    rows.append({
                        "class_id": int(row["index"]),
                        "label": row["display_name"].replace("_", " "),
                        "mid": row["mid"].strip(),
                    })
            if len(rows) != CLASS_COUNT or [row["class_id"] for row in rows] != list(range(CLASS_COUNT)):
                raise ValueError("Class vocabulary must contain the 200 ordered FSD50K classes.")
            if len({row["mid"] for row in rows}) != CLASS_COUNT:
                raise ValueError("Class vocabulary contains duplicate MIDs.")

            if str(EFFICIENTAT_DIR) not in sys.path:
                sys.path.insert(0, str(EFFICIENTAT_DIR))
            from models.dymn.model import get_model
            from models.preprocess import AugmentMelSTFT

            torch.set_num_threads(CPU_THREADS)
            with redirect_stdout(io.StringIO()):
                model = get_model(
                    width_mult=1.0,
                    pretrained_name=None,
                    T_max=1.0,
                    num_classes=CLASS_COUNT,
                )
            state = torch.load(MODEL_FILE, map_location="cpu", weights_only=True)
            if not isinstance(state, dict) or state.get("classifier.5.weight", torch.empty(0)).shape[0] != CLASS_COUNT:
                raise ValueError("Inference state does not expose 200 class logits.")
            model.load_state_dict(state, strict=True)
            model.eval()
            with redirect_stdout(io.StringIO()):
                frontend = AugmentMelSTFT(
                    n_mels=128,
                    sr=SAMPLE_RATE,
                    win_length=800,
                    hopsize=320,
                    n_fft=1024,
                    freqm=0,
                    timem=0,
                    fmin=0,
                    fmax=None,
                ).cpu().eval()
            _model, _mel_frontend, _vocabulary, _metadata = model, frontend, rows, metadata
        except NatureDymnError:
            raise
        except Exception as exc:
            raise NatureDymnUnavailable("The experimental DyMN10 model could not be loaded.") from exc


def preprocess_audio_file(audio_path: str | Path) -> tuple[torch.Tensor, float, int]:
    """Use the research frontend's full-clip decode, mono and 32 kHz behavior."""
    path = Path(audio_path)
    try:
        info = sf.info(str(path))
        if info.samplerate <= 0 or info.channels <= 0 or info.frames <= 0:
            raise NatureDymnInvalidAudio("The audio file has no decodable frames or valid sample rate.")
        duration = info.frames / info.samplerate
        if not np.isfinite(duration) or duration <= 0:
            raise NatureDymnInvalidAudio("The audio duration could not be determined.")
        if duration > MAX_DURATION_SECONDS:
            raise NatureDymnDurationLimit(
                f"Audio exceeds the {MAX_DURATION_SECONDS:g}-second experimental model limit."
            )
        if info.samplerate < 8000 or info.samplerate > 192000:
            raise NatureDymnInvalidAudio("Audio sample rate must be between 8 kHz and 192 kHz.")
        audio, sample_rate = sf.read(str(path), dtype="float32", always_2d=True)
    except NatureDymnInvalidAudio:
        raise
    except (RuntimeError, OSError, ValueError) as exc:
        raise NatureDymnInvalidAudio("The audio file is invalid or could not be decoded.") from exc

    if audio.size == 0 or not np.isfinite(audio).all():
        raise NatureDymnInvalidAudio("Audio must contain finite, non-empty samples.")
    waveform = torch.from_numpy(audio.mean(axis=1, dtype=np.float32).copy()).unsqueeze(0)
    if sample_rate != SAMPLE_RATE:
        waveform = torchaudio.functional.resample(waveform, int(sample_rate), SAMPLE_RATE)
    if waveform.numel() == 0 or not torch.isfinite(waveform).all():
        raise NatureDymnInvalidAudio("Decoded waveform contains no valid audio samples.")
    return waveform, float(duration), int(sample_rate)


def predict_file(audio_path: str | Path, top_k: int = CLASS_COUNT) -> dict:
    """Run one bounded, full-clip CPU inference and return ordered scores."""
    if not 1 <= int(top_k) <= CLASS_COUNT:
        raise ValueError("top_k must be between 1 and 200.")
    if not _inference_lock.acquire(blocking=False):
        raise NatureDymnBusy("The experimental Nature classifier is processing another recording.")
    started = time.perf_counter()
    try:
        waveform, duration, input_sample_rate = preprocess_audio_file(audio_path)
        # Validate container, duration, decoded samples, and resampling before
        # allocating the large model. Invalid/overlong uploads should fail
        # without loading hundreds of megabytes of weights into memory.
        _load_model()
        with torch.inference_mode():
            features = _mel_frontend(waveform).unsqueeze(1)
            logits, _ = _model(features)
            logits = logits.reshape(-1)
            if logits.shape != (CLASS_COUNT,) or not torch.isfinite(logits).all():
                raise NatureDymnUnavailable("The experimental model returned invalid predictions.")
            activations = torch.sigmoid(logits)
            scores, indices = torch.topk(activations, k=int(top_k), sorted=True)
        predictions = []
        for rank, index_tensor in enumerate(indices):
            index = int(index_tensor.item())
            predictions.append({
                **_vocabulary[index],
                "rank": rank + 1,
                "score": float(scores[rank].item()),
                "raw_logit": float(logits[index].item()),
            })
        return {
            "model_backend": "dymn10",
            "model_version": MODEL_VERSION,
            "score_semantics": "Uncalibrated sigmoid activation of raw multi-label logits; not a calibrated probability.",
            "task": "clip-level multi-label sound classification; no event timestamps",
            "class_count": CLASS_COUNT,
            "duration_seconds": duration,
            "input_sample_rate_hz": input_sample_rate,
            "model_sample_rate_hz": SAMPLE_RATE,
            "processing_time_seconds": round(time.perf_counter() - started, 4),
            "predictions": predictions,
        }
    finally:
        _inference_lock.release()


def load_package_metadata() -> dict | None:
    if not METADATA_FILE.is_file():
        return None
    try:
        return json.loads(METADATA_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
