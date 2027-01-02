# Free AI provider pool

CreatorOS free-only mode exposes an owner-only text inference router:

- `GET /free-tools/ai/providers`: reports configured providers without exposing credentials.
- `POST /free-tools/ai/chat`: sends a request through configured providers in priority order and fails over on errors.

## Supported providers

| Provider | Required environment | Default model | Free-use reality |
|---|---|---|---|
| Cloudflare Workers AI | `CREATOROS_CLOUDFLARE_ACCOUNT_ID`, `CREATOROS_CLOUDFLARE_API_TOKEN` | `@cf/meta/llama-3.3-70b-instruct-fp8-fast` | 10,000 Neurons/day on Workers Free; some models require paid billing |
| Google Gemini | `CREATOROS_GEMINI_API_KEY` | `gemini-2.5-flash` | Free-tier quotas vary by model and account |
| Groq | `CREATOROS_GROQ_API_KEY` | `openai/gpt-oss-120b` | Free-plan model-specific request/token limits |
| NVIDIA NIM | `CREATOROS_NVIDIA_API_KEY` | `nvidia/nemotron-3.5-super-120b-a12b` | NVIDIA offers free serverless endpoints for development; endpoint/model availability and limits can change |
| OpenRouter | `CREATOROS_OPENROUTER_API_KEY` | `openrouter/free` | Free-only model router; availability and quotas vary |

Optional model overrides:
- `CREATOROS_CLOUDFLARE_MODEL`
- `CREATOROS_GEMINI_MODEL`
- `CREATOROS_GROQ_MODEL`
- `CREATOROS_NVIDIA_MODEL`
- `CREATOROS_OPENROUTER_MODEL`

Optional priority:
`CREATOROS_FREE_AI_PROVIDER_ORDER=cloudflare,gemini,groq,nvidia,openrouter`

Only providers with credentials are activated. Requests use fixed vendor HTTPS hosts, bounded timeouts and output tokens. The router never falls back to a paid model. A provider being configured does not guarantee that its free endpoint is currently available; a real request is the actual test.

NVIDIA NIM is an additional hosted inference provider, not an extra general-purpose GPU server for custom video models. Its free endpoints are intended for development/evaluation, not guaranteed production capacity. Check the NVIDIA catalog and terms before using a model in a public commercial workflow.

## API

```http
GET /free-tools/ai/providers
```

```http
POST /free-tools/ai/chat
Content-Type: application/json

{
  "prompt": "اكتب ملخصاً سينمائياً لفكرة فيلم...",
  "system": "أنت مساعد إنتاج سينمائي.",
  "max_tokens": 1600
}
```

Never commit provider keys or paste them into chat. Add keys only as server-side environment secrets. Do not enable automatic billing or add a payment method solely to unlock a trial.

## Limits and exclusions

- Cerebras currently documents its $5 access as a 30-day trial that requires a verified payment method and explicitly says it has no permanently free tier; it is intentionally not included.
- SambaNova's API requires a linked payment method and purchased credits; it is intentionally excluded.
- Together AI requires a credit purchase before API-key creation; it is intentionally excluded.
- Hugging Face Inference Providers do not include free-user monthly credits; they are intentionally excluded.
- Modal's Starter plan includes compute credits but can bill beyond the included amount; it is not enabled in this strict no-spend deployment.
