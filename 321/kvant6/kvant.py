#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
КВАНТ-6 — эмулятор учебной ЭВМ.  Лабораторная работа № 6.

Это ваш рабочий файл. Он уже запускается, но почти ничего не умеет:
в местах, помеченных  TODO, машину предстоит достроить вам.
Порядок работы — по главам задачника (lab6_student.html):

    глава 1  — Reader, load()                  -> python kvant.py info DEMO.kv6
    глава 2  — decode(), disassemble()         -> python kvant.py dis  DEMO.kv6
    глава 3  — wrap32, деление, стек, step()   -> python kvant.py run  DEMO.kv6 --no-limit
    глава 4  — CALL/RET, куча без сборки, PIX  -> экран вашего картриджа
    глава 5  — скрытые команды X1–X3           -> КОД-1
    глава 6  — сборщик мусора                  -> КОД-2 и послание
    глава 7  — (бонус) ускорение               -> python kvant.py bench BENCH.kv6

Проверка себя:   python test_kvant.py        (или  python test_kvant.py 3  — только глава 3)

Всё, что НЕ помечено TODO, — готовые инструменты: командная строка,
сохранение PNG, печать статистики. Их можно не трогать (но читать полезно).
"""

import hashlib
import os
import sys
import time
import math
from dataclasses import dataclass, field
from hmac import digest
import matplotlib
import matplotlib.pyplot as plt

# Чтобы русские буквы нормально печатались в консоли Windows.
try:
    sys.stdout.reconfigure(encoding='utf-8')
    sys.stderr.reconfigure(encoding='utf-8')
except Exception:
    pass


# ════════════════════════════════════════════════════════════════════════
#  Ошибки
# ════════════════════════════════════════════════════════════════════════

class LoadError(Exception):
    """Файл не является исправным картриджем."""


class VMError(Exception):
    """Машина остановилась с ошибкой (деление на ноль, пустой стек и т. п.)."""


# ════════════════════════════════════════════════════════════════════════
#  ГЛАВА 1.  Загрузчик
# ════════════════════════════════════════════════════════════════════════

MAGIC = b'KVNT'


@dataclass
class Cartridge:
    """Всё, что загрузчик достал из файла."""
    owner: str                  # номер студенческого владельца
    kind: int                   # 0 — основной, 1 — бенчмарк, 2 — экзаменационный
    heap: int                   # ёмкость кучи в слотах
    nglobals: int               # сколько глобальных переменных G[...]
    entry: int                  # точка входа — адрес первой команды
    consts: list = field(default_factory=list)   # пул строк
    code: bytes = b''           # секция кода
    version: tuple = (1, 0)


class Reader:
    """Читает байты по порядку, как курсор в тексте.

    r = Reader(b'\\x00\\x2A\\xFF')
    r.u16()  -> 42      (два байта, старший вперёд)
    r.u8()   -> 255
    """

    def __init__(self, data: bytes):
        self.data = data
        self.pos = 0            # где сейчас курсор

    def take(self, n: int) -> bytes:
        """Вернуть следующие n байтов и сдвинуть курсор. Если байтов не хватает — LoadError."""
#n это сколько байтов надо взять
        end = self.pos + n #это число до которого берутся байты
        if end > len(self.data): #если байтов в массиве столько нет ошибка будет
            raise LoadError(
                f'неожиданный конец данных: нужно {n} байт с позиции {self.pos}, '
                f'осталось {len(self.data) - self.pos}')
        chunk = self.data[self.pos:end] #срез с поз. курсора до конца
        self.pos = end #курсор переместился
        return chunk

        #raise NotImplementedError('Глава 1: Reader.take')

#эти методы берут по 1 байту, 2 байтам и 4 байтам и конвертируют в int
    def u8(self) -> int:
        """1 байт без знака (0…255)."""
        return self.take(1)[0]
    #  raise NotImplementedError('Глава 1: Reader.u8')

    def u16(self) -> int:
        """2 байта без знака, big-endian."""
        return int.from_bytes(self.take(2), 'big') #int.from_bytes
        #raise NotImplementedError('Глава 1: Reader.u16')

    def u32(self) -> int:
        """4 байта без знака, big-endian."""
        return int.from_bytes(self.take(4), 'big')
        #raise NotImplementedError('Глава 1: Reader.u32')


def load(data: bytes) -> Cartridge:
    """Разобрать картридж (формат — в главе 1 задачника).

    Проверить: длину, сигнатуру KVNT, SHA-256 (последние 32 байта файла).
    При любой проблеме — raise LoadError('понятное сообщение').
    """

    r = Reader(data)
    if r.take(4) != b'KVNT':
        raise LoadError('неверная сигнатура файла')
    if hashlib.sha256(data[:-32]).digest() != data[-32:]:
        raise LoadError('хэш сумма не сходится')
    version = (r.u8(), r.u8()) # turple с двумя запросами по одному байту
    owner = r.take(r.u8()).decode('utf-8') #берет 1 байт после версии числом, передает его в take и конвертирует вывод take в utf8
    kind = r.u8() #1 байт типа
    heap = r.u16() #емкость кучи
    nglobals = r.u8() # 1 байт количество глобальных
    entry = r.u16() #точка входа
    consts = [r.take(r.u16()).decode('utf-8') for _ in range(r.u16())] #берет 2 байта после точки входа в виде цифры, заполняет список таким количеством
    code = bytes(r.take((r.u32()))) #берет 4 байта после строк в виде цифры, заполняет список таким количеством и потом должно конвертировать его в байты

    return Cartridge(owner, kind, heap, nglobals, entry, consts, code, version)


"""
я думал с теми же названиями работать не будет, или их было бы полезно как нибудь различить, чтобы потом не путаться, но это отдельная функция от обоих классов так что и так содейт
    lOwner='ДЕМО'
    lKind=0
    lHeap=84
    lNglobals=0
    lEntry=0
    lConsts = [1,1,1,1,1,1,1]
    lCode = b''
    lVersion = (1, 0)
    """

   # raise NotImplementedError('Глава 1: load')


# ════════════════════════════════════════════════════════════════════════
#  ГЛАВА 2.  Команды и дизассемблер
# ════════════════════════════════════════════════════════════════════════

# Код операции -> (мнемоника, форма операндов).
# Буквы формы:  i — i32 (4 байта со знаком)   b — u8 (1 байт)
#               w — u16 (номер строки/теста)  a — u16 адрес перехода
# Например, CALL имеет форму 'ab': сначала адрес (2 байта), потом n (1 байт).
OPCODES = {
    0x00: ('NOP', ''),     0x01: ('PUSH', 'i'),  0x02: ('POP', ''),
    0x03: ('DUP', ''),     0x04: ('SWAP', ''),
    0x10: ('ADD', ''),     0x11: ('SUB', ''),    0x12: ('MUL', ''),
    0x13: ('DIV', ''),     0x14: ('MOD', ''),    0x15: ('NEG', ''),
    0x18: ('EQ', ''),      0x19: ('LT', ''),     0x1A: ('GT', ''),   0x1B: ('NOT', ''),
    0x20: ('LOAD', 'b'),   0x21: ('STORE', 'b'), 0x22: ('GLOAD', 'b'), 0x23: ('GSTORE', 'b'),
    0x28: ('JMP', 'a'),    0x29: ('JZ', 'a'),    0x2A: ('JNZ', 'a'),
    0x2B: ('CALL', 'ab'),  0x2C: ('RET', ''),    0x2D: ('HALT', ''),
    0x30: ('NEW', ''),     0x31: ('GETF', ''),   0x32: ('SETF', ''),
    0x33: ('LEN', ''),     0x34: ('MEMINFO', 'b'),
    0x38: ('PRINT', ''),   0x39: ('PRINTC', ''), 0x3A: ('PRINTS', 'w'),
    0x3B: ('PIX', ''),     0x3C: ('ASSERT', 'w'),
    0x40: ('X1', ''),      0x41: ('X2', ''),     0x42: ('X3', ''),
}

OPERAND_SIZE = {'i': 4, 'b': 1, 'w': 2, 'a': 2}


def decode(code: bytes, addr: int):
    """Расшифровать одну команду по адресу pc.

    Вернуть кортеж (мнемоника, [операнды], адрес_следующей_команды)
    или None, если такого кода операции нет в OPCODES.

    decode(bytes([0x01, 0, 0, 0, 42]), 0)  ->  ('PUSH', [42], 5)
    decode(bytes([0x2B, 0, 8, 1]), 0)      ->  ('CALL', [8, 1], 4)
    """

    # raise NotImplementedError('Глава 2: decode')


    # передается код в виде строки байтов и число pc, это порядковый номер команды
    if code[addr] not in OPCODES: #если команды по номеру addr нету среди списка команд, возвращаем None
        return None
    name, form = OPCODES[code[addr]] #берем имя команды и форму, форма это типа i,b,w,a
    addr_next = addr + 1 #команда это один байт всегда операнды после
    args = []
    for t in form: #t будет буквами из формы по очереди
        size = OPERAND_SIZE[t]
        chunk = code[addr_next:addr_next + size]
        args.append(int.from_bytes(chunk, 'big',signed=(t == 'i'))) #написано было знак есть у i, знак это signed (unsigned читаются как я ожидаю, signed читаются подругому)
        #у unsigned диапазон от 0 до 4294 967 295, у signed половина отрицательная, самый левый бит это знак 0 +, 1 -, инвертируем все 0 и 1, прибавляем 1, вспоминаем про знак, так оно считается человеком
        addr_next += size #порядковый номер/адрес двигается вперед, в итоге он доползает до следующей команды
    return name, args, addr_next #имя операнда/команды, список аргументов, порядковый номер/адрес следующей команды


def disassemble(cart: Cartridge) -> str:
    """Листинг всего кода в формате главы 2.

    L_0008:
      0008  LOAD    0
      0010  JZ      L_0019
      006C  PRINTS  0    ; 'ПРИВЕТ, КВАНТ-6!\\n'

    Метки L_XXXX — у адресов, на которые ведут переходы/вызовы, и у точки входа.
    Неизвестный байт печатается как  ??      0x40  и разбор идёт дальше со следующего байта.
    """
    # raise NotImplementedError('Глава 2: disassemble')


    code = cart.code
    addr = 0

    forms = {name: form for name, form in OPCODES.values()}  # мнемоника -> форма
    labels = {cart.entry}


    while addr < len(code):
        res = decode(code, addr)
        if res is None: #обрабатываем code декодом, пока он не кончится, если вернёт none сдвигаемся вперед и идем дальше
            addr += 1
            continue
        name, args, next_addr = res
        for letter, value in zip(forms[name], args): #из за того что у call больше одного аргумента тут нужен цикл, цикл проходится по аргументам, если аргумент типа a, его значение записывается к меткам
            if letter == 'a':
                labels.add(value)
        addr = next_addr



    # проход 2: печать
    lines = []
    addr = 0


    while addr < len(code):
        if addr in labels:# если адрес есть среди меток, отмечаем его, заодно проверяем является ли он точкой входа, если да подпишем чтобы потом ее найти
            lines.append(f'L_{addr:04X}:{'    ; точка входа' if addr == cart.entry else ''}')

        res = decode(code, addr)
        if res is None: #если декоде вернул none пишем где это случилось, ?? и байты, сдвигаемся на 1 и продолжаем
            lines.append(f'  {addr:04X}  {"??":<8}0x{code[addr]:02X}')
            addr+=1
            continue

        name, args, next_addr = res
        args_text = []
        for letter, value in zip(forms[name], args):#это кусок аргументов, также как раньше приходится циклом проходить по аргументам, потому что у call их два, если типа a то пишем в виде байтов, если другого типа просто стринг
            args_text.append(f'L_{value:04X}' if letter == 'a' else str(value))


        line = f'  {addr:04X}  {name:<8}{", ".join(args_text)}' #собираем строку из адреса, названия команды и куска с аргументами
        if name == 'PRINTS' and args[0] < len(cart.consts): #если команда prints то надо написать коммментарий с repr
            line += f'    ; {cart.consts[args[0]]!r}'  # repr() строки в комментарий
        lines.append(line) #записываем линию в список всех линий
        addr = next_addr

    return '\n'.join(lines)








# ════════════════════════════════════════════════════════════════════════
#  ГЛАВА 3.  32-битная арифметика «как в Java»
# ════════════════════════════════════════════════════════════════════════

def wrap32(x: int) -> int:
    v = x & 0xFFFFFFFF    #переполнятель, x & 0xFFFFFFFF оставляет только последние 8 байт, последние если читать с лева на право
    return v - 2**32 if v >= 2**31 else v



def java_div(a: int, b: int) -> int: #джавовое деление, просто деление с переполнятелем и еще если число должно будет получиться отрицательным поделится в сторону к нулю
    if b == 0:
        raise VMError('деление на ноль')
    return wrap32(abs(a) // abs(b)) if (a < 0) == (b < 0) else wrap32(0 - (abs(a) // abs(b)))



def java_mod(a: int, b: int) -> int:
    return wrap32(a-b*java_div(a, b))



# ════════════════════════════════════════════════════════════════════════
#  ГЛАВА 5.  Скрытые команды
# ════════════════════════════════════════════════════════════════════════
# Каждая скрытая команда — функция f(a, b) -> int, результат в 32 битах.
# Когда разгадаете команду, допишите её сюда, например:
#
#     def x1(a, b):
#         return wrap32(...)
#
#     HIDDEN = {'X1': x1}
#
# Пока команды нет в словаре, машина честно останавливается на ней
# с ошибкой «неизвестная команда 0x40».
def x1(a,b):
    return wrap32(math.gcd(a, b))

def x2(a,b):
    return wrap32(a|b)

def x3(a,b):
    return wrap32(a<<(b % 32))

HIDDEN = {'X1': x1, 'X2': x2, 'X3': x3}
# ════════════════════════════════════════════════════════════════════════
#  ГЛАВЫ 4 и 6.  Куча и сборщик мусора
# ════════════════════════════════════════════════════════════════════════

class HeapObject:
    """Массив в куче «Кванта». Ссылка на него — это сам объект Python."""
    __slots__ = ('items', 'alive', 'marked')

    def __init__(self, n: int, fill=0):
        self.items = [fill] * n     # элементы: числа или ссылки (HeapObject)
        self.alive = True           # False — объект освобождён сборщиком
        self.marked = False         # пометка для сборщика (глава 6)

    def __repr__(self):
        return f'<объект[{len(self.items)}]{"" if self.alive else " освобождён"}>'


class Heap:
    """Учёт памяти. Объект из n элементов занимает n + 1 слот."""

    def __init__(self, capacity: int, no_limit: bool = False):
        self.capacity = capacity
        self.no_limit = no_limit     # True — ёмкость игнорируется, сборки нет
        self.objects = []            # все созданные и ещё не освобождённые объекты
        self.used = 0                # занято слотов
        self.peak = 0                # максимум used за всё время
        self.gc_count = 0            # сколько раз запускалась сборка
        self.allocated = 0           # сколько объектов создано всего
        self.freed = 0               # сколько объектов освобождено всего
        self.log = []                # история для графика: (номер_команды, used, событие)

    def alloc(self, n: int, vm, fill=0) -> HeapObject:
        if not isinstance(n, int) or not 1 <= n <= 4096:    #проверить n число от 1 до 4096 должно быть
            raise VMError(f'NEW: недопустимый размер {n}')

        if (not self.no_limit) and (self.used + (n + 1) > self.capacity): #воткнута проверка на количество места
            self.collect(vm) #попытка освободить память если ее не хватает
            if self.used + (n + 1) > self.capacity: #если не помогло, все
                raise VMError('OUT OF MEMORY')


        obj = HeapObject(n, fill)                           #создать объект
        self.used += n + 1                                  #обновить used, это скоко занимает массив, было написано n+1
        self.peak = max(self.peak, self.used)               #обновить peak, если used стал больше, он становится peak
        self.allocated += 1                                 #обновить allocated, выделено еще одно, раз он вызван
        self.objects.append(obj)                            #положить в self.objects
        self.log.append((vm.steps, self.used, 'alloc'))     #записать событие в self.log
        return obj                                          #сверху -> HeapObject: написано наверное вернуть надо




    def collect(self, vm):          #помечает и собирает мусор
        self.gc_count += 1          #счетчик сборок
        self.log.append((vm.steps, self.used, 'gc_before')) #запись для графкиа

        #пометка
        todo = [v for v in vm.roots() if isinstance(v, HeapObject)] #берем корни, но только те что ссылки
        while todo:     #пока список не пустой обходим его
            obj = todo.pop() #берем объект
            if obj.marked:   #если он уже помечен его пропускаем иначе могут начаться кольца
                continue
            obj.marked = True
            todo.extend(v for v in obj.items if isinstance(v, HeapObject)) #в список добавляем все ссылки из того что в нем уже находится

        # очистка
        alive = [] #сюда собираются все кто пережил чистки
        for obj in self.objects: #смотрим все что в куче
            if obj.marked: #если меченый, добавляем к выжившим и снимаем метку
                obj.marked = False
                alive.append(obj)
            else: #если не меченый освобождаем его, возвращаем занятое место, засчитываем его к освобожденным
                obj.alive = False
                self.used -= len(obj.items) + 1
                self.freed += 1
        self.objects = alive #в кучу помещаются обратно только выжившие
        self.log.append((vm.steps, self.used, 'gc_after')) #дляграфика






# ════════════════════════════════════════════════════════════════════════
#  ГЛАВЫ 3–6.  Машина
# ════════════════════════════════════════════════════════════════════════

STACK_LIMIT = 1024
FRAME_LIMIT = 256
NLOCALS = 16


class Frame:
    """Кадр вызова функции."""
    __slots__ = ('locals', 'ret', 'base')

    def __init__(self, ret: int, base: int):
        self.locals = [0] * NLOCALS   # L[0] … L[15]
        self.ret = ret                # адрес возврата
        self.base = base              # «дно»: высота стека в момент входа


class VM:
    def __init__(self, cart: Cartridge, hidden=None, heap_capacity=None,
                 no_limit=False, echo=False, trace=False):
        self.cart = cart
        self.code = cart.code
        self.pc = cart.entry
        self.stack = []                           # стек операндов
        self.frames = [Frame(ret=-1, base=0)]     # кадр главной программы
        self.globals = [0] * cart.nglobals
        cap = cart.heap if heap_capacity is None else heap_capacity
        self.heap = Heap(cap, no_limit)
        self.screen = [[0] * 32 for _ in range(32)]   # screen[y][x]
        self.out = []                             # всё, что напечатала программа
        self.steps = 0
        self.halted = False
        self.echo = echo                          # печатать вывод сразу
        self.trace = trace                        # печатать каждую команду (отладка)
        self.hidden = HIDDEN if hidden is None else hidden
        self.handlers = self._build_handlers()

    # ── готовые инструменты ─────────────────────────────────────────────
    def _build_handlers(self):
        """Таблица диспетчеризации: мнемоника -> метод op_<мнемоника>.

        Метод op_push обрабатывает PUSH, op_add — ADD и т. д. Если метода нет,
        команда считается неизвестной. Скрытые команды берутся из self.hidden.
        """
        table = {}
        for name, _form in OPCODES.values():
            method = getattr(self, 'op_' + name.lower(), None)
            if name in ('X1', 'X2', 'X3'):
                if name in self.hidden:
                    table[name] = self._make_hidden(self.hidden[name])
            elif method is not None:
                table[name] = method
            else:
                table[name] = self._not_yet(name)
        return table

    @staticmethod
    def _not_yet(name):
        def handler(args):
            raise NotImplementedError(f'команда {name} — нет метода op_{name.lower()}')
        return handler

    def _make_hidden(self, f):
        def handler(args):
            b = self.pop_int()
            a = self.pop_int()
            self.push(wrap32(f(a, b)))
        return handler

    def write(self, text: str):
        """Вывод программы (PRINT, PRINTC, PRINTS)."""
        self.out.append(text)
        if self.echo:
            print(text, end='', flush=True)

    def output(self) -> str:
        return ''.join(self.out)

    @property
    def frame(self) -> Frame:
        """Текущий кадр."""
        return self.frames[-1]

    def run(self, max_steps=200_000_000):
        while not self.halted:
            if self.steps >= max_steps:
                raise VMError('слишком много шагов — похоже на бесконечный цикл')
            if self.trace:
                print(self.trace_line(), file=sys.stderr)
            self.step()

    def trace_line(self) -> str:
        d = decode(self.code, self.pc)
        what = '??' if d is None else (d[0] + ' ' + ', '.join(map(str, d[1]))).strip()
        top = ', '.join(_short(v) for v in self.stack[-6:])
        return f'{self.steps:>8}  {self.pc:04X}  {what:<18} стек: [{"…, " if len(self.stack) > 6 else ""}{top}]'

    def stats(self) -> str:
        h = self.heap
        return ('=== СТАТИСТИКА ===\n'
                f'команд выполнено:     {self.steps}\n'
                f'сборок мусора:        {h.gc_count}\n'
                f'пик / ёмкость кучи:   {h.peak} / {h.capacity}\n'
                f'занято в конце:       {h.used}\n'
                f'объектов создано:     {h.allocated}\n'
                f'объектов освобождено: {h.freed}\n')

    # ── ГЛАВА 3: стек ───────────────────────────────────────────────────
    def push(self, v):
        if len(self.stack) >= STACK_LIMIT: #проверка если длина стека меньше предела будет ошибка
            raise VMError('переполнение стека')
        else:
            self.stack.append(v)


    def pop(self):
        if len(self.stack) <= self.frame.base: #если длина стека меньше или равна дну, будет ошибка
            raise VMError('стек пуст')
        else:
            return self.stack.pop() #возвращает значение снятое


    def pop_int(self) -> int:
        v = self.pop()
        if not isinstance(v,int):
            raise VMError('ожидалось число')
        return v


    def pop_ref(self) -> HeapObject:
        v = self.pop()                  #берем значение с стека
        if not isinstance(v, HeapObject):   #если это не ссылка ошибку
            raise VMError('ожидалась ссылка')
        if not v.alive:                     #если не живая ссылка то другая ошибка
            raise VMError('обращение к освобождённому объекту')
        return v


    # ── ГЛАВА 3: главный цикл ───────────────────────────────────────────
    def step(self):
        pc = self.pc #адрес команды нынешний
        res = decode(self.code, pc) #кортёж, в нем имя команды, операнды, адрес следующей команды или none
        if res is None or res[0] not in self.handlers: #если none или имя команды нету среди имен команд ошибк, которая берет адрес команды и имя ее что-ли
            raise VMError(f'pc={pc:04X}: неизвестная команда 0x{self.code[pc]:02X}')
        name, args, next_addr = res  #распаковка кортежа по отдельным переменным
        self.steps += 1
        self.pc = next_addr          #нынешний адрес команды меняем
        try:
            self.handlers[name](args)  #это было в подсказке
        except VMError as e:            #если не получится вызывать обработчик вернется ошибка
            raise VMError(f'pc={pc:04X} {name}: {e}') from None

    # ── обработчики команд ──────────────────────────────────────────────
    # Каждый получает список операндов args (может быть пустым).
    # Три уже написаны — по ним видно, как устроены остальные.

    def op_nop(self, args):
        pass

    def op_push(self, args):
        self.push(args[0])

    def op_prints(self, args):
        self.write(self.cart.consts[args[0]])

    def op_halt(self, args):
        self.halted = True



    #
#args нужно написать потому что без него в 519 строке будет ошибка, что handler берет 1 аргумент, а дается 2, из за того что некоторым
#хэндлерам некоторым нужен второй аргумент, его надо давать при каждом вызове, в подсказке так и было
#короче self,args у всех должно быть

    def op_pop(self, args):
        self.pop()

    def op_dup(self, args):
        v = self.pop()
        self.push(v)
        self.push(v)

    def op_swap(self, args):
        b = self.pop()
        a = self.pop()
        self.push(b)
        self.push(a)

    def op_add(self, args):
        b = self.pop_int()
        a = self.pop_int()
        self.push(wrap32(a + b))

    def op_sub(self, args):
        b = self.pop_int()
        a = self.pop_int()
        self.push(wrap32(a - b))

    def op_mul(self, args):
        b = self.pop_int()
        a = self.pop_int()
        self.push(wrap32(a * b))

    def op_div(self, args):
        b = self.pop_int()
        a = self.pop_int()
        self.push(java_div(a, b))

    def op_mod(self, args):
        b = self.pop_int()
        a = self.pop_int()
        self.push(java_mod(a, b))

    def op_neg(self, args):
        b = self.pop_int()
        self.push(wrap32(-b))

    def op_eq(self, args): #сюда как оказалось могут попасть ссылки и тогда все упадет
        b = self.pop()
        a = self.pop()
        if isinstance(a, int) and isinstance(b, int): #пришлось проверять если это оба числа
            eq = a == b
        elif isinstance(a, int) or isinstance(b, int): #не оба числа
            eq = False
        else:
            eq = a is b #оба ссылки
        self.push(wrap32(1 if eq else 0))

    def op_lt(self, args):
        b = self.pop_int()
        a = self.pop_int()
        self.push(wrap32(1 if a < b else 0))

    def op_gt(self, args):
        b = self.pop_int()
        a = self.pop_int()
        self.push(wrap32(1 if a > b else 0))

    def op_not(self, args):
        b = self.pop_int()
        self.push(wrap32(1 if b == 0 else 0))

    def op_load(self, args):
        i = args[0] #локальных типа всего 16, там задаются 16 нулей под каждую будущую локальную в классе frame
        if i >= NLOCALS: #вобщем тут берется номер ячейки из аргумента команды, проверяется что такая есть, содержимое кидается в стек
            raise VMError(f'локальная {i} вне диапазона 0…{NLOCALS - 1}')
        self.push(self.frame.locals[i])

    def op_store(self, args):
        i = args[0]
        if i >= NLOCALS: #вобщем тут берется номер ячейки из аргумента команды, проверяется что такая есть, в нее записывается со стека
            raise VMError(f'локальная {i} вне диапазона 0…{NLOCALS - 1}')
        self.frame.locals[i] = self.pop()

    def op_gload(self, args):
        i = args[0]
        if i >= len(self.globals): #глобальных количество в картридже задается
            raise VMError(f'нет глобальной {i}') #тут тоже берется номер ячейки из аргумента команды, проверяется что такая есть ипотом читается и кидается в стек
        self.push(self.globals[i])

    def op_gstore(self, args):
        i = args[0]
        if i >= len(self.globals): #тут тоже берется номер ячейки, проверяется, записывается в нее
            raise VMError(f'нет глобальной {i}')
        self.globals[i] = self.pop()

    def op_jmp(self, args):
        self.pc = args[0] #аргумент это адрес, двигает адрес команды нынешней на него

    def op_jz(self, args):
        v = self.pop()
        if v == 0:
            self.pc = args[0] #как jmp,но берет со стэка  верхушку и смотрит если это 0

    def op_jnz(self, args):
        v = self.pop()
        if v != 0: #как jmp,но берет со стэка  верхушку и смотрит если это НЕ 0
            self.pc = args[0]

    def op_print(self, args):
        self.write(str(self.pop_int())) #просто вызывает метод write

    def op_printc(self, args):
        v = self.pop_int()
        if not 0 <= v <= 0x10FFFF: #проверяет есть ли v в диапазоне символов уникода
            raise VMError(f'недопустимый код символа {v}')
        self.write(chr(v))

    def op_assert(self, args):
        v = self.pop()
        if v == 0:   #если veрхушка стэка это 0, вернет ошибку вот эту
            raise VMError(f'ASSERT {args[0]}: тест не пройден')

    def op_call(self, args):
        addr, n = args                                  #в CALL передается адрес куда и КОЛИЧЕСТВО аргументов которые были положены на стек перед вызовом CALL
        if len(self.frames) >= FRAME_LIMIT:             #тест требует проверку чтобы не была бесконечной рекурсии
            raise VMError('слишком глубокая рекурсия: переполнение стека кадров')
        values = [self.pop() for _ in range(n)]         #снятие аргументов со стека
        values.reverse()                                #это надо потому что снимаются они сверху вниз, получается тот что попал на стек раньше в списке был бы последним
        frame = Frame(ret=self.pc, base=len(self.stack))#в подсказке это было, это видимо создание кадра самого, куда возвращаться потом и дно
        frame.locals[:n] = values                       #первые n элементов в frame.locals поменяются на добытые значения
        self.frames.append(frame)                       #кадр попадает в список кадров
        self.pc = addr                                  #указатель ставится в начало функции

    def op_ret(self, args):
        if len(self.frames) == 1:       #если кадр существует только один, понятно, call еще не было
            raise VMError('RET из главной программы')
        v = self.pop()                  #подпрограмма закончилась, значит положила свой результат в стек, значит его надо вернуть, запоминаем
        f = self.frames[-1]             #последний фрейм берем
        del self.stack[f.base:]         #все остальное что осталось после функции уже не нужно и удаляется
        self.frames.pop()               #кадр уже тоже не нужен и удаляется
        self.pc = f.ret                 #указатель перемещается обратно где он был
        self.push(v)                    #результат кладется в стек

    def op_new(self, args):
        n = self.pop_int()
        self.push(self.heap.alloc(n, self)) #выделяем память в хипе под массив

    def op_getf(self, args):  #ref i становится ref[i]
        i = self.pop_int()
        ref = self.pop_ref()
        if not 0 <= i < len(ref.items):
            raise VMError(f'индекс {i} вне границ 0...{len(ref.items) - 1}')
        self.push(ref.items[i])

    def op_setf(self, args):        #ref i v становится ref[i] = v
        v = self.pop()              #значение может быть и числом, и ссылкой
        i = self.pop_int()
        ref = self.pop_ref()
        if not 0 <= i < len(ref.items):
            raise VMError(f'индекс {i} вне границ 0...{len(ref.items) - 1}')
        ref.items[i] = v

    def op_len(self, args):
        self.push(len(self.pop_ref().items)) #просто берем длину и помещаем

    def op_meminfo(self, args):
        k = args[0]
        h = self.heap
        values = [h.gc_count, h.used, h.peak, h.capacity]  #k = 0, 1, 2, 3
        if k >= len(values):
            raise VMError(f'MEMINFO: неизвестный номер {k}')
        self.push(values[k])

    def op_pix(self, args):
        color = self.pop_int()
        y = self.pop_int()
        x = self.pop_int()
        if not (0 <= x < 32 and 0 <= y < 32):
            raise VMError(f'PIX: точка ({x}, {y}) вне экрана')
        self.screen[y][x] = color


    # ── ГЛАВА 6: корни ──────────────────────────────────────────────────
    def roots(self):
        yield from self.stack #корень это все что на стеке
        for frame in self.frames: #все локальные переменные всех кадров
            yield from frame.locals
        yield from self.globals #и все глобальные переменные



def _short(v):
    return f'obj[{len(v.items)}]' if isinstance(v, HeapObject) else str(v)


# ════════════════════════════════════════════════════════════════════════
#  Готовые инструменты: экран, график, командная строка
# ════════════════════════════════════════════════════════════════════════

PALETTE = [(0x00, 0x00, 0x00), (0x3b, 0x5b, 0xdb), (0xc2, 0x3b, 0x22), (0x8f, 0x3f, 0xa0),
           (0x2f, 0x9e, 0x44), (0x23, 0xa6, 0xc9), (0xe8, 0xc5, 0x47), (0xf2, 0xf2, 0xee)]


def save_png(screen, path, scale=10):
    """Сохранить экран 32×32 в PNG без сторонних библиотек (zlib + struct)."""
    import struct
    import zlib
    w = h = 32 * scale
    raw = bytearray()
    for y in range(h):
        raw.append(0)
        row = screen[y // scale]
        for x in range(w):
            raw.extend(PALETTE[row[x // scale]])

    def chunk(tag, data):
        c = struct.pack('>I', len(data)) + tag + data
        return c + struct.pack('>I', zlib.crc32(tag + data) & 0xFFFFFFFF)
    png = (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 2, 0, 0, 0))
           + chunk(b'IDAT', zlib.compress(bytes(raw), 9)) + chunk(b'IEND', b''))
    with open(path, 'wb') as f:
        f.write(png)


def plot_heap(log, capacity, path):
    matplotlib.use('Agg') #без окна

    steps = [e[0] for e in log]  #номера команд по X
    used = [e[1] for e in log]   #занято слотов по Y

    fig, ax = plt.subplots(figsize=(10, 4))
    ax.plot(steps, used, linewidth=1, label='занято')
    ax.axhline(capacity, color='red', linestyle='--', label=f'ёмкость ({capacity})')
    gc = [e for e in log if e[2] == 'gc_before']  #начало сборки
    ax.scatter([e[0] for e in gc], [e[1] for e in gc], color='orange', s=14, zorder=3, label='начало сборки')
    ax.set_xlabel('номер команды')
    ax.set_ylabel('занято слотов')
    ax.set_title('Занятость кучи')
    ax.legend()
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    print(f'График кучи сохранён: {path}')

BENCH_EXPECTED = 'БЕНЧМАРК: КОЛЛАЦ, N = 5000\nЛУЧШЕЕ n = 3711, ДЛИНА = 237\nСУММА ДЛИН = 387940\n'


def calibrate(n=1_500_000):
    """Эталонная нагрузка «как у интерпретатора»: стек, словарь, вызовы методов.
    Нужна, чтобы сравнивать скорость машин на разных ноутбуках (глава 7). Не меняйте её."""
    stack = []
    push, pop = stack.append, stack.pop
    table = {0: lambda a, b: a + b, 1: lambda a, b: a ^ b}
    x = 1
    t0 = time.perf_counter()
    for i in range(n):
        push(i)
        push(x)
        b = pop()
        a = pop()
        x = table[i & 1](a, b) & 0xFFFF
    return n / (time.perf_counter() - t0)


def read_cartridge(path):
    with open(path, 'rb') as f:
        return load(f.read())


def cmd_info(path):
    with open(path, 'rb') as f:
        data = f.read()
    c = load(data)
    kinds = {0: 'основной', 1: 'бенчмарк', 2: 'экзаменационный'}
    print(f'Файл:           {path} ({len(data)} байт)')
    print(f'Версия формата: {c.version[0]}.{c.version[1]}')
    print(f'Владелец:       {c.owner}')
    print(f'Тип:            {c.kind} ({kinds.get(c.kind, "?")})')
    print(f'Ёмкость кучи:   {c.heap} слотов')
    print(f'Глобальных:     {c.nglobals}')
    print(f'Точка входа:    0x{c.entry:04X}')
    print(f'Длина кода:     {len(c.code)} байт')
    print(f'SHA-256:        совпадает')
    print(f'Пул строк ({len(c.consts)}):')
    for i, s in enumerate(c.consts):
        print(f'  {i:>3}: {s!r}')


def cmd_dis(path, out=None):
    text = disassemble(read_cartridge(path))
    if out:
        with open(out, 'w', encoding='utf-8') as f:
            f.write(text)
        print(f'Листинг записан в {out}')
    else:
        print(text, end='')


def cmd_run(path, no_limit=False, heap=None, out_dir='out', trace=False):
    cart = read_cartridge(path)
    vm = VM(cart, heap_capacity=heap, no_limit=no_limit, echo=True, trace=trace)
    t0 = time.perf_counter()
    try:
        vm.run()
    except VMError as e:
        print(f'\nОШИБКА VM: {e}')
    dt = time.perf_counter() - t0
    print()
    print(vm.stats(), end='')
    print(f'время:                {dt:.2f} с')
    os.makedirs(out_dir, exist_ok=True)
    png = os.path.join(out_dir, f'screen_{cart.owner}.png')
    save_png(vm.screen, png)
    print(f'Экран сохранён: {png}')
    if vm.heap.log and not no_limit:
        plot_heap(vm.heap.log, vm.heap.capacity, os.path.join(out_dir, f'heap_{cart.owner}.png'))
    return vm


def cmd_bench(path, profile=False):
    cart = read_cartridge(path)
    vm = VM(cart)
    print('Бенчмарк запущен, подождите…', flush=True)
    t0 = time.perf_counter()
    if profile:
        import cProfile
        import pstats
        prof = cProfile.Profile()
        prof.enable()
    try:
        vm.run()
    except VMError as e:
        print(f'ОШИБКА VM: {e}')
        return
    dt = time.perf_counter() - t0
    if profile:
        prof.disable()
        pstats.Stats(prof).sort_stats('tottime').print_stats(12)
    print(vm.output(), end='')
    ok = vm.output() == BENCH_EXPECTED
    speed = vm.steps / dt
    calib = calibrate()
    index = speed / calib * 1000
    print(f'\nкоманд: {vm.steps:,}   время: {dt:.2f} с   скорость: {speed:,.0f} команд/с'.replace(',', ' '))
    print(f'ответ верный: {"ДА" if ok else "НЕТ — результат не засчитывается"}')
    print(f'КВАНТ-ИНДЕКС: {index:.0f}' if ok else 'КВАНТ-ИНДЕКС: —')
    print(f'(Python {sys.version.split()[0]}; калибровка {calib:,.0f} оп/с)'.replace(',', ' '))


def main(argv=None):
    import argparse
    p = argparse.ArgumentParser(prog='kvant.py', description='Эмулятор ЭВМ «Квант-6»')
    sub = p.add_subparsers(dest='cmd', required=True)
    s = sub.add_parser('info', help='заголовок и пул строк')
    s.add_argument('file')
    s = sub.add_parser('dis', help='дизассемблер')
    s.add_argument('file')
    s.add_argument('-o', '--out')
    s = sub.add_parser('run', help='запустить картридж')
    s.add_argument('file')
    s.add_argument('--no-limit', action='store_true', help='без ограничения кучи и без сборки')
    s.add_argument('--heap', type=int, help='заменить ёмкость кучи')
    s.add_argument('--out', default='out', help='папка для PNG')
    s.add_argument('--trace', action='store_true', help='печатать каждую команду (в stderr)')
    s = sub.add_parser('bench', help='замер скорости (глава 7)')
    s.add_argument('file')
    s.add_argument('--profile', action='store_true', help='показать, где тратится время')
    a = p.parse_args(argv)
    try:
        if a.cmd == 'info':
            cmd_info(a.file)
        elif a.cmd == 'dis':
            cmd_dis(a.file, a.out)
        elif a.cmd == 'run':
            cmd_run(a.file, a.no_limit, a.heap, a.out, a.trace)
        elif a.cmd == 'bench':
            cmd_bench(a.file, a.profile)
    except LoadError as e:
        print(f'Картридж не загружен: {e}')
        sys.exit(1)
    except FileNotFoundError as e:
        print(f'Нет такого файла: {e.filename}')
        sys.exit(1)
    except NotImplementedError as e:
        print(f'\nЭта часть машины ещё не построена: {e}.\n'
              f'Найдите в kvant.py соответствующий TODO.')
        sys.exit(2)


if __name__ == '__main__':
    main()
