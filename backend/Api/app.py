"""Flask API for music source separation and environmental sound classification."""

import os
import re
import shutil
import subprocess
import sys
import threading
import tempfile
import time
import uuid
import zipfile
from pathlib import Path

from flask import (
    Flask,
    Response,
    jsonify,
    request,
    send_file,
    send_from_directory,
    stream_with_context,
)
from flask_cors import CORS
from werkzeug.exceptions import HTTPException, RequestEntityTooLarge
from werkzeug.utils import secure_filename

# Keep relative training/model paths predictable when launched from any directory.
BASE_DIR = Path(__file__).resolve().parents[1]
os.chdir(BASE_DIR)
sys.path.insert(0, str(BASE_DIR))

from Core.inference import (  # noqa: E402
    generate_spectrogram_image,
    generate_waveform_peaks,
    models_are_loaded,
    predict_music,
    predict_nature,
)

app = Flask(__name__)
CORS(
    app,
    origins=[
        "https://audio-separation-platform.vercel.app",
        "https://audio-separation-platform-ten.vercel.app",
        "https://zen-4011-audio-separation-model.hf.space",
        "http://localhost:5001",
        "http://localhost:3000",
    ],
)

MAX_AUDIO_BYTES = int(os.environ.get("MAX_AUDIO_BYTES", 50 * 1024 * 1024))
MAX_REQUEST_BYTES = MAX_AUDIO_BYTES + (2 * 1024 * 1024)  # multipart overhead
DEMUCS_TIMEOUT_SECONDS = int(os.environ.get("DEMUCS_TIMEOUT_SECONDS", "240"))
TEMP_FILE_RETENTION_HOURS = int(os.environ.get("TEMP_FILE_RETENTION_HOURS", "24"))
TEMP_FILE_TTL_SECONDS = max(1, TEMP_FILE_RETENTION_HOURS) * 60 * 60
ALLOWED_EXTS = {".wav", ".mp3", ".flac", ".ogg"}
ALLOWED_DOMAINS = {"music", "nature"}
ALLOWED_STEMS = {"vocals.wav", "drums.wav", "bass.wav", "other.wav"}
JOB_ID_PATTERN = re.compile(r"^[0-9a-f]{32}$")
SPECTROGRAM_PATTERN = re.compile(r"^([0-9a-f]{32})_(full|vocals|drums|bass|other)\.png$")
PERF_DIAGNOSTICS = os.environ.get("AUDIO_PERF_DIAGNOSTICS") == "1"
# Matplotlib uses process-global state. Serialize on-demand image rendering and
# recheck the cache after acquiring the lock so concurrent requests for the same
# stem do not render duplicate figures or race on the output file.
SPECTROGRAM_RENDER_LOCK = threading.Lock()

# Isolate this application's disposable files from other processes using /tmp.
WORK_DIR = Path(os.environ.get("AUDIO_WORK_DIR", "/tmp/audio-separation-platform"))
UPLOAD_FOLDER = WORK_DIR / "temp_uploads"
STEMS_ROOT = WORK_DIR / "separated"
STEMS_BASE = STEMS_ROOT / "htdemucs"
SPEC_FOLDER = WORK_DIR / "spectrograms"
DOWNLOAD_FOLDER = WORK_DIR / "downloads"
for directory in (UPLOAD_FOLDER, STEMS_BASE, SPEC_FOLDER, DOWNLOAD_FOLDER):
    directory.mkdir(parents=True, exist_ok=True)

app.config["MAX_CONTENT_LENGTH"] = MAX_REQUEST_BYTES


@app.errorhandler(RequestEntityTooLarge)
def handle_request_too_large(_error):
    return jsonify({"error": "Upload exceeds the 50 MB request limit."}), 413


@app.errorhandler(Exception)
def handle_unexpected_error(error):
    if isinstance(error, HTTPException):
        return error
    app.logger.exception("Unhandled API exception: %s", error)
    return jsonify({"error": "An unexpected server error occurred. Please try again."}), 500


def allowed_file(filename):
    return Path(filename.lower()).suffix in ALLOWED_EXTS


def log_audio_performance(stage, started_at):
    if PERF_DIAGNOSTICS:
        app.logger.info("audio_perf stage=%s elapsed_ms=%d", stage, round((time.perf_counter() - started_at) * 1000))


