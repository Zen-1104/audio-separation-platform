import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
import soundfile as sf
import torch
import torchaudio

from Core import dymn10_service as service


BACKEND = Path(__file__).resolve().parents[1]
DEV_AUDIO = BACKEND / "data/FSD50K.dev_audio/100400.wav"


class NatureDymnServiceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not DEV_AUDIO.is_file():
            raise unittest.SkipTest("Permitted FSD50K development recording 100400.wav is unavailable")
        service._load_model()

    def test_package_integrity_and_model_output(self):
        status = service.model_status()
        self.assertTrue(status["available"])
        self.assertTrue(status["loaded"])
        metadata = service.load_package_metadata()
        self.assertEqual(metadata["source_checkpoint_sha256"], "1c26fce12882f6d8e459edf0c4508254d044e08f35c9da373a3dca6261535562")
        self.assertEqual(metadata["class_count"], 200)

        result = service.predict_file(DEV_AUDIO, top_k=200)
        repeated_result = service.predict_file(DEV_AUDIO, top_k=200)
        predictions = result["predictions"]
        self.assertEqual(len(predictions), 200)
        self.assertEqual([item["rank"] for item in predictions], list(range(1, 201)))
        self.assertEqual({item["class_id"] for item in predictions}, set(range(200)))
        self.assertTrue(all(np.isfinite(item["score"]) and np.isfinite(item["raw_logit"]) for item in predictions))
        self.assertTrue(all(predictions[index]["score"] >= predictions[index + 1]["score"] for index in range(199)))
        self.assertIn("not a calibrated probability", result["score_semantics"])
        self.assertEqual(result["model_sample_rate_hz"], 32000)
        np.testing.assert_allclose(
            [item["raw_logit"] for item in predictions],
            [item["raw_logit"] for item in repeated_result["predictions"]],
            rtol=0,
            atol=0,
        )

    def test_modified_weights_fail_closed(self):
        with patch.object(service, "_model", None), patch.object(service, "_sha256", return_value="0" * 64):
            with self.assertRaises(service.NatureDymnUnavailable):
                service._load_model()

    def test_preprocessing_matches_research_decode_and_frontend(self):
        production_wave, _duration, input_rate = service.preprocess_audio_file(DEV_AUDIO)
        audio, source_rate = sf.read(str(DEV_AUDIO), dtype="float32", always_2d=True)
        reference_wave = torch.from_numpy(audio.mean(axis=1).copy()).unsqueeze(0)
        if source_rate != 32000:
            reference_wave = torchaudio.functional.resample(reference_wave, source_rate, 32000)
        self.assertEqual(input_rate, source_rate)
        torch.testing.assert_close(production_wave, reference_wave, rtol=0, atol=1e-7)

        research_frontend = service._mel_frontend
        with torch.inference_mode():
            production_features = research_frontend(production_wave).unsqueeze(1)
            reference_features = research_frontend(reference_wave).unsqueeze(1)
        torch.testing.assert_close(production_features, reference_features, rtol=0, atol=1e-7)
        self.assertEqual(tuple(production_features.shape[:3]), (1, 1, 128))

    def test_invalid_and_overlong_audio_are_rejected(self):
        with tempfile.TemporaryDirectory() as temporary:
            invalid = Path(temporary) / "invalid.wav"
            invalid.write_bytes(b"not an audio file")
            with self.assertRaises(service.NatureDymnInvalidAudio):
                service.preprocess_audio_file(invalid)

            overlong = Path(temporary) / "long.wav"
            sf.write(overlong, np.zeros(3200, dtype=np.float32), 32000)
            with patch.object(service, "MAX_DURATION_SECONDS", 0.05):
                with self.assertRaises(service.NatureDymnDurationLimit):
                    service.preprocess_audio_file(overlong)
                with patch.object(service, "_load_model") as load_model:
                    with self.assertRaises(service.NatureDymnDurationLimit):
                        service.predict_file(overlong)
                    load_model.assert_not_called()

    def test_inference_slot_rejects_concurrent_request(self):
        self.assertTrue(service._inference_lock.acquire(blocking=False))
        try:
            with self.assertRaises(service.NatureDymnBusy):
                service.predict_file(DEV_AUDIO)
        finally:
            service._inference_lock.release()


if __name__ == "__main__":
    unittest.main()
