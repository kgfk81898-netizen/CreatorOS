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


const gpuStatus = byId("gpuStatus");
byId("gpuSubmit")?.addEventListener("click", async () => {
  const prompt = byId("gpuPrompt").value.trim();
  if (prompt.length < 12) { gpuStatus.textContent = "اكتب وصفاً من 12 حرفاً على الأقل."; return; }
  gpuStatus.textContent = "جارٍ إضافة المهمة إلى قائمة الانتظار...";
  try {
    const job = await freeApi("/free-tools/gpu/jobs", {method:"POST", body:JSON.stringify({prompt, seconds:2})});
    gpuStatus.textContent = "أُضيفت المهمة: " + job.id + " — الحالة: في الانتظار. شغّل دفتر Kaggle لمعالجتها.";
    byId("gpuPrompt").value = "";
    await refreshGpuJobs();
  } catch (error) { gpuStatus.textContent = "تعذر إنشاء المهمة: " + error.message; }
});

byId("hfVideoSubmit")?.addEventListener("click", async () => {
  const prompt = byId("gpuPrompt").value.trim();
  const status = byId("hfVideoStatus");
  if (prompt.length < 12) { status.textContent = "اكتب وصفاً من 12 حرفاً على الأقل."; return; }
  const button = byId("hfVideoSubmit");
  button.disabled = true;
  status.textContent = "أُرسلت المهمة إلى Hugging Face ZeroGPU. جارٍ انتظار التوليد...";
  try {
    const job = await freeApi("/free-tools/hf-video/generate", {method:"POST", body:JSON.stringify({prompt})});
    byId("gpuPrompt").value = "";
    let latest = job;
    for (let i = 0; i < 72; i++) {
      await new Promise(resolve => setTimeout(resolve, 5000));
      latest = await freeApi("/free-tools/hf-video/jobs/" + encodeURIComponent(job.id));
      if (["completed", "failed", "expired"].includes(latest.status)) break;
      status.textContent = latest.status === "running"
        ? "يتم توليد الفيديو الآن على GPU سحابي مجاني..."
        : "المهمة في قائمة انتظار ZeroGPU...";
    }
    if (latest.status === "completed") {
      status.textContent = "نجح التوليد وحُفظ الفيديو داخل CreatorOS.";
    } else if (latest.status === "failed") {
      status.textContent = "فشل التوليد: " + (latest.error || "حاول مرة أخرى لاحقاً.");
    } else {
      status.textContent = "المهمة ما زالت قيد المعالجة. استخدم «تحديث المهام» لمتابعتها.";
    }
    await refreshGpuJobs();
  } catch (error) {
    status.textContent = "تعذر إرسال الفيديو: " + error.message;
  } finally {
    button.disabled = false;
  }
});

byId("gpuTokenCreate")?.addEventListener("click", async () => {
  const status = byId("gpuTokenStatus"), field = byId("gpuTokenValue");
  if (!confirm("إنشاء رمز جديد سيُلغي أي رمز سابق لعامل Kaggle. هل تريد المتابعة؟")) return;
  status.textContent = "جارٍ إنشاء الرمز...";
  field.hidden = true; field.value = "";
  try {
    const data = await freeApi("/free-tools/gpu/worker-token", {method:"POST", body:"{}"});
    field.value = data.token; field.hidden = false;
    status.textContent = "انسخ الرمز الآن وأضفه في Kaggle Secrets بالاسم CREATOROS_GPU_WORKER_TOKEN. لن نعرضه مرة أخرى.";
  } catch (error) { status.textContent = "تعذر إنشاء الرمز: " + error.message; }
});

