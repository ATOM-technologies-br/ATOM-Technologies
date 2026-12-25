(()=>{"use strict";
const KEY="atom-entry-seen-v2";
if(document.getElementById("atom-preloader"))return;
try{if(sessionStorage.getItem(KEY)==="1")return;sessionStorage.setItem(KEY,"1")}catch(_){}
const logo=document.querySelector(".atom-brand img");
const source=logo?.currentSrc||logo?.src||"assets/WhatsApp%2029_11_2026%2000_23_18.png";
const el=(tag,cls,text)=>{const n=document.createElement(tag);if(cls)n.className=cls;if(text!==undefined)n.textContent=text;return n};
const loader=el("div","atom-entry");loader.id="atom-preloader";loader.setAttribute("role","dialog");loader.setAttribute("aria-label","Abra a experiência ATOM");loader.setAttribute("aria-modal","true");
const stage=el("div","atom-entry-stage");stage.tabIndex=0;stage.setAttribute("role","button");stage.setAttribute("aria-label","Arraste para abrir o notebook e entrar no site");
const laptop=el("div","atom-entry-laptop"),lid=el("div","atom-entry-lid"),base=el("div","atom-entry-base"),hinge=el("div","atom-entry-hinge"),mark=el("img","atom-entry-logo");
mark.src=source;mark.alt="Logo ATOM";
lid.appendChild(mark);laptop.append(lid,hinge,base);stage.appendChild(laptop);
const instruction=el("div","atom-entry-instruction"),title=el("strong",null,"ARRASTE PARA ENTRAR"),hint=el("span",null,"Puxe o notebook para cima para revelar a ATOM");
const progress=el("div","atom-entry-progress"),fill=el("i");progress.appendChild(fill);instruction.append(title,hint,progress);
const footer=el("div","atom-loader-bottom"),tag=el("span",null,"BEYOND IDEAS. INTO INNOVATION."),label=el("span",null,"INTERACTIVE ENTRY / 001");footer.append(tag,label);
stage.appendChild(instruction);loader.append(stage,footer);document.body.appendChild(loader);
let startY=0,startX=0,value=0,dragging=false,opening=false;
const setProgress=n=>{value=Math.max(0,Math.min(1,n));laptop.style.setProperty("--drag",value.toFixed(3));fill.style.width=(value*100)+"%"};
const finish=()=>{if(opening)return;opening=true;stage.classList.add("is-released");loader.classList.add("is-opening");stage.setAttribute("aria-label","Abrindo a ATOM");window.setTimeout(()=>{loader.remove()},1550)};
const down=e=>{if(opening)return;dragging=true;startY=e.clientY;startX=e.clientX;stage.setPointerCapture?.(e.pointerId);};
const move=e=>{if(!dragging||opening)return;const upward=Math.max(0,startY-e.clientY),side=Math.abs(e.clientX-startX)*.28;setProgress((upward+side)/155);if(value>=1){dragging=false;finish()}};
const up=()=>{if(!dragging||opening)return;dragging=false;if(value>=.58)finish();else setProgress(0)};
stage.addEventListener("pointerdown",down);stage.addEventListener("pointermove",move);stage.addEventListener("pointerup",up);stage.addEventListener("pointercancel",up);
stage.addEventListener("keydown",e=>{if(e.key==="Enter"||e.key===" "){e.preventDefault();setProgress(1);finish()}});

})();