"""
PDF Table Extractor
-------------------
Streamlit app for extracting tables from text-based PDFs.

Flow:
  1. Upload PDF
  2. App auto-detects tables (pdfplumber) and shows previews
  3. User selects which tables to keep
  4. Optional: user adds manual table areas (page + bbox) via tabula-py
  5. User picks output format (CSV or Excel) and downloads

Run:
  streamlit run app.py
"""

from __future__ import annotations

import io
import zipfile
from dataclasses import dataclass, field
from typing import List, Optional

import pandas as pd
import pdfplumber
import streamlit as st

# tabula-py is the fallback for manual area extraction.
# Imported lazily inside the function so the app still loads if Java is missing.


# ----------------------------- Data model ------------------------------------


@dataclass
class DetectedTable:
    """One auto-detected table from pdfplumber."""

    page_number: int          # 1-indexed
    table_index: int          # index of the table within that page (0-indexed)
    dataframe: pd.DataFrame
    source: str = "auto"      # "auto" or "manual"

    @property
    def label(self) -> str:
        return f"Page {self.page_number} — Table {self.table_index + 1} ({self.source})"

    @property
    def sheet_name(self) -> str:
        # Excel sheet names: max 31 chars, no special chars
        base = f"P{self.page_number}_T{self.table_index + 1}"
        if self.source == "manual":
            base = f"P{self.page_number}_M{self.table_index + 1}"
        return base[:31]


@dataclass
class ManualArea:
    """A manually specified table area for tabula-py."""

    page_number: int
    top: float
    left: float
    bottom: float
    right: float
    note: str = ""

    @property
    def area_tuple(self) -> tuple[float, float, float, float]:
        # tabula expects (top, left, bottom, right)
        return (self.top, self.left, self.bottom, self.right)


# ----------------------------- Extraction logic ------------------------------


def extract_tables_pdfplumber(pdf_bytes: bytes) -> List[DetectedTable]:
    """Run pdfplumber auto-detection on every page."""
    detected: List[DetectedTable] = []
    with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
        for page_idx, page in enumerate(pdf.pages, start=1):
            try:
                page_tables = page.extract_tables()
            except Exception as e:
                st.warning(f"Page {page_idx}: pdfplumber error — {e}")
                continue

            for t_idx, raw in enumerate(page_tables):
                if not raw or len(raw) < 2:
                    continue  # skip empty / single-row noise

                df = _rows_to_dataframe(raw)
                if df.empty:
                    continue

                detected.append(
                    DetectedTable(
                        page_number=page_idx,
                        table_index=t_idx,
                        dataframe=df,
                        source="auto",
                    )
                )
    return detected


def extract_table_tabula_area(
    pdf_bytes: bytes, area: ManualArea, table_index: int
) -> Optional[DetectedTable]:
    """Use tabula-py with a manual area override."""
    try:
        import tabula  # noqa: WPS433
    except ImportError:
        st.error(
            "tabula-py is not installed. Run `pip install tabula-py` "
            "and ensure Java is available on your PATH."
        )
        return None

    # tabula reads from a file path or buffer
    buf = io.BytesIO(pdf_bytes)
    try:
        dfs = tabula.read_pdf(
            buf,
            pages=area.page_number,
            area=[list(area.area_tuple)],
            multiple_tables=True,
            stream=True,
        )
    except Exception as e:
        st.error(f"tabula-py extraction failed: {e}")
        return None

    if not dfs:
        st.warning(f"No table found in the specified area on page {area.page_number}.")
        return None

    df = dfs[0]
    if df.empty:
        return None

    return DetectedTable(
        page_number=area.page_number,
        table_index=table_index,
        dataframe=df,
        source="manual",
    )


def _rows_to_dataframe(rows: list[list[Optional[str]]]) -> pd.DataFrame:
    """Convert pdfplumber row output to a clean DataFrame.

    Strategy: treat the first non-empty row as header. Strip whitespace,
    convert empty strings to NaN, drop fully empty rows/columns.
    """
    cleaned = [[(c or "").strip() for c in row] for row in rows]

    # Find first row that has at least one non-empty cell
    header_idx = 0
    for i, row in enumerate(cleaned):
        if any(cell for cell in row):
            header_idx = i
            break

    header = cleaned[header_idx]
    body = cleaned[header_idx + 1:]

    # Deduplicate header columns (pandas hates duplicates)
    seen: dict[str, int] = {}
    deduped_header = []
    for col in header:
        col = col or "col"
        if col in seen:
            seen[col] += 1
            deduped_header.append(f"{col}_{seen[col]}")
        else:
            seen[col] = 0
            deduped_header.append(col)

    df = pd.DataFrame(body, columns=deduped_header)
    # Drop fully empty rows / columns
    df = df.replace("", pd.NA).dropna(how="all").dropna(axis=1, how="all")
    return df.reset_index(drop=True)


# ----------------------------- Output writers --------------------------------


