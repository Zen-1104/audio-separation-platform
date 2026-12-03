"""Tests for the opt-in Nature window experiment; production defaults stay fixed."""

import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
import soundfile as sf
import torch

import Api.app as api_module
from Core import inference


class NatureWindowExperimentTests(unittest.TestCase):
    def test_window_starts_cover_recording_with_regular_hop_and_padded_tail(self):
        self.assertEqual(inference.nature_window_start_times(5), [0.0])
        self.assertEqual(inference.nature_window_start_times(6), [0.0, 2.5])
        self.assertEqual(inference.nature_window_start_times(10), [0.0, 2.5, 5.0])
        self.assertEqual(inference.nature_window_start_times(11), [0.0, 2.5, 5.0, 7.5])

    def test_max_and_mean_aggregate_raw_logits(self):
        logits = torch.tensor([[1.0, 7.0], [5.0, 3.0]])
        self.assertTrue(torch.equal(
            inference.aggregate_nature_window_logits(logits, "max"),
            torch.tensor([[5.0, 7.0]]),
        ))
        self.assertTrue(torch.equal(
            inference.aggregate_nature_window_logits(logits, "mean"),
            torch.tensor([[3.0, 5.0]]),
        ))
        with self.assertRaises(ValueError):
            inference.aggregate_nature_window_logits(logits, "median")

    def test_window_inference_loads_each_window_and_returns_logits(self):
        class FakeModel(torch.nn.Module):
            def forward(self, features):
                return torch.zeros((features.shape[0], 50))

        with tempfile.TemporaryDirectory() as temporary:
            audio_path = Path(temporary) / "seven-seconds.wav"
            sf.write(audio_path, np.zeros(7 * inference.SAMPLE_RATE, dtype=np.float32), inference.SAMPLE_RATE)
            with patch.object(inference, "nature_model", FakeModel()):
                logits, starts = inference.infer_nature_window_logits(audio_path)

        self.assertEqual(starts, [0.0, 2.5])
        self.assertEqual(tuple(logits.shape), (2, 50))

    def test_default_prediction_uses_first_clip_and_preserves_result_fields(self):
        model_logits = torch.zeros((1, 50))
        model_logits[0, 14] = 10
        with patch.dict(os.environ, {inference.NATURE_WINDOWED_ENV: "0"}):
            with patch.object(inference, "preprocess_audio", return_value=torch.zeros((1, 1, 128, 216))) as preprocess:
                with patch.object(inference, "nature_model", return_value=model_logits):
                    with patch.object(inference, "infer_nature_window_logits") as windowed:
                        result = inference.predict_nature("unused-audio.wav")

        preprocess.assert_called_once()
        windowed.assert_not_called()
        self.assertEqual(set(result), {"recognised", "label", "closest_match", "confidence", "top3"})
        self.assertEqual(result["closest_match"], "Chirping Birds")
        self.assertEqual(len(result["top3"]), 3)

    def test_window_path_is_opt_in_and_keeps_the_existing_prediction_schema(self):
        logits = torch.zeros((2, 50))
        logits[0, 10] = 4
        logits[1, 14] = 5
        with patch.dict(os.environ, {
                inference.NATURE_WINDOWED_ENV: "1",
                inference.NATURE_WINDOW_AGGREGATION_ENV: "mean",
        }):
            with patch.object(inference, "preprocess_audio") as preprocess:
                with patch.object(
                    inference,
                    "infer_nature_window_logits",
                    return_value=(logits, [0.0, 2.5]),
                ) as windowed:
                    result = inference.predict_nature("unused-audio.wav")

        windowed.assert_called_once_with("unused-audio.wav")
        preprocess.assert_not_called()
        self.assertEqual(set(result), {"recognised", "label", "closest_match", "confidence", "top3"})
        self.assertEqual(len(result["top3"]), 3)

    def test_nature_api_response_fields_remain_unchanged(self):
        prediction = {
            "label": "Rain",
            "closest_match": "Rain",
            "confidence": 0.4,
            "recognised": True,
            "top3": [{"label": "Rain", "confidence": 0.4}],
        }
        with tempfile.TemporaryDirectory() as temporary:
            audio_path = Path(temporary) / "original.wav"
            audio_path.write_bytes(b"diagnostic placeholder")
            with patch.object(api_module, "cleanup_expired_outputs"):
                with patch.object(api_module, "models_are_loaded", return_value=True):
                    with patch.object(api_module, "save_audio_upload", return_value=(str(audio_path), None)):
                        with patch.object(api_module, "predict_nature", return_value=prediction):
                            with patch.object(api_module, "generate_waveform_peaks"):
                                response = api_module.app.test_client().post(
                                    "/api/separate",
                                    data={"domain": "nature", "audio": (io.BytesIO(b"ignored"), "input.wav")},
                                    content_type="multipart/form-data",
                                )

        self.assertEqual(response.status_code, 200)
        stem = response.get_json()["stems"][0]
        self.assertEqual(
            {key: stem[key] for key in ("label", "closest_match", "confidence", "recognised", "top3")},
            prediction,
        )


if __name__ == "__main__":
    unittest.main()
