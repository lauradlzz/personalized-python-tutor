# Use break and continue

Objective ID: LOOPS_04
Chapter: loops

## Learning objective

Control the execution of loops using break and continue.

## Definition

break exits the nearest enclosing loop.

continue skips the remaining instructions of the
current iteration and proceeds to the next iteration.

## Syntax

```python
for element in iterable:
    if condition:
        break
```

```python
for element in iterable:
    if condition:
        continue
```

## Beginner example

```python
for i in range(5):
    if i == 3:
        break
    print(i)
```

Output: 0, 1, 2.

## Intermediate example

```python
for i in range(5):
    if i == 2:
        continue
    print(i)
```

Output: 0, 1, 3, 4.

## Advanced example

```python
numbers = [1, -2, 3, 0, 5]

for number in numbers:
    if number == 0:
        break

    if number < 0:
        continue

    print(number)
```

Output: 1, 3.

## Common misconceptions

### break_continue_confusion

Incorrect belief:
break and continue have the same behavior.

Correction:
break exits the loop.
continue skips the current iteration.

### break_scope

Incorrect belief:
break stops the entire program.

Correction:
break only exits the nearest enclosing loop.

## Key takeaways

- break exits a loop.
- continue skips the remainder of an iteration.
- Neither instruction automatically ends the program.

## Source

https://docs.python.org/3/tutorial/controlflow.html