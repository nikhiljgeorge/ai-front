#!/usr/bin/env python3
import argparse
import hashlib
import pathlib
import re
import sys

import fitz

try:
    import pypandoc
except Exception:
    pypandoc = None

try:
    import pdfplumber
except Exception:
    pdfplumber = None

HEADING_PATTERNS = [
    r'^abstract\b',
    r'^introduction\b',
    r'^conclusion\b',
    r'^references\b',
    r'^bibliography\b',
    r'^acknowledg',
    r'^results?\b',
    r'^discussion\b',
    r'^methods?\b',
    r'^experimental\b',
    r'^acknowledgments?\b',
]


def sanitize_filename(text: str) -> str:
    return re.sub(r'[^A-Za-z0-9_.-]+', '_', text).strip('_')


def normalize_text(text: str) -> str:
    # Normalize newlines, remove hyphenation at line breaks and reflow soft line breaks
    text = text.replace('\r\n', '\n').replace('\r', '\n')
    text = re.sub(r'([A-Za-z0-9])\-\n([A-Za-z0-9])', r'\1\2', text)
    # Replace single newlines inside paragraphs with spaces
    text = re.sub(r'(?<!\n)\n(?!\n)', ' ', text)
    # Collapse many newlines
    text = re.sub(r'\n{3,}', '\n\n', text)
    return text.strip()


def is_heading_line(line: str) -> bool:
    text = line.strip()
    if not text or len(text) > 200:
        return False
    if re.match(r'^\d+(?:\.\d+)*\s+', text):
        return True
    for pattern in HEADING_PATTERNS:
        if re.match(pattern, text, re.IGNORECASE):
            return True
    return False


def text_to_markdown(text: str) -> str:
    text = normalize_text(text)
    lines = []
    last_blank = False
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            if not last_blank:
                lines.append('')
            last_blank = True
            continue
        last_blank = False
        if is_heading_line(line):
            lines.append('## ' + line)
        else:
            lines.append(line)
    return '\n'.join(lines).strip() + '\n'


def table_to_markdown(table):
    if not table:
        return ''
    rows = [row for row in table if any(cell not in (None, '') for cell in row)]
    if len(rows) < 2:
        return ''
    header = [str(cell or '') for cell in rows[0]]
    body = rows[1:]
    lines = ['| ' + ' | '.join(header) + ' |']
    lines.append('| ' + ' | '.join(['---'] * len(header)) + ' |')
    for row in body:
        lines.append('| ' + ' | '.join(str(cell or '') for cell in row) + ' |')
    return '\n'.join(lines) + '\n'


def convert_with_pandoc(input_path: pathlib.Path) -> str | None:
    if pypandoc is None:
        return None
    try:
        return pypandoc.convert_file(str(input_path), 'md')
    except Exception:
        return None


def extract_text_with_pdfplumber(input_path: pathlib.Path, debug: bool = False) -> str:
    if pdfplumber is None:
        raise RuntimeError('pdfplumber is not installed; install requirements or use Pandoc.')

    pages = []
    with pdfplumber.open(str(input_path)) as pdf:
        for index, page in enumerate(pdf.pages, start=1):
            text = page.extract_text() or ''
            text = normalize_text(text)
            if text:
                pages.append(text)
            tables = page.extract_tables()
            for table in tables:
                md_table = table_to_markdown(table)
                if md_table:
                    pages.append(md_table)
            if debug:
                print(f'Extracted page {index} text length {len(text)}', file=sys.stderr)
    return '\n\n'.join(pages).strip() + '\n'


def save_image_bytes(data: bytes, path: pathlib.Path) -> pathlib.Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


def save_page_snapshot(page: fitz.Page, path: pathlib.Path, zoom: float = 2.0) -> pathlib.Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    mat = fitz.Matrix(zoom, zoom)
    pix = page.get_pixmap(matrix=mat, alpha=False)
    path = path.with_suffix('.png')
    pix.save(str(path))
    return path


def extract_images_from_page(doc: fitz.Document, page: fitz.Page, images_dir: pathlib.Path, page_index: int, debug: bool = False):
    extracted = {}
    seen_hashes = set()
    for idx, img in enumerate(page.get_images(full=True), start=1):
        xref = img[0]
        width = img[2]
        height = img[3]
        # skip tiny fragments
        if width < 100 or height < 100 or width * height < 5000:
            continue
        image_info = doc.extract_image(xref)
        if image_info is None:
            continue
        image_bytes = image_info['image']
        image_hash = hashlib.sha256(image_bytes).hexdigest()
        if image_hash in seen_hashes:
            continue
        seen_hashes.add(image_hash)
        ext = image_info.get('ext', 'png')
        image_name = f'figure_p{page_index + 1}_{idx}.{ext}'
        image_path = images_dir / image_name
        save_image_bytes(image_bytes, image_path)
        extracted[xref] = image_path
        if debug:
            print(f'  saved figure image {image_path} ({width}x{height})', file=sys.stderr)
    return extracted


