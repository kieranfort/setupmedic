from devsetup_doctor.explain.models import Rule
from devsetup_doctor.explain.rules import general, node, python

RULES: tuple[Rule, ...] = (*python.RULES, *node.RULES, *general.RULES)
