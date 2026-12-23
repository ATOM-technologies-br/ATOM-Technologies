(()=>{"use strict";
const reduce=window.matchMedia("(prefers-reduced-motion: reduce)").matches;
if(document.getElementById("atom-preloader"))return;
const source=document.querySelector(".atom-brand img,header>a img[alt*='Logotipo'],header>a img")?.getAttribute("src");
const loader=document.createElement("div");loader.id="atom-preloader";loader.setAttribute("role","status");loader.setAttribute("aria-label","Carregando ATOM Technologies");
loader.innerHTML='<div class="atom-loader-core"><div class="atom-loader-mark"></div><div class="atom-loader-word">ATOM</div></div><div class="atom-loader-bottom"><span>BEYOND IDEAS. INTO INNOVATION.</span><span data-loader-status>INITIALIZING / 00%</span></div><div class="atom-loader-track"><span></span></div>';
const mark=loader.querySelector(".atom-loader-mark");
if(source){const img=document.createElement("img");img.src=source;img.alt="";mark.appendChild(img)}else{mark.textContent="A";mark.style.font="600 38px 'Space Grotesk',sans-serif"}
(document.body||document.documentElement).appendChild(loader);
const bar=loader.querySelector(".atom-loader-track span"),status=loader.querySelector("[data-loader-status]");
let progress=0,done=false;const stages=["INITIALIZING","LOADING INTERFACE","PREPARING EXPERIENCE","READY"];
const paint=()=>{bar.style.width=progress+"%";status.textContent=stages[progress<30?0:progress<62?1:progress<92?2:3]+" / "+String(Math.round(progress)).padStart(2,"0")+"%"};
const tick=setInterval(()=>{if(done)return;progress=Math.min(92,progress+(progress<65?7:2));paint()},95);
const finish=()=>{if(done)return;done=true;clearInterval(tick);progress=100;paint();setTimeout(()=>{loader.classList.add("is-done");setTimeout(()=>loader.remove(),800)},reduce?0:180)};
if(document.readyState==="complete")setTimeout(finish,reduce?0:350);else window.addEventListener("load",()=>setTimeout(finish,reduce?0:280),{once:true});
setTimeout(finish,2600);
})();