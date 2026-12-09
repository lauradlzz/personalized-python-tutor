import json
import logging

import streamlit as st
import pandas as pd

from src.services.session_service import SessionService

from src.guardrails.recovery import (
    AssessmentUnavailableError
)

from src.tools.data_loader import (
    load_learning_objectives,
    load_diagnostic_questions
)


# ==========================================
# PAGE CONFIGURATION
# ==========================================

st.set_page_config(
    page_title="Personalized Python Tutor",
    page_icon="🎓",
    layout="wide",
    initial_sidebar_state="expanded"
)

logger = logging.getLogger(__name__)


# ==========================================
# APPLICATION RESOURCES
# ==========================================

@st.cache_resource
def get_service():
    return SessionService()


service = get_service()

objectives = load_learning_objectives()

objective_map = {
    objective.id: objective
    for objective in objectives
}


def objective_title(objective_id):

    if objective_id is None:
        return "No active objective"

    objective = objective_map.get(objective_id)

    if objective is None:
        return objective_id

    return objective.title


# ==========================================
# ERROR HANDLING
# ==========================================

def show_error(error):

    if isinstance(error, AssessmentUnavailableError):

        st.warning(str(error))

    elif isinstance(error, ValueError):

        st.warning(str(error))

    else:

        logger.exception("Application error")

        st.error(
            "An unexpected technical error occurred. "
            "Please try again."
        )


# ==========================================
# SIDEBAR
# ==========================================

st.sidebar.title("🎓 Python Tutor")

st.sidebar.caption(
    "Your personalized learning assistant"
)

st.sidebar.divider()

st.sidebar.subheader("Student profiles")

with st.sidebar.form("create_student"):

    student_name = st.text_input(
        "New student name",
        placeholder="Enter your name",
        max_chars=80
    )

    create_button = st.form_submit_button(
        "Create profile"
    )

if create_button:

    try:

        state = service.create_session(student_name)

        st.session_state["selected_student"] = str(
            state["profile"].student_id
        )

        st.rerun()

    except Exception as error:

        show_error(error)


sessions = service.list_sessions()

session_names = {
    session["student_id"]: session["student_name"]
    for session in sessions
}

student_ids = list(session_names.keys())

if (
    st.session_state.get("selected_student")
    not in student_ids
):

    st.session_state["selected_student"] = None


student_id = st.sidebar.selectbox(
    "Select an existing profile",
    options=student_ids,
    index=None,
    format_func=lambda value: (
        f"{session_names[value]} ({value[:6]})"
    ),
    key="selected_student",
    placeholder="Choose a student"
)


# ==========================================
# WELCOME PAGE
# ==========================================

if student_id is None:

    st.title("Welcome to Personalized Python Tutor")

    st.markdown(
        """
        Learn Python at your own pace with an
        AI-powered personalized learning assistant.

        Start by creating a student profile or
        selecting an existing one.
        """
    )

    col1, col2, col3 = st.columns(3)

    with col1:

        st.subheader("1. Diagnose")

        st.write(
            "Identify your existing knowledge "
            "and learning difficulties."
        )

    with col2:

        st.subheader("2. Learn and practise")

        st.write(
            "Receive personalized explanations "
            "and adaptive exercises."
        )

    with col3:

        st.subheader("3. Improve")

        st.write(
            "Get feedback and track your "
            "progress over time."
        )

    st.info(
        "Create or select a profile "
        "in the sidebar to get started."
    )

    st.stop()


# ==========================================
# LOAD CURRENT SESSION
# ==========================================

state = service.get_session(student_id)

profile = state["profile"]

summary = service.get_session_summary(student_id)


st.sidebar.divider()

st.sidebar.subheader("Navigation")

page = st.sidebar.radio(
    "Go to",
    [
        "Learning",
        "My progress",
        "Agent insights"
    ],
    label_visibility="collapsed"
)

st.sidebar.divider()

st.sidebar.subheader("Current profile")

st.sidebar.write(f"**{profile.name}**")

