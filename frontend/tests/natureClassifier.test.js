import { describe, expect, it } from 'vitest';
import { getAudioProcessingEndpoint } from '../src/services/api';
import { getNatureClassifyButtonLabel } from '../src/utils/naturePresentation';
describe('Nature classifier routing', () => {
  it('routes the explicit experimental DyMN10 selection to its versioned endpoint', () => {
    expect(getAudioProcessingEndpoint('nature', 'dymn10')).toBe('/api/nature/dymn10');
  });
  it('keeps ESC-50 as the standard Nature route', () => {
    expect(getAudioProcessingEndpoint('nature', 'esc50')).toBe('/api/separate');
    expect(getAudioProcessingEndpoint('nature')).toBe('/api/separate');
  });
  it('never routes Music through the Nature endpoint', () => {
    expect(getAudioProcessingEndpoint('music', 'dymn10')).toBe('/api/separate');
  });
  it('uses concise classifier-specific Nature button labels without filenames', () => {
    expect(getNatureClassifyButtonLabel('esc50')).toBe('Classify Nature');
    expect(getNatureClassifyButtonLabel('dymn10')).toBe('Classify Nature · DyMN10 (Experimental)');
  });
});
