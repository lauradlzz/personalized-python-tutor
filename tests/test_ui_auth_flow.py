"""Offline regression tests for authentication and navigation UI.
Run from the root with: python -m tests.test_ui_auth_flow

The Streamlit renderer and the learning-session backend are mocked.
Authentication uses the real AuthService in a temporary SQLite database.
Browser animation and scrolling still require a manual browser check.
"""
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from tempfile import TemporaryDirectory
from types import ModuleType, SimpleNamespace
from unittest.mock import MagicMock, patch
from uuid import uuid4
import sys

from src.services.auth_service import AuthService, AuthenticationError
from src.ui.presentation import emphasize_objective_title, screen_identity

ROOT = Path(__file__).resolve().parents[1]


def stub_module(name, **attributes):
    module = ModuleType(name)
    module.__dict__.update(attributes)
    return module


def load_app():
    # Keep these tests independent of Ollama, Chroma, LangGraph and even
    # Streamlit. Import the actual app, not copies of its callback functions.
    stubs = {
        "streamlit": stub_module("streamlit"),
        "config": stub_module("config", settings=SimpleNamespace(MEMORY_DB_PATH=None)),
        "src.memory.repository": stub_module("src.memory.repository", SessionRepository=MagicMock()),
        "src.services.session_service": stub_module("src.services.session_service", SessionService=MagicMock()),
        "src.guardrails.recovery": stub_module("src.guardrails.recovery", AssessmentUnavailableError=RuntimeError),
        "src.skills.adaptation": stub_module("src.skills.adaptation", is_objective_mastered=MagicMock()),
        "src.tools.data_loader": stub_module("src.tools.data_loader",
                                           load_learning_objectives=MagicMock(return_value=[]),
                                           load_diagnostic_questions=MagicMock(return_value=[])),
    }
    spec = spec_from_file_location("_ui_app_under_test", ROOT / "app.py")
    app = module_from_spec(spec)
    with patch.dict(sys.modules, stubs):
        spec.loader.exec_module(app)
    return app


class FakeLearningSessions:
    def __init__(self):
        self.sessions = {}

    def create_session(self, name):
        student_id = uuid4().hex
        state = {"profile": SimpleNamespace(student_id=student_id,
                                            diagnostic_completed=False,
                                            current_objective="LOOPS_01"),
                 "status": "awaiting_diagnostic"}
        self.sessions[student_id] = state
        return state

    def get_session(self, student_id):
        return self.sessions[student_id]

    def delete_session(self, student_id):
        del self.sessions[student_id]

    def complete_diagnostic(self, student_id, answers):
        state = self.sessions[student_id]
        state["profile"].diagnostic_completed = True
        state["status"] = "ready_to_learn"
        return state


def fake_ui(state=None):
    ui = MagicMock()
    ui.session_state = state if state is not None else {}
    ui.tabs.return_value = (MagicMock(), MagicMock())
    ui.button.return_value = False
    return ui


def sidebar_buttons(ui):
    return {call.args[0]: call.kwargs for call in ui.button.call_args_list
            if call.kwargs.get("key", "").startswith("nav_")}


def check_signed_in_render(app, service, view, *, locked):
    """Call main with an authenticated token; ensure no login form is rendered."""
    app.st.reset_mock()
    state = app.st.session_state
    with patch.object(app, "AuthService", return_value=service), \
         patch.object(app, "onboarding") as onboarding, \
         patch.object(app, "diagnostic") as diagnostic, \
         patch.object(app, "learning") as learning, \
         patch.object(app, "my_progress") as progress, \
         patch.object(app, "insights") as insights, \
         patch.object(app, "authentication") as login:
        app.main()
        login.assert_not_called()
        selected = {"onboarding": onboarding, "diagnostic": diagnostic,
                    "learning": learning, "progress": progress, "insights": insights}
        for name, renderer in selected.items():
            assert renderer.call_count == int(name == view), name
        assert set(sidebar_buttons(app.st)) == set(app.PAGES)
        assert all(button["disabled"] == locked for button in sidebar_buttons(app.st).values())
        logout = [call for call in app.st.button.call_args_list if call.args[0] == "Log out"]
        assert len(logout) == 1 and logout[0].kwargs["on_click"] == app.logout_account
        assert state.get(app.TOKEN_KEY)
        app.st.rerun.assert_not_called()


