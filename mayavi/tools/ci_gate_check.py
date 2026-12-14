"""Deliberately flawed module used to check that the CI issue gate blocks bad code.

This commit is reverted right after the check.
"""


def same_value(value):
    # Identical expressions on both sides of the operator: always True.
    return value == value


def read_config(path):
    try:
        with open(path) as f:
            return f.read()
    except:
        return None
