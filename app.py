"""Authenticated local Streamlit interface for Personalized Python Tutor."""
from pathlib import Path
import logging
import base64
from html import escape
from uuid import uuid4

import streamlit.components.v1 as components

import streamlit as st

from config import settings
from src.memory.repository import SessionRepository
from src.services.session_service import SessionService
from src.services.auth_service import AuthService, AuthenticationError, RegistrationError, MIN_PASSWORD_LENGTH
from src.guardrails.recovery import AssessmentUnavailableError
from src.skills.adaptation import is_objective_mastered
from src.tools.data_loader import load_learning_objectives, load_diagnostic_questions
from src.ui.navigation import route_for
from src.ui.presentation import emphasize_python, progress_bar, answer_card, screen_identity


ROOT = Path(__file__).resolve().parent
# Reuse configured pedagogical database when present. New local prototype default.
LEARNER_DB = Path(getattr(settings, "MEMORY_DB_PATH", None) or ROOT / "data" / "tutor.db")
if not LEARNER_DB.is_absolute():
    LEARNER_DB = ROOT / LEARNER_DB
AUTH_DB = LEARNER_DB.parent / "auth.db"
TOKEN_KEY = "auth_token"
LOGGER = logging.getLogger(__name__)
LEVEL_NAMES = {1: "Beginner", 2: "Intermediate", 3: "Advanced"}
ASSETS = ROOT / "src" / "ui" / "assets"
PAGES = ("Learning", "My progress", "Agent insights")


def apply_theme(authenticated):
    css = (ASSETS / "theme.css").read_text(encoding="utf-8")
    if not authenticated:
        css += """
        [data-testid="stSidebar"], [data-testid="stSidebarCollapsedControl"],
        [data-testid="collapsedControl"], [data-testid="stSidebarCollapseButton"] {
            display: none !important;
        }
        [data-testid="stMainBlockContainer"], .block-container {
            max-width: 820px !important;
            padding-top: 5rem !important;
        }
        """
    st.markdown(f"<style>{css}</style>", unsafe_allow_html=True)


def brand(sidebar=False):
    logo = base64.b64encode((ASSETS / "python.svg").read_bytes()).decode("ascii")
    style = "pt-brand pt-brand--sidebar" if sidebar else "pt-brand"
    st.markdown(
        f'<div class="{style}"><img alt="Python logo" src="data:image/svg+xml;base64,{logo}">'
        '<span>Python Tutor</span></div>',
        unsafe_allow_html=True,
    )
    if not sidebar:
        st.markdown(
            '<div class="pt-tagline"><strong>Your personalized AI learning companion '
            '<span class="pt-sparkle" aria-hidden="true">✦</span></strong>'
            '<p>Lessons and exercises adapt to what you already know.</p></div>',
            unsafe_allow_html=True,
        )


def reset_scroll(screen):
    """Reset the main scroll area only on navigation, not feedback reruns."""
    if st.session_state.get("_last_screen") == screen:
        return
    st.session_state["_last_screen"] = screen
    # Streamlit reruns preserve scrolling; use a same-origin component to reset it.
    # The browser can block parent access; keep the rest of the interface functional.
    components.html(f"<!-- navigation reset {uuid4().hex} -->" + """<script>
    function topOfPage() {
      try {
        const w = window.parent, d = w.document;
        w.scrollTo(0,0);
        for (const selector of ['[data-testid="stMain"]','[data-testid="stAppViewContainer"]','[data-testid="stMainBlockContainer"]','section.main','.main']) {
          d.querySelectorAll(selector).forEach(el => {el.scrollTop=0;});
        }
        if (d.scrollingElement) d.scrollingElement.scrollTop=0;
      } catch (error) { /* component sandbox may block parent access */ }
    }
    topOfPage();
    requestAnimationFrame(topOfPage);
    setTimeout(topOfPage,100); setTimeout(topOfPage,350); setTimeout(topOfPage,600);
    </script>""", height=0)


def select_page(page):
    st.session_state["nav_page"] = page


