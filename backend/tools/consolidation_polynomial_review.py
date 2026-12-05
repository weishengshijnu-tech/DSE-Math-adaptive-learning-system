"""Review the remaining identities, expansions and factorisations in 2A."""

import re
import sympy as sp

from .consolidation_math_check import (
    algebraically_equal, answer_variants, assignments, complete_factorization, expression, subparts,
)

IDENTITIES = {
    'en': (set(range(15,21)) | set(range(44,48)) | {50,54,55,*range(57,62)}, {32,57}, {52,53,54,60}),
    'zh-HK': (set(range(44,48)) | {49,50,53,54,55,*range(57,62)}, {32,57}, {51,52,53,54,60}),
}
FACTORS = ({*range(65,73),76,77,78}, {51,52,53,54}, {59,60,61,62,63,68,69})


def is_polynomial_review(chapter, key, language):
    section, number = key
    if section not in {1,2,3}:
        return False
    if chapter == 'MS2A_conex03':
        return number in IDENTITIES[language][section-1]
    if chapter == 'MS2A_conex04':
        return number in FACTORS[section-1] or (language=='zh-HK' and section==2 and 28<=number<=32)
    return False


def polynomial_reference(chapter, key, reference, language, item):
    original = reference
    if chapter == 'MS2A_conex03' and key == (2,32):
        # The worked solution supplies an entry omitted by both brief answer keys.
        reference = r'\(18y^6-8x^4\)'
    elif chapter == 'MS2A_conex03' and key == (2,57):
        reference = r'\((x,y)=(96,1),(24,2),(6,4)\)'
    elif chapter == 'MS2A_conex04' and key == (2,28):
        reference = re.split(r'\n\s*28[.．]', reference,maxsplit=1)[0]
    if reference!=original:
        item.update(original_answer=original,corrected_source_answer=True)
    return reference


def polynomial_source(chapter, key, question, body, language, item):
    original = question
    if chapter == 'MS2A_conex03' and key == (2,57):
        if language=='zh-HK':
            question = question.replace('求x和y的值。',r'列出所有可能的 \((x,y)\) 配對。')
        else:
            question = question.replace('Find x and y.',r'Find all possible pairs \((x,y)\).')
    if chapter == 'MS2A_conex03' and key[0]==1 and key[1] in {44,45,46,47,61}:
        condition = r'設 \(a^2+b^2+c^2>0\)。' if language=='zh-HK' else r'Assume \(a^2+b^2+c^2>0\).'
        question = question + '\n' + condition
    if chapter=='MS2A_conex03' and key[0]==1 and 15<=key[1]<=20:
        intro = '在以下恆等式中，A 和 B 均為常數。求 A 和 B。' if language=='zh-HK' else 'In the following identity, A and B are constants. Find A and B.'
        lhs,rhs = relation_sides(body)
        question = intro + '\n' + math(sp.latex(lhs) + r'\equiv ' + sp.latex(rhs))
    if question!=original:
        item.update(original_question=original,corrected_source_question=True)
    return question


def math(latex):
    return r'\(' + latex + r'\)'


def audit(method,result,matched,working):
    return (method,str(result),bool(matched)),[math(line) for line in working]


def normalize_assignments(text):
    text = re.sub(r'\s*和\s*', ', ', text)
    return assignments(text)


def relation_sides(body):
    return tuple(map(expression, re.split(r'[=≡]',body,maxsplit=1)))


def identity_text(text):
    return re.split(r'[,，]\s*(?:where|其中)', re.sub(r'^(?:If |It is given that\s+|若|已知)\s*', '', text,flags=re.I), maxsplit=1)[0]


def ratios(chosen):
    values = tuple(expression(x) for x in chosen.rstrip('。.').split(':'))
    first = next(x for x in values if x!=0)
    return tuple(x/first for x in values)


