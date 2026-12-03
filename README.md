# Audio Separation Platform


<img width="1280" height="718" alt="Screenshot 2026-04-25 at 3 39 48 PM" src="https://github.com/user-attachments/assets/d81576fb-9789-4324-80a0-ee338874ae2b" />


---
This is a full-stack audio application to separate different elements in music, classify genres of music and nature sounds. Nature sounds and music are processed with different algorithms and models.


Live demo: [audio-separation-platform.vercel.app](https://audio-separation-platform.vercel.app) (Please note, latest local changes may not have been updated on the website).


---


## What it does


Upload an audio file (WAV, MP3, FLAC, OGG) and choose one of the following:


Music mode — Demucs htdemucs) separates a recording into vocals, drums, bass, and other stems. A ResNet-18 model trained on GTZAN makes an initial prediction of the genre of each stem. Users can play back each stem, view its spectrogram, and download stems individually, or download all stems as a single ZIP file.


Nature mode: Classifies the complete audio recording. By default, it uses ESC-50, which contains 50 categories of environmental sounds. It returns the top three predicted sounds, as well as an “Unrecognised Sound” label, if none of the model predictions meet the threshold set by the model’s heuristic. If enabled, the experimental DyMN10 V2 model can identify 200 environmental sound categories, and can return uncalibrated model scores.


Nature mode does not separate the audio to isolate individual environmental sounds, nor can it be used to detect the species of animals. Also, it cannot identify when in the recording the sound occurred. Both modes display a waveform and a spectrogram of the audio. Users can skip to different parts of the audio, and can download individual audio files.


---


## Architecture


This project uses React with Vite for the frontend and Flask for the backend. Currently the frontend is hosted on Vercel and the backend is hosted on Hugging Face Spaces using Docker. Any changes to the code would need to be deployed to the hosted versions of these applications to see the changes.


Frontend - React 18 with Vite and React Router are used. WaveSurfer.js is used to display audio waveforms and play audio. Three.js and React Three Fiber are used to display the background. API requests are made using Axios. The experimental frontend flag along with the health check determines the Nature mode classifier to use.


Backend — Flask routes in backend/Api/app.py validate uploads, enforce a 50 MiB audio limit, and dispatch music or Nature requests. Music separation runs Demucs as a subprocess. GTZAN and ESC-50 share ResNet-18. DyMN10, on the other hand, runs a separate service. This service loads an optional package for experimental inference, checks the hash of the model and vocabulary, limits the length of the audio, and only permits one inference per process.


The backend generates and caches spectrogram PNGs on request, creates bounded waveform-peak data, serves audio and stem files with conditional/range support, and creates ZIP downloads. scripts/start-local.sh starts and checks the local Flask and Vite services. The backend Dockerfile defines a CPU-oriented image; frontend/vercel.json configures SPA routing. DyMN10 is opt-in with feature flags on both backend and frontend. It is not currently the default classifier.


---


## Project structure


This repository only contains code for the application and its configurations. It does not contain data, models, packages used to build and run the application, outputs of running the application, and previous private versions V1-V4.


```
audio-separation-platform/
├── backend/
│   ├── Api/
│   │   ├── init.py
│   │   └── app.py
│   ├── Core/
│   │   ├── dymn10_service.py
│   │   ├── esc50_dataset.py
│   │   ├── gtzan_dataset.py
│   │   ├── inference.py
│   │   └── resnet_model.py
│   ├── Models/
│   │   └── nature_dymn10_v2_20261128/
│   │       ├── README.md
│   │       ├── metadata.json
│   │       ├── vocabulary.csv
│   │       └── vendor/EfficientAT/
│   ├── tests/
│   ├── training-scripts/
│   │   ├── train_esc50.py
│   │   └── train_gtzan.py
│   ├── .dockerignore
│   ├── .python-version
│   ├── Dockerfile
│   └── requirements.txt
├── frontend/
│   ├── public/
│   ├── src/
│   │   ├── components/
│   │   ├── hooks/
│   │   ├── pages/
│   │   ├── services/api.js
│   │   └── utils/
│   ├── tests/
│   ├── eslint.config.mjs
│   ├── index.html
│   ├── package.json
│   ├── package-lock.json
│   ├── vercel.json
│   ├── vite.config.js
│   └── .nvmrc
├── scripts/start-local.sh
├── .gitattributes
├── .gitignore
└── README.md
```


