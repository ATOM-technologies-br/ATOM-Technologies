import * as THREE from "https://cdn.jsdelivr.net/npm/three@0.170.0/build/three.module.js";

(() => {
  const host = document.getElementById("hero-object");
  const canvas = document.getElementById("atom-orbit-canvas");
  const fallback = host?.querySelector(".orbit-fallback");
  if (!host || !canvas) return;

  const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const smallScreen = window.matchMedia("(max-width: 720px)").matches;
  let renderer;
  try {
    renderer = new THREE.WebGLRenderer({ canvas, alpha: true, antialias: !smallScreen, powerPreference: "low-power" });
  } catch {
    canvas.hidden = true;
    if (fallback) fallback.style.display = "grid";
    return;
  }

  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(34, 1, 0.1, 100);
  camera.position.set(0, 0, 8.4);
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, smallScreen ? 1.25 : 1.8));
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.18;

  const root = new THREE.Group();
  scene.add(root);

  const core = new THREE.Mesh(
    new THREE.IcosahedronGeometry(1.02, 5),
    new THREE.MeshPhysicalMaterial({ color: 0x7c879d, metalness: 0.88, roughness: 0.2, clearcoat: 0.9, clearcoatRoughness: 0.14 })
  );
  root.add(core);

  const inner = new THREE.Mesh(
    new THREE.IcosahedronGeometry(0.72, 4),
    new THREE.MeshStandardMaterial({ color: 0x111a2b, metalness: 0.72, roughness: 0.26, emissive: 0x071a52, emissiveIntensity: 0.38, wireframe: true })
  );
  root.add(inner);

  const ringMaterial = new THREE.MeshStandardMaterial({ color: 0xdce3f1, metalness: 0.94, roughness: 0.22 });
  const blueMaterial = new THREE.MeshStandardMaterial({ color: 0x1746db, metalness: 0.72, roughness: 0.2, emissive: 0x071b62, emissiveIntensity: 0.24 });
  const goldMaterial = new THREE.MeshStandardMaterial({ color: 0xffd33d, metalness: 0.72, roughness: 0.22, emissive: 0x3a2500, emissiveIntensity: 0.12 });

  const ringA = new THREE.Mesh(new THREE.TorusGeometry(1.62, 0.026, 12, 180), ringMaterial);
  ringA.rotation.set(0.85, 0.25, -0.42);
  root.add(ringA);
  const ringB = new THREE.Mesh(new THREE.TorusGeometry(1.9, 0.018, 10, 180), blueMaterial);
  ringB.rotation.set(-0.62, 0.85, 0.5);
  root.add(ringB);
  const ringC = new THREE.Mesh(new THREE.TorusGeometry(1.35, 0.014, 10, 160), goldMaterial);
  ringC.rotation.set(1.15, -0.5, 0.95);
  root.add(ringC);

  const nodes = new THREE.Group();
  const nodeGeometry = new THREE.SphereGeometry(0.075, 24, 24);
  [[1.62,0.1,0.1,0xffd33d],[0,1.9,0,0x1746db],[-1.2,-0.4,0.6,0xe6e9f1]].forEach(([x,y,z,color]) => {
    const node = new THREE.Mesh(nodeGeometry, new THREE.MeshStandardMaterial({ color, metalness: 0.7, roughness: 0.18, emissive: color, emissiveIntensity: 0.16 }));
    node.position.set(x,y,z);
    nodes.add(node);
  });
  root.add(nodes);

  scene.add(new THREE.AmbientLight(0x9aa9cc, 1.05));
  const key = new THREE.DirectionalLight(0xffffff, 3.2);
  key.position.set(3, 4, 5); scene.add(key);
  const blueLight = new THREE.PointLight(0x1746ff, 34, 12);
  blueLight.position.set(-3, -1, 2); scene.add(blueLight);
  const warmLight = new THREE.PointLight(0xffd33d, 13, 9);
  warmLight.position.set(2, -2, -1); scene.add(warmLight);

  let targetX = 0, targetY = 0, scrollTarget = 0, visible = true, frame = 0;
  const resize = () => {
    const rect = host.getBoundingClientRect();
    const width = Math.max(1, rect.width);
    const height = Math.max(1, rect.height);
    renderer.setSize(width, height, false);
    camera.aspect = width / height;
    camera.updateProjectionMatrix();
  };
  resize();
  const observer = new ResizeObserver(resize);
  observer.observe(host);

  const onPointer = event => {
    const rect = host.getBoundingClientRect();
    targetY = ((event.clientX - rect.left) / rect.width - 0.5) * 0.28;
    targetX = ((event.clientY - rect.top) / rect.height - 0.5) * 0.28;
  };
  const onLeave = () => { targetX = 0; targetY = 0; };
  if (!reduced && !smallScreen) {
    host.addEventListener("pointermove", onPointer, { passive: true });
    host.addEventListener("pointerleave", onLeave, { passive: true });
  }

  const visibility = new IntersectionObserver(entries => {
    visible = entries[0]?.isIntersecting ?? true;
    if (visible && !reduced) render();
  }, { threshold: 0.04 });
  visibility.observe(host);

  const onScroll = () => {
    const rect = host.getBoundingClientRect();
    const progress = Math.min(1, Math.max(0, (window.innerHeight - rect.top) / (window.innerHeight + rect.height)));
    scrollTarget = progress * 0.48;
  };
  window.addEventListener("scroll", onScroll, { passive: true });
  onScroll();

  let raf = 0;
  const render = () => {
    if (!visible || document.hidden) { raf = 0; return; }
    root.rotation.x += (targetX - root.rotation.x) * 0.055;
    root.rotation.y += (targetY - root.rotation.y) * 0.055;
    camera.position.z += ((8.4 - scrollTarget) - camera.position.z) * 0.035;
    renderer.render(scene, camera);
    raf = requestAnimationFrame(render);
  };
  const start = () => { if (!raf && visible && !document.hidden) render(); };
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) { if (raf) cancelAnimationFrame(raf); raf = 0; }
    else start();
  });
  if (reduced) {
    root.rotation.set(0.08, -0.2, 0);
    renderer.render(scene, camera);
  } else start();

  if (fallback) fallback.style.display = "none";
})();