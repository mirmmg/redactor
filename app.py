import os
import threading
import customtkinter as ctk
from tkinter import filedialog, messagebox

from ui.theme import (
    WINDOW_BG, CARD_BG, CARD_BORDER, TEXT_PRIMARY, TEXT_SECONDARY, TEXT_TERTIARY,
    ACCENT, ACCENT_HOVER, SUCCESS, SUCCESS_HOVER, DANGER,
    DROP_ZONE_BG, DROP_ZONE_HOVER_BG, DROP_ZONE_BORDER, DROP_ZONE_BORDER_HOVER,
    PROGRESS_TRACK, PROGRESS_FILL,
    PAD_SM, PAD_MD, PAD_LG, PAD_XL,
    CORNER_FRAME, CORNER_BUTTON, CORNER_INPUT,
    WINDOW_WIDTH, WINDOW_HEIGHT, WINDOW_MIN_WIDTH, WINDOW_MIN_HEIGHT,
    make_fonts,
)
from config.settings import ENTITY_LABELS, SUPPORTED_EXTENSIONS, IMAGE_EXTENSIONS
from config.custom_rules import load_rules, save_rules, CustomRedactionRule
from pii_engine.analyzer import create_analyzer_engine
from processors.pdf_processor import process_pdf
from processors.docx_processor import process_docx
from processors.image_processor import process_image
from utils.file_handler import validate_uploaded_file, get_file_type
from utils.redaction_map import RedactionMap


# Try to import tkinterdnd2 for drag-and-drop (optional)
try:
    import tkinterdnd2
    HAS_DND = True
except ImportError:
    HAS_DND = False