def navigation(service, token, account, route):
    page = st.session_state.get("nav_page", "Learning")
    if page not in PAGES:
        page = "Learning"
    with st.sidebar:
        brand(sidebar=True)
        st.markdown(
            f'<div class="pt-account"><span>Signed in as</span>'
            f'<strong>{escape(account.display_name)}</strong></div>',
            unsafe_allow_html=True,
        )
        st.divider()
        st.markdown('<div class="pt-kicker">Navigation</div>', unsafe_allow_html=True)
        if route == "learning":
            icons = {"Learning": ":material/menu_book:",
                     "My progress": ":material/bar_chart:",
                     "Agent insights": ":material/insights:"}
            for name in PAGES:
                st.button(name, key=f"nav_{name}", icon=icons[name],
                          type="primary" if name == page else "secondary",
                          use_container_width=True, on_click=select_page, args=(name,))
        else:
            st.markdown("**Getting started**")
            st.caption("Complete the welcome steps and diagnostic to unlock your learning path.")
        st.divider()
        if st.button("Log out", key="logout", icon=":material/logout:", use_container_width=True):
            service.logout(token)
            reset_browser_state()
            st.rerun()
    return page if route == "learning" else ""


def show_bar(label, score, color=None):
    st.markdown(progress_bar(label, score, color), unsafe_allow_html=True)


def show_question(question):
    st.markdown(emphasize_python(question))



def reset_browser_state():
    # Never carry answers, navigation or account state across accounts.
    for key in list(st.session_state.keys()):
        del st.session_state[key]


def set_token(token):
    reset_browser_state()
    st.session_state[TOKEN_KEY] = token
    st.rerun()


def authentication(service):
    brand()
    if st.session_state.pop("auth_expired", False):
        st.warning("Your session is no longer valid. Please log in again.")
    login, signup = st.tabs(["Log in", "Create account"])
    with login:
        st.subheader("Welcome back!")
        with st.form("login_form", clear_on_submit=True):
            username = st.text_input("Username", max_chars=32)
            password = st.text_input("Password", type="password", max_chars=128)
            submitted = st.form_submit_button("Log in", type="primary", use_container_width=True)
        if submitted:
            try:
                token = service.login(username, password)
            except AuthenticationError as error:
                st.error(str(error))
            else:
                set_token(token)
    with signup:
        st.subheader("Start your learning journey")
        with st.form("signup_form", clear_on_submit=True):
            name = st.text_input("First name", max_chars=80)
            username = st.text_input("Choose a username", max_chars=32)
            st.caption("3–32 letters, digits or underscores.")
            password = st.text_input("Create a password", type="password", max_chars=128)
            confirmation = st.text_input("Confirm password", type="password", max_chars=128)
            st.caption(f"Use at least {MIN_PASSWORD_LENGTH} characters. Prefer a longer, unique password.")
            submitted = st.form_submit_button("Create my account", type="primary", use_container_width=True)
        if submitted:
            if password != confirmation:
                st.error("Passwords do not match.")
            else:
                try:
                    service.register(username, name, password)
                    token = service.login(username, password)
                except (AuthenticationError, RegistrationError) as error:
                    st.error(str(error))
                else:
                    set_token(token)
    st.caption("Your learning progress is stored locally.")


def chapter_groups(objectives):
    for chapter, heading in [("loops", "Chapter 1 — Loops"), ("functions", "Chapter 2 — Functions")]:
        yield heading, [o for o in objectives if o.chapter.lower() == chapter]


def onboarding(service, token, account, objectives):
    st.title(f"Welcome, {account.display_name}!")
    st.write("Learn Python at your own pace with a personalized learning path.")
    st.subheader("How it works")
    st.markdown("""1. **Find your starting point:** answer 16 diagnostic questions.
2. **Learn:** read a lesson focused on the concepts you need to strengthen.
3. **Practise:** complete exercises at three difficulty levels and receive feedback.
4. **Progress:** three consecutive correct practice answers validate each level. Your initial diagnostic may already exempt you from an objective.

Your tutor adapts the learning path as you work. Your progress is saved automatically.""")
    st.subheader("What you will learn")
    columns = st.columns(2)
    for col, (heading, items) in zip(columns, chapter_groups(objectives)):
        with col:
            st.markdown(f"**{heading}**")
            for i, objective in enumerate(items, 1):
                st.write(f"{i}. {objective.title}")
    st.info("The diagnostic is not a graded exam. Answer on your own so the tutor can choose a suitable starting point.")
    if st.button("Start my diagnostic", type="primary", key=f"onboarding_{account.student_id}"):
        service.complete_onboarding(token)
        st.rerun()


