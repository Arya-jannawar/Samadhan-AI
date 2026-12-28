"""Offline Windows Tk and launcher regression. Run with python tools/test_password_dialog.py."""

import contextlib
import io
import secrets
import sys
import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from tkinter import ttk
from unittest.mock import patch

import password_dialog
import start_local


def dialog(roles, interact):
    create = tk.Tk
    errors = []

    def build():
        root = create()

        def exercise():
            def widgets(parent):
                for child in parent.winfo_children():
                    yield child
                    yield from widgets(child)

            all_widgets = list(widgets(root))
            fields = [w for w in all_widgets if isinstance(w, ttk.Entry)]
            buttons = {w.cget("text"): w for w in all_widgets if isinstance(w, ttk.Button)}
            try:
                assert all(w.cget("show") == "*" for w in fields)
                interact(root, fields, buttons)
            except BaseException as exc:
                errors.append(exc)
                root.destroy()

        root.after(50, exercise)
        return root

    with patch.object(tk, "Tk", build):
        result = password_dialog.request_passwords(roles)
    if errors:
        raise errors[0]
    return result


class DialogTests(unittest.TestCase):
    def test_validation_and_submission(self):
        citizen, officer = secrets.token_urlsafe(24), secrets.token_urlsafe(24)

        def interact(root, fields, buttons):
            for values in [
                (citizen[:11],) * 4,
                (citizen * 5,) * 4,
                (citizen, officer, officer, officer),
                (citizen,) * 4,
                (citizen, citizen, officer, citizen),
            ]:
                for field, value in zip(fields, values, strict=True):
                    field.delete(0, "end")
                    field.insert(0, value)
                buttons["Submit"].invoke()
                self.assertTrue(root.winfo_exists())
            for field, value in zip(fields, (citizen, citizen, officer, officer), strict=True):
                field.delete(0, "end")
                field.insert(0, value)
            buttons["Submit"].invoke()

        result = dialog(("Citizen", "Officer"), interact)
        self.assertTrue(result == [citizen, officer])

    def test_cancel_and_close(self):
        for close in (False, True):

            def interact(root, fields, buttons, close=close):
                fields[0].insert(0, secrets.token_urlsafe())
                if close:
                    root.tk.call(root.protocol("WM_DELETE_WINDOW"))
                else:
                    buttons["Cancel"].invoke()

            self.assertIsNone(dialog(("Officer",), interact))

    def test_cancel_before_any_database_changes(self):
        with tempfile.TemporaryDirectory() as temp:
            target = Path(temp) / "untouched"
            for option in ("--new-rehearsal", "--provision-staff"):
                with (
                    patch.object(start_local, "DEFAULT", target),
                    patch.object(sys, "argv", ["launcher", option]),
                    patch.object(password_dialog, "request_passwords", return_value=None),
                    self.assertRaises(SystemExit),
                    contextlib.redirect_stderr(io.StringIO()),
                ):
                    start_local.main()
            self.assertFalse(target.exists())
            self.assertEqual(list(Path(temp).iterdir()), [])


if __name__ == "__main__":
    unittest.main()
