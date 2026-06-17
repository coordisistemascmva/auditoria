"""
Interfaz gráfica CMVA — Auditoría Pre-Radicación.
"""
import sys
import os
import re
import time
import threading
import traceback
import subprocess
from pathlib import Path
from datetime import datetime, timedelta

import tkinter as tk
from tkinter import ttk, filedialog, messagebox, scrolledtext

# ─────────────────────────────────────────────────────────────────────────────
# Paleta de colores
# ─────────────────────────────────────────────────────────────────────────────
C_HEADER    = '#003366'
C_SUB       = '#0070C0'
C_BG        = '#F0F2F5'
C_CARD      = '#FFFFFF'
C_TEXT      = '#1A1A2E'
C_MUTED     = '#666680'
C_BTN       = '#003366'
C_CANCEL    = '#C62828'
C_ACCION    = '#E65100'
C_OK        = '#217346'

SEM_BG = {
    'ROJO':          '#FFCCCC',
    'AMARILLO_ALTO': '#FFE5B4',
    'AMARILLO':      '#FFFACD',
    'VERDE':         '#CCFFCC',
}
SEM_FG = {
    'ROJO':          '#800000',
    'AMARILLO_ALTO': '#7B3900',
    'AMARILLO':      '#665200',
    'VERDE':         '#1A5200',
}
ORDEN_SEM = {'ROJO': 0, 'AMARILLO_ALTO': 1, 'AMARILLO': 2, 'VERDE': 3}

_RE_PROGRESO = re.compile(r'\[(\d+)/(\d+)\]\s*Auditando factura')
_RE_PASO_ENT = re.compile(r'\[PASO (\d+)/(\d+)\]')


# ─────────────────────────────────────────────────────────────────────────────
# Helpers de widgets reutilizables
# ─────────────────────────────────────────────────────────────────────────────

def _card(parent, titulo: str) -> tk.Frame:
    outer = tk.Frame(parent, bg=C_BG)
    outer.pack(fill='x', padx=16, pady=5)
    frame = tk.Frame(outer, bg=C_CARD,
                     highlightbackground='#D0D4E0', highlightthickness=1)
    frame.pack(fill='x')
    tk.Label(frame, text=titulo, bg=C_SUB, fg='white',
             font=('Segoe UI', 9, 'bold'), anchor='w',
             padx=12, pady=5).pack(fill='x')
    return frame


def _btn(parent, texto, cmd, color=None, small=False, large=False) -> tk.Button:
    color = color or C_BTN
    sz = 8 if small else (11 if large else 9)
    return tk.Button(parent, text=texto, command=cmd,
                     bg=color, fg='white', relief='flat',
                     font=('Segoe UI', sz, 'bold'),
                     padx=10 if not large else 20,
                     pady=3 if small else (7 if large else 4),
                     cursor='hand2',
                     activebackground='#0070C0', activeforeground='white')


def _format_eta(secs: float) -> str:
    secs = int(secs)
    if secs < 60:
        return f'{secs} seg'
    elif secs < 3600:
        m, s = divmod(secs, 60)
        return f'{m} min {s} seg'
    else:
        h, rem = divmod(secs, 3600)
        m = rem // 60
        return f'{h} h {m} min'


# ─────────────────────────────────────────────────────────────────────────────
# Aplicación principal
# ─────────────────────────────────────────────────────────────────────────────

