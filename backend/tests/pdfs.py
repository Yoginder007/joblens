"""Tiny PDFs, written by hand so the tests need no extra package."""
import base64
import zlib


def make_pdf(*pages: list[str], filler: int = 0) -> bytes:
    """A PDF with these lines of text per page. ``filler`` makes the first page that many bytes larger."""
    objects = ["<< /Type /Catalog /Pages 2 0 R >>", "", "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    kids = []
    for lines in pages:
        shown = " ".join(f"({line}) Tj T*" for line in lines)
        body = f"BT /F1 12 Tf 72 740 Td 14 TL {shown} ET" + " " * (0 if kids else filler)
        objects.append(f"<< /Length {len(body)} >>\nstream\n{body}\nendstream")
        objects.append(_page(contents=len(objects)))
        kids.append(f"{len(objects)} 0 R")
    objects[1] = f"<< /Type /Pages /Kids [{' '.join(kids)}] /Count {len(kids)} >>"
    return _assemble([content.encode("latin-1") for content in objects])


def make_bomb(megabytes: int) -> bytes:
    """A small file whose only page unpacks to this many megabytes of drawing commands."""
    unit = b"BT /F1 1 Tf 9 9 Td (aaaaaaaaaaaaaaaa) Tj ET "
    packer = zlib.compressobj(9)
    chunk = unit * (1024 * 1024 // len(unit))
    body = b"".join(packer.compress(chunk) for _ in range(megabytes)) + packer.flush()
    return _assemble([
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [5 0 R] /Count 1 >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Length %d /Filter /FlateDecode >>\nstream\n%s\nendstream" % (len(body), body),
        _page(contents=4).encode(),
    ])


def _page(contents: int) -> str:
    return (
        "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
        f"/Resources << /Font << /F1 3 0 R >> >> /Contents {contents} 0 R >>"
    )


def _assemble(objects: list[bytes]) -> bytes:
    out, starts = b"%PDF-1.4\n", []
    for number, content in enumerate(objects, 1):
        starts.append(len(out))
        out += b"%d 0 obj\n%s\nendobj\n" % (number, content)
    table = b"".join(b"%010d 00000 n \n" % start for start in starts)
    size = len(objects) + 1
    return out + (
        b"xref\n0 %d\n0000000000 65535 f \n%strailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF"
        % (size, table, size, len(out))
    )


# One page that needs a password to open.
LOCKED_PDF = zlib.decompress(base64.b64decode(
    "eNqNkjtv1EAUhRUp1ZQ0lEzBljCepz1otUUeKxCghF0eRYTQPBdHix3ZsyhB/AMq2tRQ0CEoEAUlDU2EKBEUiYT4AzRUjJ3HrjAFtovxmXO/e3"
    "V0e5trw0v4MgW9w6ODLwDDBJZ6G/T7AN3e23EQraqgpuUEoE01cTUk0TACgwFwhW2MpFPQ+gC6ntsabkHa+OF9gFbLWREgXiil/yxtGlUuWo87"
    "oZvO5mql3I2sJL4CE5hK0hBHri5nlYlDNYRhGWvaA4bsdMj4xcZFiLwa8r9GZ53+DQOg8UyH9rcRMUArqnYtHV1108cu5EYtUPgC5YYrJuEhZK"
    "K5r0Pl1CPw9PPP8belN6/fb714t3zu98sHh69+ffi+v//2YPvCxXuby0dXbn18NpTnPy19xT+eN9STwhO+WODfjfmhESTzTkmMCzIimRQpkfFi"
    "mE+DqyAaB1VYVVmANmDfMWJcJq33xNLMZlin0muROUutIkJIK33KBVPYaya58Ty1xhslnWNaOR5TvAP7MjqE11kqsNXGSJXoRGeEKmyNtkQYar"
    "DlTHPPMeZGCeGNsTrLmKNe4GSwkNpu5TxIYAqSswcKzimHHp5pOGbb3hRzTbCOhgntaITjjkZJV2M4nWuhUvnUVW3U4/yJi+OhUVnGrT1exWtr"
    "cQn7RvPMKZ9ZS7igjiaS8UQqTRNGhKTZ4H8scX3XC1Pt7QQoTteyDqoKbTCCYtDrrW8MwR8j3/7n"
))
