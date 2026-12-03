"""Model loading and inference for the ESC-50 and GTZAN classifiers."""

import json
import math
import os
from pathlib import Path

import librosa
import librosa.display
from librosa.feature import melspectrogram as librosa_melspectrogram
import matplotlib
import numpy as np
import pandas as pd
import soundfile as sf
import torch
import torchaudio

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from Core.gtzan_dataset import GENRES
from Core.resnet_model import AudioResNet


DEVICE = torch.device("cpu")
SAMPLE_RATE = 22050
N_FFT = 1024
HOP_LENGTH = 512
MAX_SPECTROGRAM_COLUMNS = 1024
NATURE_MEL_BANDS = 128
MUSIC_MEL_BANDS = 64
NATURE_CLIP_SECONDS = 5
MUSIC_CLIP_SECONDS = 30
NATURE_WINDOW_HOP_SECONDS = 2.5
NATURE_WINDOW_BATCH_SIZE = 8
NATURE_WINDOWED_ENV = "NATURE_WINDOWED_INFERENCE"
NATURE_WINDOW_AGGREGATION_ENV = "NATURE_WINDOW_AGGREGATION"

# These cutoffs are simple application heuristics, not calibrated probabilities.
NATURE_CONFIDENCE_THRESHOLD = 0.25
MUSIC_CONFIDENCE_THRESHOLD = 0.25

BACKEND_DIR = Path(__file__).resolve().parents[1]
MODEL_DIR = BACKEND_DIR / "Models"
ESC50_CSV = BACKEND_DIR / "data" / "esc50.csv"

# Match the feature configuration used by each model's training dataset.
NATURE_MEL_TRANSFORM = torchaudio.transforms.MelSpectrogram(
    sample_rate=SAMPLE_RATE,
    n_fft=N_FFT,
    hop_length=HOP_LENGTH,
    n_mels=NATURE_MEL_BANDS,
).to(DEVICE)
MUSIC_MEL_TRANSFORM = torchaudio.transforms.MelSpectrogram(
    sample_rate=SAMPLE_RATE,
    n_fft=N_FFT,
    hop_length=HOP_LENGTH,
    n_mels=MUSIC_MEL_BANDS,
).to(DEVICE)


def load_esc50_classes(csv_path=ESC50_CSV):
    """Return the ESC-50 integer target-to-category mapping."""
    frame = pd.read_csv(csv_path)
    return dict(zip(frame["target"], frame["category"]))


def load_model(num_classes, weights_path):
    """Load a trained checkpoint without downloading ImageNet weights."""
    weights_path = Path(weights_path)
    if not weights_path.is_file():
        print(f"Warning: model checkpoint not found: {weights_path}")
        return None

    try:
        model = AudioResNet(num_classes=num_classes, pretrained=False).to(DEVICE)
        state_dict = torch.load(weights_path, map_location=DEVICE, weights_only=True)
        model.load_state_dict(state_dict, strict=True)
        model.eval()
        print(f"Loaded model checkpoint: {weights_path}")
        return model
    except Exception as exc:
        print(f"ERROR: could not load model checkpoint {weights_path}: {exc}")
        return None


# Load models at startup. A bad/missing checkpoint keeps the health endpoint alive
# while reporting models_loaded=False rather than crashing module import.
nature_model = load_model(50, MODEL_DIR / "esc50_resnet_v1.pth")
music_model = load_model(10, MODEL_DIR / "gtzan_resnet_v1.pth")

try:
    ESC50_CLASSES = load_esc50_classes()
except Exception as exc:
    print(f"Warning: could not load ESC-50 class metadata: {exc}")
    ESC50_CLASSES = {}


def models_are_loaded():
    return nature_model is not None and music_model is not None


