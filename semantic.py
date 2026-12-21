"""Контекстные проверки и привязка узлов дерева к объявлениям."""
from dataclasses import dataclass
from parser import Node

NUM = ("byte", "short", "char", "int", "long", "float", "double")
INT = NUM[:5]
LIMITS = {"byte": (-128, 127), "short": (-32768, 32767), "char": (0, 65535)}
VAR = "<объявление переменной>"
MAIN = "<главная функция>"
FUNCTION = "<объявление функции>"
PRIMARY = "<первичное>"
MATH = {"abs": 1, "min": 2, "max": 2, "sqrt": 1, "pow": 2,
        "sin": 1, "cos": 1, "tan": 1, "floor": 1, "ceil": 1, "log": 1, "exp": 1}


def members(root):
    for member in root.children[-1].children[4].children:
        if member.label == "<член с модификаторами>":
            member = member.children[-1]
        if member.label != "ε":
            yield member


def params(node):
    if node.label == MAIN:
        return [("String[]", node.children[8])]
    parts = node.children[3].children
    return [(parts[i].first.value, parts[i+1]) for i in range(0, len(parts)-1, 3)]


def items(node):
    return [c for c in node.children if c.label == "<имя или инициализация>"]


def promotion(a, b):
    return NUM[max(3, NUM.index(a), NUM.index(b))]


def compatible(dst, src, value=None):
    if dst == src:
        return True
    if dst in LIMITS and src == "int" and value is not None:
        low, high = LIMITS[dst]
        return low <= value <= high
    if dst in NUM and src in NUM:
        return NUM.index(dst) > NUM.index(src) and dst != "char"
    return False


class SemanticError(Exception):
    def __init__(self, node, message):
        self.line, self.col = node.first.line, node.first.col
        super().__init__(f"Семантическая ошибка [{self.line}:{self.col}]: {message}")


@dataclass(eq=False)
class Symbol:
    name: str
    type: str
    kind: str
    scope: str
    line: int
    final: bool = False
    args: tuple = ()


