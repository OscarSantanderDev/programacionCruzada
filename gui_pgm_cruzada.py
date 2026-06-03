import os
import sys
import json
import logging
import threading

from pathlib import Path
from datetime import datetime

import tkinter as tk
from tkinter import ttk, messagebox, scrolledtext

from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler

import procesar_parrillas


# Generar .EXE con PyInstaller:
# pyinstaller --noconfirm --onefile --windowed --icon="icon_TVSA_PGM_C_fix_256.png" --add-data "icon_TVSA_PGM_C_fix_256.png;." --hidden-import watchdog --hidden-import procesar_parrillas gui_pgm_cruzada.py

DEFAULT_CONFIG = {
    "DIRECTORIES_TO_MONITOR": [
        "O:/OneDrive - Corporación Televisa, S.A. de C.V/Projects/Scripts/ParrillasGrabacion/Pruebas/Canal2",
        "O:/OneDrive - Corporación Televisa, S.A. de C.V/Projects/Scripts/ParrillasGrabacion/Pruebas/Canal4",
        "O:/OneDrive - Corporación Televisa, S.A. de C.V/Projects/Scripts/ParrillasGrabacion/Pruebas/Canal5",
        "O:/OneDrive - Corporación Televisa, S.A. de C.V/Projects/Scripts/ParrillasGrabacion/Pruebas/Canal9",
        "O:/OneDrive - Corporación Televisa, S.A. de C.V/Projects/Scripts/ParrillasGrabacion/Pruebas/ViX",
        "O:/OneDrive - Corporación Televisa, S.A. de C.V/Projects/Scripts/ParrillasGrabacion/Pruebas/TUDN"
    ],
    "DIRECTORIO_DESTINO": [
        "O:/OneDrive - Corporación Televisa, S.A. de C.V/Projects/Scripts/ParrillasGrabacion/Pruebas/Parrilla_Cruzada"
    ]
}

CONFIG_FILE = "config.json"

def load_config():
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception as e:
            logger_app.error(f"Error cargando config: {e}")
    else:
        # Si no existe el archivo de configuración, se crea uno con los valores por defecto
        save_config(DEFAULT_CONFIG)
    return DEFAULT_CONFIG.copy()

def save_config(config):
    with open(CONFIG_FILE, 'w', encoding='utf-8') as f:
        json.dump(config, f, indent=4)


config_app = load_config()

logger_app = None


def resource_path(relative_path):
    """
    Obtener la ruta absoluta al recurso, funciona tanto para desarrollo como para PyInstaller.
    PyInstaller crea una carpeta temporal y guarda la ruta en _MEIPASS
    """
    try:
        base_path = sys._MEIPASS
    except Exception:
        base_path = os.path.abspath(".")
    return os.path.join(base_path, relative_path)

    

# --- LOGGER ---
class CustomTextHandler(logging.Handler):
    def __init__(self, text_widget):
        super().__init__()
        self.text_widget = text_widget

    def emit(self, record):
        msg = self.format(record)
        def append():
            self.text_widget.configure(state='normal')
            self.text_widget.insert(tk.END, msg + '\n')
            self.text_widget.see(tk.END)
            self.text_widget.configure(state='disabled')
        # Programar la actualización en el hilo principal
        self.text_widget.after(0, append)

def configurar_logger(text_widget=None, nombre_log="log_tedial_data", directorio_logs="logs"):
    global logger_app
    if not os.path.exists(directorio_logs):
        os.makedirs(directorio_logs)
    
    logger_app = logging.getLogger('log_tedial_data')
    logger_app.setLevel(logging.DEBUG)
    
    if logger_app.handlers:
        logger_app.handlers.clear()
    
    formato = logging.Formatter('%(asctime)s - %(levelname)s - %(message)s', datefmt='%Y-%m-%d %H:%M:%S')
    
    fecha = datetime.now().strftime("%Y%m%d")
    ruta_log = os.path.join(directorio_logs, f"{nombre_log}_{fecha}.log")
    handler_archivo = logging.FileHandler(ruta_log, encoding='utf-8')
    handler_archivo.setLevel(logging.DEBUG)
    handler_archivo.setFormatter(formato)
    logger_app.addHandler(handler_archivo)
    
    handler_consola = logging.StreamHandler()
    handler_consola.setLevel(logging.DEBUG)
    handler_consola.setFormatter(formato)
    logger_app.addHandler(handler_consola)
    
    if text_widget is not None:
        handler_txt = CustomTextHandler(text_widget)
        handler_txt.setLevel(logging.DEBUG)
        handler_txt.setFormatter(formato)
        logger_app.addHandler(handler_txt)

    return logger_app



