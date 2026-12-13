class Refused(Exception):
    """A refusal whose explanation has already been written to stdout.

    Most refusals travel to ``pes_cli.main`` as a plain exception, which prints
    "Error: <the gate's own words>" to stderr and returns 1. A few are explained
    at length where they happen, because the person needs more than one line:
    the completion gate names which of the four questions blocked the card and
    what to do next. Printing that twice is noise, and printing it without a
    non-zero exit code is what made scripts unable to tell a refused
    verification from a passed one. This exception carries the second without
    repeating the first.
    """
