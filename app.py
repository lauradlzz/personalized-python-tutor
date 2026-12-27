"""Authenticated local Streamlit interface for Personalized Python Tutor."""
from pathlib import Path
import logging
import base64
from html import escape
from uuid import uuid4

import streamlit as st

from config import settings
from src.memory.repository import SessionRepository
from src.services.session_service import SessionService
from src.services.auth_service import AuthService, AuthenticationError, RegistrationError, MIN_PASSWORD_LENGTH
from src.guardrails.recovery import AssessmentUnavailableError
from src.skills.adaptation import is_objective_mastered
from src.tools.data_loader import load_learning_objectives, load_diagnostic_questions
from src.ui.navigation import route_for
from src.ui.presentation import emphasize_python, emphasize_objective_title, progress_bar, answer_card, screen_identity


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


def apply_theme():
    # Keep one stable style element. Login-only layout is scoped to the login
    # container in theme.css, rather than hiding sidebar controls globally.
    css = (ASSETS / "theme.css").read_text(encoding="utf-8")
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
            "**Your personalized AI learning companion** :material/smart_toy:\n\n"
            "Lessons and exercises adapt to what you already know."
        )


def reset_scroll(screen, *, open_sidebar=False):
    """Keep the layout stable and scroll only when the screen identity changes."""
    slot = st.empty()  # Reserve the same position even on ordinary widget reruns.
    if st.session_state.get("_last_screen") == screen and not open_sidebar:
        return
    st.session_state["_last_screen"] = screen
    # Only application-authored HTML/JS is passed to the same-origin iframe.
    # A one-pixel, non-focusable iframe avoids a visible component or scrollbar.
    html = f"<!-- navigation reset {uuid4().hex} -->" + """
    <script>
    let shouldOpenSidebar = OPEN_SIDEBAR;
    function openSidebarOnDesktop(w, d) {
      if (!shouldOpenSidebar || !w.matchMedia('(min-width: 769px)').matches) return;
      const sidebar = d.querySelector('[data-testid="stSidebar"]');
      if (sidebar && sidebar.getAttribute('aria-expanded') === 'true') {
        shouldOpenSidebar = false;
        return;
      }
      const controls = d.querySelectorAll(
        'button[data-testid="stExpandSidebarButton"], ' +
        '[data-testid="stSidebarCollapsedControl"] button, ' +
        'button[data-testid="stSidebarCollapsedControl"], ' +
        '[data-testid="collapsedControl"] button, button[data-testid="collapsedControl"]'
      );
      for (const button of controls) {
        if (button.getClientRects().length && w.getComputedStyle(button).visibility !== 'hidden'
            && !button.disabled) {
          shouldOpenSidebar = false;
          button.click();
          break;
        }
      }
    }
    function topOfPage() {
      try {
        const w = window.parent, d = w.document;
        openSidebarOnDesktop(w, d);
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
    </script>"""
    slot.iframe(html.replace("OPEN_SIDEBAR", "true" if open_sidebar else "false"),
                width=1, height=1, tab_index=-1, alt="Navigation scroll reset")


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
        ready = route == "learning"
        icons = {"Learning": ":material/menu_book:",
                 "My progress": ":material/bar_chart:",
                 "Agent insights": ":material/insights:"}
        for name in PAGES:
            st.button(name, key=f"nav_{name}", icon=icons[name],
                      type="primary" if ready and name == page else "secondary",
                      disabled=not ready, use_container_width=True,
                      on_click=select_page, args=(name,))
        if not ready:
            st.caption("Complete the welcome steps and diagnostic to unlock your learning path.")
        st.divider()
        st.button("Log out", key="logout", icon=":material/logout:",
                  use_container_width=True, on_click=logout_account, args=(service, token))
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
    # This runs in a form callback, before the next top-to-bottom render.
    reset_browser_state()
    st.session_state[TOKEN_KEY] = token
    st.session_state["_open_sidebar_on_auth"] = True


def logout_account(service, token):
    service.logout(token)
    reset_browser_state()