def diagnostic(service, token, account):
    st.title("Initial diagnostic")
    questions = load_diagnostic_questions()
    st.write(f"Answer all {len(questions)} questions to personalize your learning path.")
    with st.form(f"diagnostic_{account.student_id}"):
        answers = {}
        for i, question in enumerate(questions, 1):
            st.markdown(f"**Question {i} of {len(questions)}**")
            show_question(question.question)
            if question.code_snippet:
                st.code(question.code_snippet, language="python")
            if question.options:
                answer = st.radio("Your answer", question.options, index=None,
                                  key=f"diag_{account.student_id}_{question.exercise_id}")
            else:
                answer = st.text_input("Your answer", key=f"diag_{account.student_id}_{question.exercise_id}")
            if answer is not None and answer.strip():
                answers[question.exercise_id] = answer
            st.divider()
        submitted = st.form_submit_button("Submit diagnostic", type="primary")
    if submitted:
        if len(answers) != len(questions):
            st.warning("Please answer every question before submitting.")
        else:
            service.complete_diagnostic(token, answers)
            st.rerun()


def progress_levels(profile, objective_id):
    record = profile.mastery.get(objective_id)
    if record is None:
        return
    if record.diagnostic_score == 1.0:
        st.success("Already acquired in the diagnostic.")
        return
    columns = st.columns(3)
    for level, col in enumerate(columns, 1):
        item = record.practice_by_level.get(level)
        streak = min(item.consecutive_correct, 3) if item else 0
        validated = bool(item and item.validated)
        with col:
            st.markdown(f"**Level {level}**")
            st.caption(LEVEL_NAMES[level])
            show_bar("Progress", 1.0 if validated else streak / 3, "#25834D" if validated else "#3776AB")
            st.caption("Validated" if validated else f"{streak}/3 consecutive correct")


def diagnostic_summary(profile, objectives):
    records = [profile.mastery.get(o.id) for o in objectives]
    total = sum(r.diagnostic_attempts for r in records if r is not None)
    correct = sum(r.diagnostic_correct_answers for r in records if r is not None)
    st.subheader("Your diagnostic results")
    if total:
        cols = st.columns(2)
        cols[0].metric("Correct answers", f"{correct}/{total}")
        cols[1].metric("Initial score", f"{correct / total:.0%}")
        show_bar("Overall diagnostic score", correct / total)
    st.markdown('<div class="pt-legend"><span><i class="pt-dot" style="background:#25834D"></i>Strong: 80–100%</span><span><i class="pt-dot" style="background:#B87518"></i>Developing: 40–79%</span><span><i class="pt-dot" style="background:#C44747"></i>Needs practice: below 40%</span></div>', unsafe_allow_html=True)
    for col, (heading, items) in zip(st.columns(2), chapter_groups(objectives)):
        with col:
            bars = ''.join(progress_bar(o.title, getattr(profile.mastery.get(o.id), 'diagnostic_score', None)) for o in items)
            st.markdown(f'<div class="pt-card"><h3>{escape(heading)}</h3>{bars}</div>', unsafe_allow_html=True)
    st.caption("These scores show your starting point, not your final level of achievement.")


def exercise_panel(exercise):
    st.subheader(f"Practice — Level {exercise.difficulty}")
    show_question(exercise.question)
    if exercise.code_snippet:
        st.code(exercise.code_snippet, language="python")