if profile.diagnostic_completed:

    st.sidebar.write(
        f"Level: {profile.level.capitalize()}"
    )

    st.sidebar.write(
        f"Difficulty: {profile.current_difficulty}/3"
    )

    st.sidebar.caption("Current objective")

    st.sidebar.write(
        objective_title(
            profile.current_objective
        )
    )

    record = profile.mastery.get(
        profile.current_objective
    )

    if record is not None and record.score is not None:

        st.sidebar.progress(record.score)

        st.sidebar.caption(
            f"Current mastery: {record.score:.0%}"
        )

else:

    st.sidebar.caption(
        "Diagnostic not completed"
    )


# ==========================================
# DIAGNOSTIC PAGE
# ==========================================

def render_diagnostic():

    st.title("Initial diagnostic")

    st.markdown(
        """
        Before starting your learning journey,
        answer the following questions.

        This diagnostic helps the tutor identify
        your strengths and areas for improvement.
        """
    )

    questions = load_diagnostic_questions()

    answers = {}

    st.info(
        f"{len(questions)} questions — "
        "Loops and Functions"
    )

    with st.form(f"diagnostic_{student_id}"):

        for index, question in enumerate(
            questions,
            start=1
        ):

            st.markdown(
                f"**Question {index}/{len(questions)}**"
            )

            st.write(question.question)

            if question.code_snippet:

                st.code(
                    question.code_snippet,
                    language="python"
                )

            answer = st.radio(
                "Select your answer",
                options=question.options,
                index=None,
                key=(
                    f"diag_{student_id}_"
                    f"{question.exercise_id}"
                ),
                label_visibility="collapsed"
            )

            answers[question.exercise_id] = answer

            st.divider()

        submitted = st.form_submit_button(
            "Complete diagnostic",
            type="primary"
        )

    if submitted:

        if any(
            answer is None
            for answer in answers.values()
        ):

            st.warning(
                "Please answer every question "
                "before submitting."
            )

            return

        try:

            with st.spinner(
                "Analyzing your Python knowledge..."
            ):

                service.complete_diagnostic(
                    student_id,
                    answers
                )

            st.rerun()

        except Exception as error:

            show_error(error)


# ==========================================
# DIAGNOSTIC SUMMARY
# ==========================================

def render_diagnostic_summary():

    results = state.get(
        "diagnostic_results",
        []
    )

    if not results:

        return

    correct = sum(
        result.is_correct
        for result in results
    )

    st.subheader("Your diagnostic results")

    col1, col2, col3 = st.columns(3)

    col1.metric(
        "Initial level",
        profile.level.capitalize()
    )

    col2.metric(
        "Correct answers",
        f"{correct}/{len(results)}"
    )

    col3.metric(
        "Diagnostic score",
        f"{correct / len(results):.0%}"
    )

    st.info(
        "Your recommended starting objective: "
        + objective_title(
            profile.current_objective
        )
    )


# ==========================================
# CURRENT LEARNING OBJECTIVE
# ==========================================

def render_current_objective():

    objective_id = profile.current_objective

    if objective_id is None:

        return

    objective = objective_map[objective_id]

    st.caption(
        f"Chapter: {objective.chapter.capitalize()}"
    )

    st.header(objective.title)

    st.write(objective.description)

    record = profile.mastery.get(objective_id)

    mastery = (
        record.score
        if record is not None
        else None
    )

    col1, col2 = st.columns(2)

    col1.metric(
        "Current mastery",
        f"{mastery:.0%}"
        if mastery is not None
        else "Not assessed"
    )

    col2.metric(
        "Difficulty",
        f"{profile.current_difficulty}/3"
    )

    if mastery is not None:

        st.progress(mastery)


# ==========================================
# PERSONALIZED EXPLANATION
# ==========================================

def render_explanation():

    explanation = state.get("explanation")

    if explanation is None:

        return

    # Avoid displaying a lesson from an old objective

    if explanation.objective_id != (
        profile.current_objective
    ):

        return

    st.subheader("Personalized lesson")

    if explanation.model_name == "curated_fallback":

        st.info(
            "A curated lesson is being used "
            "to ensure reliable learning content."
        )

    with st.expander(
        "Read the explanation",
        expanded=True
    ):

        st.markdown(
            explanation.explanation
        )

        st.caption(
            "Reference materials: "
            + ", ".join(explanation.sources)
        )


