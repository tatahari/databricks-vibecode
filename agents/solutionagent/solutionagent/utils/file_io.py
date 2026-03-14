"""Safe file I/O for the output directory."""

from pathlib import Path


def ensure_output_dir(output_dir: Path) -> Path:
    output_dir.mkdir(parents=True, exist_ok=True)
    return output_dir


def safe_write(output_dir: Path, filename: str, content: str) -> Path:
    """Write content to a file in the output directory, preventing path traversal."""
    # Block path traversal
    if ".." in filename:
        filename = Path(filename).name

    file_path = output_dir / filename
    file_path.parent.mkdir(parents=True, exist_ok=True)
    file_path.write_text(content, encoding="utf-8")
    return file_path


def list_output_files(output_dir: Path) -> list[Path]:
    if not output_dir.exists():
        return []
    return sorted(
        (p for p in output_dir.rglob("*") if p.is_file()),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
