import React, { useEffect, useRef, useMemo, memo, useState } from 'react';
import { Canvas, useFrame, useThree } from '@react-three/fiber';
import * as THREE from 'three';
const fragmentShader = `
precision highp float;

uniform float u_time;
uniform vec3 u_color1;
uniform vec3 u_color2;
uniform vec3 u_color3;
varying vec2 vUv;

vec3 permute(vec3 x) { return mod(((x*34.0)+1.0)*x, 289.0); }
float snoise(vec2 v){
  const vec4 C = vec4(0.211324865405187, 0.366025403784439,
           -0.577350269189626, 0.024390243902439);
  vec2 i  = floor(v + dot(v, C.yy) );
  vec2 x0 = v -   i + dot(i, C.xx);
  vec2 i1;
  i1 = (x0.x > x0.y) ? vec2(1.0, 0.0) : vec2(0.0, 1.0);
  vec4 x12 = x0.xyxy + C.xxzz;
  x12.xy -= i1;
  i = mod(i, 289.0);
  vec3 p = permute( permute( i.y + vec3(0.0, i1.y, 1.0 ))
  + i.x + vec3(0.0, i1.x, 1.0 ));
  vec3 m = max(0.5 - vec3(dot(x0,x0), dot(x12.xy,x12.xy),
    dot(x12.zw,x12.zw)), 0.0);
  m = m*m ;
  m = m*m ;
  vec3 x = 2.0 * fract(p * C.www) - 1.0;
  vec3 h = abs(x) - 0.5;
  vec3 ox = floor(x + 0.5);
  vec3 a0 = x - ox;
  m *= 1.79284291400159 - 0.85373472095314 * ( a0*a0 + h*h );
  vec3 g;
  g.x  = a0.x  * x0.x  + h.x  * x0.y;
  g.yz = a0.yz * x12.xz + h.yz * x12.yw;
  return 130.0 * dot(m, g);
}

void main() {
  vec2 uv = vUv;

  float noise = snoise(vec2(uv.x * 2.0 + u_time * 0.35, uv.y * 2.0 - u_time * 0.35));
  float noise2 = snoise(vec2(uv.x * 3.0 - u_time * 0.3, uv.y * 3.0 + u_time * 0.4));

  vec2 warpedUv = uv + vec2(noise * 0.2, noise2 * 0.2);

  vec3 finalColor = mix(u_color1, u_color2, warpedUv.x);
  finalColor = mix(finalColor, u_color3, warpedUv.y);

  gl_FragColor = vec4(finalColor, 1.0);
}
`;
const vertexShader = `
varying vec2 vUv;
void main() {
  vUv = uv;
  gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
}
`;
const FluidPlane = () => {
  const meshRef = useRef();
  const uniforms = useMemo(() => ({
    u_time: {
      value: 0
    },
    u_color1: {
      value: new THREE.Color('#a800d4')
    },
    u_color2: {
      value: new THREE.Color('#4d0066')
    },
    u_color3: {
      value: new THREE.Color('#150020')
    }
  }), []);
  useFrame(state => {
    if (meshRef.current) {
      meshRef.current.material.uniforms.u_time.value = state.clock.elapsedTime;
    }
  });
  return <mesh ref={meshRef}>
      <planeGeometry args={[2, 2]} />
      <shaderMaterial uniforms={uniforms} vertexShader={vertexShader} fragmentShader={fragmentShader} />
    </mesh>;
};
function BackgroundRenderer({
  animate
}) {
  const {
    invalidate,
    gl
  } = useThree();
  useEffect(() => {
    if (!animate) return undefined;
    let timer;
    let intersectsViewport = false;
    const update = () => {
      window.clearInterval(timer);
      if (intersectsViewport && !document.hidden) {
        // Keep the original shader and time scale while rendering at a lower
        // cadence to reduce GPU work on long Home and Results pages.
        timer = window.setInterval(invalidate, 1000 / 30);
      }
    };
    const observer = new IntersectionObserver(([entry]) => {
      intersectsViewport = entry.isIntersecting;
      update();
    });
    observer.observe(gl.domElement);
    document.addEventListener('visibilitychange', update);
    return () => {
      window.clearInterval(timer);
      observer.disconnect();
      document.removeEventListener('visibilitychange', update);
    };
  }, [animate, gl, invalidate]);
  return <FluidPlane />;
}
const LiquidBackground = () => {
  const [reducedMotion, setReducedMotion] = useState(() => window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? false);
  useEffect(() => {
    const query = window.matchMedia('(prefers-reduced-motion: reduce)');
    const update = () => setReducedMotion(query.matches);
    query.addEventListener?.('change', update);
    return () => query.removeEventListener?.('change', update);
  }, []);
  const fallback = <div className="liquid-background-fallback" />;
  return <div style={{
    position: 'absolute',
    top: 0,
    left: 0,
    width: '100%',
    height: '100%',
    zIndex: 0,
    pointerEvents: 'none'
  }}>
      <Canvas camera={{
      position: [0, 0, 1]
    }}
    // The background is non-interactive; scrolling only changes its
    // measured top/left and needlessly reconfigures the R3F root.
    resize={{
      scroll: false
    }} frameloop="demand" gl={{
      antialias: false
    }} fallback={fallback} style={{
      width: '100%',
      height: '100%',
      display: 'block'
    }}>
          <BackgroundRenderer animate={!reducedMotion} />
      </Canvas>
    </div>;
};
export default memo(LiquidBackground);