def cleanup_expired_outputs():
    """Remove app-owned temporary files older than the retention window."""
    cutoff = time.time() - TEMP_FILE_TTL_SECONDS
    roots = (UPLOAD_FOLDER, STEMS_BASE, SPEC_FOLDER, DOWNLOAD_FOLDER)
    for root in roots:
        try:
            entries = list(os.scandir(root))
        except OSError as exc:
            app.logger.warning("Could not scan temporary folder %s: %s", root, exc)
            continue

        for entry in entries:
            try:
                metadata = entry.stat(follow_symlinks=False)
                if metadata.st_mtime >= cutoff:
                    continue
                if entry.is_dir(follow_symlinks=False):
                    shutil.rmtree(entry.path, ignore_errors=True)
                else:
                    os.remove(entry.path)
            except FileNotFoundError:
                continue
            except OSError as exc:
                app.logger.warning("Could not remove expired output %s: %s", entry.path, exc)


def validate_domain(raw_domain, default="music"):
    domain = (raw_domain or default).strip().lower()
    if domain not in ALLOWED_DOMAINS:
        return None, (jsonify({
            "error": "Invalid domain. Choose 'music' or 'nature'. Automatic domain detection is not supported."
        }), 400)
    return domain, None


def save_audio_upload(file_storage, job_id):
    """Validate and save one uploaded audio file. Returns (path, error_response)."""
    if file_storage is None:
        return None, (jsonify({"error": "No audio file provided."}), 400)
    if not file_storage.filename:
        return None, (jsonify({"error": "No file selected."}), 400)

    safe_name = secure_filename(file_storage.filename)
    if not safe_name or not allowed_file(safe_name):
        return None, (jsonify({
            "error": "Unsupported format. Use WAV, MP3, FLAC, or OGG."
        }), 415)

    extension = Path(safe_name).suffix.lower()
    destination = UPLOAD_FOLDER / f"{job_id}{extension}"
    try:
        started_at = time.perf_counter()
        file_storage.save(destination)
        log_audio_performance("upload-save", started_at)
        actual_size = destination.stat().st_size
        if actual_size > MAX_AUDIO_BYTES:
            destination.unlink(missing_ok=True)
            return None, (jsonify({"error": "Audio file exceeds the 50 MB limit."}), 413)
    except OSError:
        app.logger.exception("Could not save uploaded audio")
        destination.unlink(missing_ok=True)
        return None, (jsonify({"error": "Could not save the uploaded audio file."}), 500)

    return str(destination), None


def run_demucs(file_path, job_id):
    command = [
        sys.executable,
        "-m",
        "demucs.separate",
        "-n",
        "htdemucs",
        "--out",
        str(STEMS_ROOT),
        file_path,
    ]
    app.logger.info("[%s] Starting Demucs (timeout=%ss)", job_id, DEMUCS_TIMEOUT_SECONDS)
    started_at = time.perf_counter()

    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=DEMUCS_TIMEOUT_SECONDS,
            check=False,
        )
    except subprocess.TimeoutExpired:
        app.logger.error("[%s] Demucs exceeded its %s-second timeout", job_id, DEMUCS_TIMEOUT_SECONDS)
        return None
    except OSError:
        app.logger.exception("[%s] Could not launch Demucs", job_id)
        return None

    if result.returncode != 0:
        app.logger.error("[%s] Demucs failed: %s", job_id, result.stderr[-4000:])
        return None

    log_audio_performance("demucs", started_at)

    output_folder = STEMS_BASE / job_id
    if not output_folder.is_dir():
        app.logger.error("[%s] Demucs finished but output folder was not found", job_id)
        return None
    return output_folder


@app.route("/api/health", methods=["GET"])
def health_check():
    from Core.dymn10_service import model_status

    return jsonify({
        "status": "ok",
        "models_loaded": models_are_loaded(),
        "dymn10": model_status(),
    }), 200


@app.route("/api/nature/dymn10/status", methods=["GET"])
def dymn10_status():
    from Core.dymn10_service import model_status

    return jsonify(model_status()), 200


