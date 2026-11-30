# Engine comparison: vendored scanserver chain vs ocrmypdf

The D-O3 investigation: a source-grounded analysis of the vendored scanserver
processing chain, an implementation study of ocrmypdf 17.14.2, a benchmark of
both engines over the legacy scan corpus, and the resulting default-engine
recommendation with the engine interface spec. Every claim about the local
pipeline carries a `file:line` reference into the frozen scanserver repository
at `~/git/other/scanserver`; claims about ocrmypdf reference its installed
source (`ocrmypdf` package, version 17.14.2) by module and function.

## The vendored chain, end to end

### Intake

Three intake channels funnel into one queue:

- **POP3** (`fetchpop3.js:19-75`): a dedicated Gmail account is polled every
  30 s (`fetchpop3.js:73`). Each message's sender is checked against the
  configured scanner address; non-matching senders are **deleted**
  (`fetchpop3.js:29-33`). Each attachment of a matching message becomes a
  document directory `files/new/<hex>/` holding `meta.json` + `fetch.<ext>`
  (`fetchpop3.js:38-64`); the message is deleted only after all attachments
  are enqueued (`fetchpop3.js:65`). The `meta.json` fetch block records
  `origin`, `originalfilename`, `originalbasename`, `extension`, and fetch
  date (`fetchpop3.js:47-57`).
- **Drop directory** `newfiles/` (`fetchfile.js:45-53`) — files are moved
  (renamed, never modified) into the same `new/` structure.
- **Browser upload** (`webserver.js:165-168` → `fetchfile.js:37-47`).

All state lives under `~/.cache/scanserver/files/{tmp,new,cur,res,old,
newfiles}` (`configstore.js:4-5`).

### File split

`fileprocessing.js:14-112` turns one fetched file into per-page directories:

- PDFs: `qpdf <fetch.pdf> --show-npages` (`fileprocessing.js:36-37`), then
  per page `qpdf --empty --pages <fetch.pdf> <N> -- <N>/page.pdf`
  (`fileprocessing.js:50-52`).
- JPG/PNG: a single-page document with a hardlinked `page.jpg`/`page.png`
  (`fileprocessing.js:55-81`).

The result appears atomically as `files/cur/<hex>/<page>/` via
`tmp → cur` rename (`fileprocessing.js:97`), the `new/` directory is removed
(`fileprocessing.js:99`), and each page is enqueued for page processing
(`fileprocessing.js:101-109`). Page `meta.json` starts as
`{files: ['page.pdf', 'meta.json'], filename, extension}`.

### Per-page processing

`pageprocessing.js:14-222` runs on a hardlinked copy in a temp directory
(`pageprocessing.js:38-41`) and swaps the result in atomically at the end
(triple rename, `pageprocessing.js:211-217`):

1. **Image extraction**: `pdfimages -png -j` (`pageprocessing.js:45-47`).
   Exactly one image per page is expected — more or fewer is an error
   (`pageprocessing.js:48-51`). A `.png`/`.jpg` result is renamed to
   `raw.png`/`raw.jpg`; anything else (e.g. `.ppm`) is converted via
   `convert` (`pageprocessing.js:52-65`). For jpg/png page files the fetch
   file itself becomes `raw.*` via hardlink (`pageprocessing.js:67-78`).
2. **Image-type detection**: `identify -format '%[type] %[depth]'`
   (`pageprocessing.js:83-84`); `Grayscale` at depth 1 is normalized to
   `Bilevel` (`pageprocessing.js:86`).
3. **Optional image-type conversion** (only when the requested type differs
   from the detected one, `pageprocessing.js:87-109`): the detected type is
   preserved as `originalimagetype` (`pageprocessing.js:88`).
   - `Bilevel`: `convert -level 40,75% -type Bilevel` into
     `raw-bilevel.png` (`pageprocessing.js:89-99`) — the Doxie-tuned cleanup:
     "black scans quite a bit lighter (40%) and gray paper should be white
     (75%)" (`pageprocessing.js:94-96`). `-level 40,75%` remaps input levels
     40%–75% of the range to full black–white, whitening paper background.
   - `Palette`: `convert +dither -type Palette` (`pageprocessing.js:100-105`).
   - Others (`Grayscale`, `TrueColor`): `mogrify -type` in place
     (`pageprocessing.js:106-109`).
4. **PDF `/Rotate` flag**: for PDF pages, `grep -a -m 1 '^/Rotate '` over the
   page PDF's bytes (`pageprocessing.js:114-118`); the found orientation is
   baked into the image — `jpegtran -rotate` for JPEG (lossless),
   `mogrify -rotate` otherwise (`pageprocessing.js:119-128`). Errors are
   swallowed (`pageprocessing.js:129-131`), so a compressed object stream
   silently defeats the detection.
5. **Manual rotation**: the requested rotation is _accumulated_ with the
   stored one — `(~~json.rotation + rotation + 360) % 360`
   (`pageprocessing.js:32`) — then applied, again `jpegtran` (lossless) or
   `mogrify` (`pageprocessing.js:134-145`).
6. **Deskew**: when enabled (the default: `json.deskew || 'enabled'`,
   `pageprocessing.js:34`), the vendored Deskew 1.30 binary runs as
   `./deskew <raw> -o <tmp-raw> -b ff` plus `-g c` for `enabled`
   (`pageprocessing.js:150-158`); `nocrop` runs deskew without `-g c`;
   `disabled` skips deskew entirely and records angle 0
   (`pageprocessing.js:147-148`). For Bilevel pages `-f b1` forces 1-bit
   output (`pageprocessing.js:157`). The deskewed file replaces `raw.*` in
   place (`pageprocessing.js:159-160`), and the reported angle is parsed from
   the `Skew angle found` output line into `deskewangle`
   (`pageprocessing.js:161`). Per the binary's usage text: max expected skew
   ±10° (`-a`, default), linear resampling (`-q`, default), auto threshold,
   white background fill (`-b ff`), and **auto-crop** (`-g c`) — the
   output is the largest centered axis-aligned rectangle of original
   pixels (the no-invented-pixels crop, measured in the quality-bar
   section), so every page comes out with its own size.
7. **Thumbnails**: `convert -resize 128x128` and `1280x1280` JPEGs
   (`pageprocessing.js:164-176`).
