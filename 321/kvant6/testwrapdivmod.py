import math

test1 = [(20, 22, 2), (50, 10, 10), (240, 120, 120), (60, 180, 60), (-6, 21, 3)]
test2 = [(13, 120, 125), (40, 79, 111), (96, 143, 239), (129, 103, 231), (-41, 30, -33)]
test3 = [(31, 8, 7936), (16, 2, 64), (16, 8, 4096), (-26, 1, -52), (43, 35, 344)]

def wrap32(x):
    v = x & 0xFFFFFFFF
    return v - 2 ** 32 if v >= 2 ** 31 else v

variants = {
'a&b': lambda a, b: a & b,
'a|b': lambda a, b: a | b,
'a^b': lambda a, b: a ^ b,
'min': min,
'max': max,
'abs(a-b)': lambda a, b: abs(a - b),
'gcd': math.gcd,
'a+b': lambda a, b: a + b,
'a-b': lambda a, b: a - b,
'a*b': lambda a, b: a * b,
'a<<b': lambda a, b: a << b,
'a>>b': lambda a, b: a >> b,
'a<<(b%32)': lambda a, b: a << (b % 32),
}

def show(test):
    print('надо:', [w for a, b, w in test])
    for name, f in variants.items():
        print(f'{name}:', [wrap32(f(a, b)) for a, b, w in test])
    print()

show(test1)
show(test2)
show(test3)