def coefficient_review(number, text, reference, options):
    names = 'AB' if (number in range(15,21) or number in {49,58,59,60}) else 'ab' if number==51 else 'abc'
    variables = tuple(sp.Symbol(name,real=True) for name in names)
    x = sp.Symbol('x',real=True)
    left,right = relation_sides(text if number in range(15,21) else identity_text(text))
    equations = sp.Poly(left-right,x).all_coeffs()
    working = [sp.latex(eq)+'=0' for eq in equations]
    ratio_question = number in {44,45,46,47,54,61}
    if ratio_question:
        a,b,c = variables
        if number==54:
            possible = sp.solve(equations,variables,dict=True)
            solution, = [s for s in possible if all(s[v].is_Integer and s[v]>0 for v in variables)]
        else:
            solution, = sp.solve([eq.subs(c,1) for eq in equations],(a,b),dict=True)
            solution[c] = sp.Integer(1)
        expected = tuple(solution[k] / solution[a] for k in variables)
        if options:
            correct = [letter for letter,option in options.items() if ratios(option)==expected]
            matched = correct == [reference]
        else:
            matched = ratios(reference)==expected
        values = tuple(solution[k] for k in variables)
        common = sp.ilcm(*(v.q for v in values))
        ints = [int(v*common) for v in values]
        working.append('a:b:c=' + ':'.join(map(str,ints)))
    else:
        possible = sp.solve(equations,variables,dict=True)
        if number in {51,55}:
            possible = [s for s in possible if all(s[v].is_positive for v in variables)]
        if number==55:
            possible = [s for s in possible if all(s[v].is_Integer for v in variables) and len(set(s.values()))==3]
        expected, = possible
        working.append(r',\quad '.join(sp.latex(v)+'='+sp.latex(expected[v]) for v in variables))
        if number==60:
            a,b = variables
            scalar = expected[a]-2*expected[b]
            working.append('A-2B='+str(scalar))
            matched = [letter for letter,option in options.items() if expression(option.rstrip('。.'))==scalar]==[reference]
        elif options:
            matched = [letter for letter,option in options.items() if normalize_assignments(option)==expected]==[reference]
        else:
            matched = normalize_assignments(reference)==expected
    return audit('coefficient comparison in polynomial identities',expected,matched,working)


def statements(text):
    parts = re.split(r'(?<!\w)(?:III|II|I)[.．]\s*',text)
    return [part.strip().rstrip('。.') for part in parts[1:]]


def claim_audit(test, options, reference, method):
    assert len(test)==3
    positive = {index for index,(truth,_) in zip(('I','II','III'),test) if truth}
    expected = [key for key,value in options.items() if set(re.findall(r'III|II|I',value))==positive]
    return audit(method,', '.join(sorted(positive)),expected==[reference],[label+r':\quad '+line for label,(_,line) in zip(('I','II','III'),test)])


def equality_claims(text, reference, options):
    tests = []
    for claim in statements(text):
        left,right = relation_sides(claim)
        lhs,rhs = sp.expand(left),sp.expand(right)
        tests.append((lhs==rhs,sp.latex(lhs) + ('=' if lhs==rhs else r'\ne ') + sp.latex(rhs)))
    return claim_audit(tests,options,reference,'expansion of each proposed polynomial identity')


def source_agrees(reference, truth):
    return reference.strip().lower().rstrip('。.') in (('agree','yes','同意','是') if truth else ('disagree','no','不同意','否'))


