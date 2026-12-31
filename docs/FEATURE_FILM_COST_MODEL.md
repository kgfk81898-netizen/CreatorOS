# Feature film cost model

Use this model before submitting paid generation jobs.

Let:
- R = final runtime in seconds
- S = average generated shot duration in seconds
- N = R / S (number of final shots)
- P = provider price per generated second
- A = average number of attempts per accepted shot
- Q = additional generation seconds per shot for previews/variants

Approximate video generation spend:
`N * (S * A + Q) * P`

For a 90-minute film: R=5,400 seconds. With 5-second final shots, N=1,080.
- At $0.05/sec and one take per shot: $270.
- At $0.15/sec and one take per shot: $810.
- At $0.40/sec and one take per shot: $2,160.
At two takes per accepted shot, those subtotals roughly double before other costs.

This is not a quote. Prices, output limits, audio, resolution and provider billing differ by model. Always query the provider's current pricing and estimate the actual planned shots before generation. A production budget must include retries, image generation, voice, music, storage, transcoding, compute and human review.
