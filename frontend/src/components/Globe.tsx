import { useEffect, useRef } from 'react';
import {
  AdditiveBlending,
  BackSide,
  BufferAttribute,
  BufferGeometry,
  Color,
  Group,
  Mesh,
  MeshBasicMaterial,
  PerspectiveCamera,
  Points,
  QuadraticBezierCurve3,
  Scene,
  ShaderMaterial,
  SphereGeometry,
  TubeGeometry,
  Vector3,
  WebGLRenderer,
} from 'three';

type Place = [lat: number, lon: number];

const INDIA: Place[] = [[28.6, 77.2], [19.1, 72.9], [12.97, 77.6], [17.4, 78.5], [13.1, 80.3]];
const WORLD: Place[] = [
  [51.5, -0.1], [25.2, 55.3], [1.35, 103.8], [40.7, -74], [-33.9, 151.2], [35.7, 139.7],
  [-1.3, 36.8], [52.5, 13.4], [43.7, -79.4], [-26.2, 28], [24.7, 46.7], [-23.5, -46.6],
  [6.5, 3.4], [37.8, -122.4],
];

function at([lat, lon]: Place, radius = 1): Vector3 {
  const a = (lat * Math.PI) / 180;
  const b = (lon * Math.PI) / 180;
  return new Vector3(Math.cos(a) * Math.sin(b), Math.sin(a), Math.cos(a) * Math.cos(b))
    .multiplyScalar(radius);
}

const LAND_VERTEX = `
  uniform float uSize;
  varying float vFacing;
  void main() {
    vec4 eye = modelViewMatrix * vec4(position, 1.0);
    vFacing = dot(normalize(normalMatrix * position), normalize(-eye.xyz));
    gl_PointSize = uSize * (0.55 + 0.45 * max(vFacing, 0.0)) / -eye.z;
    gl_Position = projectionMatrix * eye;
  }`;
const LAND_FRAGMENT = `
  varying float vFacing;
  void main() {
    float edge = smoothstep(0.5, 0.36, length(gl_PointCoord - 0.5));
    vec3 tint = mix(vec3(0.16, 0.42, 0.68), vec3(0.62, 0.84, 1.0), max(vFacing, 0.0));
    gl_FragColor = vec4(tint, edge * smoothstep(0.0, 0.35, vFacing));
  }`;
const ARC_VERTEX = `
  varying float vAlong;
  void main() { vAlong = uv.x; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`;
const ARC_FRAGMENT = `
  uniform float uTime;
  uniform float uOffset;
  varying float vAlong;
  void main() {
    float head = fract(uTime * 0.16 + uOffset) * 1.5;
    float behind = head - vAlong;
    float trail = behind > 0.0 ? exp(-behind * 7.0) : 0.0;
    gl_FragColor = vec4(vec3(0.95, 0.64, 0.18), 0.16 + 0.84 * trail);
  }`;
const GLOW_VERTEX = `
  varying vec3 vNormal;
  varying vec3 vEye;
  void main() {
    vec4 eye = modelViewMatrix * vec4(position, 1.0);
    vNormal = normalize(normalMatrix * normal);
    vEye = normalize(-eye.xyz);
    gl_Position = projectionMatrix * eye;
  }`;
const GLOW_FRAGMENT = `
  varying vec3 vNormal;
  varying vec3 vEye;
  void main() {
    float rim = pow(max(0.0, -dot(vNormal, vEye)) * 1.55, 3.2);
    gl_FragColor = vec4(0.13, 0.5, 0.86, clamp(rim, 0.0, 1.0) * 0.55);
  }`;