def learning(service, token, state, objectives):
    profile = state["profile"]
    status = state.get("status")
    exercise = state.get("exercise")
    assessment = state.get("assessment")
    explanation = state.get("explanation")
    completed = status == "completed"
    titles = {o.id: o.title for o in objectives}
    # Preserve the just-assessed exercise even when adaptation selected another objective.
    showing_feedback = exercise is not None and assessment is not None and assessment.exercise_id == exercise.exercise_id
    display_id = exercise.objective_id if showing_feedback else profile.current_objective
    st.title("Learning")
    if exercise is None:
        diagnostic_summary(profile, objectives)
        st.divider()
    if display_id:
        if display_id.startswith("LOOPS_"):
            st.caption("Chapter 1 — Loops")
        elif display_id.startswith("FUNC_"):
            st.caption("Chapter 2 — Functions")
        st.header(titles.get(display_id, display_id))
        progress_levels(profile, display_id)
    if explanation is not None and explanation.objective_id == display_id:
        with st.container(border=True):
            st.markdown(emphasize_python(explanation.explanation))
            with st.expander("Lesson sources"):
                for source in explanation.sources:
                    st.write(source)
    if showing_feedback:
        exercise_panel(exercise)
        if assessment.score == 1.0:
            st.success(assessment.feedback)
            st.markdown(answer_card("Your answer", assessment.student_answer, True), unsafe_allow_html=True)
        else:
            if assessment.score > 0:
                st.warning(assessment.feedback)
            else:
                st.error(assessment.feedback)
            left, right = st.columns(2)
            with left:
                st.markdown(answer_card("Your answer", assessment.student_answer, False), unsafe_allow_html=True)
            with right:
                st.markdown(answer_card("Correct answer", exercise.expected_answer, True), unsafe_allow_html=True)
        if completed:
            st.success("Congratulations! You have completed the learning path.")
        elif profile.current_objective != exercise.objective_id:
            st.info(f"Next lesson: {titles.get(profile.current_objective, profile.current_objective)}")
    elif status == "awaiting_answer" and exercise is not None:
        exercise_panel(exercise)
        key = f"answer_{profile.student_id}_{exercise.exercise_id}"
        with st.form(f"form_{key}"):
            if exercise.exercise_type == "mcq":
                answer = st.radio("Your answer", exercise.options, index=None, key=key)
            elif exercise.exercise_type == "true_false":
                answer = st.radio("Your answer", ["True", "False"], index=None, key=key)
            else:
                answer = st.text_area("Your answer", key=key,
                                      help="For output on multiple lines, enter each line separately.")
            submitted = st.form_submit_button("Submit answer", type="primary")
        if submitted:
            if not answer or not answer.strip():
                st.warning("Please enter an answer.")
            else:
                try:
                    with st.spinner("Checking your answer..."):
                        service.submit_answer(token, exercise.exercise_id, answer)
                except AssessmentUnavailableError as error:
                    st.error(str(error))
                else:
                    st.rerun()
    if status == "ready_to_learn":
        if not showing_feedback and explanation is None:
            st.info("Your next lesson is ready to be personalized.")
        if st.button("Next exercise" if showing_feedback else "Start learning", type="primary", key=f"prepare_{profile.student_id}"):
            with st.spinner("Preparing your next activity..."):
                service.prepare_activity(token)
            st.rerun()
    if completed and not showing_feedback:
        st.success("All learning objectives are acquired. You can review your progress on the My progress page.")


