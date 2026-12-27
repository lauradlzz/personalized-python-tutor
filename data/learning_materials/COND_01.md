# Comparison operators

## Key concept

Comparisons evaluate to True or False. == tests equality, != inequality, and <, <=, >, >= compare values.

## Focus point

== checks whether two values are equal; != checks whether they differ.

```python
a = 4
b = 4
print(a == b)
print(a != b)
```

Output:

```text
True
False
```

Both values are 4, so equality is true and inequality is false.

## Focus point

<= and >= include equality; < and > do not.

```python
score = 10
print(score < 10)
print(score <= 10)
```

Output:

```text
False
True
```

At the boundary, strict less-than is false while less-than-or-equal is true.

## Remember

Use == for equality, not assignment. Check whether a boundary is included.
