import { describe, expect, it } from 'vitest';
import { MAX_SIZE_BYTES, formatBytes, formatDuration, validateAudioFile } from '../src/utils/fileValidation';
const file = (name, type, size) => ({
  name,
  type,
  size
});
describe('validateAudioFile', () => {
  it('accepts matching audio extension and MIME type', () => {
    expect(validateAudioFile(file('song.wav', 'audio/wav', 1024))).toEqual({
      valid: true,
      error: null
    });
  });
  it('rejects an allowed MIME type paired with an unsupported extension', () => {
    expect(validateAudioFile(file('song.txt', 'audio/wav', 1024))).toEqual({
      valid: false,
      error: 'Use a WAV, MP3, FLAC, or OGG filename extension.'
    });
  });
  it('rejects an unsupported extension and MIME type', () => {
    expect(validateAudioFile(file('song.txt', 'application/pdf', 1024))).toEqual({
      valid: false,
      error: 'Only WAV, MP3, FLAC, and OGG files are allowed.'
    });
  });
  it('allows a supported extension when Safari provides a generic MIME type', () => {
    expect(validateAudioFile(file('song.mp3', 'application/octet-stream', 1024)).valid).toBe(true);
  });
  it('accepts a file exactly at the 50 MB limit', () => {
    expect(validateAudioFile(file('song.wav', 'audio/wav', MAX_SIZE_BYTES)).valid).toBe(true);
  });
  it('rejects a file over the 50 MB limit', () => {
    expect(validateAudioFile(file('song.wav', 'audio/wav', MAX_SIZE_BYTES + 1))).toEqual({
      valid: false,
      error: 'File too large. Maximum size is 50 MB.'
    });
  });
  it('rejects zero-byte files', () => {
    expect(validateAudioFile(file('empty.wav', 'audio/wav', 0))).toEqual({
      valid: false,
      error: 'File is empty. Please select a non-empty audio file.'
    });
  });
});
describe('formatBytes', () => {
  it('formats bytes, kibibytes, and mebibytes', () => {
    expect(formatBytes(0)).toBe('0 B');
    expect(formatBytes(1024)).toBe('1.0 KB');
    expect(formatBytes(1024 * 1024)).toBe('1.0 MB');
  });
});
describe('formatDuration', () => {
  it('formats minutes and seconds and preserves the empty placeholder', () => {
    expect(formatDuration(0)).toBe('--:--');
    expect(formatDuration(65)).toBe('1:05');
    expect(formatDuration(3600)).toBe('60:00');
  });
});