async function refreshGpuJobs() {
  const target = byId("gpuJobs");
  if (!target) return;
  try {
    const data = await freeApi("/free-tools/gpu/jobs");
    target.replaceChildren();
    if (!data.jobs.length) {
      const empty = document.createElement("div"); empty.className = "empty"; empty.textContent = "لا توجد مهام بعد."; target.append(empty); return;
    }
    for (const job of data.jobs) {
      const item = document.createElement("div"); item.className = "integration";
      const title = document.createElement("b"); title.textContent = job.status === "completed" ? "اكتمل الفيديو" : job.status === "queued" ? "في الانتظار" : job.status === "running" ? "قيد التوليد" : job.status === "expired" ? "انتهت مدة الاحتفاظ بالفيديو" : "فشل التوليد";
      const prompt = document.createElement("p"); prompt.textContent = job.prompt;
      const meta = document.createElement("small"); meta.textContent = new Date(job.created_at).toLocaleString() + " · " + job.id;
      item.append(title, prompt, meta);
      if (job.error) { const error=document.createElement("small"); error.textContent=job.error; item.append(error); }
      if (job.video_url) {
        const video = document.createElement("video");
        video.controls = true;
        video.preload = "metadata";
        video.src = job.video_url;
        video.style.width = "100%";
        video.style.maxHeight = "320px";
        item.append(video);
        const link=document.createElement("a"); link.href=job.video_url; link.textContent="تنزيل الفيديو MP4"; link.download="creatoros-"+job.id+".mp4"; item.append(link);
      }
      target.append(item);
    }
  } catch (error) {
    target.textContent = error.message.includes("Sign in") ? "سجّل الدخول بحساب المالك لعرض مهام GPU." : "تعذر تحميل المهام: " + error.message;
  }
}
byId("gpuRefresh")?.addEventListener("click", refreshGpuJobs);
refreshGpuJobs();


async function refreshFreeAIProviders() {
  const target = byId("freeAIProviders");
  if (!target) return;
  target.textContent = "جارٍ فحص إعدادات المزوّدين...";
  try {
    const data = await freeApi("/free-tools/ai/providers");
    target.replaceChildren();
    for (const provider of data.providers) {
      const item = document.createElement("div"); item.className = "integration";
      const title = document.createElement("b"); title.textContent = provider.id;
      const state = document.createElement("small"); state.textContent = provider.configured ? "مُعدّ — جاهز للمحاولة" : "يحتاج بيانات اعتماد في إعدادات الخادم";
      item.append(title, state); target.append(item);
    }
    const summary = document.createElement("small"); summary.textContent = "المزوّدون المضبوطون: " + data.ready_count + " من " + data.providers.length + ". لا تُعرض مفاتيح API."; target.append(summary);
  } catch (error) { target.textContent = "تعذر الفحص: " + error.message; }
}
byId("freeAIRefresh")?.addEventListener("click", refreshFreeAIProviders);
byId("freeAISubmit")?.addEventListener("click", async () => {
  const prompt = byId("freeAIPrompt").value.trim();
  const status = byId("freeAIStatus"), result = byId("freeAIResult");
  result.hidden = true; result.textContent = "";
  if (prompt.length < 2) { status.textContent = "اكتب طلباً أولاً."; return; }
  status.textContent = "جارٍ الاتصال بالمزوّدين المجانيين بالتتابع...";
  try {
    const data = await freeApi("/free-tools/ai/chat", {method:"POST", body:JSON.stringify({prompt, system:"أنت مساعد إنتاج سينمائي داخل CreatorOS. أجب بالعربية الواضحة ما لم يطلب المستخدم لغة أخرى.", max_tokens:1600})});
    result.hidden = false;
    const answer = document.createElement("p"); answer.textContent = data.content;
    const meta = document.createElement("small"); meta.textContent = "المزوّد: " + data.provider + " · النموذج: " + data.model + (data.fallback_attempts?.length ? " · محاولات فاشلة قبل النجاح: " + data.fallback_attempts.join(", ") : " · نجح من المحاولة الأولى");
    result.replaceChildren(answer, meta);
    status.textContent = "اكتمل الرد."; 
  } catch (error) { status.textContent = "فشل جميع المزوّدين المضبوطين: " + error.message; }
});
