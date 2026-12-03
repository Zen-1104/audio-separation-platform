"""Fast API validation tests; no model inference or Demucs execution is required."""

import io
import json
import tempfile
import threading
import time
import unittest
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

import Api.app as api_module
import numpy as np
import soundfile as sf
from Core.inference import (
    _reduce_spectrogram_columns,
    _write_waveform_peaks,
    generate_waveform_peaks,
)


class UploadValidationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        api_module.app.config.update(TESTING=True)
        cls.client = api_module.app.test_client()

    def test_health_reports_model_status(self):
        response = self.client.get("/api/health")
        self.assertEqual(response.status_code, 200)
        self.assertIn("models_loaded", response.get_json())

    def test_missing_audio_is_rejected(self):
        response = self.client.post("/api/separate", data={"domain": "music"})
        self.assertEqual(response.status_code, 400)
        self.assertIn("error", response.get_json())

    def test_auto_domain_is_rejected_instead_of_silently_using_music(self):
        response = self.client.post("/api/separate", data={"domain": "auto"})
        self.assertEqual(response.status_code, 400)
        self.assertIn("music", response.get_json()["error"])
        self.assertIn("nature", response.get_json()["error"])

    def test_unsupported_extension_is_rejected(self):
        response = self.client.post(
            "/api/separate",
            data={
                "domain": "music",
                "audio": (io.BytesIO(b"not an audio file"), "notes.txt"),
            },
            content_type="multipart/form-data",
        )
        self.assertEqual(response.status_code, 415)

    def test_file_size_limit_is_enforced_after_save(self):
        original_limit = api_module.MAX_AUDIO_BYTES
        try:
            api_module.MAX_AUDIO_BYTES = 8
            response = self.client.post(
                "/api/separate",
                data={
                    "domain": "music",
                    "audio": (io.BytesIO(b"123456789"), "too-large.wav"),
                },
                content_type="multipart/form-data",
            )
            self.assertEqual(response.status_code, 413)
        finally:
            api_module.MAX_AUDIO_BYTES = original_limit

    def test_peak_metadata_endpoint_serves_small_json_without_audio(self):
        job_id = "a" * 32
        with tempfile.TemporaryDirectory() as temporary:
            original = api_module.STEMS_BASE
            try:
                api_module.STEMS_BASE = Path(temporary)
                job_folder = Path(temporary) / job_id
                job_folder.mkdir()
                peak_path = job_folder / "vocals.peaks.json"
                peak_path.write_text(json.dumps({"duration": 245.0, "peaks": [[0.1, 0.5]]}))
                response = self.client.get(f"/api/stems/{job_id}/vocals.peaks.json")
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.get_json()["duration"], 245.0)
                self.assertLess(len(response.data), 1024)
                self.assertIn("private", response.headers["Cache-Control"])
                response.close()
            finally:
                api_module.STEMS_BASE = original

    def test_waveform_peak_sidecar_has_fixed_resolution_and_duration(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "peaks.json"
            _write_waveform_peaks([0.0, 0.5, -0.25, 1.0], 2, path)
            payload = json.loads(path.read_text())
            self.assertEqual(payload["duration"], 2.0)
            self.assertEqual(len(payload["peaks"][0]), 4096)
            self.assertEqual(payload["peaks"][0][:4], [0.0, 0.5, 0.25, 1.0])

    def test_waveform_peak_generation_streams_pcm_into_compact_metadata(self):
        with tempfile.TemporaryDirectory() as temporary:
            audio_path = Path(temporary) / "sample.wav"
            peaks_path = Path(temporary) / "sample.peaks.json"
            sf.write(audio_path, [[0.0, 0.25], [-0.5, 0.125], [0.75, 0.25], [-1.0, 0.5]], 2)
            generate_waveform_peaks(audio_path, peaks_path, peak_count=4, bins_per_read=2)
            payload = json.loads(peaks_path.read_text())
            self.assertEqual(payload["duration"], 2.0)
            self.assertEqual(payload["peaks"][0], [0.125, 0.1875, 0.5, 0.25])

    def test_spectrogram_is_generated_on_demand_and_then_served_from_cache(self):
        job_id = "d" * 32
        with tempfile.TemporaryDirectory() as temporary:
            original_specs = api_module.SPEC_FOLDER
            original_stems = api_module.STEMS_BASE
            try:
                api_module.SPEC_FOLDER = Path(temporary) / "specs"
                api_module.STEMS_BASE = Path(temporary) / "stems"
                stem_path = api_module.STEMS_BASE / job_id / "vocals.wav"
                stem_path.parent.mkdir(parents=True)
                stem_path.write_bytes(b"test audio")

                def write_spectrogram(_audio_path, save_path, **_kwargs):
                    Path(save_path).write_bytes(b"spectrogram image")
                    return str(save_path)

                with patch.object(api_module, "generate_spectrogram_image", side_effect=write_spectrogram) as render:
                    first = self.client.get(f"/api/spectrograms/{job_id}_vocals.png")
                    second = self.client.get(f"/api/spectrograms/{job_id}_vocals.png")
                    self.assertEqual(first.status_code, 200)
                    self.assertEqual(second.status_code, 200)
                    self.assertEqual(render.call_count, 1)
                    first.close()
                    second.close()
            finally:
                api_module.SPEC_FOLDER = original_specs
                api_module.STEMS_BASE = original_stems

    def test_concurrent_spectrogram_requests_generate_once(self):
        job_id = "e" * 32
        with tempfile.TemporaryDirectory() as temporary:
            original_specs = api_module.SPEC_FOLDER
            original_stems = api_module.STEMS_BASE
            try:
                api_module.SPEC_FOLDER = Path(temporary) / "specs"
                api_module.STEMS_BASE = Path(temporary) / "stems"
                stem_path = api_module.STEMS_BASE / job_id / "vocals.wav"
                stem_path.parent.mkdir(parents=True)
                stem_path.write_bytes(b"test audio")
                barrier = threading.Barrier(2)

                def write_spectrogram(_audio_path, save_path, **_kwargs):
                    time.sleep(0.05)
                    Path(save_path).write_bytes(b"spectrogram image")
                    return str(save_path)

                def fetch_spectrogram():
                    barrier.wait(timeout=2)
                    with api_module.app.test_client() as client:
                        return client.get(f"/api/spectrograms/{job_id}_vocals.png")

                with patch.object(api_module, "generate_spectrogram_image", side_effect=write_spectrogram) as render:
                    with ThreadPoolExecutor(max_workers=2) as executor:
                        responses = list(executor.map(lambda _index: fetch_spectrogram(), range(2)))
                    self.assertEqual([response.status_code for response in responses], [200, 200])
                    self.assertEqual(render.call_count, 1)
                    for response in responses:
                        response.close()
            finally:
                api_module.SPEC_FOLDER = original_specs
                api_module.STEMS_BASE = original_stems

    def test_spectrogram_time_reduction_preserves_frequency_and_full_time_extent(self):
        mel = np.arange(3 * 5000, dtype=np.float32).reshape(3, 5000)
        reduced, display_hop = _reduce_spectrogram_columns(mel, hop_length=512, max_columns=1000)
        self.assertEqual(reduced.shape, (3, 1000))
        self.assertEqual(reduced.dtype, np.float32)
        self.assertAlmostEqual(display_hop * (reduced.shape[1] - 1), 512 * (mel.shape[1] - 1))
        np.testing.assert_allclose(reduced[:, 0], mel[:, 0])
        np.testing.assert_allclose(reduced[:, -1], mel[:, -1])

    def test_short_spectrogram_is_not_resampled(self):
        mel = np.arange(3 * 500, dtype=np.float32).reshape(3, 500)
        reduced, display_hop = _reduce_spectrogram_columns(mel, hop_length=512, max_columns=1000)
        self.assertIs(reduced, mel)
        self.assertEqual(display_hop, 512)

    def test_audio_endpoint_supports_range_requests_and_direct_download(self):
        job_id = "b" * 32
        with tempfile.TemporaryDirectory() as temporary:
            original = api_module.STEMS_BASE
            try:
                api_module.STEMS_BASE = Path(temporary)
                job_folder = Path(temporary) / job_id
                job_folder.mkdir()
                audio_path = job_folder / "vocals.wav"
                audio_path.write_bytes(b"0123456789")
                ranged = self.client.get(
                    f"/api/stems/{job_id}/vocals.wav", headers={"Range": "bytes=2-5"}
                )
                self.assertEqual(ranged.status_code, 206)
                self.assertEqual(ranged.data, b"2345")
                ranged.close()
                download = self.client.get(f"/api/stems/{job_id}/vocals.wav?download=1")
                self.assertEqual(download.status_code, 200)
                self.assertIn("attachment", download.headers["Content-Disposition"])
                download.close()
            finally:
                api_module.STEMS_BASE = original

    def test_zip_download_contains_four_stems_and_cleans_temporary_archive(self):
        job_id = "c" * 32
        with tempfile.TemporaryDirectory() as temporary:
            original_base = api_module.STEMS_BASE
            original_work = api_module.WORK_DIR
            original_downloads = api_module.DOWNLOAD_FOLDER
            try:
                root = Path(temporary)
                api_module.STEMS_BASE = root / "stems"
                api_module.WORK_DIR = root
                api_module.DOWNLOAD_FOLDER = root / "downloads"
                api_module.DOWNLOAD_FOLDER.mkdir()
                job_folder = api_module.STEMS_BASE / job_id
                job_folder.mkdir(parents=True)
                for stem_name in ("vocals.wav", "drums.wav", "bass.wav", "other.wav"):
                    (job_folder / stem_name).write_bytes(stem_name.encode())
                response = self.client.get(f"/api/download-all/{job_id}")
                with zipfile.ZipFile(io.BytesIO(response.data)) as archive:
                    self.assertEqual(set(archive.namelist()), {
                        "vocals.wav", "drums.wav", "bass.wav", "other.wav"
                    })
                self.assertEqual(response.status_code, 200)
                response.close()
                self.assertEqual(list(api_module.DOWNLOAD_FOLDER.glob("stems_*.zip")), [])
            finally:
                api_module.STEMS_BASE = original_base
                api_module.WORK_DIR = original_work
                api_module.DOWNLOAD_FOLDER = original_downloads


if __name__ == "__main__":
    unittest.main()