# ==========================================
# EXERCISE
# ==========================================

def render_exercise():

    exercise = state.get("exercise")

    if exercise is None:

        st.error("No active exercise found.")

        return

    st.subheader("Practice exercise")

    st.caption(
        f"Difficulty: {exercise.difficulty}/3"
        f" | Type: {exercise.exercise_type}"
    )

    practice_events = [
        event
        for event in state.get("trace", [])
        if (
            event["node"] == "practise"
            and event["details"].get("exercise_id")
            == exercise.exercise_id
        )
    ]

    if practice_events:

        recovery = practice_events[-1][
            "details"
        ].get("recovery", {})

        if recovery.get("fallback_used"):

            st.info(
                "A curated practice exercise "
                "is currently being used."
            )

    with st.form(
        f"exercise_{student_id}_{exercise.exercise_id}"
    ):

        st.write(exercise.question)

        if exercise.code_snippet:

            st.code(
                exercise.code_snippet,
                language="python"
            )

        if exercise.exercise_type == "mcq":

            answer = st.radio(
                "Choose one answer",
                options=exercise.options,
                index=None
            )

        elif exercise.exercise_type == "true_false":

            answer = st.radio(
                "Choose one answer",
                options=["True", "False"],
                index=None
            )

        elif exercise.exercise_type == "code_output":

            answer = st.text_area(
                "Enter the expected output",
                height=120
            )

        else:

            answer = st.text_area(
                "Write your answer",
                height=150
            )

        submitted = st.form_submit_button(
            "Submit answer",
            type="primary"
        )

    if submitted:

        if answer is None or not answer.strip():

            st.warning(
                "Please provide an answer."
            )

            return

        try:

            with st.spinner(
                "Assessing your answer..."
            ):

                service.submit_answer(
                    student_id,
                    exercise.exercise_id,
                    answer
                )

            st.rerun()

        except Exception as error:

            show_error(error)


# ==========================================
# FEEDBACK AND ADAPTATION
# ==========================================

def render_feedback():

    assessment = state.get("assessment")

    decision = state.get("adaptation")

    exercise = state.get("exercise")

    if assessment is None:

        return

    st.subheader("Your feedback")

    if assessment.score == 1.0:

        st.success("Correct answer!")

    elif assessment.score == 0.5:

        st.warning("Partially correct answer.")

    else:

        st.error(
            "Not quite. Let's review the concept."
        )

    st.markdown(assessment.feedback)

    if exercise is not None:

        with st.expander("View reference answer"):

            st.write("**Question:**")
            st.write(exercise.question)

            st.write("**Your answer:**")
            st.text(assessment.student_answer)

            st.write("**Reference answer:**")
            st.text(exercise.expected_answer)

            st.write("**Explanation:**")
            st.markdown(exercise.explanation)

    if assessment.misconceptions:

        st.markdown("**Identified misconceptions**")

        objective = objective_map.get(
            assessment.objective_id
        )

        for misconception in assessment.misconceptions:

            description = (
                objective.common_mistakes.get(
                    misconception,
                    misconception
                )
                if objective is not None
                else misconception
            )

            st.write(f"- {description}")

    if decision is not None:

        st.divider()

        st.subheader("Learning adaptation")

        col1, col2, col3 = st.columns(3)

        previous = decision.previous_mastery

        delta = (
            f"{(decision.updated_mastery - previous) * 100:+.1f} pts"
            if previous is not None
            else None
        )

        col1.metric(
            "Updated mastery",
            f"{decision.updated_mastery:.0%}",
            delta=delta
        )

        col2.metric(
            "Difficulty",
            f"{decision.updated_difficulty}/3"
        )

        col3.metric(
            "Next action",
            decision.next_action.replace(
                "_",
                " "
            ).capitalize()
        )

        st.info(decision.reason)

        if decision.next_objective is not None:

            st.write(
                "**Next objective:** "
                + objective_title(
                    decision.next_objective
                )
            )


