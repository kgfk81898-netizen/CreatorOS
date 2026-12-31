# Paid generation approval gate

Every provider submission can incur real charges. CreatorOS therefore requires a shot-level approval before the generation endpoint will submit a paid job.

1. Review the shot prompt, selected character references and provider/model endpoint.
2. Check the provider's current price for the exact model, duration, resolution and reference inputs.
3. Call `POST /projects/{project_id}/shots/{shot_id}/approve-generation` with the estimated USD cost.
4. Only then call `POST /projects/{project_id}/shots/{shot_id}/generate`.

The approval is for the first submission only. The API rejects duplicate submissions when a provider job ID is already stored. Revisions and alternate takes must be represented as new shot attempts with a fresh approval flow.

Current limitation: the estimate is supplied by the client after checking provider pricing; CreatorOS does not yet query model pricing automatically or enforce a project-wide aggregate budget. Do not treat the supplied estimate as a provider quote.