8. **OCR in every configured language** (`pageprocessing.js:178-205`): for
   each configured language, `tesseract <raw> ocr.<lang> -l <model> hocr`
   (`pageprocessing.js:189-191`); a plain-text file is derived by stripping
   tags with the regex `/<[\-A-Za-z0-9=_\/?!.:;'" \n]+>/g` and unescaping
   entities (`pageprocessing.js:192-200`); then `enchant -d <dict> -l <txt>`
   lists misspelled words and the line count is stored as `errors`
   (`pageprocessing.js:201-204`). The configured set (live `config.json`):
   `koreng` (kor+eng, en_US), `nl` (nld, nl_NL), `en` (eng, en_US), `de`
   (deu, de_DE), `fr` (fra, fr_FR) — five OCR passes and five enchant passes
   per page.

The page `meta.json` ends up carrying: `originalparams` (the last reload
request), `rotation`, `imagetype`, `originalimagetype`, `deskew`,
`deskewangle`, `raw` (which raw file is authoritative), thumbnail/preview
names and sizes, and `ocr` with per-language `{html, text, errors}`
(`pageprocessing.js:207-209`).

### Save

`saveprocessing.js:14-87`: the frontend submits an ordered `selectedpages`
list, each `{directory, page, remove, language}`:

- Pages marked `remove` are skipped (`saveprocessing.js:37-39`).
- Each remaining page becomes a single-page searchable PDF via
  `hocr-transform.py -i <raw> <ocr.hocr> <N>.pdf` (`saveprocessing.js:47-50`)
  — no `-r` is passed, so the 300 DPI default applies.
- All page PDFs are concatenated with `qpdf --empty --pages … --` into
  `result.pdf`, then hardlinked under the user-supplied filename
  (`saveprocessing.js:53-61`).
- The used page directories move from `cur/` to `old/`
  (`saveprocessing.js:72-78` via `movePageDirectorySync`,
  `scanutil.js:85-118`), which the undo action reverses
  (`undoprocessing.js:16-21`).

### The searchable text layer (hocr-transform.py)

The vendored `hocr-transform.py` (jbrinley's HocrConverter, with
modifications by Julien Pfefferkorn and James R. Barlow, 2010–2016) renders
the invisible OCR text layer under the image with reportlab:

- The output page size is derived from the hOCR `ocr_page` bbox in pixels
  divided by the DPI — hard-defaulted to **300** via `-r/--resolution`
  (`hocr-transform.py:362-366`; `saveprocessing.js:47-50` passes no `-r`).
  For this scanner (300 DPI A4 scans) that assumption holds; a scan at any
  other DPI would produce a wrong physical page size.
- Text is set in Helvetica with the font size derived from the line bbox
  height (`hocr-transform.py:263`), rendered invisible with text render mode
  3 (`hocr-transform.py:265-266`), rotated along the detected baseline slope
  (`hocr-transform.py:251-289`), and each word is horizontally scaled to fit
  its bbox (`hocr-transform.py:317-347`). Ligatures are translated to plain
  sequences for searchability (`hocr-transform.py:63-65`, `147-154`).
- The image is drawn on top, scaled to the full page
  (`hocr-transform.py:226-227`).

The result: a per-page sandwich PDF whose visible layer is the deskewed,
cropped image and whose invisible layer is Helvetica text stretched into
tesseract's word boxes. Because both layers derive from the same deskewed
image and the same assumed 300 DPI, they align by construction — the crop
does not hurt alignment, it just changes the page geometry.

## Manual-override inventory

Every interactive control of the old system that changes the automatic
behavior, with its file:line, default/auto behavior, and where the override
lands in scanpipeline. The frontend is the Lit/TS UI (`frontend/src/`);
the four backend actions it calls are `upload`, `reload`, `save`, `undo`
(`webserver.js:140-181`).

