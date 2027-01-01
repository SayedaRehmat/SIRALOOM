"""Did tabix really look? An empty answer means "this source does not list the variant" only when it did."""


def why_it_failed(returncode: int, stderr: str | None) -> str | None:
    """tabix ends with 0 when a place, or a whole chromosome, holds nothing. 1 means that the file or its index could not be read.

    1 was taken for "no match": with the storage gone in the middle of an analysis, every variant counted as not listed in gnomAD.
    A file that was cut ends with 0 and a warning.
    """
    text = (stderr or "").strip()
    if returncode != 0:
        return text or f"tabix failed with code {returncode}"
    return text if "truncated" in text.lower() or "[E::" in text else None
