from setupmedic.explain.models import Rule
from setupmedic.explain.rules import general, node, python

RULES: tuple[Rule, ...] = (*python.RULES, *node.RULES, *general.RULES)
