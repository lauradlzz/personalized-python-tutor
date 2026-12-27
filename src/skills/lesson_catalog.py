"""Reviewed, fixed lesson building blocks; never execute learner/model code."""
from dataclasses import dataclass


@dataclass(frozen=True)
class FocusCard:
    tip: str
    code: str
    output: str
    walkthrough: str


@dataclass(frozen=True)
class Lesson:
    definition: str
    takeaway: str
    focuses: dict[str, FocusCard]


LESSONS = {
    "LOOPS_01": Lesson(
        "range() represents a sequence of integers. In range(start, stop, step), start is included if the sequence is nonempty, stop is excluded, and step is the increment. With one argument, start defaults to 0; step defaults to 1. Step cannot be zero.",
        "Check the starting value, the step and the exclusive stopping boundary. A negative step moves toward smaller values.",
        {
            "range_upper_bound": FocusCard(
                "The stop value is never included, even when the sequence would otherwise reach it.",
                "print(list(range(3, 7)))", "[3, 4, 5, 6]",
                "range(3, 7) produces [3, 4, 5, 6]. The next value would be 7, so iteration stops."),
            "range_start": FocusCard(
                "With one argument, that argument is stop, not start. The default start is zero.",
                "print(list(range(5)))", "[0, 1, 2, 3, 4]",
                "range(5) produces [0, 1, 2, 3, 4]. Zero is the default starting value."),
            "range_step": FocusCard(
                "The step is the difference between successive values, not the number of values to generate.",
                "print(list(range(1, 10, 3)))", "[1, 4, 7]",
                "range(1, 10, 3) produces [1, 4, 7]. Each step adds 3, and 10 is excluded."),
        }),
    "LOOPS_02": Lesson(
        "A for loop iterates over the elements of an iterable. The indented body runs once for each element.",
        "Identify the iterable, follow each iteration, and distinguish code inside the loop from code after it.",
        {
            "for_iteration": FocusCard("A loop over a list gives its elements, not automatically their indices.",
                "for fruit in ['pear', 'plum']:\n    print(fruit)", "pear\nplum",
                "The variable fruit receives each string in turn."),
            "for_indentation": FocusCard("Only the indented body belongs to the loop. A dedented statement runs after the loop.",
                "for n in [2, 5]:\n    print(n)\nprint('Done')", "2\n5\nDone",
                "The first print runs twice; the final print runs once."),
            "for_accumulator": FocusCard("Initialize a running total before the loop, then update it inside the body.",
                "total = 0\nfor n in [2, 6, 8]:\n    total += n\nprint(total)", "16",
                "The successive totals are 2, 8 and 16. The total is not reset between iterations."),
        }),
    "LOOPS_03": Lesson(
        "A while loop checks its condition before each iteration and runs its body only while that condition is true.",
        "Initialize the loop variable, check the condition and update the variable so the loop can finish when intended.",
        {
            "while_infinite": FocusCard("If a condition stays true indefinitely and nothing exits the loop, the loop does not stop. Update the controlling variable when appropriate.",
                "i = 1\nwhile i < 4:\n    print(i)\n    i += 1", "1\n2\n3",
                "After the third iteration, i is 4. The next condition check is false."),
            "while_condition": FocusCard("The condition is checked before the body, even on the first iteration. The body stops running when it becomes false.",
                "i = 2\nwhile i <= 6:\n    print(i)\n    i += 2", "2\n4\n6",
                "The condition is true for 2, 4 and 6, but false for 8."),
            "while_initialization": FocusCard("Set the initial value before evaluating the condition. That value determines whether the first iteration happens.",
                "i = 5\nwhile i < 5:\n    print(i)\n    i += 1\nprint('Done')", "Done",
                "The initial condition is false, so the body never runs."),
        }),
    "LOOPS_04": Lesson(
        "break ends the nearest enclosing loop. continue skips the rest of the current iteration and proceeds to the next iteration or condition check.",
        "Trace which statements run before and after break or continue; in nested loops, break exits only its nearest enclosing loop.",
        {
            "break_continue_confusion": FocusCard("continue skips one iteration; break would terminate the loop instead.",
                "for n in [1, 3, 5]:\n    if n == 3:\n        continue\n    print(n)", "1\n5",
                "The iteration for 3 is skipped, but the iteration for 5 still runs."),
            "break_scope": FocusCard("break exits its nearest enclosing loop, not the entire program or all enclosing loops.",
                "for outer in [1, 2]:\n    for inner in [7, 8]:\n        print(outer, inner)\n        break\nprint('Done')", "1 7\n2 7\nDone",
                "Each inner loop stops after one iteration; the outer loop continues."),
        }),
    "FUNC_01": Lesson(
        "def defines a function with a name, parameters if needed, and an indented body. A function call executes its body.",
        "Defining a function is not calling it. Use parentheses for the call and indent the body correctly.",
        {
            "function_call": FocusCard("Defining a function does not execute its body. The body executes when the function is called.",
                "def announce():\n    print('Ready')\nprint('Before')\nannounce()", "Before\nReady",
                "The definition runs first, then the outer print, then the function call."),
            "function_parentheses": FocusCard("A function name without parentheses refers to the function object; parentheses call it.",
                "def greet():\n    print('Hi')\naction = greet\nprint('Start')\naction()", "Start\nHi",
                "Assigning greet to action does not call it. action() executes the body."),
            "function_indentation": FocusCard("The indented statements after def form the body; dedented statements are outside the function.",
                "def show():\n    print('Inside')\nprint('Outside')\nshow()", "Outside\nInside",
                "The outside print runs first because show has not yet been called."),
        }),
    "FUNC_02": Lesson(
        "Parameters are the names in a function definition. Arguments are the values or expressions supplied in a call. Positional arguments bind in order.",
        "Match supplied arguments to parameters, considering positional order and any defaults or keyword arguments.",
        {
            "parameter_argument": FocusCard("A parameter is a name in the definition; an argument is supplied by the caller.",
                "def double(number):\n    return number * 2\nprint(double(6))", "12",
                "number is the parameter, and 6 is the argument in this call."),
            "argument_order": FocusCard("Positional arguments bind to parameters in their declared order; reversing them can change the result.",
                "def subtract(a, b):\n    return a - b\nprint(subtract(4, 11))", "-7",
                "a receives 4 and b receives 11, so the result is 4 minus 11."),
            "argument_count": FocusCard("Required parameters must receive arguments. An argument count that does not match the signature can raise TypeError; defaults may make some arguments optional.",
                "def add(a, b=2):\n    return a + b\nprint(add(5))\nprint(add(5, 4))", "7\n9",
                "Both calls are valid because b has a default value."),
        }),
    "FUNC_03": Lesson(
        "print() displays a value and returns None. return sends a value to the caller and ends the current function call. Without an explicit return value, a function returns None.",
        "Separate what is displayed from what is returned and stored. Follow every print in execution order.",
        {
            "print_return_confusion": FocusCard("Displaying a value is not the same as returning it to the caller.",
                "def show():\n    print(6)\n    return 9\nresult = show()\nprint(result)", "6\n9",
                "The inner print displays 6, and the outer print displays the returned value 9."),
            "return_execution": FocusCard("Once return executes, later statements in that function call do not run.",
                "def compute():\n    print('Start')\n    return 8\n    print('End')\nprint(compute())", "Start\n8",
                "The first print runs, then return exits the function before the End print."),
            "implicit_none": FocusCard("A function without an explicit return value returns None, even if it prints something.",
                "def show():\n    print(7)\nresult = show()\nprint(result)", "7\nNone",
                "The call displays 7 and returns None, which the final print displays."),
        }),
    "FUNC_04": Lesson(
        "A local name is bound inside a function. Reading a global name is possible when it is not shadowed by a local binding. Assigning to a name inside a function normally creates a local binding unless declared global or nonlocal as appropriate.",
        "Distinguish local and global bindings. A local assignment does not normally rebind a global name of the same spelling.",
        {
            "local_global": FocusCard("A local name and a global name with the same spelling can refer to different values.",
                "x = 4\ndef show():\n    x = 9\n    print(x)\nshow()\nprint(x)", "9\n4",
                "The function prints its local x; outside the function, x is still 4."),
            "local_access": FocusCard("A name defined only inside a function cannot normally be accessed by name outside it. Use a returned value if the caller needs it.",
                "def create():\n    local_value = 13\n    return local_value\nresult = create()\nprint(result)", "13",
                "The caller accesses the returned value through result, not through the local name."),
            "global_modification": FocusCard("Assigning to a name inside a function normally creates a local binding. A global declaration allows rebinding the global name; returning a value is often clearer.",
                "count = 3\ndef update():\n    count = 10\n    return count\nprint(update())\nprint(count)", "10\n3",
                "The local assignment changes the value returned by update, but the global count stays 3."),
        }),
}

