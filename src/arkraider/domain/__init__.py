"""Domain core: models and rules without any I/O (ADR-0001, REQ-148).

Everything in this package is deterministic. Time is passed in as a parameter
(or through a `Clock`), never read from the system, so all rules can be tested
with plain unit tests (REQ-202).
"""
