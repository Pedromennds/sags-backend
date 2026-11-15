"""
PDF da grade fixa de uma sala — mesmo layout do `exportGradePdf.js` do front React
(que usa jsPDF no navegador), gerado aqui no servidor com ReportLab.
"""
import io
from pathlib import Path

from django.utils import timezone
from reportlab.lib.colors import Color
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas
from reportlab.platypus import BaseDocTemplate, Frame, PageTemplate, Paragraph, Table, TableStyle

ESTATICOS = Path(__file__).resolve().parent / "static" / "web"

MESES = [
    "janeiro", "fevereiro", "março", "abril", "maio", "junho",
    "julho", "agosto", "setembro", "outubro", "novembro", "dezembro",
]


def _cor(r, g, b):
    return Color(r / 255, g / 255, b / 255)


# Espelha o CORES_PDF de pdfTema.js (tokens do front)
PRIMARIA = _cor(255, 111, 14)
PRIMARIA_ESCURA = _cor(218, 89, 4)
PRIMARIA_SUAVE = _cor(252, 236, 230)
TINTA = _cor(22, 33, 27)
TINTA_SUAVE = _cor(107, 102, 94)
TINTA_APAGADA = _cor(155, 155, 155)
SUPERFICIE = _cor(248, 248, 248)
BORDA = _cor(220, 230, 225)
BRANCO = _cor(255, 255, 255)

MARGEM = 40
LARGURA_COLUNA_HORARIO = 78


def _registrar_fontes():
    """Poppins (mesma fonte do front); se os arquivos faltarem, cai para Helvetica."""
    try:
        for nome, arquivo in (
            ("Poppins", "Poppins-Regular.ttf"),
            ("Poppins-SemiBold", "Poppins-SemiBold.ttf"),
        ):
            if nome not in pdfmetrics.getRegisteredFontNames():
                pdfmetrics.registerFont(TTFont(nome, str(ESTATICOS / "fonts" / arquivo)))
        return "Poppins", "Poppins-SemiBold"
    except Exception:
        return "Helvetica", "Helvetica-Bold"


class _CanvasNumerado(canvas.Canvas):
    """Canvas que conhece o total de páginas, para o rodapé "Página X de Y"."""

    def __init__(self, *args, rodape="", fonte="Helvetica", **kwargs):
        super().__init__(*args, **kwargs)
        self._paginas = []
        self._rodape = rodape
        self._fonte = fonte

    def showPage(self):
        self._paginas.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        total = len(self._paginas)
        for estado in self._paginas:
            self.__dict__.update(estado)
            self._desenhar_rodape(total)
            super().showPage()
        super().save()

    def _desenhar_rodape(self, total):
        largura, _ = landscape(A4)
        self.setStrokeColor(BORDA)
        self.setLineWidth(0.5)
        self.line(MARGEM, 36, largura - MARGEM, 36)
        self.setFont(self._fonte, 8)
        self.setFillColor(TINTA_APAGADA)
        self.drawString(MARGEM, 22, self._rodape)
        self.drawRightString(largura - MARGEM, 22, f"Página {self._pagina_atual} de {total}")

    @property
    def _pagina_atual(self):
        return self._pageNumber


