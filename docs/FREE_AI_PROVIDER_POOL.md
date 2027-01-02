# Free AI provider pool

CreatorOS free-only mode now includes an owner-only text inference router at:

- `GET /free-tools/ai/providers`: reports which supported providers have credentials configured (never returns secret values).
- `POST /free-tools/ai/chat`: sends a text request through configured free providers in priority order and falls back when a provider is unavailable.

## Supported providers

Set credentials as CreatorOS environment variables. Do not commit keys to Git or paste them into chat.

| Provider | Required environment | Default model | Free-tier notes |
|---|---|---|---|
| Cloudflare Workers AI | `CREATOROS_CLOUDFLARE_ACCOUNT_ID`, `CREATOROS_CLOUDFLARE_API_TOKEN` | `@cf/meta/llama-3.3-70b-instruct-fp8-fast` | Workers Free allocation: 10,000 Neurons/day; model availability and some model billing requirements vary |
| Google Gemini | `CREATOROS_GEMINI_API_KEY` | `gemini-2.5-flash` | Free-tier availability and request limits vary by model/account |
| Groq | `CREATOROS_GROQ_API_KEY` | `openai/gpt-oss-120b` | Free-plan rate limits are model-specific |
| Cohere Trial | `CREATOROS_COHERE_API_KEY` | `command-a-plus-05-2026` | Trial key: up to 1,000 calls/month; Chat rate limit 20 RPM |
| NVIDIA NIM | `CREATOROS_NVIDIA_API_KEY` | `nvidia/nemotron-3.5-super-vl-120b-a12b` | Free serverless endpoints for development; model availability and limits can change |
| OpenRouter | `CREATOROS_OPENROUTER_API_KEY` | `openrouter/free` | Uses the free-only router; do not configure paid fallback models |

Optional model overrides:
- `CREATOROS_CLOUDFLARE_MODEL`
- `CREATOROS_GEMINI_MODEL`
- `CREATOROS_GROQ_MODEL`
- `CREATOROS_COHERE_MODEL`
- `CREATOROS_NVIDIA_MODEL`
- `CREATOROS_OPENROUTER_MODEL`

Optional provider order:
- `CREATOROS_FREE_AI_PROVIDER_ORDER=cloudflare,gemini,groq,cohere,nvidia,openrouter`

Only providers with all required credentials are activated. The router uses fixed vendor HTTPS endpoints, short timeouts, bounded output tokens, and sequential failover. It never tries a paid model or changes to a paid endpoint. Provider quota exhaustion, account eligibility, regional access and model retirement can still make a provider unavailable.

## API examples

Owner-authenticated provider status:

```http
GET /free-tools/ai/providers
```

Owner-authenticated text request:

```http
POST /free-tools/ai/chat
Content-Type: application/json

{
  "prompt": "اكتب ملخصاً سينمائياً لفكرة فيلم...",
  "system": "أنت مساعد إنتاج سينمائي.",
  "max_tokens": 1600
}
```

The response identifies the provider/model that actually answered and which providers failed before it. The router does not claim that a provider is usable until a real request succeeds.

NVIDIA NIM is a hosted inference API, not a general-purpose GPU worker for custom video models. Its free endpoints are intended for development/evaluation and are not guaranteed production capacity. Check model terms before commercial use.

## Scope and limitations

Cerebras currently documents its $5 access as a 30-day trial requiring a verified payment method and explicitly says it has no permanently free tier. SambaNova requires a linked payment method and purchased credits. Together AI requires a credit purchase before API-key creation. Hugging Face Inference Providers do not include free-user monthly credits. Modal Starter includes compute credits but can bill beyond the included amount. These are excluded from the strict no-spend deployment.