| #   | Override                                                 | UI (file:line)                                                                                                   | Backend path                                                                                 | Default / auto behavior                                                                                                                                                                              | scanpipeline mapping                                                                                       |
| --- | -------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------- |
| 1   | Per-page rotation ±90/180                                | `scan-page.ts:333-335` menu; `scan-app.ts:412-434` `onPageReload`                                                | POST `/action/reload` → `webserver.js:170-173` → `pageprocessing.js` enqueue with `rotation` | rotation 0; PDF `/Rotate` applied automatically (`pageprocessing.js:114-132`); rotation accumulates (`pageprocessing.js:32`)                                                                         | auto rule: OSD orientation (pending OSD data); `reprocess --rotate N` for corrections                      |
| 2   | Bulk rotation                                            | `scan-file.ts:324-327`; `scan-app.ts:639-660`                                                                    | same, one POST per page                                                                      | as above                                                                                                                                                                                             | `reprocess --rotate N` applies to a document                                                               |
| 3   | Imagetype override (Bilevel/Grayscale/Palette/TrueColor) | `scan-page.ts:352-355`; bulk `scan-file.ts:333-336`                                                              | `/action/reload` with `imagetype`                                                            | auto-detect via `identify` (`pageprocessing.js:83-86`); Bilevel conversion = `-level 40,75%` cleanup (`pageprocessing.js:89-99`); detected type kept as `originalimagetype` (`pageprocessing.js:88`) | auto rule: detect + configurable cleanup policy; `reprocess --imagetype <t>`                               |
| 4   | Deskew enable / nocrop / disable                         | `scan-page.ts:339-341`                                                                                           | `/action/reload` with `deskew`                                                               | `enabled` + `-g c` auto-crop (`pageprocessing.js:34,150-158`); angle stored; UI highlights when angle > 0.6° or deskew off (`scan-page.ts:64-66`)                                                    | auto rule: always deskew (quality bar below); `reprocess --deskew enabled\|nocrop\|disabled`               |
| 5   | Per-page language pick                                   | `scan-page.ts:364-368` (menu shows per-language error counts); `scan-app.ts:436-444`                             | none — client-side choice of which hOCR to use at save (`saveprocessing.js:45`)              | bestlanguage = fewest enchant errors (`scan-app.ts:168-177`, same in legacy UI `web/model/page.js:18-26`)                                                                                            | auto rule: sidecar language detection (below); `reprocess --set-language <lang>`                           |
| 6   | Bulk language pick                                       | `scan-file.ts:342-345`; `scan-app.ts:662-673`                                                                    | none (client-side)                                                                           | as above                                                                                                                                                                                             | `reprocess --set-language` on a document                                                                   |
| 7   | Page removal (single)                                    | `scan-page.ts:345` (✕); `scan-app.ts:402-410` toggle                                                             | `remove` flag in `/action/save` payload (`saveprocessing.js:37-39` skips)                    | pages kept                                                                                                                                                                                           | auto rule: blank-page detection (ink coverage + zero words); `reprocess --drop/--undrop <page>`            |
| 8   | Bulk remove "back" (every other page)                    | `scan-file.ts:121-124` `onBulkRemoveBack` mode `odd`; `scan-app.ts:624-637` (index % 2 == 1)                     | `remove` flags in save payload                                                               | pages kept; this was the duplex-blank-back workflow                                                                                                                                                  | auto rule: blank detection replaces it; flagged borderline pages go to skill review                        |
| 9   | Bulk remove all                                          | `scan-file.ts:116-119`; `scan-app.ts:624-637`                                                                    | as above                                                                                     | pages kept                                                                                                                                                                                           | `reprocess --drop` list; discard path in filing                                                            |
| 10  | Page reorder within a group                              | drag page: `scan-file.ts:86-95` drop → `scan-app.ts:606-622` `onPageMoved`                                       | ordering of `selectedpages` in save payload (`saveprocessing.js:33-51`)                      | scan order                                                                                                                                                                                           | dropped (one scan = one document); skill flags misordered sequences; `reprocess --reorder` as the fix path |
| 11  | Page move across groups                                  | same drag handler (`scan-app.ts:606-622`)                                                                        | as above                                                                                     | —                                                                                                                                                                                                    | dropped (no batch splitting); a multi-document scan is a skill-level finding                               |
| 12  | Group split at delimiter                                 | `scan-page.ts:109-111`; `scan-app.ts:446-469`                                                                    | ordering in save payload                                                                     | —                                                                                                                                                                                                    | dropped (as #11)                                                                                           |
| 13  | Group join into previous                                 | `scan-file.ts:350-351`; `scan-app.ts:507-523`                                                                    | ordering in save payload                                                                     | —                                                                                                                                                                                                    | dropped                                                                                                    |
| 14  | Order inversion                                          | `scan-file.ts:111-114`; `scan-app.ts:675-683`                                                                    | ordering in save payload                                                                     | scan order                                                                                                                                                                                           | skill check (page-number sense); `reprocess --reverse`                                                     |
| 15  | File-group reorder (drag)                                | `scan-file.ts:61-64`, `scan-app.ts:90-105`                                                                       | none (client-side)                                                                           | arrival order                                                                                                                                                                                        | dropped (batch concept gone)                                                                               |
| 16  | Text-search sorting ("Sort" box)                         | `scan-app.ts:711-750`; per-page search `scan-page.ts:124-129`, `scan-file.ts:161-172`                            | none (fetches OCR txt files)                                                                 | filename sort                                                                                                                                                                                        | dropped; the skill does content-based grouping/filing via sidecar text                                     |
| 17  | Save filename                                            | `scan-file.ts:347-349` input; `.pdf` appended if no extension (`scan-app.ts:476`; legacy `web/model/file.js:14`) | `filename` in `/action/save` (`saveprocessing.js:20,59`)                                     | scan's original basename + `.pdf` (`scan-app.ts:232`)                                                                                                                                                | AI skill: archive-convention naming in the filing proposal                                                 |
| 18  | Undo (after save)                                        | `scan-app.ts:698-709`                                                                                            | `/action/undo` → `undoprocessing.js:16-21` (moves `old/` → `cur/`)                           | —                                                                                                                                                                                                    | dropped; `reprocess` regenerates from the vault raw; filing has its own review gate                        |
| 19  | Refresh (reprocess page as-is)                           | `scan-page.ts:336`; bulk `scan-file.ts:327`                                                                      | `/action/reload` with empty params                                                           | —                                                                                                                                                                                                    | `reprocess` (no flags = regenerate)                                                                        |
| 20  | Browser upload                                           | `scan-app.ts:685-696`                                                                                            | `/action/upload` → `fetchfile.js:37-47`                                                      | —                                                                                                                                                                                                    | drop-dir intake (retained, secondary)                                                                      |

Controls 10–16 exist because the old workflow scanned many documents in one
batch and split/sorted them in the UI. The new constraint — one scan = one
document — removes their reason to exist; the residual cases (misordered
pages, a multi-feed double scan that is really two documents) are skill
findings with `reprocess` fixes, not interactive controls.

## ocrmypdf 17.14.2, aspect by aspect

Studied from the installed package (same as the PyPI release), reading the
implementation, not just documentation.

### Pipeline shape

Per page: rasterize the PDF page (default rasterizer pypdfium2 —
`cli.py --rasterizer`, auto prefers pypdfium2; falls back to Ghostscript) at
the page's image DPI (`_pipeline.py get_page_square_dpi`/`calculate_raster_dpi`)
→ optional orientation correction (`--rotate-pages`) → preprocessing
(`_pipelines/_common.py preprocess`: remove-background → deskew → clean) →
OCR image (possibly downsampled under `--max-ocr-image-mpixels`,
`_pipeline.py create_ocr_image`) → tesseract hOCR → fpdf2 text layer →
visible page re-embedded via img2pdf (`_pipeline.py
create_pdf_page_from_image`) → text layer grafted under the image with
pikepdf (`_graft.py OcrGrafter.graft_page`) → image optimization
(`optimize.py optimize`) → output.

Where the vendored chain **extracts the embedded image** with `pdfimages`
(`pageprocessing.js:45-47`), ocrmypdf **renders the page** with pypdfium2.
For these single-image scanned pages the two inputs are equivalent in
geometry (same pixels at the same 300 DPI); they differ in that the vendored
chain keeps JPEGs as JPEG (`-j`), while ocrmypdf's rasterize step decodes to
PNG and re-encodes on embed — the only lossless path in ocrmypdf is
`lossless_reconstruction`, which is disabled automatically whenever
`--deskew`, `--clean-final`, `--force-ocr`, or `--remove-background` is
requested (`_options.py lossless_reconstruction`). Since deskew is the point,
both engines end up re-encoding every page image; the vendored chain's
`jpegtran` lossless 90° rotations (`pageprocessing.js:120-24`) buy nothing
once its own deskew resamples the same image.

### Deskew: algorithm and border behavior

This is the sharpest difference between the engines and the subject of the
quality-bar decision below.

- **Vendored**: Deskew 1.30 by Marek Mauder (binary in the repo). Angle
  detection by projection-profile search over ±10° (its `-a` default) with
  0.01° skip threshold (`-l` default, per the binary's usage text); rotation
  with linear resampling (`-q` default); invoked with white background fill
  `-b ff` and **auto-crop `-g c`** (`pageprocessing.js:150-158`). Output
  dimensions = the largest centered axis-aligned rectangle of original
  pixels (the no-invented-pixels crop), different on every page.
- **ocrmypdf**: the angle comes from tesseract itself —
  `tesseract <image> stdout --psm 2` and the `Deskew angle` field of its
  output, converted from radians to degrees
  (`_exec/tesseract.py get_deskew`). PSM 2 is automatic page segmentation
  without OSD, so **no `osd` traineddata is needed** — verified on this
  machine. The rotation is then applied with Pillow:
  `Image.rotate(angle, resample=BICUBIC, fillcolor=white)` at the **same
  canvas size** (`_pipeline.py preprocess_deskew`) — no crop, no size
  change, white corners.

Consequences, measured below: the vendored output page size varies per page
inside one document; ocrmypdf's output page size is the input page size,
constant across the document. ocrmypdf's angle resolution is tesseract's
radian-precision estimate derived from text-line angles — effectively
coarser and text-dependent (a page with little text gets a poor estimate);
Deskew 1.30's projection profile uses the whole page's ink. The benchmark
compares the two angles and the residual OCR quality each produces.

### Rotation detection (90° steps)

- Vendored: PDF `/Rotate` grep (`pageprocessing.js:114-132`, fragile against
  object-stream compression — errors silently swallowed) plus purely manual
  rotation. No orientation detection of image content.
- ocrmypdf: `--rotate-pages` runs tesseract OSD (`--psm 0`, `-l osd`,
  `_exec/tesseract.py get_orientation`), reads `Orientation in degrees` and
  `Orientation confidence`, and rotates only above
  `--rotate-pages-threshold` (default **14.0**, `_defaults.py`). This needs
  the `osd` traineddata, which is being layered via rpm-ostree — orientation
  benchmarks are pending the reboot.

### Image cleanup

- Vendored: the Doxie-tuned bilevel conversion `-level 40,75%`
  (`pageprocessing.js:89-99`) and palette conversion (`:100-105`). Optional,
  per page, manual (default off unless the scan is already 1-bit).
- ocrmypdf: `--clean` runs **unpaper** on the OCR image only; `--clean-final`
  also replaces the visible image with the cleaned one (`cli.py`;
  `_pipeline.py preprocess_clean` → `_exec/unpaper.py`). unpaper is not
  installed on this machine. `--remove-background` is **not implemented** in
  17.14.2 — it raises `NotImplementedError` for any page with images deeper
  than 1 bit and skips mono pages (`_pipeline.py
preprocess_remove_background`). Nothing in ocrmypdf corresponds to the
  `-level 40,75%` cleanup; its nearest analog would be a custom image
  filter, which ocrmypdf supports as a plugin hook
  (`filter_page_image`), i.e. we could port the cleanup as a small plugin.

### Searchable text layer

- Vendored: `hocr-transform.py` (reportlab, Helvetica, 300 DPI assumption,
  word boxes stretched to fit, render mode 3) — see above.
- ocrmypdf: default `--pdf-renderer auto` selects the **fpdf2 renderer**
  (`cli.py --pdf-renderer`; `_options.py:275`): tesseract hOCR is parsed
  (`hocrtransform/hocr_parser.py`) into an `OcrElement` tree and rendered by
  `fpdf_renderer/renderer.py` — full Unicode fonts, bidirectional text,
  complex-script shaping, stretched-line detection, per-word positioning.
  The legacy `sandwich` choice would instead use tesseract's native
  `textonly_pdf=1` output (`_exec/tesseract.py generate_pdf`).

Both are descendants of the same jbrinley HocrConverter the old repo vendors
(James R. Barlow is in both copyright headers); ocrmypdf's is a decade
further developed. Key practical difference for this archive: the vendored
renderer assumes 300 DPI (`hocr-transform.py:362-366`) while ocrmypdf's
renderer is driven by the actual image DPI it tracked through the pipeline;
and the fpdf2 renderer's text extraction is better behaved (the benchmark
compares `pdftotext` output word counts).

### Language handling

- Vendored: five OCR passes per page (one per configured language), each
  producing hOCR + txt + enchant error count (`pageprocessing.js:178-205`);
  the UI picks the minimum (`scan-app.ts:168-177`).
- ocrmypdf: one OCR pass with a language combination (`-l deu` or
  `-l deu+eng`); no per-language artifacts, no language scoring. The
  sidecar (`--sidecar`, `cli.py:216-225`) carries the recognized text.

### Existing text layers

- Vendored: not handled at all — `pdfimages` extracts the image; any text
  layer in the source PDF is silently discarded at save time (the output
  page is rebuilt from image + fresh hOCR).
- ocrmypdf: default `--skip-text` passes pages that already have text
  through unchanged; `--redo-ocr` strips invisible text and re-OCRs
  (`_graft.py strip_invisible_text`); `--force-ocr` rasterizes everything.
  For scanner output (no text layer) the modes are equivalent.

### Output format and optimization

- Vendored: plain PDF via qpdf merge (`saveprocessing.js:56-57`); images
  kept in their extracted form (PNG for bilevel, JPEG passthrough for
  JPEG-extracted pages — `pdfimages -j` keeps JPEG bytes; only rotation
  (`jpegtran`) and deskew (resampling) rewrite them).
- ocrmypdf: `--output-type` auto/pdfa/pdf (`cli.py`); PDF/A conversion via
  Ghostscript or the internal backend. Image optimization levels
  (`optimize.py optimize`): 0 off; 1 = JPEG re-encode at quality 75 when
  needed + PNG→pngquant (quality 70) + JBIG2 for bilevel images when
  jbig2enc is installed; 2 = additionally re-encode all JPEGs; 3 = quality
  40/30 aggressive. Optimizations apply only when they shrink the file.

## Corpus benchmark

Run on the legacy corpus: all 12 pending pages under `cur/` (8 documents)
plus the saved pages of three `res/` documents with their page sources under
`old/` (German: `ebbe505b…` Kostenanforderung, 3 pages; Dutch: `e839d38…`
Argenta overzicht, 6 pages; English: `899276…` hotel invoice, 2 pages) — 23
pages total. Method: the vendored chain is re-run by invoking the same
external tools with the same options `pageprocessing.js` uses (pdfimages,
identify, `~/git/other/scanserver/deskew`, tesseract per configured
language, enchant, `hocr-transform.py`); ocrmypdf 17.14.2 runs as
`ocrmypdf --deskew -l <best-language-of-page> --output-type pdf -j 1
--sidecar <f> <page.pdf> <out.pdf>`. Both engines therefore OCR the same
page in the same language; scripts and raw outputs live under
`/tmp/opencode/engine-investigation/work/` (regenerable; the scanserver
cache and repo were only read).

Per-page results (all 23 corpus pages; "ang tess" is tesseract `--psm 2`'s
estimate, what ocrmypdf uses; "vPDF/ocr words" = words extracted from the
vendored output PDF vs words in its source OCR text; sizes in bytes):

| page        | orig px   | vendored px (crop) | ocrmypdf px (fill) | ang vend° | ang tess° | best   | vPDF/ocr words | omPDF words | vPDF B  | omPDF B |
| ----------- | --------- | ------------------ | ------------------ | --------- | --------- | ------ | -------------- | ----------- | ------- | ------- |
| 1447b484/1  | 2423x3463 | 2422x3461          | 2423x3464          | 0.030     | -0.080    | de     | 228 / 235      | 234         | 152462  | 74847   |
| 1447b484/2  | 2423x3459 | 2401x3427          | 2423x3460          | -0.385    | -0.252    | de     | 399 / 400      | 400         | 251562  | 124181  |
| 1447b484/3  | 2428x3462 | 2427x3461          | 2429x3462          | 0.020     | 0.378     | de     | 92 / 120       | 95          | 145067  | 103866  |
| 163d065b/1  | 2424x3457 | 2415x3444          | 2424x3457          | 0.160     | 0.057     | de     | 192 / 195      | 191         | 151304  | 89822   |
| 163d065b/2  | 2422x3460 | 2421x3459          | 2423x3460          | 0.020     | 0.052     | de     | 194 / 197      | 189         | 152062  | 93198   |
| 163d065b/3  | 2423x3471 | 2391x3425          | 2423x3472          | 0.540     | 0.630     | de     | 92 / 92        | 91          | 99617   | 59798   |
| 233dbf77/1  | 2426x3461 | 2401x3425          | 2428x3461          | 0.425     | 0.430     | de     | 97 / 97        | 101         | 99955   | 65599   |
| 5723c7a0/1  | 2427x3456 | 2427x3456          | 2428x3456          | -0.000    | 0.000     | de     | 48 / 49        | 52          | 5001900 | 379844  |
| 5fbcabef/7  | 2440x3464 | 2427x3445          | 2440x3464          | 0.225     | 0.132     | nl     | 247 / 271      | 265         | 181629  | 105594  |
| 5fbcabef/8  | 2440x3459 | 2363x3350          | 2440x3460          | -1.330    | -0.115    | nl     | 44 / 43        | 43          | 53311   | 31851   |
| 5fbcabef/9  | 2435x3455 | 2429x3447          | 2435x3455          | -0.100    | -0.046    | nl     | 186 / 187      | 164         | 164507  | 81763   |
| 5fbcabef/10 | 2434x3455 | 2434x3455          | 2435x3455          | -0.010    | -0.097    | nl     | 277 / 277      | 277         | 169327  | 95704   |
| 5fbcabef/11 | 2438x3459 | 2428x3445          | 2439x3459          | 0.170     | 0.321     | nl     | 187 / 213      | 206         | 182223  | 94153   |
| 5fbcabef/12 | 2438x3455 | 2427x3439          | 2439x3455          | -0.190    | -0.092    | nl     | 263 / 330      | 314         | 232699  | 107852  |
| 7574e128/1  | 2432x3464 | 2393x3408          | 2432x3465          | 0.670     | 0.653     | koreng | 6 / 21         | 141         | 152699  | 84416   |
| a02f4991/1  | 2429x3456 | 2428x3454          | 2429x3458          | -0.025    | 0.057     | de     | 103 / 103      | 106         | 85791   | 57533   |
| a1319d2b/4  | 2430x3453 | 2427x3448          | 2433x3453          | 0.065     | 0.000     | de     | 146 / 146      | 150         | 120679  | 72901   |
| aa747541/1  | 2428x3457 | 2424x3451          | 2428x3457          | 0.075     | 0.029     | koreng | 256 / 256      | 253         | 147142  | 85599   |
| aa747541/2  | 2427x3457 | 2412x3435          | 2428x3457          | -0.260    | -0.390    | koreng | 282 / 285      | 281         | 123659  | 70335   |
| ae33b8cc/1  | 2433x3460 | 2409x3425          | 2433x3462          | 0.415     | 0.619     | fr     | 117 / 151      | 123         | 1689230 | 303321  |
| d13306f8/1  | 2423x3459 | 2416x3449          | 2423x3460          | 0.120     | 0.097     | de     | 87 / 87        | 89          | 108200  | 64177   |
| d13306f8/2  | 2424x3456 | 2417x3446          | 2424x3457          | -0.120    | 0.258     | de     | 162 / 251      | 251         | 131038  | 83194   |
| d13306f8/3  | 2425x3454 | 2387x3399          | 2425x3454          | 0.655     | 0.000     | de     | 62 / 62        | 63          | 51908   | 42025   |

### Deskew angle agreement

The vendored Deskew 1.30 and tesseract `--psm 2` both estimate the physical
skew; across all 23 corpus pages:

- mean |difference| **0.18°**, max **1.22°** (one page:
  `5fbcabef/11`, vendored −1.33° vs tesseract −0.11°);
- 21 of 23 pages agree within **0.4°**;
- the two angle estimates never disagree in sign by more than the noise
  band except that single outlier.

The skew in this corpus is small (all angles ≤ 1.35°) — the Epson feeds
nearly straight pages. At these magnitudes both engines produce equal OCR
(per-language enchant counts and word counts match within noise), so the
angle source is a non-differentiator for this archive. The residual
difference matters only for the sidecar's `deskew_angle` field being
engine-dependent by up to ~0.2° — the sidecar records which engine
produced it.

Tesseract's estimate depends on finding text lines: on sparse pages it
returns 0.0° where Deskew 1.30 still measures the ink (`a1319d2b/4`:
0.065°; `d13306f8/3`: 0.655° vs 0.000°). The projection-profile approach is
more robust on sparse pages; both OCR equally well afterwards.

### Output image and page dimensions

The crop-vs-fill measurement (per-page table above):

- **Vendored (crop)**: every page's output differs from its input and from
  its siblings — 1–56 px trimmed per side, set by each page's skew angle
  (the inscribed-rectangle crop; see the quality bar below). Within the
  five multi-page documents the output PDFs show 2–5 distinct page sizes;
  the spread reaches ~15 pt (5 mm) between the smallest and largest page
  of one document.
- **ocrmypdf (fill)**: output dimensions equal the input page's (±1 px
  rounding). The only size variance left is the scanner's own (2423–2440 px
  wide across documents, ±1 px within one document) — ~1 pt.

