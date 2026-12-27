# Elif and branch ordering

## Key concept

An if/elif/else chain checks conditions in order and executes only the first matching branch. else is optional.

## Focus point

When several conditions are true, only the first true branch in an if/elif chain executes.

```python
score = 18
if score >= 15:
    print(3)
elif score >= 10:
    print(2)
else:
    print(1)
```

Output:

```text
3
```

Both comparisons would be true, but the first branch wins.

## Focus point

else runs only when all preceding conditions in the chain are false.

```python
x = 9
if x == 1:
    print(10)
elif x == 2:
    print(20)
else:
    print(30)
```

Output:

```text
30
```

Neither equality test succeeds, so the fallback executes.

## Remember

Order conditions deliberately. Place the fallback in else when no preceding condition matches.