class AuditoriaApp:

    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title('CMVA — Auditoría Pre-Radicación v1.0')
        self.root.geometry('960x820')
        self.root.configure(bg=C_BG)
        self.root.resizable(True, True)
        self.root.minsize(800, 650)

        # ── Estado ──────────────────────────────────────────────────────────
        self.carpeta_raiz   = tk.StringVar()
        self.carpeta_salida = tk.StringVar()
        self.entidades_vars : dict[str, tk.BooleanVar] = {}
        self.entidades_info : dict[str, dict]          = {}
        self.tipos_vars = {
            'rips': tk.BooleanVar(value=True),
            'xml':  tk.BooleanVar(value=True),
            'fur':  tk.BooleanVar(value=True),
            'ser':  tk.BooleanVar(value=True),
            'pdf':  tk.BooleanVar(value=True),
            'cuv':  tk.BooleanVar(value=True),
        }
        # Tipo de auditoría y archivos de referencia
        self.tipo_entidad          = tk.StringVar(value='')
        self.homologador_path      = tk.StringVar(value=self._default_homologador())
        self.contrato_path         = tk.StringVar()
        self.manual_tarifario_path = tk.StringVar(value=self._default_manual_tarifario())
        self.sispro_path           = tk.StringVar(value=self._default_sispro())

        self.archivos_generados: dict = {}
        self._auditando   = False
        self._cancel_event = threading.Event()

        # Métricas de tiempo
        self._t_inicio: float         = 0.0
        self._fac_procesadas: int     = 0
        self._fac_total_global: int   = 0

        self._build_ui()

    # ─────────────────────────────────────────────────────────────────────────
    # Helpers de inicialización
    # ─────────────────────────────────────────────────────────────────────────

    def _default_homologador(self) -> str:
        """Busca el Superhomologador en ubicaciones conocidas."""
        import sys
        from pathlib import Path as _P
        base = _P(sys.executable).parent if getattr(sys, 'frozen', False) else _P(__file__).parent
        candidates = [
            base / 'archivos' / 'archivos para cargue' / 'Superhomologador.xlsx',
            base / 'Superhomologador.xlsx',
        ]
        for c in candidates:
            if c.exists():
                return str(c)
        return ''

    def _default_manual_tarifario(self) -> str:
        """Busca el Manual Tarifario SOAT en ubicaciones conocidas."""
        import sys
        from pathlib import Path as _P
        base = _P(sys.executable).parent if getattr(sys, 'frozen', False) else _P(__file__).parent
        candidates = [
            base / 'archivos' / 'archivos para cargue' / 'Manual_Tarifario_SOAT_2026_Consulta_CMVA.xlsx',
            base / 'archivos' / 'archivos para cargue' / 'Manual Soat 2026.xlsx',
            base / 'Manual_Tarifario_SOAT_2026_Consulta_CMVA.xlsx',
        ]
        for c in candidates:
            if c.exists():
                return str(c)
        return ''

    def _default_sispro(self) -> str:
        """Busca la carpeta de Tablas SISPRO en ubicaciones conocidas."""
        import sys
        from pathlib import Path as _P
        base = _P(sys.executable).parent if getattr(sys, 'frozen', False) else _P(__file__).parent
        candidates = [
            base / 'archivos' / 'archivos para cargue' / 'Tablas SISPRO',
            base / 'archivos' / 'archivos para cargue' / 'tablas_sispro',
            base / 'Tablas SISPRO',
            base / 'tablas_sispro',
        ]
        for c in candidates:
            if c.exists() and c.is_dir():
                return str(c)
        return ''

    # ─────────────────────────────────────────────────────────────────────────
    # Construcción de la interfaz
    # ─────────────────────────────────────────────────────────────────────────

    def _build_ui(self):
        # Encabezado fijo
        hdr = tk.Frame(self.root, bg=C_HEADER, height=56)
        hdr.pack(fill='x')
        hdr.pack_propagate(False)
        tk.Label(hdr, text='CMVA — Auditoría Pre-Radicación',
                 bg=C_HEADER, fg='white',
                 font=('Segoe UI', 14, 'bold')).pack(side='left', padx=16, pady=12)
        tk.Label(hdr, text='Centro Médico Valle de Atriz  •  NIT 830504400',
                 bg=C_HEADER, fg='#AACCEE',
                 font=('Segoe UI', 9)).pack(side='right', padx=16)

        # Canvas con scroll
        canvas = tk.Canvas(self.root, bg=C_BG, highlightthickness=0)
        vsb = ttk.Scrollbar(self.root, orient='vertical', command=canvas.yview)
        canvas.configure(yscrollcommand=vsb.set)
        vsb.pack(side='right', fill='y')
        canvas.pack(side='left', fill='both', expand=True)

        self._main = tk.Frame(canvas, bg=C_BG)
        _win = canvas.create_window((0, 0), window=self._main, anchor='nw')
        self._main.bind('<Configure>',
                        lambda e: canvas.configure(scrollregion=canvas.bbox('all')))
        canvas.bind('<Configure>',
                    lambda e: canvas.itemconfig(_win, width=e.width))
        self.root.bind_all('<MouseWheel>',
                           lambda e: canvas.yview_scroll(int(-1*(e.delta/120)), 'units'))

        p = {'padx': 14, 'pady': 5}

        # ── Card 1: Tipo de auditoría ────────────────────────────────────────
        c0 = _card(self._main, '1.  Tipo de auditoría  (seleccionar ANTES de cargar la carpeta)')
        tf0 = tk.Frame(c0, bg=C_CARD); tf0.pack(fill='x', padx=14, pady=(8, 4))

        TIPOS_AUDITORIA = [
            ('EPS_CONTRATADA',   'EPS Contratada (EMSSANAR)',
             'Valida contra precios del contrato vigente'),
            ('EPS_SIN_CONTRATO', 'EPS sin Contrato',
             'Valida CUPS→SOAT via Super homologador'),
            ('ASEGURADORA',      'Aseguradora (SOAT)',
             'Colpatria, Seguros del Estado, Sura, Mapfre, etc.'),
            ('ADRES',            'ADRES',
             'Administradora de Recursos del SGSSS — tarifa SOAT'),
        ]
        for col, (val, label, hint) in enumerate(TIPOS_AUDITORIA):
            f = tk.Frame(tf0, bg=C_CARD); f.grid(row=0, column=col, sticky='w', padx=10, pady=2)
            tk.Radiobutton(
                f, variable=self.tipo_entidad, value=val,
                text=label, bg=C_CARD, fg=C_TEXT,
                font=('Segoe UI', 9, 'bold'),
                activebackground=C_CARD,
                command=self._on_tipo_entidad_change
            ).pack(anchor='w')
            tk.Label(f, text=hint, bg=C_CARD, fg=C_MUTED,
                     font=('Segoe UI', 8, 'italic')).pack(anchor='w', padx=(18, 0))

        # Frame dinámico: contrato EPS (solo EPS_CONTRATADA)
        self._frm_contrato = tk.Frame(c0, bg=C_CARD)
        self._frm_contrato.pack(fill='x', padx=14, pady=(4, 2))
        tk.Label(self._frm_contrato, text='Contrato EMSSANAR:',
                 bg=C_CARD, fg=C_TEXT, font=('Segoe UI', 9, 'bold'),
                 width=18, anchor='w').pack(side='left')
        tk.Entry(self._frm_contrato, textvariable=self.contrato_path,
                 font=('Segoe UI', 9), width=44,
                 relief='solid', bd=1).pack(side='left', padx=(0, 6))
        _btn(self._frm_contrato, 'Examinar',
             self._sel_contrato, color=C_SUB, small=True).pack(side='left')
        self._frm_contrato.pack_forget()   # oculto por defecto

        # Super homologador (siempre visible cuando aplica)
        self._frm_hom = tk.Frame(c0, bg=C_CARD)
        self._frm_hom.pack(fill='x', padx=14, pady=(2, 2))
        tk.Label(self._frm_hom, text='Super homologador:',
                 bg=C_CARD, fg=C_TEXT, font=('Segoe UI', 9, 'bold'),
                 width=22, anchor='w').pack(side='left')
        tk.Entry(self._frm_hom, textvariable=self.homologador_path,
                 font=('Segoe UI', 9), width=44,
                 relief='solid', bd=1).pack(side='left', padx=(0, 6))
        _btn(self._frm_hom, 'Examinar',
             self._sel_homologador, color=C_SUB, small=True).pack(side='left')
        self._frm_hom.pack_forget()  # oculto hasta que se seleccione tipo

        # Manual Tarifario SOAT (siempre visible cuando aplica)
        self._frm_manual = tk.Frame(c0, bg=C_CARD)
        self._frm_manual.pack(fill='x', padx=14, pady=(2, 8))
        tk.Label(self._frm_manual, text='Manual Tarifario SOAT:',
                 bg=C_CARD, fg=C_TEXT, font=('Segoe UI', 9, 'bold'),
                 width=22, anchor='w').pack(side='left')
        tk.Entry(self._frm_manual, textvariable=self.manual_tarifario_path,
                 font=('Segoe UI', 9), width=44,
                 relief='solid', bd=1).pack(side='left', padx=(0, 6))
        _btn(self._frm_manual, 'Examinar',
             self._sel_manual_tarifario, color=C_SUB, small=True).pack(side='left')
        tk.Label(self._frm_manual,
                 text='  (opcional — compara valores contra tarifa)',
                 bg=C_CARD, fg=C_MUTED, font=('Segoe UI', 8, 'italic')).pack(side='left')
        self._frm_manual.pack_forget()  # oculto hasta que se seleccione tipo

        # Tablas SISPRO (siempre visible cuando aplica)
        self._frm_sispro = tk.Frame(c0, bg=C_CARD)
        self._frm_sispro.pack(fill='x', padx=14, pady=(2, 8))
        tk.Label(self._frm_sispro, text='Tablas SISPRO:',
                 bg=C_CARD, fg=C_TEXT, font=('Segoe UI', 9, 'bold'),
                 width=22, anchor='w').pack(side='left')
        tk.Entry(self._frm_sispro, textvariable=self.sispro_path,
                 font=('Segoe UI', 9), width=44,
                 relief='solid', bd=1).pack(side='left', padx=(0, 6))
        _btn(self._frm_sispro, 'Examinar carpeta',
             self._sel_sispro, color=C_SUB, small=True).pack(side='left')
        tk.Label(self._frm_sispro,
                 text='  (carpeta con los Excel de tablas SISPRO)',
                 bg=C_CARD, fg=C_MUTED, font=('Segoe UI', 8, 'italic')).pack(side='left')
        self._frm_sispro.pack_forget()  # oculto hasta que se seleccione tipo

        # ── Card 2: Carpeta raíz ─────────────────────────────────────────────
        c1 = _card(self._main, '2.  Carpeta raíz de archivos')
        r1 = tk.Frame(c1, bg=C_CARD); r1.pack(fill='x', **p)
        tk.Label(r1, text='Ruta:', bg=C_CARD, fg=C_TEXT,
                 font=('Segoe UI', 9), width=5).pack(side='left')
        tk.Entry(r1, textvariable=self.carpeta_raiz,
                 font=('Segoe UI', 9), width=54,
                 relief='solid', bd=1).pack(side='left', padx=(0, 6))
        _btn(r1, 'Examinar', self._sel_raiz, color=C_SUB).pack(side='left', padx=(0, 6))
        _btn(r1, 'Detectar entidades', self._detectar_entidades,
             color=C_ACCION).pack(side='left')

        # Recordatorio del tipo seleccionado
        self._lbl_tipo_rec = tk.Label(
            c1, text='', bg='#FFF8E1', fg='#7B3900',
            font=('Segoe UI', 9, 'bold'), anchor='w', padx=12, pady=4
        )
        self._lbl_tipo_rec.pack(fill='x', padx=14, pady=(0, 4))

        tk.Label(c1,
                 text='Estructura A:  carpeta_entidad/  →  Documentos/  (XML, PDF, RIPS.json, CUV.json)   +   FURIPS/  (FURIPS1.txt, FURIPS2.txt)\n'
                      'Estructura B:  carpeta_entidad/  →  RIPS/   FURIPS/   XML/   FACTURA/   CUV/',
                 bg=C_CARD, fg=C_MUTED, font=('Segoe UI', 8, 'italic')
                 ).pack(anchor='w', padx=14, pady=(0, 8))

        # ── Card 3: Entidades ────────────────────────────────────────────────
        self._c2 = _card(self._main, '3.  Entidades a auditar')
        self._frm_ent = tk.Frame(self._c2, bg=C_CARD)
        self._frm_ent.pack(fill='x', padx=14, pady=4)
        tk.Label(self._frm_ent,
                 text='Haga clic en "Detectar entidades" para cargar las carpetas disponibles.',
                 bg=C_CARD, fg=C_MUTED, font=('Segoe UI', 9, 'italic')).pack(anchor='w')

        rb = tk.Frame(self._c2, bg=C_CARD); rb.pack(fill='x', padx=14, pady=(0, 8))
        _btn(rb, 'Seleccionar todas',
             lambda: self._toggle_ent(True),  color=C_SUB,  small=True).pack(side='left', padx=(0,6))
        _btn(rb, 'Deseleccionar todas',
             lambda: self._toggle_ent(False), color=C_MUTED, small=True).pack(side='left')

        # ── Card 4: Tipos de documento ───────────────────────────────────────
        c3 = _card(self._main, '4.  Tipos de documento a incluir')
        tf = tk.Frame(c3, bg=C_CARD); tf.pack(fill='x', padx=14, pady=4)
        items_tipo = [
            ('rips', 'RIPS JSON',      'obligatorio'),
            ('xml',  'XML / FEV',      'obligatorio'),
            ('fur',  'FUR (FURIPS1)',   'SOAT — no aplica para EPS'),
            ('ser',  'SER (FURIPS2)',   'SOAT — no aplica para EPS'),
            ('pdf',  'Factura PDF',     'opcional — activa comparación CUM'),
            ('cuv',  'CUV DIAN',        'opcional — valida firma DIAN'),
        ]
        self._chk_tipos = {}
        for i, (key, lbl, hint) in enumerate(items_tipo):
            f = tk.Frame(tf, bg=C_CARD)
            f.grid(row=i//3, column=i%3, sticky='w', padx=8, pady=3)
            chk = tk.Checkbutton(f, variable=self.tipos_vars[key],
                                 text=lbl, bg=C_CARD, fg=C_TEXT,
                                 font=('Segoe UI', 9, 'bold'),
                                 activebackground=C_CARD,
                                 disabledforeground=C_MUTED)
            chk.pack(side='left')
            self._chk_tipos[key] = chk
            tk.Label(f, text=f'  ({hint})', bg=C_CARD, fg=C_MUTED,
                     font=('Segoe UI', 8, 'italic')).pack(side='left')

        tk.Label(c3,
                 text='Si no se seleccionan todos los tipos, la auditoría se realiza con '
                      'los documentos disponibles y el resumen indica qué archivos se usaron.',
                 bg=C_CARD, fg=C_MUTED, font=('Segoe UI', 8, 'italic'),
                 wraplength=860, justify='left').pack(anchor='w', padx=14, pady=(0, 8))

        # ── Card 5: Carpeta de salida ────────────────────────────────────────
        c4 = _card(self._main, '5.  Carpeta de salida (informes)')
        r4 = tk.Frame(c4, bg=C_CARD); r4.pack(fill='x', padx=14, pady=(4, 2))
        tk.Label(r4, text='Ruta:', bg=C_CARD, fg=C_TEXT,
                 font=('Segoe UI', 9), width=5).pack(side='left')
        tk.Entry(r4, textvariable=self.carpeta_salida,
                 font=('Segoe UI', 9), width=54,
                 relief='solid', bd=1).pack(side='left', padx=(0, 6))
        _btn(r4, 'Examinar', self._sel_salida, color=C_SUB).pack(side='left')
        tk.Label(c4, text='Dejar vacío para guardar en la misma carpeta raíz.',
                 bg=C_CARD, fg=C_MUTED, font=('Segoe UI', 8, 'italic')
                 ).pack(anchor='w', padx=14, pady=(0, 8))

        # ── Botones acción ───────────────────────────────────────────────────
        bfr = tk.Frame(self._main, bg=C_BG); bfr.pack(fill='x', padx=16, pady=8)
        self._btn_ini = _btn(bfr, '  INICIAR AUDITORÍA  ',
                             self._iniciar, color=C_BTN, large=True)
        self._btn_ini.pack(side='left', padx=(0, 10))

        self._btn_cancel = _btn(bfr, '  Cancelar  ',
                                self._cancelar, color=C_CANCEL, large=True)
        self._btn_cancel.pack(side='left', padx=(0, 14))
        self._btn_cancel.configure(state='disabled')

        _btn(bfr, '  Salir  ', self._salir, color='#555555', large=True).pack(side='right')

        self._lbl_estado = tk.Label(bfr, text='', bg=C_BG, fg=C_MUTED,
                                    font=('Segoe UI', 9, 'italic'))
        self._lbl_estado.pack(side='left')

        # ── Card 6: Progreso ─────────────────────────────────────────────────
        c5 = _card(self._main, '6.  Progreso')

        # Barra + porcentaje
        pbar_frm = tk.Frame(c5, bg=C_CARD); pbar_frm.pack(fill='x', padx=14, pady=(6, 2))
        self._pvar = tk.DoubleVar()
        self._pbar = ttk.Progressbar(pbar_frm, variable=self._pvar,
                                     maximum=100, length=100)
        self._pbar.pack(side='left', fill='x', expand=True, padx=(0, 8))
        self._lbl_pct = tk.Label(pbar_frm, text='0 %', bg=C_CARD, fg=C_TEXT,
                                 font=('Segoe UI', 9, 'bold'), width=6)
        self._lbl_pct.pack(side='left')

        self._lbl_eta = tk.Label(c5, text='', bg=C_CARD, fg=C_MUTED,
                                 font=('Segoe UI', 9))
        self._lbl_eta.pack(anchor='w', padx=14, pady=(0, 4))

        # Log con colores
        self._log_area = scrolledtext.ScrolledText(
            c5, height=12, font=('Consolas', 8),
            bg='#0D1117', fg='#C9D1D9',
            insertbackground='white', relief='flat', bd=0)
        self._log_area.pack(fill='x', padx=14, pady=(0, 8))
        self._log_area.configure(state='disabled')
        # Tags de color para el log
        self._log_area.tag_configure('ok',     foreground='#3FB950')
        self._log_area.tag_configure('warn',   foreground='#E3B341')
        self._log_area.tag_configure('error',  foreground='#F85149')
        self._log_area.tag_configure('info',   foreground='#58A6FF')
        self._log_area.tag_configure('cancel', foreground='#FF9800')
        self._log_area.tag_configure('step',   foreground='#79C0FF')
        self._log_area.tag_configure('sem_r',  foreground='#F85149', font=('Consolas', 8, 'bold'))
        self._log_area.tag_configure('sem_a',  foreground='#E3B341', font=('Consolas', 8, 'bold'))
        self._log_area.tag_configure('sem_v',  foreground='#3FB950', font=('Consolas', 8, 'bold'))

        # ── Card 7: Resultados ───────────────────────────────────────────────
        self._c6 = _card(self._main, '7.  Resultados')
        self._frm_res = tk.Frame(self._c6, bg=C_CARD)
        self._frm_res.pack(fill='x', padx=14, pady=8)

        # Footer
        tk.Label(self._main,
                 text='CMVA Auditoría v1.0  •  Centro Médico Valle de Atriz',
                 bg=C_BG, fg=C_MUTED, font=('Segoe UI', 8)
                 ).pack(pady=(0, 12))

    # ─────────────────────────────────────────────────────────────────────────
    # Tipo de auditoría y archivos de referencia
    # ─────────────────────────────────────────────────────────────────────────

    _ETIQUETAS_TIPO = {
        'EPS_CONTRATADA':   'Auditando como: EPS Contratada (EMSSANAR)',
        'EPS_SIN_CONTRATO': 'Auditando como: EPS sin Contrato  —  tarifa SOAT via homologador',
        'ASEGURADORA':      'Auditando como: Aseguradora  —  tarifa SOAT via homologador',
        'ADRES':            'Auditando como: ADRES  —  tarifa SOAT via homologador',
    }

    def _on_tipo_entidad_change(self):
        tipo = self.tipo_entidad.get()
        es_eps = tipo in ('EPS_CONTRATADA', 'EPS_SIN_CONTRATO')

        # Mostrar u ocultar frame de contrato
        if tipo == 'EPS_CONTRATADA':
            self._frm_contrato.pack(fill='x', padx=14, pady=(4, 2))
        else:
            self._frm_contrato.pack_forget()

        # Siempre mostrar homologador, manual y sispro cuando hay tipo seleccionado
        self._frm_hom.pack(fill='x', padx=14, pady=(2, 2))
        self._frm_manual.pack(fill='x', padx=14, pady=(2, 2))
        self._frm_sispro.pack(fill='x', padx=14, pady=(2, 8))

        # FUR / SER: no aplican para EPS
        for key in ('fur', 'ser'):
            self.tipos_vars[key].set(not es_eps)
            chk = self._chk_tipos.get(key)
            if chk:
                chk.configure(state='disabled' if es_eps else 'normal')

        # Actualizar recordatorio en la card de carpeta
        label = self._ETIQUETAS_TIPO.get(tipo, '')
        self._lbl_tipo_rec.configure(
            text=f'  ▶  {label}' if label else '',
            bg='#FFF8E1' if label else C_CARD
        )

    def _sel_homologador(self):
        p = filedialog.askopenfilename(
            title='Seleccionar Super homologador',
            filetypes=[('Excel', '*.xlsx *.xls'), ('Todos', '*.*')]
        )
        if p:
            self.homologador_path.set(p)

    def _sel_contrato(self):
        p = filedialog.askopenfilename(
            title='Seleccionar contrato EMSSANAR',
            filetypes=[('Excel', '*.xlsx *.xls'), ('Todos', '*.*')]
        )
        if p:
            self.contrato_path.set(p)

    def _sel_manual_tarifario(self):
        p = filedialog.askopenfilename(
            title='Seleccionar Manual Tarifario SOAT',
            filetypes=[('Excel', '*.xlsx *.xls'), ('Todos', '*.*')]
        )
        if p:
            self.manual_tarifario_path.set(p)

    def _sel_sispro(self):
        p = filedialog.askdirectory(title='Seleccionar carpeta de Tablas SISPRO')
        if p:
            self.sispro_path.set(p)

    # ─────────────────────────────────────────────────────────────────────────
    # Selección de carpetas
    # ─────────────────────────────────────────────────────────────────────────

    def _sel_raiz(self):
        p = filedialog.askdirectory(title='Carpeta raíz de archivos')
        if p:
            self.carpeta_raiz.set(p)
            if not self.carpeta_salida.get():
                self.carpeta_salida.set(p)

    def _sel_salida(self):
        p = filedialog.askdirectory(title='Carpeta de salida para informes')
        if p:
            self.carpeta_salida.set(p)

    # ─────────────────────────────────────────────────────────────────────────
    # Detección de entidades
    # ─────────────────────────────────────────────────────────────────────────

    def _detectar_entidades(self):
        raiz = self.carpeta_raiz.get().strip()
        if not raiz:
            messagebox.showwarning('Falta carpeta', 'Seleccione la carpeta raíz primero.')
            return

        try:
            from auditor import detectar_entidades, detectar_archivos
            entidades = detectar_entidades(raiz)
        except Exception as e:
            messagebox.showerror('Error', f'Error al detectar entidades:\n{e}')
            return

        for w in self._frm_ent.winfo_children():
            w.destroy()
        self.entidades_vars.clear()
        self.entidades_info.clear()

        if not entidades:
            from auditor import detectar_archivos
            arcs = detectar_archivos(raiz)
            if any(len(v) > 0 for k, v in arcs.items() if k != 'otros'):
                entidades = [{'nombre': Path(raiz).name, 'path': raiz,
                              'tipos_detectados': [k for k, v in arcs.items()
                                                   if v and k != 'otros']}]
            else:
                tk.Label(self._frm_ent,
                         text='No se encontraron archivos auditables.',
                         bg=C_CARD, fg='red',
                         font=('Segoe UI', 9)).pack(anchor='w')
                return

        cols = 2
        for i, ent in enumerate(entidades):
            nombre = ent['nombre']
            self.entidades_vars[nombre] = tk.BooleanVar(value=True)
            self.entidades_info[nombre] = ent
            tipos = ', '.join(t.upper() for t in ent.get('tipos_detectados', []))
            f = tk.Frame(self._frm_ent, bg=C_CARD)
            f.grid(row=i//cols, column=i%cols, sticky='w', padx=8, pady=3)
            tk.Checkbutton(f, variable=self.entidades_vars[nombre],
                           text=nombre, bg=C_CARD, fg=C_TEXT,
                           font=('Segoe UI', 9, 'bold'),
                           activebackground=C_CARD).pack(side='left')
            tk.Label(f, text=f'  [{tipos}]', bg=C_CARD, fg=C_MUTED,
                     font=('Segoe UI', 8)).pack(side='left')

        if not self.carpeta_salida.get():
            self.carpeta_salida.set(raiz)

        self._log_add(
            f'✓ {len(entidades)} entidad(es) detectada(s): '
            f'{", ".join(e["nombre"] for e in entidades)}', 'ok')

        # Diagnóstico: mostrar archivos no clasificados
        for ent in entidades:
            arcs = ent.get('archivos', {})
            otros = arcs.get('otros', [])
            if otros:
                self._log_add(
                    f'  ⚠ {ent["nombre"]}: {len(otros)} archivo(s) no reconocido(s):', 'warn')
                for f in otros[:10]:
                    self._log_add(f'      {Path(f).name}', 'warn')
            det = {k: len(v) for k, v in arcs.items() if v and k != 'otros'}
            self._log_add(
                f'  {ent["nombre"]}: ' + '  '.join(f'{k.upper()}:{n}' for k, n in det.items()),
                'info')

    def _toggle_ent(self, val: bool):
        for v in self.entidades_vars.values():
            v.set(val)

    # ─────────────────────────────────────────────────────────────────────────
    # Inicio y cancelación
    # ─────────────────────────────────────────────────────────────────────────

    def _iniciar(self):
        if self._auditando:
            return

        # Validar tipo de auditoría
        tipo_ent = self.tipo_entidad.get()
        if not tipo_ent:
            messagebox.showwarning('Tipo de auditoría',
                                   'Seleccione el tipo de auditoría (Card 1) antes de continuar.')
            return

        # Validar archivos de referencia
        hom_path = self.homologador_path.get().strip()
        cont_path = self.contrato_path.get().strip()
        from pathlib import Path as _P
        if not hom_path or not _P(hom_path).exists():
            messagebox.showwarning('Super homologador',
                                   'Seleccione el archivo Superhomologador.xlsx.')
            return
        if tipo_ent == 'EPS_CONTRATADA' and (not cont_path or not _P(cont_path).exists()):
            messagebox.showwarning('Contrato EPS',
                                   'Seleccione el archivo de contrato EMSSANAR.')
            return

        raiz = self.carpeta_raiz.get().strip()
        if not raiz:
            messagebox.showwarning('Falta carpeta', 'Seleccione la carpeta raíz.')
            return
        entidades_sel = [n for n, v in self.entidades_vars.items() if v.get()]
        if self.entidades_vars and not entidades_sel:
            messagebox.showwarning('Sin entidades', 'Seleccione al menos una entidad.')
            return
        tipos_sel = {k for k, v in self.tipos_vars.items() if v.get()}
        if not tipos_sel:
            messagebox.showwarning('Sin tipos', 'Seleccione al menos un tipo de documento.')
            return

        salida = self.carpeta_salida.get().strip() or raiz

        # Reset UI
        self._limpiar_log()
        for w in self._frm_res.winfo_children():
            w.destroy()
        self.archivos_generados.clear()
        self._pvar.set(0)
        self._lbl_pct.configure(text='0 %')
        self._lbl_eta.configure(text='Iniciando...')
        self._lbl_estado.configure(text='')
        self._cancel_event.clear()
        self._t_inicio       = time.time()
        self._fac_procesadas = 0

        self._auditando = True
        self._btn_ini.configure(state='disabled', text='Auditando...')
        self._btn_cancel.configure(state='normal')

        man_path    = self.manual_tarifario_path.get().strip()
        sispro_path = self.sispro_path.get().strip()
        threading.Thread(
            target=self._ejecutar,
            args=(raiz, entidades_sel, tipos_sel, salida, tipo_ent,
                  hom_path, cont_path, man_path, sispro_path),
            daemon=True
        ).start()

    def _salir(self):
        if self._auditando:
            if not messagebox.askyesno('Salir',
                    'Hay una auditoría en curso. ¿Desea cancelarla y salir?'):
                return
            self._cancel_event.set()
        self.root.destroy()

    def _cancelar(self):
        if not self._auditando:
            return
        self._cancel_event.set()
        self._btn_cancel.configure(state='disabled', text='Cancelando...')
        self._log_add('⚠  Cancelación solicitada — esperando que la factura actual termine...',
                      'cancel')

    # ─────────────────────────────────────────────────────────────────────────
    # Ejecución en hilo secundario
    # ─────────────────────────────────────────────────────────────────────────

    def _ejecutar(self, raiz, entidades_sel, tipos_sel, salida,
                  tipo_entidad='ASEGURADORA', homologador_path='', contrato_path='',
                  manual_tarifario_path='', sispro_path=''):
        from auditor import (auditar_carpeta, generar_informes,
                              detectar_archivos, AuditoriaCancelada)

        try:
            # Resolver rutas de entidades
            if entidades_sel:
                rutas = [(n, self.entidades_info[n]['path'])
                         for n in entidades_sel if n in self.entidades_info]
                if not rutas:
                    rutas = [(Path(raiz).name, raiz)]
            else:
                rutas = [(Path(raiz).name, raiz)]

            # Pre-calcular total de facturas (estimado)
            self._fac_total_global = 0
            for _, path_e in rutas:
                arcs = detectar_archivos(path_e, tipos_sel)
                # Aproximado: máximo entre RIPS y XML
                self._fac_total_global += max(
                    len(arcs.get('rips', [])),
                    len(arcs.get('xml', [])),
                    1
                )

            todos_resultados = []
            fac_antes = 0   # facturas procesadas en entidades anteriores

            for idx_e, (nombre_ent, path_ent) in enumerate(rutas):
                self._log_add(f'\n{"─"*52}', 'info')
                self._log_add(f'▶  Entidad: {nombre_ent}', 'step')
                self._log_add(f'   Carpeta: {path_ent}', 'info')
                self._log_add(f'   Documentos incluidos: {", ".join(sorted(tipos_sel)).upper()}',
                              'info')
                self._log_add(f'{"─"*52}', 'info')

                # Callback de progreso con ETA
                def _cb(msg, _ent=nombre_ent, _antes=fac_antes):
                    self._procesar_mensaje(msg, _ent, _antes)

                resultado = auditar_carpeta(
                    path_ent, tipos_sel, _cb, self._cancel_event,
                    tipo_entidad=tipo_entidad,
                    homologador_path=homologador_path,
                    contrato_path=contrato_path if tipo_entidad == 'EPS_CONTRATADA' else '',
                    manual_tarifario_path=manual_tarifario_path
                )

                resultado['entidad'] = nombre_ent
                todos_resultados.append(resultado)

                n_fac = len(resultado.get('resultados', []))
                fac_antes += n_fac

                # Resumen de la entidad
                self._log_add(
                    f'\n✓  {nombre_ent} completada — {n_fac} factura(s) procesada(s)', 'ok')
                for res in resultado.get('resultados', []):
                    sem = res.get('semaforo_global', '?')
                    tag = ('sem_r' if sem == 'ROJO' else
                           'sem_a' if sem in ('AMARILLO_ALTO', 'AMARILLO') else 'sem_v')
                    self._log_add(
                        f'   {res.get("num_factura",""):12}  {sem:15}  '
                        f'{res.get("concepto_final","")}', tag)

            # Generar informes
            self._log_add('\n[PASO 5/5] Generando informes Excel, Word y TXT...', 'step')
            self._set_progress(95, 'Generando informes...')

            todos_flat = []
            for re_ent in todos_resultados:
                nombre_ent = re_ent.get('entidad', '')
                for r in re_ent.get('resultados', []):
                    r['entidad'] = nombre_ent
                todos_flat.extend(re_ent.get('resultados', []))

            # Construir metadatos de resumen por entidad
            resumen_entidades = []
            for re_ent in todos_resultados:
                arcs_det = re_ent.get('archivos_detectados', {})
                resumen_entidades.append({
                    'nombre':          re_ent.get('entidad', ''),
                    'total_facturas':  len(re_ent.get('resultados', [])),
                    'tipos_usados':    [k for k, v in arcs_det.items()
                                        if v and k != 'otros'],
                    'tipos_solicitados': list(tipos_sel),
                })

            consolidado = {
                'resultados':        todos_flat,
                'carpeta':           raiz,
                'entidades_resumen': resumen_entidades,
                'tipos_incluidos':   list(tipos_sel),
                'total_facturas':    len(todos_flat),
                'tipo_entidad':      tipo_entidad,
            }

            archivos = generar_informes(consolidado, salida)
            self.archivos_generados = archivos

            # Tiempo total
            elapsed = time.time() - self._t_inicio
            elapsed_str = _format_eta(elapsed)

            self._set_progress(100, f'Completado en {elapsed_str}')
            self._log_add(f'\n{"="*52}', 'ok')
            self._log_add(f'✓  AUDITORÍA COMPLETADA  ({elapsed_str})', 'ok')
            self._log_add(f'   Facturas totales: {len(todos_flat)}', 'ok')
            self._log_add(f'   Excel : {archivos.get("excel","N/A")}', 'ok')
            self._log_add(f'   Word  : {archivos.get("word","N/A")}', 'ok')
            self._log_add(f'   TXT   : {archivos.get("txt","N/A")}', 'ok')
            self._log_add(f'{"="*52}', 'ok')

            self.root.after(200, lambda: self._mostrar_resultados(todos_flat, resumen_entidades))

        except AuditoriaCancelada:
            self._set_progress(self._pvar.get(), 'Cancelada por el usuario')
            self._log_add('\n⚠  AUDITORÍA CANCELADA POR EL USUARIO', 'cancel')
            self._log_add(f'   Facturas procesadas hasta el momento: {self._fac_procesadas}',
                          'cancel')
            self._lbl_estado.configure(text='Cancelada')

        except Exception as exc:
            msg = str(exc)
            tb  = traceback.format_exc()
            self._log_add(f'\n✗  ERROR INESPERADO: {msg}', 'error')
            self._log_add(tb, 'error')
            self._set_progress(self._pvar.get(), 'Error — ver log')
            # Escribir log de error en disco
            log_path = self._escribir_log_error(exc, tb, salida)
            self._log_add(f'   Log de error guardado en:\n   {log_path}', 'warn')
            self.root.after(0, lambda: messagebox.showerror(
                'Error en auditoría',
                f'{msg}\n\nLog guardado en:\n{log_path}'))

        finally:
            self._auditando = False
            self.root.after(0, lambda: (
                self._btn_ini.configure(state='normal', text='  INICIAR AUDITORÍA  '),
                self._btn_cancel.configure(state='disabled', text='  Cancelar  ')
            ))

    # ─────────────────────────────────────────────────────────────────────────
    # Procesamiento de mensajes del motor (ETA + progreso)
    # ─────────────────────────────────────────────────────────────────────────

    def _procesar_mensaje(self, msg: str, nombre_ent: str, fac_antes: int):
        # Detectar "[X/Y] Auditando factura"
        m = _RE_PROGRESO.search(msg)
        if m:
            x_ent = int(m.group(1))
            y_ent = int(m.group(2))
            self._fac_procesadas = fac_antes + x_ent - 1   # -1: aún no terminó

            total_g = max(self._fac_total_global, 1)
            pct = min(((fac_antes + x_ent - 1) / total_g) * 92, 92)

            # ETA
            elapsed = time.time() - self._t_inicio
            fac_done = max(fac_antes + x_ent - 1, 1)
            tpp = elapsed / fac_done                             # seg / factura
            restantes = total_g - fac_done
            eta_str = _format_eta(tpp * restantes) if restantes > 0 else '...'

            eta_label = (
                f'{nombre_ent}  —  Factura {x_ent}/{y_ent}  '
                f'|  Transcurrido: {_format_eta(elapsed)}  '
                f'|  Tiempo restante estimado: ~{eta_str}'
            )
            self._set_progress(pct, eta_label)

        # Detectar "[PASO N/5]" del motor
        mp = _RE_PASO_ENT.search(msg)
        if mp:
            tag = 'step'
        elif msg.strip().startswith('✓') or 'completad' in msg.lower():
            tag = 'ok'
        elif '→' in msg and ('ROJO' in msg):
            tag = 'sem_r'
        elif '→' in msg and ('AMARILLO' in msg):
            tag = 'sem_a'
        elif '→' in msg and ('VERDE' in msg):
            tag = 'sem_v'
        elif 'ERROR' in msg.upper() or 'error' in msg:
            tag = 'error'
        elif msg.strip().startswith('['):
            tag = 'info'
        else:
            tag = None

        self._log_add(msg, tag)

    # ─────────────────────────────────────────────────────────────────────────
    # Mostrar resultados en tabla
    # ─────────────────────────────────────────────────────────────────────────

    def _mostrar_resultados(self, resultados: list, resumen_entidades: list):
        for w in self._frm_res.winfo_children():
            w.destroy()

        if not resultados:
            tk.Label(self._frm_res, text='Sin resultados.', bg=C_CARD, fg=C_MUTED).pack()
            return

        # ── Sub-resumen por entidad ──────────────────────────────────────────
        tk.Label(self._frm_res, text='Resumen por entidad',
                 bg=C_CARD, fg=C_TEXT, font=('Segoe UI', 9, 'bold')
                 ).pack(anchor='w', pady=(0, 4))

        cols_ent = ('Entidad', 'Facturas', 'Docs enviados', 'Docs solicitados',
                    'ROJO', 'AMAR. ALTO', 'AMARILLO', 'VERDE')
        tree_ent = ttk.Treeview(self._frm_res, columns=cols_ent,
                                show='headings', height=len(resumen_entidades))
        widths_ent = [180, 70, 160, 160, 50, 80, 70, 60]
        for col, w in zip(cols_ent, widths_ent):
            tree_ent.heading(col, text=col)
            tree_ent.column(col, width=w, anchor='center')

        for re in resumen_entidades:
            nombre = re.get('nombre', '')
            n_fac  = re.get('total_facturas', 0)
            usados = ', '.join(t.upper() for t in re.get('tipos_usados', []))
            solicit = ', '.join(t.upper() for t in sorted(re.get('tipos_solicitados', [])))

            # Contar semáforos de esta entidad
            res_ent = [r for r in resultados
                       if r.get('_entidad', nombre) == nombre or True]
            # Filtrar por entidad cuando haya múltiples — usar índice de resumen_entidades
            conteo = {'ROJO': 0, 'AMARILLO_ALTO': 0, 'AMARILLO': 0, 'VERDE': 0}
            for r in resultados:
                s = r.get('semaforo_global', 'VERDE')
                conteo[s] = conteo.get(s, 0) + 1

            tree_ent.insert('', 'end', values=(
                nombre, n_fac, usados, solicit,
                conteo['ROJO'], conteo['AMARILLO_ALTO'],
                conteo['AMARILLO'], conteo['VERDE']
            ))

        tree_ent.pack(fill='x', pady=(0, 10))

        # ── Tabla de facturas ────────────────────────────────────────────────
        tk.Label(self._frm_res, text='Detalle por factura',
                 bg=C_CARD, fg=C_TEXT, font=('Segoe UI', 9, 'bold')
                 ).pack(anchor='w', pady=(0, 4))

        cols_fac = ('Factura', 'Semáforo', 'Concepto', 'Valor', 'Hallazgos')
        tree_fac = ttk.Treeview(self._frm_res, columns=cols_fac,
                                show='headings',
                                height=min(len(resultados), 14))
        widths_fac = [110, 120, 280, 110, 80]
        for col, w in zip(cols_fac, widths_fac):
            tree_fac.heading(col, text=col)
            tree_fac.column(col, width=w,
                            anchor='center' if col in ('Semáforo','Valor','Hallazgos') else 'w')

        for sem, bg, fg in (
            ('ROJO',         SEM_BG['ROJO'],          SEM_FG['ROJO']),
            ('AMARILLO_ALTO',SEM_BG['AMARILLO_ALTO'],  SEM_FG['AMARILLO_ALTO']),
            ('AMARILLO',     SEM_BG['AMARILLO'],        SEM_FG['AMARILLO']),
            ('VERDE',        SEM_BG['VERDE'],           SEM_FG['VERDE']),
        ):
            tree_fac.tag_configure(sem, background=bg, foreground=fg)

        orden = sorted(resultados,
                       key=lambda r: ORDEN_SEM.get(r.get('semaforo_global','VERDE'), 9))
        for res in orden:
            sem = res.get('semaforo_global', 'VERDE')
            v   = res.get('valores', {})
            val = float(v.get('RIPS') or v.get('XML/FEV') or v.get('SER') or 0)
            n_h = len(res.get('todos_hallazgos', []))
            tree_fac.insert('', 'end',
                            values=(res.get('num_factura',''),
                                    sem,
                                    res.get('concepto_final',''),
                                    f'${val:,.0f}',
                                    n_h),
                            tags=(sem,))

        sb = ttk.Scrollbar(self._frm_res, orient='vertical', command=tree_fac.yview)
        tree_fac.configure(yscrollcommand=sb.set)
        tree_fac.pack(side='left', fill='x', expand=True)
        sb.pack(side='right', fill='y')

        # ── Botones abrir ────────────────────────────────────────────────────
        br = tk.Frame(self._c6, bg=C_CARD); br.pack(fill='x', padx=14, pady=8)
        if self.archivos_generados.get('excel'):
            _btn(br, 'Abrir Excel',
                 lambda: self._abrir(self.archivos_generados['excel']),
                 color='#217346').pack(side='left', padx=(0, 8))
        if self.archivos_generados.get('word'):
            _btn(br, 'Abrir Word',
                 lambda: self._abrir(self.archivos_generados['word']),
                 color='#2B5797').pack(side='left', padx=(0, 8))
        if self.archivos_generados.get('txt'):
            _btn(br, 'Abrir TXT',
                 lambda: self._abrir(self.archivos_generados['txt']),
                 color='#555').pack(side='left', padx=(0, 8))
        sal = self.carpeta_salida.get() or self.carpeta_raiz.get()
        if sal:
            _btn(br, 'Abrir carpeta',
                 lambda: self._abrir(sal),
                 color=C_MUTED).pack(side='left')

    # ─────────────────────────────────────────────────────────────────────────
    # Log con colores
    # ─────────────────────────────────────────────────────────────────────────

    def _log_add(self, msg: str, tag: str = None):
        def _do():
            self._log_area.configure(state='normal')
            if tag:
                self._log_area.insert('end', msg + '\n', tag)
            else:
                self._log_area.insert('end', msg + '\n')
            self._log_area.see('end')
            self._log_area.configure(state='disabled')
        self.root.after(0, _do)

    def _limpiar_log(self):
        self._log_area.configure(state='normal')
        self._log_area.delete('1.0', 'end')
        self._log_area.configure(state='disabled')

    # ─────────────────────────────────────────────────────────────────────────
    # Progreso y ETA
    # ─────────────────────────────────────────────────────────────────────────

    def _set_progress(self, pct: float, eta_msg: str = ''):
        def _do():
            self._pvar.set(min(pct, 100))
            self._lbl_pct.configure(text=f'{int(min(pct, 100))} %')
            if eta_msg:
                self._lbl_eta.configure(text=eta_msg)
        self.root.after(0, _do)

    # ─────────────────────────────────────────────────────────────────────────
    # Log de error en disco
    # ─────────────────────────────────────────────────────────────────────────

    def _escribir_log_error(self, exc: Exception, tb: str, carpeta: str) -> str:
        ts       = datetime.now().strftime('%Y%m%d_%H%M%S')
        log_path = Path(carpeta) / f'CMVA_Error_{ts}.log'
        try:
            with open(log_path, 'w', encoding='utf-8') as f:
                f.write('CMVA Auditoría Pre-Radicación — Registro de Error\n')
                f.write(f'Fecha       : {datetime.now().strftime("%d/%m/%Y %H:%M:%S")}\n')
                f.write(f'Carpeta raíz: {self.carpeta_raiz.get()}\n')
                f.write(f'Tipos doc.  : {", ".join(k for k,v in self.tipos_vars.items() if v.get())}\n')
                f.write(f'Facturas procesadas hasta el error: {self._fac_procesadas}\n')
                f.write(f'\nError: {exc}\n\n')
                f.write('Traceback completo:\n')
                f.write(tb)
        except Exception:
            pass
        return str(log_path)

    # ─────────────────────────────────────────────────────────────────────────
    # Abrir archivo / carpeta
    # ─────────────────────────────────────────────────────────────────────────

    def _abrir(self, path: str):
        try:
            if sys.platform == 'win32':
                os.startfile(path)
            elif sys.platform == 'darwin':
                subprocess.call(['open', path])
            else:
                subprocess.call(['xdg-open', path])
        except Exception as e:
            messagebox.showerror('Error', f'No se pudo abrir:\n{path}\n\n{e}')


# ─────────────────────────────────────────────────────────────────────────────
# Entry point
# ─────────────────────────────────────────────────────────────────────────────

def main():
    root = tk.Tk()
    try:
        ico = Path(__file__).parent / 'assets' / 'cmva.ico'
        if ico.exists():
            root.iconbitmap(str(ico))
    except Exception:
        pass

    style = ttk.Style()
    try:
        style.theme_use('clam')
    except Exception:
        pass
    style.configure('TProgressbar',
                    troughcolor='#30363D', background=C_SUB,
                    darkcolor=C_SUB, lightcolor=C_SUB, thickness=16)

    AuditoriaApp(root)
    root.mainloop()


if __name__ == '__main__':
    main()
