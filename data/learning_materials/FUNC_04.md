# Understand variable scope

Objective ID: FUNC_04
Chapter: functions

## Learning objective

Distinguish local and global variables.

## Definition

Variable scope determines where a variable name
can be accessed.

Variables assigned inside a function are normally local
to that function.

Global variables are defined at module level.

## Beginner example

```python
def example():
    x = 10
    print(x)

example()
```

The variable x is local to the function.

## Intermediate example

```python
x = 5

def example():
    x = 10
    print(x)

example()
print(x)
```

Output:
10
5

The local assignment does not change the global variable.

## Advanced example

```python
counter = 0

def increment():
    global counter
    counter += 1

increment()
increment()

print(counter)
# 2
```

The global keyword allows assignment to a global name.

Returning values is often preferable to modifying globals.

## Common misconceptions

### local_global

Incorrect belief:
Local and global variables always refer to the same value.

Correction:
Different scopes can contain variables with identical names.

### local_access

Incorrect belief:
Local variables can be accessed directly outside a function.

Correction:
Local variable names are normally accessible only
within their scope.

### global_modification

Incorrect belief:
Assigning to a variable inside a function automatically
modifies a global variable with the same name.

Correction:
The assignment normally creates a local variable
unless the name is declared global or nonlocal.

## Key takeaways

- Local variables belong to a local scope.
- Global variables are defined at module level.
- Local assignments normally do not modify global names.

## Source

https://docs.python.org/3/reference/executionmodel.html