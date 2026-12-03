# Audio Separation Platform — Frontend

React 18 + Vite interface for the Flask audio-processing API.

## Requirements

- Node.js 18+
- Backend API available locally at `http://localhost:5001` or through `VITE_API_URL`

## Install and run

```bash
npm ci
```

For local development, create `.env.local`:

```dotenv
VITE_API_URL=http://localhost:5001
```

Start the Vite server at http://localhost:3000:

```bash
npm run dev
```

Create a production build with `npm run build`.

## Modes

- **Music:** separates audio into vocals, drums, bass, and other stems, with experimental per-stem genre predictions. Individual WAV files and the complete stem ZIP can be downloaded.
- **Nature:** predicts an ESC-50 environmental sound category for the full recording. It does not separate the soundscape into isolated sources.

Supported file extensions are WAV, MP3, FLAC, and OGG, up to 50 MB. The frontend performs preliminary validation; the backend independently validates uploads.
