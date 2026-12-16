"""
_ui.py — utilidades seguras para comunicar hilos con la interfaz.

Los hilos de consulta no deben tocar widgets directamente: cuando termina una
consulta la ventana pudo haberse cerrado y Tk lanza TclError o
"main thread is not in main loop". Estas funciones comprueban que el widget
siga vivo y silencian esos errores cuando ya no lo está.
"""
import tkinter


def ui_alive(widget) -> bool:
    """True solo si el widget todavía existe y su intérprete Tcl responde."""
    try:
        return bool(widget.winfo_exists())
    except (tkinter.TclError, RuntimeError, AttributeError):
        return False


def ui_call(widget, fn, *args, **kwargs) -> bool:
    """Ejecuta `fn` en el hilo de la UI, solo si `widget` sigue vivo.

    Se puede llamar desde un hilo secundario. Devuelve True si se programó.
    """
    try:
        if not ui_alive(widget):
            return False
        widget.after(0, lambda: fn(*args, **kwargs))
        return True
    except (tkinter.TclError, RuntimeError, AttributeError):
        return False


def asegurar_root(widget) -> bool:
    """Restaura `tkinter._default_root` si se perdió pero la ventana sigue viva.

    CustomTkinter crea `CTkFont` internamente y `tkinter.font.Font` exige un
    root por defecto. Si otro código lo deja en None, falla con
    "Too early to use font: no default root window". Aquí lo recuperamos a
    partir de la ventana que está abierta.
    """
    try:
        if tkinter._default_root is not None:
            return True
    except AttributeError:
        # Alguien llamó a tkinter.NoDefaultRoot(): no hay root restaurable.
        return False
    try:
        root = widget._root()
        if root is not None and root.winfo_exists():
            tkinter._default_root = root
            return True
    except (tkinter.TclError, RuntimeError, AttributeError):
        pass
    return False
