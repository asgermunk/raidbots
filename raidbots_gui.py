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
import math
import threading
import subprocess
import webbrowser
import json
from datetime import datetime
import tkinter as tk
from tkinter import ttk, filedialog, scrolledtext, messagebox

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))

# Color scheme
COLORS = {
    'bg': '#1a1a2e',
    'bg_light': '#16213e',
    'bg_input': '#0f0f1a',
    'accent': '#e94560',
    'accent_hover': '#ff6b6b',
    'text': '#eaeaea',
    'text_dim': '#888899',
    'success': '#4ade80',
    'border': '#2a2a4a',
    'log_bg': '#0d0d14',
    'log_fg': '#c8c8d8',
}

COOKIE_FILE = os.path.join(SCRIPT_DIR, '.cookie')
OLDSIMS_DIR = os.path.join(SCRIPT_DIR, 'oldsims')
JOBS_DIR = os.path.join(SCRIPT_DIR, 'jobs')

# Raidbots tier iteration limits
TIER_LIMITS = {
    'free': 300_000,
    'rare': 2_000_000,
    'heirloom': 5_500_000,
    'epic': 16_000_000,
}
TIER_LABELS = {
    'free': '300K',
    'rare': '2M',
    'heirloom': '5.5M',
    'epic': '16M',
}
ITERATIONS_PER_COMBO = 5000  # Default for "smart" mode


class RaidbotsApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Raidbots Top Gear Splitter")
        self.geometry("1000x700")
        self.resizable(True, True)
        self.configure(bg=COLORS['bg'])
        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)  # Config + JSON row
        self.rowconfigure(3, weight=2)  # Log output
        self._top_link_url = None
        self._running = False
        self._current_step = 0
        self.json_file = tk.StringVar()  # For file browser option
        self._json_content = None  # Stores pasted JSON content
        self._setup_styles()
        self._build_ui()
        self._load_cookie()

    def _setup_styles(self):
        style = ttk.Style()
        style.theme_use('clam')

        # Configure colors for all widgets
        style.configure('.', background=COLORS['bg'], foreground=COLORS['text'])
        style.configure('TFrame', background=COLORS['bg'])
        style.configure('TLabel', background=COLORS['bg'], foreground=COLORS['text'],
                        font=('Segoe UI', 10))
        style.configure('TLabelframe', background=COLORS['bg'], foreground=COLORS['text'],
                        bordercolor=COLORS['border'], relief='flat')
        style.configure('TLabelframe.Label', background=COLORS['bg'], foreground=COLORS['accent'],
                        font=('Segoe UI', 11, 'bold'))

        # Entry styling
        style.configure('TEntry', fieldbackground=COLORS['bg_input'], foreground=COLORS['text'],
                        insertcolor=COLORS['text'], bordercolor=COLORS['border'],
                        lightcolor=COLORS['border'], darkcolor=COLORS['border'])
        style.map('TEntry', fieldbackground=[('focus', COLORS['bg_input'])])

        # Spinbox styling
        style.configure('TSpinbox', fieldbackground=COLORS['bg_input'], foreground=COLORS['text'],
                        arrowcolor=COLORS['text'], bordercolor=COLORS['border'])

        # Button styling
        style.configure('TButton', background=COLORS['bg_light'], foreground=COLORS['text'],
                        bordercolor=COLORS['border'], focuscolor=COLORS['accent'],
                        font=('Segoe UI', 10))
        style.map('TButton',
                  background=[('active', COLORS['border']), ('disabled', COLORS['bg'])],
                  foreground=[('disabled', COLORS['text_dim'])])

        # Accent button (Start Sim)
        style.configure('Accent.TButton', background=COLORS['accent'], foreground='white',
                        font=('Segoe UI', 11, 'bold'), padding=(20, 10))
        style.map('Accent.TButton',
                  background=[('active', COLORS['accent_hover']), ('disabled', COLORS['bg_light'])],
                  foreground=[('disabled', COLORS['text_dim'])])

        # Checkbutton styling
        style.configure('TCheckbutton', background=COLORS['bg'], foreground=COLORS['text'],
                        focuscolor=COLORS['bg'], font=('Segoe UI', 10))
        style.map('TCheckbutton', background=[('active', COLORS['bg'])])

        # Progress bar styling
        style.configure('Custom.Horizontal.TProgressbar',
                        troughcolor=COLORS['bg_light'],
                        background=COLORS['accent'],
                        bordercolor=COLORS['border'],
                        lightcolor=COLORS['accent'],
                        darkcolor=COLORS['accent'])

    # ------------------------------------------------------------------
    # UI construction
    # ------------------------------------------------------------------

    def _build_ui(self):
        # ── Header ─────────────────────────────────────────────────────
        header = ttk.Frame(self)
        header.grid(row=0, column=0, sticky='ew', padx=20, pady=(15, 8))

        title_label = tk.Label(header, text="⚔️ Raidbots Top Gear Splitter",
                               bg=COLORS['bg'], fg=COLORS['text'],
                               font=('Segoe UI', 16, 'bold'))
        title_label.pack(side='left')

        subtitle = tk.Label(header, text="Split large sims into smaller jobs",
                            bg=COLORS['bg'], fg=COLORS['text_dim'],
                            font=('Segoe UI', 9))
        subtitle.pack(side='left', padx=(15, 0), pady=(3, 0))

        # ── Main content row (Config + JSON side by side) ──────────────
        content_row = ttk.Frame(self)
        content_row.grid(row=1, column=0, sticky='nsew', padx=20, pady=5)
        content_row.columnconfigure(0, weight=1)
        content_row.columnconfigure(1, weight=1)
        content_row.rowconfigure(0, weight=1)

        # ── Configuration (left side) ──────────────────────────────────
        cfg = ttk.LabelFrame(content_row, text="  Configuration  ", padding=(12, 8))
        cfg.grid(row=0, column=0, sticky='nsew', padx=(0, 8))
        cfg.columnconfigure(1, weight=1)

        row = 0
        # Tier selection
        ttk.Label(cfg, text="Raidbots Tier").grid(row=row, column=0, sticky='w', pady=6)
        tier_frame = ttk.Frame(cfg)
        tier_frame.grid(row=row, column=1, sticky='w', padx=(10, 0), pady=6)
        
        self.tier = tk.StringVar(value='rare')
        self.tier_combo = ttk.Combobox(tier_frame, textvariable=self.tier,
                                       values=['free', 'rare', 'heirloom', 'epic'],
                                       state='readonly', width=8, font=('Segoe UI', 10))
        self.tier_combo.pack(side='left')
        
        # Tier limit label
        self.tier_limit_label = ttk.Label(tier_frame, text="(2M iterations)", 
                                          font=('Segoe UI', 9))
        self.tier_limit_label.pack(side='left', padx=(8, 0))
        self.tier_combo.bind('<<ComboboxSelected>>', self._on_tier_change)

        row += 1
        # Jobs info (auto-calculated, shown after JSON is loaded)
        ttk.Label(cfg, text="Jobs needed").grid(row=row, column=0, sticky='w', pady=6)
        self.jobs_info_label = ttk.Label(cfg, text="(load JSON to calculate)", 
                                         font=('Segoe UI', 9, 'italic'))
        self.jobs_info_label.grid(row=row, column=1, sticky='w', padx=(10, 0), pady=6)
        
        # Store calculated jobs (will be set when JSON is loaded)
        self.num_jobs = tk.IntVar(value=1)
        self.total_iterations = 0
        self.num_combinations = 0

        row += 1
        # Cookie
        ttk.Label(cfg, text="Session Cookie").grid(row=row, column=0, sticky='w', pady=6)
        cookie_frame = ttk.Frame(cfg)
        cookie_frame.grid(row=row, column=1, sticky='ew', padx=(10, 0), pady=6)
        cookie_frame.columnconfigure(0, weight=1)
        
        self.cookie = tk.StringVar()
        cookie_entry = ttk.Entry(cookie_frame, textvariable=self.cookie, font=('Consolas', 9),
                                 show='•')
        cookie_entry.grid(row=0, column=0, sticky='ew')
        
        self.save_cookie = tk.BooleanVar(value=True)
        ttk.Checkbutton(cookie_frame, text="Save", variable=self.save_cookie).grid(
            row=0, column=1, sticky='w', padx=(8, 0))

        row += 1
        # Show all combos checkbox
        self.show_all_combos = tk.BooleanVar(value=False)
        ttk.Checkbutton(cfg, text="Show all combos (default: top 10)",
                        variable=self.show_all_combos).grid(
            row=row, column=0, columnspan=2, sticky='w', pady=(6, 2))

        # ── JSON Input (right side) ────────────────────────────────────
        json_frame = ttk.LabelFrame(content_row, text="  JSON Input  ", padding=(10, 8))
        json_frame.grid(row=0, column=1, sticky='nsew', padx=(8, 0))
        json_frame.columnconfigure(0, weight=1)
        json_frame.rowconfigure(1, weight=1)

        # Input method selection row
        method_frame = ttk.Frame(json_frame)
        method_frame.grid(row=0, column=0, sticky='ew', pady=(0, 6))

        self.json_method = tk.StringVar(value='paste')
        
        ttk.Radiobutton(method_frame, text="Paste JSON", variable=self.json_method,
                        value='paste', command=self._toggle_json_method).pack(side='left')
        ttk.Radiobutton(method_frame, text="Load from file", variable=self.json_method,
                        value='file', command=self._toggle_json_method).pack(side='left', padx=(12, 0))

        # File browser row (hidden by default)
        self.file_frame = ttk.Frame(json_frame)
        self.file_frame.grid(row=1, column=0, sticky='ew')
        self.file_frame.columnconfigure(0, weight=1)
        self.file_frame.grid_remove()  # Hidden initially

        file_entry = ttk.Entry(self.file_frame, textvariable=self.json_file, font=('Consolas', 9))
        file_entry.grid(row=0, column=0, sticky='ew', padx=(0, 8))
        ttk.Button(self.file_frame, text="Browse...", command=self._browse_json).grid(row=0, column=1)

        # Paste area (shown by default)
        self.paste_frame = ttk.Frame(json_frame)
        self.paste_frame.grid(row=1, column=0, sticky='nsew')
        self.paste_frame.columnconfigure(0, weight=1)
        self.paste_frame.rowconfigure(0, weight=1)

        # JSON status display
        self.json_status_frame = tk.Frame(self.paste_frame, bg=COLORS['bg_input'])
        self.json_status_frame.grid(row=0, column=0, sticky='nsew')
        self.json_status_frame.columnconfigure(0, weight=1)
        self.json_status_frame.rowconfigure(0, weight=1)

        self.json_status_var = tk.StringVar(value="No JSON loaded")
        self.json_status_label = tk.Label(
            self.json_status_frame, textvariable=self.json_status_var,
            bg=COLORS['bg_input'], fg=COLORS['text_dim'],
            font=('Segoe UI', 10), anchor='center')
        self.json_status_label.grid(row=0, column=0, sticky='nsew')

        # Buttons below the status area
        btn_frame = ttk.Frame(self.paste_frame)
        btn_frame.grid(row=1, column=0, pady=(8, 0))
        ttk.Button(btn_frame, text="📋 Paste from Clipboard", command=self._paste_json).pack(side='left', padx=5)
        ttk.Button(btn_frame, text="🗑 Clear", command=self._clear_json).pack(side='left', padx=5)

        # ── Controls ───────────────────────────────────────────────────
        controls = ttk.Frame(self)
        controls.grid(row=2, column=0, sticky='ew', padx=20, pady=8)

        self.btn_start = ttk.Button(controls, text="▶  Start Sim", style='Accent.TButton',
                                    command=self._run_full_flow)
        self.btn_start.pack(side='left')

        ttk.Button(controls, text="🗑  Clean Old Sims", command=self._clean_old_sims).pack(
            side='left', padx=(10, 0))

        # Progress section
        progress_frame = ttk.Frame(controls)
        progress_frame.pack(side='left', fill='x', expand=True, padx=(20, 0))

        self.status_var = tk.StringVar(value="Ready")
        self.status_label = tk.Label(progress_frame, textvariable=self.status_var,
                                     bg=COLORS['bg'], fg=COLORS['text_dim'],
                                     font=('Segoe UI', 9))
        self.status_label.pack(anchor='w')

        self.progress = ttk.Progressbar(progress_frame, style='Custom.Horizontal.TProgressbar',
                                        mode='determinate', length=300)
        self.progress.pack(fill='x', pady=(3, 0))

        # ── Log output ─────────────────────────────────────────────────
        log_frame = ttk.LabelFrame(self, text="  Output Log  ", padding=(10, 5))
        log_frame.grid(row=3, column=0, sticky='nsew', padx=20, pady=(5, 15))
        log_frame.columnconfigure(0, weight=1)
        log_frame.rowconfigure(0, weight=1)

        self.log = scrolledtext.ScrolledText(
            log_frame, state='disabled', wrap='word',
            font=('Consolas', 9), background=COLORS['log_bg'], foreground=COLORS['log_fg'],
            insertbackground='white', relief='flat', borderwidth=0,
            padx=10, pady=8)
        self.log.grid(row=0, column=0, sticky='nsew')

        # ── Report link ────────────────────────────────────────────────
        link_frame = ttk.Frame(self)
        link_frame.grid(row=4, column=0, sticky='ew', padx=20, pady=(0, 10))

        self.link_var = tk.StringVar()
        self.link_label = tk.Label(link_frame, textvariable=self.link_var,
                                   bg=COLORS['bg'], fg=COLORS['success'],
                                   cursor='hand2', font=('Segoe UI', 10, 'underline'))
        self.link_label.pack(side='left')
        self.link_label.bind('<Button-1>', self._open_link)

    def _paste_json(self):
        """Paste JSON from clipboard and validate it."""
        try:
            content = self.clipboard_get()
        except tk.TclError:
            messagebox.showerror("Clipboard Empty", "No text found in clipboard.")
            return
        
        if not content.strip():
            messagebox.showerror("Clipboard Empty", "No text found in clipboard.")
            return
        
        # Validate JSON
        try:
            data = json.loads(content)
        except json.JSONDecodeError as e:
            messagebox.showerror("Invalid JSON", f"Clipboard content is not valid JSON:\n{e}")
            return
        
        # Store content and update display
        self._json_content = content
        
        # Parse iteration info and calculate jobs needed
        self._parse_json_for_iterations(data)
        
        # Show summary info
        char_count = len(content)
        combos = data.get('optimize', {}).get('numCombinations', 0)
        char_name = data.get('character', {}).get('name', 'Unknown')
        
        if combos > 0:
            iterations_str = f"{self.total_iterations:,}" if self.total_iterations else "?"
            self.json_status_var.set(f"✓ {char_name}: {combos:,} combos (~{iterations_str} iterations)")
        else:
            self.json_status_var.set(f"✓ JSON loaded: {char_count:,} chars")
        self.json_status_label.config(fg=COLORS['success'])

    def _clear_json(self):
        """Clear the stored JSON content."""
        self._json_content = None
        self.num_combinations = 0
        self.total_iterations = 0
        self._update_jobs_calculation()
        self.json_status_var.set("No JSON loaded")
        self.json_status_label.config(fg=COLORS['text_dim'])

    def _toggle_json_method(self):
        """Toggle between paste and file input methods."""
        if self.json_method.get() == 'paste':
            self.file_frame.grid_remove()
            self.paste_frame.grid(row=1, column=0, sticky='nsew')
        else:
            self.paste_frame.grid_remove()
            self.file_frame.grid(row=1, column=0, sticky='ew')

    def _on_tier_change(self, event=None):
        """Update tier limit label and recalculate jobs when tier changes."""
        tier = self.tier.get()
        self.tier_limit_label.config(text=f"({TIER_LABELS[tier]} iterations)")
        self._update_jobs_calculation()

    def _update_jobs_calculation(self):
        """Calculate and display the number of jobs needed based on iterations."""
        if self.num_combinations <= 0:
            self.jobs_info_label.config(text="(load JSON to calculate)",
                                        font=('Segoe UI', 9, 'italic'))
            self.num_jobs.set(1)
            return
        
        tier = self.tier.get()
        max_iterations = TIER_LIMITS[tier]
        
        # Calculate jobs needed based on iterations
        if self.total_iterations <= max_iterations:
            jobs_needed = 1
            status_text = f"1 job ({self.total_iterations:,} / {TIER_LABELS[tier]})"
            status_color = COLORS['success']
        else:
            jobs_needed = math.ceil(self.total_iterations / max_iterations)
            per_job = self.total_iterations // jobs_needed
            # Cap at max splittable items (number of enhancements) if we know it
            if hasattr(self, '_max_splittable') and self._max_splittable > 0:
                if jobs_needed > self._max_splittable:
                    status_text = f"{self._max_splittable} jobs (max: {self._max_splittable} gear combos)"
                    status_color = COLORS['accent']
                    jobs_needed = self._max_splittable
                else:
                    status_text = f"{jobs_needed} jobs (~{per_job:,} each)"
                    status_color = COLORS['accent']
            else:
                status_text = f"{jobs_needed} jobs (~{per_job:,} each)"
                status_color = COLORS['accent']
        
        self.num_jobs.set(jobs_needed)
        self.jobs_info_label.config(text=status_text, font=('Segoe UI', 9, 'bold'),
                                    foreground=status_color)

    def _parse_json_for_iterations(self, json_data):
        """Extract iteration info from JSON data."""
        try:
            optimize = json_data.get('optimize', {})
            self.num_combinations = optimize.get('numCombinations', 0)
            iterations_setting = json_data.get('iterations', 'smart')
            
            if isinstance(iterations_setting, int):
                self.total_iterations = self.num_combinations * iterations_setting
            else:
                # "smart" mode uses ~5000 iterations per combo
                self.total_iterations = self.num_combinations * ITERATIONS_PER_COMBO
            
            # Gear-based splitting: max jobs = product of single-slot item counts
            # Single slots are slots with >1 item that aren't rings/trinkets
            gear = optimize.get('gear', {})
            single_slot_combos = 1
            dual_slot_types = {'rings', 'trinkets'}
            for slot, items in gear.items():
                if isinstance(items, list) and len(items) > 1:
                    if slot.lower() not in dual_slot_types:
                        single_slot_combos *= len(items)
            self._max_splittable = single_slot_combos if single_slot_combos > 1 else 1
            
            self._update_jobs_calculation()
        except Exception:
            self.num_combinations = 0
            self.total_iterations = 0
            self._max_splittable = 0
            self._update_jobs_calculation()

    def _browse_json(self):
        """Open file dialog to select JSON file."""
        path = filedialog.askopenfilename(
            title="Select Top Gear JSON",
            filetypes=[("JSON files", "*.json"), ("All files", "*.*")]
        )
        if path:
            self.json_file.set(path)

    # ------------------------------------------------------------------
    # JSON handling
    # ------------------------------------------------------------------

    def _get_json_path(self):
        """Get JSON file path - either from file browser or save pasted content."""
        if self.json_method.get() == 'file':
            # Using file browser
            path = self.json_file.get().strip()
            if not path:
                return None
            if not os.path.isfile(path):
                messagebox.showerror("File not found", f"Cannot find file:\n{path}")
                return None
            # Validate JSON
            try:
                with open(path, 'r') as f:
                    json.load(f)
            except json.JSONDecodeError as e:
                messagebox.showerror("Invalid JSON", f"The file contains invalid JSON:\n{e}")
                return None
            return path
        else:
            # Using paste - get from stored content
            content = self._json_content
            
            if not content:
                return None
            
            # Create oldsims directory if needed
            os.makedirs(OLDSIMS_DIR, exist_ok=True)
            
            # Generate filename with timestamp
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            filename = f"sim_{timestamp}.json"
            filepath = os.path.join(OLDSIMS_DIR, filename)
            
            # Save the file
            with open(filepath, 'w') as f:
                f.write(content)
            
            return filepath

    def _clean_old_sims(self):
        """Delete all files in the oldsims folder."""
        if not os.path.exists(OLDSIMS_DIR):
            messagebox.showinfo("Clean Old Sims", "No old sims folder found.")
            return
        
        files = [f for f in os.listdir(OLDSIMS_DIR) if f.endswith('.json')]
        if not files:
            messagebox.showinfo("Clean Old Sims", "No old sim files to clean.")
            return
        
        result = messagebox.askyesno(
            "Clean Old Sims",
            f"Delete {len(files)} old sim file(s)?\n\nThis cannot be undone."
        )
        
        if result:
            for f in files:
                try:
                    os.remove(os.path.join(OLDSIMS_DIR, f))
                except Exception:
                    pass
            messagebox.showinfo("Clean Old Sims", f"Deleted {len(files)} file(s).")

    # ------------------------------------------------------------------
    # Cookie persistence
    # ------------------------------------------------------------------

    def _load_cookie(self):
        """Load saved cookie from file if it exists."""
        if os.path.exists(COOKIE_FILE):
            try:
                with open(COOKIE_FILE, 'r') as f:
                    saved_cookie = f.read().strip()
                if saved_cookie:
                    self.cookie.set(saved_cookie)
            except Exception:
                pass

    def _save_cookie(self):
        """Save cookie to file if save option is enabled."""
        if self.save_cookie.get():
            try:
                with open(COOKIE_FILE, 'w') as f:
                    f.write(self.cookie.get().strip())
            except Exception:
                pass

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
    # Full flow: Split -> Submit -> Poll -> Merge
    # ------------------------------------------------------------------

    def _run_full_flow(self):
        """Run the entire flow: split, submit, poll, merge."""
        cookie = self.cookie.get().strip()

        if not cookie:
            messagebox.showerror("Missing cookie", "Please paste your browser cookie.")
            return

        # Get JSON path (from file or paste area)
        json_path = self._get_json_path()
        if not json_path:
            messagebox.showerror("Missing JSON", "Please provide a JSON file or paste JSON content.")
            return

        # Save cookie if option is enabled
        self._save_cookie()

        self._log_clear()
        self.link_var.set("")
        self._top_link_url = None
        self._running = True
        self._current_step = 0
        self.progress['value'] = 0
        self.btn_start.configure(state='disabled')

        # Step 1: Split
        self._run_split(json_path, cookie)

    def _update_progress(self, step, status):
        self._current_step = step
        self.progress['value'] = (step / 4) * 100
        self.status_var.set(status)
        self.status_label.configure(fg=COLORS['text'])

    def _run_split(self, json_path, cookie):
        self._update_progress(0.5, "Step 1/4: Splitting…")

        args = [
            os.path.join(SCRIPT_DIR, 'raidbots_splitter.py'),
            json_path,
            '--tier', self.tier.get(),
            '--output-dir', JOBS_DIR,
        ]

        def _done(success):
            if not success:
                self._flow_failed("Split failed. Check the output above.")
                return
            self._run_submit(cookie)

        self._run_subprocess(args, _done)

    def _run_submit(self, cookie):
        self._update_progress(1.5, "Step 2/4: Submitting jobs…")

        args = [
            os.path.join(SCRIPT_DIR, 'raidbots_submitter.py'),
            JOBS_DIR,
            '--cookie', cookie,
        ]

        def _done(success):
            if not success:
                self._flow_failed("Submit failed. Check the output above.")
                return
            self._run_poll(cookie)

        self._run_subprocess(args, _done)

    def _run_poll(self, cookie):
        self._update_progress(2.5, "Step 3/4: Waiting for sims to complete…")

        args = [
            os.path.join(SCRIPT_DIR, 'raidbots_submitter.py'),
            JOBS_DIR,
            '--cookie', cookie,
            '--poll',
        ]

        def _done(success):
            if not success:
                self._flow_failed("Polling failed or a sim errored. Check output above.")
                return
            self._run_merge(cookie)

        self._run_subprocess(args, _done)

    def _run_merge(self, cookie):
        self._update_progress(3.5, "Step 4/4: Downloading & merging results…")

        args = [
            os.path.join(SCRIPT_DIR, 'raidbots_merger.py'),
            JOBS_DIR,
            '--cookie', cookie,
        ]
        if not self.show_all_combos.get():
            args.extend(['--top', '10'])

        def _done(success):
            self._running = False
            self.btn_start.configure(state='normal')
            if success:
                self.progress['value'] = 100
                self.status_var.set("✓ Complete!")
                self.status_label.configure(fg=COLORS['success'])
                self._extract_link()
            else:
                self.status_var.set("Merge failed. Check the output above.")
                self.status_label.configure(fg=COLORS['accent'])

        self._run_subprocess(args, _done)

    def _flow_failed(self, message):
        self._running = False
        self.btn_start.configure(state='normal')
        self.status_var.set(message)
        self.status_label.configure(fg=COLORS['accent'])

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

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
