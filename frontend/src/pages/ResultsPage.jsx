import React, { useEffect, useState } from 'react';
import StemCard from '../components/StemCard';
import LiquidBackground from '../components/DeferredLiquidBackground';
import { downloadAllStems } from '../services/api';
function DymnPredictionsPanel({
  predictions,
  modelVersion,
  scoreSemantics
}) {
  const [showAll, setShowAll] = useState(false);
  const shownPredictions = showAll ? predictions : predictions.slice(0, 10);
  return <section aria-labelledby="dymn-predictions-title" style={{
    marginBottom: '24px',
    padding: '22px',
    background: 'linear-gradient(135deg, rgba(22,11,38,0.72), rgba(8,4,16,0.82))',
    border: '1px solid rgba(184,41,255,0.28)',
    borderRadius: '14px'
  }}>
      <div style={{
      display: 'flex',
      alignItems: 'flex-start',
      justifyContent: 'space-between',
      gap: '16px',
      flexWrap: 'wrap',
      marginBottom: '18px'
    }}>
        <div>
          <p style={{
          fontFamily: 'var(--font-mono)',
          fontSize: '10px',
          color: 'rgba(255,255,255,0.4)',
          letterSpacing: '0.16em',
          marginBottom: '7px'
        }}>EXPERIMENTAL MULTI-LABEL MODEL</p>
          <h2 id="dymn-predictions-title" style={{
          fontFamily: 'var(--font-display)',
          color: '#fff',
          fontSize: '20px',
          margin: 0
        }}>Ranked sound predictions</h2>
        </div>
        <span style={{
        fontFamily: 'var(--font-mono)',
        fontSize: '10px',
        color: '#d7a2ff',
        border: '1px solid rgba(184,41,255,0.35)',
        borderRadius: '20px',
        padding: '5px 10px'
      }}>{modelVersion}</span>
      </div>

      <ol style={{
      listStyle: 'none',
      padding: 0,
      margin: 0,
      display: 'grid',
      gap: '10px'
    }}>
        {shownPredictions.map(prediction => <li key={prediction.class_id} style={{
        display: 'grid',
        gridTemplateColumns: '28px minmax(0, 1fr) auto',
        alignItems: 'center',
        gap: '10px'
      }}>
            <span aria-label={`Rank ${prediction.rank}`} style={{
          fontFamily: 'var(--font-mono)',
          fontSize: '11px',
          color: 'rgba(255,255,255,0.36)'
        }}>{String(prediction.rank).padStart(2, '0')}</span>
            <div style={{
          minWidth: 0
        }}>
              <div style={{
            display: 'flex',
            justifyContent: 'space-between',
            gap: '12px',
            marginBottom: '5px'
          }}>
                <span style={{
              color: '#fff',
              fontFamily: 'var(--font-body)',
              fontSize: '13px',
              overflowWrap: 'anywhere'
            }}>{prediction.label}</span>
                <span style={{
              fontFamily: 'var(--font-mono)',
              color: '#d7a2ff',
              fontSize: '11px',
              whiteSpace: 'nowrap'
            }}>{prediction.score.toFixed(3)}</span>
              </div>
              <div aria-hidden="true" style={{
            height: '3px',
            background: 'rgba(255,255,255,0.08)',
            borderRadius: '3px'
          }}>
                <div style={{
              width: `${Math.max(0, Math.min(1, prediction.score)) * 100}%`,
              height: '100%',
              background: '#b829ff',
              borderRadius: '3px'
            }} />
              </div>
            </div>
            <span style={{
          fontFamily: 'var(--font-mono)',
          fontSize: '9px',
          color: 'rgba(255,255,255,0.3)'
        }}>SCORE</span>
          </li>)}
      </ol>

      {predictions.length > 10 && <button type="button" aria-expanded={showAll} onClick={() => setShowAll(value => !value)} style={{
      marginTop: '16px',
      background: 'transparent',
      color: '#d7a2ff',
      border: '1px solid rgba(184,41,255,0.28)',
      borderRadius: '8px',
      padding: '9px 12px',
      cursor: 'pointer',
      fontFamily: 'var(--font-mono)',
      fontSize: '10px',
      letterSpacing: '0.08em'
    }}>
          {showAll ? 'SHOW TOP 10' : `SHOW ALL ${predictions.length} CLASSES`}
        </button>}
      <p style={{
      margin: '15px 0 0',
      fontFamily: 'var(--font-mono)',
      fontSize: '10px',
      lineHeight: 1.6,
      color: 'rgba(255,255,255,0.4)'
    }}>
        {scoreSemantics} Predictions classify the full clip and do not include event timestamps.
      </p>
    </section>;
}
export default function ResultsPage({
  result,
  onReset,
  fileName
}) {
  const [downloadingAll, setDownloadingAll] = useState(false);
  const [downloadAllError, setDownloadAllError] = useState(null);
  const handleDownloadAll = async () => {
    setDownloadingAll(true);
    setDownloadAllError(null);
    try {
      await downloadAllStems(result?.job_id);
    } catch (error) {
      setDownloadAllError(error.message || 'Could not download the ZIP archive. Please try again.');
    } finally {
      setDownloadingAll(false);
    }
  };
  useEffect(() => {
    window.scrollTo(0, 0);
  }, []);
  const pageWrapperStyle = {
    minHeight: '100vh',
    width: '100%',
    position: 'relative',
    backgroundColor: '#000'
  };
  const backgroundBreakoutStyle = {
    position: 'fixed',
    top: 0,
    left: 0,
    width: '100vw',
    height: '150vh',
    zIndex: 0,
    pointerEvents: 'none'
  };
  if (!result || !result.stems && !result.predictions) {
    return <div style={pageWrapperStyle}>
        <div style={backgroundBreakoutStyle}><LiquidBackground /></div>
        <div style={{
        position: 'relative',
        zIndex: 1,
        display: 'flex',
        justifyContent: 'center',
        paddingTop: '100px',
        fontFamily: 'var(--font-mono)',
        color: 'rgba(255,255,255,0.3)',
        fontSize: '12px'
      }}>
          FINALIZING ASSETS...
        </div>
      </div>;
  }
  const {
    job_id,
    domain_detected,
    stems = [],
    processing_time_seconds
  } = result;
  const isDymn10 = result.model_backend === 'dymn10';
  const displayStems = isDymn10 ? [{
    id: `${job_id}_full`,
    name: 'Full Recording',
    label: result.predictions?.[0]?.label || 'No ranked match',
    confidence: null,
    recognised: true,
    top3: [],
    audio_url: result.audio_url,
    peaks_url: result.peaks_url,
    spectrogram_url: result.spectrogram_url,
    duration_seconds: result.duration_seconds
  }] : stems;
  if (displayStems.length === 0 || isDymn10 && !result.predictions?.length) {
    return <div style={pageWrapperStyle}>
        <div style={backgroundBreakoutStyle}><LiquidBackground /></div>
        <div style={{
        position: 'relative',
        zIndex: 1,
        maxWidth: 640,
        margin: '0 auto',
        padding: '120px 24px',
        textAlign: 'center',
        animation: 'fadeUp 0.4s ease'
      }}>
          <div style={{
          fontSize: '48px',
          marginBottom: '24px',
          opacity: 0.4
        }}> ◎ </div>
          <h2 style={{
          fontFamily: 'var(--font-display)',
          fontSize: '24px',
          fontWeight: 800,
          color: '#fff',
          marginBottom: '12px'
        }}>
            No Separable Sources Detected
          </h2>
          <p style={{
          color: 'rgba(255,255,255,0.5)',
          marginBottom: '32px',
          fontSize: '14px',
          fontFamily: 'var(--font-mono)'
        }}>
            Try a different file or domain.
          </p>
          <button onClick={onReset} style={{
          padding: '14px 32px',
          background: '#b829ff',
          border: 'none',
          borderRadius: '10px',
          color: '#fff',
          fontFamily: 'var(--font-display)',
          fontWeight: 800,
          fontSize: '15px',
          cursor: 'pointer'
        }}>
            Try Another File
          </button>
        </div>
      </div>;
  }
  return <div className={domain_detected === 'nature' ? 'nature-results' : undefined} style={pageWrapperStyle}>
      <div style={backgroundBreakoutStyle}><LiquidBackground /></div>

      <div style={{
      position: 'relative',
      zIndex: 1,
      maxWidth: 860,
      margin: '0 auto',
      padding: '72px 24px 100px',
      animation: 'fadeUp 0.4s ease'
    }}>

        {/* ── PAGE HEADER ── */}
        <div style={{
        display: 'flex',
        alignItems: 'flex-start',
        justifyContent: 'space-between',
        gap: '24px',
        marginBottom: '40px',
        flexWrap: 'wrap'
      }}>
          <div>
            <div style={{
            display: 'flex',
            alignItems: 'center',
            gap: '12px',
            marginBottom: '14px'
          }}>
              <div style={{
              width: 32,
              height: 32,
              background: '#b829ff',
              borderRadius: '7px',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              fontFamily: 'var(--font-mono)',
              fontWeight: 800,
              fontSize: '12px',
              color: '#fff'
            }}>
                ST
              </div>
              <span style={{
              fontFamily: 'var(--font-mono)',
              fontSize: '11px',
              color: 'rgba(255,255,255,0.4)',
              letterSpacing: '0.22em'
            }}>
                {domain_detected === 'nature' ? 'CLASSIFICATION COMPLETE' : 'SEPARATION COMPLETE'}
              </span>
            </div>

            <h1 style={{
            fontFamily: 'var(--font-display)',
            fontSize: 'clamp(28px, 5vw, 48px)',
            fontWeight: 900,
            color: '#fff',
            letterSpacing: '-0.03em',
            marginBottom: '14px',
            lineHeight: 1
          }}>
              {domain_detected === 'nature' ? <>Environmental Sound<br />Classification</> : `${stems.length} Stem${stems.length !== 1 ? 's' : ''} Separated`}
            </h1>

            <div style={{
            display: 'flex',
            gap: '14px',
            flexWrap: 'wrap',
            alignItems: 'center'
          }}>
              {domain_detected && <div style={{
              fontFamily: 'var(--font-mono)',
              fontSize: '11px',
              fontWeight: 700,
              color: '#b829ff',
              background: 'rgba(184,41,255,0.12)',
              border: '1px solid rgba(184,41,255,0.3)',
              padding: '3px 10px',
              borderRadius: '20px',
              letterSpacing: '0.08em'
            }}>
                  ● {domain_detected.toUpperCase()}
                </div>}
              {isDymn10 && <div style={{
              fontFamily: 'var(--font-mono)',
              fontSize: '10px',
              fontWeight: 700,
              color: '#d7a2ff',
              border: '1px solid rgba(184,41,255,0.3)',
              padding: '3px 10px',
              borderRadius: '20px'
            }}>
                  EXPERIMENTAL · {result.model_version}
                </div>}
              {processing_time_seconds != null && <div style={{
              fontFamily: 'var(--font-mono)',
              fontSize: '11px',
              color: 'rgba(255,255,255,0.35)',
              letterSpacing: '0.05em'
            }}>
                  PROCESSED IN{' '}
                  <span style={{
                color: 'rgba(255,255,255,0.7)'
              }}>{processing_time_seconds.toFixed(1)}s</span>
                </div>}
            </div>
          </div>

          <button onClick={onReset} style={{
          padding: '12px 22px',
          background: 'rgba(255,255,255,0.05)',
          border: '1px solid rgba(255,255,255,0.1)',
          borderRadius: '10px',
          color: 'rgba(255,255,255,0.7)',
          fontFamily: 'var(--font-mono)',
          fontSize: '12px',
          letterSpacing: '0.08em',
          cursor: 'pointer',
          whiteSpace: 'nowrap',
          flexShrink: 0,
          transition: 'all 200ms ease'
        }} onMouseEnter={e => {
          e.currentTarget.style.borderColor = 'rgba(255,255,255,0.25)';
          e.currentTarget.style.color = '#fff';
        }} onMouseLeave={e => {
          e.currentTarget.style.borderColor = 'rgba(255,255,255,0.1)';
          e.currentTarget.style.color = 'rgba(255,255,255,0.7)';
        }}>
            ← NEW FILE
          </button>
        </div>

        {/* Divider */}
        <div style={{
        height: '1px',
        background: 'linear-gradient(to right, rgba(184,41,255,0.5), transparent)',
        marginBottom: '32px',
        opacity: 0.5
      }} />

        {/* ── FILE INFO STRIP ── */}
        {fileName && <div style={{
        display: 'flex',
        alignItems: 'center',
        gap: '14px',
        padding: '12px 18px',
        background: 'rgba(255,255,255,0.03)',
        border: '1px solid rgba(255,255,255,0.08)',
        borderRadius: '10px',
        marginBottom: '28px',
        backdropFilter: 'blur(10px)',
        animation: 'fadeUp 0.4s ease 0.1s both'
      }}>
            {/* File icon */}
            <div style={{
          width: 36,
          height: 36,
          flexShrink: 0,
          background: 'rgba(184,41,255,0.12)',
          border: '1px solid rgba(184,41,255,0.25)',
          borderRadius: '8px',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          fontFamily: 'var(--font-mono)',
          fontSize: '14px'
        }}>
              ♪
            </div>

            {/* Filename + meta */}
            <div style={{
          flex: 1,
          minWidth: 0
        }}>
              <div style={{
            fontFamily: 'var(--font-mono)',
            fontSize: '13px',
            fontWeight: 600,
            color: '#fff',
            whiteSpace: 'nowrap',
            overflow: 'hidden',
            textOverflow: 'ellipsis'
          }}>
                {fileName}
              </div>
              <div style={{
            fontFamily: 'var(--font-mono)',
            fontSize: '10px',
            color: 'rgba(255,255,255,0.35)',
            marginTop: '3px',
            letterSpacing: '0.06em'
          }}>
                {domain_detected === 'nature' ? 'CLASSIFICATION RESULT' : `${stems.length} SEPARATED STEMS`} · {domain_detected?.toUpperCase()} MODE
                {processing_time_seconds != null && ` · ${processing_time_seconds.toFixed(1)}s`}
              </div>
            </div>

            {/* Status pill */}
            <div style={{
          flexShrink: 0,
          padding: '4px 12px',
          background: 'rgba(74,222,128,0.1)',
          border: '1px solid rgba(74,222,128,0.25)',
          borderRadius: '20px',
          fontFamily: 'var(--font-mono)',
          fontSize: '10px',
          fontWeight: 700,
          color: '#4ade80',
          letterSpacing: '0.1em'
        }}>
              ● COMPLETE
            </div>
          </div>}

        {domain_detected === 'music' && job_id && <div style={{
        marginBottom: '24px'
      }}>
            <button onClick={handleDownloadAll} disabled={downloadingAll} style={{
          width: '100%',
          padding: '13px 18px',
          background: downloadingAll ? 'rgba(184,41,255,0.08)' : 'rgba(184,41,255,0.14)',
          border: '1px solid rgba(184,41,255,0.4)',
          borderRadius: '10px',
          color: '#e8b8ff',
          fontFamily: 'var(--font-mono)',
          fontSize: '12px',
          fontWeight: 700,
          letterSpacing: '0.1em',
          cursor: downloadingAll ? 'wait' : 'pointer'
        }}>
              {downloadingAll ? 'PREPARING STEM ARCHIVE…' : '⬇ DOWNLOAD ALL STEMS (.ZIP)'}
            </button>
            {downloadAllError && <p role="alert" style={{
          marginTop: '8px',
          color: '#ff7777',
          fontSize: '12px',
          fontFamily: 'var(--font-mono)'
        }}>
                {downloadAllError}
              </p>}
          </div>}

        {isDymn10 && <DymnPredictionsPanel predictions={result.predictions || []} modelVersion={result.model_version} scoreSemantics={result.score_semantics} />}

        <div style={{
        display: 'flex',
        flexDirection: 'column',
        gap: '20px'
      }}>
          {displayStems.map((stem, i) => <StemCard key={stem.id} stem={stem} index={i} animDelay={i * 80} presentation={isDymn10 ? 'nature-dymn10' : 'stem'} />)}
        </div>
      </div>
    </div>;
}
