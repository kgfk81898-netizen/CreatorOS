# CreatorOS free-first mode

The free-tools API is mounted by the alternate ASGI entry point:

```bash
uvicorn creatoros.free_app:app --host 0.0.0.0 --port 8000
```

It exposes:
- `GET /free-tools`: free tools, limitations and connection requirements.
- `POST /free-tools/tts`: anonymous Piper TTS through TTS.ai. Maximum 500 characters per request; provider currently documents 5,000 characters/day per source IP. No API key is sent. Free-tier audio is personal/non-commercial; do not use it for commercial distribution.
- `GET /free-tools/tts/{uuid}`: poll the asynchronous job and receive its audio URL.
- `GET /free-tools/assets/polyhaven`: browse up to 100 CC0 assets from Poly Haven. The product UI must visibly credit Poly Haven when using its live API; requests send a CreatorOS User-Agent.
- `GET /free-tools/comfyui/capabilities`: inspect ComfyUI node types and installed model choices, and heuristically detect Wan/LTX/Hunyuan/SVD families without launching a generation job.
- `GET /free-tools/ai/providers` and `POST /free-tools/ai/chat`: owner-only free text inference across configured Cloudflare Workers AI, Gemini, Groq, Cohere Trial, NVIDIA NIM and OpenRouter providers, with sequential failover and no paid fallback.

## Free local production stack

- ComfyUI + open-weight video/image workflows: requires a reachable local or privately hosted machine with a compatible GPU and installed model weights. It is not free cloud compute.
- Ollama: local script, research and planning models; requires local compute and model downloads. It does not render video. In free-only production mode, the creative assistant may use Ollama when configured; the remote LiteLLM gateway is disabled.
- Blender and Godot: free/open-source local 3D and game tools.
- FFmpeg: free local media assembly, audio mixing, transcoding and subtitles.
- Poly Haven: public asset API and CC0 assets.

No paid GPU service or paid API is called by the `/free-tools` endpoints. The free-only app entrypoint also blocks paid Meshy/fal routes and the unrestricted MCP gateway, and filters the integration catalog to free/local options. A hosted cloud GPU that advertises only a temporary trial is not treated as a sustainable free provider.

## Free AI provider pool

See [FREE_AI_PROVIDER_POOL.md](FREE_AI_PROVIDER_POOL.md) for credentials, model overrides, limits and API details. Providers are optional and require the owner to add their own free-tier credentials to Render environment variables. No provider keys are bundled, no key is exposed in the UI, and provider availability is not guaranteed. OpenRouter is configured for its free-only router.

## Important limits

"Free software" does not mean "free hosted compute". High-quality AI video generation needs substantial GPU memory and time. On a machine without a suitable GPU, the local video workflow cannot run at useful speed. CreatorOS should report this as unavailable rather than silently switch to a paid provider or claim that a mock result is a generated video.

TTS.ai's anonymous quota is provider-enforced and per source IP; a shared server IP may mean users share that quota. The provider can change or suspend its free tier. The result URL is temporary and should be downloaded to project storage by a later archival integration.

## Deployment and local connectivity

The local-status endpoint probes the URLs configured on the **CreatorOS backend host**. If CreatorOS is running on Render, `localhost` refers to the Render container, not the user's phone or home PC. To use ComfyUI/Ollama from a separate computer, run CreatorOS and the worker on the same machine, or configure a secure HTTPS endpoint reachable from the backend. Do not expose an unauthenticated ComfyUI instance to the public internet.

The dashboard currently provides real TTS submission/polling, Poly Haven catalogue search, and local-service diagnostics. It does not yet provide a ready-made Wan/LTX video workflow, media archival, or an end-to-end video render button. A successful ComfyUI health check alone does not prove that a compatible video model/workflow is installed.


## Free Kaggle GPU worker (Wan 2.2 TI2V-5B)

CreatorOS now includes a **batch worker** that uses Kaggle's free notebook GPU quota without exposing a public tunnel or keeping a server running.

### Flow
1. The owner creates a short text-to-video job in Integrations → Free tools.
2. The owner creates a dedicated, revocable worker token. The token is shown once.
3. Add that token to Kaggle Notebook Secrets as `CREATOROS_GPU_WORKER_TOKEN`.
4. Open `notebooks/CreatorOS_Kaggle_Free_GPU_Worker.ipynb`, select GPU T4 x1 (P100 fallback) and enable Internet, then run the cells.
5. The worker claims one job, downloads ComfyUI and the public Wan 2.2 model weights, renders a short clip, and uploads the MP4 to CreatorOS.
6. Refresh the GPU jobs list and download the MP4.

### Alternative Colab batch worker

A second manual notebook is available at `notebooks/CreatorOS_Colab_Free_GPU_Worker.ipynb`. It runs the same one-job Wan worker on a Google Colab GPU runtime when Google makes one available. The owner must add the same worker token to Colab Secrets as `CREATOROS_GPU_WORKER_TOKEN`. Colab limits and GPU access are dynamic and not guaranteed; do not treat this as a persistent server.

### Model and resource constraints
- Model: Wan 2.2 TI2V-5B, using the official ComfyUI model pack (diffusion model, UMT5 FP8 text encoder and Wan 2.2 VAE).
- First run downloads roughly 17 GB of weights. Subsequent sessions may need the downloads again unless the owner persists the files as a Kaggle Dataset and attaches it.
- Initial output: 832×480, 49 frames at 24 fps (about 2 seconds), 12 sampling steps. This is a first-render proof, not a feature-film or 1080p render.
- The worker runs one queued job and exits. It is not a 24/7 endpoint. Kaggle controls GPU availability, queueing, session duration and weekly quotas.
- CreatorOS stores completed MP4 files in PostgreSQL as binary data. Uploads are capped at 35 MiB per job.
- The notebook needs Kaggle Internet enabled to download ComfyUI and model weights. The model files are publicly downloadable; no paid API or paid GPU is used.

### Security
- Worker tokens are stored only as SHA-256 hashes in CreatorOS and can be revoked by issuing a replacement token.
- The raw token is returned once to the signed-in owner; never paste it into chat, GitHub, or notebook source cells.
- Worker endpoints require the dedicated bearer token. Job creation, listing and downloads are owner-only.
- The worker makes outbound requests only; it does not create a public tunnel or expose ComfyUI.

### Troubleshooting
- If Kaggle shows no GPU option, verify the Kaggle account and remaining GPU quota.
- If the worker says no queued jobs, submit a job in CreatorOS before rerunning the last notebook cell.
- If the model download or ComfyUI node validation fails, the job is marked failed with an error message in CreatorOS.
- Stop the Kaggle session after the worker exits to avoid consuming quota while idle.
