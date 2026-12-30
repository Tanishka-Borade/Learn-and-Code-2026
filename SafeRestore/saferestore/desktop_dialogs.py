"""Small dialogs used by the SafeRestore window."""

import tkinter as tk
from pathlib import Path
from tkinter import messagebox, ttk


class WindowOverwrite:
    """Asks in a dialog before an existing file is replaced."""

    def confirm_overwrite(self, target_path: Path) -> bool:
        """Return True when the existing target may be overwritten."""
        return bool(
            messagebox.askyesno("Overwrite", f"Overwrite existing file {target_path}?")
        )


def ask_text(
    root: tk.Tk, title: str, prompt: str, initial: str = ""
) -> str | None:
    """Ask for one line of text. Return None when the dialog is cancelled."""
    dialog = tk.Toplevel(root)
    dialog.title(title)
    dialog.transient(root)
    dialog.grab_set()
    ttk.Label(dialog, text=prompt).pack(padx=12, pady=8)
    value = tk.StringVar(value=initial)
    entry = ttk.Entry(dialog, textvariable=value, width=48)
    entry.pack(padx=12)
    entry.focus_set()
    answer: dict[str, str | None] = {"value": None}

    def accept() -> None:
        answer["value"] = value.get().strip()
        dialog.destroy()

    def cancel() -> None:
        dialog.destroy()

    buttons = ttk.Frame(dialog)
    buttons.pack(pady=8)
    ttk.Button(buttons, text="OK", command=accept).pack(side=tk.LEFT, padx=4)
    ttk.Button(buttons, text="Cancel", command=cancel).pack(side=tk.LEFT, padx=4)
    dialog.wait_window()
    return answer["value"]


def ask_int(
    root: tk.Tk,
    title: str,
    prompt: str,
    initial: int | None = None,
    required: bool = True,
) -> int | None:
    """Ask for a whole number. Return None when cancelled or left blank."""
    text = ask_text(root, title, prompt, "" if initial is None else str(initial))
    if text is None or text == "":
        if required and text == "":
            messagebox.showerror("SafeRestore", f"{prompt} must be a number.")
        return None
    if not text.isdigit():
        messagebox.showerror("SafeRestore", f"{prompt} must be a number.")
        return None
    return int(text)


def ask_choice(
    root: tk.Tk, title: str, prompt: str, choices: tuple[str, ...]
) -> str | None:
    """Ask the user to pick one labelled choice."""
    dialog = tk.Toplevel(root)
    dialog.title(title)
    dialog.transient(root)
    dialog.grab_set()
    ttk.Label(dialog, text=prompt).pack(padx=12, pady=8)
    choice = tk.StringVar(value=choices[0])
    for item in choices:
        ttk.Radiobutton(dialog, text=item, variable=choice, value=item).pack(
            anchor=tk.W, padx=16
        )
    answer: dict[str, str | None] = {"value": None}

    def accept() -> None:
        answer["value"] = choice.get()
        dialog.destroy()

    def cancel() -> None:
        dialog.destroy()

    buttons = ttk.Frame(dialog)
    buttons.pack(pady=8)
    ttk.Button(buttons, text="OK", command=accept).pack(side=tk.LEFT, padx=4)
    ttk.Button(buttons, text="Cancel", command=cancel).pack(side=tk.LEFT, padx=4)
    dialog.wait_window()
    return answer["value"]