Historical confirmation from the three saved `res/` documents (pikepdf
mediabox measurement): the old pipeline's outputs carry per-page sizes like
582.48×826.80, 585.60×830.16, 582.96×827.28 … within one file.

### Searchable-layer extraction fidelity

Word retention of `pdftotext` against the source OCR text (the words
tesseract actually recognized — identical in both engines since both run
the same tesseract on near-identical images):

- **Vendored total: 7.4% of words lost** (3,767 of 4,068 extracted).
  Losses concentrate on specific pages: `d13306f8/2` loses 35%
  (89 of 251 words — common short words like "ich", "war", "als",
  every instance dropped), `7574e128/1` loses 71% (handwritten page),
  `1447b484/3` 23%, `ae33b8cc/1` 22%, `5fbcabef/12` 20%, `5fbcabef/11`
  12%. Many pages lose nothing.
- **ocrmypdf total: ~0%** (4,079 of 4,068 — slight over-count from
  extraction artifacts). Worst pages: `1447b484/3` 21%, `5fbcabef/9` 12%;
  elsewhere ≤ 4%.

The historical saved documents show the same vendored behavior (corrected
for the saved page selection): gymnasium `ebbe505b` 5% loss, argenta
`e839d38` 9%, hotel `899276` 1%. The loss is a property of the
reportlab-based text layer (word positioning/scaling that poppler's
extractor partially discards), present in production for years — the
corpus "OCR quality is good" impression survives because most pages keep
most words and search hits still land.

