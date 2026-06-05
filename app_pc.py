import os
import sys
import json
import io
import contextlib
from pathlib import Path
from datetime import datetime
from flask import Flask, render_template, jsonify, request, send_from_directory
from werkzeug.utils import secure_filename
from waitress import serve

import procesar_parrillas

app = Flask(__name__)

# Configuración por defecto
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
UPLOAD_FOLDER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "CargadosManualmente")
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

def load_config():
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception as e:
            print(f"Error cargando config: {e}")
    return DEFAULT_CONFIG.copy()

def get_human_readable_size(size_in_bytes):
    for unit in ['B', 'KB', 'MB', 'GB']:
        if size_in_bytes < 1024.0:
            return f"{size_in_bytes:.1f} {unit}"
        size_in_bytes /= 1024.0
    return f"{size_in_bytes:.1f} GB"

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/api/config', methods=['GET'])
def get_config():
    config = load_config()
    return jsonify(config)

@app.route('/api/listar', methods=['GET'])
def listar_archivos():
    config = load_config()
    directories = config.get("DIRECTORIES_TO_MONITOR", [])
    max_archivos = 1  # Por defecto 1 como en gui_pgm_cruzada.py
    
    archivos_recientes = []
    files_to_process = []
    
    for directory in directories:
        dir_path = Path(directory)
        if not dir_path.exists():
            print(f"Directorio no encontrado: {directory}")
            continue
            
        try:
            # Encontrar archivos válidos
            files = [f for f in dir_path.iterdir() if f.is_file() and f.suffix.lower() in ['.csv', '.xls', '.xlsx']]

            if not files:
                continue

            # Ordenar por fecha de modificación descendente
            files_sorted = sorted(files, key=lambda x: x.stat().st_mtime, reverse=True)

            if 'ViX' in directory or 'TUDN' in directory:
                files_to_process = files_sorted[:max_archivos]
            else:
                #Ordenar por fecha de modificación descendente y tomar solo la fecha (sin hora) para cada archivo
                max_date = max(datetime.fromtimestamp(f.stat().st_mtime).date() for f in files)

                for f in files:
                    fecha_archivo = datetime.fromtimestamp(f.stat().st_mtime).date()
                    if fecha_archivo == max_date:
                        files_to_process.append(f)
            
            # print(f"Archivos encontrados en {directory}: {[f.name for f in files_to_process]}")
            
            # Tomar el más reciente
            # for f in files_sorted[:max_archivos]:
            for f in files_to_process:
                stat_info = f.stat()
                archivos_recientes.append({
                    "name": f.name,
                    "path": str(f.resolve()),
                    "folder": str(dir_path.name),
                    "size": get_human_readable_size(stat_info.st_size),
                    "mtime": datetime.fromtimestamp(stat_info.st_mtime).strftime('%Y-%m-%d %H:%M:%S'),
                    "type": "monitored"
                })
        except Exception as e:
            print(f"Error al listar directorio {directory}: {e}")
            
    return jsonify({"success": True, "files": archivos_recientes})

@app.route('/api/cargar', methods=['POST'])
def cargar_archivos():
    if 'files[]' not in request.files:
        return jsonify({"success": False, "error": "No se subieron archivos."}), 400
        
    uploaded_files = request.files.getlist('files[]')
    archivos_guardados = []
    
    for f in uploaded_files:
        if f.filename == '':
            continue
            
        if f and f.filename.lower().endswith(('.csv', '.xls', '.xlsx')):
            filename = secure_filename(f.filename)
            # Agregar timestamp al nombre para evitar colisiones
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            base_name, ext = os.path.splitext(filename)
            new_filename = f"{base_name}_{timestamp}{ext}"
            file_path = os.path.join(UPLOAD_FOLDER, new_filename)
            
            try:
                f.save(file_path)
                stat_info = os.stat(file_path)
                archivos_guardados.append({
                    "name": filename,  # Nombre original para mostrar en interfaz
                    "path": str(Path(file_path).resolve()),
                    "folder": "Carga Manual",
                    "size": get_human_readable_size(stat_info.st_size),
                    "mtime": datetime.fromtimestamp(stat_info.st_mtime).strftime('%Y-%m-%d %H:%M:%S'),
                    "type": "manual"
                })
            except Exception as e:
                return jsonify({"success": False, "error": f"Error al guardar el archivo {filename}: {str(e)}"}), 500
                
    return jsonify({"success": True, "files": archivos_guardados})