class SemanticAnalyzer:
    def __init__(self):
        self.symbols = []
        self.scopes = [{}]
        self.functions = {}
        self.initialized = set()
        self.method = None
        self.loops = 0

    def declare(self, name, typ, kind, final=False, args=()):
        key = name.first.value
        if key in self.scopes[-1] or any(key in level for level in self.scopes[1:]):
            raise SemanticError(name, f"повторное объявление «{key}»")
        scope = "класс" if not self.method else f"{self.method.name} / {len(self.scopes)-1}"
        sym = Symbol(key, typ, kind, scope, name.first.line, final, args)
        self.scopes[-1][key] = sym
        self.symbols.append(sym)
        name.symbol = sym
        return sym

    def analyze(self, root):
        for imp in root.children[3].children:
            if imp.label == "<имя пакета>":
                path = "".join(c.label for c in imp.children)
                if path not in ("java.lang.Math", "java.lang.String", "java.lang.System"):
                    raise SemanticError(imp, f"импорт {path} вне подмножества")
        # Сигнатуры известны до обхода тел методов, в том числе для рекурсии.
        entry = False
        for n in members(root):
            if n.label == VAR:
                continue
            main = n.label == MAIN
            name = n.children[3 if main else 1]
            typ = "void" if main else n.first.value
            if name.label == "main" and not main:
                raise SemanticError(name, "ожидалось public static void main(String[] args)")
            n.symbol = self.declare(name, typ, "метод", args=tuple(t for t, _ in params(n)))
            self.functions[name.label] = n.symbol
            entry |= main
        if not entry:
            raise SemanticError(root.children[-1], "отсутствует public static void main(String[] args)")
        for n in members(root):
            if n.label == VAR:
                self.declaration(n)
        for n in members(root):
            if n.label == VAR:
                continue
            self.method = n.symbol
            self.scopes.append({})
            for typ, name in params(n):
                self.initialized.add(self.declare(name, typ, "параметр"))
            returns = self.block(n.children[-1])
            if self.method.type != "void" and not returns:
                raise SemanticError(n, f"метод {self.method.name} не всегда возвращает значение")
            self.scopes.pop()
            self.method = None

    def check(self, typ, node):
        src = self.expr(node)
        if not compatible(typ, src, getattr(node, "integer", None)):
            raise SemanticError(node, f"нельзя присвоить {src} переменной типа {typ}")

    def declaration(self, n):
        final = n.first.value == "final"
        typ = n.children[int(final)].first.value
        for item in items(n):
            name = item.children[0]
            s = self.declare(name, typ, "переменная" if self.method else "поле", final)
            if len(item.children) > 1:
                self.check(typ, item.children[-1])
                self.initialized.add(s)
            elif final:
                raise SemanticError(name, "final требует начального значения")
            elif not self.method:
                self.initialized.add(s)

    def variable(self, n, write=False, read=True):
        if n.label != PRIMARY or len(n.children) != 1:
            raise SemanticError(n, "ожидалась переменная")
        key = n.first.value
        s = next((level[key] for level in reversed(self.scopes) if key in level), None)
        if s is None or s.kind == "метод":
            raise SemanticError(n, f"переменная «{key}» не объявлена")
        if write and s.final:
            raise SemanticError(n, f"изменение final «{key}» запрещено")
        if read and s not in self.initialized:
            raise SemanticError(n, f"переменная «{key}» не инициализирована")
        n.symbol, n.typ = s, s.type
        return s

    def block(self, n):
        self.scopes.append({})
        returns = False
        for stmt in n.children[1].children:
            if stmt.label != "ε":
                returns = self.statement(stmt) or returns
        self.scopes.pop()
        return returns

    def condition(self, n):
        if self.expr(n) != "boolean":
            raise SemanticError(n, "условие должно иметь тип boolean")

    def statement(self, n):
        c, k = n.children, n.label
        if k == VAR:
            self.declaration(n)
        elif k in ("<инструкция-выражение>", "<шаг>"):
            if len(c) >= 3:
                op = c[1].first.value
                s = self.variable(c[0], True, op != "=")
                if op == "=":
                    self.check(s.type, c[2])
                else:
                    self.binary(s.type, op[0], self.expr(c[2]), c[1], c[2])
                    if s.type != "String" and c[2].typ == "String":
                        raise SemanticError(c[2], "строку нельзя присвоить числу")
                self.initialized.add(s)
            else:
                x = c[0]
                self.expr(x)
                if not (hasattr(x, "call") or x.label == "<постфикс>" or
                        (x.label == "<унарная операция>" and x.first.value in ("++", "--"))):
                    raise SemanticError(x, "ожидалось присваивание, вызов или изменение переменной")
        elif k == "<вывод в консоль>":
            for arg in c[6:-2:2]:
                if self.expr(arg) in ("void", "String[]"):
                    raise SemanticError(arg, "недопустимый аргумент вывода")
        elif k == "<ветвление>":
            self.condition(c[2])
            before = self.initialized.copy()
            left = self.block(c[4])
            after = self.initialized
            self.initialized = before
            right = False
            if len(c) > 5:
                right = self.block(c[6]) if c[6].label == "<блок>" else self.statement(c[6])
            if right:
                self.initialized = after
            elif not left:
                self.initialized &= after
            return left and right
        elif k.startswith("<цикл "):
            self.scopes.append({})
            before = self.initialized.copy()
            self.loops += 1
            if k == "<цикл for>":
                self.statement(c[2])
                before = self.initialized.copy()
                self.condition(c[3])
                self.statement(c[5])
                self.initialized = before.copy()
                self.block(c[7])
            elif k == "<цикл while>":
                self.condition(c[2])
                self.block(c[4])
            else:
                self.block(c[1])
                self.condition(c[4])
            self.loops -= 1
            self.scopes.pop()
            self.initialized = before
        elif k == "<оператор цикла>":
            if not self.loops:
                raise SemanticError(n, f"{n.first.value} вне цикла")
        elif k == "<возврат значения>":
            if self.method.type == "void":
                if len(c) != 2:
                    raise SemanticError(n, "метод void не возвращает значение")
            elif len(c) == 2:
                raise SemanticError(n, "пропущено возвращаемое значение")
            else:
                self.check(self.method.type, c[1])
            return True
        return False

    def expr(self, n):
        n.typ = self.infer(n)
        return n.typ

    def infer(self, n):
        c, k, t = n.children, n.label, n.first
        if k == "<литерал>":
            if t.code == "N1":
                v = t.value.rstrip("Ll")
                is_long = v != t.value
                if len(v) > 1 and v.startswith("0"):
                    raise SemanticError(n, "поддерживаются только десятичные числа")
                if len(v) > 19 or int(v) >= 2 ** (63 if is_long else 31):
                    raise SemanticError(n, "целое число вне диапазона")
                n.integer = int(v)
                return "long" if is_long else "int"
            if t.code == "S1" and ord(t.value[1]) > 65535:
                raise SemanticError(n, "char должен помещаться в одну кодовую единицу UTF-16")
            if t.code == "N2":
                return "float" if t.value[-1] in "Ff" else "double"
            return "char" if t.code == "S1" else "String"
        if k == "<логическое значение>":
            return "boolean"
        if k == PRIMARY:
            if c[-1].label == "<вызов функции>":
                return self.call(n)
            if len(c) == 3 and c[-1].label == "length":
                base = Node(PRIMARY)
                base.add(c[0])
                n.symbol = self.variable(base)
                if n.symbol.type != "String[]":
                    raise SemanticError(n, "length доступно у массива аргументов")
                return "int"
            return self.variable(n).type
        if k == "<выражение в скобках>":
            typ = self.expr(c[1])
            n.integer = getattr(c[1], "integer", None)
            return typ
        if len(c) == 2:
            op, x = c if k == "<унарная операция>" else c[::-1]
            if op.label in ("++", "--"):
                typ = self.variable(x, True).type
                if typ in NUM:
                    return typ
            else:
                typ = self.expr(x)
                if op.label == "!" and typ == "boolean":
                    return typ
                if op.label in ("+", "-") and typ in NUM:
                    if getattr(x, "integer", None) is not None:
                        n.integer = x.integer * (-1 if op.label == "-" else 1)
                    return promotion(typ, typ)
            raise SemanticError(op, f"операция {op.label} неприменима к {typ}")
        return self.binary(self.expr(c[0]), c[1].label, self.expr(c[2]), c[1], c[2])

    def binary(self, a, op, b, where, rhs):
        if op == "+" and "String" in (a, b) and not {"void", "String[]"}.intersection((a, b)):
            return "String"
        if a == b == "boolean" and op in ("&&", "||", "&", "|", "==", "!="):
            return "boolean"
        if a in NUM and b in NUM:
            if op in ("==", "!=", "<", ">", "<=", ">="):
                return "boolean"
            if op in ("/", "%") and a in INT and b in INT and getattr(rhs, "integer", None) == 0:
                raise SemanticError(rhs, "целочисленное деление на ноль")
            if op in ("+", "-", "*", "/", "%") or (op in ("&", "|") and a in INT and b in INT):
                return promotion(a, b)
        raise SemanticError(where, f"операция {op} несовместима с {a} и {b}")

    def call(self, n):
        path = "".join(x.label for x in n.children[:-1])
        args = n.children[-1].children[1:-1:2]
        types = [self.expr(x) for x in args]
        n.call = path
        if path.startswith("Math.") and path[5:] in MATH:
            key = path[5:]
            if len(types) != MATH[key] or any(t not in NUM for t in types):
                raise SemanticError(n, f"{path} требует числовых аргументов: {MATH[key]}")
            if key in ("min", "max", "abs"):
                return promotion(types[0], types[-1])
            return "double"
        fn = self.functions.get(path)
        if not fn:
            raise SemanticError(n, f"метод «{path}» не объявлен")
        if len(types) != len(fn.args):
            raise SemanticError(n, f"метод {path} ожидает аргументов: {len(fn.args)}")
        for arg, dst, src in zip(args, fn.args, types):
            if not compatible(dst, src):
                raise SemanticError(arg, f"ожидался аргумент {dst}, получен {src}")
        n.symbol = fn
        return fn.type