class NewFileHandler(FileSystemEventHandler):
    def obtener_ultimos_archivos(self, ruta_actual, max_archivos=1, incluir_actual=False):
        """
        Obtiene los últimos archivos modificados de cada directorio configurado,
        excluyendo el archivo actual.
        
        Args:
            ruta_actual: Path del archivo actual a excluir
            max_archivos: Número máximo de archivos a retornar por directorio
            incluir_actual: Si es True, agrega el archivo actual al resultado final
            
        Returns:
            Dict con estructura: {directorio: [lista de Paths de archivos], 'archivo_actual': [ruta_actual]}
        """
        directorios_config = config_app.get('DIRECTORIES_TO_MONITOR', [])
        ultimos_archivos = {}
        
        logger_app.info(f"🔍 Buscando archivos en {len(directorios_config)} directorios configurados...")
        
        try:
            for directorio in directorios_config:
                ruta_dir = Path(directorio)
                
                if not ruta_dir.exists():
                    logger_app.warning(f"❌ Directorio no encontrado: {ruta_dir}")
                    continue
                
                try:
                    # Obtener todos los archivos (no directorios)
                    archivos = [f for f in ruta_dir.iterdir() if f.is_file()]
                    logger_app.info(f"📁 {ruta_dir.name}: {len(archivos)} archivos encontrados")
                    
                    # Filtrar el archivo actual
                    archivos = [f for f in archivos if f != ruta_actual]
                    
                    # Ordenar por fecha de modificación (más recientes primero)
                    archivos_ordenados = sorted(archivos, key=lambda x: x.stat().st_mtime, reverse=True)
                    
                    # Tomar solo los más recientes
                    ultimos_archivos[directorio] = archivos_ordenados[:max_archivos]
                    
                    # if archivos_ordenados[:max_archivos]:
                    #     logger_app.info(f"  ✓ Últimos archivos en {ruta_dir.name}:")
                    #     for archivo in archivos_ordenados[:max_archivos]:
                    #         logger_app.info(f"    → {archivo.name}")
                    
                except Exception as e:
                    logger_app.error(f"❌ Error al procesar directorio {ruta_dir}: {e}")
                    continue

            if incluir_actual and ruta_actual is not None:
                ultimos_archivos['archivo_actual'] = [ruta_actual]
            
            return ultimos_archivos
            
        except Exception as e:
            logger_app.error(f"❌ Error en obtener_ultimos_archivos: {e}")
            return {}

    def on_created(self, event):
        if not event.is_directory:
            logger_app.info("="*150)
            ruta = Path(event.src_path)
            logger_app.info(f"[{threading.current_thread().name}] 📄 Nuevo: {ruta}")
            archivos_recientes = self.obtener_ultimos_archivos(ruta, incluir_actual=True)
            destino = config_app.get('DIRECTORIO_DESTINO', [])
            ruta_destino = destino[0] if destino else '.'
            procesar_parrillas.generar_parrilla_cruzada(archivos_recientes, ruta_destino)

    # def on_modified(self, event):
    #     if not event.is_directory:
    #         logger_app.info("="*150)
    #         ruta = Path(event.src_path)
    #         logger_app.info(f"[{threading.current_thread().name}] 📄 Modificado: {ruta}")
    #         archivos_recientes = self.obtener_ultimos_archivos(ruta, incluir_actual=True)
    #         destino = config_app.get('DIRECTORIO_DESTINO', [])
    #         ruta_destino = destino[0] if destino else '.'
    #         procesar_parrillas.generar_parrilla_cruzada(archivos_recientes, ruta_destino)



