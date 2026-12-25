(()=>{
 "use strict";
 const form=document.getElementById("site-request-form");if(!form)return;
 const feedback=document.getElementById("form-feedback");
 let schema=null,submitting=false;
 import("https://cdn.jsdelivr.net/npm/zod@4.0.0/+esm").then(({z})=>{
  schema=z.object({
   nome:z.string().trim().min(1,"Informe seu nome.").max(100,"Use até 100 caracteres no nome."),
   email:z.string().trim().email("Confira o formato do e-mail.").max(100,"Use até 100 caracteres no e-mail."),
   tipo:z.string().trim().min(1,"Selecione o tipo de site.").max(100),
   objetivo:z.string().trim().max(100,"Use até 100 caracteres na descrição.")
  });
 }).catch(()=>{schema=null});
 form.addEventListener("submit",event=>{
  event.preventDefault();
  if(submitting||!form.reportValidity())return;
  const raw=Object.fromEntries(new FormData(form));
  const values={nome:String(raw.nome??"").trim(),email:String(raw.email??"").trim(),tipo:String(raw.tipo??"").trim(),objetivo:String(raw.objetivo??"").trim()};
  const invalid=values.nome.length<1||values.nome.length>100||values.email.length>100||!/^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(values.email)||values.tipo.length<1||values.tipo.length>100||values.objetivo.length>100;
  if(schema){const result=schema.safeParse(values);if(!result.success){feedback.textContent=result.error.issues[0]?.message||"Confira os campos e tente novamente.";return}}
  else if(invalid){feedback.textContent="Confira os campos. Use até 100 caracteres por campo e informe um e-mail válido.";return}
  submitting=true;
  const button=form.querySelector('button[type="submit"]');if(button)button.disabled=true;
  const subject=encodeURIComponent("Solicitação de site — "+values.nome);
  const body=encodeURIComponent("Olá, ATOM! Quero conversar sobre um projeto de site.\n\nNome: "+values.nome+"\nE-mail: "+values.email+"\nTipo de site: "+values.tipo+"\n\nSobre a ideia:\n"+(values.objetivo||"Ainda quero conversar para definir.")+"\n\nEnviado pelo formulário da ATOM Web Solutions.");
  feedback.textContent="Abrindo seu aplicativo de e-mail com a solicitação preenchida…";
  window.location.assign("mailto:atomtechnologies2026@gmail.com?subject="+subject+"&body="+body);
  window.setTimeout(()=>{submitting=false;if(button)button.disabled=false},3500);
 });
})();