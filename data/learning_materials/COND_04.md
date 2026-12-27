# Boolean operators

## Key concept

and requires both Boolean operands to be true; or requires at least one; not reverses truth. Parentheses make grouping explicit.

## Focus point

For Boolean conditions, and is true only when both are true, whereas or is true when at least one is true.

```python
x = 4
print((x > 0) and (x > 10))
print((x > 0) or (x > 10))
```

Output:

```text
False
True
```

Only the first comparison is true. The conjunction is false and the disjunction is true.

## Focus point

not negates a Boolean condition.

```python
x = 5
print(not (x == 5))
print(not (x > 10))
```

Output:

```text
False
True
```

The first comparison is true and the second is false. not reverses each.

## Remember

Evaluate each comparison, then combine the Boolean results. Use parentheses for clarity.
