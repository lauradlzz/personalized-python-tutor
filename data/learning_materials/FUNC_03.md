# Understand print() and return

Objective ID: FUNC_03
Chapter: functions

## Learning objective

Distinguish displaying a value from returning a value.

## Definition

print() displays information, usually on the console.

return ends the current function call and sends
a value back to the caller.

print() itself returns None.

A function without an explicit return value returns None.

## Syntax

```python
print(value)
```

```python
def function_name():
    return value
```

## Beginner example

```python
def show_number():
    print(5)

result = show_number()

print(result)
```

Output:
5
None

## Intermediate example

```python
def get_number():
    return 5

result = get_number()

print(result + 2)
# 7
```

## Advanced example

```python
def calculate(x):
    if x < 0:
        return 0

    return x * 2

    print("Unreachable")

print(calculate(4))
# 8
```

The final print statement is never reached.

## Common misconceptions

### print_return_confusion

Incorrect belief:
print() returns the displayed value.

Correction:
print() displays information and returns None.

### return_execution

Incorrect belief:
Instructions after an executed return are executed.

Correction:
return ends the current function call.

### implicit_none

Incorrect belief:
A function without return has no return value at all.

Correction:
Python implicitly returns None.

## Key takeaways

- print() displays information.
- return sends a value to the caller.
- Returned values can be reused.
- Functions without an explicit return value return None.

## Sources

https://docs.python.org/3/library/functions.html#print
https://docs.python.org/3/reference/simple_stmts.html#the-return-statement