# ==========================================
# PREPARE NEXT ACTIVITY
# ==========================================

def render_prepare_button():

    decision = state.get("adaptation")

    if decision is None:

        label = "Start learning"

    elif decision.next_action == "remediation":

        label = "Review this concept"

    elif decision.next_action == "next_objective":

        label = "Start next objective"

    else:

        label = "Continue practising"

    if st.button(
        label,
        type="primary"
    ):

        try:

            with st.spinner(
                "Preparing your personalized "
                "learning activity..."
            ):

                service.prepare_activity(
                    student_id
                )

            st.rerun()

        except Exception as error:

            show_error(error)


# ==========================================
# LEARNING PAGE
# ==========================================

def render_learning():

    status = state["status"]

    if status == "awaiting_diagnostic":

        render_diagnostic()

        return

    st.title(f"Hello, {profile.name}!")

    if status == "completed":

        st.success(
            "Congratulations! You have mastered "
            "all learning objectives."
        )

        render_feedback()

        st.balloons()

        return

    if status == "ready_to_learn":

        if state.get("assessment") is None:

            render_diagnostic_summary()

            st.divider()

        else:

            render_feedback()

            st.divider()

        render_current_objective()

        render_prepare_button()

    elif status == "awaiting_answer":

        render_current_objective()

        st.divider()

        render_explanation()

        st.divider()

        render_exercise()

    else:

        st.warning(
            f"Unexpected session status: {status}"
        )


# ==========================================
# PROGRESS DASHBOARD
# ==========================================

def render_progress():

    st.title("My progress")

    st.caption(
        "Track your Python learning journey."
    )

    average = summary["average_mastery"]

    mastered = len(
        summary["mastered_objectives"]
    )

    total = summary["total_objectives"]

    completed = summary["exercises_completed"]

    correct = summary["correct_exercises"]

    col1, col2, col3, col4 = st.columns(4)

    col1.metric(
        "Average mastery",
        f"{average:.1%}"
        if average is not None
        else "N/A"
    )

    col2.metric(
        "Mastered objectives",
        f"{mastered}/{total}"
    )

    col3.metric(
        "Exercises completed",
        completed
    )

    col4.metric(
        "Success rate",
        f"{correct / completed:.0%}"
        if completed
        else "N/A"
    )

    st.divider()

    st.subheader("Mastery by learning objective")

    chapters = list(dict.fromkeys(
        objective.chapter
        for objective in objectives
    ))

    for chapter in chapters:

        st.markdown(
            f"### {chapter.capitalize()}"
        )

        for objective in objectives:

            if objective.chapter != chapter:

                continue

            score = summary["mastery_scores"].get(
                objective.id
            )

            col1, col2 = st.columns([4, 1])

            col1.write(objective.title)

            if score is None:

                col2.caption("Not assessed")

            else:

                col2.write(f"**{score:.0%}**")

                st.progress(score)

    st.divider()

    st.subheader("Mastery evolution")

    adaptation_events = [
        event
        for event in state.get("trace", [])
        if event["node"] == "adapt"
    ]

    if adaptation_events:

        selected_objective = st.selectbox(
            "Learning objective",
            options=[
                objective.id
                for objective in objectives
            ],
            format_func=objective_title
        )

        history = []

        for event in adaptation_events:

            details = event["details"]

            # Identify the evaluated objective
            # from the preceding assessment event.

            event_index = state["trace"].index(event)

            previous_events = state["trace"][
                :event_index
            ]

            assessment_event = next(
                (
                    item
                    for item in reversed(previous_events)
                    if item["node"] == "assess"
                ),
                None
            )

            if assessment_event is None:

                continue

            exercise_id = assessment_event[
                "details"
            ].get("exercise_id")

            exercise_event = next(
                (
                    item
                    for item in reversed(previous_events)
                    if (
                        item["node"] == "practise"
                        and item["details"].get(
                            "exercise_id"
                        ) == exercise_id
                    )
                ),
                None
            )

            if exercise_event is None:

                continue

            if exercise_event["details"].get(
                "objective"
            ) != selected_objective:

                continue

            if not history:

                previous_mastery = details.get(
                    "previous_mastery"
                )

                if previous_mastery is not None:

                    history.append(
                        previous_mastery * 100
                    )

            history.append(
                details["updated_mastery"] * 100
            )

        if history:

            chart_data = pd.DataFrame({
                "Step": range(len(history)),
                "Mastery (%)": history
            })

            st.line_chart(
                chart_data.set_index("Step")
            )

        else:

            st.info(
                "No practice history for this "
                "objective yet."
            )

    else:

        st.info(
            "Complete practice exercises to "
            "visualize your mastery evolution."
        )

    st.divider()

    st.subheader("Identified misconceptions")

    rows = []

    for objective in objectives:

        record = profile.mastery.get(objective.id)

        if record is None:

            continue

        for mistake_id, count in (
            record.misconceptions.items()
        ):

            rows.append({
                "Objective": objective.title,
                "Misconception": (
                    objective.common_mistakes.get(
                        mistake_id,
                        mistake_id
                    )
                ),
                "Occurrences": count
            })

    if rows:

        dataframe = pd.DataFrame(rows)

        dataframe = dataframe.sort_values(
            "Occurrences",
            ascending=False
        )

        st.dataframe(
            dataframe,
            hide_index=True
        )

        st.caption(
            "These counts represent historical "
            "mistakes, not necessarily unresolved "
            "misconceptions."
        )

    else:

        st.success(
            "No misconceptions recorded yet."
        )


