(()=>{"use strict";
const form=document.getElementById("site-request-form");if(!form)return;
const feedback=document.getElementById("form-feedback");
const clean=value=>String(value??"").trim().slice(0,100);
form.addEventListener("submit",event=>{
 event.preventDefault();
 if(!form.reportValidity())return;
 const data=new FormData(form);
 const name=clean(data.get("nome")),email=clean(data.get("email")),type=clean(data.get("tipo")),goal=clean(data.get("objetivo"));
 if(!name||!email||!type){feedback.textContent="Preencha os campos obrigatórios.";return}
 if(!/^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(email)){feedback.textContent="Confira o formato do e-mail.";return}
 if([name,email,type,goal].some(value=>value.length>100)){feedback.textContent="Cada campo deve ter até 100 caracteres.";return}
 const subject=encodeURIComponent("Solicitação de site — "+name);
 const body=encodeURIComponent("Olá, ATOM! Quero conversar sobre um projeto de site.\n\nNome: "+name+"\nE-mail: "+email+"\nTipo de site: "+type+"\n\nSobre a ideia:\n"+(goal||"Ainda quero conversar para definir.")+"\n\nEnviado pelo formulário da ATOM Web Solutions.");
 const link="mailto:atomtechnologies2026@gmail.com?subject="+subject+"&body="+body;
 feedback.textContent="Abrindo seu aplicativo de e-mail com a solicitação preenchida…";
 window.location.assign(link);
});
})();