def gerar_pdf_grade(sala, horarios, dias, reservas_fixas):
    fonte, fonte_forte = _registrar_fontes()
    largura, altura = landscape(A4)

    hoje = timezone.localdate()
    data_texto = f"{hoje.day:02d} de {MESES[hoje.month - 1]} de {hoje.year}"
    rodape = f"Gerado em {data_texto} · Válido apenas para aulas fixas cadastradas"

    def cabecalho(c, _doc):
        c.saveState()
        logo = ESTATICOS / "img" / "ufcat-logo.png"
        if logo.exists():
            c.drawImage(str(logo), MARGEM, altura - 58, width=53, height=34, mask="auto")
        c.setFillColor(PRIMARIA)
        c.setFont(fonte_forte, 10)
        c.drawString(MARGEM + 64, altura - 38, "SAGS")
        c.setFillColor(TINTA_SUAVE)
        c.setFont(fonte, 8)
        c.drawString(MARGEM + 64, altura - 50, "Sistema de Alocação e Gerenciamento de Salas")
        c.setFillColor(TINTA)
        c.setFont(fonte_forte, 16)
        c.drawRightString(largura - MARGEM, altura - 42, f"Sala {sala.numero} · {sala.bloco.nome}")
        c.setFillColor(TINTA_SUAVE)
        c.setFont(fonte, 9)
        c.drawRightString(largura - MARGEM, altura - 56, "Grade fixa do semestre")
        c.setStrokeColor(PRIMARIA)
        c.setLineWidth(2)
        c.line(MARGEM, altura - 70, largura - MARGEM, altura - 70)
        c.restoreState()

    # Ocupações por (dia, horário)
    ocupacoes = {(r.dia_semana, r.horario_id): r for r in reservas_fixas}

    estilo_cel = ParagraphStyle(
        "cel", fontName=fonte, fontSize=7, leading=9, textColor=TINTA, alignment=1
    )
    estilo_head = ParagraphStyle(
        "head", fontName=fonte_forte, fontSize=8.5, leading=10, textColor=BRANCO, alignment=1
    )

    dados = [[Paragraph("Horário", estilo_head)] + [Paragraph(rotulo, estilo_head) for _, rotulo in dias]]
    estilos = [
        ("BACKGROUND", (0, 0), (-1, 0), PRIMARIA),
        ("GRID", (0, 0), (-1, -1), 0.5, BORDA),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 3.5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3.5),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
    ]

    for turno, rotulo in (("manha", "Manhã"), ("tarde", "Tarde"), ("noite", "Noite")):
        do_turno = [h for h in horarios if h.turno == turno]
        if not do_turno:
            continue
        linha = len(dados)
        dados.append([Paragraph(rotulo, ParagraphStyle(
            "turno", parent=estilo_cel, fontName=fonte_forte, textColor=PRIMARIA_ESCURA, alignment=0
        ))] + [""] * len(dias))
        estilos += [("SPAN", (0, linha), (-1, linha)), ("BACKGROUND", (0, linha), (-1, linha), PRIMARIA_SUAVE)]

        for h in do_turno:
            linha = len(dados)
            celulas = [Paragraph(
                f"{h.inicio.strftime('%H:%M:%S')} – {h.fim.strftime('%H:%M:%S')}",
                ParagraphStyle("hora", parent=estilo_cel, fontName=fonte_forte),
            )]
            estilos.append(("BACKGROUND", (0, linha), (0, linha), SUPERFICIE))
            for coluna, (sigla, _) in enumerate(dias, start=1):
                aula = ocupacoes.get((sigla, h.id))
                if aula:
                    celulas.append(Paragraph(
                        f"{aula.codigo_materia} · {aula.nome_materia}<br/>{aula.professor_responsavel}",
                        estilo_cel,
                    ))
                    estilos.append(("BACKGROUND", (coluna, linha), (coluna, linha), PRIMARIA_SUAVE))
                else:
                    celulas.append("")
            dados.append(celulas)

    largura_util = largura - MARGEM * 2
    largura_dia = (largura_util - LARGURA_COLUNA_HORARIO) / len(dias)
    tabela = Table(
        dados, colWidths=[LARGURA_COLUNA_HORARIO] + [largura_dia] * len(dias), repeatRows=1,
    )
    tabela.setStyle(TableStyle(estilos))

    buffer = io.BytesIO()
    doc = BaseDocTemplate(buffer, pagesize=landscape(A4), leftMargin=MARGEM, rightMargin=MARGEM)
    quadro = Frame(
        MARGEM, 44, largura_util, altura - 88 - 44, leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0,
    )
    doc.addPageTemplates([PageTemplate(id="grade", frames=[quadro], onPage=cabecalho)])
    doc.build(
        [tabela],
        canvasmaker=lambda *a, **k: _CanvasNumerado(*a, rodape=rodape, fonte=fonte, **k),
    )
    return buffer.getvalue()
