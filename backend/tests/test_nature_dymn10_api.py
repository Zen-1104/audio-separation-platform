import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
import soundfile as sf

import Api.app as api
from Core.dymn10_service import NatureDymnInvalidAudio


class NatureDymnApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        api.app.config.update(TESTING=True)
        cls.client = api.app.test_client()

    def test_experimental_endpoint_is_disabled_by_default(self):
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("NATURE_DYMN10_ENABLED", None)
            response = self.client.post("/api/nature/dymn10")
        self.assertEqual(response.status_code, 503)
        self.assertIn("disabled", response.get_json()["error"])

    def test_top_k_is_validated_before_upload(self):
        with patch.dict(os.environ, {"NATURE_DYMN10_ENABLED": "1"}), patch(
            "Core.dymn10_service.is_available", return_value=True
        ):
            response = self.client.post("/api/nature/dymn10", data={"top_k": "201"})
        self.assertEqual(response.status_code, 400)
        self.assertIn("top_k", response.get_json()["error"])

    def test_valid_request_returns_dymn_schema_and_preserves_audio_for_controls(self):
        with tempfile.TemporaryDirectory() as temporary:
            upload_dir = Path(temporary) / "uploads"
            spec_dir = Path(temporary) / "specs"
            upload_dir.mkdir()
            spec_dir.mkdir()
            prediction = {
                "model_backend": "dymn10",
                "model_version": "dymn10-fsd50k-v2-20261128-epoch7",
                "score_semantics": "uncalibrated activation",
                "task": "clip-level multi-label sound classification; no event timestamps",
                "class_count": 200,
                "duration_seconds": 2.0,
                "input_sample_rate_hz": 32000,
                "model_sample_rate_hz": 32000,
                "processing_time_seconds": 0.5,
                "predictions": [{"class_id": 3, "mid": "/m/test", "label": "Rain", "rank": 1, "score": 0.7, "raw_logit": 0.8}],
            }

            def write_peaks(_audio_path, peaks_path):
                Path(peaks_path).write_text('{"duration":2,"peaks":[[0,1]]}')
                return Path(peaks_path)

            with (
                patch.dict(os.environ, {"NATURE_DYMN10_ENABLED": "1"}),
                patch("Core.dymn10_service.is_available", return_value=True),
                patch("Core.dymn10_service.predict_file", return_value=prediction),
                patch.object(api, "generate_waveform_peaks", side_effect=write_peaks),
                patch.object(api, "UPLOAD_FOLDER", upload_dir),
                patch.object(api, "SPEC_FOLDER", spec_dir),
            ):
                response = self.client.post(
                    "/api/nature/dymn10",
                    data={"top_k": "200", "audio": (io.BytesIO(b"audio bytes"), "clip.wav")},
                    content_type="multipart/form-data",
                )

            self.assertEqual(response.status_code, 200)
            body = response.get_json()
            self.assertEqual(body["model_backend"], "dymn10")
            self.assertEqual(body["predictions"][0]["label"], "Rain")
            self.assertIn("/api/audio/", body["audio_url"])
            self.assertIn("/api/spectrograms/", body["peaks_url"])
            self.assertEqual(len(list(upload_dir.iterdir())), 1)

    def test_invalid_audio_error_is_returned_safely_and_upload_is_removed(self):
        with tempfile.TemporaryDirectory() as temporary:
            upload_dir = Path(temporary) / "uploads"
            spec_dir = Path(temporary) / "specs"
            upload_dir.mkdir()
            spec_dir.mkdir()
            with (
                patch.dict(os.environ, {"NATURE_DYMN10_ENABLED": "1"}),
                patch("Core.dymn10_service.is_available", return_value=True),
                patch("Core.dymn10_service.predict_file", side_effect=NatureDymnInvalidAudio("Invalid audio.")),
                patch.object(api, "UPLOAD_FOLDER", upload_dir),
                patch.object(api, "SPEC_FOLDER", spec_dir),
            ):
                response = self.client.post(
                    "/api/nature/dymn10",
                    data={"audio": (io.BytesIO(b"bad"), "clip.wav")},
                    content_type="multipart/form-data",
                )
            self.assertEqual(response.status_code, 400)
            self.assertEqual(response.get_json(), {"error": "Invalid audio."})
            self.assertEqual(list(upload_dir.iterdir()), [])

    def test_real_model_upload_inference_and_result_assets(self):
        """Exercise Flask upload -> packaged model -> waveform/audio result URLs."""
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            upload_dir = root / "uploads"
            spec_dir = root / "specs"
            upload_dir.mkdir()
            spec_dir.mkdir()
            sample_rate = 32000
            time_axis = np.arange(sample_rate, dtype=np.float32) / sample_rate
            signal = (0.15 * np.sin(2 * np.pi * 440 * time_axis)).astype(np.float32)
            audio_buffer = io.BytesIO()
            sf.write(audio_buffer, signal, sample_rate, format="WAV")
            audio_buffer.seek(0)

            with (
                patch.dict(os.environ, {"NATURE_DYMN10_ENABLED": "1"}),
                patch.object(api, "UPLOAD_FOLDER", upload_dir),
                patch.object(api, "SPEC_FOLDER", spec_dir),
            ):
                response = self.client.post(
                    "/api/nature/dymn10",
                    data={"top_k": "10", "audio": (audio_buffer, "tone.wav")},
                    content_type="multipart/form-data",
                )
                self.assertEqual(response.status_code, 200, response.get_data(as_text=True))
                body = response.get_json()
                self.assertEqual(body["model_backend"], "dymn10")
                self.assertEqual(body["class_count"], 200)
                self.assertEqual(len(body["predictions"]), 10)
                self.assertIn("not a calibrated probability", body["score_semantics"])
                self.assertIn("no event timestamps", body["task"])
                audio_response = self.client.get(body["audio_url"])
                range_response = self.client.get(body["audio_url"], headers={"Range": "bytes=0-127"})
                download_response = self.client.get(f"{body['audio_url']}?download=1")
                peaks_response = self.client.get(body["peaks_url"])

            self.assertEqual(audio_response.status_code, 200)
            self.assertEqual(range_response.status_code, 206)
            self.assertEqual(len(range_response.data), 128)
            self.assertEqual(download_response.status_code, 200)
            self.assertIn("attachment", download_response.headers.get("Content-Disposition", ""))
            self.assertEqual(peaks_response.status_code, 200)
            self.assertEqual(len(list(upload_dir.iterdir())), 1)
            for result_response in (audio_response, range_response, download_response, peaks_response):
                result_response.close()


if __name__ == "__main__":
    unittest.main()