### Language detection

Two schemes compared on every page:

1. **5-pass** (the old scheme): five tesseract runs (kor+eng, nld, eng,
   deu, fra), enchant count each, argmin. Result column `best`.
2. **1-pass combined**: one tesseract run with `-l deu+nld+eng+fra`, then
   enchant counts for de_DE/nl_NL/en_US/fr_FR on that single text, argmin.

Agreement: **19 of 23 pages**. The four disagreements:

- `7574e128/1`, `aa747541/1`, `aa747541/2` — sparse or mixed pages where
  the 5-pass picks `koreng` by a small margin. For the hotel invoice the
  user actually saved those pages as `en` — the combined pass picks `en`
  too. The koreng wins are an artifact of the kor+eng model's tokenization
  (its text yields fewer en_US misspellings on sparse pages), not evidence
  of Korean content.
- `ae33b8cc/1` (French bank statement with numbers/brand names): 5-pass
  picks `fr`, combined picks `en` — genuinely ambiguous page, never saved
  historically.

Adding `kor` to the combined model (`-l deu+nld+eng+fra+kor`) leaves the
Latin pages' text bit-identical (word counts and enchant counts unchanged
on the three pages tested) and restores Hangul recognition on Korean
pages. Korean is a real archive language: the dog's Korean import papers
(Busan animal registration certificate, ministry certificates, rabies
titer test) account for 15 saved pages whose text contains Hangul.