def login_account(service):
    """Process the submitted values before Streamlit renders either screen."""
    username = st.session_state.get("login_username", "")
    password = st.session_state.get("login_password", "")
    st.session_state.pop("auth_error", None)
    try:
        token = service.login(username, password)
    except AuthenticationError as error:
        st.session_state["auth_error"] = ("login", str(error))
        st.session_state["login_password"] = ""
    else:
        set_token(token)


def signup_account(service):
    name = st.session_state.get("signup_name", "")
    username = st.session_state.get("signup_username", "")
    password = st.session_state.get("signup_password", "")
    confirmation = st.session_state.get("signup_confirmation", "")
    st.session_state.pop("auth_error", None)
    try:
        if password != confirmation:
            raise RegistrationError("Passwords do not match.")
        service.register(username, name, password)
        token = service.login(username, password)
    except (AuthenticationError, RegistrationError) as error:
        st.session_state["auth_error"] = ("signup", str(error))
        st.session_state["signup_password"] = ""
        st.session_state["signup_confirmation"] = ""
    else:
        set_token(token)


def authentication(service):
    # Separate the logged-out UI from signed-in content and keep the form
    # positions stable. Form callbacks perform authentication before rendering.
    with st.container(key="authentication_view"):
        brand()
        notice = st.empty()
        if st.session_state.pop("auth_expired", False):
            notice.warning("Your session is no longer valid. Please log in again.")
        error = st.session_state.pop("auth_error", None)
        login, signup = st.tabs(["Log in", "Create account"])
        with login:
            st.subheader("Welcome back!")
            with st.form("login_form", clear_on_submit=True):
                st.text_input("Username", max_chars=32, key="login_username")
                st.text_input("Password", type="password", max_chars=128, key="login_password")
                st.form_submit_button("Log in", type="primary", use_container_width=True,
                                      on_click=login_account, args=(service,))
            message = st.empty()
            if error and error[0] == "login":
                message.error(error[1])
        with signup:
            st.subheader("Start your learning journey")
            with st.form("signup_form", clear_on_submit=True):
                st.text_input("First name", max_chars=80, key="signup_name")
                st.text_input("Choose a username", max_chars=32, key="signup_username")
                st.caption("3–32 letters, digits or underscores.")
                st.text_input("Create a password", type="password", max_chars=128, key="signup_password")
                st.text_input("Confirm password", type="password", max_chars=128, key="signup_confirmation")
                st.caption(f"Use at least {MIN_PASSWORD_LENGTH} characters.")
                st.form_submit_button("Create my account", type="primary", use_container_width=True,
                                      on_click=signup_account, args=(service,))
            message = st.empty()
            if error and error[0] == "signup":
                message.error(error[1])


def chapter_groups(objectives):
    for chapter, heading in [("loops", "Chapter 1 — Loops"), ("functions", "Chapter 2 — Functions"), ("conditions", "Chapter 3 — Conditions")]:
        items = [o for o in objectives if o.chapter.lower() == chapter]
        if items:
            yield heading, items


def onboarding(service, token, account, objectives):
    st.title(f"Welcome, {account.display_name}!")
    st.write(
        "Learn Python at your own pace with an AI tutor "
        "that adapts to your level."
    )

    st.subheader("How it works")

    st.markdown(f"""
1. **Find your level**

    Answer {len(load_diagnostic_questions())} questions to help your tutor understand what you already know.

2. **Learn what you need**

    Get personalized lessons and skip topics you already mastered in the initial test.

3. **Practise and improve**

    Work through three levels: Beginner, Intermediate and Advanced. Get **3 correct answers in a row** to pass each level.

4. **Move forward**

    Complete all three levels and reach at least **80% mastery** to finish a topic. Your tutor will then guide you to the next one.
""")

    st.caption("Your progress is automatically saved.")

    st.subheader("What you will learn")

    groups = list(chapter_groups(objectives))
    columns = st.columns(len(groups))

    for col, (heading, items) in zip(columns, groups):
        with col:
            st.markdown(f"**{heading}**")
            for i, objective in enumerate(items, 1):
                st.markdown(
                    f"{i}. {emphasize_objective_title(objective.title)}"
                )

    st.info(
        "**Don't worry about making mistakes!** "
        "This first test is not an exam. Your answers help "
        "your tutor build the right learning path for you."
    )

    if st.button(
        "Start my level test",
        type="primary",
        key=f"onboarding_{account.student_id}"
    ):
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
    for col, (heading, items) in zip(st.columns(len(list(chapter_groups(objectives)))), chapter_groups(objectives)):
        with col:
            bars = ''.join(progress_bar(o.title, getattr(profile.mastery.get(o.id), 'diagnostic_score', None)) for o in items)
            st.markdown(f'<div class="pt-card"><h3>{escape(heading)}</h3>{bars}</div>', unsafe_allow_html=True)
    st.caption("These scores show your starting point, not your final level of achievement.")


