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

## Free local production stack

- ComfyUI + open-weight video/image workflows: requires a reachable local or privately hosted machine with a compatible GPU and installed model weights. It is not free cloud compute.
- Ollama: local script, research and planning models; requires local compute and model downloads. It does not render video. In free-only production mode, the creative assistant may use Ollama when configured; the remote LiteLLM gateway is disabled.
- Blender and Godot: free/open-source local 3D and game tools.
- FFmpeg: free local media assembly, audio mixing, transcoding and subtitles.
- Poly Haven: public asset API and CC0 assets.

No paid GPU service or paid API is called by the `/free-tools` endpoints. The free-only app entrypoint also blocks paid Meshy/fal routes and the unrestricted MCP gateway, and filters the integration catalog to free/local options. A hosted cloud GPU that advertises only a temporary trial is not treated as a sustainable free provider.

## Important limits

"Free software" does not mean "free hosted compute". High-quality AI video generation needs substantial GPU memory and time. On a machine without a suitable GPU, the local video workflow cannot run at useful speed. CreatorOS should report this as unavailable rather than silently switch to a paid provider or claim that a mock result is a generated video.

TTS.ai's anonymous quota is provider-enforced and per source IP; a shared server IP may mean users share that quota. The provider can change or suspend its free tier. The result URL is temporary and should be downloaded to project storage by a later archival integration.

## Deployment and local connectivity

The local-status endpoint probes the URLs configured on the **CreatorOS backend host**. If CreatorOS is running on Render, `localhost` refers to the Render container, not the user's phone or home PC. To use ComfyUI/Ollama from a separate computer, run CreatorOS and the worker on the same machine, or configure a secure HTTPS endpoint reachable from the backend. Do not expose an unauthenticated ComfyUI instance to the public internet.

The dashboard currently provides real TTS submission/polling, Poly Haven catalogue search, and local-service diagnostics. It does not yet provide a ready-made Wan/LTX video workflow, media archival, or an end-to-end video render button. A successful ComfyUI health check alone does not prove that a compatible video model/workflow is installed.
