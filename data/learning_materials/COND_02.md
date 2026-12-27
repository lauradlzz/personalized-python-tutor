# If and else

## Key concept

An if statement executes its indented body when the condition is true. An optional else branch runs when the condition is false.

## Focus point

A dedented statement after an if block runs whether or not its condition is true.

```python
total = 5
if total > 10:
    total += 4
total += 2
print(total)
```

Output:

```text
7
```

The condition is false, so only the unindented addition of two runs.

## Focus point

In an if/else pair exactly one branch runs.

```python
x = 3
if x > 2:
    print(10)
else:
    print(20)
```

Output:

```text
10
```

The condition is true, so the else branch is skipped.

## Remember

Trace the condition, then the matching indented block and the statements after it.
