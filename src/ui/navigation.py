"""Pure routing rules; authorization itself belongs to AuthService."""


def route_for(account, state=None):
    if account is None:
        return "authentication"
    if state is None:
        raise ValueError("The authenticated learner session is missing.")
    profile = state["profile"]
    if str(profile.student_id) != str(account.student_id):
        raise ValueError("The learner session does not match the account.")
    if not account.onboarding_completed:
        return "onboarding"
    if not profile.diagnostic_completed:
        return "diagnostic"
    return "learning"