def preprocess_audio(audio_path, num_samples, mel_transform):
    """Convert audio to a mono, fixed-length mel spectrogram for one model."""
    source_sample_rate = torchaudio.info(audio_path).sample_rate
    if source_sample_rate > 0:
        # Only the leading clip is used. Keep a one-second source margin so sinc
        # resampling at the clip boundary has the same context as a full-file read.
        source_frames = math.ceil(num_samples * source_sample_rate / SAMPLE_RATE) + source_sample_rate
        signal, sample_rate = torchaudio.load(audio_path, frame_offset=0, num_frames=source_frames)
    else:
        signal, sample_rate = torchaudio.load(audio_path)

    if sample_rate != SAMPLE_RATE:
        signal = torchaudio.transforms.Resample(sample_rate, SAMPLE_RATE)(signal)

    if signal.shape[0] > 1:
        signal = torch.mean(signal, dim=0, keepdim=True)

    if signal.shape[1] > num_samples:
        signal = signal[:, :num_samples]
    elif signal.shape[1] < num_samples:
        signal = torch.nn.functional.pad(signal, (0, num_samples - signal.shape[1]))

    signal = signal.to(DEVICE)
    return mel_transform(signal).unsqueeze(0)


def nature_window_start_times(duration_seconds, window_seconds=NATURE_CLIP_SECONDS,
                              hop_seconds=NATURE_WINDOW_HOP_SECONDS):
    """Return regular overlapping window starts, padding the final window if needed."""
    if window_seconds <= 0 or hop_seconds <= 0:
        raise ValueError("Window and hop durations must be positive.")
    if duration_seconds <= 0:
        return [0.0]

    starts = [0.0]
    while starts[-1] + window_seconds < duration_seconds - 1e-9:
        starts.append(starts[-1] + hop_seconds)
    return starts


def aggregate_nature_window_logits(window_logits, aggregation="mean"):
    """Aggregate class logits across windows using elementwise max or mean."""
    if window_logits.ndim != 2 or window_logits.shape[0] == 0:
        raise ValueError("Window logits must be a non-empty [windows, classes] tensor.")
    if aggregation == "max":
        return window_logits.max(dim=0, keepdim=True).values
    if aggregation == "mean":
        return window_logits.mean(dim=0, keepdim=True)
    raise ValueError("Window aggregation must be 'max' or 'mean'.")


def _preprocess_nature_window(audio_path, start_seconds, sample_rate, total_frames):
    """Load one bounded source segment, then apply the same mono/resample/mel steps."""
    target_start_frame = int(round(start_seconds * sample_rate))
    source_offset = max(0, target_start_frame - sample_rate)
    source_end = min(
        total_frames,
        math.ceil((start_seconds + NATURE_CLIP_SECONDS) * sample_rate) + sample_rate,
    )
    signal, loaded_sample_rate = torchaudio.load(
        audio_path,
        frame_offset=source_offset,
        num_frames=max(0, source_end - source_offset),
    )

    if loaded_sample_rate != SAMPLE_RATE:
        signal = torchaudio.transforms.Resample(loaded_sample_rate, SAMPLE_RATE)(signal)
    if signal.shape[0] > 1:
        signal = torch.mean(signal, dim=0, keepdim=True)

    crop_start = int(round((target_start_frame - source_offset) * SAMPLE_RATE / sample_rate))
    num_samples = SAMPLE_RATE * NATURE_CLIP_SECONDS
    signal = signal[:, crop_start:crop_start + num_samples]
    if signal.shape[1] < num_samples:
        signal = torch.nn.functional.pad(signal, (0, num_samples - signal.shape[1]))
    return NATURE_MEL_TRANSFORM(signal.to(DEVICE)).unsqueeze(0)


def infer_nature_window_logits(audio_path, batch_size=NATURE_WINDOW_BATCH_SIZE):
    """Return current-model logits and start times for all overlapping windows."""
    if nature_model is None:
        raise RuntimeError("Nature model is not loaded.")
    if batch_size < 1:
        raise ValueError("Window inference batch size must be positive.")

    audio_info = torchaudio.info(audio_path)
    sample_rate = audio_info.sample_rate
    total_frames = audio_info.num_frames
    if sample_rate <= 0 or total_frames <= 0:
        raise ValueError("Audio duration or sample rate could not be determined.")

    duration_seconds = total_frames / sample_rate
    starts = nature_window_start_times(duration_seconds)
    logits = []
    nature_model.eval()
    with torch.no_grad():
        for batch_start in range(0, len(starts), batch_size):
            batch_starts = starts[batch_start:batch_start + batch_size]
            features = [
                _preprocess_nature_window(audio_path, start, sample_rate, total_frames)
                for start in batch_starts
            ]
            logits.append(nature_model(torch.cat(features, dim=0)).cpu())
    return torch.cat(logits, dim=0), starts