@app.route("/api/nature/dymn10", methods=["POST"])
def classify_nature_dymn10():
    from Core.dymn10_service import (
        NatureDymnBusy,
        NatureDymnDurationLimit,
        NatureDymnInvalidAudio,
        NatureDymnUnavailable,
        is_available,
        is_enabled,
        predict_file,
    )

    if not is_enabled():
        return jsonify({"error": "The experimental Nature classifier is disabled."}), 503
    if not is_available():
        return jsonify({"error": "The experimental Nature classifier is unavailable."}), 503

    raw_top_k = request.form.get("top_k", "200")
    try:
        top_k = int(raw_top_k)
    except (TypeError, ValueError):
        return jsonify({"error": "top_k must be an integer from 1 to 200."}), 400
    if not 1 <= top_k <= 200:
        return jsonify({"error": "top_k must be an integer from 1 to 200."}), 400

    job_id = uuid.uuid4().hex
    audio_path, upload_error = save_audio_upload(request.files.get("audio"), job_id)
    if upload_error:
        return upload_error

    retain_upload = False
    request_started_at = time.perf_counter()
    try:
        stage_started_at = time.perf_counter()
        result = predict_file(audio_path, top_k=top_k)
        log_audio_performance("nature-dymn10-classification", stage_started_at)

        peaks_path = SPEC_FOLDER / f"{job_id}_full.peaks.json"
        stage_started_at = time.perf_counter()
        if not generate_waveform_peaks(audio_path, peaks_path):
            raise RuntimeError("Waveform preview generation failed")
        log_audio_performance("nature-dymn10-waveform-peaks", stage_started_at)

        result.update({
            "job_id": job_id,
            "domain_detected": "nature",
            "audio_url": f"/api/audio/{Path(audio_path).name}",
            "peaks_url": f"/api/spectrograms/{job_id}_full.peaks.json",
            "spectrogram_url": f"/api/spectrograms/{job_id}_full.png",
            "inference_time_seconds": result["processing_time_seconds"],
            "processing_time_seconds": round(time.perf_counter() - request_started_at, 4),
        })
        retain_upload = True
        return jsonify(result), 200
    except NatureDymnDurationLimit as exc:
        return jsonify({"error": str(exc)}), 413
    except NatureDymnInvalidAudio as exc:
        return jsonify({"error": str(exc)}), 400
    except NatureDymnBusy as exc:
        return jsonify({"error": str(exc)}), 429
    except NatureDymnUnavailable as exc:
        app.logger.warning("[%s] Experimental DyMN10 unavailable: %s", job_id, exc)
        return jsonify({"error": str(exc)}), 503
    except Exception:
        app.logger.exception("[%s] Experimental DyMN10 classification failed", job_id)
        return jsonify({"error": "Experimental environmental sound classification failed."}), 500
    finally:
        if not retain_upload:
            Path(audio_path).unlink(missing_ok=True)


@app.route("/api/separate", methods=["POST"])
def separate_audio():
    cleanup_expired_outputs()

    domain, domain_error = validate_domain(request.form.get("domain", "music"))
    if domain_error:
        return domain_error

    job_id = uuid.uuid4().hex
    audio_path, upload_error = save_audio_upload(request.files.get("audio"), job_id)
    if upload_error:
        return upload_error

    if not models_are_loaded():
        Path(audio_path).unlink(missing_ok=True)
        return jsonify({"error": "The required audio models are unavailable. Please try again later."}), 503

    if domain == "nature":
        # Nature mode classifies the full recording; the original audio is used in the result player.
        return handle_nature(audio_path, job_id)

    try:
        return handle_music(audio_path, job_id)
    finally:
        # Music results use the separated stems, so the original upload is no longer needed.
        Path(audio_path).unlink(missing_ok=True)


def handle_nature(audio_path, job_id):
    start_time = time.perf_counter()
    stage_started_at = time.perf_counter()
    try:
        result = predict_nature(audio_path)
        log_audio_performance("nature-classification", stage_started_at)
    except Exception:
        app.logger.exception("[%s] Nature classification failed", job_id)
        return jsonify({"error": "Environmental sound classification failed. Try another audio file."}), 500

    stage_started_at = time.perf_counter()
    generate_waveform_peaks(audio_path, SPEC_FOLDER / f"{job_id}_full.peaks.json")
    log_audio_performance("nature-waveform-peaks", stage_started_at)

    stem = {
        "id": f"{job_id}_full",
        "name": "Full Recording",
        "label": result["label"],
        "closest_match": result["closest_match"],
        "top3": result["top3"],
        "recognised": result["recognised"],
        "confidence": result["confidence"],
        "audio_url": f"/api/audio/{Path(audio_path).name}",
        "peaks_url": f"/api/spectrograms/{job_id}_full.peaks.json",
        "spectrogram_url": f"/api/spectrograms/{job_id}_full.png",
    }
    return jsonify({
        "job_id": job_id,
        "domain_detected": "nature",
        "processing_time_seconds": round(time.perf_counter() - start_time, 1),
        "stems": [stem],
    }), 200