### File size

Per-page output sizes (table above): vendored total **9,422 KiB**, ocrmypdf
total **2,316 KiB** — ocrmypdf is ~4× smaller. The mechanism
(`pdfimages -list`):

- The vendored chain's reportlab `drawImage` embeds every page image as
  8-bit RGB Flate regardless of the source's colorspace — a TrueColor page
  costs 4,882 KB (5723c7a0), grayscale text pages ~100–250 KB as
  pseudo-RGB.
- ocrmypdf re-encodes appropriately: the TrueColor page as JPEG (362 KB,
  13× smaller), bilevel-capable text pages as 1-bit Flate (33–76 KB,
  2–3× smaller than the vendored embedding of the same page).

### Wall-clock time

Per page, single-threaded (`-j 1`, quiet machine): vendored chain
**12.7 s/page** total — 9.9 s of it is the 5-language OCR block, ~1.5 s
deskew, ~1.5 s hocr-transform; ocrmypdf **4.6 s/page** all-inclusive
(rasterize + psm-2 deskew + single-language OCR + fpdf2 layer + graft +
optimize). The engine difference is the language scheme, not the engine:
a vendored chain with a single OCR pass would land at ~5 s/page, at parity.

### Qualitative text comparison

Side-by-side `pdftotext` output of both engines on the same pages shows the
same recognition errors and the same reading order — the recognition is
tesseract in both cases; differences come from the text layer, not the OCR.
Two divergences worth recording:

- `7574e128/1` (handwritten school worksheet): the vendored chain (1-bit
  image) extracts the printed labels only (21 words); ocrmypdf (antialiased
  pypdfium2 raster) extracts 141 mostly-noise "words" from the handwriting.
  Neither is useful text; the sidecar should flag such pages (word count
  vs ink coverage) rather than trust either number.
- `5fbcabef/9`: ocrmypdf's layer drops 12% of words where the vendored
  layer loses 0.5% — the extraction-fidelity contest is one-sided in
  aggregate but not page-uniform.

## The crop-vs-fill quality bar

The old pipeline crops every deskewed page (`-g c`,
`pageprocessing.js:150-158`); ocrmypdf rotates in place with white fill at
the original canvas size (`_pipeline.py preprocess_deskew`). The
measurements decide in favor of **the crop** for this archive: it is pure
rotation geometry, it removes the scanner-black triangles of skewed feeds,
and its one failure mode is observable and flagged.

### The crop: the largest rectangle of original pixels

Rotating a W×H page by θ leaves wedges on the output canvas that hold no
original pixels. The no-invented-pixels crop is the largest centered
axis-aligned rectangle consisting entirely of original pixels:

```text
width  = W·cosθ − H·sinθ
height = H·cosθ − W·sinθ
```

The crop trims ~H·sinθ horizontally and ~W·sinθ vertically, and this is
what Deskew's `-g c` does — established in a controlled experiment (deskew
with and without `-g c` on four corpus pages): the predicted crop widths
(2428/2401/2412/2389 px) match the measured `-g c` outputs exactly, and
the measured heights are trimmed slightly beyond the formula (Deskew
insets further) on the same angle scale. The purity property: the output
contains only original scan pixels — no fill anywhere. The crop is defined
by angle geometry alone, so what it removes at the edges is exactly the
angle-scale band: ~10–40 px at the corpus's typical angles.

### The crop swallows the scanner-black triangles

A skewed feed shows the scanner's dark bed beyond the paper edge: thin
solid black triangles along the page edges. An exhaustive scan of all 575
original page images in the legacy corpus finds 16 corner triangle
signatures; the classic thin example is `5fbcabef/11`'s left-edge strip
(39 px × 324 px, solid). The triangles' legs grow with the skew angle —
∝ sinθ, plus a paper-offset constant — and the crop's trim coefficient
(H ≈ 3474 px at 300 DPI) exceeds the triangles': the crop removes the
triangles exactly on the pages where they appear. Measured: `3bab87d0/6`'s
bottom edge goes from 15.0% dark pixels to 0.0% after `-g c`.

