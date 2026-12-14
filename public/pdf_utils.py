from io import BytesIO
from PIL import Image, ImageOps
from pypdf import PdfReader, PdfWriter
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


def generate_supplier_pdf(ref_id, data, authority, location_detail, peppol_display):
    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=15 * mm,
        rightMargin=15 * mm,
        topMargin=12 * mm,
        bottomMargin=12 * mm,
    )

    styles = getSampleStyleSheet()
    header_bg = colors.HexColor("#eff6ff")
    header_border = colors.HexColor("#bfdbfe")
    blue = colors.HexColor("#2563eb")
    light_bg = colors.HexColor("#f8fafc")
    border_col = colors.HexColor("#cbd5e1")
    text_dark = colors.HexColor("#0f172a")
    text_muted = colors.HexColor("#475569")

    title_style = ParagraphStyle(
        "DocTitle",
        parent=styles["Heading1"],
        fontName="Helvetica-Bold",
        fontSize=15,
        textColor=text_dark,
        spaceAfter=2,
    )
    company_style = ParagraphStyle(
        "CompanySub",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=9,
        textColor=blue,
    )
    addr_style = ParagraphStyle(
        "AddrSub",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=9,
        textColor=text_muted,
    )
    section_hdr_style = ParagraphStyle(
        "SecHdr",
        parent=styles["Heading2"],
        fontName="Helvetica-Bold",
        fontSize=10,
        textColor=colors.white,
    )
    label_style = ParagraphStyle(
        "FieldLabel",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=8.8,
        textColor=text_muted,
    )
    val_style = ParagraphStyle(
        "FieldVal",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=9.2,
        textColor=text_dark,
    )

    story = []

    # Clean Light-Blue Top Header Banner
    header_table = Table(
        [
            [
                Paragraph("AL BARAQ ELECT. WARE TR.", company_style),
                Paragraph(
                    f"<b>REF: {ref_id}</b>",
                    ParagraphStyle("Ref", parent=company_style, alignment=2, textColor=blue),
                ),
            ],
            [
                Paragraph("Supplier E-Invoicing Registration (Form SUP-01)", title_style),
                "",
            ],
            [
                Paragraph("Shop No. 14 &amp; 15, Hafida Ibrahim St., Al Ghuwair, Sharjah, UAE", addr_style),
                "",
            ],
        ],
        colWidths=[126 * mm, 54 * mm],
    )
    header_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), header_bg),
                ("BOX", (0, 0), (-1, -1), 1, header_border),
                ("LINEBELOW", (0, 2), (1, 2), 2, blue),
                ("SPAN", (0, 1), (1, 1)),
                ("SPAN", (0, 2), (1, 2)),
                ("LEFTPADDING", (0, 0), (-1, -1), 11),
                ("RIGHTPADDING", (0, 0), (-1, -1), 11),
                ("TOPPADDING", (0, 0), (-1, 0), 8),
                ("BOTTOMPADDING", (0, 2), (-1, 2), 8),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ]
        )
    )
    story.append(header_table)
    story.append(Spacer(1, 4.5 * mm))

    def build_section(title, rows):
        table_data = [[Paragraph(title, section_hdr_style), ""]]
        for label, value in rows:
            table_data.append(
                [
                    Paragraph(label, label_style),
                    Paragraph(str(value or "—"), val_style),
                ]
            )

        tbl = Table(table_data, colWidths=[62 * mm, 118 * mm])
        tbl.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), blue),
                    ("SPAN", (0, 0), (1, 0)),
                    ("LEFTPADDING", (0, 0), (-1, -1), 8),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                    ("TOPPADDING", (0, 0), (-1, -1), 4.2),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 4.2),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, light_bg]),
                    ("GRID", (0, 0), (-1, -1), 0.5, border_col),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ]
            )
        )
        story.append(tbl)
        story.append(Spacer(1, 3.5 * mm))

    # Section A
    build_section(
        "SECTION A — YOUR BUSINESS",
        [
            ("Legal Name", data["legal_name"]),
            ("Registration Document", data["registration_doc"]),
            ("Document Number", data["document_number"]),
            ("Issuing Authority", authority),
        ],
    )

    # Section B
    build_section(
        "SECTION B — TAX REGISTRATION",
        [
            ("VAT Status", data["vat_status"]),
            ("VAT TRN", data.get("vat_trn") or "N/A"),
            ("TIN", data.get("tin") or "N/A"),
        ],
    )

    # Section C
    build_section(
        "SECTION C — REGISTERED ADDRESS",
        [
            ("Building / Shop & Street", data["street_address"]),
            ("Area & City", data["area_city"]),
            ("Country / Emirate", location_detail),
        ],
    )

    # Section D
    peppol_full = (
        "Not received yet"
        if data.get("peppol_not_received")
        else (f"0235:{data['peppol_id']}" if data.get("peppol_id") else "N/A (Overseas)")
    )
    attached_docs = [
        label
        for key, label in [
            ("trn_certificate", "TRN Certificate"),
            ("trade_licence", "Trade Licence"),
            ("bank_letter", "Bank Letter / Cancelled Cheque"),
            ("signed_confirmation", "Signed & Stamped Confirmation"),
        ]
        if data.get(key)
    ]

    build_section(
        "SECTION D — E-INVOICING, PAYMENT & CONTACT",
        [
            ("Peppol ID", peppol_full),
            ("Accounts Email", data["invoice_email"]),
            ("Contact Name", data["contact_name"]),
            ("Contact Mobile", data["contact_mobile"]),
            ("Bank Name", data["bank_name"]),
            ("Account Name", data["account_name"]),
            ("IBAN", data["iban"]),
            ("Included in Documents PDF", ", ".join(attached_docs) if attached_docs else "None"),
        ],
    )

    # Section E
    build_section(
        "SECTION E — CONFIRMATION & DECLARATION",
        [
            (
                "Declaration",
                "Confirmed: Details above are accurate, the bank account belongs to the named company, "
                "and Al Baraq Elect. Ware Tr. will be notified in writing prior to any changes.",
            ),
            ("Authorized Signatory", data["signatory_name"]),
            ("Position", data["signatory_position"]),
            ("Date", str(data["signatory_date"])),
        ],
    )

    doc.build(story)
    pdf_bytes = buffer.getvalue()
    buffer.close()
    return pdf_bytes


