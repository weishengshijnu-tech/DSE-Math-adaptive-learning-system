"""Check workbook answers against models evaluated from the printed givens."""

from dataclasses import dataclass
from decimal import Decimal
from operator import eq, ge, gt, le, lt
import re

import sympy as sp

from .consolidation_math_check import algebraically_equal, expression, round_significant


@dataclass(frozen=True)
class Calculation:
    formula: str
    percent: bool = False
    significant: int = 0
    nearest: str = ''
    signed_words: bool = False
    symbolic: bool = False
    label: str = ''

    def compute(self):
        value = evaluate(self.formula)
        if self.percent:
            value *= 100
        if self.nearest:
            quantum = sp.Rational(self.nearest)
            value = sp.sign(value) * sp.floor(abs(value) / quantum + sp.Rational(1, 2)) * quantum
        if self.significant:
            value = round_significant(value, self.significant)
        return value

    def matches(self, answer):
        if self.label and not any(word.casefold() in answer.casefold() for word in self.label.split('|')):
            return False
        if self.symbolic:
            stripped = answer.replace(r'\$', '').replace(r'\text{(1}', '(1')
            stripped = re.sub(r'([a-zA-Z])\\%', r'(\1/100)', stripped).strip(' 。.')
            return algebraically_equal(expression(stripped, mixed=True), self.compute())
        answer = re.split(r'[,（(]?\s*(?:cor\. to|correct to|準確至|準確到)', answer, maxsplit=1, flags=re.I)[0]
        answer = re.sub(r'\\textsuperscript\{[^{}]+\}', '', answer)
        answer = answer.translate(str.maketrans('−–—', '---')).replace(r'\(', '').replace(r'\)', '')
        if self.percent != bool(re.search(r'\\?%', answer)):
            return False
        numbers = re.findall(r'[+-]?(?:\d+(?:[ \u00a0]\d{3})*(?:\.\d+)?)?(?:\\frac\{\d+\}\{\d+\})|'
                             r'[+-]?\d+(?:[ \u00a0]\d{3})*(?:\.\d+)?', answer)
        if len(numbers) != 1:
            return False
        proposed = expression(numbers[0], mixed=True)
        if self.signed_words and re.search(r'\b(?:decrease[sd]?|loss)\b|減少|虧[蝕損]', answer, re.I):
            proposed = -abs(proposed)
        return proposed == self.compute()

    def working(self):
        suffix = r'\%' if self.percent else ''
        formula = formula_latex(self.formula)
        factor = r'\times100\%' if self.percent else ''
        raw = evaluate(self.formula) * (100 if self.percent else 1)
        computed = self.compute()
        sign = '=' if computed == raw else r'\approx'
        result = decimal_or_latex(computed)
        return rf'\(\left({formula}\right){factor}{sign}{result}{suffix}\)'


@dataclass(frozen=True)
class Comparison:
    left: str
    operator: str
    right: str
    when_true: str = 'yes|agree|同意|是|有|會|能'
    when_false: str = 'no|disagree|不同意|否|不會|沒有|不相同'
    additional: tuple = ()

    def satisfied(self):
        relations = ((self.left, self.operator, self.right), *self.additional)
        return all({'=': eq, '>': gt, '<': lt, '>=': ge, '<=': le}[operator](evaluate(left), evaluate(right))
                   for left, operator, right in relations)

    def matches(self, answer):
        answer = answer.strip(' 。.').casefold()
        aliases = self.when_true if self.satisfied() else self.when_false
        return answer in {label.casefold() for label in aliases.split('|')}

    def compute(self):
        return (self.when_true if self.satisfied() else self.when_false).split('|')[0]

    def working(self):
        lines = []
        for lhs, _, rhs in ((self.left, self.operator, self.right), *self.additional):
            left, right = evaluate(lhs), evaluate(rhs)
            relation = '=' if left == right else '>' if left > right else '<'
            lines.append(rf'\({formula_latex(lhs)} {relation} {formula_latex(rhs)}\)')
        return '\n'.join(lines)


@dataclass(frozen=True)
class Ratio:
    first: str
    second: str

    def compute(self):
        fraction = evaluate(self.first) / evaluate(self.second)
        return fraction.p, fraction.q

    def matches(self, answer):
        proposed = re.fullmatch(r'\s*(\d+)\s*[:：]\s*(\d+)\s*', answer)
        return proposed is not None and tuple(map(int, proposed.groups())) == self.compute()

    def working(self):
        a, b = self.compute()
        return rf'\(({formula_latex(self.first)}):({formula_latex(self.second)}) = {a}:{b}\)'


@dataclass(frozen=True)
class BundleCount:
    budget: int
    price: int
    bundle_size: int
    discount: str

    def cost(self, items):
        bundles, singles = divmod(items, self.bundle_size)
        return bundles * self.bundle_size * self.price * (1 - evaluate(self.discount)) + singles * self.price

    def compute(self):
        items = self.budget // self.price
        while self.cost(items + 1) <= self.budget:
            items += 1
        return items

    def matches(self, answer):
        return Calculation(str(self.compute())).matches(answer)

    def working(self):
        items = self.compute()
        cost, next_cost = (decimal_or_latex(self.cost(n)) for n in (items, items + 1))
        return rf'\({items}\colon {cost}\le {self.budget}< {next_cost}\quad({items + 1})\)'


def evaluate(formula):
    return expression(re.sub(r'(?<!\d)\.(?=\d)', '0.', formula))


def formula_latex(formula):
    rendered = re.sub(r'(?<!\d)\.(?=\d)', '0.', formula).replace('*', r' \times ')
    # The source models use grouped exponents for periods, including expressions
    # with their own parentheses. KaTeX needs the entire exponent in braces.
    for start in reversed([m.end() for m in re.finditer(r'\^(?=\()', rendered)]):
        depth = 0
        for index in range(start, len(rendered)):
            depth += (rendered[index] == '(') - (rendered[index] == ')')
            if depth == 0:
                rendered = rendered[:start] + '{' + rendered[start + 1:index] + '}' + rendered[index + 1:]
                break
    return re.sub(r'\^(\d+)', r'^{\1}', rendered)


def decimal_or_latex(value):
    if value.is_Integer:
        return str(value)
    if value.is_Rational:
        denominator = int(value.q)
        for p in (2, 5):
            while denominator % p == 0:
                denominator //= p
        if denominator == 1 and len(str(value.p)) < 30:
            return format(Decimal(str(sp.N(value, 30))), 'f').rstrip('0').rstrip('.')
    return sp.latex(value)


def values_of(reference):
    parts = re.split(r'\s*(?:\([a-h]\)|\((?:i|ii|iii|iv)\)|[；;，,](?!\d{3}\b))\s*', reference)
    return [part for part in parts if part.strip()]


def percentage_review(model, reference, options, *, method='workbook percentage calculation'):
    if model is None:
        return None
    if not isinstance(model, tuple):
        model = (model,)
    checks = tuple(Calculation(rule) if isinstance(rule, str) else rule for rule in model)
    if options:
        if len(checks) != 1:
            return None
        choices = [letter for letter, text in options.items() if checks[0].matches(text)]
        consistent = choices == [reference]
    else:
        answers = values_of(reference) if len(checks) > 1 else [reference]
        if len(answers) != len(checks):
            return None
        consistent = all(rule.matches(answer) for rule, answer in zip(checks, answers))
    calculated = ', '.join(str(rule.compute()) for rule in checks)
    return (method, calculated, consistent), [rule.working() for rule in checks]