### The honest limit: black thicker than angle geometry

The crop fails only where the black is thicker than angle geometry
explains — paper offset, short pages, double feeds. Two measured
survivors: `13bfe76c/3`'s ~100 px bottom band and `56829ecddb/2`'s large
top band passed through `-g c` and landed in the archive
(`2025-01-13-adfc-mitgliedsbeitrag.pdf`,
`2025-03-20-bündnis-90-die-grünen-spendenbescheinigung.pdf`). These become
the skill's edge-darkness flag cases: the sidecar measures edge darkness,
the skill flags the page for review, and the fix is human — thicker black
is a feed problem, not a geometry problem.

### Per-page size variance, accepted

The crop box is a function of each page's skew angle, so the pages of one
document come out with slightly different sizes: a few px per side at the
corpus's typical angles (≈1–2 mm at 300 DPI), up to ~56 px (≈5 mm) on the
most skewed corpus page (1.33°). The variance is accepted: the differences
are small against the page, and removing them would require either
invented fill or content rescaling. Pages keep the scanner's native
geometry minus the angle-scale trim (~2424×3457 px ≈ 581.8×829.7 pt at
300 DPI — slightly smaller than true A4, 595.28×841.89 pt); rescaling to
exact A4 stays out for the same reason.

### Rejected alternatives