def identities_review(key, text, body, reference, options):
    section,number=key
    if section==1 and (number in {*range(15,21),*range(44,48),49,54,55,*range(58,62)}):
        return coefficient_review(number,body if number in range(15,21) else text,reference,options)
    if key in {(1,57),(3,60)}:
        return equality_claims(text,reference,options)
    if key in {(1,50),(1,53)}:
        if number==50:
            relation = re.split(r'claims that\s+|宣稱\s+',body,maxsplit=1)[1]
            relation = re.split(r'[.。]\s*(?:Do you|你)',relation,maxsplit=1)[0]
        else:
            relation = body
        lhs,rhs = map(sp.expand,relation_sides(relation))
        same = lhs==rhs
        return audit('verification of a polynomial identity by expansion',same,source_agrees(reference,same),
                     [r'\mathrm{LHS}='+sp.latex(lhs),r'\mathrm{RHS}='+sp.latex(rhs)])
    if key==(2,32):
        calculated = sp.expand(expression(body))
        return audit('polynomial expansion by difference of squares',calculated,calculated==expression(reference),[sp.latex(calculated)])
    if key==(2,57):
        expression_text = re.split(r'[,，]\s*(?:where|其中)', re.sub(r'^(?:It is given that|已知)\s*','',body),maxsplit=1)[0]
        left,right = relation_sides(expression_text)
        x,y = sp.symbols('x y',real=True)
        expanded = sp.expand(left)
        assert expanded == 2*x*y**2
        assert right.is_Integer and right>0 and right%2==0
        bound = int(sp.integer_nthroot(right//2,2)[0])
        expected = [(int(right//(2*v*v)),v) for v in range(1,bound+1) if right%(2*v*v)==0]
        provided = [(int(a),int(b)) for a,b in re.findall(r'\((\d+),(\d+)\)',reference)]
        return audit('integer solutions by difference of squares',expected,provided==expected,
                     [sp.latex(expanded)+'='+str(right), 'xy^2='+str(right//2), '(x,y)='+','.join(f'({a},{b})' for a,b in expected)])
    if key==(3,51):
        return coefficient_review(51,body,reference,options)
    if key==(3,52):
        plus,minus = map(int,re.search(r'a\s*\+\s*b\s*=\s*(\d+).*?a\s*[–−-]\s*b\s*=\s*(\d+)',body,re.S).groups())
        result = sp.Rational(plus**2-minus**2,4)
        return audit('difference of squares',result,result==expression(reference),[rf'4ab={plus}^2-{minus}^2',rf'ab={result}'])
    if key==(3,53):
        sum_squares,square_sum = map(int,re.findall(r'=\s*(\d+)',body))
        result = 2*sum_squares-square_sum
        return audit('sum and difference square identities',result,result==expression(reference),[rf'(2x-3y)^2=2({sum_squares})-{square_sum}={result}'])
    if key==(3,54):
        given = int(re.search(r'=\s*(\d+)',body)[1])
        square_sum = given**2+2
        result = square_sum**2-2
        return audit('repeated square identities',result,result==expression(reference),[rf'x^2+x^{{-2}}={given}^2+2={square_sum}',rf'x^4+x^{{-4}}={square_sum}^2-2={result}'])
    raise ValueError(key)


def power_model(value):
    """Expand shifts of a symbolic exponent using a formal base-power variable."""
    z = sp.Symbol('T',real=True)
    def symbolic_power(term):
        return term.is_Pow and term.base.is_Symbol and any(str(s) in {'m','n','k'} for s in term.exp.free_symbols)
    def factor_out(term):
        constant, power = term.exp.as_coeff_Add()
        # In this workbook, 2k occurs with x^k and becomes T squared.
        coefficient, index = power.as_coeff_Mul()
        if not index.is_Symbol or not coefficient.is_Integer:
            raise ValueError('unsupported index')
        return z**coefficient * term.base**constant
    return sp.expand(value.replace(symbolic_power,factor_out))


def factor_target(task):
    target = re.split(r'(?:factorize\s*|因式分解\s*)',task,flags=re.I)[-1]
    return re.split(r'[,，]\s*(?:where|其中)',target,maxsplit=1)[0].strip().rstrip('。.')


def factored_values(body, reference, exponents):
    # Only paragraph-leading markers are tasks. In particular, the Chinese
    # instructions for (b) and (c) refer back to part (a) in the same line.
    split = re.split(r'(?m)^\s*\(([a-h])\)[ \t]*', body)
    models = dict(zip(split[1::2], split[2::2])) if len(split)>1 else {'':body}
    answers = subparts(reference)
    if models.keys()!=answers.keys():
        return None
    working,calculated,checks = [],[],[]
    for label, task in models.items():
        target = expression(factor_target(task))
        calculated.append(sp.factor(target))
        variants = [part for variant in answer_variants(answers[label]) for part in re.split(r'\s+或\s+',variant)]
        for variant in variants:
            result = expression(variant)
            if exponents:
                expected, proposed = power_model(target),power_model(result)
                checks.append(expected==proposed)
            else:
                checks.append(algebraically_equal(target,result) and complete_factorization(variant))
        # Expand the checked factored answer and preserve the workbook's form,
        # including the original symbolic indices.
        work = sp.latex(target) + '=' + sp.latex(expression(variants[0]))
        working.append((rf'\mathrm{{({label})}}\quad ' if label else '')+work)
    return audit('factorization checked by polynomial expansion',calculated,all(checks),working)


def factor_division(target,factor):
    quotient = sp.cancel(target/factor)
    symbols = target.free_symbols | factor.free_symbols
    return quotient.is_polynomial(*symbols) and all(c.is_Integer for c in sp.Poly(quotient,*symbols).coeffs())


def factors_review(key, text, body, reference, options):
    if key in {(1,76),(3,68),(3,69)}:
        return equality_claims(text,reference,options)
    if key in {(1,71),(1,72)}:
        target = re.split(r'(?:factor of\s+|下列何者是\s*)',text)[-1]
        target = expression(re.sub(r'的因式[？?]$|[？?]$','',target.strip()))
        correct = [k for k,v in options.items() if factor_division(target,expression(v.rstrip('。.')))]
        return audit('integer polynomial division',correct,correct==[reference],[sp.latex(target)+'='+sp.latex(sp.factor(target))])
    if key==(1,77):
        target_text = re.split(r'factors of\s+|下列何者是\s*',re.split(r'\bI[.．]',text)[0])[-1]
        target = expression(re.sub(r'的因式[？?]$|[？?]$','',target_text.strip()))
        tests = [(factor_division(target,expression(claim)),sp.latex(sp.cancel(target/expression(claim)))) for claim in statements(text)]
        return claim_audit(tests,options,reference,'factor tests by integer polynomial division')
    if key==(1,78):
        target_text = re.split(r'then\s+|則',text,maxsplit=1)[1].strip().rstrip('=')
        target = expression(target_text)
        expected = power_model(target)
        correct = [k for k,v in options.items() if power_model(expression(v.rstrip('。.')))==expected]
        return audit('factorisation with positive integer indices',correct,correct==[reference],
                     [sp.latex(target)+'='+sp.latex(expression(options[reference].rstrip('。.')))])
    if key==(3,62):
        model = re.split(r'(?:Vincent|。)',re.sub(r'^Consider a polynomial\s*|^考慮多項式\s*','',body,flags=re.I),maxsplit=1)[0].strip().rstrip('.')
        equation = expression(model)
        x, = equation.free_symbols
        roots = sp.solve(equation,x)
        real_roots = tuple(root for root in roots if root.is_real)
        truth = len(real_roots)==4
        return audit('distinct roots of a factorised quadratic in a quadratic expression',real_roots,source_agrees(reference,truth),
                     [sp.latex(sp.factor(equation))+'=0',r'x\in\{'+','.join(map(sp.latex,real_roots))+r'\}'])
    if key==(3,63):
        tests = []
        for claim in statements(text):
            value = expression(claim)
            _,factors = sp.factor_list(value)
            tests.append((sum(multiplicity for _,multiplicity in factors)==2,sp.latex(value)+'='+sp.latex(sp.factor(value))))
        return claim_audit(tests,options,reference,'factorization into pairs of linear factors')
    return factored_values(body,reference,key in {(1,70),(2,54)})
