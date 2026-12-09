# Understand range()

Objective ID: LOOPS_01
Chapter: loops

## Learning objective

Understand how to generate sequences of integers
using the range() function.

## Definition

The range() function returns an immutable sequence
of integers.

The stop value is always excluded.

## Syntax

```python
range(stop)
range(start, stop)
range(start, stop, step)
```

- start: first value, included.
- stop: stopping boundary, excluded.
- step: difference between consecutive values.

The default start is 0.
The default step is 1.
The step cannot be zero.

## Beginner example

```python
list(range(4))
# [0, 1, 2, 3]
```

## Intermediate example

```python
list(range(2, 10, 3))
# [2, 5, 8]
```

## Advanced example

```python
list(range(10, 0, -2))
# [10, 8, 6, 4, 2]
```

A negative step generates a decreasing sequence.

## Common misconceptions

### range_upper_bound

Incorrect belief:
range(4) includes 4.

Correction:
The stop value is excluded.

### range_start

Incorrect belief:
range(4) starts at 1.

Correction:
The default start is 0.

### range_step

Incorrect belief:
The third argument represents the number of values.

Correction:
The third argument represents the step between values.

## Key takeaways

- The stop value is excluded.
- The default start is 0.
- The default step is 1.
- A negative step allows decreasing sequences.

## Source

https://docs.python.org/3/library/stdtypes.html#ranges