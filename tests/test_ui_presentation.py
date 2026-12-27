"""Run from the root with python -m tests.test_ui_presentation."""
from types import SimpleNamespace
from src.ui.presentation import emphasize_python, progress_bar, score_color, answer_card, screen_identity


def main():
    assert '**`range(6, 10, 1)`**' in emphasize_python('Which list of values does range(6, 10, 1) generate?')
    assert '**`return`**' in emphasize_python('Use return to send back a value.')
    text = 'Use `range()` and **return**.\n\n```python\nprint(range(3))\n```\nhttps://docs.python.org/3/reference/simple_stmts.html#the-return-statement'
    assert emphasize_python(text) == text
    assert emphasize_python(emphasize_python('range(1, 4) and return')) == emphasize_python('range(1, 4) and return')
    print('TEST 1 - PYTHON EMPHASIS AND CODE PRESERVATION: PASS')
    assert score_color(0) == '#C44747' and score_color(.5) == '#B87518' and score_color(1) == '#25834D'
    assert 'width:65.000%' in progress_bar('range()', .65)
    assert 'Not assessed' in progress_bar('Missing', None)
    assert '&lt;script&gt;' in progress_bar('<script>', .5)
    assert 'width:100.000%' in progress_bar('Bounded', 2)
    print('TEST 2 - PROGRESS BARS AND SCORE COLORS: PASS')
    html = answer_card('Your answer', '<script>alert(1)</script>\nNone', False)
    assert 'incorrect' in html and '<script>' not in html and '\nNone' in html
    assert 'correct' in answer_card('Correct answer', '42', True)
    partial = answer_card('Your answer', '<script>alert(1)</script>', False, partial=True)
    assert 'class="pt-answer partial"' in partial and '<script>' not in partial
    assert 'class="pt-answer incorrect"' in answer_card('Your answer', '0', False)
    assert 'class="pt-answer correct"' in answer_card('Your answer', '42', True)
    print('TEST 3 - ANSWER CARDS, PARTIAL CREDIT AND HTML ESCAPING: PASS')
    profile = SimpleNamespace(current_objective='LOOPS_01')
    a = {'profile': profile, 'exercise': SimpleNamespace(objective_id='LOOPS_01',exercise_id='a')}
    b = {**a, 'assessment': object()}
    c = {**a, 'exercise': SimpleNamespace(objective_id='LOOPS_01',exercise_id='b')}
    assert screen_identity('diagnostic') != screen_identity('learning','Learning',a)
    assert screen_identity('learning','Learning',a) == screen_identity('learning','Learning',b)
    assert screen_identity('learning','Learning',a) == screen_identity('learning','Learning',c)
    lesson = SimpleNamespace(objective_id='LOOPS_01', explanation='First lesson')
    same_lesson = {**c, 'explanation': lesson}
    assert screen_identity('learning','Learning',{**a,'explanation': lesson}) == screen_identity('learning','Learning',same_lesson)
    changed_lesson = {**c,'explanation': SimpleNamespace(objective_id='LOOPS_01',explanation='Remediation')}
    assert screen_identity('learning','Learning',same_lesson) != screen_identity('learning','Learning',changed_lesson)
    changed_objective = {**c,'profile':SimpleNamespace(current_objective='LOOPS_02')}
    assert screen_identity('learning','Learning',c) != screen_identity('learning','Learning',changed_objective)
    feedback = {**a,'profile':SimpleNamespace(current_objective='LOOPS_02'),'assessment':SimpleNamespace(exercise_id='a')}
    assert screen_identity('learning','Learning',a) == screen_identity('learning','Learning',feedback)
    assert screen_identity('learning','Learning',a) != screen_identity('learning','My progress',a)
    print('TEST 4 - SCROLL RESET SCREEN IDENTITIES: PASS')
    print('Passed: 4/4 test groups')

if __name__ == '__main__':
    main()
