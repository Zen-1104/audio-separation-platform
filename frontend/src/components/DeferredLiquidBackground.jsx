import React, { Suspense, lazy, useEffect, useState } from 'react';
const LiquidBackground = lazy(() => import('./LiquidBackground'));
export default function DeferredLiquidBackground() {
  const [ready, setReady] = useState(false);
  useEffect(() => {
    const frame = window.requestAnimationFrame(() => setReady(true));
    return () => window.cancelAnimationFrame(frame);
  }, []);
  return <div className="liquid-background-slot">
      {ready && <Suspense fallback={null}>
          <LiquidBackground />
        </Suspense>}
    </div>;
}
