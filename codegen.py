"""Генерация C# из проверенного дерева разбора."""
from semantic import MAIN, VAR, PRIMARY, members, params, items

TYPES = {"boolean": "bool", "byte": "sbyte", "String": "string", "String[]": "string[]"}
RESERVED = set("""abstract as base bool break byte case catch char checked class const
continue decimal default delegate do double else enum event explicit extern false finally
fixed float for foreach goto if implicit in int interface internal is lock long namespace
new null object operator out override params private protected public readonly ref return
sbyte sealed short sizeof stackalloc static string struct switch this throw true try typeof
uint ulong unchecked unsafe ushort using virtual void volatile while var dynamic record
global partial async await yield value required file scoped""".split())


def ident(name):
    name = name.replace("$", "_dollar_")
    return "@" + name if name in RESERVED else name


def cs(typ):
    return TYPES.get(typ, typ)


class CodeGenerator:
    def __init__(self):
        self.lines = []
        self.depth = 0
        self.names = {}

    def line(self, value=""):
        self.lines.append("    " * self.depth + value if value else "")

    def begin(self):
        self.line("{")
        self.depth += 1

    def end(self):
        self.depth -= 1
        self.line("}")

    def generate(self, root, symbols):
        namespace = "".join(ident(x.label) for x in root.children[1].children)
        original = root.children[-1].children[2].label
        cls = "Program" if original == "Main" else ident(original)
        # Уникальные имена исключают конфликты полей, методов и локальных переменных.
        used = {cls, "Main"}
        for sym in symbols:
            if sym.kind == "метод" and sym.name == "main":
                self.names[sym] = "Main"
                continue
            base = name = ident(sym.name)
            i = 1
            while name in used:
                i += 1
                name = base + "_" + str(i)
            self.names[sym] = name
            used.add(name)
        self.line("using System;")
        self.line()
        self.line("namespace " + namespace)
        self.begin()
        self.line(f"public static class {cls}")
        self.begin()
        for i, n in enumerate(members(root)):
            if n.label == VAR:
                self.line(self.declaration(n, field=True) + ";")
                continue
            if i:
                self.line()
            self.return_type = n.symbol.type
            args = ", ".join(cs(t) + " " + self.names[x.symbol] for t, x in params(n))
            self.line(f"public static {cs(n.symbol.type)} {self.names[n.symbol]}({args})")
            self.block(n.children[-1], n.label == MAIN)
        self.end()
        self.end()
        return "\n".join(self.lines) + "\n"

    def convert(self, n, target):
        value = self.expr(n)
        if target == "char" and n.typ == "int":
            return "(char)(" + value + ")"
        return value

    def declaration(self, n, field=False):
        entries = items(n)
        sym = entries[0].children[0].symbol
        prefix = "static " if field else ""
        if sym.final:
            if all(x.children[-1].token is not None for x in entries):
                prefix = "const "
            elif field:
                prefix = "static readonly "
        parts = []
        for x in entries:
            name = self.names[x.children[0].symbol]
            if len(x.children) > 1:
                name += " = " + self.convert(x.children[-1], sym.type)
            parts.append(name)
        return prefix + cs(sym.type) + " " + ", ".join(parts)

    def block(self, n, entry=False):
        self.begin()
        if entry:
            self.line("global::System.Globalization.CultureInfo.CurrentCulture =")
            self.line("    "
                      "global::System.Globalization.CultureInfo.InvariantCulture;")
        for stmt in n.children[1].children:
            if stmt.label != "ε":
                self.statement(stmt)
        self.end()

    def simple(self, n):
        if n.label == VAR:
            return self.declaration(n)
        c = n.children
        result = self.expr(c[0])
        if len(c) >= 3:
            op = c[1].first.value
            if op == "=":
                rhs = self.convert(c[2], c[0].typ)
            elif c[0].typ == "String" and op == "+=":
                rhs = self.printable(c[2])
            else:
                rhs = self.expr(c[2])
            result += " " + c[1].first.value + " " + rhs
        return result

    def statement(self, n):
        k, c = n.label, n.children
        if k in (VAR, "<инструкция-выражение>"):
            self.line(self.simple(n) + ";")
        elif k == "<вывод в консоль>":
            args = [self.printable(x) for x in c[6:-2:2]]
            value = args[0] if len(args) == 1 else ""
            if len(args) > 1:
                value = 'string.Join(" ", new object[] { ' + ", ".join(args) + ' })'
            self.line("global::System.Console.WriteLine(" + value + ");")
        elif k == "<возврат значения>":
            self.line("return" + (" " + self.convert(c[1], self.return_type) if len(c) > 2 else "") + ";")
        elif k == "<оператор цикла>":
            self.line(n.first.value + ";")
        elif k == "<ветвление>":
            self.line("if (" + self.expr(c[2]) + ")")
            self.block(c[4])
            if len(c) > 5:
                self.line("else")
                if c[6].label == "<блок>":
                    self.block(c[6])
                else:
                    self.statement(c[6])
        elif k == "<цикл for>":
            self.line(f"for ({self.simple(c[2])}; {self.expr(c[3])}; {self.simple(c[5])})")
            self.block(c[7])
        elif k == "<цикл while>":
            self.line("while (" + self.expr(c[2]) + ")")
            self.block(c[4])
        elif k == "<цикл do-while>":
            self.line("do")
            self.block(c[1])
            self.line("while (" + self.expr(c[4]) + ");")

    def printable(self, n):
        value = self.expr(n)
        if n.typ == "boolean":
            return '(' + value + ' ? "true" : "false")'
        return value

    def expr(self, n):
        c, k = n.children, n.label
        if n.token:
            return n.token.value
        if k == PRIMARY:
            if hasattr(n, "call"):
                args = [self.expr(x) for x in c[-1].children[1:-1:2]]
                if n.call.startswith("Math."):
                    key = n.call[5:]
                    name = "global::System.Math." + ("Ceiling" if key == "ceil" else key.capitalize())
                    args = [f"({cs(n.typ)})({x})" for x in args]
                else:
                    name = self.names[n.symbol]
                return name + "(" + ", ".join(args) + ")"
            return self.names[n.symbol] + (".Length" if len(c) > 1 else "")
        if k == "<выражение в скобках>":
            return "(" + self.expr(c[1]) + ")"
        if k == "<постфикс>":
            return self.expr(c[0]) + c[1].label
        if k == "<унарная операция>":
            x = self.expr(c[1])
            return c[0].label + (x if c[0].label in ("++", "--") else "(" + x + ")")
        render = self.printable if n.typ == "String" else self.expr
        return f"({render(c[0])} {c[1].label} {render(c[2])})"
