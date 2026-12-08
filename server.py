import base64
import io
import json
import sys
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from PIL import Image
from docx import Document
from docx.shared import Mm, Pt
from docx.enum.text import WD_ALIGN_PARAGRAPH

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / '.deps'))

def export_document(pages, kind):
    images = []
    for page in pages:
        data = base64.b64decode(page.split(',', 1)[1], validate=True)
        image = Image.open(io.BytesIO(data))
        if image.width * image.height > 6000000:
            raise ValueError('Image too large')
        images.append(image.convert('RGB'))
    output = io.BytesIO()
    if kind == 'pdf':
        from reportlab.pdfgen import canvas
        from reportlab.lib.utils import ImageReader
        pdf = canvas.Canvas(output, pagesize=(595.276, 841.89))
        for image in images:
            scale = min(551.276 / image.width, 797.89 / image.height)
            w, h = image.width * scale, image.height * scale
            pdf.drawImage(ImageReader(image), (595.276-w)/2, (841.89-h)/2, w, h)
            pdf.showPage()
        pdf.save()
    else:
        doc = Document()
        section = doc.sections[0]
        section.page_width, section.page_height = Mm(210), Mm(297)
        section.top_margin = section.bottom_margin = Mm(10)
        section.left_margin = section.right_margin = Mm(10)
        for i, image in enumerate(images):
            p = doc.add_paragraph()
            p.paragraph_format.page_break_before = i > 0
            p.paragraph_format.space_after = Pt(0)
            p.paragraph_format.space_before = Pt(0)
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            scale = min(190/image.width, 270/image.height)
            stream = io.BytesIO()
            image.save(stream, format='PNG')
            stream.seek(0)
            p.add_run().add_picture(stream, width=Mm(image.width*scale), height=Mm(image.height*scale))
        doc.save(output)
    return output.getvalue()

class Handler(SimpleHTTPRequestHandler):
    def end_headers(self):
        self.send_header('Cache-Control', 'no-store')
        super().end_headers()

    def do_POST(self):
        if self.path == '/api/flatten':
            try:
                length = int(self.headers.get('Content-Length', '0'))
                if not 0 < length <= 40*1024*1024:
                    self.send_error(413)
                    return
                request = json.loads(self.rfile.read(length))
                import cv2
                import numpy as np
                from geometry import flatten_page
                data = base64.b64decode(request['image'].split(',',1)[1], validate=True)
                pil = Image.open(io.BytesIO(data))
                pil.thumbnail((2400,2400))
                image = cv2.cvtColor(np.array(pil.convert('RGB')), cv2.COLOR_RGB2BGR)
                result, info = flatten_page(image, max(0,min(1,float(request.get('strength',1)))))
                _, encoded = cv2.imencode('.png',result)
                body = json.dumps({'image':'data:image/png;base64,'+base64.b64encode(encoded).decode(), **info}).encode()
                self.send_response(200)
                self.send_header('Content-Type','application/json')
                self.send_header('Content-Length',str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            except Exception:
                self.send_error(400,'Flatten failed')
            return
        if self.path not in ('/api/export/pdf', '/api/export/docx'):
            self.send_error(404)
            return
        try:
            length = int(self.headers.get('Content-Length', '0'))
            if not 0 < length <= 180*1024*1024:
                self.send_error(413)
                return
            pages = json.loads(self.rfile.read(length))['pages']
            if not isinstance(pages, list) or not 1 <= len(pages) <= 100:
                raise ValueError('Invalid pages')
            kind = self.path.rsplit('/', 1)[1]
            result = export_document(pages, kind)
            self.send_response(200)
            self.send_header('Content-Type', 'application/pdf' if kind == 'pdf' else 'application/vnd.openxmlformats-officedocument.wordprocessingml.document')
            self.send_header('Content-Length', str(len(result)))
            self.end_headers()
            self.wfile.write(result)
        except (ValueError, KeyError, OSError, TypeError) as e:
            self.send_error(400, 'Invalid image data')

if __name__ == '__main__':
    ThreadingHTTPServer(('0.0.0.0', 8004), partial(Handler, directory=str(ROOT/'dist'))).serve_forever()

