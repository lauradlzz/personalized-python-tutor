# Define and call functions

Objective ID: FUNC_01
Chapter: functions

## Learning objective

Define and execute Python functions.

## Definition

A function is a reusable block of code.

The def keyword defines a function.

The function body normally executes when the function
is called, not when it is defined.

## Syntax

```python
def function_name():
    instruction

function_name()
```

## Beginner example

```python
def hello():
    print("Hello")

hello()
```

## Intermediate example

```python
def show_message():
    print("Welcome")
    print("Learn Python")

show_message()
show_message()
```

The function executes twice because it is called twice.

## Advanced example

```python
def first():
    print("First")

def second():
    first()
    print("Second")

second()
```

Output: First, Second.

## Common misconceptions

### function_call

Incorrect belief:
Defining a function executes its body.

Correction:
The function body executes when the function is called.

### function_parentheses

Incorrect belief:
Writing hello is equivalent to hello().

Correction:
hello refers to the function object.
hello() calls the function.

### function_indentation

Incorrect belief:
Indentation is optional inside a function.

Correction:
Indentation defines the function body.

## Key takeaways

- Use def to define a function.
- Use parentheses to call a function.
- Functions allow code reuse.

## Source

https://docs.python.org/3/tutorial/controlflow.html#defining-functions