# --- UI ---
class ConfigDialog(tk.Toplevel):
    def __init__(self, parent):
        super().__init__(parent)
        self.title("Configuración")
        self.geometry("600x500")
        self.transient(parent)
        self.grab_set()

        self.create_widgets()
        self.load_data()

    def create_widgets(self):
        notebook = ttk.Notebook(self)
        notebook.pack(expand=True, fill='both', padx=10, pady=10)

        # Tab: Directorios a Monitorear
        tab_dirs = ttk.Frame(notebook)
        notebook.add(tab_dirs, text='Directorios a Monitorear')
        self.txt_dirs = scrolledtext.ScrolledText(tab_dirs, wrap=tk.WORD, height=10)
        self.txt_dirs.pack(expand=True, fill='both', padx=5, pady=5)
        ttk.Label(tab_dirs, text="Ingrese un directorio por línea.").pack(pady=2)

        # Tab: Rutas Destino
        tab_dest = ttk.Frame(notebook)
        notebook.add(tab_dest, text='Rutas Destino')
        self.txt_dest = scrolledtext.ScrolledText(tab_dest, wrap=tk.WORD, height=10)
        self.txt_dest.pack(expand=True, fill='both', padx=5, pady=5)
        ttk.Label(tab_dest, text="Ingrese una ruta destino por línea.").pack(pady=2)

        btn_frame = ttk.Frame(self)
        btn_frame.pack(fill='x', padx=10, pady=10)
        ttk.Button(btn_frame, text="Guardar", command=self.save_and_close).pack(side='right', padx=5)
        ttk.Button(btn_frame, text="Cancelar", command=self.destroy).pack(side='right', padx=5)

    def load_data(self):
        # Cargar directorios a monitorear
        dirs = config_app.get('DIRECTORIES_TO_MONITOR', [])
        self.txt_dirs.insert('1.0', '\n'.join(dirs))

        # Cargar rutas destino
        rutas_dest = config_app.get('DIRECTORIO_DESTINO', [])
        self.txt_dest.insert('1.0', '\n'.join(rutas_dest))

    def save_and_close(self):
        global config_app
        
        # Guardar directorios a monitorear
        raw_dirs = self.txt_dirs.get('1.0', tk.END).strip().split('\n')
        dirs = [d.strip() for d in raw_dirs if d.strip()]
        config_app['DIRECTORIES_TO_MONITOR'] = dirs

        # Guardar rutas destino
        raw_rutas = self.txt_dest.get('1.0', tk.END).strip().split('\n')
        rutas = [r.strip() for r in raw_rutas if r.strip()]
        config_app['DIRECTORIO_DESTINO'] = rutas

        save_config(config_app)
        messagebox.showinfo("Guardado", "Configuración guardada exitosamente.")
        self.destroy()


