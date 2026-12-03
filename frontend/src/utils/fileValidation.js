export const ALLOWED_TYPES = ['audio/wav', 'audio/wave', 'audio/x-wav', 'audio/mpeg', 'audio/mp3', 'audio/flac', 'audio/x-flac', 'audio/ogg', 'application/ogg'];
export const ALLOWED_EXTENSIONS = ['.wav', '.mp3', '.flac', '.ogg'];
export const MAX_SIZE_BYTES = 50 * 1024 * 1024; // 50 MB

/**
 * Validate an audio file against the same extensions and size limit as the API.
 * The extension is checked as some browsers provide an empty or generic MIME type.
 * @param {File} file
 * @returns {{ valid: boolean, error: string | null }}
 */
export function validateAudioFile(file) {
  if (!file) {
    return {
      valid: false,
      error: 'No file selected.'
    };
  }
  if (file.size === 0) {
    return {
      valid: false,
      error: 'File is empty. Please select a non-empty audio file.'
    };
  }
  const lastDot = file.name.lastIndexOf('.');
  const extension = lastDot >= 0 ? file.name.slice(lastDot).toLowerCase() : '';
  const typeOk = ALLOWED_TYPES.includes((file.type || '').toLowerCase());
  const extensionOk = ALLOWED_EXTENSIONS.includes(extension);
  if (!typeOk && !extensionOk) {
    return {
      valid: false,
      error: 'Only WAV, MP3, FLAC, and OGG files are allowed.'
    };
  }
  if (!extensionOk) {
    return {
      valid: false,
      error: 'Use a WAV, MP3, FLAC, or OGG filename extension.'
    };
  }
  if (file.size > MAX_SIZE_BYTES) {
    return {
      valid: false,
      error: 'File too large. Maximum size is 50 MB.'
    };
  }
  return {
    valid: true,
    error: null
  };
}

/** Format bytes to a human-readable string. */
export function formatBytes(bytes) {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

/** Format seconds as m:ss. */
export function formatDuration(seconds) {
  if (!seconds) return '--:--';
  const minutes = Math.floor(seconds / 60);
  const remainingSeconds = Math.floor(seconds % 60);
  return `${minutes}:${remainingSeconds.toString().padStart(2, '0')}`;
}
