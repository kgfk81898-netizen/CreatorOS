# Character and world continuity

## Why this exists
A long-form film cannot rely on a repeated text prompt to preserve a character. CreatorOS stores a canonical character description, wardrobe constraints, voice notes, negative constraints and approved reference assets. Shots explicitly declare which characters and references they use.

## Data model
- Character: canonical identity and appearance specification.
- ReferenceAsset: a URI plus view angle, type, character association, approval state and metadata.
- Shot: references the characters and approved visual references used to generate it.
- Continuity report: rule-based preflight that flags missing approved references, invalid character IDs and missing continuity notes.

## Production procedure
1. Create the character bible.
2. Add front, side, three-quarter, full-body and expression references.
3. Review and approve references before paid generation.
4. Attach the relevant character and reference IDs to each shot.
5. Run the continuity report before submitting generation.
6. Generate a small approved test sequence before scaling to a full film.
7. Review output frames for identity drift; rejected shots return to revision.

## Provider-specific controls
- Runway Act-Two supports a character image or video plus a 3–30 second performance reference video for expression and body-motion transfer. Use it where a controlled performance is more important than free-form text-to-video.
- Luma Ray 3.2 supports start/end frames and multi-keyframe image-to-video. Use keyframes to pin important poses and scene transitions.
- These features improve control but do not guarantee identity consistency across an entire feature film. Store approved outputs as references and keep human review in the loop.

## Current implementation boundary
The API currently stores character bibles and reference assets and produces a rule-based preflight report. It does not yet run a vision model to compare generated frames against the character bible. The report explicitly distinguishes metadata checks from visual verification.
