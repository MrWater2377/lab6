from kvant import *
import dis

print(wrap32(-1))
print(java_div(-7,2))
print(java_div(7,2))
print(java_mod(-7,4))
print(java_mod(-7,-2))

dis.dis(lambda a, b: (a - b) * (a - b))