def _image_to_labeled_pdf_reader(uploaded_file, doc_label, ref_id, legal_name):
    """Converts an uploaded JPG/PNG into a single A4 PDF page with a clean header."""
    uploaded_file.seek(0)
    pil_img = Image.open(uploaded_file)
    pil_img = ImageOps.exif_transpose(pil_img)
    if pil_img.mode in ("RGBA", "P"):
        pil_img = pil_img.convert("RGB")

    img_w, img_h = pil_img.size
    clean_img_buf = BytesIO()
    pil_img.save(clean_img_buf, format="JPEG", quality=92)
    clean_img_buf.seek(0)

    page_buf = BytesIO()
    from reportlab.pdfgen import canvas

    c = canvas.Canvas(page_buf, pagesize=A4)
    page_w, page_h = A4
    margin = 14 * mm

    # Light-blue banner header at top of page
    banner_h = 18 * mm
    banner_y = page_h - margin - banner_h
    c.setFillColor(colors.HexColor("#eff6ff"))
    c.setStrokeColor(colors.HexColor("#bfdbfe"))
    c.rect(margin, banner_y, page_w - 2 * margin, banner_h, fill=1, stroke=1)

    c.setFillColor(colors.HexColor("#2563eb"))
    c.setFont("Helvetica-Bold", 8.5)
    c.drawString(margin + 8, banner_y + banner_h - 13, f"AL BARAQ ELECT. WARE TR.  |  REF: {ref_id}  |  {legal_name}")

    c.setFillColor(colors.HexColor("#0f172a"))
    c.setFont("Helvetica-Bold", 12)
    c.drawString(margin + 8, banner_y + 7, f"Attachment: {doc_label} ({uploaded_file.name})")

    # Fit image proportionally inside remaining page area
    avail_w = page_w - 2 * margin
    avail_h = banner_y - margin - 6 * mm
    scale = min(avail_w / img_w, avail_h / img_h)
    draw_w = img_w * scale
    draw_h = img_h * scale

    draw_x = margin + (avail_w - draw_w) / 2
    draw_y = margin + (avail_h - draw_h) / 2

    c.drawImage(ImageReader(clean_img_buf), draw_x, draw_y, width=draw_w, height=draw_h)
    c.showPage()
    c.save()

    page_buf.seek(0)
    return PdfReader(page_buf)


def generate_merged_documents_pdf(ref_id, data):
    """Combines all uploaded supplier documents (PDF, JPG, PNG) into one single PDF."""
    doc_fields = [
        ("trn_certificate", "TRN Certificate"),
        ("trade_licence", "Trade Licence"),
        ("bank_letter", "Bank Letter / Cancelled Cheque"),
        ("signed_confirmation", "Signature & Company Stamp"),
    ]

    writer = PdfWriter()
    has_any_pages = False

    for field_key, doc_label in doc_fields:
        uploaded = data.get(field_key)
        if not uploaded:
            continue

        uploaded.seek(0)
        if uploaded.content_type == "application/pdf":
            reader = PdfReader(uploaded)
            for page in reader.pages:
                writer.add_page(page)
                has_any_pages = True
        else:
            img_reader = _image_to_labeled_pdf_reader(
                uploaded, doc_label, ref_id, data["legal_name"]
            )
            for page in img_reader.pages:
                writer.add_page(page)
                has_any_pages = True

    if not has_any_pages:
        return None

    out_buf = BytesIO()
    writer.write(out_buf)
    merged_bytes = out_buf.getvalue()
    out_buf.close()
    return merged_bytes