The complete local research workspace has other datasets, checkpoints, manifest files, outputs of evaluations and previous versions (V1-V4) of research. It is separate from this repository. Model weights and the ESC-50 metadata CSV required at run time are not present in this repository.


---


## Models


For ESC-50 and GTZAN, we use ResNet-18, pre-trained on ImageNet, and adapt it for use with single channel mel spectrograms. For input with a single channel, the weights of the first layer, which correspond to RGB, are averaged. The final linear layer uses dropout (p=0.3) followed by a dataset-specific linear classifier.


Nature model (ESC-50) — The default model predicts one of 50 ESC-50 classes for 5 second clips at 22,050 Hz. To extract features, we first compute a 128 band mel spectrogram of the clip. If the model prediction is less than 0.25, the sound is considered as “Unrecognized Sound”. ESC-50 classes are limited by the available categories.


Music model (GTZAN) — Each stem is classified into one of ten GTZAN genres by a ResNet-18. Possible genres include blues, classical, country, disco, hip-hop, jazz, metal, pop, reggae, and rock. This classification is based on a 30 second, 22,050 Hz segment using a 64 band mel spectrogram. Results of genre classification should be considered exploratory. The 0.25 cutoff is not a true confidence threshold.


Experimental Nature model (DyMN10 V2) — This is an EfficientAT DyMN10 model, initialized with AudioSet weights and adapted to a multi-label classification problem on the FSD50K dataset with 200 classes. For inference on the full recording, 32 kHz is used with the EfficientAT frontend of the model. Raw logits, sigmoid activations, and ranked labels are returned. Sigmoids should not be used as actual confidence scores of predictions. Currently, 120 seconds is the maximum length of recordings for which classification is performed. This model performs clip-level classification; it cannot be used for source separation or event detection. Broad scientific acceptance is currently lacking. This model is disabled by default in the backend. To use this model in the frontend, the feature flag for experimental models must be set, and the model package must be available.


Models and metadata files are available where permitted by license. Model weights are not provided. Weights for ESC-50 and GTZAN, as well as label metadata for ESC-50 and inference weights for DyMN10 must be downloaded elsewhere from approved resources. No model download link is provided here.


---


## API reference


Base URL for the existing hosted backend: https://zen-4011-audio-separation-model.hf.space. For local use, the API is at http://127.0.0.1:5001.


### GET /api/health


Returns the health status of the service, if the ESC-50 and GTZAN models have loaded, and the status of DyMN10.


```json
{
"status": "ok",
"models_loaded": true,
"dymn10": {
"enabled": false,
"available": false,
"loaded": false,
"model_version": "dymn10-fsd50k-v2-20261128-epoch7",
"class_count": 200,
"score_semantics": "uncalibrated sigmoid activation of raw multi-label logits"
  }
}
```


### GET /api/nature/dymn10/status


Returns whether the experimental classifier is enabled and ready to use, as well as various model properties.


### POST /api/separate


Accepts multipart form data. Can output audio stems or classify a standard ESC-50 audio file. The following are the expected fields of the post request:


| Field | Type | Description |
|---|---|---|
| audio | File | WAV, MP3, FLAC, or OGG audio (maximum 50 MiB) |
| domain | string | "music" or "nature"; defaults to "music" |


For music, stems contains available stem results with name, label, closest_match, top3, recognised, confidence, audio_url, peaks_url, and spectrogram_url. For standard Nature Mode, stems contains one Full Recording result with the same classification fields.


Sample Music Output:


```json
{
"job_id": "0123456789abcdef0123456789abcdef",
"domain": "music",
"processing_time": 42.1,
"stems": [
    {
"id": "0123456789abcdef0123456789abcdef_vocals",
"name": "Vocals",
"genre": "Hip-Hop",
"best_guess": "Hip-Hop",
"confidence": 0.81,
"recognised": true,
"top3": [
        { "label": "Hip-Hop", "confidence": 0.81 },
        { "label": "Pop", "confidence": 0.11 },
        { "label": "Reggae", "confidence": 0.05 }
      ],
"audio_url": "/api/stems/0123456789abcdef0123456789abcdef/vocals.wav",
"peaks_url": "/api/stems/0123456789abcdef0123456789abcdef/vocals.peaks.json",
"spectrogram_url": "/api/spectrograms/0123456789abcdef0123456789abcdef_vocals.png"
    }
  ]
}
```