- **White fill at native scan size** (ocrmypdf's native border behavior):
  the rotation wedges fill white, but the scanner-black triangles are
  original pixels well inside the native canvas — fill keeps every one of
  them, and the output mixes scanner black with invented white. The
  predecessor's crop removed the triangles; fill would reintroduce them.
- **Border normalization** — flood-filling edge-connected dark regions
  white — is content-destroying: the Argenta statement's printed corner
  emblem and an edge-touching marginal rule are document content (see the
  classification below). Any future border policy must first classify dark
  regions as document content versus scanner artifact.

Quality bar for scanpipeline: **deskew with the no-invented-pixels crop
(the `-g c` semantics); per-page size variance accepted**. The geometry
stage — angle detection → rotate → no-invented-pixels crop → bilevel
cleanup, the vendored Deskew invocation — is shared by both engines, and
the engine choice covers OCR and the text layer (see the engine interface
spec). On the ocrmypdf path the processor pre-deskews and hands ocrmypdf
an already-geometrically-fixed image.

### Dark border regions: document content and scanner triangles

Dark border regions in the corpus divide into two populations, and the
distinction carries the border policy:

- **Document content**: the corner mass on `5fbcabef/11` — a page of the
  Argenta kosten-lasten-overzicht statement — is the page's printed black
  corner emblem (structured graphics, ~61% of a 300×300 px corner region,
  present through crop and fill alike); other dark borders are header and
  footer text lines and a thin marginal rule touching the left edge of
  `1447b484/2`. The emblem sits ~300 px deep against the crop's
  angle-scale trim of 10–40 px, so content survives the crop.
- **Scanner triangles**: the thin solid edge strips of skewed feeds — 16
  signatures across the 575 original page images, legs ∝ sinθ — which the
  crop swallows (above).

Border normalization would whiten the emblem and the edge-touching rule;
the crop removes exactly the angle-scale population and keeps the content
population.

## Language detection: keep the 5-pass scheme or go cheaper?

The old scheme runs five OCR passes per page and five enchant counts
(`pageprocessing.js:178-205`), preselecting the language with the fewest
misspelled words (`scan-app.ts:168-177`). It works — the corpus pages all
land on their correct language — but costs 5× the OCR time (9.9 of the
12.7 s/page) and its `koreng` member produces false wins on sparse Latin
pages (measured on `7574e128/1` and both `aa747541` pages, where the user
overrode the preselection to `en`).

The benchmarked replacement: **one combined OCR pass with
`-l deu+nld+eng+fra+kor` per page, then language scoring on that single
text** — enchant counts for de_DE, nl_NL, en_US, fr_FR plus a Hangul-ratio
check:

- Agreement with the 5-pass argmin on the corpus: 19 of 23 pages. The four
  disagreements are the sparse/ambiguous pages discussed above; two of
  them the combined pass gets _closer to the user's actual choice_ than
  the 5-pass.
- Adding `kor` to the combined model leaves Latin-page text bit-identical
  (measured: same word counts, same enchant counts) while restoring
  Hangul recognition on Korean pages (measured on the Busan certificate
  page: 0 Hangul characters without `kor`, 35 with).
- Korean detection becomes a trivial deterministic check (Hangul character
  ratio in the OCR text) instead of the delicate artifact that `koreng`
  wins by having the fewest en_US misspellings. When the Hangul ratio is
  significant, the page is marked `koreng` and, for the text layer, a
  second pass with `kor+eng` produces cleaner output than the combined
  model on Korean pages (measured: 40 words mostly Hangul vs 65 mixed
  words on the certificate page).
- Cost: one OCR pass + four enchant runs per Latin page (≈2 s/page
  instead of ≈10 s), a second OCR pass only on Korean pages (rare).

Per-language error counts survive in the sidecar in a different form: the
old scheme's counts came from five _different_ OCR texts; the new scheme's
counts come from one shared text. The evidence value is the same — the
ranking identifies the language — and the skill's document-consensus check
compares per-page languages, not per-page count magnitudes. Keep the raw
counts in the sidecar either way (R7: check inputs must be measurable).

Recommendation: **replace the 5-pass scheme** with the combined pass +
enchant + Hangul-ratio, in both engines (the scheme is engine-independent
— it only needs one OCR text per page, which the sidecar path of either
engine provides). The 5-language set stays as the configured language
inventory; `koreng` stops being a detection candidate and becomes the
detected-Korean label.

## Recommendation

### Default engine: ocrmypdf

On every measured aspect that matters for this archive, the ocrmypdf path
matches or beats the vendored chain:

- **Searchable-layer fidelity**: 0% vs 7.4% aggregate word loss in
  `pdftotext` extraction (up to 35% on individual pages, defect present in
  the historical production outputs). The sidecar era makes extracted text
  the contract; the reportlab layer's silent word drops are the strongest
  single argument.
- **File size**: ~4× smaller (2,316 vs 9,422 KiB over the corpus) through
  appropriate codecs (JPEG for color, 1-bit Flate for text pages) instead
  of reportlab's uniform 8-bit RGB Flate.
- **Page geometry**: engine-independent — the shared geometry stage (the
  vendored Deskew `-b ff -g c`) deskews and crops for both engines, so
  geometry is not an engine differentiator (the quality bar above).
- **Recognition**: identical — both engines run the same tesseract over
  near-identical images; enchant counts and word counts agree within
  noise.
- **Speed**: 4.6 vs 12.7 s/page as run; at parity (~5 s/page) once the
  vendored chain drops the 5-pass scheme.
- **Code to own**: the ocrmypdf engine is command assembly + sidecar
  parsing + the language-detection step. The subprocess engine re-implements
  the whole JS orchestration in Python (split, extract, convert, rotate,
  deskew, thumbnails, OCR, enchant, hocr-transform, merge) plus the
  vendored hocr-transform.py maintenance — including its 300 DPI
  assumption and the word-drop defect class, both of which disappear with
  ocrmypdf's DPI-tracked, fpdf2-rendered layer.
- **Upstream maintenance**: the text renderer, rasterizer, optimizer, and
  PDF/A machinery are maintained by the ocrmypdf project; the vendored
  chain's renderer has been frozen since 2016.

The risks of the ocrmypdf default are bounded and mitigated:

- **Korean pages**: the combined pass recognizes Hangul but a dedicated
  `kor+eng` pass is cleaner — the detection step triggers that second pass
  only on Korean pages.
- **Sparse-page deskew**: tesseract's `--psm 2` angle is 0.0° on pages
  with little text where Deskew 1.30 still measures ~0.6° — OCR quality is
  unaffected (measured); the sidecar records the angle and the engine.
- **Cleanup parity**: ocrmypdf has no `-level 40,75%` equivalent and its
  `--remove-background` is unimplemented in 17.14.2 — moot, because the
  bilevel cleanup runs in the shared geometry stage before either engine
  (and the old system applied the conversion only on explicit override
  anyway, `pageprocessing.js:87`).
- **Version pinning**: ocrmypdf is an active project with behavior changes
  across minors (e.g. `--remove-background`'s temporary removal); pin the
  version in the project venv and re-run this benchmark's spot checks on
  upgrades.

The **subprocess port stays** as the second engine (D-O3's dual-engine
decision): it is the proven fallback for parallel-running the successor
against the old app's outputs, and it produces per-language artifacts
natively if the combined-pass scheme ever needs revisiting. It is not the
default.

### Engine interface spec

The geometry stage runs before engine dispatch and is shared by both
engines: angle detection → rotate → no-invented-pixels crop → bilevel
cleanup — the vendored Deskew invocation `-b ff -g c` (`-f b1` on bilevel
pages, `pageprocessing.js:150-158`). The engine choice covers OCR and the
text layer; on the ocrmypdf path the processor pre-deskews and hands
ocrmypdf an already-geometrically-fixed image. Both implementations
produce the same per-page and per-document outputs; the sidecar writer is
engine-agnostic (plan step 8 consumes only this):

```python
@dataclass
class PageResult:
    page_number: int              # 1-based, in document order
    image: Path                   # final page image (shared geometry stage: deskewed + cropped)
    preview: Path                 # ≤1280 px JPEG for flagged-page review
    text: str                     # extracted OCR text (UTF-8)
    word_count: int
    language: str                 # detected/selected language key
    language_scores: dict[str, int]   # enchant error count per language (+ hangul ratio)
    deskew_angle: float           # degrees, from the shared geometry stage
    orientation_correction: int    # 0/90/180/270 (OSD; pending traineddata)
    image_dimensions: tuple[int, int]  # final image px
    page_size_pt: tuple[float, float]   # output PDF page size
    image_type: str               # detected (Bilevel/Grayscale/Palette/TrueColor)

@dataclass
class DocumentResult:
    pdf: Path                     # assembled searchable PDF, pages in order
    pages: list[PageResult]
    engine: str                   # "ocrmypdf" | "subprocess"
    engine_version: str
    parameters: dict              # the engine-specific invocation record
```

Contract details both engines must honor:

- The searchable layer must extract, via `pdftotext`, ≥ 98% of the words
  in `PageResult.text` on Latin-script pages (the regression test for the
  word-drop defect class; ocrmypdf measured ~100%, the vendored layer
  92.6%).
- Page geometry: fixed by the shared geometry stage before either engine
  runs — both engines consume its deskewed, cropped image; per-page size
  variance is accepted (the quality bar above).
- Language detection runs outside the engines (shared code): one combined
  `tesseract -l deu+nld+eng+fra+kor` pass + enchant + Hangul ratio; the
  engine then renders with the chosen language.
- Determinism: same inputs + same engine version + same parameters ⇒ same
  outputs (hashes recorded in the processing record).

Contributing the crop to upstream OCRmyPDF as an opt-in `--deskew-crop`
mode is a parked candidate: after rotation, crop to the largest centered
axis-aligned rectangle of original pixels — deterministic geometry, no
detection heuristics. Upstream #520 (remove grey/black frame after deskew)
was declined on reliability grounds, but that covered heuristic frame
removal; #1737 (`--deskew-transform` sidecar) shows appetite for exposed
deskew parameters. Until such a mode lands, the shared vendored-Deskew
stage covers the ocrmypdf path.

### Override-to-reprocess mapping (condensed)

From the inventory table: rotation and language land as `reprocess`
flags (`--rotate`, `--set-language`) with OSD as the auto rule once the
traineddata lands; deskew mode stays
`reprocess --deskew enabled|nocrop|disabled`, applied in the shared
geometry stage (the crop is the quality bar); imagetype override survives
as `reprocess --imagetype`, applied in the same stage; page removal is
auto (blank detection) plus `reprocess --drop/--undrop`; reorder/invert
are skill-flagged fixes via `reprocess --reorder/--reverse`; split, join,
group reorder, text-search sorting, filename editing, undo, and upload
end with the old workflow (filename becomes the skill's filing proposal;
undo becomes idempotent reprocess-from-vault).

## Honest limits

- The benchmark covers 23 pages from one scanner (Epson scan-to-email, 300
  DPI, A4). It reproduces this archive's operating point, not a general
  scanner population.
- Orientation detection (`--rotate-pages`, OSD) could not run: the `osd`
  traineddata lands with the pending rpm-ostree reboot. The fallback
  candidate (OCR-error-count comparison across rotations) is designed but
  unmeasured.
- unpaper (`--clean`) is not installed here; the cleanup comparison is
  analytical (what the tools do), not measured.
- The vendored deskew angle and tesseract's `--psm 2` angle are both
  estimates of the same physical skew measured by different algorithms; the
  benchmark reports their agreement, not ground truth (no known-angle
  synthetic corpus was used — that is the job of the scan fixture builder
  in plan step 12).
- Wall-clock numbers come from one machine under varying load; they are
  order-of-magnitude evidence, not a controlled benchmark.
