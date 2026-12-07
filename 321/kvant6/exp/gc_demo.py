import gc
import weakref


class Node:
    def __init__(self, name):
        self.name = name
        self.other = None


gc.disable()

#один узел
a = Node('a')
w = weakref.ref(a)
del a
print('один узел остался?', w() is not None)

#узлы сами на себя
a = Node('a')
b = Node('b')
a.other = b
b.other = a
wa = weakref.ref(a)
del a,b
print('Кольцо осталось?', wa() is not None)

print('gc.collect() освободил:', gc.collect())
print('кольцо после collect осталось?', wa() is not None)