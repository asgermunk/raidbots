#!/usr/bin/env python3
"""
raidbots_gui.py
---------------
GUI wrapper for raidbots_splitter.py, raidbots_submitter.py, and raidbots_merger.py.

Usage:
    python raidbots_gui.py
"""

import os
import sys
import threading
import subprocess
import webbrowser
import tkinter as tk
from tkinter import ttk, filedialog, scrolledtext, messagebox

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))


class RaidbotsApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Raidbots Splitter & Merger")
        self.geometry("860x680")
        self.resizable(True, True)
        self.columnconfigure(0, weight=1)
        self.rowconfigure(2, weight=1)
        self._top_link_url = None
        self._build_ui()

    # ------------------------------------------------------------------
    # UI construction
    # ------------------------------------------------------------------

    def _build_ui(self):
        p = {'padx': 8, 'pady': 5}

        # ── Configuration ──────────────────────────────────────────────
        cfg = ttk.LabelFrame(self, text="Configuration")
        cfg.grid(row=0, column=0, sticky='ew', padx=12, pady=(10, 4))
        cfg.columnconfigure(1, weight=1)

        ttk.Label(cfg, text="Input JSON:").grid(row=0, column=0, sticky='w', **p)
        self.json_path = tk.StringVar()
        ttk.Entry(cfg, textvariable=self.json_path).grid(row=0, column=1, sticky='ew', **p)
        ttk.Button(cfg, text="Browse…", command=self._browse_json).grid(row=0, column=2, **p)

        ttk.Label(cfg, text="Jobs dir:").grid(row=1, column=0, sticky='w', **p)
        self.output_dir = tk.StringVar(value=os.path.join(os.getcwd(), 'jobs'))
        ttk.Entry(cfg, textvariable=self.output_dir).grid(row=1, column=1, sticky='ew', **p)
        ttk.Button(cfg, text="Browse…", command=self._browse_output).grid(row=1, column=2, **p)

        ttk.Label(cfg, text="Split into N jobs:").grid(row=2, column=0, sticky='w', **p)
        self.num_jobs = tk.IntVar(value=3)
        ttk.Spinbox(cfg, from_=1, to=50, textvariable=self.num_jobs, width=6).grid(
            row=2, column=1, sticky='w', **p)

        ttk.Label(cfg, text="Cookie:").grid(row=3, column=0, sticky='w', **p)
        self.cookie = tk.StringVar()
        ttk.Entry(cfg, textvariable=self.cookie).grid(
            row=3, column=1, columnspan=2, sticky='ew', **p)

        # ── Buttons ────────────────────────────────────────────────────
        btns = ttk.Frame(self)
        btns.grid(row=1, column=0, sticky='ew', padx=12, pady=4)

        self.btn_split = ttk.Button(btns, text="1 · Split", width=14,
                                    command=self._run_split)
        self.btn_split.pack(side='left', padx=(0, 6))

        self.btn_submit = ttk.Button(btns, text="2 · Submit All", width=14,
                                     command=self._run_submit, state='disabled')
        self.btn_submit.pack(side='left', padx=6)

        self.btn_merge = ttk.Button(btns, text="3 · Merge Results", width=16,
                                    command=self._run_merge, state='disabled')
        self.btn_merge.pack(side='left', padx=6)

        self.status_var = tk.StringVar(value="Ready.")
        ttk.Label(btns, textvariable=self.status_var, foreground='gray').pack(
            side='left', padx=14)

        # ── Log output ─────────────────────────────────────────────────
        log_frame = ttk.LabelFrame(self, text="Output")
        log_frame.grid(row=2, column=0, sticky='nsew', padx=12, pady=4)
        log_frame.columnconfigure(0, weight=1)
        log_frame.rowconfigure(0, weight=1)

        self.log = scrolledtext.ScrolledText(
            log_frame, state='disabled', wrap='word',
            font=('Consolas', 9), background='#1e1e1e', foreground='#d4d4d4',
            insertbackground='white')
        self.log.grid(row=0, column=0, sticky='nsew', padx=4, pady=4)

        # ── Report link ────────────────────────────────────────────────
        link_frame = ttk.Frame(self)
        link_frame.grid(row=3, column=0, sticky='ew', padx=12, pady=(2, 8))

        self.link_var = tk.StringVar()
        self.link_label = ttk.Label(link_frame, textvariable=self.link_var,
                                    foreground='#4a9eff', cursor='hand2',
                                    font=('Segoe UI', 9, 'underline'))
        self.link_label.pack(side='left')
        self.link_label.bind('<Button-1>', self._open_link)

    # ------------------------------------------------------------------
    # File pickers
    # ------------------------------------------------------------------

    def _browse_json(self):
        path = filedialog.askopenfilename(
            filetypes=[("JSON files", "*.json"), ("All files", "*.*")])
        if path:
            self.json_path.set(path)

    def _browse_output(self):
        path = filedialog.askdirectory()
        if path:
            self.output_dir.set(path)

    # ------------------------------------------------------------------
    # Log helpers
    # ------------------------------------------------------------------

    def _log_write(self, text):
        self.log.configure(state='normal')
        self.log.insert('end', text)
        self.log.see('end')
        self.log.configure(state='disabled')

    def _log_clear(self):
        self.log.configure(state='normal')
        self.log.delete('1.0', 'end')
        self.log.configure(state='disabled')

    # ------------------------------------------------------------------
    # Subprocess runner
    # ------------------------------------------------------------------

    def _run_subprocess(self, args, on_done):
        """Stream a script's output to the log, then call on_done(success)."""
        def _target():
            try:
                proc = subprocess.Popen(
                    [sys.executable] + args,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                )
                for line in proc.stdout:
                    self.after(0, self._log_write, line)
                proc.wait()
                self.after(0, on_done, proc.returncode == 0)
            except Exception as e:
                self.after(0, self._log_write, f"\nERROR launching process: {e}\n")
                self.after(0, on_done, False)

        threading.Thread(target=_target, daemon=True).start()

    # ------------------------------------------------------------------
    # Button handlers
    # ------------------------------------------------------------------

    def _run_split(self):
        json_path = self.json_path.get().strip()
        if not json_path:
            messagebox.showerror("Missing input", "Please select an input JSON file.")
            return

        self._log_clear()
        self.link_var.set("")
        self._top_link_url = None
        self._set_buttons(split=False, submit=False, merge=False)
        self.status_var.set("Splitting…")

        args = [
            os.path.join(SCRIPT_DIR, 'raidbots_splitter.py'),
            json_path,
            '--jobs', str(self.num_jobs.get()),
            '--output-dir', self.output_dir.get(),
        ]

        def _done(success):
            self._set_buttons(split=True, submit=success, merge=False)
            self.status_var.set(
                "Split complete — fill in your cookie and click Submit All."
                if success else "Split failed. Check the output above.")

        self._run_subprocess(args, _done)

    def _run_submit(self):
        cookie = self.cookie.get().strip()
        if not cookie:
            messagebox.showerror("Missing cookie", "Please paste your browser cookie.")
            return

        self._set_buttons(split=False, submit=False, merge=False)
        self.status_var.set("Submitting jobs…")

        args = [
            os.path.join(SCRIPT_DIR, 'raidbots_submitter.py'),
            self.output_dir.get(),
            '--cookie', cookie,
        ]

        def _done(success):
            if not success:
                self._set_buttons(split=True, submit=True, merge=False)
                self.status_var.set("Submit failed. Check the output above.")
                return
            self._set_buttons(split=True, submit=False, merge=False)
            self.status_var.set("Jobs submitted — polling for completion…")
            self._run_poll(cookie)

        self._run_subprocess(args, _done)

    def _run_poll(self, cookie):
        poll_args = [
            os.path.join(SCRIPT_DIR, 'raidbots_submitter.py'),
            self.output_dir.get(),
            '--cookie', cookie,
            '--poll',
        ]

        def _done(success):
            self._set_buttons(split=True, submit=True, merge=success)
            self.status_var.set(
                "All sims complete — click Merge Results!"
                if success else "Polling failed or a sim errored. Check output above.")

        self._run_subprocess(poll_args, _done)

    def _run_merge(self):
        cookie = self.cookie.get().strip()
        if not cookie:
            messagebox.showerror("Missing cookie", "Please paste your browser cookie.")
            return

        self.link_var.set("")
        self._top_link_url = None
        self._set_buttons(split=False, submit=False, merge=False)
        self.status_var.set("Downloading & merging results…")

        args = [
            os.path.join(SCRIPT_DIR, 'raidbots_merger.py'),
            self.output_dir.get(),
            '--cookie', cookie,
        ]

        def _done(success):
            self._set_buttons(split=True, submit=True, merge=True)
            if success:
                self.status_var.set("Merge complete!")
                self._extract_link()
            else:
                self.status_var.set("Merge failed. Check the output above.")

        self._run_subprocess(args, _done)

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _set_buttons(self, split, submit, merge):
        self.btn_split.configure(state='normal' if split else 'disabled')
        self.btn_submit.configure(state='normal' if submit else 'disabled')
        self.btn_merge.configure(state='normal' if merge else 'disabled')

    def _extract_link(self):
        log_text = self.log.get('1.0', 'end')
        for line in log_text.splitlines():
            if 'Top combo report:' in line:
                url = line.split('Top combo report:')[-1].strip()
                self._top_link_url = url
                self.link_var.set(f"Top combo report: {url}  (click to open)")
                break

    def _open_link(self, _event=None):
        if self._top_link_url:
            webbrowser.open(self._top_link_url)


if __name__ == '__main__':
    app = RaidbotsApp()
    app.mainloop()