def _model_unavailable_result():
    return {
        "recognised": False,
        "label": "Model not loaded",
        "closest_match": "Model not loaded",
        "confidence": 0.0,
        "top3": [],
    }


def predict_nature(audio_path):
    """Classify an environmental recording; windowing is opt-in via environment."""
    if nature_model is None:
        return _model_unavailable_result()

    with torch.no_grad():
        if os.environ.get(NATURE_WINDOWED_ENV, "").strip().lower() in {"1", "true", "yes"}:
            window_logits, _ = infer_nature_window_logits(audio_path)
            aggregation = os.environ.get(NATURE_WINDOW_AGGREGATION_ENV, "mean").strip().lower()
            logits = aggregate_nature_window_logits(window_logits, aggregation)
        else:
            mel = preprocess_audio(
                audio_path,
                num_samples=SAMPLE_RATE * NATURE_CLIP_SECONDS,
                mel_transform=NATURE_MEL_TRANSFORM,
            )
            logits = nature_model(mel)
        probabilities = torch.nn.functional.softmax(logits / 3.0, dim=1)
        top_confidences, top_indices = torch.topk(probabilities, k=3, dim=1)

    top3 = []
    for rank in range(3):
        index = top_indices[0][rank].item()
        confidence = round(top_confidences[0][rank].item(), 4)
        raw_label = ESC50_CLASSES.get(index, "Unknown")
        top3.append({
            "label": raw_label.replace("_", " ").title(),
            "confidence": confidence,
        })

    best_label = top3[0]["label"]
    best_confidence = top3[0]["confidence"]
    recognised = best_confidence >= NATURE_CONFIDENCE_THRESHOLD

    return {
        "recognised": recognised,
        "label": best_label if recognised else "Unrecognised Sound",
        "closest_match": best_label,
        "confidence": best_confidence,
        "top3": top3,
    }


def predict_music(audio_path):
    """Classify a 30-second clip into one of the ten GTZAN genres."""
    if music_model is None:
        return _model_unavailable_result()

    mel = preprocess_audio(
        audio_path,
        num_samples=SAMPLE_RATE * MUSIC_CLIP_SECONDS,
        mel_transform=MUSIC_MEL_TRANSFORM,
    )

    with torch.no_grad():
        logits = music_model(mel)
        probabilities = torch.nn.functional.softmax(logits, dim=1)
        top_confidences, top_indices = torch.topk(probabilities, k=3, dim=1)

    top3 = []
    for rank in range(3):
        index = top_indices[0][rank].item()
        confidence = round(top_confidences[0][rank].item(), 4)
        top3.append({"label": GENRES[index].title(), "confidence": confidence})

    best_label = top3[0]["label"]
    best_confidence = top3[0]["confidence"]
    recognised = best_confidence >= MUSIC_CONFIDENCE_THRESHOLD

    return {
        "recognised": recognised,
        "label": best_label if recognised else "Unrecognised Sound",
        "closest_match": best_label,
        "confidence": best_confidence,
        "top3": top3,
    }


def _write_waveform_peaks(waveform, sample_rate, peaks_path, peak_count=4096):
    peaks = [
        round(float(np.max(np.abs(block))), 4) if block.size else 0.0
        for block in np.array_split(waveform, peak_count)
    ]
    path = Path(peaks_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps({"duration": len(waveform) / sample_rate, "peaks": [peaks]}),
        encoding="utf-8",
    )


