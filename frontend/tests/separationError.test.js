import { describe, expect, it } from 'vitest';
import { getSeparationErrorMessage } from '../src/utils/separationError';
describe('getSeparationErrorMessage', () => {
  it('maps an Axios timeout distinctly', () => {
    expect(getSeparationErrorMessage({
      code: 'ECONNABORTED'
    })).toBe('The request timed out. Please try again.');
  });
  it.each([[400, 'Invalid request. Check the file and try again.'], [413, 'File too large. Max 50MB.'], [415, 'Only WAV and MP3 files are allowed.'], [429, 'Too many requests. Please wait a moment and try again.'], [500, 'Processing failed. Try again.'], [504, 'The service timed out. Please try again.']])('maps HTTP %i without changing its user message', (status, expected) => {
    expect(getSeparationErrorMessage({
      response: {
        status
      }
    })).toBe(expected);
  });
  it('maps a network failure without an HTTP response', () => {
    expect(getSeparationErrorMessage(new Error('offline'))).toBe('Service unavailable. Please try again later.');
  });
});
