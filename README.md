# PDF Paper to Markdown Converter

This project converts a scientific paper PDF into Markdown and extracts related images.
It uses a multi-stage extraction pipeline to preserve as much structure as possible, while also capturing page snapshots when needed.

## What this project does

- Extracts selectable text from PDF pages
- Reflows text into readable Markdown
- Preserves headings and sections when possible
- Extracts tables into Markdown table syntax
- Saves embedded figure images and optional page snapshots
- Falls back to raw page extraction if the preferred tools fail

## Recent work and notes

- Installed and configured `pypandoc` and `pdfplumber` in the project virtual environment.
- `convert_pdf_paper.py` first tries Pandoc, then `pdfplumber`, and finally falls back to `PyMuPDF` extraction.
- The current extraction path successfully uses `pdfplumber` for text extraction after the dependency install.
- Figure extraction is still handled with `PyMuPDF` and can produce many small image fragments on complex scientific PDF layouts.

## Setup

```bash
cd /home/nikhil/code/ai-front
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

## Usage

```bash
python convert_pdf_paper.py input.pdf output.md
```

Optional flags:

- `--include-page-images` : render each PDF page as an image and embed it in the Markdown.
- `--no-figure-images` : do not save extracted figure images from the PDF.
- `--debug` : print processing diagnostics to stderr.

Example:

```bash
python convert_pdf_paper.py 2509.24527v1.pdf paper_converted.md --include-page-images --debug
```

## Output

- `paper_converted.md` or the specified Markdown file contains extracted text and image links.
- `*_assets/figures/` contains saved figure and embedded images.
- `*_assets/pages/` contains PNG snapshots of rendered PDF pages when `--include-page-images` is used.

## Limitations

- PDF viewers can render any page because they only rasterize page instructions.
- Text extraction and semantic conversion are harder because PDFs store content as positioned drawing commands, not structured paragraphs.
- The current implementation is a proof-of-concept; a more robust pipeline would use layout-aware document models or dedicated scientific-paper parsers for better figure/caption and equation handling.