# Chapter 3 — Conditional statements. The catalog matches the supplementary data.
LESSONS.update({
    'COND_01': Lesson('Comparisons evaluate to True or False. == tests equality, != inequality, and <, <=, >, >= compare values.', 'Use == for equality, not assignment. Check whether a boundary is included.', {
        'comparison_equality': FocusCard('== checks whether two values are equal; != checks whether they differ.', 'a = 4\nb = 4\nprint(a == b)\nprint(a != b)', 'True\nFalse', 'Both values are 4, so equality is true and inequality is false.'),
        'comparison_boundary': FocusCard('<= and >= include equality; < and > do not.', 'score = 10\nprint(score < 10)\nprint(score <= 10)', 'False\nTrue', 'At the boundary, strict less-than is false while less-than-or-equal is true.'),
    }),
    'COND_02': Lesson('An if statement executes its indented body when the condition is true. An optional else branch runs when the condition is false.', 'Trace the condition, then the matching indented block and the statements after it.', {
        'if_indentation': FocusCard('A dedented statement after an if block runs whether or not its condition is true.', 'total = 5\nif total > 10:\n    total += 4\ntotal += 2\nprint(total)', '7', 'The condition is false, so only the unindented addition of two runs.'),
        'if_else_exclusive': FocusCard('In an if/else pair exactly one branch runs.', 'x = 3\nif x > 2:\n    print(10)\nelse:\n    print(20)', '10', 'The condition is true, so the else branch is skipped.'),
    }),
    'COND_03': Lesson('An if/elif/else chain checks conditions in order and executes only the first matching branch. else is optional.', 'Order conditions deliberately. Place the fallback in else when no preceding condition matches.', {
        'elif_order': FocusCard('When several conditions are true, only the first true branch in an if/elif chain executes.', 'score = 18\nif score >= 15:\n    print(3)\nelif score >= 10:\n    print(2)\nelse:\n    print(1)', '3', 'Both comparisons would be true, but the first branch wins.'),
        'elif_fallback': FocusCard('else runs only when all preceding conditions in the chain are false.', 'x = 9\nif x == 1:\n    print(10)\nelif x == 2:\n    print(20)\nelse:\n    print(30)', '30', 'Neither equality test succeeds, so the fallback executes.'),
    }),
    'COND_04': Lesson('and requires both Boolean operands to be true; or requires at least one; not reverses truth. Parentheses make grouping explicit.', 'Evaluate each comparison, then combine the Boolean results. Use parentheses for clarity.', {
        'boolean_and_or': FocusCard('For Boolean conditions, and is true only when both are true, whereas or is true when at least one is true.', 'x = 4\nprint((x > 0) and (x > 10))\nprint((x > 0) or (x > 10))', 'False\nTrue', 'Only the first comparison is true. The conjunction is false and the disjunction is true.'),
        'boolean_not': FocusCard('not negates a Boolean condition.', 'x = 5\nprint(not (x == 5))\nprint(not (x > 10))', 'False\nTrue', 'The first comparison is true and the second is false. not reverses each.'),
    }),
})
