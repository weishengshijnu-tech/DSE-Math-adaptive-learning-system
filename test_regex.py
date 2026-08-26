import re

def _compress_latex(text):
    def _compress_match(m):
        return m.group(0).replace(' ', '')
    return re.sub(r'\$\$[^$]+?\$\$|\$[^$]+?\$', _compress_match, text)

# Test with realistic MinerU content
test = r"""Question 1: Calculate ${ \frac { x } { y } }$ if $x = 3$ and $y = 4$.
$$\int _ 0 ^ 1 f ( x ) \, d x$$
The answer is $x ^ { 2 } + y ^ { 2 } = z ^ { 2 }$.
Some text without math.
$$\sum _ { i = 1 } ^ { n } a _ i$$"""

result = _compress_latex(test)
print("=== Before ===")
print(test)
print("\n=== After ===")
print(result)

# Count savings
print(f"\nBefore: {len(test)} chars")
print(f"After:  {len(result)} chars")
print(f"Saved:  {len(test) - len(result)} chars ({100*(len(test)-len(result))/len(test):.1f}%)")
