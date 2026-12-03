export function getSeparationErrorMessage(error) {
  if (error?.code === 'ECONNABORTED') {
    return 'The request timed out. Please try again.';
  }
  const status = error?.response?.status;
  if (status === 400) return 'Invalid request. Check the file and try again.';
  if (status === 413) return 'File too large. Max 50MB.';
  if (status === 415) return 'Only WAV and MP3 files are allowed.';
  if (status === 429) return 'Too many requests. Please wait a moment and try again.';
  if (status === 500) return 'Processing failed. Try again.';
  if (status === 504) return 'The service timed out. Please try again.';
  if (!error?.response) return 'Service unavailable. Please try again later.';
  return 'Processing failed. Please try again.';
}
