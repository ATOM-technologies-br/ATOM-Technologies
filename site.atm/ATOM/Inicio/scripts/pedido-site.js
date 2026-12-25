import { z } from "https://cdn.jsdelivr.net/npm/zod@4.0.0/+esm";
(()=>{
 "use strict";
 const form=document.getElementById("site-request-form");if(!form)return;
 const feedback=document.getElementById("form-feedback");
 const schema=z.object({
  nome:z.string().trim().min(1,"Informe seu nome.").max(100,"Use até 100 caracteres no nome."),
  email:z.string().trim().email("Confira o formato do e-mail.").max(100,"Use até 100 caracteres no e-mail."),
  tipo:z.string().trim().min(1,"Selecione o tipo de site.").max(100),
  objetivo:z.string().trim().max(100,"Use até 100 caracteres na descrição.")
 });
 form.addEventListener("submit",event=>{
  event.preventDefault();
  if(!form.reportValidity())return;
  const raw=Object.fromEntries(new FormData(form));
  const result=schema.safeParse({
   nome:String(raw.nome??""),email:String(raw.email??""),
   tipo:String(raw.tipo??""),objetivo:String(raw.objetivo??"")
  });
  if(!result.success){feedback.textContent=result.error.issues[0]?.message||"Confira os campos e tente novamente.";return}
  const {nome,email,tipo,objetivo}=result.data;
  const subject=encodeURIComponent("Solicitação de site — "+nome);
  const body=encodeURIComponent("Olá, ATOM! Quero conversar sobre um projeto de site.\n\nNome: "+nome+"\nE-mail: "+email+"\nTipo de site: "+tipo+"\n\nSobre a ideia:\n"+(objetivo||"Ainda quero conversar para definir.")+"\n\nEnviado pelo formulário da ATOM Web Solutions.");
  feedback.textContent="Abrindo seu aplicativo de e-mail com a solicitação preenchida…";
  window.location.assign("mailto:atomtechnologies2026@gmail.com?subject="+subject+"&body="+body);
 });
})();