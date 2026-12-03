import axios from 'axios';
const BASE_URL = (import.meta.env.VITE_API_URL || '').replace(/\/+$/, '');
const apiClient = axios.create({
  baseURL: BASE_URL,
  timeout: 360_000
});
export function getAudioProcessingEndpoint(domain, classifier = 'esc50') {
  return domain === 'nature' && classifier === 'dymn10' ? '/api/nature/dymn10' : '/api/separate';
}

/** Check API availability and model-loading status. */
export async function checkHealth({
  signal,
  timeout = 10_000
} = {}) {
  const response = await apiClient.get('/api/health', {
    signal,
    timeout
  });
  return response.data;
}

/** Upload a WAV, MP3, FLAC, or OGG file for a selected processing mode. */
export async function separateAudio(file, domain = 'music', signal, classifier = 'esc50') {
  const formData = new FormData();
  formData.append('audio', file);
  formData.append('domain', domain);
  const useDymn10 = domain === 'nature' && classifier === 'dymn10';
  if (useDymn10) formData.append('top_k', '200');
  const endpoint = getAudioProcessingEndpoint(domain, classifier);
  const response = await apiClient.post(endpoint, formData, {
    signal
  });
  return response.data;
}

/** Build the absolute URL used by the browser's audio player. */
export function getStemAudioUrl(audioUrl) {
  return `${BASE_URL}${audioUrl}`;
}
export function getStemPeaksUrl(peaksUrl) {
  return `${BASE_URL}${peaksUrl}`;
}

/** Download an individual separated stem as WAV. */
export function downloadStem(audioUrl, stemName) {
  const filename = `${stemName.toLowerCase().replace(/\s+/g, '_')}.wav`;
  const anchor = document.createElement('a');
  anchor.href = `${BASE_URL}${audioUrl}${audioUrl.includes('?') ? '&' : '?'}download=1`;
  anchor.download = filename;
  anchor.rel = 'noopener';
  anchor.style.display = 'none';
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
}

/** Download all separated music stems as one ZIP archive. */
export async function downloadAllStems(jobId) {
  if (!jobId) throw new Error('No result job ID was provided.');
  const safeJobId = encodeURIComponent(jobId);
  const url = `${BASE_URL}/api/download-all/${safeJobId}`;
  const response = await fetch(url);
  if (!response.ok) {
    const payload = await response.json().catch(() => null);
    throw new Error(payload?.error || `Could not prepare the ZIP archive (HTTP ${response.status}).`);
  }

  // The current API streams a temporary ZIP and does not implement byte ranges.
  // Cancel this validation response without buffering the archive, then let the
  // browser perform the real download directly to disk.
  await response.body?.cancel().catch(() => {});
  window.location.assign(url);
}
