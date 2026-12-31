from dataclasses import dataclass

@dataclass(frozen=True)
class AgentRole:
    key: str
    title: str
    responsibility: str

AGENTS = {
    role.key: role for role in [
        AgentRole("showrunner", "Showrunner", "Owns the brief, creative direction and approvals."),
        AgentRole("researcher", "Researcher", "Builds a sourced research pack and flags uncertainty."),
        AgentRole("screenwriter", "Screenwriter", "Creates screenplay drafts and revisions."),
        AgentRole("story_editor", "Story Editor", "Reviews structure, pacing, arcs and dialogue."),
        AgentRole("art_director", "Art Director", "Defines the visual bible and production design."),
        AgentRole("character_designer", "Character Designer", "Creates canonical character specifications."),
        AgentRole("director", "Director", "Breaks scenes into shots and performance intent."),
        AgentRole("storyboard_artist", "Storyboard Artist", "Plans shot composition and scene geography."),
        AgentRole("animation_director", "Animation Director", "Defines motion, staging, timing and acting."),
        AgentRole("production_coordinator", "Production Coordinator", "Schedules work, dependencies and budgets."),
        AgentRole("sound_designer", "Sound Designer", "Plans dialogue, sound effects and music."),
        AgentRole("editor", "Editor", "Assembles approved shots into sequences and cuts."),
        AgentRole("continuity_supervisor", "Continuity Supervisor", "Tracks visual, narrative and temporal continuity."),
        AgentRole("qa_critic", "QA Critic", "Checks outputs against technical and creative acceptance criteria."),
        AgentRole("publisher", "Publisher", "Packages deliverables; publishing requires explicit authorization."),
    ]
}
