import React, { memo, useEffect, useRef, useState } from 'react';
import WaveSurfer from 'wavesurfer.js';
function LedVolumeControl({
  volume,
  onChange
}) {
  const containerRef = useRef(null);
  const TOTAL_LEDS = 14;
  const updateVolume = e => {
    const rect = containerRef.current.getBoundingClientRect();
    const y = e.clientY - rect.top;
    let newVol = 1 - y / rect.height;
    newVol = Math.max(0, Math.min(1, newVol));
    onChange(newVol);
  };
  const handlePointerDown = e => {
    containerRef.current.setPointerCapture(e.pointerId);
    updateVolume(e);
  };
  const handlePointerMove = e => {
    if (containerRef.current.hasPointerCapture(e.pointerId)) {
      updateVolume(e);
    }
  };
  const handleKeyDown = event => {
    let nextVolume = volume;
    if (event.key === 'ArrowUp' || event.key === 'ArrowRight') nextVolume = Math.min(1, volume + 0.05);else if (event.key === 'ArrowDown' || event.key === 'ArrowLeft') nextVolume = Math.max(0, volume - 0.05);else if (event.key === 'Home') nextVolume = 0;else if (event.key === 'End') nextVolume = 1;else return;
    event.preventDefault();
    onChange(nextVolume);
  };
  return <div ref={containerRef} role="slider" tabIndex={0} aria-label="Volume" aria-orientation="vertical" aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.round(volume * 100)} aria-valuetext={`${Math.round(volume * 100)}%`} onPointerDown={handlePointerDown} onPointerMove={handlePointerMove} onKeyDown={handleKeyDown} style={{
    display: 'flex',
    flexDirection: 'column-reverse',
    gap: '3px',
    padding: '2px',
    cursor: 'pointer',
    touchAction: 'none'
  }}>
      {Array.from({
      length: TOTAL_LEDS
    }).map((_, i) => {
      const isActive = i < volume * TOTAL_LEDS;
      const ratio = i / TOTAL_LEDS;
      const r = 255;
      const g = Math.floor(50 + ratio * 200);
      const b = 50;
      const color = `rgb(${r}, ${g}, ${b})`;
      return <div key={i} style={{
        width: '32px',
        height: '4px',
        borderRadius: '1px',
        backgroundColor: isActive ? color : 'rgba(255, 255, 255, 0.08)',
        boxShadow: isActive ? `0 0 6px ${color}` : 'none',
        transition: 'all 0.05s ease'
      }} />;
    })}
    </div>;
}
function WaveformPlayer({
  audioUrl,
  audioFile,
  peaksUrl,
  duration,
  accentColor = '#b829ff'
}) {
  const containerRef = useRef(null);
  const mediaRef = useRef(null);
  const wavesurferRef = useRef(null);
  const [isPlaying, setIsPlaying] = useState(false);
  const [isReady, setIsReady] = useState(false);
  const [volume, setVolume] = useState(1);
  const volumeRef = useRef(1);
  useEffect(() => {
    if (!containerRef.current || !mediaRef.current || !audioUrl && !audioFile) return;
    setIsReady(false);
    let ws = null;
    let cancelled = false;
    const requestController = new AbortController();
    const containerNode = containerRef.current;
    let handlePointerDown;
    let handlePointerUp;
    const initializePlayer = async () => {
      if (cancelled || ws) return;
      ws = WaveSurfer.create({
        container: containerRef.current,
        media: mediaRef.current,
        waveColor: 'rgba(255, 255, 255, 0.15)',
        progressColor: accentColor,
        cursorColor: 'rgba(255,255,255,0.6)',
        barWidth: 2,
        barGap: 2,
        barRadius: 2,
        height: 56,
        normalize: true,
        dragToSeek: true,
        ...(duration ? {
          duration
        } : {})
      });
      wavesurferRef.current = ws;
      ws.on('ready', () => {
        ws.setVolume(volumeRef.current);
        setIsReady(true);
      });
      ws.on('play', () => setIsPlaying(true));
      ws.on('pause', () => setIsPlaying(false));
      ws.on('finish', () => setIsPlaying(false));
      let wasPlayingBeforeDrag = false;
      handlePointerDown = () => {
        if (ws?.isPlaying()) {
          wasPlayingBeforeDrag = true;
          ws.pause();
        } else {
          wasPlayingBeforeDrag = false;
        }
      };
      handlePointerUp = () => {
        if (wasPlayingBeforeDrag) {
          ws?.play();
          wasPlayingBeforeDrag = false;
        }
      };
      containerNode.addEventListener('pointerdown', handlePointerDown);
      window.addEventListener('pointerup', handlePointerUp);
      if (peaksUrl) {
        try {
          const response = await fetch(peaksUrl, {
            signal: requestController.signal
          });
          if (!response.ok) throw new Error('Peak data unavailable');
          const peakData = await response.json();
          if (!cancelled) await ws.load(audioUrl, peakData.peaks, peakData.duration);
          return;
        } catch (error) {
          if (cancelled || error.name === 'AbortError') return;
          console.warn('Could not load precomputed waveform peaks.', error);
          if (!audioFile) {
            if (audioUrl) {
              mediaRef.current.src = audioUrl;
              mediaRef.current.load();
            }
            return;
          }
        }
      }
      if (!cancelled) {
        if (audioFile) mediaRef.current.preload = 'metadata';
        const loadPromise = audioFile ? ws.loadBlob(audioFile) : ws.load(audioUrl);
        loadPromise.catch(error => {
          console.error('Could not load audio waveform.', error);
        });
      }
    };
    const observer = 'IntersectionObserver' in window ? new IntersectionObserver(entries => {
      if (entries.some(entry => entry.isIntersecting)) {
        observer.disconnect();
        initializePlayer();
      }
    }, {
      rootMargin: '250px 0px'
    }) : null;
    if (observer) {
      observer.observe(containerNode);
    } else {
      initializePlayer();
    }
    return () => {
      cancelled = true;
      requestController.abort();
      observer?.disconnect();
      if (handlePointerDown) containerNode.removeEventListener('pointerdown', handlePointerDown);
      if (handlePointerUp) window.removeEventListener('pointerup', handlePointerUp);
      wavesurferRef.current = null;
      ws?.destroy();
    };
  }, [audioUrl, audioFile, peaksUrl, duration, accentColor]);
  const togglePlay = () => {
    wavesurferRef.current?.playPause();
  };
  const handleVolumeChange = newVol => {
    volumeRef.current = newVol;
    setVolume(newVol);
    wavesurferRef.current?.setVolume(newVol);
  };
  return <div style={{
    display: 'flex',
    alignItems: 'center',
    gap: '16px',
    width: '100%'
  }}>
      <audio ref={mediaRef} preload="none" style={{
      display: 'none'
    }} />

      {/* Play / pause */}
      <button aria-label={isPlaying ? 'Pause audio' : 'Play audio'} aria-pressed={isPlaying} onClick={togglePlay} style={{
      width: '44px',
      height: '44px',
      borderRadius: '50%',
      backgroundColor: accentColor,
      color: '#fff',
      border: 'none',
      fontSize: '16px',
      cursor: 'pointer',
      display: 'flex',
      alignItems: 'center',
      justifyContent: 'center',
      flexShrink: 0,
      transition: 'opacity 200ms ease',
      boxShadow: `0 0 16px ${accentColor}66`
    }} onMouseEnter={e => e.currentTarget.style.opacity = '0.85'} onMouseLeave={e => e.currentTarget.style.opacity = '1'}>
        {isPlaying ? '⏸' : '▶'}
      </button>

      {/* Waveform */}
      <div style={{
      flex: 1,
      minWidth: 0,
      position: 'relative',
      cursor: 'pointer'
    }} aria-busy={!isReady}>
        <div ref={containerRef} style={{
        minHeight: 56
      }} />
        {!isReady && audioFile && <span className="waveform-loading">BUILDING PREVIEW WAVEFORM</span>}
      </div>

      {/* volume meter */}
      <div style={{
      flexShrink: 0,
      display: 'flex',
      alignItems: 'center'
    }}>
        <LedVolumeControl volume={volume} onChange={handleVolumeChange} />
      </div>
    </div>;
}
export default memo(WaveformPlayer);