@app.route('/api/generar', methods=['POST'])
def generar_reporte():
    data = request.json
    if not data or 'files' not in data or not data['files']:
        return jsonify({"success": False, "error": "No hay archivos en la lista para procesar."}), 400
        
    config = load_config()
    destinos = config.get("DIRECTORIO_DESTINO", [])
    ruta_destino = destinos[0] if destinos else os.path.join(os.path.dirname(os.path.abspath(__file__)), "Resultado")
    os.makedirs(ruta_destino, exist_ok=True)
    
    # Construir el dict de archivos requerido por procesar_parrillas.generar_parrilla_cruzada
    # { 'lista_general': [Path(...), Path(...)] }
    # Ya que la función procesa todos los archivos dentro de cada lista en archivos.values()
    file_paths = [Path(f['path']) for f in data['files']]
    archivos_dict = {
        "seleccionados": file_paths
    }
    
    # Capturar la salida estándar de la ejecución de la función para mostrar en la consola web
    stdout_buffer = io.StringIO()
    error_msg = None
    
    try:
        with contextlib.redirect_stdout(stdout_buffer):
            # Imprimir inicio del proceso
            print(f"[{datetime.now().strftime('%H:%M:%S')}] Iniciando procesamiento de {len(file_paths)} archivos...")
            for fp in file_paths:
                print(f" - {fp.name} ({fp.parent.name})")
            
            procesar_parrillas.generar_parrilla_cruzada(archivos_dict, ruta_destino)
            print(f"[{datetime.now().strftime('%H:%M:%S')}] Reporte generado con éxito en: {ruta_destino}")
            
            # Mover archivos procesados a carpeta Historico
            # print(f"[{datetime.now().strftime('%H:%M:%S')}] Moviendo archivos procesados a carpeta 'Historico'...")
            # import shutil
            # for fp in file_paths:
            #     if fp.exists():
            #         try:
            #             dest_dir = fp.parent / "Historico"
            #             dest_dir.mkdir(exist_ok=True)
            #             dest_file = dest_dir / fp.name
                        
            #             # Si el archivo destino ya existe, agregamos un sufijo de tiempo para no sobreescribir
            #             if dest_file.exists():
            #                 base, ext = os.path.splitext(fp.name)
            #                 timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            #                 dest_file = dest_dir / f"{base}_{timestamp}{ext}"
                            
            #             shutil.move(str(fp), str(dest_file))
            #             print(f" → [Mover] '{fp.name}' movido con éxito a '{dest_dir.name}/{dest_file.name}'")
            #         except Exception as ex:
            #             print(f" → [Mover ERROR] No se pudo mover '{fp.name}': {ex}")
            #     else:
            #         print(f" → [Mover AVISO] El archivo '{fp.name}' ya no existe en la ruta original o ya fue movido.")
            
        success = True
    except Exception as e:
        success = False
        error_msg = str(e)
        import traceback
        traceback.print_exc(file=stdout_buffer)
        
    logs = stdout_buffer.getvalue()
    
    # Encontrar el archivo de reporte recién creado
    import glob
    reportes = glob.glob(os.path.join(ruta_destino, "parrilla_cruzada_*.xlsx"))
    filename_generado = None
    if reportes and success:
        # Ordenar por fecha de modificación descendente
        reportes_ordenados = sorted(reportes, key=os.path.getmtime, reverse=True)
        filename_generado = os.path.basename(reportes_ordenados[0])
    
    return jsonify({
        "success": success,
        "logs": logs,
        "error": error_msg,
        "destination": ruta_destino,
        "filename": filename_generado
    })

@app.route('/api/download/<path:filename>', methods=['GET'])
def descargar_reporte(filename):
    config = load_config()
    destinos = config.get("DIRECTORIO_DESTINO", [])
    ruta_destino = destinos[0] if destinos else os.path.join(os.path.dirname(os.path.abspath(__file__)), "Resultado")
    filename_seguro = secure_filename(filename)
    return send_from_directory(ruta_destino, filename_seguro, as_attachment=True)

if __name__ == '__main__':
    # app.run(debug=True, port=5000)
    serve(app, host='0.0.0.0', port=7028)