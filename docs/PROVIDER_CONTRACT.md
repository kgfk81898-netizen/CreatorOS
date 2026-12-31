# Provider contract

Every real provider adapter must:
- expose async submit / poll / retrieve operations for long-running generation;
- return provider job IDs and normalized status;
- persist prompt, model/version, seed, settings, cost estimate and asset metadata;
- support cancellation when the provider allows it;
- never retry paid jobs blindly;
- respect project budgets and explicit user approval thresholds;
- preserve license, consent and provenance metadata.

The mock provider is intentionally non-generative. It exercises orchestration without consuming credits. Production adapters will be implemented one at a time after selecting vendors and verifying current API capabilities and costs.