def my_progress(state, objectives):
    profile = state["profile"]
    st.title("My progress")
    st.markdown('<p class="pt-subtitle">Track what you have learned and see where to focus next.</p>', unsafe_allow_html=True)
    mastered = sum(is_objective_mastered(profile, o.id) for o in objectives)
    total = len(objectives)
    records = [profile.mastery.get(o.id) for o in objectives]
    scores = [r.score for r in records if r is not None and r.score is not None]
    assessed = sum(item.attempts for r in records if r for item in r.practice_by_level.values())
    correct = sum(item.correct_answers for r in records if r for item in r.practice_by_level.values())
    cols = st.columns(3)
    cols[0].metric("Objectives acquired", f"{mastered}/{total}")
    cols[1].metric("Average mastery", f"{sum(scores)/len(scores):.0%}" if scores else "—")
    cols[2].metric("Practice exercises answered", assessed)
    left, right = st.columns([1, 2])
    with left:
        percent = mastered / max(total, 1) * 100
        st.markdown(f'<div class="pt-card"><h3>Learning path</h3><div class="pt-ring" role="img" aria-label="{mastered} of {total} objectives acquired" style="background:conic-gradient(#287A60 {percent:.3f}%,#E6EFE9 0)"><div class="pt-ring-inner"><b>{percent:.0f}%</b><span>acquired</span></div></div><div class="pt-legend"><span><i class="pt-dot" style="background:#287A60"></i>Acquired: {mastered}</span><span><i class="pt-dot" style="background:#E6EFE9"></i>Remaining: {total-mastered}</span></div></div>', unsafe_allow_html=True)
        if assessed:
            show_bar("Fully correct practice answers", correct / assessed, "#8B75B4")
    with right:
        bars = ''
        for heading, items in chapter_groups(objectives):
            bars += progress_bar(heading, sum(is_objective_mastered(profile, o.id) for o in items)/len(items) if items else None, '#287A60')
        st.markdown(f'<div class="pt-card"><h3>Chapter completion</h3>{bars}</div>', unsafe_allow_html=True)
        st.caption("An objective is acquired when its diagnostic or practice validation is complete. Mastery alone is not enough.")
    st.subheader("Mastery by lesson")
    st.markdown('<div class="pt-legend"><span><i class="pt-dot" style="background:#3776AB"></i>Initial diagnostic</span><span><i class="pt-dot" style="background:#287A60"></i>Current mastery</span></div>', unsafe_allow_html=True)
    for col, (heading, items) in zip(st.columns(2), chapter_groups(objectives)):
        with col:
            parts = []
            for o in items:
                r = profile.mastery.get(o.id)
                acquired = is_objective_mastered(profile, o.id)
                label = 'Acquired' if acquired else 'Current lesson' if o.id == profile.current_objective else 'To practise'
                parts.append(f'<div style="font-weight:650;margin-top:1rem">{escape(o.title)}</div><div style="font-size:.84rem;color:#48635A">{label}</div>')
                parts.append(progress_bar("Initial", getattr(r, 'diagnostic_score', None), '#3776AB'))
                parts.append(progress_bar("Current", getattr(r, 'score', None), '#287A60'))
            st.markdown(f'<div class="pt-card"><h3>{escape(heading)}</h3>{"".join(parts)}</div>', unsafe_allow_html=True)
    st.subheader("Practice levels")
    for heading, items in chapter_groups(objectives):
        st.markdown(f"**{heading}**")
        for o in items:
            with st.expander(o.title):
                progress_levels(profile, o.id)


def insights(state):
    st.title("Agent insights")
    st.caption("Technical execution trace for this account only.")
    trace = state.get("trace", [])
    st.metric("Recorded agent steps", len(trace))
    if trace:
        st.json(trace[-20:])
    else:
        st.info("No agent activity yet.")


def main():
    st.set_page_config(page_title="Python Tutor", page_icon="🐍", layout="wide", initial_sidebar_state="expanded")
    token = st.session_state.get(TOKEN_KEY)
    apply_theme(bool(token))
    service = AuthService(AUTH_DB, SessionService(SessionRepository(LEARNER_DB)))
    if not token:
        reset_scroll(screen_identity("authentication"))
        authentication(service)
        return
    try:
        account = service.get_account(token)
        state = service.get_session(token)
        route = route_for(account, state)
        objectives = load_learning_objectives()
        page = navigation(service, token, account, route)
        reset_scroll(screen_identity(route, page, state))
        if route == "onboarding":
            onboarding(service, token, account, objectives)
        elif route == "diagnostic":
            diagnostic(service, token, account)
        else:
            if page == "Learning":
                learning(service, token, state, objectives)
            elif page == "My progress":
                my_progress(state, objectives)
            else:
                insights(state)
    except AuthenticationError:
        reset_browser_state()
        st.session_state["auth_expired"] = True
        st.rerun()
    except (ValueError, RuntimeError) as error:
        # Preserve the saved learner state when a controlled operation fails.
        LOGGER.warning("Learning operation failed: %s", type(error).__name__)
        st.error("This operation could not be completed. Your saved progress remains available.")
        if st.button("Return to learning", key="retry_operation"):
            st.rerun()


if __name__ == "__main__":
    main()
