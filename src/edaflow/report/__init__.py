"""Module 5 (part 2) - Report generator: HTML (always) and PDF (when ReportLab is installed)."""

from edaflow.report.html_report import render_html, write_html_report
from edaflow.report.pdf_report import PDF_AVAILABLE, build_pdf, write_pdf_report

__all__ = ["PDF_AVAILABLE", "build_pdf", "render_html", "write_html_report", "write_pdf_report"]
