import * as THREE from "https://cdn.jsdelivr.net/npm/three@0.170.0/build/three.module.js";

(() => {
  const host = document.getElementById("hero-object");
  const canvas = document.getElementById("atom-orbit-canvas");
  const fallback = host?.querySelector(".orbit-fallback");
  if (!host || !canvas) return;

  const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const small = matchMedia("(max-width: 720px)").matches;
  let renderer;
  try {
    renderer = new THREE.WebGLRenderer({ canvas, alpha: true, antialias: !small, powerPreference: "low-power" });
  } catch {
    canvas.hidden = true;
    if (fallback) fallback.style.display = "grid";
    return;
  }

  renderer.setPixelRatio(Math.min(devicePixelRatio || 1, small ? 1.25 : 1.65));
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.08;

  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(32, 1, .1, 100);
  camera.position.set(0, 0, 8.7);
  const sculpture = new THREE.Group();
  scene.add(sculpture);

  const titanium = new THREE.MeshPhysicalMaterial({ color: 0xb9c0c9, metalness: .94, roughness: .24, clearcoat: .8, clearcoatRoughness: .2 });
  const graphite = new THREE.MeshPhysicalMaterial({ color: 0x252c37, metalness: .88, roughness: .3, clearcoat: .7 });
  const ceramic = new THREE.MeshPhysicalMaterial({ color: 0x727d8d, metalness: .62, roughness: .28 });
  const accent = new THREE.MeshStandardMaterial({ color: 0x526a8d, metalness: .78, roughness: .2, emissive: 0x182b48, emissiveIntensity: .18 });

  const core = new THREE.Mesh(new THREE.IcosahedronGeometry(1.08, 2), graphite);
  core.scale.set(.92, 1.08, .78);
  core.rotation.set(.22, .34, -.12);
  sculpture.add(core);

  const innerFacet = new THREE.Mesh(new THREE.IcosahedronGeometry(.78, 1), titanium);
  innerFacet.scale.set(.76, .98, .7);
  innerFacet.rotation.set(.4, -.28, .16);
  sculpture.add(innerFacet);

  const collar = new THREE.Mesh(new THREE.TorusGeometry(1.23, .105, 18, 144), titanium);
  collar.rotation.set(.95, .16, -.32);
  sculpture.add(collar);

  const rearBand = new THREE.Mesh(new THREE.TorusGeometry(1.48, .035, 12, 160), ceramic);
  rearBand.rotation.set(-.5, .8, .22);
  rearBand.position.set(.12, -.05, -.18);
  sculpture.add(rearBand);

  const precisionBand = new THREE.Mesh(new THREE.TorusGeometry(1.02, .022, 10, 144), accent);
  precisionBand.rotation.set(1.32, -.62, .68);
  precisionBand.position.set(-.06, .02, .24);
  sculpture.add(precisionBand);

  const hub = new THREE.Mesh(new THREE.CylinderGeometry(.19, .19, .12, 48), titanium);
  hub.rotation.x = Math.PI / 2;
  hub.position.set(.03, .03, 1.03);
  sculpture.add(hub);
  const inset = new THREE.Mesh(new THREE.CylinderGeometry(.105, .105, .125, 48), accent);
  inset.rotation.x = Math.PI / 2;
  inset.position.set(.03, .03, 1.105);
  sculpture.add(inset);

  const pin = new THREE.Mesh(new THREE.SphereGeometry(.045, 20, 20), accent);
  pin.position.set(-1.28, .52, .12);
  sculpture.add(pin);

  scene.add(new THREE.HemisphereLight(0xc9d2df, 0x171a20, 1.25));
  const key = new THREE.DirectionalLight(0xffffff, 3.1);
  key.position.set(3.8, 4.5, 5.5);
  scene.add(key);
  const rim = new THREE.DirectionalLight(0x8198bb, 2.2);
  rim.position.set(-4, 1.4, -3);
  scene.add(rim);
  const fill = new THREE.PointLight(0x8296b6, 11, 10);
  fill.position.set(-3, -2, 3);
  scene.add(fill);

  const resize = () => {
    const r = host.getBoundingClientRect();
    renderer.setSize(Math.max(1, r.width), Math.max(1, r.height), false);
    camera.aspect = Math.max(1, r.width) / Math.max(1, r.height);
    camera.updateProjectionMatrix();
  };
  resize();
  new ResizeObserver(resize).observe(host);

  let visible = true, raf = 0, targetX = .08, targetY = -.18, scroll = 0;
  const pointer = e => {
    const r = host.getBoundingClientRect();
    targetY = ((e.clientX - r.left) / r.width - .5) * .32;
    targetX = ((e.clientY - r.top) / r.height - .5) * .26;
  };
  const leave = () => { targetX = .08; targetY = -.18; };
  if (!reduced && !small) {
    host.addEventListener("pointermove", pointer, { passive: true });
    host.addEventListener("pointerleave", leave, { passive: true });
  }

  const visibility = new IntersectionObserver(entries => {
    visible = entries[0]?.isIntersecting ?? true;
    if (visible && !reduced) start();
    else if (raf) { cancelAnimationFrame(raf); raf = 0; }
  }, { threshold: .02 });
  visibility.observe(host);

  const onScroll = () => {
    const r = host.getBoundingClientRect();
    scroll = Math.max(-1, Math.min(1, (innerHeight * .55 - r.top) / Math.max(1, innerHeight + r.height)));
  };
  addEventListener("scroll", onScroll, { passive: true });
  onScroll();

  const render = () => {
    raf = 0;
    if (!visible || document.hidden) return;
    const idle = performance.now() * 0.00018;
    sculpture.rotation.x += (targetX + scroll * .09 + Math.sin(idle * .72) * .018 - sculpture.rotation.x) * .035;
    sculpture.rotation.y += (targetY + scroll * .13 + Math.sin(idle) * .035 - sculpture.rotation.y) * .035;
    sculpture.rotation.z += (Math.sin(idle * .58) * .014 - sculpture.rotation.z) * .025;
    sculpture.position.y += (scroll * .28 - sculpture.position.y) * .035;
    sculpture.position.z += (Math.abs(scroll) * .18 - sculpture.position.z) * .035;
    renderer.render(scene, camera);
    raf = requestAnimationFrame(render);
  };
  function start() {
    if (!raf && visible && !document.hidden && !reduced) raf = requestAnimationFrame(render);
  }
  document.addEventListener("visibilitychange", () => {
    if (document.hidden && raf) { cancelAnimationFrame(raf); raf = 0; }
    else start();
  });
  if (reduced) {
    sculpture.rotation.set(.08, -.18, 0);
    renderer.render(scene, camera);
  } else start();
  if (fallback) fallback.style.display = "none";
})();