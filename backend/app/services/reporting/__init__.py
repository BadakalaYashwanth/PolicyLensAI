"""PDF report generation (Step 10).

`data.py` prepares a ReportData snapshot from SAVED analysis rows only
(no re-analysis, no LLM calls). `pdf.py` renders it with ReportLab.
The PDF must faithfully represent the saved analysis — nothing is
invented, modified, or exaggerated at render time.
"""
