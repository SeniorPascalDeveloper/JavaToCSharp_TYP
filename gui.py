"""Оконный интерфейс транслятора. F5 запускает все этапы."""
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from pathlib import Path
from translator import translate

EXAMPLE = Path(__file__).resolve().parent / "examples" / "Main.java"
NAVY = "#132943"
BLUE = "#195bca"
BG = "#edf2f8"
INK = "#19324e"


class TranslatorApp:
    def __init__(self, root):
        self.root = root
        root.title("Java → C#   •   Учебный транслятор")
        root.geometry("1160x780")
        root.minsize(800, 540)
        root.configure(bg=BG)
        self.path = None
        self.last = None
        self.dirty = False
        style = ttk.Style(root)
        style.theme_use("clam")
        style.configure(".", font=("Segoe UI", 10), background=BG, foreground=INK)
        style.configure("TButton", background="white", padding=(11, 6), borderwidth=0)
        style.map("TButton", background=[("active", "#d9e8ff")])
        style.configure("Run.TButton", background=BLUE, foreground="white")
        style.map("Run.TButton", background=[("active", "#114394")])
        style.configure("Treeview", background="white", fieldbackground="white", rowheight=25)
        style.configure("Treeview.Heading", padding=5, background="#e1eaf5")
        style.configure("TNotebook.Tab", padding=(14, 7))
        style.map("TNotebook.Tab", background=[("selected", "white")],
                  foreground=[("selected", BLUE)])
        bar = tk.Frame(root, bg=NAVY, padx=14, pady=12)
        bar.pack(fill="x")
        tk.Label(bar, text="Java  →  C#", bg=NAVY, fg="white",
                 font=("Segoe UI", 15, "bold")).pack(side="left", padx=(0, 15))
        for title, action in [("Открыть…", self.open_file), ("Пример", self.example),
                              ("Транслировать   F5", self.run), ("Сохранить C#…", self.save),
                              ("Очистить", self.clear)]:
            btn = ttk.Button(bar, text=title, command=action,
                             style="Run.TButton" if "F5" in title else "TButton")
            btn.pack(side="left", padx=3)
            if "C#" in title:
                self.save_button = btn
        self.status = tk.StringVar()
        tk.Label(root, textvariable=self.status, anchor="w", bg=NAVY, fg="white",
                 padx=15, pady=6).pack(side="bottom", fill="x")
        vertical = ttk.Panedwindow(root, orient="vertical")
        vertical.pack(fill="both", expand=True, padx=12, pady=10)
        pair = ttk.Panedwindow(vertical, orient="horizontal")
        vertical.add(pair, weight=3)
        self.input, self.caption = self.editor(pair, "Java   /   Исходный текст", True)
        self.output, _ = self.editor(pair, "C#   /   Результат")
        self.tabs = ttk.Notebook(vertical, height=180)
        vertical.add(self.tabs, weight=1)
        self.log = tk.Text(self.tabs, bg="white", fg=INK, font=("Segoe UI", 11),
                           padx=14, pady=10, spacing3=4, height=6, wrap="word", relief="flat")
        self.tabs.add(self.log, text="Сообщения")
        self.log.tag_configure("error", foreground="#b52339")
        self.tokens = self.table("Лексемы", ["№", "Код", "Тип", "Лексема", "Строка", "Столбец"])
        self.tree = self.table("Дерево разбора", [], tree=True)
        self.symbols = self.table("Таблица символов", ["Имя", "Тип", "Вид", "Область", "Строка"])
        self.tokens.bind("<Double-1>", self.jump)
        self.input.tag_configure("error", background="#ffd6da", foreground="#a81932")
        self.input.bind("<<Modified>>", self.changed)
        for key, action in [("<F5>", self.run), ("<Control-o>", self.open_file),
                            ("<Control-s>", self.save), ("<Control-Return>", self.run)]:
            root.bind(key, lambda e, fn=action: fn())
        root.protocol("WM_DELETE_WINDOW", self.close)
        self.example()
        self.run()

    def editor(self, pair, title, editable=False):
        frame = tk.Frame(pair, bg="white")
        pair.add(frame, weight=1)
        caption = tk.StringVar(value=title)
        tk.Label(frame, textvariable=caption, anchor="w", bg="white", fg=BLUE,
                 font=("Segoe UI", 11, "bold"), padx=12, pady=8).grid(row=0, column=0, sticky="ew")
        box = tk.Text(frame, width=35, height=12, wrap="none", undo=editable,
                      font=("Consolas", 11), padx=10, pady=8, relief="flat",
                      bg="white" if editable else "#f8fbff", fg=INK, insertbackground=BLUE)
        box.grid(row=1, column=0, sticky="nsew")
        for orient, row, col, sticky in [("vertical", 1, 1, "ns"), ("horizontal", 2, 0, "ew")]:
            axis = "y" if orient == "vertical" else "x"
            scroll = ttk.Scrollbar(frame, orient=orient, command=getattr(box, axis + "view"))
            scroll.grid(row=row, column=col, sticky=sticky)
            box[axis + "scrollcommand"] = scroll.set
        frame.rowconfigure(1, weight=1)
        frame.columnconfigure(0, weight=1)
        menu = tk.Menu(box, tearoff=False)
        for name, event in [("Копировать", "Copy"), ("Вставить", "Paste"), ("Вырезать", "Cut")]:
            if editable or event == "Copy":
                menu.add_command(label=name, command=lambda ev=event: box.event_generate("<<" + ev + ">>"))
        box.bind("<Button-3>", lambda e: menu.tk_popup(e.x_root, e.y_root))
        return box, caption

    def table(self, title, columns, tree=False):
        frame = ttk.Frame(self.tabs)
        self.tabs.add(frame, text=title)
        view = ttk.Treeview(frame, columns=columns, show="tree" if tree else "headings", height=5)
        for col in columns:
            view.heading(col, text=col)
            view.column(col, width=210 if col == "Лексема" else 85, anchor="w")
        if tree:
            view.column("#0", width=1200)
        sy = ttk.Scrollbar(frame, command=view.yview)
        sx = ttk.Scrollbar(frame, orient="horizontal", command=view.xview)
        view.configure(yscrollcommand=sy.set, xscrollcommand=sx.set)
        sy.pack(side="right", fill="y")
        sx.pack(side="bottom", fill="x")
        view.pack(fill="both", expand=True)
        return view

    @staticmethod
    def write(widget, text):
        widget.configure(state="normal")
        widget.delete("1.0", "end")
        widget.insert("1.0", text)
        widget.configure(state="disabled")

    def reset(self):
        self.last = None
        self.save_button.configure(state="disabled")
        self.input.tag_remove("error", "1.0", "end")
        for view in (self.tokens, self.tree, self.symbols):
            view.delete(*view.get_children())
        self.write(self.output, "")
        self.write(self.log, "Нажмите F5 для трансляции.")
        self.status.set("Готово к трансляции")

    def changed(self, event):
        if self.input.edit_modified():
            self.input.edit_modified(False)
            self.dirty = True
            if self.last is not None:
                self.reset()

    def confirm(self):
        return not self.dirty or messagebox.askyesno("Исходный текст", "Отменить изменения в редакторе?")

    def load(self, text, path=None):
        self.input.delete("1.0", "end")
        self.input.insert("1.0", text)
        self.input.edit_reset()
        self.input.edit_modified(False)
        self.path = path
        self.dirty = False
        self.caption.set("Java   /   " + (path.name if path else "Исходный текст"))
        self.reset()
        self.tabs.select(0)

    def clear(self):
        if self.confirm():
            self.load("")

    def close(self):
        if self.confirm():
            self.root.destroy()

    def example(self):
        if self.confirm():
            self.read(EXAMPLE)

    def open_file(self):
        path = filedialog.askopenfilename(filetypes=[("Java", "*.java"), ("Текст", "*.txt"), ("Все", "*")])
        if path and self.confirm():
            self.read(Path(path))

    def read(self, path):
        try:
            self.load(path.read_text(encoding="utf-8-sig"), path)
        except (OSError, UnicodeError) as e:
            messagebox.showerror("Ошибка чтения", str(e))

    def save(self):
        if self.last is None or not self.last.success:
            return
        dest = filedialog.asksaveasfilename(defaultextension=".cs", initialfile="Program.cs",
                                            filetypes=[("C#", "*.cs")])
        if dest:
            try:
                if self.path and Path(dest).resolve() == self.path.resolve():
                    raise ValueError("Выберите другой файл, чтобы сохранить исходник Java")
                Path(dest).write_text(self.last.code, encoding="utf-8")
                self.status.set("Сохранено — " + dest)
            except (OSError, ValueError) as e:
                messagebox.showerror("Ошибка записи", str(e))

    def jump(self, event):
        row = self.tokens.identify_row(event.y)
        if row and self.last:
            t = self.last.tokens[int(row)]
            start = f"{t.line}.{t.col-1}"
            self.input.tag_remove("sel", "1.0", "end")
            self.input.tag_add("sel", start, start + f"+{len(t.value)}c")
            self.input.see(start)
            self.input.focus_set()

    def run(self):
        self.reset()
        r = self.last = translate(self.input.get("1.0", "end-1c"))
        for i, t in enumerate(r.tokens):
            self.tokens.insert("", "end", iid=str(i), values=(i+1, t.code, t.type, t.value, t.line, t.col))
        if r.tree:
            stack = [("", r.tree, 0)]
            while stack:
                parent, node, depth = stack.pop()
                label = node.label
                if node.token and label != node.token.value:
                    label += "  " + node.token.value
                item = self.tree.insert(parent, "end", text=label, open=depth < 3)
                stack.extend((item, child, depth+1) for child in reversed(node.children))
        for s in r.symbols:
            kind = ("final " if s.final else "") + s.kind
            name = s.name + ("(" + ", ".join(s.args) + ")" if s.kind == "метод" else "")
            self.symbols.insert("", "end", values=(name, s.type, kind, s.scope, s.line))
        self.write(self.output, r.code)
        self.write(self.log, "\n".join(r.stages + ([str(r.error)] if r.error else [])))
        self.tabs.select(0)
        if r.success:
            self.save_button.configure(state="normal")
            self.status.set(f"Трансляция завершена    •    Лексем — {len(r.tokens)}    •    Ошибок — 0")
        else:
            self.log.tag_add("error", "end-2l", "end")
            self.log.see("end")
            self.status.set("Трансляция остановлена    •    " + str(r.error))
            if hasattr(r.error, "line"):
                start = f"{r.error.line}.{r.error.col-1}"
                self.input.tag_add("error", start, start + " lineend +1c")
                self.input.mark_set("insert", start)
                self.input.see(start)
        return "break"


def launch():
    root = tk.Tk()
    TranslatorApp(root)
    root.mainloop()


if __name__ == "__main__":
    launch()
