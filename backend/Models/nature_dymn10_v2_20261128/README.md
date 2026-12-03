# Nature Mode DyMN10 V2 inference package

This package contains the selected V2 inference weights, the source EfficientAT model/frontend files, and the frozen FSD50K vocabulary. It excludes optimizer state, training RNG state, datasets, and historical checkpoints. The source research checkpoint remains preserved separately.

The model is experimental and remains disabled by default until independent evaluation is reviewed. Scores are sigmoid activations, not calibrated probabilities. See `metadata.json` for hashes, preprocessing, versions, split and evaluation provenance. EfficientAT licensing is included in `vendor/EfficientAT/LICENSE`.
