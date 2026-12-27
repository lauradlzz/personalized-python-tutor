"""Pure helpers for the presentation layer; no Streamlit or backend dependencies."""
from html import escape
import re

# Leave fenced code, inline code, existing emphasis and URLs unchanged.
PROTECTED = re.compile(r"(```[^\n]*\n.*?```|~~~[^\n]*\n.*?~~~|`[^`\n]+`|\*\*[^*\n]+\*\*|https?://[^\s<>]+)", re.DOTALL)
PYTHON_TERM = re.compile(r"(?<![\w/])(?:range|print|len|list|hello)\([^()\n]*\)|\b(?:range|print|return|break|continue|None|True|False|NameError|TypeError|SyntaxError|IndentationError)\b")


def emphasize_python(text: str) -> str:
    parts = PROTECTED.split(text)
    return ''.join(part if i % 2 else PYTHON_TERM.sub(lambda m: f"**`{m.group(0)}`**", part)
                   for i, part in enumerate(parts))


def emphasize_objective_title(title: str) -> str:
    """Emphasize the concept, keeping the instructional verb unaccented."""
    match = re.match(r"^(Understand|Use|Define and call) (.+)$", title)
    if match:
        return f"{match.group(1)} **{match.group(2)}**"
    return f"**{title}**"


def score_color(score: float) -> str:
    if score >= .8:
        return '#25834D'
    if score >= .4:
        return '#B87518'
    return '#C44747'


def progress_bar(label: str, score: float | None, color: str | None = None) -> str:
    label = escape(label)
    if score is None:
        return f'<div class="pt-progress"><div class="pt-label"><span>{label}</span><b>Not assessed</b></div><div class="pt-track"></div></div>'
    score = min(1., max(0., float(score)))
    percent = f'{score:.0%}'
    color = color if color in ('#25834D', '#B87518', '#C44747', '#3776AB', '#287A60', '#8B75B4') else score_color(score)
    return (f'<div class="pt-progress"><div class="pt-label"><span>{label}</span><b style="color:{color}">{percent}</b></div>'
            f'<div class="pt-track" role="progressbar" aria-label="{label}" aria-valuemin="0" aria-valuemax="100" aria-valuenow="{score*100:.1f}">'
            f'<div class="pt-fill" style="width:{score*100:.3f}%;background:{color}"></div></div></div>')


def answer_card(label: str, value: str, correct: bool, *, partial: bool = False) -> str:
    status = 'correct' if correct else ('partial' if partial else 'incorrect')
    return f'<div class="pt-answer {status}"><strong>{escape(label)}</strong><pre>{escape(str(value))}</pre></div>'


def screen_identity(route: str, page: str = '', state: dict | None = None) -> tuple:
    """Reset only when navigating or the displayed lesson changes."""
    if route != 'learning' or page != 'Learning' or state is None:
        return route, page
    exercise = state.get('exercise')
    assessment = state.get('assessment')
    showing_feedback = (exercise is not None and assessment is not None
                        and getattr(assessment, 'exercise_id', None) == exercise.exercise_id)
    objective = exercise.objective_id if showing_feedback else state['profile'].current_objective
    lesson = state.get('explanation')
    lesson_text = (lesson.explanation if lesson is not None and lesson.objective_id == objective else None)
    return route, page, objective, lesson_text
