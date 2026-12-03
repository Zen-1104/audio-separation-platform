import { useRef, useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import LiquidBackground from '../components/DeferredLiquidBackground';
export default function HomePage() {
  const navigate = useNavigate();
  const gridRef = useRef(null);
  const [isGridVisible, setIsGridVisible] = useState(false);
  useEffect(() => {
    const grid = gridRef.current;
    if (!grid) return undefined;
    const observer = new IntersectionObserver(([entry]) => {
      setIsGridVisible(entry.isIntersecting);
    }, {
      threshold: 0.15
    });
    observer.observe(grid);
    return () => {
      observer.disconnect();
    };
  }, []);
  return <div style={{
    minHeight: '100vh',
    width: '100%',
    position: 'relative',
    backgroundColor: '#000'
  }}>

      <LiquidBackground />

      <div style={{
      position: 'absolute',
      top: 0,
      left: 0,
      width: '100%',
      height: '100%',
      backgroundImage: "url(\"data:image/svg+xml,%3Csvg viewBox='0 0 200 200' xmlns='http://www.w3.org/2000/svg'%3E%3Cfilter id='noiseFilter'%3E%3CfeTurbulence type='fractalNoise' baseFrequency='0.85' numOctaves='3' stitchTiles='stitch'/%3E%3C/filter%3E%3Crect width='100%25' height='100%25' filter='url(%23noiseFilter)'/%3E%3C/svg%3E\")",
      opacity: 0.05,
      mixBlendMode: 'overlay',
      pointerEvents: 'none',
      zIndex: 1
    }} />

      <div style={{
      position: 'relative',
      zIndex: 2,
      display: 'flex',
      flexDirection: 'column',
      alignItems: 'center',
      justifyContent: 'center',
      minHeight: '100vh',
      textAlign: 'center',
      padding: '0 24px'
    }}>

        <div style={{
        fontFamily: 'var(--font-mono), "SF Mono", "Fira Code", monospace',
        fontSize: '14px',
        fontWeight: 800,
        letterSpacing: '0.3em',
        color: 'rgba(255, 255, 255, 0.6)',
        marginBottom: '32px'
      }}>
          STEM PLATFORM
        </div>

        <h1 style={{
        fontFamily: 'var(--font-display), system-ui, sans-serif',
        fontSize: 'clamp(40px, 8vw, 90px)',
        fontWeight: 900,
        lineHeight: 1.05,
        letterSpacing: '-0.03em',
        color: '#ffffff',
        marginBottom: '32px'
      }}>
          Audio Processing <br />
          <span style={{
          color: 'var(--amber)'
        }}> Platform </span>
        </h1>

        <p style={{
        fontFamily: '"Plus Jakarta Sans", sans-serif',
        fontSize: '15px',
        fontWeight: 400,
        maxWidth: '500px',
        lineHeight: 1.8,
        letterSpacing: '0.02em',
        color: 'rgba(255, 255, 255, 0.6)',
        margin: '0 auto 56px auto'
      }}>
          Separate music into vocals, drums, bass, and other instruments, or classify an environmental recording into an ESC-50 sound category. Download the music stems individually or together.
        </p>
        <div style={{
        display: 'flex',
        flexDirection: 'column',
        alignItems: 'center',
        gap: '8px',
        color: 'rgba(255, 255, 255, 0.5)',
        fontFamily: 'var(--font-mono), "SF Mono", monospace',
        fontSize: '13px',
        fontWeight: 700,
        letterSpacing: '0.2em',
        animation: 'bounce 2s infinite'
      }}>
          <span> SCROLL </span>
          <span> ↓ </span>
        </div>
      </div>

      <div style={{
      position: 'relative',
      zIndex: 2,
      minHeight: '100vh',
      display: 'flex',
      flexDirection: 'column',
      alignItems: 'center',
      justifyContent: 'center',
      padding: '80px 24px',
      background: 'linear-gradient(to bottom, transparent, var(--bg-base) 30%)'
    }}>
        <div style={{
        fontFamily: 'var(--font-mono), "SF Mono", "Fira Code", monospace',
        fontSize: '14px',
        fontWeight: 800,
        letterSpacing: '0.3em',
        color: 'var(--text-muted)',
        marginBottom: '48px'
      }}>
          SELECT YOUR DOMAIN
        </div>

        <div className="home-domain-grid" ref={gridRef} style={{
        display: 'grid',
        gridTemplateColumns: 'repeat(auto-fit, minmax(340px, 1fr))',
        gap: '80px',
        maxWidth: '1040px',
        width: '100%'
      }}>
          <DomainCard title="Music" description="Separate vocals, drums, bass, and other instruments. Get an exploratory genre prediction for each stem." delay="0.1s" image="/music-bg.jpg" imageWidth={2457} imageHeight={1550} isVisible={isGridVisible} onClick={() => navigate('/music')} />
          <DomainCard title="Nature" description="Classify a full environmental recording into one of 50 ESC-50 sound categories. This mode does not separate individual sources." delay="0.1s" image="/nature-bg.jpg" imageWidth={5824} imageHeight={3264} isVisible={isGridVisible} onClick={() => navigate('/nature')} />
        </div>
      </div>
    </div>;
}
function DomainCard({
  title,
  description,
  image,
  imageWidth,
  imageHeight,
  delay,
  onClick,
  isVisible
}) {
  const handleKeyDown = event => {
    if (event.key === 'Enter' || event.key === ' ') {
      event.preventDefault();
      onClick();
    }
  };
  return <div className={`reveal-wrapper ${isVisible ? 'visible' : ''}`} style={{
    transitionDelay: isVisible ? delay : '0s'
  }}>
      <div className="agency-card" role="button" tabIndex={0} onClick={onClick} onKeyDown={handleKeyDown}>
        <div className="agency-card-visual">
          <div className="agency-card-inner">
            <img src={image} alt={title} width={imageWidth} height={imageHeight} loading="lazy" decoding="async" style={{
            width: '100%',
            height: '100%',
            objectFit: 'cover'
          }} />
          </div>
        </div>

        <div style={{
        padding: '0 8px'
      }}>
          <h2 className="agency-card-title" style={{
          fontFamily: 'var(--font-display)',
          fontSize: '32px',
          fontWeight: 800,
          color: 'var(--text-primary)',
          marginBottom: '16px',
          letterSpacing: '-0.02em'
        }}>
            {title}
          </h2>

          <p style={{
          fontFamily: '"Plus Jakarta Sans", sans-serif',
          color: 'rgba(255, 255, 255, 0.55)',
          fontSize: '15px',
          lineHeight: 1.7,
          letterSpacing: '0.01em'
        }}>
            {description}
          </p>
        </div>
      </div>
    </div>;
}