def build_markdown_for_page(
    doc: fitz.Document,
    page: fitz.Page,
    page_index: int,
    images_dir: pathlib.Path,
    include_figure_images: bool,
    include_page_image: bool,
    page_image_dir: pathlib.Path,
    debug: bool = False,
):
    markdown = []
    page_text = page.get_text('text') or ''
    page_text = normalize_text(page_text)
    if page_text:
        markdown.append(text_to_markdown(page_text))
    else:
        markdown.append(f'<!-- Page {page_index + 1} has no extractable text -->')

    if include_figure_images:
        image_map = extract_images_from_page(doc, page, images_dir, page_index, debug=debug)
        if image_map:
            markdown.append('')
            markdown.append('### Extracted figures')
            markdown.append('')
            for image_path in sorted(image_map.values()):
                markdown.append(f'![Figure page {page_index + 1}]({pathlib.Path(images_dir.name) / image_path.name})')

    if include_page_image:
        snapshot_path = save_page_snapshot(page, page_image_dir / f'page_{page_index + 1}')
        markdown.append('')
        markdown.append(f'![Page {page_index + 1} image]({pathlib.Path(page_image_dir.name) / snapshot_path.name})')

    return '\n'.join(markdown).strip() + '\n'


def convert_pdf_to_markdown(
    input_path: pathlib.Path,
    output_path: pathlib.Path,
    include_figure_images: bool = True,
    include_page_images: bool = False,
    debug: bool = False,
):
    if not input_path.exists():
        raise FileNotFoundError(f'Input PDF not found: {input_path}')

    output_path.parent.mkdir(parents=True, exist_ok=True)
    assets_dir = output_path.parent / f'{output_path.stem}_assets'
    figure_dir = assets_dir / 'figures'
    page_image_dir = assets_dir / 'pages'
    if include_figure_images:
        figure_dir.mkdir(parents=True, exist_ok=True)
    if include_page_images:
        page_image_dir.mkdir(parents=True, exist_ok=True)

    # Primary extraction: try pandoc -> pdfplumber -> fitz fallback
    markdown = None
    markdown = convert_with_pandoc(input_path)
    if markdown is not None:
        if debug:
            print('Converted with pypandoc', file=sys.stderr)
    else:
        if pdfplumber is not None:
            markdown = extract_text_with_pdfplumber(input_path, debug=debug)
        else:
            text = []
            doc = fitz.open(str(input_path))
            for page in doc:
                page_text = page.get_text('text') or ''
                text.append(normalize_text(page_text))
            markdown = '\n\n'.join(text)
        if debug:
            print('Converted with fallback extractor', file=sys.stderr)

    output_lines = [f'# {input_path.stem}', '']
    output_lines.append(markdown.strip())
    output_lines.append('')

    # Append per-page assets (figures, page images) for fidelity
    doc = fitz.open(str(input_path))
    for page_index in range(len(doc)):
        page = doc[page_index]
        page_section = build_markdown_for_page(
            doc,
            page,
            page_index,
            figure_dir,
            include_figure_images,
            include_page_images,
            page_image_dir,
            debug=debug,
        )
        output_lines.append(f'<!-- Page boundary: {page_index + 1} -->')
        output_lines.append(page_section)

    output_text = '\n'.join(line for line in output_lines if line is not None).strip() + '\n'
    output_path.write_text(output_text, encoding='utf-8')

    if debug:
        print(f'Wrote markdown to {output_path}', file=sys.stderr)
        if include_figure_images:
            print(f'Figure assets saved in {figure_dir}', file=sys.stderr)
        if include_page_images:
            print(f'Page snapshots saved in {page_image_dir}', file=sys.stderr)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description='Convert a scientific PDF paper into Markdown.')
    parser.add_argument('input_pdf', type=pathlib.Path, help='Source PDF file')
    parser.add_argument('output_md', type=pathlib.Path, help='Destination Markdown file')
    parser.add_argument('--no-figure-images', action='store_true', help='Do not save extracted figure images')
    parser.add_argument('--include-page-images', action='store_true', help='Render each PDF page as an embedded PNG page snapshot')
    parser.add_argument('--debug', action='store_true', help='Print debug diagnostics')
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    convert_pdf_to_markdown(
        args.input_pdf,
        args.output_md,
        include_figure_images=not args.no_figure_images,
        include_page_images=args.include_page_images,
        debug=args.debug,
    )
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