def write_csv_zip(tables: List[DetectedTable]) -> bytes:
    """Bundle multiple CSVs into a zip."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for t in tables:
            csv_bytes = t.dataframe.to_csv(index=False).encode("utf-8")
            zf.writestr(f"{t.sheet_name}.csv", csv_bytes)
    return buf.getvalue()


def write_single_csv(table: DetectedTable) -> bytes:
    return table.dataframe.to_csv(index=False).encode("utf-8")


def write_excel(tables: List[DetectedTable]) -> bytes:
    """One workbook, one sheet per table."""
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        used_names: set[str] = set()
        for t in tables:
            name = t.sheet_name
            # Ensure uniqueness within workbook
            suffix = 1
            while name in used_names:
                name = f"{t.sheet_name[:28]}_{suffix}"
                suffix += 1
            used_names.add(name)
            t.dataframe.to_excel(writer, sheet_name=name, index=False)
    return buf.getvalue()


# ----------------------------- Streamlit UI ----------------------------------


def main() -> None:
    st.set_page_config(page_title="PDF Table Extractor", page_icon="📄", layout="wide")
    st.title("📄 PDF Table Extractor")
    st.caption("Text-based PDFs only. Auto-detect with pdfplumber, manual override with tabula-py.")

    # Session state
    if "detected" not in st.session_state:
        st.session_state.detected: List[DetectedTable] = []
    if "manual_tables" not in st.session_state:
        st.session_state.manual_tables: List[DetectedTable] = []
    if "pdf_bytes" not in st.session_state:
        st.session_state.pdf_bytes: Optional[bytes] = None
    if "pdf_name" not in st.session_state:
        st.session_state.pdf_name = "output"

    # --- Step 1: Upload ----------------------------------------------------
    uploaded = st.file_uploader("Upload a PDF", type=["pdf"])

    if uploaded is not None:
        new_bytes = uploaded.read()
        if new_bytes != st.session_state.pdf_bytes:
            st.session_state.pdf_bytes = new_bytes
            st.session_state.pdf_name = uploaded.name.rsplit(".", 1)[0]
            st.session_state.detected = []
            st.session_state.manual_tables = []

    if st.session_state.pdf_bytes is None:
        st.info("Upload a PDF to begin.")
        return

    # --- Step 2: Auto-detect -----------------------------------------------
    col_a, col_b = st.columns([1, 3])
    with col_a:
        if st.button("🔍 Auto-detect tables", type="primary"):
            with st.spinner("Scanning PDF..."):
                st.session_state.detected = extract_tables_pdfplumber(
                    st.session_state.pdf_bytes
                )
            if not st.session_state.detected:
                st.warning(
                    "No tables auto-detected. Try the manual area tool below, "
                    "or confirm the PDF is text-based (not scanned)."
                )

    with col_b:
        if st.session_state.detected:
            st.success(
                f"Detected {len(st.session_state.detected)} table(s). "
                "Preview and select below."
            )

    # --- Step 3: Show detected tables --------------------------------------
    all_tables = st.session_state.detected + st.session_state.manual_tables

    selected: List[DetectedTable] = []
    if all_tables:
        st.subheader("Detected tables")
        for i, table in enumerate(all_tables):
            with st.expander(table.label, expanded=False):
                keep = st.checkbox("Include in export", value=True, key=f"keep_{i}")
                st.dataframe(table.dataframe, use_container_width=True)
                if keep:
                    selected.append(table)

    # --- Step 4: Manual area override --------------------------------------
    with st.expander("➕ Manual area override (use if auto-detect missed a table)"):
        st.markdown(
            "Specify a rectangle on a page in **PDF points** (1 point = 1/72 inch). "
            "Origin is top-left. To find coordinates, open the PDF in a viewer "
            "that shows ruler positions, or use trial and error."
        )

        with st.form("manual_form", clear_on_submit=True):
            cols = st.columns(5)
            page = cols[0].number_input("Page", min_value=1, value=1, step=1)
            top = cols[1].number_input("Top", min_value=0.0, value=100.0, step=10.0)
            left = cols[2].number_input("Left", min_value=0.0, value=50.0, step=10.0)
            bottom = cols[3].number_input("Bottom", min_value=0.0, value=500.0, step=10.0)
            right = cols[4].number_input("Right", min_value=0.0, value=550.0, step=10.0)
            submit_area = st.form_submit_button("Extract from area")

        if submit_area:
            area = ManualArea(
                page_number=int(page),
                top=float(top),
                left=float(left),
                bottom=float(bottom),
                right=float(right),
            )
            new_idx = len(st.session_state.manual_tables)
            with st.spinner("Extracting via tabula-py..."):
                manual = extract_table_tabula_area(
                    st.session_state.pdf_bytes, area, new_idx
                )
            if manual is not None:
                st.session_state.manual_tables.append(manual)
                st.rerun()

    # --- Step 5: Output format & download ----------------------------------
    if not selected:
        if all_tables:
            st.info("Tick at least one table to export.")
        return

    st.subheader("Export")
    fmt = st.radio("Output format", ["Excel (.xlsx)", "CSV (.zip if multiple)"])

    if fmt.startswith("Excel"):
        data = write_excel(selected)
        st.download_button(
            label=f"⬇️ Download {st.session_state.pdf_name}_tables.xlsx",
            data=data,
            file_name=f"{st.session_state.pdf_name}_tables.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
    else:
        if len(selected) == 1:
            data = write_single_csv(selected[0])
            st.download_button(
                label=f"⬇️ Download {st.session_state.pdf_name}_table.csv",
                data=data,
                file_name=f"{st.session_state.pdf_name}_table.csv",
                mime="text/csv",
            )
        else:
            data = write_csv_zip(selected)
            st.download_button(
                label=f"⬇️ Download {st.session_state.pdf_name}_tables.zip",
                data=data,
                file_name=f"{st.session_state.pdf_name}_tables.zip",
                mime="application/zip",
            )


if __name__ == "__main__":
    main()