def main():
    app = load_app()
    with TemporaryDirectory() as directory:
        sessions = FakeLearningSessions()
        service = AuthService(Path(directory) / "auth.db", sessions)

        app.st = fake_ui()
        app.authentication(service)
        forms = {call.args[0]: call.kwargs for call in app.st.form_submit_button.call_args_list}
        assert forms["Log in"]["on_click"] == app.login_account
        assert forms["Create my account"]["on_click"] == app.signup_account
        assert all("key" in call.kwargs for call in app.st.text_input.call_args_list)
        assert app.st.container.call_args.kwargs["key"] == "authentication_view"
        assert sum(call.args == ("Welcome back!",) for call in app.st.subheader.call_args_list) == 1
        app.st.rerun.assert_not_called()
        print("TEST 1 - STABLE AUTH FORMS AND PRE-RENDER CALLBACKS: PASS")

        # Mismatching passwords never create the account.
        state = app.st.session_state
        state.update(signup_name="Test Learner", signup_username="learner_test",
                     signup_password="test-pass-123", signup_confirmation="different")
        app.signup_account(service)
        assert state["auth_error"] == ("signup", "Passwords do not match.")
        assert not sessions.sessions and app.TOKEN_KEY not in state
        assert state["signup_password"] == state["signup_confirmation"] == ""
        # Successful retry clears all previous widget data and opens onboarding.
        state.update(signup_password="test-pass-123", signup_confirmation="test-pass-123",
                     nav_page="Agent insights", stale_answer="old answer")
        app.signup_account(service)
        token = state[app.TOKEN_KEY]
        assert set(state) == {app.TOKEN_KEY, "_open_sidebar_on_auth"}
        assert len(sessions.sessions) == 1
        account = service.get_account(token)
        assert not account.onboarding_completed
        app.st.rerun.assert_not_called()
        check_signed_in_render(app, service, "onboarding", locked=True)
        assert "_open_sidebar_on_auth" not in state
        print("TEST 2 - SIGNUP, VALIDATION, CLEAN STATE AND VISIBLE ONBOARDING SIDEBAR: PASS")

        service.complete_onboarding(token)
        check_signed_in_render(app, service, "diagnostic", locked=True)
        service.complete_diagnostic(token, {})
        check_signed_in_render(app, service, "learning", locked=False)
        app.select_page("My progress")
        check_signed_in_render(app, service, "progress", locked=False)
        app.select_page("Agent insights")
        check_signed_in_render(app, service, "insights", locked=False)
        print("TEST 3 - DIAGNOSTIC TO LEARNING AND ALL NAVIGATION BUTTONS: PASS")

        app.logout_account(service, token)
        assert not state
        try:
            service.get_account(token)
        except AuthenticationError:
            pass
        else:
            raise AssertionError("Logout must revoke the token")
        state.update(login_username="learner_test", login_password="wrong")
        app.login_account(service)
        assert state["auth_error"][0] == "login" and app.TOKEN_KEY not in state
        assert state["login_password"] == ""
        state["login_password"] = "test-pass-123"
        app.login_account(service)
        new_token = state[app.TOKEN_KEY]
        assert new_token != token
        assert set(state) == {app.TOKEN_KEY, "_open_sidebar_on_auth"}
        check_signed_in_render(app, service, "learning", locked=False)
        assert service.get_account(new_token).student_id == account.student_id
        print("TEST 4 - LOGOUT, INVALID LOGIN AND DIRECT RELOGIN TO SAVED PROGRESS: PASS")

    app.st = fake_ui()
    state = app.st.session_state
    slot = app.st.empty.return_value
    profile = SimpleNamespace(current_objective="LOOPS_01")
    lesson = SimpleNamespace(objective_id="LOOPS_01", explanation="First lesson")
    first = {"profile": profile, "explanation": lesson,
             "exercise": SimpleNamespace(exercise_id="a", objective_id="LOOPS_01")}
    second = {**first, "exercise": SimpleNamespace(exercise_id="b", objective_id="LOOPS_01")}
    first_screen = screen_identity("learning", "Learning", first)
    app.reset_scroll(first_screen, open_sidebar=True)
    assert slot.iframe.call_count == 1
    assert "let shouldOpenSidebar = true;" in slot.iframe.call_args.args[0]
    assert slot.iframe.call_args.kwargs["height"] == 1
    assert slot.iframe.call_args.kwargs["tab_index"] == -1
    app.reset_scroll(screen_identity("learning", "Learning", second))
    assert slot.iframe.call_count == 1
    assert app.st.empty.call_count == 2  # stable slot, even without scroll
    app.reset_scroll(screen_identity("learning", "My progress", second))
    assert slot.iframe.call_count == 2
    assert "let shouldOpenSidebar = false;" in slot.iframe.call_args.args[0]
    assert "streamlit.components" not in (ROOT / "app.py").read_text(encoding="utf-8")
    print("TEST 5 - ST.IFRAME AND SCROLL ONLY ON SCREEN CHANGES: PASS")

    examples = {
        "Understand range()": "Understand **range()**",
        "Use for loops": "Use **for loops**",
        "Use while loops": "Use **while loops**",
        "Use break and continue": "Use **break and continue**",
        "Define and call functions": "Define and call **functions**",
        "Use parameters and arguments": "Use **parameters and arguments**",
        "Understand print() and return": "Understand **print() and return**",
        "Understand variable scope": "Understand **variable scope**",
        "Comparison operators": "**Comparison operators**",
        "If and else": "**If and else**",
        "Elif and branch ordering": "**Elif and branch ordering**",
        "Boolean operators": "**Boolean operators**",
    }
    assert all(emphasize_objective_title(title) == expected
               for title, expected in examples.items())
    app.st = fake_ui()
    app.st.columns.side_effect = lambda count: [MagicMock() for _ in range(count)]
    objectives = [SimpleNamespace(title=title, chapter=chapter) for title, chapter in
                  zip(examples, ["loops"] * 4 + ["functions"] * 4 + ["conditions"] * 4)]
    app.onboarding(MagicMock(), "token", SimpleNamespace(display_name="Test", student_id="student"), objectives)
    rendered = [call.args[0] for call in app.st.markdown.call_args_list]
    assert all(any(line.endswith(expected) for line in rendered) for expected in examples.values())
    css = (ROOT / "src/ui/assets/theme.css").read_text(encoding="utf-8")
    assert '.stApp:has(.st-key-authentication_view) [data-testid="stSidebar"]' in css
    print("TEST 6 - ALL 12 OBJECTIVE TITLES AND SCOPED SIDEBAR CSS: PASS")
    print("Passed: 6/6 test groups (mocked UI; real temporary SQLite authentication).")


if __name__ == "__main__":
    main()
