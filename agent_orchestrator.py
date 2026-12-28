"""Head Producer planning helpers for the studio's first AI-assisted workflow."""
import json
import re

ROLE_KEYS = (
    "head_producer",
    "research_storyboard",
    "character_designer",
    "modeler_rigger",
    "artist_motion",
    "lighting_render",
    "audio_voice",
    "video_editor",
    "qc_inspector",
)

ROLE_LABELS = {
    "head_producer": "Personal Assistant / Head Producer",
    "research_storyboard": "Research & Storyboard Artist",
    "character_designer": "Character Designer",
    "modeler_rigger": "3D Modeler & Rigger",
    "artist_motion": "3D Artist & Motion Designer",
    "lighting_render": "Lighting & Render Artist",
    "audio_voice": "Audio & Voice Specialist",
    "video_editor": "Video Editor",
    "qc_inspector": "QC Inspector",
}


def build_head_producer_prompt(channel_name, title, synopsis):
    """Build a constrained planning request; it does not claim work was executed."""
    return f"""You are the Head Producer planning one episode for an Indonesian short-form animated story studio.
Create a practical production plan for the episode below. This is planning only: do not claim any video, 3D model, animation, voice track, render, or edit has already been created.

Channel: {channel_name}
Episode title: {title}
Owner brief / synopsis:
{synopsis}

Initial Makeup Story characters are Razza, Tio, and Tania. Keep their identities and relationships consistent with the brief. Do not invent real-person likenesses or imitate real voices. Use only licensed or permission-cleared music, sound effects, images, and other assets. If a capability or source is unavailable, mark it as a dependency or manual step.

Return ONLY valid JSON with this exact shape:
{{
  "episode_logline": "one sentence",
  "creative_direction": "short paragraph in Indonesian",
  "tasks": {{
    "head_producer": "script outline, scene beats, timing and coordination",
    "research_storyboard": "research notes, scene list and shot plan",
    "character_designer": "character continuity and expression/outfit notes",
    "modeler_rigger": "model/rig requirements and dependencies",
    "artist_motion": "animation/motion requirements and dependencies",
    "lighting_render": "camera, lighting and render requirements",
    "audio_voice": "dialogue, voice direction and audio requirements",
    "video_editor": "edit structure, pacing, captions and asset-license checks",
    "qc_inspector": "objective acceptance checklist and failure conditions"
  }},
  "owner_questions": ["only essential unresolved questions; empty array if none"],
  "blocked_capabilities": ["capabilities requiring tools or access not currently verified"]
}}

Write all values in Indonesian. Keep each task concise and actionable. Do not add extra keys."""


def parse_head_producer_plan(text):
    """Parse and validate the model response before it can be saved."""
    raw = (text or "").strip()
    fenced = re.fullmatch(r"```(?:json)?\s*(.*?)\s*```", raw, flags=re.IGNORECASE | re.DOTALL)
    if fenced:
        raw = fenced.group(1)
    try:
        plan = json.loads(raw)
    except (TypeError, json.JSONDecodeError) as exc:
        raise ValueError("Head Producer mengembalikan format yang bukan JSON valid.") from exc
    if not isinstance(plan, dict):
        raise ValueError("Format rencana tidak valid.")
    if not isinstance(plan.get("episode_logline"), str) or not plan["episode_logline"].strip():
        raise ValueError("Logline episode belum tersedia.")
    if not isinstance(plan.get("creative_direction"), str) or not plan["creative_direction"].strip():
        raise ValueError("Arahan kreatif belum tersedia.")
    tasks = plan.get("tasks")
    if not isinstance(tasks, dict) or set(tasks) != set(ROLE_KEYS):
        raise ValueError("Rencana harus memuat tepat sembilan divisi studio.")
    if any(not isinstance(tasks[key], str) or not tasks[key].strip() for key in ROLE_KEYS):
        raise ValueError("Instruksi setiap divisi harus berupa teks yang terisi.")
    for key in ("owner_questions", "blocked_capabilities"):
        if not isinstance(plan.get(key), list) or any(not isinstance(item, str) for item in plan[key]):
            raise ValueError(f"Bagian {key} tidak valid.")
    return plan
