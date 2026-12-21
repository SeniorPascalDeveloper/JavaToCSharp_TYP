"""Запуск из каталога проекта командой python -m unittest -v."""
import unittest
from pathlib import Path
from unittest.mock import MagicMock
from translator import translate, LexerError, ParserError, SemanticError
from gui import TranslatorApp

BASE = Path(__file__).parent / "examples"


def program(body, methods=""):
    return ("package demo; public class Main { " + methods +
            " public static void main(String[] args) {\n" + body + "\n} }")


class TranslationTests(unittest.TestCase):
    def ok(self, body, methods=""):
        r = translate(program(body, methods))
        self.assertTrue(r.success, str(r.error))
        return r.code

    def test_original(self):
        r = translate((BASE / "Main.java").read_text(encoding="utf-8"))
        self.assertEqual(len(r.tokens), 83)
        self.assertIn("const int LIMIT = 100;", r.code)
        self.assertIn("class Program", r.code)
        self.assertIn("Main(string[] args)", r.code)
        self.assertIn("Console.WriteLine(sum);", r.code)
        self.assertEqual(len(r.stages), 4)

    def test_report(self):
        self.assertIn("Console.WriteLine(c);", self.ok("int c = 31; System.out.println(c);"))

    def test_numbers(self):
        r = translate((BASE / "Numbers.java").read_text(encoding="utf-8"))
        self.assertIn("return (x * x);", r.code)
        self.assertIn("while ((n > 0));", r.code)

    def test_error_files(self):
        for name, kind in [("Lexical", LexerError), ("Syntax", ParserError), ("Semantic", SemanticError)]:
            with self.subTest(name=name):
                r = translate((BASE / "errors" / (name + ".java")).read_text(encoding="utf-8"))
                self.assertIsInstance(r.error, kind)
                self.assertFalse(r.code)
                self.assertTrue(r.tokens)
                self.assertGreaterEqual(r.error.line, 4)

    def test_invalid_statements(self):
        for body in ["x++;", "int x; x++;", "int x=1; int x=2;", "int x=true;",
                     "final int x=0; x=1;", "final int x;", "break;", "continue;",
                     "if (1) {}", "return 2;", "int x = 1 / 0;", "byte b = 128;",
                     "if(true){int y=1;} y++;", "int x; if(true){x=1;} x++;",
                     "for(int i=0;i<5;i++){} i++;", "int x = Math.abs(false);",
                     "int x = 1; x();", "int x = 2; 3=x;", "true++;", "1+2;"]:
            with self.subTest(body=body):
                r = translate(program(body))
                self.assertIsInstance(r.error, SemanticError)
                self.assertEqual(r.error.line, 2)
                self.assertIsNotNone(r.tree)
                self.assertFalse(r.code)

    def test_signature(self):
        for method, body in [("int f(int x){return x;}", "f();"),
                             ("int f(int x){return x;}", "f(false);"),
                             ("int f(int x){if(x>0){return x;}}", ""),
                             ("void f(){return 2;}", ""),
                             ("int f(){return false;}", "")]:
            self.assertIsInstance(translate(program(body, method)).error, SemanticError)
        self.assertIsInstance(translate("package p; public class A {}").error, SemanticError)

    def test_types(self):
        out = self.ok("byte x=-2; short y=5; long n=8L; float f=1.5f; double d=f; "
                      "boolean b=true; char c=65; String s=\"Привет\";")
        for text in ["sbyte x", "bool b", "string s", "(char)(65)", "1.5f"]:
            self.assertIn(text, out)

    def test_branch_init(self):
        self.ok("int x; if(true){x=1;} else {x=2;} System.out.println(x);")

    def test_functions(self):
        out = self.ok("int x = add(1,2);", "static int add(int a,int b){return a+b;}")
        self.assertIn("add(1, 2)", out)

    def test_loops(self):
        out = self.ok("int i=0; while(i<2){++i; continue;} do{i--;}while(i>0);"
                      "for(i=0;i<5;i+=1){if(i==2){break;}}")
        self.assertIn("i += 1", out)

    def test_expressions(self):
        out = self.ok("int x=1+2*3; boolean y=true || false & true; int z=1|2&3;")
        self.assertIn("(1 + (2 * 3))", out)
        self.assertIn("(1 | (2 & 3))", out)

    def test_math(self):
        self.assertIn("Math.Sqrt", self.ok("double x=Math.sqrt(4);"))

    def test_strings(self):
        self.assertIn(' ? "true" : "false"', self.ok('System.out.println("ok=" + true);'))
        self.assertIn('args.Length', self.ok('System.out.println(args.length);'))

    def test_names(self):
        self.assertIn("@namespace", self.ok("int namespace=1;"))
        self.assertIn("_dollar_", self.ok("int a$b=1;"))

    def test_bad_lexer(self):
        for body in ["/*", "#", "1.2.3", "'abc'", '"abc', '"bad\\q"']:
            self.assertIsInstance(translate(program(body)).error, LexerError)

    def test_comments(self):
        self.ok("// текст\n int x = 4; /* текст */ x++;")

    def test_gui_callbacks_with_mock_widgets(self):
        app = TranslatorApp.__new__(TranslatorApp)
        for key in ["input", "output", "tabs", "tree", "symbols", "tokens", "log",
                    "status", "save_button"]:
            setattr(app, key, MagicMock())
        app.input.get.return_value = program("int x=1;")
        app.run()
        self.assertTrue(app.last.success)
        app.save_button.configure.assert_called_with(state="normal")
        app.input.get.return_value = program("y++;")
        app.run()
        self.assertFalse(app.last.success)
        app.input.tag_add.assert_called_once()
        app.save_button.configure.assert_called_with(state="disabled")
        app.changed(None)
        self.assertIsNone(app.last)


if __name__ == "__main__":
    unittest.main()
