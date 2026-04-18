from __future__ import annotations

import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

ROOT = Path(__file__).resolve().parents[1]
VENDOR = ROOT / ".vendor"
ASSETS = ROOT / "assets"
if VENDOR.exists():
    sys.path.insert(0, str(VENDOR))

from can_checker_core import (
    BUS_NAMES,
    AnalysisResult,
    analyze_with_dbc_map,
    auto_map_channels,
    display_channel,
    export_reports,
    load_dbc_map,
    scan_blf_overview,
    summary_lines,
    visible_channel_values,
)


BG = "#071522"
SURFACE = "#0d2030"
SURFACE_ALT = "#11293d"
SURFACE_SOFT = "#17344d"
BORDER = "#234660"
TEXT = "#eef6ff"
MUTED = "#8da5ba"
CYAN = "#57c7ff"
TEAL = "#22d3b6"
GREEN = "#37d67a"
AMBER = "#ffbf47"
ORANGE = "#ff8a28"
PURPLE = "#9a67ea"
RED = "#ff6a6a"
BLUE = "#3c8cff"
CARD_FAIL = "#3a1f2b"
CARD_PASS = "#163227"


class CheckerApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("CAN BLF DBC Checker")
        self.root.geometry("1540x960")
        self.root.minsize(1260, 820)
        self.root.configure(bg=BG)

        self.blf_var = tk.StringVar()
        self.export_dir_var = tk.StringVar()
        self.include_extended_var = tk.BooleanVar(value=True)
        self.fast_scan_var = tk.BooleanVar(value=True)
        self.quick_export_var = tk.BooleanVar(value=False)
        self.status_var = tk.StringVar(value="Load BLF and DBC files to begin.")
        self.dbc_vars = {bus_name: tk.StringVar() for bus_name in BUS_NAMES}
        self.result: AnalysisResult | None = None

        self.bus_filter_var = tk.StringVar(value="All")
        self.message_status_filter = tk.StringVar(value="All")
        self.signal_status_filter = tk.StringVar(value="All")
        self.issue_status_filter = tk.StringVar(value="All")
        self.search_var = tk.StringVar()

        self.stat_vars = {
            "mapped": tk.StringVar(value="0"),
            "message_fail": tk.StringVar(value="0"),
            "signal_fail": tk.StringVar(value="0"),
            "issues": tk.StringVar(value="0"),
        }

        self.dbc_card_refs: dict[str, dict[str, tk.Label]] = {}
        self.channel_card_refs: dict[int, dict[str, tk.Label]] = {}
        self.raw_to_visible_channel: dict[int, int] = {}
        self.brand_image: tk.PhotoImage | None = None

        self._setup_style()
        self._apply_window_branding()
        self._build_layout()

    def _apply_window_branding(self) -> None:
        png_path = ASSETS / "brand.png"
        if png_path.exists():
            self.brand_image = tk.PhotoImage(file=str(png_path))
            self.root.iconphoto(True, self.brand_image)

    def _setup_style(self) -> None:
        style = ttk.Style()
        style.theme_use("clam")
        style.configure(".", background=BG, foreground=TEXT, fieldbackground=SURFACE_ALT)
        style.configure("Treeview", background=SURFACE, fieldbackground=SURFACE, foreground=TEXT, rowheight=28, borderwidth=0)
        style.configure("Treeview.Heading", background=SURFACE_SOFT, foreground=CYAN, font=("Segoe UI Semibold", 9))
        style.map("Treeview.Heading", background=[("active", SURFACE_SOFT)])
        style.configure("TCombobox", fieldbackground=SURFACE_ALT, background=SURFACE_ALT, foreground=TEXT)
        style.configure("TNotebook", background=BG, borderwidth=0)
        style.configure("TNotebook.Tab", background=SURFACE_ALT, foreground=MUTED, padding=(14, 9))
        style.map("TNotebook.Tab", background=[("selected", SURFACE)], foreground=[("selected", TEXT)])

    def _build_layout(self) -> None:
        outer = tk.Frame(self.root, bg=BG)
        outer.pack(fill="both", expand=True)

        canvas = tk.Canvas(outer, bg=BG, highlightthickness=0)
        scroll_y = ttk.Scrollbar(outer, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=scroll_y.set)
        scroll_y.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)

        self.content = tk.Frame(canvas, bg=BG)
        self.content.bind("<Configure>", lambda _event: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0, 0), window=self.content, anchor="nw")
        canvas.bind_all("<MouseWheel>", lambda event: canvas.yview_scroll(int(-1 * (event.delta / 120)), "units"))

        self._build_hero(self.content)
        self._build_input_bar(self.content)
        self._build_dbc_library(self.content)
        self._build_channel_grid(self.content)
        self._build_action_bar(self.content)
        self._build_results(self.content)
        self._build_status(self.content)

    def _section_frame(self, parent: tk.Widget, title: str, subtitle: str) -> tuple[tk.Frame, tk.Frame]:
        frame = tk.Frame(parent, bg=SURFACE, highlightbackground=BORDER, highlightthickness=1)
        frame.pack(fill="x", padx=18, pady=(0, 16))
        header = tk.Frame(frame, bg=SURFACE)
        header.pack(fill="x", padx=18, pady=(16, 10))
        tk.Label(header, text=title, bg=SURFACE, fg=TEXT, font=("Segoe UI Semibold", 17)).pack(anchor="w")
        tk.Label(header, text=subtitle, bg=SURFACE, fg=MUTED, font=("Segoe UI", 9)).pack(anchor="w", pady=(4, 0))
        body = tk.Frame(frame, bg=SURFACE)
        body.pack(fill="both", expand=True, padx=14, pady=(0, 14))
        return frame, body

    def _build_hero(self, parent: tk.Widget) -> None:
        hero = tk.Frame(parent, bg=SURFACE, highlightbackground=BORDER, highlightthickness=1)
        hero.pack(fill="x", padx=18, pady=(18, 16))
        left = tk.Frame(hero, bg=SURFACE)
        left.pack(side="left", fill="both", expand=True, padx=18, pady=18)
        right = tk.Frame(hero, bg=SURFACE_ALT, width=260, highlightbackground=BORDER, highlightthickness=1)
        right.pack(side="right", padx=18, pady=18, ipadx=10, ipady=10)

        logo = tk.Frame(left, bg=SURFACE_ALT, width=70, height=70, highlightbackground=BORDER, highlightthickness=1)
        logo.pack(side="left", padx=(0, 16))
        logo.pack_propagate(False)
        self._draw_brand_mark(logo, 70, 70)

        text = tk.Frame(left, bg=SURFACE)
        text.pack(side="left", fill="both", expand=True)
        tk.Label(text, text="DBC Auto Map Workspace", bg=SURFACE, fg=TEXT, font=("Segoe UI Semibold", 25)).pack(anchor="w")
        tk.Label(
            text,
            text="Load the BLF log, attach DBC files for each bus, then auto-map channels and run tester checks for message, signal, cycle, and alive counter status.",
            bg=SURFACE,
            fg=MUTED,
            justify="left",
            wraplength=900,
            font=("Segoe UI", 10),
        ).pack(anchor="w", pady=(8, 0))

        tk.Label(right, text="Auto Map Rule", bg=SURFACE_ALT, fg=TEXT, font=("Segoe UI Semibold", 14)).pack(anchor="w")
        tk.Label(
            right,
            text="Pick the log channel with the strongest DBC hit score and the least effective missing IDs.",
            bg=SURFACE_ALT,
            fg=MUTED,
            justify="left",
            wraplength=240,
            font=("Segoe UI", 9),
        ).pack(anchor="w", pady=(8, 0))

    def _draw_brand_mark(self, parent: tk.Widget, width: int, height: int) -> None:
        canvas = tk.Canvas(parent, width=width, height=height, bg=SURFACE_ALT, highlightthickness=0)
        canvas.pack(fill="both", expand=True)
        scale_x = width / 70.0
        scale_y = height / 70.0

        def line(points: list[tuple[float, float]], color: str, line_width: float) -> None:
            flat: list[float] = []
            for x, y in points:
                flat.extend([x * scale_x, y * scale_y])
            canvas.create_line(*flat, fill=color, width=line_width * min(scale_x, scale_y), capstyle=tk.ROUND, joinstyle=tk.ROUND)

        line([(12, 10), (28, 48), (35, 58), (42, 48), (58, 10)], "#2E74FF", 4.2)
        line([(18, 18), (30, 42), (35, 49), (40, 42), (52, 18)], "#1C57D6", 4.2)
        line([(23, 27), (31, 38), (35, 43), (39, 38), (47, 27)], "#64A4FF", 3.6)

        stats = tk.Frame(parent, bg=BG)
        stats.pack(fill="x", padx=18, pady=(0, 16))
        for index, (label, key, color) in enumerate(
            [
                ("Mapped Frames", "mapped", CYAN),
                ("Message Fail", "message_fail", RED),
                ("Signal Fail", "signal_fail", AMBER),
                ("Issues", "issues", ORANGE),
            ]
        ):
            card = tk.Frame(stats, bg=SURFACE_ALT, highlightbackground=BORDER, highlightthickness=1)
            card.grid(row=0, column=index, sticky="ew", padx=(0, 12) if index < 3 else 0)
            stats.grid_columnconfigure(index, weight=1)
            tk.Label(card, text=label, bg=SURFACE_ALT, fg=MUTED, font=("Segoe UI", 9)).pack(anchor="w", padx=16, pady=(14, 6))
            tk.Label(card, textvariable=self.stat_vars[key], bg=SURFACE_ALT, fg=color, font=("Segoe UI Semibold", 24)).pack(anchor="w", padx=16, pady=(0, 14))

    def _build_input_bar(self, parent: tk.Widget) -> None:
        frame, body = self._section_frame(
            parent,
            "Source Files",
            "Choose the main BLF log and the export folder used for CSV + HTML evidence packs.",
        )
        body.grid_columnconfigure(1, weight=1)

        tk.Label(body, text="BLF Log", bg=SURFACE, fg=MUTED).grid(row=0, column=0, sticky="w", padx=(4, 10), pady=6)
        tk.Entry(body, textvariable=self.blf_var, bg=SURFACE_ALT, fg=TEXT, insertbackground=TEXT, relief="flat").grid(row=0, column=1, sticky="ew", pady=6)
        tk.Button(body, text="Browse", command=self._pick_blf, bg=CYAN, fg=BG, relief="flat", padx=16, pady=8).grid(row=0, column=2, padx=(10, 0), pady=6)

        tk.Label(body, text="Export Folder", bg=SURFACE, fg=MUTED).grid(row=1, column=0, sticky="w", padx=(4, 10), pady=6)
        tk.Entry(body, textvariable=self.export_dir_var, bg=SURFACE_ALT, fg=TEXT, insertbackground=TEXT, relief="flat").grid(row=1, column=1, sticky="ew", pady=6)
        tk.Button(body, text="Browse", command=self._pick_export_dir, bg=TEAL, fg=BG, relief="flat", padx=16, pady=8).grid(row=1, column=2, padx=(10, 0), pady=6)

        tk.Checkbutton(
            body,
            text="Include extended CAN IDs",
            variable=self.include_extended_var,
            bg=SURFACE,
            fg=MUTED,
            activebackground=SURFACE,
            activeforeground=TEXT,
            selectcolor=SURFACE_ALT,
        ).grid(row=2, column=0, columnspan=3, sticky="w", padx=(2, 0), pady=(12, 0))
        tk.Checkbutton(
            body,
            text="Fast scan mode (faster decode, recommended for large BLF)",
            variable=self.fast_scan_var,
            bg=SURFACE,
            fg=MUTED,
            activebackground=SURFACE,
            activeforeground=TEXT,
            selectcolor=SURFACE_ALT,
        ).grid(row=3, column=0, columnspan=3, sticky="w", padx=(2, 0), pady=(8, 0))
        tk.Checkbutton(
            body,
            text="Quick export (CSV only, skip HTML report)",
            variable=self.quick_export_var,
            bg=SURFACE,
            fg=MUTED,
            activebackground=SURFACE,
            activeforeground=TEXT,
            selectcolor=SURFACE_ALT,
        ).grid(row=4, column=0, columnspan=3, sticky="w", padx=(2, 0), pady=(8, 0))

    def _build_dbc_library(self, parent: tk.Widget) -> None:
        _, body = self._section_frame(
            parent,
            "DBC Library",
            "Each card represents a bus database. After analysis, the card shows mapped channel, selected file, and high-level health.",
        )
        for index, bus_name in enumerate(BUS_NAMES):
            card = tk.Frame(body, bg=SURFACE_ALT, highlightbackground=BORDER, highlightthickness=1, padx=14, pady=14)
            row = index // 4
            col = index % 4
            card.grid(row=row, column=col, sticky="nsew", padx=8, pady=8)
            body.grid_columnconfigure(col, weight=1)

            title_row = tk.Frame(card, bg=SURFACE_ALT)
            title_row.pack(fill="x")
            tk.Label(title_row, text=bus_name, bg=SURFACE_ALT, fg=CYAN, font=("Segoe UI Semibold", 15)).pack(side="left")
            info = tk.Label(title_row, text="?", bg=SURFACE_SOFT, fg=TEXT, font=("Segoe UI Semibold", 9), width=2)
            info.pack(side="right")

            file_label = tk.Label(card, text="No DBC selected", bg=SURFACE_ALT, fg=TEXT, justify="left", wraplength=250, font=("Segoe UI", 9))
            file_label.pack(anchor="w", pady=(10, 8))
            map_label = tk.Label(card, text="Not mapped", bg=SURFACE_ALT, fg=TEXT, font=("Segoe UI Semibold", 16))
            map_label.pack(anchor="w")
            meta_label = tk.Label(card, text="No compare result yet", bg=SURFACE_ALT, fg=MUTED, font=("Segoe UI", 9))
            meta_label.pack(anchor="w", pady=(8, 2))
            miss_label = tk.Label(card, text="Missing IDs: none", bg=SURFACE_ALT, fg=MUTED, font=("Segoe UI", 9))
            miss_label.pack(anchor="w")

            controls = tk.Frame(card, bg=SURFACE_ALT)
            controls.pack(fill="x", pady=(14, 0))
            tk.Button(
                controls,
                text="Add DBC",
                command=lambda current_bus=bus_name: self._pick_dbc(current_bus),
                bg=BLUE,
                fg="white",
                relief="flat",
                padx=10,
                pady=8,
            ).pack(fill="x")

            self.dbc_card_refs[bus_name] = {
                "file": file_label,
                "map": map_label,
                "meta": meta_label,
                "miss": miss_label,
                "card": card,
            }
            self._update_dbc_card(bus_name)

    def _build_channel_grid(self, parent: tk.Widget) -> None:
        _, body = self._section_frame(
            parent,
            "Log Channels 1..8",
            "These cards show how the BLF raw channels are assigned after auto-map and which bus/database is linked to each one.",
        )
        for channel in range(1, 9):
            card = tk.Frame(body, bg=SURFACE_ALT, highlightbackground=BORDER, highlightthickness=1, padx=14, pady=14)
            row = (channel - 1) // 4
            col = (channel - 1) % 4
            card.grid(row=row, column=col, sticky="nsew", padx=8, pady=8)
            body.grid_columnconfigure(col, weight=1)
            tk.Label(card, text=f"CH{channel}", bg=SURFACE_ALT, fg=CYAN, font=("Segoe UI Semibold", 18)).pack(anchor="w")
            mapped = tk.Label(card, text="Waiting for auto map", bg=SURFACE_ALT, fg=TEXT, font=("Segoe UI Semibold", 15))
            mapped.pack(anchor="w", pady=(10, 6))
            hits = tk.Label(card, text="No compare result yet", bg=SURFACE_ALT, fg=MUTED, font=("Segoe UI", 9))
            hits.pack(anchor="w")
            miss = tk.Label(card, text="Missing IDs: none", bg=SURFACE_ALT, fg=MUTED, font=("Segoe UI", 9))
            miss.pack(anchor="w", pady=(3, 0))
            note = tk.Label(card, text="DBC not assigned", bg=SURFACE_ALT, fg=MUTED, font=("Segoe UI", 9))
            note.pack(anchor="w", pady=(12, 0))
            self.channel_card_refs[channel] = {
                "mapped": mapped,
                "hits": hits,
                "miss": miss,
                "note": note,
                "card": card,
            }

    def _build_action_bar(self, parent: tk.Widget) -> None:
        frame = tk.Frame(parent, bg=SURFACE, highlightbackground=BORDER, highlightthickness=1)
        frame.pack(fill="x", padx=18, pady=(0, 16))

        left = tk.Frame(frame, bg=SURFACE)
        left.pack(side="left", padx=16, pady=14)
        tk.Label(left, text="ASC / TXT Processing", bg=SURFACE, fg=TEXT, font=("Segoe UI Semibold", 16)).pack(anchor="w")
        tk.Label(left, text="Analyze once, then filter PASS/FAIL and export a report pack for debugging or review.", bg=SURFACE, fg=MUTED, font=("Segoe UI", 9)).pack(anchor="w", pady=(4, 0))

        controls = tk.Frame(frame, bg=SURFACE)
        controls.pack(side="right", padx=12, pady=14)
        self.run_button = tk.Button(controls, text="Analyze Log", command=self.run_analysis, bg=TEAL, fg=BG, relief="flat", padx=18, pady=10)
        self.run_button.grid(row=0, column=0, padx=6)
        self.export_button = tk.Button(controls, text="Export Report Pack", command=self.export_reports, bg=CYAN, fg=BG, relief="flat", padx=18, pady=10, state="disabled")
        self.export_button.grid(row=0, column=1, padx=6)

        filter_row = tk.Frame(frame, bg=SURFACE)
        filter_row.pack(fill="x", padx=16, pady=(0, 14))

        self.bus_combo = self._combo(filter_row, "Bus", self.bus_filter_var, ["All"], 0, lambda _event: self._refresh_tables())
        self.msg_combo = self._combo(filter_row, "Message", self.message_status_filter, ["All", "PASS", "FAIL"], 2, lambda _event: self._fill_messages())
        self.sig_combo = self._combo(filter_row, "Signal", self.signal_status_filter, ["All", "PASS", "FAIL"], 4, lambda _event: self._fill_signals())
        self.issue_combo = self._combo(filter_row, "Issue", self.issue_status_filter, ["All", "FAIL"], 6, lambda _event: self._fill_issues())

        tk.Label(filter_row, text="Search", bg=SURFACE, fg=MUTED, font=("Segoe UI", 9)).grid(row=0, column=8, sticky="w", padx=(0, 8))
        search = tk.Entry(filter_row, textvariable=self.search_var, bg=SURFACE_ALT, fg=TEXT, insertbackground=TEXT, relief="flat", width=28)
        search.grid(row=0, column=9, padx=(0, 10), ipady=6)
        search.bind("<KeyRelease>", lambda _event: self._refresh_tables())

    def _combo(
        self,
        parent: tk.Widget,
        label: str,
        variable: tk.StringVar,
        values: list[str],
        column: int,
        callback,
    ) -> ttk.Combobox:
        tk.Label(parent, text=label, bg=SURFACE, fg=MUTED, font=("Segoe UI", 9)).grid(row=0, column=column, sticky="w", padx=(0, 8))
        combo = ttk.Combobox(parent, textvariable=variable, state="readonly", values=values, width=12)
        combo.grid(row=0, column=column + 1, padx=(0, 16))
        combo.bind("<<ComboboxSelected>>", callback)
        return combo

    def _build_results(self, parent: tk.Widget) -> None:
        frame = tk.Frame(parent, bg=BG)
        frame.pack(fill="both", expand=True, padx=18, pady=(0, 16))

        notebook = ttk.Notebook(frame)
        notebook.pack(fill="both", expand=True)

        summary_tab = tk.Frame(notebook, bg=SURFACE)
        mapping_tab = tk.Frame(notebook, bg=SURFACE)
        message_tab = tk.Frame(notebook, bg=SURFACE)
        signal_tab = tk.Frame(notebook, bg=SURFACE)
        issue_tab = tk.Frame(notebook, bg=SURFACE)

        notebook.add(summary_tab, text="Summary")
        notebook.add(mapping_tab, text="Channel Mapping")
        notebook.add(message_tab, text="Message Report")
        notebook.add(signal_tab, text="Signal Report")
        notebook.add(issue_tab, text="Issues")

        self.summary_text = tk.Text(summary_tab, bg=SURFACE, fg=TEXT, insertbackground=TEXT, relief="flat", font=("Consolas", 11), wrap="word")
        self.summary_text.pack(fill="both", expand=True, padx=14, pady=14)

        self.mapping_tree = self._create_tree(mapping_tab, ["raw_channel", "bus_name", "score", "unique_ids"])
        self.message_tree = self._create_tree(
            message_tab,
            ["bus_name", "raw_channel", "frame_id", "message_name", "total_frames", "decoded_frames", "decode_errors", "range_failures", "cycle_time_ms", "cycle_failures", "alive_failures", "status"],
        )
        self.signal_tree = self._create_tree(
            signal_tab,
            ["bus_name", "raw_channel", "frame_id", "message_name", "signal_name", "samples", "minimum", "maximum", "range_failures", "alive_failures", "status"],
        )
        self.issue_tree = self._create_tree(
            issue_tab,
            ["timestamp", "bus_name", "raw_channel", "frame_id", "message_name", "signal_name", "issue_type", "details"],
        )

    def _create_tree(self, parent: tk.Widget, columns: list[str]) -> ttk.Treeview:
        wrapper = tk.Frame(parent, bg=SURFACE)
        wrapper.pack(fill="both", expand=True, padx=14, pady=14)
        tree = ttk.Treeview(wrapper, columns=columns, show="headings")
        tree.tag_configure("PASS", background=CARD_PASS, foreground="#dff8e7")
        tree.tag_configure("FAIL", background=CARD_FAIL, foreground="#ffe2e2")
        for column in columns:
            tree.heading(column, text=column)
            tree.column(column, width=130, anchor="center")
        y_scroll = ttk.Scrollbar(wrapper, orient="vertical", command=tree.yview)
        x_scroll = ttk.Scrollbar(wrapper, orient="horizontal", command=tree.xview)
        tree.configure(yscrollcommand=y_scroll.set, xscrollcommand=x_scroll.set)
        tree.grid(row=0, column=0, sticky="nsew")
        y_scroll.grid(row=0, column=1, sticky="ns")
        x_scroll.grid(row=1, column=0, sticky="ew")
        wrapper.rowconfigure(0, weight=1)
        wrapper.columnconfigure(0, weight=1)
        return tree

    def _build_status(self, parent: tk.Widget) -> None:
        bar = tk.Frame(parent, bg=BG)
        bar.pack(fill="x", padx=22, pady=(0, 18))
        tk.Label(bar, textvariable=self.status_var, bg=BG, fg=MUTED, font=("Segoe UI", 10)).pack(anchor="w")

    def _pick_blf(self) -> None:
        path = filedialog.askopenfilename(title="Select BLF Log", filetypes=[("BLF Log", "*.blf"), ("All Files", "*.*")])
        if path:
            self.blf_var.set(path)

    def _pick_export_dir(self) -> None:
        path = filedialog.askdirectory(title="Select Export Folder")
        if path:
            self.export_dir_var.set(path)

    def _pick_dbc(self, bus_name: str) -> None:
        path = filedialog.askopenfilename(title=f"Select DBC for {bus_name}", filetypes=[("DBC File", "*.dbc"), ("All Files", "*.*")])
        if path:
            self.dbc_vars[bus_name].set(path)
            self._update_dbc_card(bus_name)

    def _short_name(self, path_text: str, fallback: str) -> str:
        if not path_text:
            return fallback
        path = Path(path_text)
        return path.name

    def _update_dbc_card(self, bus_name: str) -> None:
        refs = self.dbc_card_refs[bus_name]
        path_text = self.dbc_vars[bus_name].get().strip()
        refs["file"].config(text=self._short_name(path_text, "No DBC selected"))
        refs["map"].config(text="Not mapped")
        refs["meta"].config(text="No compare result yet")
        refs["miss"].config(text="Missing IDs: none")
        refs["card"].config(bg=SURFACE_ALT)
        for widget in refs.values():
            if isinstance(widget, tk.Label):
                widget.config(bg=SURFACE_ALT)

    def _collect_inputs(self) -> tuple[Path, dict[str, Path]]:
        blf_path = Path(self.blf_var.get().strip())
        if not blf_path.exists():
            raise FileNotFoundError("Please select a valid BLF log file.")
        dbc_paths = {bus_name: Path(var.get().strip()) for bus_name, var in self.dbc_vars.items() if var.get().strip()}
        if not dbc_paths:
            raise FileNotFoundError("Please select at least one DBC file.")
        missing = [f"{bus_name}: {path}" for bus_name, path in dbc_paths.items() if not path.exists()]
        if missing:
            raise FileNotFoundError("Missing DBC files:\n" + "\n".join(missing))
        return blf_path, dbc_paths

    def run_analysis(self) -> None:
        try:
            blf_path, dbc_paths = self._collect_inputs()
        except Exception as exc:
            messagebox.showerror("Input Error", str(exc))
            return
        self.run_button.config(state="disabled")
        self.export_button.config(state="disabled")
        mode = "fast scan" if self.fast_scan_var.get() else "full scan"
        self.status_var.set(f"Analyzing log and calculating DBC auto-map in {mode}...")
        threading.Thread(target=self._run_analysis_worker, args=(blf_path, dbc_paths), daemon=True).start()

    def _run_analysis_worker(self, blf_path: Path, dbc_paths: dict[str, Path]) -> None:
        try:
            databases = load_dbc_map(dbc_paths)
            overview = scan_blf_overview(blf_path, include_extended=self.include_extended_var.get())
            mappings = auto_map_channels(blf_path, databases, overview=overview)
            result = analyze_with_dbc_map(
                blf_path=blf_path,
                databases=databases,
                channel_mappings=mappings,
                include_extended=self.include_extended_var.get(),
                decode_choices=not self.fast_scan_var.get(),
            )
        except Exception as exc:
            self.root.after(0, lambda: self._handle_error(exc))
            return
        self.root.after(0, lambda: self._show_result(result))

    def _handle_error(self, exc: Exception) -> None:
        self.run_button.config(state="normal")
        self.status_var.set("Analysis failed")
        messagebox.showerror("Analysis Error", str(exc))

    def _show_result(self, result: AnalysisResult) -> None:
        self.result = result
        self.raw_to_visible_channel = {
            row.raw_channel: display_channel(row.raw_channel, result.channel_offset)
            for row in result.channel_mappings
        }
        buses = ["All"] + sorted({row.bus_name for row in result.message_rows} | {row.bus_name for row in result.signal_rows})
        self.bus_combo["values"] = buses
        if self.bus_filter_var.get() not in buses:
            self.bus_filter_var.set("All")

        self.stat_vars["mapped"].set(str(result.summary.mapped_frames))
        self.stat_vars["message_fail"].set(str(sum(1 for row in result.message_rows if row.status == "FAIL")))
        self.stat_vars["signal_fail"].set(str(sum(1 for row in result.signal_rows if row.status == "FAIL")))
        self.stat_vars["issues"].set(str(len(result.issues)))

        self._update_dbc_cards_with_result(result)
        self._update_channel_cards(result)
        self._fill_summary()
        self._fill_mapping()
        self._refresh_tables()
        self.run_button.config(state="normal")
        self.export_button.config(state="normal")
        self.status_var.set("Analysis complete. Use filters, then export the report pack including HTML dashboard.")

    def _update_dbc_cards_with_result(self, result: AnalysisResult) -> None:
        mapping_by_bus = {row.bus_name: row for row in result.channel_mappings}
        for bus_name in BUS_NAMES:
            refs = self.dbc_card_refs[bus_name]
            path_text = self.dbc_vars[bus_name].get().strip()
            refs["file"].config(text=self._short_name(path_text, "No DBC selected"))
            mapping = mapping_by_bus.get(bus_name)
            related_messages = [row for row in result.message_rows if row.bus_name == bus_name]
            fail_count = sum(1 for row in related_messages if row.status == "FAIL")
            if mapping is None:
                refs["map"].config(text="Not mapped", fg=TEXT)
                refs["meta"].config(text="No compare result yet", fg=MUTED)
                refs["miss"].config(text="Missing IDs: unknown", fg=MUTED)
                refs["card"].config(bg=SURFACE_ALT)
            else:
                refs["map"].config(text=f"Mapped to CH{display_channel(mapping.raw_channel, result.channel_offset)}", fg=CYAN)
                refs["meta"].config(text=f"Score {mapping.score} | Unique IDs {mapping.unique_ids}", fg=MUTED)
                refs["miss"].config(text=f"Message Fail: {fail_count}", fg=(RED if fail_count else GREEN))
                refs["card"].config(bg=(CARD_FAIL if fail_count else CARD_PASS))
            for key in ("file", "map", "meta", "miss"):
                refs[key].config(bg=refs["card"].cget("bg"))

    def _update_channel_cards(self, result: AnalysisResult) -> None:
        visible_channels = visible_channel_values(result)
        slots = visible_channels if visible_channels else list(range(1, 9))
        for slot_index, channel in enumerate(slots[:8], start=1):
            refs = self.channel_card_refs[slot_index]
            raw_mapping = next((item for item in result.channel_mappings if display_channel(item.raw_channel, result.channel_offset) == channel), None)
            mapping = raw_mapping
            if mapping is None:
                refs["mapped"].config(text=f"CH{channel}", fg=CYAN)
                refs["hits"].config(text="No compare result yet", fg=MUTED)
                refs["miss"].config(text="Missing IDs: none", fg=MUTED)
                refs["note"].config(text="DBC not assigned", fg=MUTED)
                refs["card"].config(bg=SURFACE_ALT)
                for key in ("mapped", "hits", "miss", "note"):
                    refs[key].config(bg=refs["card"].cget("bg"))
                continue

            rows = [row for row in result.message_rows if row.bus_name == mapping.bus_name and row.raw_channel == mapping.raw_channel]
            fail_count = sum(1 for row in rows if row.status == "FAIL")
            refs["mapped"].config(text=f"CH{channel}  {mapping.bus_name}", fg=CYAN)
            refs["hits"].config(text=f"Score {mapping.score} | Unique IDs {mapping.unique_ids}", fg=MUTED)
            refs["miss"].config(text=f"Message Fail: {fail_count}", fg=(RED if fail_count else GREEN))
            refs["note"].config(text=f"{len(rows)} mapped messages", fg=MUTED)
            refs["card"].config(bg=(CARD_FAIL if fail_count else CARD_PASS))
            for key in ("mapped", "hits", "miss", "note"):
                refs[key].config(bg=refs["card"].cget("bg"))

        for slot_index in range(len(slots) + 1, 9):
            refs = self.channel_card_refs[slot_index]
            refs["mapped"].config(text=f"CH{slot_index}", fg=CYAN)
            refs["hits"].config(text="No compare result yet", fg=MUTED)
            refs["miss"].config(text="Missing IDs: none", fg=MUTED)
            refs["note"].config(text="DBC not assigned", fg=MUTED)
            refs["card"].config(bg=SURFACE_ALT)
            for key in ("mapped", "hits", "miss", "note"):
                refs[key].config(bg=refs["card"].cget("bg"))

    def export_reports(self) -> None:
        if self.result is None:
            return
        output = self.export_dir_var.get().strip()
        if output:
            output_dir = Path(output)
        else:
            picked = filedialog.askdirectory(title="Select Export Folder")
            if not picked:
                return
            output_dir = Path(picked)
            self.export_dir_var.set(str(output_dir))
        include_html = not self.quick_export_var.get()
        created = export_reports(self.result, output_dir, include_html=include_html)
        report_mode = "CSV + HTML report pack" if include_html else "CSV quick pack"
        self.status_var.set(f"Exported {len(created)} files as {report_mode}.")
        messagebox.showinfo("Export Complete", "Created files:\n" + "\n".join(str(path) for path in created))

    def _row_matches(self, bus_name: str, *values: object) -> bool:
        bus = self.bus_filter_var.get()
        if bus not in ("", "All") and bus_name != bus:
            return False
        term = self.search_var.get().strip().lower()
        if not term:
            return True
        return term in " ".join(str(value).lower() for value in values)

    def _clear_tree(self, tree: ttk.Treeview) -> None:
        tree.delete(*tree.get_children())

    def _refresh_tables(self) -> None:
        self._fill_messages()
        self._fill_signals()
        self._fill_issues()

    def _fill_summary(self) -> None:
        if self.result is None:
            return
        self.summary_text.delete("1.0", "end")
        self.summary_text.insert("end", "CAN BLF DBC CHECK SUMMARY\n")
        self.summary_text.insert("end", "=========================\n")
        self.summary_text.insert("end", "\n".join(summary_lines(self.result)))
        self.summary_text.insert("end", "\n\nREPORT PACK\n")
        self.summary_text.insert("end", "===========\n")
        self.summary_text.insert("end", "report.html\nsummary.csv\nchannel_mapping.csv\nmessage_report.csv\nmessage_pass.csv\nmessage_fail.csv\nsignal_report.csv\nsignal_pass.csv\nsignal_fail.csv\nissues.csv\nby_bus\\*_messages.csv\nby_bus\\*_signals.csv\nby_bus\\*_issues.csv\n")
        self.summary_text.insert("end", "\n\nTester note: use report.html for presentation, and CSV files as raw evidence for debugging and closure tracking.\n")

    def _fill_mapping(self) -> None:
        self._clear_tree(self.mapping_tree)
        if self.result is None:
            return
        for row in self.result.channel_mappings:
            self.mapping_tree.insert("", "end", values=(row.raw_channel, row.bus_name, row.score, row.unique_ids))

    def _fill_messages(self) -> None:
        self._clear_tree(self.message_tree)
        if self.result is None:
            return
        status_filter = self.message_status_filter.get()
        for row in self.result.message_rows:
            if status_filter != "All" and row.status != status_filter:
                continue
            if not self._row_matches(row.bus_name, row.frame_id, row.message_name, row.status):
                continue
            self.message_tree.insert(
                "",
                "end",
                values=(row.bus_name, display_channel(row.raw_channel, self.result.channel_offset), row.frame_id, row.message_name, row.total_frames, row.decoded_frames, row.decode_errors, row.range_failures, "" if row.cycle_time_ms is None else row.cycle_time_ms, row.cycle_failures, row.alive_failures, row.status),
                tags=(row.status,),
            )

    def _fill_signals(self) -> None:
        self._clear_tree(self.signal_tree)
        if self.result is None:
            return
        status_filter = self.signal_status_filter.get()
        for row in self.result.signal_rows:
            if status_filter != "All" and row.status != status_filter:
                continue
            if not self._row_matches(row.bus_name, row.frame_id, row.message_name, row.signal_name, row.status):
                continue
            self.signal_tree.insert(
                "",
                "end",
                values=(row.bus_name, display_channel(row.raw_channel, self.result.channel_offset), row.frame_id, row.message_name, row.signal_name, row.samples, "" if row.minimum is None else row.minimum, "" if row.maximum is None else row.maximum, row.range_failures, row.alive_failures, row.status),
                tags=(row.status,),
            )

    def _fill_issues(self) -> None:
        self._clear_tree(self.issue_tree)
        if self.result is None:
            return
        for row in self.result.issues:
            if not self._row_matches(row.bus_name, row.frame_id, row.message_name, row.signal_name, row.issue_type, row.details):
                continue
            self.issue_tree.insert(
                "",
                "end",
                values=(f"{row.timestamp:.6f}", row.bus_name, display_channel(row.raw_channel, self.result.channel_offset), row.frame_id, row.message_name, row.signal_name, row.issue_type, row.details),
                tags=("FAIL",),
            )


def main() -> int:
    root = tk.Tk()
    CheckerApp(root)
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
