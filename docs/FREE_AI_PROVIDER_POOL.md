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
| Groq | `CREATOROS_GROQ_API_KEY` | `openai/gpt-oss-120b` | Free-plan rate limits are model-specific |\n| Cohere Trial | `CREATOROS_COHERE_API_KEY` | `command-a-plus-05-2026` | Trial key: up to 1,000 calls/month; Chat rate limit 20 RPM |
| OpenRouter | `CREATOROS_OPENROUTER_API_KEY` | `openrouter/free` | Uses the free-only router; do not configure paid fallback models |

Optional model overrides:
- `CREATOROS_CLOUDFLARE_MODEL`
- `CREATOROS_GEMINI_MODEL`
- `CREATOROS_GROQ_MODEL`\n- `CREATOROS_COHERE_MODEL`
- `CREATOROS_OPENROUTER_MODEL`

Optional provider order:
- `CREATOROS_FREE_AI_PROVIDER_ORDER=cloudflare,gemini,groq,cohere,openrouter`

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

## Scope and limitations

This pool handles text/chat inference. It does not generate video, images, 3D assets, or audio. Those require separate model-specific workers and workflows. Kaggle remains the current GPU batch worker. A Colab worker is a separate optional manual batch path and is not a persistent endpoint; Google's free compute is not guaranteed and has variable limits.