def generate_waveform_peaks(audio_path, peaks_path, peak_count=4096, bins_per_read=128):
    """Stream PCM frames into compact waveform peaks without decoding a full array."""
    try:
        with sf.SoundFile(audio_path) as audio_file:
            frame_count = len(audio_file)
            sample_rate = audio_file.samplerate
            boundaries = np.linspace(0, frame_count, peak_count + 1, dtype=np.int64)
            peaks = []
            for first_bin in range(0, peak_count, bins_per_read):
                end_bin = min(first_bin + bins_per_read, peak_count)
                first_frame = int(boundaries[first_bin])
                end_frame = int(boundaries[end_bin])
                samples = audio_file.read(
                    frames=end_frame - first_frame,
                    dtype="float32",
                    always_2d=True,
                )
                for bin_index in range(first_bin, end_bin):
                    start = int(boundaries[bin_index]) - first_frame
                    end = int(boundaries[bin_index + 1]) - first_frame
                    block = samples[start:end]
                    mono_block = np.mean(block, axis=1) if block.size else block
                    peaks.append(round(float(np.max(np.abs(mono_block))), 4) if mono_block.size else 0.0)
        path = Path(peaks_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps({"duration": frame_count / sample_rate, "peaks": [peaks]}),
            encoding="utf-8",
        )
        return path
    except (OSError, RuntimeError, ValueError):
        # Keep support for containers/codecs not exposed by the installed libsndfile build.
        waveform, sample_rate = librosa.load(audio_path, sr=SAMPLE_RATE, mono=True)
        _write_waveform_peaks(waveform, sample_rate, peaks_path, peak_count=peak_count)
        return Path(peaks_path)


def _reduce_spectrogram_columns(mel_db, hop_length, max_columns=MAX_SPECTROGRAM_COLUMNS):
    """Resample only the time axis to a width suitable for the rendered PNG."""
    frame_count = mel_db.shape[1]
    if frame_count <= max_columns or frame_count <= 1:
        return mel_db, hop_length

    display_frames = np.linspace(0, frame_count - 1, num=max_columns, dtype=np.float64)
    source_frames = np.arange(frame_count, dtype=np.float64)
    reduced = np.empty((mel_db.shape[0], max_columns), dtype=np.float32)
    for band_index, band in enumerate(mel_db):
        reduced[band_index] = np.interp(display_frames, source_frames, band)

    # Keep the first and last displayed time coordinates aligned with the full
    # recording after reducing frames for the 8-inch, 120-DPI plot.
    display_hop_length = hop_length * (frame_count - 1) / (max_columns - 1)
    return reduced, display_hop_length


def generate_spectrogram_image(audio_path, save_path, title=None, n_mels=128, peaks_path=None):
    """Generate a PNG mel spectrogram. Returns None if rendering fails."""
    fig = None
    try:
        waveform, sample_rate = librosa.load(audio_path, sr=SAMPLE_RATE, mono=True)
        if peaks_path:
            _write_waveform_peaks(waveform, sample_rate, peaks_path)
        # Resolve librosa's lazy feature imports during backend startup. On a
        # fresh process, the first attribute access imported its audio stack in
        # the request path and added several seconds to the first image render.
        mel = librosa_melspectrogram(
            y=waveform,
            sr=sample_rate,
            n_fft=N_FFT,
            hop_length=HOP_LENGTH,
            n_mels=n_mels,
        )
        mel_db = librosa.power_to_db(mel, ref=np.max)
        display_mel_db, display_hop_length = _reduce_spectrogram_columns(mel_db, HOP_LENGTH)

        fig, ax = plt.subplots(figsize=(8, 3), facecolor="#1a1a2e")
        ax.set_facecolor("#1a1a2e")
        image = librosa.display.specshow(
            display_mel_db,
            sr=sample_rate,
            hop_length=display_hop_length,
            x_axis="time",
            y_axis="mel",
            cmap="magma",
            ax=ax,
        )
        colorbar = fig.colorbar(image, ax=ax, format="%+2.0f dB")
        colorbar.ax.yaxis.set_tick_params(color="white")
        plt.setp(colorbar.ax.yaxis.get_ticklabels(), color="white", fontsize=8)

        display_title = title or Path(audio_path).stem.replace("_", " ").title()
        ax.set_title(display_title, color="white", fontsize=12, fontweight="bold", pad=8)
        ax.tick_params(colors="white", labelsize=8)
        ax.xaxis.label.set_color("white")
        ax.yaxis.label.set_color("white")
        for spine in ax.spines.values():
            spine.set_edgecolor("#444444")

        fig.tight_layout()
        Path(save_path).parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(save_path, dpi=120, bbox_inches="tight", facecolor="#1a1a2e")
        return save_path
    except Exception as exc:
        print(f"Spectrogram generation failed for {audio_path}: {exc}")
        return None
    finally:
        if fig is not None:
            plt.close(fig)
