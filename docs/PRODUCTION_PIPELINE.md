# Feature-film production pipeline

## Canonical hierarchy
Project > Act > Sequence > Scene > Shot > Take > Asset.

- Project: format, runtime, aspect ratio, frame rate, language, visual style and budget.
- Scene: story purpose, characters, location, time, emotional beat and continuity state.
- Shot: framing, lens intent, camera motion, action, dialogue, duration and visual references.
- Take: provider/model, prompt version, seed/settings, cost, status and output.
- Asset: immutable file, checksum, codec/dimensions, rights and provenance.

## Consistency bibles
Maintain a Story Bible (canon, timeline, motivations), Character Bible (turnarounds, proportions, clothing, voice and expressions), Environment Bible (maps, lighting, geography and props), and Continuity Ledger (screen direction, injuries, props, costumes, time and prior-shot state). Every shot request receives the relevant references.

## Quality gates
1. Script: structure, causality, arcs and runtime.
2. Previsualization: geography, coverage and timing.
3. Look development: approved character/environment references.
4. Shot: composition, motion, identity, artifacts and audio.
5. Sequence: pacing, continuity, sound and transitions.
6. Final film: runtime, color, mix, subtitles, credits, export and human approval.

Generate short, reviewable shots and assemble them into sequences. Regenerate only failed shots. Parallelize independent shots; serialize continuity-sensitive decisions and final editorial approval.
