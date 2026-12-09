# Use parameters and arguments

Objective ID: FUNC_02
Chapter: functions

## Learning objective

Understand how values are passed to functions.

## Definition

A parameter is a variable declared in a function definition.

An argument is a value supplied when calling the function.

## Syntax

```python
def function_name(parameter):
    instruction

function_name(argument)
```

## Beginner example

```python
def greet(name):
    print("Hello", name)

greet("Alice")
```

name is a parameter.
"Alice" is an argument.

## Intermediate example

```python
def subtract(a, b):
    return a - b

print(subtract(8, 3))
# 5
```

Positional arguments are assigned in order.

## Advanced example

```python
def power(base, exponent=2):
    return base ** exponent

print(power(3))
# 9

print(power(3, 3))
# 27

print(power(base=2, exponent=4))
# 16
```

## Common misconceptions

### parameter_argument

Incorrect belief:
Parameters and arguments are exactly the same.

Correction:
Parameters appear in definitions.
Arguments are supplied during calls.

### argument_order

Incorrect belief:
The order of positional arguments does not matter.

Correction:
Positional arguments are assigned according to their order.

### argument_count

Incorrect belief:
Any number of arguments can be passed to any function.

Correction:
The arguments must satisfy the function signature.

## Key takeaways

- Parameters are declared in function definitions.
- Arguments are supplied during function calls.
- Positional argument order matters.

## Source

https://docs.python.org/3/tutorial/controlflow.html