def exercise_panel(exercise):
    st.subheader("Concept check — no level credit" if exercise.confirmation else f"Practice — Level {exercise.difficulty}")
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
            st.markdown("### :green[Chapter 1 — Loops]")
        elif display_id.startswith("FUNC_"):
            st.markdown("### :green[Chapter 2 — Functions]")
        elif display_id.startswith("COND_"):
            st.markdown("### :green[Chapter 3 — Conditions]")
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
        if assessment.needs_confirmation:
            st.warning("**Assessment needs confirmation**\n\n" + assessment.feedback)
            if assessment.verification_status == "disputed":
                st.caption(f"Provisional estimate: {assessment.score:.0%} — not counted towards mastery.")
            left, right = st.columns(2)
            with left:
                st.markdown(answer_card("Your answer", assessment.student_answer, False, partial=True), unsafe_allow_html=True)
            with right:
                st.markdown(answer_card("Reference answer", exercise.expected_answer, True), unsafe_allow_html=True)
        elif assessment.score == 1.0:
            st.success(f"**Correct — {assessment.score:.0%}**\n\n{assessment.feedback}")
            st.markdown(answer_card("Your answer", assessment.student_answer, True), unsafe_allow_html=True)
        else:
            partial = assessment.score > 0
            if partial:
                st.warning(f"**Partially correct — {assessment.score:.0%}**\n\n{assessment.feedback}")
            else:
                st.error(f"**Not quite — {assessment.score:.0%}**\n\n{assessment.feedback}")
            left, right = st.columns(2)
            with left:
                st.markdown(answer_card("Your answer", assessment.student_answer, False, partial=partial), unsafe_allow_html=True)
            with right:
                st.markdown(answer_card("Reference answer", exercise.expected_answer, True), unsafe_allow_html=True)
        if exercise.confirmation:
            st.info("This concept check does not add a full-credit answer to your level. "
                    + ("Your practice streak is preserved." if assessment.is_correct else "Your practice streak was reset; mastery is unchanged."))
        elif assessment.minor_error_only:
            st.info("Minor precision error: your practice streak is preserved, without adding a full-credit answer.")
        if completed:
            st.success("Congratulations! You have completed the learning path.")
        elif profile.current_objective != exercise.objective_id:
            st.info(f"Next lesson: {titles.get(profile.current_objective, profile.current_objective)}")
    elif status == "awaiting_answer" and exercise is not None and exercise.exercise_type == "open_question":
        st.info("This exercise was created by an earlier version. Replace it with a new output-based exercise at the same level. Your mastery and practice streak will not change.")
        if st.button("Replace this exercise", type="primary", key=f"replace_{exercise.exercise_id}"):
            with st.spinner("Preparing your new exercise..."):
                service.replace_open_exercise(token, exercise.exercise_id)
            st.rerun()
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
                                      help="Enter the exact output. If there are multiple printed lines, enter each on a separate line. Lists may include spaces after commas.")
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
        label = "Check my understanding" if profile.pending_confirmation_focus else "Next exercise" if showing_feedback else "Start learning"
        if st.button(label, type="primary", key=f"prepare_{profile.student_id}"):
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
    for col, (heading, items) in zip(st.columns(len(list(chapter_groups(objectives)))), chapter_groups(objectives)):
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
    apply_theme()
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
        reset_scroll(screen_identity(route, page, state),
                     open_sidebar=st.session_state.pop("_open_sidebar_on_auth", False))
        with st.container(key="signed_in_view"):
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
