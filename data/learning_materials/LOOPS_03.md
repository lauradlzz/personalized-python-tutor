# Use while loops

Objective ID: LOOPS_03
Chapter: loops

## Learning objective

Repeat instructions while a condition remains true.

## Definition

A while loop evaluates a condition before each iteration.

The loop body executes while the condition is true.
If the condition is initially false, the body does not execute.

## Syntax

```python
while condition:
    instruction
```

## Beginner example

```python
i = 0

while i < 3:
    print(i)
    i += 1
```

Output: 0, 1, 2.

## Intermediate example

```python
count = 5

while count > 0:
    print(count)
    count -= 1
```

The loop stops when count reaches 0.

## Advanced example

```python
number = 64
steps = 0

while number > 1:
    number //= 2
    steps += 1

print(steps)
# 6
```

## Common misconceptions

### while_infinite

Incorrect belief:
The loop variable updates automatically.

Correction:
The programmer must update the relevant state
when necessary for the condition to become false.

### while_condition

Incorrect belief:
A while loop normally stops when its condition is true.

Correction:
It continues while the condition is true.

### while_initialization

Incorrect belief:
A variable can be used before it is initialized.

Correction:
Initialize variables before evaluating the condition.

## Key takeaways

- The condition is evaluated before each iteration.
- The loop normally stops when the condition is false.
- Incorrect state updates can cause infinite loops.

## Source

https://docs.python.org/3/reference/compound_stmts.html#the-while-statement