function build(canvas: HTMLCanvasElement, land: Int16Array) {
  // "low-power" picks the integrated graphics on laptops. This is decoration, not a game.
  const renderer = new WebGLRenderer({
    canvas, alpha: true, antialias: true, powerPreference: 'low-power',
  });
  const scene = new Scene();
  const camera = new PerspectiveCamera(32, 1, 0.1, 20);
  camera.position.set(0, 0, 4.4);
  const globe = new Group();
  scene.add(globe);

  const positions = new Float32Array((land.length / 2) * 3);
  for (let i = 0; i < land.length; i += 2) {
    at([(land[i] ?? 0) / 100, (land[i + 1] ?? 0) / 100], 1.002).toArray(positions, (i / 2) * 3);
  }
  const landGeometry = new BufferGeometry();
  landGeometry.setAttribute('position', new BufferAttribute(positions, 3));
  const size = { value: 30 };
  const landMaterial = new ShaderMaterial({
    vertexShader: LAND_VERTEX,
    fragmentShader: LAND_FRAGMENT,
    uniforms: { uSize: size },
    transparent: true,
    depthWrite: false,
  });
  globe.add(new Points(landGeometry, landMaterial));

  // A solid ball hides the far side of the land and arcs.
  const ball = new SphereGeometry(0.99, 48, 48);
  globe.add(new Mesh(ball, new MeshBasicMaterial({ color: new Color(0x05162b) })));
  scene.add(
    new Mesh(
      new SphereGeometry(1.16, 48, 48),
      new ShaderMaterial({
        vertexShader: GLOW_VERTEX,
        fragmentShader: GLOW_FRAGMENT,
        side: BackSide,
        blending: AdditiveBlending,
        transparent: true,
        depthWrite: false,
      }),
    ),
  );

  const clock = { value: 2.2 };
  const pin = new SphereGeometry(0.011, 10, 10);
  const pinMaterial = new MeshBasicMaterial({ color: 0xf2a22f });
  const farPinMaterial = new MeshBasicMaterial({ color: 0x8fd0ff });
  for (const city of INDIA) {
    const mark = new Mesh(pin, pinMaterial);
    mark.position.copy(at(city, 1.004));
    globe.add(mark);
  }
  WORLD.forEach((city, i) => {
    const from = at(INDIA[i % INDIA.length] ?? city, 1.004);
    const to = at(city, 1.004);
    const height = 1 + from.distanceTo(to) * 0.42;
    const middle = from.clone().add(to).normalize().multiplyScalar(height + 0.12);
    globe.add(
      new Mesh(
        new TubeGeometry(new QuadraticBezierCurve3(from, middle, to), 56, 0.0034, 5),
        new ShaderMaterial({
          vertexShader: ARC_VERTEX,
          fragmentShader: ARC_FRAGMENT,
          uniforms: { uTime: clock, uOffset: { value: (i * 0.377) % 1 } },
          transparent: true,
          depthWrite: false,
        }),
      ),
    );
    const mark = new Mesh(pin, farPinMaterial);
    mark.position.copy(to);
    globe.add(mark);
  });

  const resize = () => {
    const { clientWidth: width, clientHeight: height } = canvas;
    if (!width || !height) return;
    const ratio = Math.min(window.devicePixelRatio, 1.75);
    renderer.setPixelRatio(ratio);
    renderer.setSize(width, height, false);
    camera.aspect = width / height;
    camera.updateProjectionMatrix();
    size.value = height * ratio * 0.05;
  };
  const dispose = () => {
    scene.traverse((item) => {
      if (item instanceof Mesh || item instanceof Points) {
        (item.geometry as BufferGeometry).dispose();
        (item.material as ShaderMaterial).dispose();
      }
    });
    renderer.dispose();
  };
  return { renderer, scene, camera, globe, clock, resize, dispose };
}

const START = -1.15; // India, a little left of centre, with its routes opening to the west
const TILT = 0.32;

/** A turning globe with trade routes leaving India. Purely decorative. */
export default function Globe({ className = '' }: { className?: string }) {
  const canvasRef = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const still = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    let stop = () => {};
    let cancelled = false;

    void fetch('/land.bin')
      .then((response) => (response.ok ? response.arrayBuffer() : Promise.reject(new Error())))
      .then((buffer) => {
        if (cancelled) return;
        const view = build(canvas, new Int16Array(buffer));
        let turn = START;
        let tilt = TILT;
        let speed = 0;
        let grabbed: { x: number; y: number } | null = null;
        let frame = 0;
        let last = 0;
        let visible = true;

        const draw = () => {
          view.globe.rotation.set(tilt, turn, 0);
          view.renderer.render(view.scene, view.camera);
        };
        const tick = (now: number) => {
          const step = Math.min(0.05, (now - last) / 1000);
          last = now;
          if (!grabbed) {
            speed += (0.05 - speed) * Math.min(1, step * 1.6); // drift on after a flick
            turn += speed * step;
            tilt += (TILT - tilt) * Math.min(1, step * 0.8);
          }
          view.clock.value += step;
          draw();
          frame = requestAnimationFrame(tick);
        };
        const play = () => {
          cancelAnimationFrame(frame);
          if (still) draw();
          else if (visible && !document.hidden) {
            last = performance.now();
            frame = requestAnimationFrame(tick);
          }
        };

        const down = (e: PointerEvent) => {
          if (e.pointerType === 'touch') return; // leave touch for scrolling the page
          grabbed = { x: e.clientX, y: e.clientY };
          speed = 0;
          canvas.setPointerCapture(e.pointerId);
        };
        const move = (e: PointerEvent) => {
          if (!grabbed) return;
          const dx = (e.clientX - grabbed.x) * 0.005;
          turn += dx;
          tilt = Math.max(-0.9, Math.min(0.9, tilt + (e.clientY - grabbed.y) * 0.004));
          speed = Math.max(-3, Math.min(3, dx * 50));
          grabbed = { x: e.clientX, y: e.clientY };
          if (still) draw();
        };
        const up = () => { grabbed = null; };

        const sizes = new ResizeObserver(() => { view.resize(); draw(); });
        const sight = new IntersectionObserver(([entry]) => {
          visible = entry?.isIntersecting ?? true;
          play();
        });
        view.resize();
        sizes.observe(canvas);
        sight.observe(canvas);
        document.addEventListener('visibilitychange', play);
        canvas.addEventListener('pointerdown', down);
        canvas.addEventListener('pointermove', move);
        canvas.addEventListener('pointerup', up);
        canvas.addEventListener('pointercancel', up);
        canvas.style.opacity = '1';

        stop = () => {
          cancelAnimationFrame(frame);
          sizes.disconnect();
          sight.disconnect();
          document.removeEventListener('visibilitychange', play);
          canvas.removeEventListener('pointerdown', down);
          canvas.removeEventListener('pointermove', move);
          canvas.removeEventListener('pointerup', up);
          canvas.removeEventListener('pointercancel', up);
          view.dispose();
        };
      })
      .catch(() => {
        // No WebGL or no data: the page is complete without it.
      });

    return () => {
      cancelled = true;
      stop();
    };
  }, []);

  return (
    <canvas
      ref={canvasRef}
      aria-hidden
      className={`cursor-grab active:cursor-grabbing opacity-0 transition-opacity duration-1000 ${className}`}
    />
  );
}