class RedactorApp(ctk.CTk):
    def __init__(self):
        super().__init__()

        self.title("Sensitive Info Redactor")
        self.geometry(f"{WINDOW_WIDTH}x{WINDOW_HEIGHT}")
        self.minsize(WINDOW_MIN_WIDTH, WINDOW_MIN_HEIGHT)
        self.configure(fg_color=WINDOW_BG)

        ctk.set_appearance_mode("light")
        ctk.set_default_color_theme("blue")

        self.fonts = make_fonts()

        self.analyzer = None
        self.redacted_bytes = None
        self.output_filename = None
        self.redaction_map: RedactionMap | None = None
        self._selected_file = None
        self._active_category = "All"
        self._category_buttons: list = []

        # Load persisted custom rules
        self._custom_rules: list[CustomRedactionRule] = load_rules()

        self._build_ui()

        # Enable drag-and-drop if available
        if HAS_DND:
            self._setup_dnd()

        # Save rules on close
        self.protocol("WM_DELETE_WINDOW", self._on_close)

        # Load PII engine in background
        self.after(100, self._load_engine_async)

    # ─── UI CONSTRUCTION ────────────────────────────────────────────

    def _build_ui(self):
        # Fixed header
        ctk.CTkLabel(
            self, text="Sensitive Info Redactor",
            font=self.fonts["title"], text_color=TEXT_PRIMARY,
        ).pack(pady=(PAD_XL, 4))

        ctk.CTkLabel(
            self, text="Redact PII from documents and images",
            font=self.fonts["caption"], text_color=TEXT_SECONDARY,
        ).pack(pady=(0, PAD_MD))

        # Main scrollable content area
        self.main_scroll = ctk.CTkScrollableFrame(
            self, fg_color="transparent", corner_radius=0,
        )
        self.main_scroll.pack(padx=PAD_XL, pady=(0, PAD_SM), fill="both", expand=True)

        # Build all sections inside the scrollable area
        self._build_rules_section()
        self._build_file_section()
        self._build_action_section()

        # Output container (holds results + map, always packed but empty until redaction)
        self.output_container = ctk.CTkFrame(self.main_scroll, fg_color="transparent")
        self.output_container.pack(fill="x", pady=(0, PAD_MD))

        self._build_results_card()
        self._build_map_section()

        # Fixed footer
        ctk.CTkLabel(
            self, text="All processing happens locally on your machine",
            font=ctk.CTkFont(size=11), text_color=TEXT_TERTIARY,
        ).pack(pady=(0, PAD_SM))

    # ─── CUSTOM RULES SECTION ───────────────────────────────────────

    def _build_rules_section(self):
        section = ctk.CTkFrame(self.main_scroll, fg_color="transparent")
        section.pack(fill="x", pady=(0, PAD_MD))

        ctk.CTkLabel(
            section, text="Custom Redaction Rules",
            font=self.fonts["section"], text_color=TEXT_PRIMARY,
        ).pack(anchor="w", pady=(0, 2))

        ctk.CTkLabel(
            section, text="Add words or phrases that should always be replaced",
            font=self.fonts["caption"], text_color=TEXT_SECONDARY,
        ).pack(anchor="w", pady=(0, PAD_SM))

        # Input row card
        input_card = ctk.CTkFrame(
            section, corner_radius=CORNER_BUTTON,
            fg_color=CARD_BG, border_color=CARD_BORDER, border_width=1,
        )
        input_card.pack(fill="x", pady=(0, PAD_SM))

        self.rule_find_entry = ctk.CTkEntry(
            input_card, placeholder_text="Word or phrase to find",
            font=self.fonts["body"], height=38, corner_radius=CORNER_INPUT,
            fg_color=DROP_ZONE_BG, border_width=0,
        )
        self.rule_find_entry.pack(side="left", padx=(PAD_SM, PAD_SM), pady=PAD_SM, expand=True, fill="x")

        self.rule_replace_entry = ctk.CTkEntry(
            input_card, placeholder_text="Replace with (default: [REDACTED])",
            font=self.fonts["body"], height=38, corner_radius=CORNER_INPUT,
            fg_color=DROP_ZONE_BG, border_width=0,
        )
        self.rule_replace_entry.pack(side="left", padx=(0, PAD_SM), pady=PAD_SM, expand=True, fill="x")

        self.add_rule_btn = ctk.CTkButton(
            input_card, text="+ Add", width=80, height=38,
            corner_radius=CORNER_INPUT, font=self.fonts["small_button"],
            fg_color=ACCENT, hover_color=ACCENT_HOVER, text_color="#FFFFFF",
            command=self._add_rule,
        )
        self.add_rule_btn.pack(side="right", padx=(0, PAD_SM), pady=PAD_SM)

        # Rules list (fixed-height scrollable if many rules)
        self.rules_scroll = ctk.CTkScrollableFrame(
            section, height=100, fg_color="transparent", corner_radius=CORNER_BUTTON,
        )
        # Only show rules container if there are rules
        self._rules_section = section
        self._refresh_rules_list()

    # ─── FILE SELECTION SECTION ─────────────────────────────────────

    def _build_file_section(self):
        # Container that stays in the layout — its contents toggle
        self.file_container = ctk.CTkFrame(self.main_scroll, fg_color="transparent")
        self.file_container.pack(fill="x", pady=(0, PAD_SM))

        # Drop zone
        self.drop_zone = ctk.CTkFrame(
            self.file_container, height=140, corner_radius=CORNER_FRAME,
            fg_color=DROP_ZONE_BG, border_color=DROP_ZONE_BORDER, border_width=2,
        )
        self.drop_zone.pack(fill="x")
        self.drop_zone.pack_propagate(False)

        ctk.CTkLabel(
            self.drop_zone, text="\u2191",
            font=ctk.CTkFont(size=32), text_color=TEXT_TERTIARY,
        ).pack(pady=(PAD_LG, PAD_SM))

        self.drop_text = ctk.CTkLabel(
            self.drop_zone, text="Drag and drop a file here",
            font=self.fonts["body"], text_color=TEXT_SECONDARY,
        )
        self.drop_text.pack(pady=(0, 2))

        ctk.CTkLabel(
            self.drop_zone, text="PDF, DOCX, PNG, JPG, TIFF, BMP \u2014 up to 50 MB",
            font=self.fonts["caption"], text_color=TEXT_TERTIARY,
        ).pack(pady=(0, PAD_SM))

        self.browse_btn = ctk.CTkButton(
            self.drop_zone, text="Browse Files", width=140, height=36,
            corner_radius=CORNER_BUTTON,
            font=self.fonts["small_button"],
            fg_color=CARD_BG, text_color=ACCENT,
            border_color=ACCENT, border_width=2,
            hover_color=DROP_ZONE_BG,
            command=self._browse_file,
        )
        self.browse_btn.pack(pady=(0, PAD_LG))

        # File chip (hidden until file selected)
        self.file_chip = ctk.CTkFrame(
            self.file_container, corner_radius=CORNER_BUTTON,
            fg_color=CARD_BG, border_color=CARD_BORDER, border_width=1,
        )

        self.file_name_label = ctk.CTkLabel(
            self.file_chip, text="", font=self.fonts["body"],
            text_color=TEXT_PRIMARY, anchor="w",
        )
        self.file_name_label.pack(side="left", padx=(PAD_MD, PAD_SM), pady=PAD_SM, expand=True, fill="x")

        self.clear_file_btn = ctk.CTkButton(
            self.file_chip, text="\u2715", width=28, height=28,
            corner_radius=14, font=self.fonts["caption"],
            fg_color=CARD_BORDER, text_color=TEXT_SECONDARY,
            hover_color=DANGER,
            command=self._clear_file,
        )
        self.clear_file_btn.pack(side="right", padx=(0, PAD_SM), pady=PAD_SM)

    # ─── ACTION SECTION (BUTTON + PROGRESS) ─────────────────────────

    def _build_action_section(self):
        section = ctk.CTkFrame(self.main_scroll, fg_color="transparent")
        section.pack(fill="x", pady=(0, PAD_SM))

        self.redact_btn = ctk.CTkButton(
            section, text="Redact Document", width=260, height=44,
            corner_radius=CORNER_BUTTON,
            font=self.fonts["button"],
            fg_color=ACCENT, hover_color=ACCENT_HOVER, text_color="#FFFFFF",
            command=self._start_redaction, state="disabled",
        )
        self.redact_btn.pack(pady=(0, PAD_SM))

        self.progress = ctk.CTkProgressBar(
            section, width=500, height=6, corner_radius=3,
            fg_color=PROGRESS_TRACK, progress_color=PROGRESS_FILL,
        )
        self.progress.pack(pady=(0, 4))
        self.progress.set(0)

        self.status_label = ctk.CTkLabel(
            section, text="", font=self.fonts["caption"], text_color=TEXT_SECONDARY,
        )
        self.status_label.pack(pady=(0, 0))

    # ─── RESULTS CARD ───────────────────────────────────────────────

    def _build_results_card(self):
        self.results_frame = ctk.CTkFrame(
            self.output_container, corner_radius=CORNER_FRAME,
            fg_color=CARD_BG, border_color=CARD_BORDER, border_width=1,
        )
        # Not packed yet — shown after redaction

        results_header = ctk.CTkFrame(self.results_frame, fg_color="transparent")
        results_header.pack(fill="x", padx=PAD_LG, pady=(PAD_MD, PAD_SM))

        self.results_badge = ctk.CTkLabel(
            results_header, text="  \u2713 Complete  ",
            font=self.fonts["caption"], text_color="#FFFFFF",
            fg_color=SUCCESS, corner_radius=8,
        )
        self.results_badge.pack(side="left")

        self.results_count_label = ctk.CTkLabel(
            results_header, text="", font=self.fonts["body"], text_color=TEXT_PRIMARY,
        )
        self.results_count_label.pack(side="left", padx=(PAD_SM, 0))

        # Entity breakdown
        self.entity_breakdown = ctk.CTkFrame(self.results_frame, fg_color="transparent")
        self.entity_breakdown.pack(fill="x", padx=PAD_LG, pady=(0, PAD_SM))

        # Action buttons row
        actions_row = ctk.CTkFrame(self.results_frame, fg_color="transparent")
        actions_row.pack(fill="x", padx=PAD_LG, pady=(0, PAD_MD))

        self.save_btn = ctk.CTkButton(
            actions_row, text="Save Redacted File", width=200, height=40,
            corner_radius=CORNER_BUTTON, font=self.fonts["button"],
            fg_color=SUCCESS, hover_color=SUCCESS_HOVER, text_color="#FFFFFF",
            command=self._save_file,
        )
        self.save_btn.pack(side="left")

        self.export_csv_btn = ctk.CTkButton(
            actions_row, text="Export Map as CSV", width=160, height=40,
            corner_radius=CORNER_BUTTON, font=self.fonts["small_button"],
            fg_color=CARD_BG, text_color=ACCENT,
            border_color=ACCENT, border_width=2,
            hover_color=DROP_ZONE_BG,
            command=self._export_csv,
        )
        self.export_csv_btn.pack(side="left", padx=(PAD_SM, 0))

    # ─── REDACTION MAP SECTION ──────────────────────────────────────

    def _build_map_section(self):
        self.map_section = ctk.CTkFrame(
            self.output_container, fg_color="transparent",
        )
        # Not packed yet — shown after redaction

        # Title row
        title_row = ctk.CTkFrame(self.map_section, fg_color="transparent")
        title_row.pack(fill="x", pady=(PAD_SM, 2))

        ctk.CTkLabel(
            title_row, text="Redaction Map",
            font=self.fonts["section"], text_color=TEXT_PRIMARY,
        ).pack(side="left")

        # Summary label (e.g. "27 of 27 entities will be redacted")
        self.map_summary_label = ctk.CTkLabel(
            self.map_section, text="", font=self.fonts["caption"],
            text_color=TEXT_SECONDARY,
        )
        self.map_summary_label.pack(anchor="w", pady=(0, PAD_SM))

        # Category tab buttons row
        self.tab_buttons_frame = ctk.CTkFrame(self.map_section, fg_color="transparent")
        self.tab_buttons_frame.pack(fill="x", pady=(0, PAD_SM))

        # Table card
        self.map_card = ctk.CTkFrame(
            self.map_section, corner_radius=CORNER_FRAME,
            fg_color=CARD_BG, border_color=CARD_BORDER, border_width=1,
        )
        self.map_card.pack(fill="x", pady=(0, PAD_SM))

        # Table header
        header_row = ctk.CTkFrame(self.map_card, fg_color="transparent")
        header_row.pack(fill="x", padx=PAD_MD, pady=(PAD_SM, 0))

        ctk.CTkLabel(
            header_row, text="ORIGINAL",
            font=self.fonts["caption"], text_color=TEXT_TERTIARY, anchor="w",
        ).pack(side="left", expand=True, fill="x")

        ctk.CTkLabel(
            header_row, text="COUNT",
            font=self.fonts["caption"], text_color=TEXT_TERTIARY, width=60,
        ).pack(side="left", padx=PAD_SM)

        ctk.CTkLabel(
            header_row, text="REPLACED WITH",
            font=self.fonts["caption"], text_color=TEXT_TERTIARY, anchor="w",
        ).pack(side="left", expand=True, fill="x")

        # Separator
        ctk.CTkFrame(
            self.map_card, height=1, fg_color=CARD_BORDER,
        ).pack(fill="x", padx=PAD_SM, pady=(PAD_SM, 0))

        # Table body (dynamically populated)
        self.map_body = ctk.CTkFrame(self.map_card, fg_color="transparent")
        self.map_body.pack(fill="x")

        # Warning
        ctk.CTkLabel(
            self.map_section,
            text="\u26A0  This map contains the original sensitive data. Handle with care.",
            font=self.fonts["caption"], text_color=DANGER,
        ).pack(anchor="w", pady=(PAD_SM, 0))

    # ─── DRAG AND DROP ──────────────────────────────────────────────

    def _setup_dnd(self):
        """Register the window for drag-and-drop using tkinterdnd2."""
        try:
            self.TkdndVersion = tkinterdnd2.TkinterDnD._require(self)
            self.drop_zone.drop_target_register(tkinterdnd2.DND_FILES)
            self.drop_zone.dnd_bind("<<Drop>>", self._on_drop)
            self.drop_zone.dnd_bind("<<DragEnter>>", self._on_drag_enter)
            self.drop_zone.dnd_bind("<<DragLeave>>", self._on_drag_leave)
        except Exception:
            pass  # DnD not available, browse button still works

    def _on_drop(self, event):
        raw = event.data.strip()
        # Windows wraps paths with spaces in braces
        if raw.startswith("{") and raw.endswith("}"):
            raw = raw[1:-1]
        path = raw.split()[0] if raw else ""
        if not path:
            return
        self._on_drag_leave(None)
        ext = os.path.splitext(path)[1].lower()
        if ext not in SUPPORTED_EXTENSIONS:
            messagebox.showerror("Unsupported Format", f"Cannot process '{ext}' files.")
            return
        self._select_file(path)

    def _on_drag_enter(self, event):
        self.drop_zone.configure(
            fg_color=DROP_ZONE_HOVER_BG, border_color=DROP_ZONE_BORDER_HOVER,
        )
        self.drop_text.configure(text="Release to upload")

    def _on_drag_leave(self, event):
        self.drop_zone.configure(
            fg_color=DROP_ZONE_BG, border_color=DROP_ZONE_BORDER,
        )
        self.drop_text.configure(text="Drag and drop a file here")

    # ─── FILE SELECTION ─────────────────────────────────────────────

    def _browse_file(self):
        path = filedialog.askopenfilename(
            title="Select Document or Image",
            filetypes=[
                ("All supported", "*.pdf *.docx *.png *.jpg *.jpeg *.tiff *.tif *.bmp"),
                ("PDF files", "*.pdf"),
                ("Word documents", "*.docx"),
                ("Image files", "*.png *.jpg *.jpeg *.tiff *.tif *.bmp"),
            ],
        )
        if path:
            self._select_file(path)

    def _select_file(self, path):
        self._selected_file = path
        display_name = os.path.basename(path)
        self.file_name_label.configure(text=display_name)

        # Show file chip, hide drop zone
        self.drop_zone.pack_forget()
        self.file_chip.pack(fill="x")

        # Hide previous results
        self._hide_output()

        if self.analyzer is not None:
            self.redact_btn.configure(state="normal")
        else:
            self.status_label.configure(text="Engine still loading, please wait...")

    def _clear_file(self):
        self._selected_file = None
        self.file_chip.pack_forget()
        self.drop_zone.pack(fill="x")
        self._hide_output()
        self.redact_btn.configure(state="disabled")
        self.status_label.configure(text="")
        self.progress.set(0)

    def _hide_output(self):
        """Hide results card and redaction map."""
        self.results_frame.pack_forget()
        self.map_section.pack_forget()
        self.redacted_bytes = None
        self.redaction_map = None

    # ─── ENGINE LOADING ─────────────────────────────────────────────

    def _load_engine_async(self):
        self.status_label.configure(text="Loading PII detection engine...")
        self.progress.configure(mode="indeterminate")
        self.progress.start()

        def load():
            self.analyzer = create_analyzer_engine()
            self.after(0, self._engine_loaded)

        threading.Thread(target=load, daemon=True).start()

    def _engine_loaded(self):
        self.progress.stop()
        self.progress.configure(mode="determinate")
        self.progress.set(0)
        self.status_label.configure(text="Ready. Select a document to redact.")
        if self._selected_file:
            self.redact_btn.configure(state="normal")

    # ─── REDACTION ──────────────────────────────────────────────────

    def _start_redaction(self):
        if not self._selected_file:
            return

        path = self._selected_file
        file_name = os.path.basename(path)

        try:
            with open(path, "rb") as f:
                file_bytes = f.read()
        except Exception as e:
            messagebox.showerror("Error", f"Cannot read file: {e}")
            return

        is_valid, error_msg = validate_uploaded_file(file_name, file_bytes)
        if not is_valid:
            messagebox.showerror("Validation Error", error_msg)
            return

        file_type = get_file_type(file_name)

        # Disable UI during processing
        self.redact_btn.configure(state="disabled")
        self.browse_btn.configure(state="disabled")
        self._hide_output()
        self.status_label.configure(text=f"Redacting {file_name}...")
        self.progress.configure(mode="indeterminate")
        self.progress.start()

        custom_rules = self._custom_rules if self._custom_rules else None

        def process():
            try:
                image_types = [ext.lstrip(".") for ext in IMAGE_EXTENSIONS]

                if file_type == "pdf":
                    redacted, stats, rmap = process_pdf(file_bytes, self.analyzer, custom_rules)
                    out_name = file_name.rsplit(".", 1)[0] + "_redacted.pdf"
                elif file_type == "docx":
                    redacted, stats, rmap = process_docx(file_bytes, self.analyzer, custom_rules)
                    out_name = file_name.rsplit(".", 1)[0] + "_redacted.docx"
                elif file_type in image_types:
                    redacted, stats, rmap = process_image(file_bytes, self.analyzer, custom_rules)
                    out_name = file_name.rsplit(".", 1)[0] + f"_redacted.{file_type}"
                else:
                    self.after(0, lambda: messagebox.showerror("Error", "Unsupported file type."))
                    return

                self.redacted_bytes = redacted
                self.output_filename = out_name
                rmap.source_filename = file_name
                self.redaction_map = rmap
                self.after(0, lambda: self._show_results(stats))

            except Exception as e:
                error_msg = f"Processing failed: {e}"
                self.after(0, lambda msg=error_msg: messagebox.showerror("Error", msg))
            finally:
                self.after(0, self._processing_done)

        threading.Thread(target=process, daemon=True).start()

    def _processing_done(self):
        self.progress.stop()
        self.progress.configure(mode="determinate")
        self.progress.set(1.0)
        self.redact_btn.configure(state="normal")
        self.browse_btn.configure(state="normal")

    def _show_results(self, stats):
        self.status_label.configure(text="Done!")

        total = stats.get("total_redactions", 0)
        self.results_count_label.configure(
            text=f"{total} redaction{'s' if total != 1 else ''} applied"
        )

        # Clear and rebuild entity breakdown
        for widget in self.entity_breakdown.winfo_children():
            widget.destroy()

        entity_counts = stats.get("entity_counts", {})
        if entity_counts:
            for entity_type, count in sorted(entity_counts.items()):
                label_text = ENTITY_LABELS.get(entity_type, entity_type)
                ctk.CTkLabel(
                    self.entity_breakdown,
                    text=f"{label_text}: {count}",
                    font=self.fonts["caption"], text_color=TEXT_SECONDARY,
                ).pack(anchor="w", pady=1)

        if stats.get("ocr_used"):
            ctk.CTkLabel(
                self.entity_breakdown,
                text="OCR was used (scanned content detected)",
                font=self.fonts["caption"], text_color=TEXT_TERTIARY,
            ).pack(anchor="w", pady=1)

        # Show results card and map in the output container
        self.results_frame.pack(fill="x", pady=(0, PAD_SM))
        self._update_map_section()
        self.map_section.pack(fill="x")

    def _save_file(self):
        if not self.redacted_bytes:
            return

        ext = os.path.splitext(self.output_filename)[1].lower()
        if ext == ".pdf":
            filetypes = [("PDF files", "*.pdf")]
        elif ext == ".docx":
            filetypes = [("Word documents", "*.docx")]
        elif ext in (".png", ".jpg", ".jpeg"):
            filetypes = [("Image files", f"*{ext}")]
        elif ext in (".tiff", ".tif"):
            filetypes = [("TIFF files", "*.tiff *.tif")]
        elif ext == ".bmp":
            filetypes = [("BMP files", "*.bmp")]
        else:
            filetypes = [("All files", "*.*")]

        save_path = filedialog.asksaveasfilename(
            title="Save Redacted File",
            initialfile=self.output_filename,
            defaultextension=ext,
            filetypes=filetypes,
        )
        if not save_path:
            return

        try:
            with open(save_path, "wb") as f:
                f.write(self.redacted_bytes)
            self.status_label.configure(text=f"Saved to {os.path.basename(save_path)}")
            messagebox.showinfo("Saved", f"Redacted file saved to:\n{save_path}")
        except Exception as e:
            messagebox.showerror("Error", f"Cannot save file: {e}")

    # ─── REDACTION MAP ──────────────────────────────────────────────

    def _update_map_section(self):
        """Populate the redaction map with the latest results."""
        if not self.redaction_map:
            return

        total = len(self.redaction_map.entries)
        self.map_summary_label.configure(
            text=f"{total} entit{'ies' if total != 1 else 'y'} detected and redacted."
        )

        self._active_category = "All"
        self._build_category_tabs()
        self._refresh_map_table()

    def _build_category_tabs(self):
        """Build the category filter tab buttons with counts."""
        for w in self.tab_buttons_frame.winfo_children():
            w.destroy()
        self._category_buttons.clear()

        if not self.redaction_map:
            return

        counts = self.redaction_map.get_category_counts()
        categories = ["All", "People", "Companies", "Structured", "Custom"]

        for cat in categories:
            count = counts.get(cat, 0)
            is_active = (cat == self._active_category)

            btn = ctk.CTkButton(
                self.tab_buttons_frame,
                text=f"{cat}  {count}",
                height=32,
                corner_radius=CORNER_BUTTON,
                font=self.fonts["caption"],
                fg_color=ACCENT if is_active else CARD_BG,
                text_color="#FFFFFF" if is_active else TEXT_SECONDARY,
                border_color=CARD_BORDER if not is_active else ACCENT,
                border_width=1,
                hover_color=ACCENT_HOVER if is_active else DROP_ZONE_BG,
                command=lambda c=cat: self._set_active_category(c),
            )
            btn.pack(side="left", padx=(0, PAD_SM))
            self._category_buttons.append((cat, btn))

    def _set_active_category(self, category: str):
        self._active_category = category
        self._build_category_tabs()
        self._refresh_map_table()

    def _refresh_map_table(self):
        """Rebuild the table body with grouped entries for the active category."""
        for w in self.map_body.winfo_children():
            w.destroy()

        if not self.redaction_map:
            return

        grouped = self.redaction_map.get_grouped_entries(self._active_category)

        if not grouped:
            ctk.CTkLabel(
                self.map_body, text="No entries in this category.",
                font=self.fonts["caption"], text_color=TEXT_TERTIARY,
            ).pack(pady=PAD_LG)
            return

        for i, entry in enumerate(grouped):
            # Separator between rows
            if i > 0:
                ctk.CTkFrame(
                    self.map_body, height=1, fg_color=CARD_BORDER,
                ).pack(fill="x", padx=PAD_SM)

            row = ctk.CTkFrame(self.map_body, fg_color="transparent")
            row.pack(fill="x")

            # Original text
            original = entry["original"]
            if len(original) > 50:
                original = original[:47] + "..."
            ctk.CTkLabel(
                row, text=original,
                font=self.fonts["body"], text_color=TEXT_PRIMARY, anchor="w",
            ).pack(side="left", padx=(PAD_MD, PAD_SM), pady=PAD_SM, expand=True, fill="x")

            # Count badge
            count_text = f"\u00d7{entry['count']}"
            ctk.CTkLabel(
                row, text=count_text, width=50,
                font=self.fonts["caption"], text_color=TEXT_SECONDARY,
            ).pack(side="left", padx=PAD_SM, pady=PAD_SM)

            # Replacement text
            ctk.CTkLabel(
                row, text=entry["replacement"],
                font=self.fonts["body"], text_color=TEXT_SECONDARY, anchor="w",
            ).pack(side="left", padx=(PAD_SM, PAD_MD), pady=PAD_SM, expand=True, fill="x")

    def _export_csv(self):
        if not self.redaction_map or not self.redaction_map.entries:
            messagebox.showinfo("Export", "No redaction data to export.")
            return

        base = self.redaction_map.source_filename or "document"
        initial = base.rsplit(".", 1)[0] + "_redaction_map.csv"

        save_path = filedialog.asksaveasfilename(
            title="Export Redaction Map",
            initialfile=initial,
            defaultextension=".csv",
            filetypes=[("CSV files", "*.csv")],
        )
        if not save_path:
            return

        try:
            with open(save_path, "w", encoding="utf-8", newline="") as f:
                f.write(self.redaction_map.to_csv_string())
            messagebox.showinfo("Exported", f"Redaction map saved to:\n{save_path}")
        except Exception as e:
            messagebox.showerror("Error", f"Cannot export: {e}")

    # ─── CUSTOM RULES ──────────────────────────────────────────────

    def _add_rule(self):
        find_text = self.rule_find_entry.get().strip()
        if not find_text:
            return

        replace_text = self.rule_replace_entry.get().strip()
        if not replace_text:
            replace_text = "[REDACTED]"

        rule = CustomRedactionRule(find=find_text, replace=replace_text)
        self._custom_rules.append(rule)

        # Clear inputs
        self.rule_find_entry.delete(0, "end")
        self.rule_replace_entry.delete(0, "end")

        self._refresh_rules_list()
        self._save_rules()

    def _delete_rule(self, index: int):
        if 0 <= index < len(self._custom_rules):
            self._custom_rules.pop(index)
            self._refresh_rules_list()
            self._save_rules()

    def _refresh_rules_list(self):
        """Rebuild the rules list UI from the current rules."""
        for widget in self.rules_scroll.winfo_children():
            widget.destroy()

        if not self._custom_rules:
            self.rules_scroll.pack_forget()
            return

        self.rules_scroll.pack(fill="x", pady=(0, PAD_SM))

        for i, rule in enumerate(self._custom_rules):
            row = ctk.CTkFrame(
                self.rules_scroll, corner_radius=CORNER_INPUT,
                fg_color=CARD_BG, border_color=CARD_BORDER, border_width=1,
            )
            row.pack(fill="x", pady=(0, 4))

            ctk.CTkLabel(
                row, text=rule.find,
                font=self.fonts["body"], text_color=TEXT_PRIMARY,
            ).pack(side="left", padx=(PAD_MD, PAD_SM), pady=PAD_SM)

            ctk.CTkLabel(
                row, text="\u2192",
                font=self.fonts["caption"], text_color=TEXT_TERTIARY,
            ).pack(side="left", padx=4, pady=PAD_SM)

            ctk.CTkLabel(
                row, text=rule.replace,
                font=self.fonts["body"], text_color=TEXT_SECONDARY,
            ).pack(side="left", padx=(4, 0), pady=PAD_SM, expand=True, fill="x")

            idx = i  # Capture for closure
            ctk.CTkButton(
                row, text="\u2715", width=28, height=28,
                corner_radius=14, font=self.fonts["caption"],
                fg_color=CARD_BORDER, text_color=TEXT_SECONDARY,
                hover_color=DANGER,
                command=lambda idx=idx: self._delete_rule(idx),
            ).pack(side="right", padx=(PAD_SM, PAD_SM), pady=PAD_SM)

    def _save_rules(self):
        save_rules(self._custom_rules)

    # ─── LIFECYCLE ──────────────────────────────────────────────────

    def _on_close(self):
        self._save_rules()
        self.destroy()


def main():
    app = RedactorApp()
    app.mainloop()


if __name__ == "__main__":
    main()
