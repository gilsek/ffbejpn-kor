# test_repeat_end.py is a standalone check script (top-level side effects,
# prints OK/FAIL and exits); running it inside pytest pollutes ffbe_battle
# globals for other test modules. Exclude it from pytest collection.
collect_ignore = ['test_repeat_end.py']
