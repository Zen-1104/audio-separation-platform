import React, { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import FileUpload from '../components/FileUpload';
import HealthBanner from '../components/HealthBanner';
import LiquidBackground from '../components/DeferredLiquidBackground';
import WaveformPlayer from '../components/WaveformPlayer';
import { getNatureClassifyButtonLabel } from '../utils/naturePresentation';
const DOMAIN_CONFIG = {
  music: {
    title: 'Music',
    heading: 'Music Source',
    headingAccent: 'Separation',
    description: 'Separate a music track into vocals, drums, bass, and other instruments. Each stem also receives an exploratory genre prediction.',
    icon: '♪',
    hint: 'Best with: full songs, instrumentals, mixed tracks'
  },
  nature: {
    title: 'Nature',
    heading: 'Environmental Sound',
    headingAccent: 'Classification',
    description: 'Classify the full environmental recording into one of the 50 ESC-50 sound categories. Nature mode does not isolate individual sound sources.',
    icon: '◈',
    hint: 'Best with: short outdoor recordings, soundscapes, ambient audio',
    dymnDescription: 'Experimental multi-label classification that ranks environmental sounds across the full recording. Scores are uncalibrated model activations, not probabilities.'
  }
};
export default function UploadPage({
  onSubmit,
  healthState,
  domain,
  error,
  onClearError
}) {
  const navigate = useNavigate();
  const [file, setFile] = useState(null);
  const [fileError, setFileError] = useState(null);
  const [selectedClassifier, setSelectedClassifier] = useState('esc50');
  const config = DOMAIN_CONFIG[domain] || DOMAIN_CONFIG.music;
  const showDymn10Option = domain === 'nature' && import.meta.env.VITE_NATURE_DYMN10_EXPERIMENTAL === '1' && healthState.dymn10Available;
  const useDymn10 = domain === 'nature' && selectedClassifier === 'dymn10' && showDymn10Option;
  const classifierReady = useDymn10 ? healthState.dymn10Available : healthState.modelsLoaded;
  const canSubmit = file && !fileError && healthState.healthy && classifierReady;
  useEffect(() => {
    window.scrollTo(0, 0);
  }, []);
  useEffect(() => {
    setSelectedClassifier('esc50');
  }, [domain]);
  const handleFile = (f, err) => {
    setFile(f);
    setFileError(err);
  };
  const handleSubmit = () => {
    if (!canSubmit) return;
    onSubmit(file, domain, useDymn10 ? 'dymn10' : 'esc50');
  };
  const formatSize = bytes => {
    if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
    return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
  };
  return <div className={domain === 'nature' ? 'nature-upload' : undefined} style={{
    minHeight: '150vh',
    width: '100%',
    position: 'relative'
  }}>

      <LiquidBackground />

      <div className="page-enter" style={{
      position: 'relative',
      zIndex: 1,
      maxWidth: 640,
      margin: '0 auto',
      padding: '80px 24px 80px'
    }}>
        <button onClick={() => navigate('/')} style={{
        display: 'flex',
        alignItems: 'center',
        gap: '8px',
        background: 'none',
        border: 'none',
        color: 'rgba(255, 255, 255, 0.5)',
        fontFamily: 'var(--font-mono)',
        fontSize: '12px',
        fontWeight: 600,
        letterSpacing: '0.1em',
        cursor: 'pointer',
        padding: '0',
        marginBottom: '40px',
        transition: 'color 200ms ease'
      }} onMouseEnter={e => e.currentTarget.style.color = '#fff'} onMouseLeave={e => e.currentTarget.style.color = 'rgba(255, 255, 255, 0.5)'}>
          ← BACK TO DOMAINS
        </button>

        <div style={{
        marginBottom: '40px'
      }}>
          <div style={{
          display: 'inline-flex',
          alignItems: 'center',
          gap: '12px',
          marginBottom: '20px'
        }}>
            <div style={{
            width: 40,
            height: 40,
            background: '#b829ff',
            borderRadius: '8px',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            fontFamily: 'var(--font-mono)',
            fontWeight: 800,
            fontSize: '18px',
            color: '#fff'
          }}>
              {config.icon}
            </div>
            <span style={{
            fontFamily: 'var(--font-mono)',
            fontSize: '13px',
            fontWeight: 700,
            letterSpacing: '0.2em',
            color: 'rgba(255, 255, 255, 0.6)',
            textTransform: 'uppercase'
          }}>
              {config.title} Mode
            </span>
          </div>

          <h1 style={{
          fontFamily: 'var(--font-display)',
          fontSize: 'clamp(36px, 6vw, 56px)',
          fontWeight: 900,
          lineHeight: 1.05,
          letterSpacing: '-0.03em',
          color: '#ffffff',
          marginBottom: '16px'
        }}>
            {config.heading} <br />
            <span style={{
            color: '#b829ff'
          }}> {config.headingAccent} </span>
          </h1>

          <p style={{
          fontFamily: 'var(--font-body)',
          color: 'rgba(255, 255, 255, 0.65)',
          fontSize: '16px',
          maxWidth: '480px',
          lineHeight: 1.7,
          marginBottom: '12px'
        }}>
            {useDymn10 ? config.dymnDescription : config.description}
          </p>

          <p style={{
          fontFamily: 'var(--font-mono)',
          fontSize: '12px',
          color: 'rgba(255, 255, 255, 0.4)',
          letterSpacing: '0.05em'
        }}>
            {config.hint}
          </p>
        </div>

        {showDymn10Option && <fieldset className="nature-classifier-selection" style={{
        margin: '0 0 24px',
        padding: '14px 16px',
        border: '1px solid rgba(184,41,255,0.28)',
        borderRadius: '10px',
        background: 'rgba(184,41,255,0.04)'
      }}>
            <legend style={{
          padding: '0 8px',
          fontFamily: 'var(--font-mono)',
          fontSize: '10px',
          letterSpacing: '0.12em',
          color: 'rgba(255,255,255,0.48)'
        }}>NATURE CLASSIFIER</legend>
            <label style={{
          display: 'flex',
          gap: '10px',
          color: '#fff',
          fontFamily: 'var(--font-body)',
          fontSize: '13px',
          marginBottom: '12px',
          cursor: 'pointer'
        }}>
              <input type="radio" name="nature-classifier" value="esc50" checked={selectedClassifier === 'esc50'} onChange={() => setSelectedClassifier('esc50')} />
              <span><strong>ESC-50</strong><span style={{
              display: 'block',
              color: 'rgba(255,255,255,0.48)',
              fontFamily: 'var(--font-body)',
              fontSize: '11px',
              marginTop: '3px'
            }}>Standard 50-class single-label classifier</span></span>
            </label>
            <label style={{
          display: 'flex',
          gap: '10px',
          color: '#fff',
          fontFamily: 'var(--font-body)',
          fontSize: '13px',
          cursor: 'pointer'
        }}>
              <input type="radio" name="nature-classifier" value="dymn10" checked={selectedClassifier === 'dymn10'} onChange={() => setSelectedClassifier('dymn10')} />
              <span><strong>DyMN10</strong><span style={{
              display: 'block',
              color: 'rgba(255,255,255,0.48)',
              fontFamily: 'var(--font-body)',
              fontSize: '11px',
              marginTop: '3px'
            }}>Experimental 200-class multi-label model</span></span>
            </label>
          </fieldset>}

        <HealthBanner {...healthState} experimentalModelReady={useDymn10 && healthState.dymn10Available} />

        <div style={{
        marginBottom: '24px'
      }}>

          <FileUpload file={file} onFile={handleFile} error={fileError} />

        </div>

        <div style={{
        display: file ? 'block' : 'none'
      }}>
          <div style={{
          marginBottom: '24px',
          background: 'rgba(255, 255, 255, 0.03)',
          border: '1px solid rgba(255, 255, 255, 0.1)',
          backdropFilter: 'blur(10px)',
          borderRadius: '12px',
          padding: '20px',
          animation: 'fadeUp 0.3s ease'
        }}>
            <div style={{
            display: 'flex',
            alignItems: 'center',
            gap: '12px',
            marginBottom: '24px'
          }}>
              <div style={{
              flex: 1,
              overflow: 'hidden'
            }}>
                <div style={{
                fontFamily: domain === 'nature' ? 'var(--font-body)' : 'var(--font-mono)',
                fontSize: '14px',
                color: '#ffffff',
                fontWeight: 600,
                whiteSpace: 'nowrap',
                overflow: 'hidden',
                textOverflow: 'ellipsis'
              }}>
                  {file?.name || ''}
                </div>
                <div style={{
                fontFamily: 'var(--font-mono)',
                fontSize: '12px',
                color: 'rgba(255, 255, 255, 0.5)',
                marginTop: '4px'
              }}>
                  {file ? `${formatSize(file.size)} · ${file.type || 'audio'}` : ''}
                </div>
              </div>

              <button aria-label="Clear selected file" onClick={() => {
              setFile(null);
              setFileError(null);
            }} style={{
              background: 'none',
              border: 'none',
              color: 'rgba(255, 255, 255, 0.5)',
              fontSize: '28px',
              cursor: 'pointer',
              padding: '0',
              lineHeight: 1,
              flexShrink: 0,
              transition: 'color 200ms ease'
            }} onMouseEnter={e => e.currentTarget.style.color = '#ffffff'} onMouseLeave={e => e.currentTarget.style.color = 'rgba(255, 255, 255, 0.5)'}>
                ×
              </button>
            </div>

            <WaveformPlayer audioFile={file} />
          </div>
        </div>

        <button onClick={handleSubmit} disabled={!canSubmit} style={{
        width: '100%',
        padding: '18px',
        background: canSubmit ? '#b829ff' : 'rgba(255, 255, 255, 0.05)',
        border: `1px solid ${canSubmit ? '#b829ff' : 'rgba(255, 255, 255, 0.1)'}`,
        borderRadius: '12px',
        color: canSubmit ? '#fff' : 'rgba(255, 255, 255, 0.3)',
        fontFamily: 'var(--font-display)',
        fontSize: domain === 'nature' ? 'clamp(12px, 3.2vw, 16px)' : '16px',
        fontWeight: 800,
        letterSpacing: '0.02em',
        whiteSpace: domain === 'nature' ? 'nowrap' : 'normal',
        transition: 'all 200ms ease',
        cursor: canSubmit ? 'pointer' : 'not-allowed'
      }} onMouseEnter={e => canSubmit && (e.currentTarget.style.background = '#d05cff')} onMouseLeave={e => canSubmit && (e.currentTarget.style.background = '#b829ff')}>
          {!healthState.healthy ? '— Service Unavailable —' : !classifierReady ? '— Models Loading —' : !file ? `Select a ${config.title} File to Continue` : domain === 'nature' ? getNatureClassifyButtonLabel(useDymn10 ? 'dymn10' : 'esc50') : `Separate ${config.title} · ${file.name}`}
        </button>
      </div>
    </div>;
}