# ==========================================
# AGENT INSIGHTS
# ==========================================

def render_agent_insights():

    st.title("Agent insights")

    st.caption(
        "Inspect the internal behavior "
        "of the learning agent."
    )

    trace = service.get_trace(student_id)

    if not trace:

        st.info(
            "No execution trace available yet."
        )

        return

    total_duration = sum(
        event.get("duration", 0)
        for event in trace
    )

    fallback_events = 0

    failed_assessments = 0

    for event in trace:

        details = event.get("details", {})

        guardrail = details.get("guardrail", {})

        recovery = details.get("recovery", {})

        if (
            guardrail.get("fallback_used", False)
            or recovery.get("fallback_used", False)
        ):

            fallback_events += 1

        if event["node"] == "assess_failed":

            failed_assessments += 1

    col1, col2, col3, col4 = st.columns(4)

    col1.metric(
        "Recorded events",
        len(trace)
    )

    col2.metric(
        "Cumulative duration",
        f"{total_duration:.2f} s"
    )

    col3.metric(
        "Fallbacks",
        fallback_events
    )

    col4.metric(
        "Assessment failures",
        failed_assessments
    )

    st.divider()

    st.subheader("Execution timeline")

    trace_rows = []

    for index, event in enumerate(
        trace,
        start=1
    ):

        trace_rows.append({
            "Step": index,
            "Node": event["node"],
            "Duration (s)": event.get(
                "duration",
                0
            ),
            "Timestamp": event.get(
                "timestamp",
                ""
            )
        })

    dataframe = pd.DataFrame(trace_rows)

    st.dataframe(
        dataframe,
        hide_index=True
    )

    st.subheader("Execution time by node")

    durations = dataframe.groupby(
        "Node"
    )["Duration (s)"].sum()

    st.bar_chart(durations)

    st.divider()

    st.subheader("Detailed execution traces")

    for index, event in enumerate(
        reversed(trace),
        start=1
    ):

        node = event["node"]

        duration = event.get("duration", 0)

        with st.expander(
            f"{len(trace) - index + 1}. "
            f"{node.upper()} — "
            f"{duration:.4f} s"
        ):

            st.json(event)

    st.download_button(
        "Download execution trace",
        data=json.dumps(
            trace,
            indent=2,
            ensure_ascii=False
        ),
        file_name="agent_trace.json",
        mime="application/json"
    )


# ==========================================
# PAGE ROUTING
# ==========================================

if page == "Learning":

    render_learning()

elif page == "My progress":

    render_progress()

elif page == "Agent insights":

    render_agent_insights()