def handle_music(audio_path, job_id):
    start_time = time.perf_counter()
    output_folder = run_demucs(audio_path, job_id)
    if output_folder is None:
        return jsonify({
            "error": "Music separation failed or timed out. Try a shorter or different file."
        }), 500

    stems = []
    for stem_name in ("vocals", "drums", "bass", "other"):
        stem_path = output_folder / f"{stem_name}.wav"
        if not stem_path.is_file():
            app.logger.warning("[%s] Demucs did not produce %s", job_id, stem_name)
            continue

        try:
            stage_started_at = time.perf_counter()
            prediction = predict_music(str(stem_path))
            log_audio_performance(f"{stem_name}-classification", stage_started_at)
        except Exception:
            app.logger.exception("[%s] Genre classification failed for %s", job_id, stem_name)
            prediction = {
                "recognised": False,
                "label": "Unknown",
                "closest_match": "Unknown",
                "confidence": 0.0,
                "top3": [],
            }

        stage_started_at = time.perf_counter()
        generate_waveform_peaks(str(stem_path), str(stem_path.with_suffix(".peaks.json")))
        log_audio_performance(f"{stem_name}-waveform-peaks", stage_started_at)
        stems.append({
            "id": f"{job_id}_{stem_name}",
            "name": stem_name.title(),
            "label": prediction["label"],
            "closest_match": prediction["closest_match"],
            "top3": prediction["top3"],
            "recognised": prediction["recognised"],
            "confidence": prediction["confidence"],
            "audio_url": f"/api/stems/{job_id}/{stem_name}.wav",
            "peaks_url": f"/api/stems/{job_id}/{stem_name}.peaks.json",
            "spectrogram_url": f"/api/spectrograms/{job_id}_{stem_name}.png",
        })

    if not stems:
        return jsonify({"error": "No stems were produced. The file may be unsupported or corrupted."}), 500

    return jsonify({
        "job_id": job_id,
        "domain_detected": "music",
        "processing_time_seconds": round(time.perf_counter() - start_time, 1),
        "stems": stems,
    }), 200


@app.route("/api/stems/<job_folder>/<stem_name>", methods=["GET"])
def get_stem(job_folder, stem_name):
    if not JOB_ID_PATTERN.fullmatch(job_folder) or stem_name not in ALLOWED_STEMS:
        return jsonify({"error": "Stem not found."}), 404
    path = STEMS_BASE / job_folder / stem_name
    if not path.is_file():
        return jsonify({"error": "Stem not found."}), 404
    if request.args.get("download") == "1":
        response = send_file(path, mimetype="audio/wav", as_attachment=True, download_name=stem_name)
    else:
        response = send_file(path, mimetype="audio/wav", conditional=True, etag=True)
    response.headers["Cache-Control"] = "private, max-age=300"
    return response


@app.route("/api/stems/<job_folder>/<stem_name>.peaks.json", methods=["GET"])
def get_stem_peaks(job_folder, stem_name):
    if not JOB_ID_PATTERN.fullmatch(job_folder) or f"{stem_name}.wav" not in ALLOWED_STEMS:
        return jsonify({"error": "Waveform data not found."}), 404
    path = STEMS_BASE / job_folder / f"{stem_name}.peaks.json"
    if not path.is_file():
        return jsonify({"error": "Waveform data not found."}), 404
    response = send_file(path, mimetype="application/json", conditional=True, etag=True)
    response.headers["Cache-Control"] = "private, max-age=300"
    return response


@app.route("/api/audio/<filename>", methods=["GET"])
def get_audio(filename):
    download = request.args.get("download") == "1"
    return send_from_directory(
        UPLOAD_FOLDER,
        filename,
        as_attachment=download,
        download_name=filename if download else None,
        conditional=True,
    )