Accepts multipart form data with audio and optional integer top_k (1–200; defaults to 200). The experimental endpoint returns model_backend, model_version, score_semantics, task, class_count, timing and audio metadata, plus ranked predictions. Each prediction contains class_id, label, mid, rank, score, and raw_logit. The response also includes job_id, domain_detected, audio_url, peaks_url, and spectrogram_url. This feature will return an error if it is not enabled, or if its model package is not installed.


Example output (scores are just for example, actual output may vary):


```json
{
"model_backend": "dymn10",
"model_version": "dymn10-fsd50k-v2-20261128-epoch7",
"score_semantics": "Uncalibrated sigmoid activation of raw multi-label logits; not a calibrated probability.",
"task": "clip-level multi-label sound classification; no event timestamps",
"class_count": 200,
"predictions": [
    {
"class_id": 0,
"label": "Example sound",
"mid": "/m/example",
"rank": 1,
"score": 0.42,
"raw_logit": -0.32
    }
  ]
}
```


### POST /api/classify


Accepts audio and optional domain music or nature) as multipart form data. Returns the compact top classification result: label, closest_match, confidence, recognised, and top3. This route uses the standard classifiers.


### GET /api/stems<job_folder><stem_name>


Streams an individual separated WAV. The ?download=1 query requests a download. Conditional responses support browser seeking/range requests.


### GET /api/stems<job_folder><stem_name>.peaks.json


Get precomputed peak values for a stem.


### GET /api/audio<filename>


Streams an uploaded Nature recording. ?download=1 requests a download; conditional/range responses support audio seeking.


### GET /api/spectrograms<filename>


Gets the generated/cached PNG spectrogram; creates it on the fly if needed. The same route serves full-recording waveform peaks when the filename ends in _full.peaks.json.


### GET /api/download-all<job_id>


Gets a ZIP file of the music stems for this job.


---


## Local Development


### Prerequisites


- Python 3.11 (see backend/.python-version).
- Node.js 20 or later (see frontend/.nvmrc and package.json).
- FFmpeg available on the system brew install ffmpeg on macOS).
- Separately provided model weights and ESC-50 label metadata.


A fresh checkout does not include virtual environments, node_modules, datasets, label metadata, or trained weights. The existing launcher expects a project environment at .environments/nature and installed frontend dependencies. Create the following environment to install backend packages using python requirements and frontend packages using the npm lockfile:


```bash
python3.11 -m venv .environments/nature
.environments/nature/bin/python -m pip install -r backend/requirements.txt
cd frontend && npm ci
```


Provision backend/Models/esc50_resnet_v1.pth, backend/Models/gtzan_resnet_v1.pth, and the ESC-50 label metadata at backend/data/esc50.csv from authorized project resources before using the standard classifiers. To enable experimental DyMN10, provision the complete package including model_state.pt; set NATURE_DYMN10_PACKAGE_DIR if it is outside the default backend model directory.


From the main folder of the project run the following command to start both local services.


```bash
./scripts/start-local.sh
```


The launcher uses Python from .environments/nature, frontend dependencies in frontend/node_modules, checks both ports, and waits for the frontend and backend health endpoint. The frontend is at http://127.0.0.1:3000/; the backend is at http://127.0.0.1:5001; health is at http://127.0.0.1:5001/api/health. Press Ctrl-C to stop the services started by this script.


The launcher starts DyMN10, an experimental option for local development, if its package is available on the machine. In other configurations, the backend requires NATURE_DYMN10_ENABLED=1, and the frontend requires VITE_NATURE_DYMN10_EXPERIMENTAL=1. VITE_API_URL can point the frontend to a different backend origin; Vite’s local development proxy otherwise forwards /api to port 5001.


---


## Training the models


Training scripts are in backend/training-scripts/. Separate datasets and metadata must be provided. They are not contained in this repository. The scripts expect to be run with backend/ as the working directory.