class WatchdogApp(tk.Tk):
    def __init__(self):
        super().__init__()

        self.title("Logs Tedial")
        self.geometry("900x600")

        # Configurar icono del programa
        icon_path = resource_path("icon_TVSA_PGM_C_fix_256.png")

        if os.path.exists(icon_path):
            try:
                icon_image = tk.PhotoImage(file=icon_path)
                # El True define que también aplicará para ventanas adicionales como la Config
                self.iconphoto(True, icon_image) 
            except Exception as e:
                print(f"No se pudo cargar el icono: {e}")

        self.observers = []
        self.is_running = False

        # Sobrescribir evento de cerrar ventana ('X')
        self.protocol("WM_DELETE_WINDOW", self.on_closing_window)

        self.create_menu()
        self.create_widgets()

        # Configurar logger conectado a la consola Text de Tkinter
        configurar_logger(text_widget=self.console_text)
        logger_app.info("🚀 Aplicación iniciada. Configuraciones cargadas.")


    def create_menu(self):
        menubar = tk.Menu(self)
        self.config(menu=menubar)

        menu_opciones = tk.Menu(menubar, tearoff=0)
        menubar.add_cascade(label="Opciones", menu=menu_opciones)
        menu_opciones.add_command(label="Configuración...", command=self.open_config)
        menu_opciones.add_separator()
        menu_opciones.add_command(label="Ocultar a segundo plano", command=self.hide_window)
        menu_opciones.add_separator()
        menu_opciones.add_command(label="Salir de la aplicación", command=self.force_exit)

    
    def create_widgets(self):
        frame_top = ttk.Frame(self)
        frame_top.pack(fill='x', padx=10, pady=10)

        self.btn_start = ttk.Button(frame_top, text="▶ Iniciar Watchdog", command=self.start_watchdogs)
        self.btn_start.pack(side='left', padx=5)

        self.btn_stop = ttk.Button(frame_top, text="⏹ Detener Watchdog", command=self.stop_watchdogs, state=tk.DISABLED)
        self.btn_stop.pack(side='left', padx=5)

        self.lbl_status = ttk.Label(frame_top, text="Estado: Detenido", foreground='red', font=('Arial', 10, 'bold'))
        self.lbl_status.pack(side='right', padx=10)

        frame_console = ttk.LabelFrame(self, text="Consola de Logs")
        frame_console.pack(expand=True, fill='both', padx=10, pady=10)

        # ScrolledText config
        self.console_text = scrolledtext.ScrolledText(frame_console, wrap=tk.WORD, state='disabled', bg='black', fg='white', font=('Consolas', 9))
        self.console_text.pack(expand=True, fill='both', padx=5, pady=5)

    def open_config(self):
        if self.is_running:
            messagebox.showwarning("Atención", "Por favor, detenga el watchdog antes de modificar la configuración.")
            return
        ConfigDialog(self)

    def start_watchdogs(self):
        if self.is_running:
            return

        directorios = config_app.get('DIRECTORIES_TO_MONITOR', [])
        if not directorios:
            messagebox.showerror("Error", "No hay directorios configurados.")
            return

        self.observers = []
        for d in directorios:
            if not os.path.exists(d):
                logger_app.warning(f"Directorio inexistente, se intentará crear: {d}")
                try:
                    os.makedirs(d)
                except Exception as e:
                    logger_app.error(f"Error al crear {d}: {e}")
                    continue

            observer = Observer()
            event_handler = NewFileHandler()
            # observer.schedule(event_handler, d, recursive=True)
            observer.schedule(event_handler, d, recursive=False)  # Cambiado a False para monitorear solo el directorio raíz
            observer.start()
            self.observers.append(observer)
            logger_app.info(f"📂 Monitor iniciado en: {d}")

        if self.observers:
            self.is_running = True
            self.btn_start.config(state=tk.DISABLED)
            self.btn_stop.config(state=tk.NORMAL)
            self.lbl_status.config(text="Estado: En Ejecución", foreground='green')
        else:
            logger_app.error("❌ No se pudo iniciar ningún monitor.")

    def stop_watchdogs(self):
        if not self.is_running:
            return

        logger_app.info("Deteniendo monitores...")
        for observer in self.observers:
            if observer.is_alive():
                observer.stop()
        for observer in self.observers:
            observer.join()
            
        self.observers.clear()
        
        self.is_running = False
        self.btn_start.config(state=tk.NORMAL)
        self.btn_stop.config(state=tk.DISABLED)
        self.lbl_status.config(text="Estado: Detenido", foreground='red')
        logger_app.info("Monitoreo finalizado.")

    def on_closing_window(self):
        if self.is_running:
            logger_app.info("Minimizando aplicación. La ejecución en segundo plano continua.")
            messagebox.showinfo("Aplicación en 2do Plano", "La aplicación seguirá monitoreando.\n\nPara cerrarla completamente, vuelva a abrirla y use:\nOpciones -> Salir de la aplicación.")
        self.iconify()

    def hide_window(self):
        logger_app.info("Ocultando la ventana...")
        self.iconify()

    def force_exit(self):
        msg = "¿Está seguro de querer cerrar la aplicación?"
        if self.is_running:
            msg += "\nEsto detendrá automáticamente los monitores en curso."
        
        if messagebox.askyesno("Confirmar Salida", msg):
            logger_app.info("Cerrando la aplicación por completo...")
            self.stop_watchdogs()
            self.destroy()

if __name__ == "__main__":
    app = WatchdogApp()
    app.mainloop()