"""
main.py — Punto de entrada principal de MAX LIMP (panel de inventario y pedidos)
Ejecutar con:  python main.py
"""
import sys
import os
import threading
import traceback
from datetime import datetime

# aseguramos que los imports funcionen desde cualquier directorio
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

RUTA_LOG_ERRORES = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "maxlimp_errores.log"
)


def _escribir_log(contexto: str, detalle: str):
    try:
        with open(RUTA_LOG_ERRORES, "a", encoding="utf-8") as f:
            f.write(f"\n[{datetime.now():%Y-%m-%d %H:%M:%S}] {contexto}\n{detalle}")
    except Exception:
        pass


def _registrar_error(contexto: str):
    """Guarda errores no controlados en un log (pythonw no tiene consola)."""
    _escribir_log(contexto, traceback.format_exc())


def _activar_log_de_hilos():
    """Los errores de hilos secundarios no tumban Tk, pero sin consola se perdían."""
    def _hook(args):
        try:
            detalle = "".join(traceback.format_exception(
                args.exc_type, args.exc_value, args.exc_traceback
            ))
            _escribir_log(f"Error en hilo {args.thread.name if args.thread else '?'}", detalle)
        except Exception:
            pass
    threading.excepthook = _hook


def _mostrar_ventana(ventana):
    """
    Trae la ventana al frente al crearse.

    Al cerrar sesión se crea de nuevo el login; si otra aplicación está encima
    (navegador, editor, etc.) la ventana podía quedar oculta detrás y parecer
    que la app se cerró. Se sube temporalmente a primer plano y se enfoca.
    """
    def _traer():
        try:
            if not ventana.winfo_exists():
                return
            ventana.deiconify()
            ventana.lift()
            ventana.attributes("-topmost", True)
            ventana.focus_force()

            def _soltar():
                try:
                    if ventana.winfo_exists():
                        ventana.attributes("-topmost", False)
                except Exception:
                    pass

            ventana.after(400, _soltar)
        except Exception:
            pass

    try:
        ventana.after(60, _traer)
    except Exception:
        pass


def _destruir(ventana):
    """
    Cierra una ventana sin romper el bucle principal.

    Antes de destruirla se cancelan los callbacks `after` pendientes. Si no se
    hace, Tcl los intenta ejecutar sobre una ventana ya destruida y escribe en
    la consola cosas como `invalid command name "...check_dpi_scaling"`.

    La cancelación se hace directo con Tcl (`after cancel`) y NO con
    `Misc.after_cancel()` de Python 3.14: ese método borra el comando Tcl del
    callback, y si el callback pertenece a un widget hijo (p. ej. la animación
    de clic de un `CTkButton`) el `destroy()` del hijo falla con "can't delete
    Tcl command". Entonces `Tk.destroy()` no termina, `tkinter._default_root`
    queda apuntando a la ventana vieja y la siguiente ventana falla con
    `image "pyimageN" doesn't exist`.
    """
    import tkinter
    try:
        if not ventana.winfo_exists():
            return
        try:
            pendientes = ventana.tk.call("after", "info")
            if isinstance(pendientes, str):
                pendientes = ventana.tk.splitlist(pendientes)
            for after_id in pendientes:
                try:
                    ventana.tk.call("after", "cancel", after_id)
                except Exception:
                    pass
        except Exception:
            pass
        try:
            ventana.destroy()
        except Exception:
            _registrar_error("Error al cerrar una ventana de la aplicación")
            raise
    except Exception:
        pass
    finally:
        try:
            # Tk.destroy() limpia el global; si el cierre falló a medias no
            # debe quedar apuntando a una ventana muerta.
            if tkinter._default_root is ventana and not ventana.winfo_exists():
                tkinter._default_root = None
        except Exception:
            pass


def main():
    """
    Bucle principal de la aplicación.

    Cada ventana corre su propio mainloop de forma SECUENCIAL: cuando una
    termina (login, panel o cierre de sesión), mainloop devuelve el control y
    recién ahí se crea la siguiente. Antes se llamaba a `Ventana().mainloop()`
    desde dentro del callback de otra ventana, lo que anidaba mainloops y
    provocaba `TclError: main thread is not in main loop` al cerrar la app.
    """
    from login import LoginApp

    _activar_log_de_hilos()

    while True:
        try:
            login = LoginApp()
        except Exception:
            _registrar_error("No se pudo crear la ventana de inicio de sesión")
            break
        _mostrar_ventana(login)
        try:
            login.mainloop()
        except Exception:
            _registrar_error("Error en el bucle de la ventana de inicio de sesión")
        rol = getattr(login, "siguiente_rol", None)
        _destruir(login)

        if not rol:
            break  # el usuario cerró la ventana de login

        try:
            if rol == "admin":
                from visualizaciones.dashboard import VentanaAdmin
                ventana = VentanaAdmin()
            elif rol == "bodeguero":
                from visualizaciones.bodega_panel import VentanaBodeguero
                ventana = VentanaBodeguero()
            else:
                from visualizaciones.pedidos_panel import VentanaVendedor
                ventana = VentanaVendedor()
        except Exception:
            # Si el panel falla al abrir, siempre volvemos al login en vez de
            # cerrar la app en silencio (con pythonw no se veía el traceback).
            _registrar_error(f"No se pudo abrir el panel para el rol {rol!r}")
            continue

        _mostrar_ventana(ventana)
        try:
            ventana.mainloop()
        except Exception:
            _registrar_error("Error en el bucle del panel")
        cerrar_sesion = getattr(ventana, "cerrar_sesion", False)
        _destruir(ventana)

        if not cerrar_sesion:
            # El usuario cerró la ventana del panel con la X: se sale del
            # programa y se limpia la sesión en memoria por higiene.
            try:
                from sesion import Sesion
                Sesion.cerrar()
            except Exception:
                pass
            break  # el usuario cerró la ventana del panel


if __name__ == "__main__":
    main()
