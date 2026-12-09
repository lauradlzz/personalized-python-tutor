"""Run from project root: python -m tests.test_auth_service.
Use --unit-only to run without importing LangGraph / the project backend.
"""
from contextlib import closing
from pathlib import Path
import sqlite3
import sys
from tempfile import TemporaryDirectory
from time import perf_counter
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

from src.services.auth_service import AuthService, AuthenticationError, RegistrationError


class FakeSessions:
    def __init__(self):
        self.states = {}
    def create_session(self, name):
        student_id = str(uuid4())
        self.states[student_id] = {"profile": SimpleNamespace(student_id=student_id, name=name), "status": "awaiting_diagnostic"}
        return self.states[student_id]
    def get_session(self, student_id):
        return self.states[student_id]
    def delete_session(self, student_id):
        del self.states[student_id]
    def complete_diagnostic(self, student_id, answers):
        self.states[student_id]["answers"] = answers
        return self.states[student_id]
    def prepare_activity(self, student_id):
        return self.states[student_id]
    def submit_answer(self, student_id, exercise_id, answer):
        self.states[student_id]["submission"] = (exercise_id, answer)
        return self.states[student_id]


def rejects(error, callback, *args):
    try:
        callback(*args)
    except error:
        return
    raise AssertionError(f"Expected {error.__name__}")


def unit_tests():
    with TemporaryDirectory() as directory:
        path = Path(directory) / "auth.db"
        sessions = FakeSessions()
        service = AuthService(path, sessions)
        password = "Test123!"
        a = service.register("Student_A", "Student A", password)
        b = service.register("student_b", "Student B", password)
        assert a.username == "student_a" and a.student_id != b.student_id
        rejects(RegistrationError, service.register, "STUDENT_A", "Duplicate", password)
        rejects(RegistrationError, service.register, "bad name", "Test", password)
        rejects(RegistrationError, service.register, "short_pw", "Test", "Test123")
        assert len(sessions.states) == 2
        print("TEST 1 - REGISTRATION AND UNIQUE IDENTITIES: PASS")

        with closing(sqlite3.connect(path)) as db:
            rows = db.execute("SELECT password_hash, salt, iterations FROM auth_accounts").fetchall()
        assert len(rows) == 2 and rows[0][0] != rows[1][0] and rows[0][1] != rows[1][1]
        assert all(len(r[0]) == 32 and len(r[1]) == 16 and r[2] == 600_000 for r in rows)
        assert password.encode() not in path.read_bytes()
        print("TEST 2 - SALTED PASSWORD HASHES: PASS")

        ta = service.login("STUDENT_A", password)
        tb = service.login("student_b", password)
        rejects(AuthenticationError, service.login, "student_a", "wrong-password")
        rejects(AuthenticationError, service.login, "unknown_user", password)
        rejects(AuthenticationError, service.login, "student_a' OR 1=1 --", password)
        assert ta != tb and ta.encode() not in path.read_bytes()
        print("TEST 3 - LOGIN AND TOKEN STORAGE: PASS")

        assert service.get_session(ta)["profile"].student_id == a.student_id
        assert service.get_session(tb)["profile"].student_id == b.student_id
        rejects(AuthenticationError, service.get_session, b.student_id)
        rejects(AuthenticationError, service.prepare_activity, "not-a-token")
        rejects(AuthenticationError, service.complete_diagnostic, ta, {})
        assert not service.get_account(ta).onboarding_completed
        service.complete_onboarding(ta)
        service.complete_onboarding(ta)
        assert service.get_account(ta).onboarding_completed
        assert not service.get_account(tb).onboarding_completed
        service.complete_diagnostic(ta, {"Q1": "A"})
        service.submit_answer(ta, "example-exercise", "answer")
        assert "answers" not in service.get_session(tb)
        assert "submission" not in service.get_session(tb)
        print("TEST 4 - TOKEN-BOUND LEARNER ISOLATION: PASS")

        restored = AuthService(path, sessions)
        assert restored.get_account(ta).onboarding_completed
        restored.logout(ta)
        rejects(AuthenticationError, restored.get_session, ta)
        assert restored.get_session(tb)["profile"].student_id == b.student_id
        new_token = restored.login("student_a", password)
        assert restored.get_account(new_token).onboarding_completed
        assert restored.get_session(new_token)["answers"] == {"Q1": "A"}
        print("TEST 5 - LOGOUT, RELOGIN AND ONBOARDING PERSISTENCE: PASS")

        with patch("src.services.auth_service.time.time", return_value=1000):
            expiring = AuthService(path, sessions, ttl_seconds=1)
            token = expiring.login("student_a", password)
            assert expiring.get_account(token).student_id == a.student_id
        with patch("src.services.auth_service.time.time", return_value=1002):
            rejects(AuthenticationError, expiring.get_account, token)
        print("TEST 6 - SESSION EXPIRATION: PASS")


def integration_test():
    from src.memory.repository import SessionRepository
    from src.services.session_service import SessionService
    from src.tools.data_loader import load_diagnostic_questions
    with TemporaryDirectory() as directory:
        root = Path(directory)
        service = AuthService(root / "auth.db", SessionService(SessionRepository(root / "learner.db")))
        a = service.register("alice", "Alice", "Integration-password-A!")
        b = service.register("bob", "Bob", "Integration-password-B!")
        ta = service.login("alice", "Integration-password-A!")
        tb = service.login("bob", "Integration-password-B!")
        service.complete_onboarding(ta)
        assert service.get_session(ta)["status"] == "awaiting_diagnostic"
        assert service.get_session(tb)["profile"].student_id == b.student_id
        # All correct except the first question: ensure the adaptive path starts.
        questions = load_diagnostic_questions()
        answers = {q.exercise_id: q.expected_answer for q in questions}
        first = questions[0]
        answers[first.exercise_id] = next(option for option in first.options if option != first.expected_answer)
        state = service.complete_diagnostic(ta, answers)
        assert state["profile"].student_id == a.student_id
        assert state["profile"].diagnostic_completed
        assert not service.get_session(tb)["profile"].diagnostic_completed
        with patch("src.guardrails.recovery.generate_explanation", side_effect=ConnectionError("Offline integration test")):
            state = service.prepare_activity(ta)
        exercise = state["exercise"]
        state = service.submit_answer(ta, exercise.exercise_id, exercise.expected_answer)
        assert state["assessment"].score == 1.0
        assert service.get_session(tb)["status"] == "awaiting_diagnostic"
        service.logout(ta)
        restored = AuthService(root / "auth.db", SessionService(SessionRepository(root / "learner.db")))
        fresh = restored.login("alice", "Integration-password-A!")
        assert restored.get_account(fresh).onboarding_completed
        assert restored.get_session(fresh)["profile"].diagnostic_completed
        assert restored.get_session(fresh)["assessment"].score == 1.0
        assert not restored.get_account(tb).onboarding_completed
    print("TEST 7 - REAL SESSION SERVICE AND SQLITE INTEGRATION: PASS")


if __name__ == "__main__":
    start = perf_counter()
    unit_tests()
    if "--unit-only" in sys.argv:
        print("\nPassed: 6/6 unit test groups (integration skipped)")
    else:
        integration_test()
        print("\nPassed: 7/7 test groups")
    print(f"Execution time: {perf_counter() - start:.4f} s")
