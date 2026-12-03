"""Render through the packaged DOCX renderer using installed Word on Windows."""
from __future__ import annotations
import importlib.util
from pathlib import Path
import sys
import tempfile
import win32com.client

SKILL = Path("C:/Users/Lenovo/.codex/plugins/cache/openai-primary-runtime/documents/26.1105.12137/skills/documents")
spec = importlib.util.spec_from_file_location("packaged_docx_renderer", SKILL / "render_docx.py")
renderer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(renderer)


def native_word_pdf(doc_path, user_profile, convert_tmp_dir, stem, verbose=False):
    """Export a read-only document with Word; never save the input during rendering."""
    target = str(Path(convert_tmp_dir) / (stem + ".pdf"))
    word = win32com.client.DispatchEx("Word.Application")
    doc = None
    try:
        word.Visible = False
        word.DisplayAlerts = 0
        word.AutomationSecurity = 3
        doc = word.Documents.Open(str(Path(doc_path).resolve()), False, True, False)
        doc.ExportAsFixedFormat(target, 17)
    finally:
        if doc is not None:
            try:
                doc.Close(0)
            except Exception:
                pass
        try:
            word.Quit(0)
        except Exception:
            pass
    return target, ["Native Word PDF export; input opened read-only and not saved"]


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    renderer.convert_to_pdf = native_word_pdf
    renderer.main()
