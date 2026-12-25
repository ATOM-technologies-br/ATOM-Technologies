(() => {
 const host=document.getElementById("hero-object"),canvas=document.getElementById("atom-orbit-canvas"),fallback=host?.querySelector(".orbit-fallback");
 if(!host||!canvas)return;
 const boot=async()=>{
 const THREE=await import("https://cdn.jsdelivr.net/npm/three@0.170.0/build/three.module.js");
 const reduced=matchMedia("(prefers-reduced-motion: reduce)").matches,compact=matchMedia("(max-width:720px)").matches;
 let renderer;try{renderer=new THREE.WebGLRenderer({canvas,alpha:true,antialias:!compact,powerPreference:"low-power"})}catch{canvas.hidden=true;if(fallback)fallback.style.display="grid";return}
 renderer.setPixelRatio(Math.min(devicePixelRatio||1,compact?1.15:1.6));renderer.outputColorSpace=THREE.SRGBColorSpace;renderer.toneMapping=THREE.ACESFilmicToneMapping;renderer.toneMappingExposure=1.15;
 const scene=new THREE.Scene(),camera=new THREE.PerspectiveCamera(34,1,.1,80);camera.position.set(0,2.35,compact?8.7:7.6);
 const rig=new THREE.Group();scene.add(rig);
 const aluminum=new THREE.MeshPhysicalMaterial({color:0x8c929d,metalness:.94,roughness:.24,clearcoat:.75,clearcoatRoughness:.2});
 const dark=new THREE.MeshPhysicalMaterial({color:0x20242c,metalness:.88,roughness:.28});
 const keymat=new THREE.MeshStandardMaterial({color:0x303640,metalness:.42,roughness:.52});
 const base=new THREE.Mesh(new THREE.BoxGeometry(4.25,.16,2.82),aluminum);rig.add(base);
 const lip=new THREE.Mesh(new THREE.BoxGeometry(4.08,.045,.055),dark);lip.position.set(0,-.035,1.39);rig.add(lip);
 const keyboard=new THREE.Mesh(new THREE.BoxGeometry(3.62,.035,1.55),dark);keyboard.position.set(0,.094,-.22);rig.add(keyboard);
 const keys=new THREE.Group(),keygeo=new THREE.BoxGeometry(.205,.045,.17);
 for(let row=0;row<5;row++)for(let col=0;col<14;col++){const k=new THREE.Mesh(keygeo,keymat);k.position.set(-1.58+col*.244,.135,-.79+row*.235);keys.add(k)}
 const space=new THREE.Mesh(new THREE.BoxGeometry(1.08,.045,.17),keymat);space.position.set(0,.135,.49);keys.add(space);rig.add(keys);
 const trackpad=new THREE.Mesh(new THREE.BoxGeometry(1.08,.018,.66),new THREE.MeshPhysicalMaterial({color:0x737b86,metalness:.72,roughness:.35}));trackpad.position.set(0,.095,.91);rig.add(trackpad);
 const hinge=new THREE.Group();hinge.position.set(0,.055,-1.34);rig.add(hinge);
 const lid=new THREE.Group();hinge.add(lid);
 const shell=new THREE.Mesh(new THREE.BoxGeometry(4.25,2.72,.13),dark);shell.position.set(0,1.36,0);lid.add(shell);
 const bezel=new THREE.Mesh(new THREE.BoxGeometry(4.05,2.52,.018),aluminum);bezel.position.set(0,1.36,.071);lid.add(bezel);
 const screenCanvas=document.createElement("canvas");screenCanvas.width=1200;screenCanvas.height=760;const ctx=screenCanvas.getContext("2d");
 const texture=new THREE.CanvasTexture(screenCanvas);texture.colorSpace=THREE.SRGBColorSpace;
 const draw=()=>{const g=ctx.createLinearGradient(0,0,1200,760);g.addColorStop(0,"#10141c");g.addColorStop(1,"#202b3a");ctx.fillStyle=g;ctx.fillRect(0,0,1200,760);ctx.strokeStyle="rgba(198,169,107,.18)";ctx.lineWidth=2;for(let x=0;x<1200;x+=60){ctx.beginPath();ctx.moveTo(x,0);ctx.lineTo(x,760);ctx.stroke()}for(let y=0;y<760;y+=60){ctx.beginPath();ctx.moveTo(0,y);ctx.lineTo(1200,y);ctx.stroke()}ctx.fillStyle="#c6a96b";ctx.font="600 36px Arial";ctx.fillText("ATOM TECHNOLOGIES / SYSTEM 001",76,92);ctx.fillStyle="#f1f0ec";ctx.font="700 132px Arial";ctx.fillText("BEYOND",76,330);ctx.fillStyle="#c6a96b";ctx.fillText("IDEAS.",76,466);ctx.fillStyle="rgba(241,240,236,.72)";ctx.font="28px Arial";ctx.fillText("INTO INNOVATION.",82,536);ctx.fillStyle="#526a8d";ctx.fillRect(82,594,210,7);ctx.fillStyle="rgba(241,240,236,.48)";ctx.font="18px monospace";ctx.fillText("SOFTWARE / HARDWARE / WEB SOLUTIONS",82,650)};
 draw();const screen=new THREE.Mesh(new THREE.PlaneGeometry(3.91,2.38),new THREE.MeshBasicMaterial({map:texture}));screen.position.set(0,1.36,.084);lid.add(screen);
 const camDot=new THREE.Mesh(new THREE.SphereGeometry(.025,12,12),new THREE.MeshBasicMaterial({color:0x526a8d}));camDot.position.set(0,2.64,.083);lid.add(camDot);
 const footGeo=new THREE.CylinderGeometry(.07,.07,.045,24);for(const x of [-1.72,1.72])for(const z of [-1.1,1.1]){const f=new THREE.Mesh(footGeo,dark);f.position.set(x,-.1,z);rig.add(f)}
 const glow=new THREE.Mesh(new THREE.CircleGeometry(2.8,64),new THREE.MeshBasicMaterial({color:0x526a8d,transparent:true,opacity:.12}));glow.rotation.x=-Math.PI/2;glow.position.y=-.45;glow.scale.set(1.4,.55,1);rig.add(glow);
 scene.add(new THREE.HemisphereLight(0xdce5f4,0x141820,1.45));const key=new THREE.DirectionalLight(0xffffff,3.2);key.position.set(3.5,6,5);scene.add(key);const rim=new THREE.DirectionalLight(0x7895bf,2.4);rim.position.set(-4,2,-3);scene.add(rim);const warm=new THREE.PointLight(0xc6a96b,13,12);warm.position.set(3,-1,2);scene.add(warm);
 const resize=()=>{const r=host.getBoundingClientRect(),w=Math.max(1,r.width),h=Math.max(1,r.height);renderer.setSize(w,h,false);camera.aspect=w/h;camera.updateProjectionMatrix()};resize();const ro=new ResizeObserver(resize);ro.observe(host);
 let visible=false,raf=0,targetX=0,targetY=-.12,targetOpen=reduced?1.05:0;const cur={x:0,y:-.12,open:0};
 const render=()=>{raf=0;if(!visible||document.hidden)return;cur.x=THREE.MathUtils.damp(cur.x,targetX,5,.016);cur.y=THREE.MathUtils.damp(cur.y,targetY,5,.016);cur.open=THREE.MathUtils.damp(cur.open,targetOpen,4,.016);rig.rotation.x=cur.x;rig.rotation.y=cur.y;hinge.rotation.x=-cur.open;camera.lookAt(0,.8,0);renderer.render(scene,camera);if(Math.abs(cur.x-targetX)>.001||Math.abs(cur.y-targetY)>.001||Math.abs(cur.open-targetOpen)>.001)raf=requestAnimationFrame(render)};
 const invalidate=()=>{if(visible&&!document.hidden&&!raf)raf=requestAnimationFrame(render)};
 const pointer=e=>{const r=host.getBoundingClientRect();targetY=THREE.MathUtils.clamp(((e.clientX-r.left)/r.width-.5)*.18,-.09,.09);targetX=THREE.MathUtils.clamp(((e.clientY-r.top)/r.height-.5)*-.12,-.06,.06);invalidate()};
 const leave=()=>{targetX=0;targetY=-.12;invalidate()};
 if(!reduced&&!compact){host.addEventListener("pointermove",pointer,{passive:true});host.addEventListener("pointerleave",leave,{passive:true})}
 const scroll=()=>{const r=host.getBoundingClientRect(),p=THREE.MathUtils.clamp((innerHeight*.72-r.top)/Math.max(1,r.height*.9),0,1);targetOpen=reduced?1.05:.12+p*.92;invalidate()};addEventListener("scroll",scroll,{passive:true});
 const io=new IntersectionObserver(entries=>{visible=entries[0]?.isIntersecting??false;if(visible){targetOpen=reduced?1.05:.92;invalidate()}else if(raf){cancelAnimationFrame(raf);raf=0}},{threshold:.02});io.observe(host);
 document.addEventListener("visibilitychange",()=>{if(document.hidden&&raf){cancelAnimationFrame(raf);raf=0}else invalidate()});
 scroll();if(fallback)fallback.style.display="none";if(reduced){targetOpen=1.05;invalidate()}else{targetOpen=0;invalidate();setTimeout(()=>{targetOpen=.92;invalidate()},420)}
 addEventListener("pagehide",()=>{io.disconnect();ro.disconnect();renderer.dispose();texture.dispose()},{once:true});
 };
 if("IntersectionObserver" in window){const loader=new IntersectionObserver(entries=>{if(entries.some(entry=>entry.isIntersecting)){loader.disconnect();boot().catch(()=>{canvas.hidden=true;if(fallback)fallback.style.display="grid"})}},{rootMargin:"300px 0px"});loader.observe(host)}else{boot().catch(()=>{canvas.hidden=true;if(fallback)fallback.style.display="grid"})}
})();