ESC-50 (Nature model)


The script reads backend/data/esc50.csv and audio from datasets/raw/esc50/audio/. Put the ESC-50 data and metadata in those folders prior to training.


```bash
cd backend
../.environments/nature/bin/python training-scripts/train_esc50.py
```


The script writes Models/esc50_resnet_v1.pth.


GTZAN (Music model)


The script reads genre folders from datasets/raw/gtzan/genres_original/.


```bash
cd backend
../.environments/nature/bin/python training-scripts/train_gtzan.py
```


The script writes Models/gtzan_resnet_v1.pth. This directory contains files pertaining to the ResNet-18 model. Private training code and datasets for DyMN10 V2 are not included in this repository.


---


## Deployment


### Backend (Hugging Face)


The existing backend endpoint is https://zen-4011-audio-separation-model.hf.space. backend/Dockerfile defines a CPU-oriented Python 3.11 image, installs pinned PyTorch/TorchAudio/TorchVision CPU wheels, installs backend/requirements.txt, installs FFmpeg and libsndfile, provisions Demucs htdemucs during image build, and starts Gunicorn on the injected PORT (7860 by default). Your deployment build context must contain model files and other files needed for ESC-50. This does not confirm the latest change was deployed.


### Frontend (Vercel)


The existing frontend endpoint is https://audio-separation-platform.vercel.app. The Vercel project should use frontend/ as its application root; frontend/vercel.json supplies SPA rewrites. Set VITE_API_URL to the backend origin when the frontend is served from a different origin. Changes made on the local source code are not verified to have been successfully deployed.


---


## Tech stack


| Layer | Technology |
|---|---|
| Frontend framework | React 18.2 |
| Build tool | Vite 5 |
| Routing | React Router 7 |
| Audio visualisation | WaveSurfer.js 7 |
| 3D background | Three.js, React Three Fiber |
| HTTP client | Axios 1 |
| Backend framework | Flask 3, Flask-CORS 6 |
| WSGI server | Gunicorn 21 |
| Audio separation | Demucs 4 htdemucs) |
| Deep learning | PyTorch 2.2, TorchAudio 2.2, TorchVision 0.17 |
| Audio processing | Librosa 0.11, SoundFile, SciPy |
| Containerisation | Docker |
| Frontend hosting configuration | Vercel |
| Backend hosting configuration | Hugging Face Docker Space |


---


## Screenshots


<img width="1280" height="756" alt="Screenshot 2026-04-25 at 5 00 07 PM" src="https://github.com/user-attachments/assets/3f0fca09-36be-427f-8b7c-c0912e6487a2" />
<img width="1280" height="750" alt="Screenshot 2026-04-25 at 5 00 21 PM" src="https://github.com/user-attachments/assets/126dc48f-5014-4a84-9fc3-8f68a4c37c33" />
<img width="1280" height="752" alt="Screenshot 2026-04-25 at 5 01 41 PM" src="https://github.com/user-attachments/assets/3a340cbe-781c-4754-ba74-394cadc48df9" />


---


## Known limitations


- On the backend, Demucs is run on CPU and takes longer to run with longer songs. The maximum song size is 50 MiB. There is a processing timeout of 240 seconds by default, which can be changed.
- GTZAN genre predictions are exploratory and can only predict one of 10 classes. Do not rely on them to accurately identify genres.
- ESC-50 Nature Mode is limited to its 50 classes. It uses an application score threshold to predict “Unrecognised Sound” which is not a proper uncertainty prediction.
- DyMN10 V2 is experimental and is only turned on with the local launcher. Its sigmoid score outputs should not be used as probabilities, due to weak labels.
- Nature Mode does not predict environmental source, animal species or localise any events, but simply predicts full length recordings.
- Weights and metadata for ESC-50 classes need to be separately downloaded and are not included in the source code. You will need to install these dependencies and resources before using the project.
- Uploads, separated stems, spectrograms, waveform data, and download archives use local/container temporary storage under AUDIO_WORK_DIR (default /tmp/audio-separation-platform). Outputs don’t last beyond container replacement; expired outputs are cleaned up based on the retention window you set.
- Existing hosted endpoints may be older than your local source. This README doesn’t mean the newest version has been deployed.