@app.route("/api/spectrograms/<filename>", methods=["GET"])
def get_spectrogram(filename):
    if re.fullmatch(r"[0-9a-f]{32}_full\.peaks\.json", filename):
        peak_path = SPEC_FOLDER / filename
        if not peak_path.is_file():
            return jsonify({"error": "Waveform data not found."}), 404
        response = send_from_directory(SPEC_FOLDER, filename, conditional=True, etag=True)
        response.headers["Cache-Control"] = "private, max-age=300"
        return response

    match = SPECTROGRAM_PATTERN.fullmatch(filename)
    if not match:
        return jsonify({"error": "Spectrogram not found."}), 404
    job_id, stem_name = match.groups()
    image_path = SPEC_FOLDER / filename
    if not image_path.is_file():
        with SPECTROGRAM_RENDER_LOCK:
            if not image_path.is_file():
                if stem_name == "full":
                    source_path = next(
                        (path for path in UPLOAD_FOLDER.glob(f"{job_id}.*") if path.suffix.lower() in ALLOWED_EXTS),
                        None,
                    )
                    n_mels = 128
                    title = "Full Environmental Recording"
                else:
                    source_path = STEMS_BASE / job_id / f"{stem_name}.wav"
                    n_mels = 64
                    title = stem_name.title()
                if source_path is None or not source_path.is_file():
                    return jsonify({"error": "Spectrogram source has expired."}), 404
                image_path.parent.mkdir(parents=True, exist_ok=True)
                started_at = time.perf_counter()
                generated = generate_spectrogram_image(
                    str(source_path), str(image_path), title=title, n_mels=n_mels
                )
                log_audio_performance("spectrogram-on-demand", started_at)
                if not generated:
                    return jsonify({"error": "Could not generate this spectrogram."}), 500
    response = send_from_directory(SPEC_FOLDER, filename, conditional=True, etag=True)
    response.headers["Cache-Control"] = "private, max-age=300"
    return response


@app.route("/api/download-all/<job_id>", methods=["GET"])
def download_all_stems(job_id):
    if not JOB_ID_PATTERN.fullmatch(job_id):
        return jsonify({"error": "Job not found."}), 404

    folder_path = STEMS_BASE / job_id
    if not folder_path.is_dir():
        return jsonify({"error": "Job not found or its files have expired."}), 404

    temporary_zip = None
    included = 0
    try:
        with tempfile.NamedTemporaryFile(prefix=f"stems_{job_id}_", suffix=".zip", dir=DOWNLOAD_FOLDER, delete=False) as temp:
            temporary_zip = Path(temp.name)
        with zipfile.ZipFile(temporary_zip, "w", zipfile.ZIP_DEFLATED) as archive:
            for stem_name in sorted(ALLOWED_STEMS):
                stem_path = folder_path / stem_name
                if stem_path.is_file():
                    archive.write(stem_path, arcname=stem_name)
                    included += 1
        if not included:
            temporary_zip.unlink(missing_ok=True)
            return jsonify({"error": "No separated stems were found for this job."}), 404
        archive_size = temporary_zip.stat().st_size

        def stream_archive():
            try:
                with temporary_zip.open("rb") as archive_file:
                    while chunk := archive_file.read(1024 * 1024):
                        yield chunk
            finally:
                temporary_zip.unlink(missing_ok=True)

        response = Response(stream_with_context(stream_archive()), mimetype="application/zip")
        response.headers["Content-Disposition"] = f'attachment; filename="stems_{job_id}.zip"'
        response.headers["Content-Length"] = str(archive_size)
        response.headers["Cache-Control"] = "private, no-store"
        return response
    except OSError:
        if temporary_zip:
            temporary_zip.unlink(missing_ok=True)
        app.logger.exception("Could not create ZIP archive for job %s", job_id)
        return jsonify({"error": "Could not create the stem archive. Please try again."}), 500


@app.route("/api/classify", methods=["POST"])
def classify_audio():
    cleanup_expired_outputs()
    domain, domain_error = validate_domain(request.form.get("domain", "music"))
    if domain_error:
        return domain_error

    job_id = uuid.uuid4().hex
    audio_path, upload_error = save_audio_upload(request.files.get("audio"), job_id)
    if upload_error:
        return upload_error

    try:
        if not models_are_loaded():
            return jsonify({"error": "The required audio models are unavailable."}), 503
        result = predict_nature(audio_path) if domain == "nature" else predict_music(audio_path)
        return jsonify({
            "label": result["label"],
            "closest_match": result["closest_match"],
            "confidence": result["confidence"],
            "recognised": result["recognised"],
            "top3": result["top3"],
        }), 200
    except Exception:
        app.logger.exception("[%s] Audio classification failed", job_id)
        return jsonify({"error": "Audio classification failed. Try another file."}), 500
    finally:
        Path(audio_path).unlink(missing_ok=True)


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", "5001")))
