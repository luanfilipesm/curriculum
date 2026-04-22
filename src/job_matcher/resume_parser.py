from __future__ import annotations

import re
from io import BytesIO

from pypdf import PdfReader


def read_resume(uploaded_file, raw_text: str) -> str:
    if uploaded_file is not None:
        suffix = uploaded_file.name.lower().rsplit(".", maxsplit=1)[-1]
        file_bytes = uploaded_file.getvalue()

        if suffix == "pdf":
            reader = PdfReader(BytesIO(file_bytes))
            text = "\n".join(page.extract_text() or "" for page in reader.pages)
        else:
            text = file_bytes.decode("utf-8", errors="ignore")
        return normalize_text(text)

    return normalize_text(raw_text)


def normalize_text(text: str) -> str:
    text = text.replace("\x00", " ")
    text = re.sub(r"\s+", " ", text)
    return text.strip()
