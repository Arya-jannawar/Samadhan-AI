"""Windows launcher credential entry. Secrets live only in the process and local pipe."""

import tkinter as tk
from tkinter import ttk


def request_passwords(roles):
    root = tk.Tk()
    root.title("Samadhan AI - Account setup")
    root.resizable(False, False)
    panel = ttk.Frame(root, padding=18)
    panel.grid()
    ttk.Label(panel, text="Choose 12 to 128 characters for each password.").grid(
        row=0, column=0, columnspan=2, sticky="w", pady=(0, 10)
    )
    fields = []
    for role in roles:
        pair = []
        for label in (f"{role} password", f"Confirm {role.lower()} password"):
            row = panel.grid_size()[1]
            ttk.Label(panel, text=label).grid(row=row, column=0, sticky="w", padx=(0, 12))
            entry = ttk.Entry(panel, show="*", width=32, exportselection=False)
            entry.grid(row=row, column=1, pady=4)
            entry.bind("<<Copy>>", lambda _: "break")
            entry.bind("<<Cut>>", lambda _: "break")
            pair.append(entry)
        fields.append(pair)
    message = ttk.Label(panel, foreground="#9e2525")
    message.grid(columnspan=2, sticky="w", pady=6)
    result = None

    def submit():
        nonlocal result
        values = []
        for role, (first, confirmation) in zip(roles, fields, strict=True):
            value = first.get()
            if not 12 <= len(value) <= 128:
                message.configure(text=f"{role} password must have 12 to 128 characters.")
                first.focus_set()
                return
            if value != confirmation.get():
                message.configure(text=f"{role} passwords do not match.")
                confirmation.focus_set()
                return
            if value in values:
                message.configure(text="Choose different citizen and officer passwords.")
                first.focus_set()
                return
            values.append(value)
        result = values
        root.destroy()

    buttons = ttk.Frame(panel)
    buttons.grid(columnspan=2, sticky="e")
    ttk.Button(buttons, text="Cancel", command=root.destroy).pack(side="left", padx=6)
    ttk.Button(buttons, text="Submit", command=submit).pack(side="left")
    root.protocol("WM_DELETE_WINDOW", root.destroy)
    root.bind("<Escape>", lambda _: root.destroy())
    root.bind("<Return>", lambda _: submit())
    fields[0][0].focus_set()
    root.mainloop()
    return result
