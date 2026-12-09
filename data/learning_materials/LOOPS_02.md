# Use for loops

Objective ID: LOOPS_02
Chapter: loops

## Learning objective

Iterate over iterable objects and use accumulators.

## Definition

A for loop iterates over the elements of an iterable,
such as a list, string or range.

It is not limited to a fixed number of repetitions.

## Syntax

```python
for element in iterable:
    instruction
```

The indented instructions form the loop body.

## Beginner example

```python
for fruit in ["apple", "banana", "orange"]:
    print(fruit)
```

Each iteration assigns a new element to fruit.

## Intermediate example

```python
total = 0

for number in [1, 2, 3, 4]:
    total += number

print(total)
# 10
```

The accumulator is initialized before the loop.

## Advanced example

```python
numbers = [3, 8, 5, 12, 7]
total = 0

for number in numbers:
    if number % 2 == 0:
        total += number

print(total)
# 20
```

## Common misconceptions

### for_iteration

Incorrect belief:
Iterating over a list automatically gives its indices.

Correction:
A for loop directly provides the elements of the list.

### for_indentation

Incorrect belief:
Instructions outside the indentation belong to the loop.

Correction:
Only the indented instructions belong to the loop body.

### for_accumulator

Incorrect belief:
An accumulator should be reset inside every iteration.

Correction:
Initialize the accumulator before the loop.

## Key takeaways

- A for loop iterates over an iterable.
- Indentation defines the loop body.
- Initialize accumulators before the loop.

## Source

https://docs.python.org/3/tutorial/controlflow.html#for-statements