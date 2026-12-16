"""
bodega_panel.py — Panel del rol BODEGUERO de MAX LIMP.

El bodeguero maneja solo el inventario físico:
  - ver y buscar productos (con aviso de stock bajo)
  - registrar productos nuevos
  - reponer stock (SUMA unidades) o ajustarlo (fija el total tras un conteo)
No puede cambiar precios, dar de baja productos, ver pedidos ni usuarios.
"""
import os
import threading
import customtkinter as ctk
from PIL import Image
from sesion import Sesion
from base_de_datos.queries import (
    listar_productos, insertar_producto, actualizar_stock, sumar_stock,
)
from visualizaciones._ui import ui_alive, ui_call
from visualizaciones.dashboard import (
    C_BG, C_SURFACE, C_CARD, C_BORDER, C_ACCENT, C_ACCENT2, C_GREEN, C_RED,
    C_ORANGE, C_TEXT, C_MUTED, C_ROW_ALT,
    FONT_TITLE, FONT_HEAD, FONT_BODY, FONT_SMALL, LOGO_ICON_PATH,
    parse_entero, parse_decimal,
)

STOCK_BAJO = 5
REFRESH_MS = 120_000
C_SELECT = "#1d4d38"


class VentanaBodeguero(ctk.CTk):

    def __init__(self):
        super().__init__()
        ctk.set_appearance_mode("dark")
        sesion = Sesion.obtener()
        self.title(f"MAX LIMP  ·  Bodega  —  {sesion.nombre}")
        self.geometry("1000x680")
        self.configure(fg_color=C_BG)
        # main.py lee este atributo para saber si vuelve al login o sale.
        self.cerrar_sesion = False
        self._seleccion = None      # dict del producto elegido en la tabla
        self._filas = {}            # id -> lista de labels de la fila
        self._construir_interfaz()
        self._cargar_productos()
        self.after(REFRESH_MS, self._refresh_periodico)

    # ── INTERFAZ ──────────────────────────────────────────────────────────────

    def _construir_interfaz(self):
        header = ctk.CTkFrame(self, fg_color=C_SURFACE, corner_radius=0, height=62)
        header.pack(fill="x")
        header.pack_propagate(False)

        if os.path.exists(LOGO_ICON_PATH):
            self._logo_img = ctk.CTkImage(Image.open(LOGO_ICON_PATH), size=(36, 36))
            ctk.CTkLabel(header, image=self._logo_img, text="").pack(side="left", padx=(18, 10), pady=13)
        ctk.CTkLabel(header, text="MAX LIMP", font=FONT_TITLE, text_color=C_TEXT).pack(side="left")
        ctk.CTkLabel(header, text=" / Bodega", font=FONT_BODY, text_color=C_MUTED).pack(side="left", pady=4)

        ctk.CTkButton(header, text="⏻  Cerrar sesión", width=140, height=34,
                      fg_color=C_RED, hover_color="#b91c1c", font=FONT_SMALL,
                      corner_radius=8, command=self._cerrar_sesion).pack(side="right", padx=18, pady=14)
        ctk.CTkLabel(header, text=f"👤 {Sesion.obtener().nombre}", font=FONT_SMALL,
                     text_color=C_MUTED).pack(side="right", padx=10)

        cuerpo = ctk.CTkFrame(self, fg_color="transparent")
        cuerpo.pack(fill="both", expand=True, padx=20, pady=12)

        acc = ctk.CTkFrame(cuerpo, fg_color=C_CARD, corner_radius=10,
                           border_width=1, border_color=C_BORDER)
        acc.pack(fill="x", pady=(0, 8), ipady=6)

        self.entry_buscar = ctk.CTkEntry(acc, placeholder_text="🔍  Buscar producto...",
                                         width=220, height=32, corner_radius=8,
                                         fg_color=C_SURFACE, border_color=C_BORDER, font=FONT_SMALL)
        self.entry_buscar.pack(side="left", padx=(12, 4), pady=8)
        self.entry_buscar.bind("<Return>", lambda e: self._buscar())
        ctk.CTkButton(acc, text="Buscar", width=80, height=32, corner_radius=8,
                      fg_color=C_ACCENT, hover_color="#0d9668", font=FONT_SMALL,
                      command=self._buscar).pack(side="left", padx=4)
        ctk.CTkButton(acc, text="Ver todo", width=80, height=32, corner_radius=8,
                      fg_color=C_SURFACE, hover_color=C_BORDER, font=FONT_SMALL,
                      command=self._cargar_productos).pack(side="left", padx=4)

        ctk.CTkButton(acc, text="➕ Nuevo", width=100, height=32, corner_radius=8,
                      fg_color=C_GREEN, hover_color="#0d9668", font=FONT_SMALL,
                      command=self._nuevo_producto).pack(side="right", padx=4)
        ctk.CTkButton(acc, text="🧮 Ajustar", width=100, height=32, corner_radius=8,
                      fg_color=C_ORANGE, hover_color="#d97706", font=FONT_SMALL,
                      command=self._ajustar_stock).pack(side="right", padx=4)
        ctk.CTkButton(acc, text="📦 Reponer (+)", width=120, height=32, corner_radius=8,
                      fg_color=C_ACCENT2, hover_color="#2563eb", font=FONT_SMALL,
                      command=self._reponer_stock).pack(side="right", padx=4)

        self.lbl_estado = ctk.CTkLabel(cuerpo, text="", text_color=C_MUTED, font=FONT_SMALL)
        self.lbl_estado.pack(anchor="w")

        self.banner = ctk.CTkFrame(cuerpo, fg_color="#3b1515", corner_radius=8,
                                   border_width=1, border_color=C_RED)
        self.lbl_banner = ctk.CTkLabel(self.banner, text="", font=FONT_SMALL, text_color="#fca5a5")
        self.lbl_banner.pack(side="left", padx=12, pady=6)

        self.lbl_sel = ctk.CTkLabel(cuerpo, text="Haz clic en un producto para seleccionarlo.",
                                    text_color=C_MUTED, font=FONT_SMALL)
        self.lbl_sel.pack(anchor="w", pady=(2, 0))

        self.tabla = ctk.CTkScrollableFrame(cuerpo, fg_color=C_CARD, corner_radius=12,
                                            border_width=1, border_color=C_BORDER)
        self.tabla.pack(fill="both", expand=True, pady=(4, 0))
        self.cols = {"ID": 45, "Nombre": 280, "Categoría": 150, "Stock": 70}
        self._encabezado()

    def _encabezado(self):
        for w in self.tabla.winfo_children():
            w.destroy()
        for i, (enc, ancho) in enumerate(self.cols.items()):
            ctk.CTkLabel(self.tabla, text=enc, font=FONT_SMALL, width=ancho,
                         anchor="w", text_color=C_MUTED).grid(row=0, column=i, padx=5, pady=7)

    # ── CARGA ─────────────────────────────────────────────────────────────────

    def _cargar_productos(self):
        self._lanzar_carga(None, "⏳ Cargando productos...")

    def _buscar(self):
        self._lanzar_carga(self.entry_buscar.get().strip() or None, "⏳ Buscando...")

    def _lanzar_carga(self, filtro, mensaje):
        self.lbl_estado.configure(text=mensaje, text_color=C_MUTED)
        threading.Thread(target=self._cargar_bg, args=(filtro,), daemon=True).start()

    def _cargar_bg(self, filtro):
        try:
            productos = list(listar_productos(filtro=filtro, solo_activos=True))
            ui_call(self, self._render, productos)
        except Exception as e:
            ui_call(self, self.lbl_estado.configure,
                    text=f"❌ Error al cargar productos: {e}", text_color=C_RED)

    def _refresh_periodico(self):
        if self.winfo_exists():
            self._buscar() if self.entry_buscar.get().strip() else self._cargar_productos()
            self.after(REFRESH_MS, self._refresh_periodico)

    def _render(self, productos):
        if not ui_alive(self.tabla):
            return
        self.lbl_estado.configure(text="", text_color=C_MUTED)
        self._encabezado()
        self._filas = {}
        id_sel = self._seleccion["id"] if self._seleccion else None
        self._seleccion = None

        bajos = [p for p in productos if p["stock"] < STOCK_BAJO]
        if bajos:
            nombres = ", ".join(f"{p['nombre']} ({p['stock']})" for p in bajos[:4])
            extra = f" y {len(bajos) - 4} más" if len(bajos) > 4 else ""
            self.lbl_banner.configure(text=f"⚠️  Stock bajo: {nombres}{extra}")
            self.banner.pack(fill="x", pady=(0, 4), before=self.lbl_sel)
        else:
            self.banner.pack_forget()

        if not productos:
            ctk.CTkLabel(self.tabla, text="Sin productos.", text_color=C_MUTED).grid(
                row=1, column=0, columnspan=4, pady=20)
            self._actualizar_seleccion_label()
            return

        anchos = list(self.cols.values())
        for fila, p in enumerate(productos, start=1):
            color = C_ROW_ALT if fila % 2 == 0 else "transparent"
            vals = [str(p["id"]), p["nombre"], p["categoria"], str(p["stock"])]
            labels = []
            for col, val in enumerate(vals):
                txt_color = C_RED if (col == 3 and p["stock"] < STOCK_BAJO) else C_TEXT
                lbl = ctk.CTkLabel(self.tabla, text=val, width=anchos[col], anchor="w",
                                   fg_color=color, font=FONT_SMALL, text_color=txt_color,
                                   wraplength=270 if col == 1 else 0)
                lbl.grid(row=fila, column=col, padx=5, pady=3)
                lbl.bind("<Button-1>", lambda e, prod=p: self._seleccionar(prod))
                labels.append((lbl, color))
            self._filas[p["id"]] = labels
            if p["id"] == id_sel:
                self._seleccionar(p)

    # ── SELECCIÓN ─────────────────────────────────────────────────────────────

    def _seleccionar(self, prod):
        if self._seleccion and self._seleccion["id"] in self._filas:
            for lbl, color in self._filas[self._seleccion["id"]]:
                lbl.configure(fg_color=color)
        self._seleccion = prod
        for lbl, _ in self._filas.get(prod["id"], []):
            lbl.configure(fg_color=C_SELECT)
        self._actualizar_seleccion_label()

    def _actualizar_seleccion_label(self):
        if self._seleccion:
            p = self._seleccion
            self.lbl_sel.configure(
                text=f"Seleccionado: #{p['id']} {p['nombre']}  ·  stock actual {p['stock']}",
                text_color=C_ACCENT)
        else:
            self.lbl_sel.configure(text="Haz clic en un producto para seleccionarlo.",
                                   text_color=C_MUTED)

    # ── POPUPS ────────────────────────────────────────────────────────────────

    def _popup(self, titulo, w, h):
        v = ctk.CTkToplevel(self)
        v.title(titulo)
        v.geometry(f"{w}x{h}")
        v.configure(fg_color=C_SURFACE)
        v.after(100, v.grab_set)
        ctk.CTkLabel(v, text=titulo, font=FONT_HEAD, text_color=C_TEXT).pack(pady=(18, 10))
        return v

    def _requiere_seleccion(self) -> bool:
        if self._seleccion:
            return True
        self.lbl_sel.configure(text="⚠️ Primero haz clic en un producto de la tabla.",
                               text_color=C_ORANGE)
        return False

    def _popup_stock(self, titulo, etiqueta, ayuda, color, hover, accion):
        if not self._requiere_seleccion():
            return
        p = self._seleccion
        v = self._popup(titulo, 400, 270)
        ctk.CTkLabel(v, text=f"#{p['id']}  {p['nombre']}  (stock actual: {p['stock']})",
                     font=FONT_SMALL, text_color=C_MUTED, wraplength=340).pack(padx=30)
        ctk.CTkLabel(v, text=etiqueta, font=FONT_SMALL, text_color=C_MUTED).pack(anchor="w", padx=30, pady=(12, 0))
        e = ctk.CTkEntry(v, width=340, height=34, corner_radius=8,
                         fg_color=C_CARD, border_color=C_BORDER, font=FONT_BODY)
        e.pack(pady=(0, 4))
        e.focus()
        ctk.CTkLabel(v, text=ayuda, font=("Trebuchet MS", 10), text_color=C_MUTED).pack()
        lbl = ctk.CTkLabel(v, text="", text_color=C_RED, font=FONT_SMALL)
        lbl.pack()

        def guardar():
            try:
                cantidad = parse_entero(e.get(), "La cantidad")
                accion(p["id"], cantidad)
                v.destroy()
                self._cargar_productos()
            except ValueError as err:
                lbl.configure(text=f"Error: {err}")
            except Exception as err:
                lbl.configure(text=f"Error: {err}")

        e.bind("<Return>", lambda ev: guardar())
        ctk.CTkButton(v, text="Guardar", width=340, height=36, corner_radius=8,
                      fg_color=color, hover_color=hover, font=FONT_BODY,
                      command=guardar).pack(pady=8)

    def _reponer_stock(self):
        self._popup_stock("📦  Reponer stock", "Unidades que ingresan:",
                          "Se SUMAN al stock actual.",
                          C_ACCENT2, "#2563eb", sumar_stock)

    def _ajustar_stock(self):
        self._popup_stock("🧮  Ajustar stock (conteo)", "Stock real contado:",
                          "Se FIJA el total; no se suma al actual.",
                          C_ORANGE, "#d97706", actualizar_stock)

    def _nuevo_producto(self):
        v = self._popup("➕  Nuevo Producto", 400, 500)
        campos = {}
        for campo, ph in [("Nombre", ""), ("Categoría", ""), ("Descripción", "Opcional"),
                          ("Precio", "0.00"), ("Stock inicial", "0")]:
            ctk.CTkLabel(v, text=campo + ":", font=FONT_SMALL, text_color=C_MUTED).pack(anchor="w", padx=30)
            e = ctk.CTkEntry(v, width=340, height=32, corner_radius=8, fg_color=C_CARD,
                             border_color=C_BORDER, font=FONT_BODY, placeholder_text=ph)
            e.pack(pady=(0, 6))
            campos[campo] = e
        ctk.CTkLabel(v, text="El precio lo puede cambiar después el administrador.",
                     font=("Trebuchet MS", 10), text_color=C_MUTED).pack()
        lbl = ctk.CTkLabel(v, text="", text_color=C_RED, font=FONT_SMALL)
        lbl.pack()

        def guardar():
            try:
                precio_txt = campos["Precio"].get().strip() or "0"
                stock_txt = campos["Stock inicial"].get().strip() or "0"
                insertar_producto({
                    "nombre": campos["Nombre"].get(),
                    "categoria": campos["Categoría"].get(),
                    "descripcion": campos["Descripción"].get(),
                    "precio": parse_decimal(precio_txt, "El precio"),
                    "stock": parse_entero(stock_txt, "El stock inicial"),
                    "imagen_url": "",
                })
                v.destroy()
                self._cargar_productos()
            except Exception as err:
                lbl.configure(text=f"Error: {err}")

        ctk.CTkButton(v, text="Guardar", width=340, height=38, corner_radius=8,
                      fg_color=C_GREEN, hover_color="#0d9668", font=FONT_BODY,
                      command=guardar).pack(pady=10)

    # ── SESIÓN ────────────────────────────────────────────────────────────────

    def _cerrar_sesion(self):
        Sesion.cerrar()
        self.cerrar_sesion = True
        # main.py destruye esta ventana y vuelve a abrir el login.
        self.quit()


if __name__ == "__main__":
    VentanaBodeguero().mainloop()
