async function freeApi(path, options={}) {
  const response = await fetch(path, {headers: {"Content-Type":"application/json"}, ...options});
  const data = await response.json().catch(()=>({detail:"Invalid server response"}));
  if (!response.ok) throw new Error(data.detail || data.error || "Request failed");
  return data;
}
const byId = id => document.getElementById(id);
document.addEventListener("DOMContentLoaded", () => {
  for (const id of ["aiModelStatus", "researchForm"]) {
    const node = document.getElementById(id);
    const panel = node?.closest(".panel");
    if (panel) {
      panel.hidden = true;
      const heading = panel.previousElementSibling;
      if (heading?.classList.contains("section-head")) heading.hidden = true;
    }
  }
});
byId("ttsSubmit")?.addEventListener("click", async () => {
  const text = byId("ttsText").value.trim();
  const status = byId("ttsStatus");
  const result = byId("ttsResult");
  result.hidden = true;
  if (!text) { status.textContent = "اكتب النص أولاً."; return; }
  if (text.length > 500) { status.textContent = "الحد الأقصى 500 حرف."; return; }
  status.textContent = "جارٍ إرسال الطلب إلى الخدمة المجانية...";
  try {
    const job = await freeApi("/free-tools/tts", {method:"POST", body:JSON.stringify({text, language:"ar"})});
    status.textContent = "تم إرسال الطلب. جارٍ انتظار النتيجة...";
    let latest = job;
    for (let i=0; i<12; i++) {
      await new Promise(resolve=>setTimeout(resolve,2500));
      latest = await freeApi("/free-tools/tts/"+encodeURIComponent(job.uuid));
      if (latest.audio_url || ["failed","error","completed","done"].includes(String(latest.status).toLowerCase())) break;
    }
    result.hidden = false;
    result.replaceChildren();
    if (latest.audio_url) {
      const audio = document.createElement("audio"); audio.controls = true; audio.src = latest.audio_url;
      result.append("اكتمل الصوت: ", audio);
      status.textContent = "اكتمل التحويل. الرابط مؤقت من المزود.";
    } else {
      result.textContent = "حالة المهمة: "+(latest.status || "قيد المعالجة")+". يمكنك إعادة الفحص لاحقاً باستخدام UUID: "+job.uuid;
      status.textContent = "لم تصل النتيجة خلال 30 ثانية.";
    }
  } catch (error) { status.textContent = "فشل الطلب: "+error.message; }
});
byId("assetSearch")?.addEventListener("click", async () => {
  const status=byId("assetStatus"), list=byId("assetResults");
  status.textContent="جارٍ البحث..."; list.replaceChildren();
  try {
    const data=await freeApi("/free-tools/assets/polyhaven?asset_type="+encodeURIComponent(byId("assetType").value));
    status.textContent="عُثر على "+data.count+" أصل. الترخيص CC0.";
    for (const asset of data.assets) {
      const item=document.createElement("div"); item.className="item";
      const title=document.createElement("b"); title.textContent=asset.name || asset.id;
      const meta=document.createElement("small"); meta.textContent=(asset.type || "asset")+" · "+(asset.categories || []).join(", ");
      item.append(title,meta); list.append(item);
    }
    const credit=document.createElement("small"); credit.textContent="مصدر الأصول: Poly Haven"; list.append(credit);
  } catch(error) { status.textContent="تعذر البحث: "+error.message; }
});
byId("localCheck")?.addEventListener("click", async () => {
  const target=byId("localStatus"); target.textContent="جارٍ فحص الخدمات المضبوطة...";
  try {
    const data=await freeApi("/free-tools/local-status"); target.replaceChildren();
    for (const [name, service] of Object.entries(data.services)) {
      const item=document.createElement("div"); item.className="item";
      const title=document.createElement("b"); title.textContent=name==="comfyui"?"ComfyUI":"Ollama";
      const state=document.createElement("small"); state.textContent=service.connected?"متصل — HTTP "+service.http_status:service.message;
      item.append(title,state); target.append(item);
    }
    const capability = await freeApi("/free-tools/comfyui/capabilities");
    const details=document.createElement("div"); details.className="item";
    const detailTitle=document.createElement("b"); detailTitle.textContent="نماذج الفيديو المكتشفة";
    const detailText=document.createElement("small");
    detailText.textContent=capability.connected
      ? (capability.detected_video_model_families.length ? capability.detected_video_model_families.join("، ") : "لم يُكتشف نموذج Wan أو LTX أو Hunyuan أو SVD ضمن قوائم النماذج")
      : "ComfyUI غير متصل أو غير مضبوط";
    details.append(detailTitle,detailText); target.append(details);
    if (capability.connected) {
      const warning=document.createElement("small"); warning.textContent=capability.warning; target.append(warning);
    }
  } catch(error) { target.textContent="تعذر الفحص: "+error.message; }
});
