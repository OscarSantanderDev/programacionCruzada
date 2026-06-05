import os
import re
import shutil
import pandas as pd

from datetime import datetime, timedelta, time 
from pathlib import Path

# --- FUNCIONES DE APOYO ---

def translate_day(day_eng):
    days = {
        'Monday': 'Lunes', 'Tuesday': 'Martes', 'Wednesday': 'Miércoles',
        'Thursday': 'Jueves', 'Friday': 'Viernes', 'Saturday': 'Sábado', 'Sunday': 'Domingo'
    }
    return days.get(str(day_eng).strip().capitalize(), day_eng)

def round_to_15min(time_obj):
    # Aseguramos que trabajamos con un objeto que tiene hour y minute
    minutes = time_obj.hour * 60 + time_obj.minute
    rounded_minutes = int((minutes + 7.5) // 15) * 15
    
    if rounded_minutes >= 1440: return "00:00"
        
    new_hour = rounded_minutes // 60
    new_min = rounded_minutes % 60
    return f"{new_hour:02d}:{new_min:02d}"

def asegurar_time_obj(val):
    if isinstance(val, datetime): return val.time()
    if isinstance(val, time): return val
    if isinstance(val, str):
        for fmt in ("%H:%M:%S", "%H:%M"):
            try: return datetime.strptime(val.strip(), fmt).time()
            except: continue
    return None

# --- PROCESADOR ---
def procesar_parrilla_vix(file_path):
    try:
        # 1. Leer con header=1 (donde están los nombres reales)
        df_raw = pd.read_excel(file_path, sheet_name=0, header=1)
        
        # 2. LIMPIEZA AGRESIVA DE COLUMNAS
        # Eliminamos espacios, saltos de línea (\n) y pasamos a minúsculas
        df_raw.columns = df_raw.columns.str.replace(r'\n', ' ', regex=True).str.strip().str.lower()
        
        # 3. FILTRADO POR GEOGATING (Solo MX)
        if 'geogating' in df_raw.columns:
            # Filtramos que contenga MX y que NO sea nulo
            df_raw = df_raw[df_raw['geogating'].astype(str).str.contains('MX', case=False, na=False)]
        
        # 4. MAPEADO DE COLUMNAS (Ajustado a los nombres del Excel)
        # Usamos nombres en minúsculas porque ya limpiamos las columnas arriba
        col_fecha = 'date'
        col_inicio = 'slates start'
        col_fin = 'broadcast time ends (et)'
        col_dia = 'day'
        
        # Verificación de seguridad
        if col_fecha not in df_raw.columns or col_inicio not in df_raw.columns:
            print(f"   -> ERROR: Columnas no encontradas. Columnas en el Excel: {list(df_raw.columns)}")
            return pd.DataFrame()

        # 5. ELIMINAR FILAS VACÍAS EN COLUMNAS CLAVE
        df_raw = df_raw.dropna(subset=[col_fecha, col_inicio])
        
        resultados = []
        dt_base = datetime(2000, 1, 1) 

        for _, row in df_raw.iterrows():
            try:
                t_ini_raw = asegurar_time_obj(row[col_inicio])
                t_fin_raw = asegurar_time_obj(row[col_fin])
                
                if t_ini_raw is None or t_fin_raw is None: continue

                # Ajuste -2h (ET a Local)
                dt_ini = datetime.combine(dt_base, t_ini_raw) - timedelta(hours=2)
                dt_fin = datetime.combine(dt_base, t_fin_raw) - timedelta(hours=2)
                
                h_ini_f = round_to_15min(dt_ini)
                h_fin_f = round_to_15min(dt_fin)

                # --- LÓGICA DE DÍA FIN ---
                dia_inicio = translate_day(row.get(col_dia, ''))
                dia_fin = dia_inicio
                
                # Si la hora de fin es numéricamente menor a la de inicio, 
                # significa que cruzó la medianoche.
                if dt_fin < dt_ini:
                    # Obtenemos el nombre del día siguiente
                    fecha_obj = pd.to_datetime(row[col_fecha])
                    fecha_sig_dia = fecha_obj + timedelta(days=1)
                    dia_fin = translate_day(fecha_sig_dia.strftime('%A'))
                # -------------------------
                
                # Procesar Fecha
                fecha_val = row[col_fecha]
                if isinstance(fecha_val, datetime):
                    fecha_str = fecha_val.strftime("%Y-%m-%d")
                else:
                    fecha_dt = pd.to_datetime(fecha_val, errors='coerce')
                    if pd.isnat(fecha_dt): continue
                    fecha_str = fecha_dt.strftime("%Y-%m-%d")
                
                # Construir nombre del programa
                league = str(row.get('league', '')).replace('nan', '').strip()
                home = str(row.get('home team', '')).replace('nan', '').strip()
                visitor = str(row.get('visitor team', '')).replace('nan', '').strip()
                event = str(row.get('event type', '')).replace('nan', '').strip()
                slate_start_mx = dt_ini.strftime("%H:%M")

                nombre_prog = f"{league} {home} vs {visitor} ({event}) Slate: {slate_start_mx}"
                nombre_prog = re.sub(r'\s{2,}', ' ', nombre_prog).strip()

                resultados.append({
                    'Fuente': 'ViX',
                    'Fecha': fecha_str,
                    'Programa': nombre_prog,
                    'Día Inicio': translate_day(row.get('day', '')),
                    'Hora Inicio': h_ini_f,
                    'Día Fin': dia_fin, # Nueva columna
                    'Hora Fin': h_fin_f
                })
            except Exception as e:
                print(f"      [Advertencia] Error al procesar fila en ViX: {e}")
                continue
                
        return pd.DataFrame(resultados)
    except Exception as e:
        print(f"Error crítico en ViX: {e}")
        return pd.DataFrame()

def obtener_mes_num(nombre_mes):
    meses = {
        'enero': 1, 'febrero': 2, 'marzo': 3, 'abril': 4, 'mayo': 5, 'junio': 6,
        'julio': 7, 'agosto': 8, 'septiembre': 9, 'octubre': 10, 'noviembre': 11, 'diciembre': 12
    }
    return meses.get(nombre_mes.lower(), 1)

def procesar_parrilla_abierta(file_path, keywords):

    file_name = os.path.basename(file_path)
    fuente = file_name.split('-')[0].strip()

    try:
        # 1. Obtener Mes y Año base del título
        raw_df = pd.read_excel(file_path, header=None)
        mes_actual = 1
        anio_actual = 2026
        
        for r in range(10):
            fila_texto = " ".join(raw_df.iloc[r].astype(str))
            # print(f"Revisando fila {r} para fecha: '{fila_texto}'")
            # Regex más flexible para capturar el mes que acompaña al año
            match = re.search(r'([a-zA-Záéíóúñ]+)\s+de\s+(\d{4})', fila_texto, re.IGNORECASE)
            # print(f"fila {r}  -> Resultado regex: {match.groups() if match else 'No match'}")
            if match:
                nombre_mes_final = match.group(1)
                anio_actual = int(match.group(2))
                mes_actual = obtener_mes_num(nombre_mes_final) # Probablemente "mayo" (5)

                # --- AJUSTE PARA RANGOS DE FECHA ---
                # Si el título dice "del 27... al 3 de mayo", el mes de inicio debe ser Abril (4)
                if " al " in fila_texto.lower():
                    dia_ini_match = re.search(r'del\s+(\d+)', fila_texto.lower())
                    dia_fin_match = re.search(r'al\s+(\d+)', fila_texto.lower())
                    if dia_ini_match and dia_fin_match:
                        dia_inicio_rango = int(dia_ini_match.group(1))
                        dia_fin_rango = int(dia_fin_match.group(1))
                        # Solo decrementar si el día final es menor (cambio de mes)
                        if dia_inicio_rango > dia_fin_rango:
                            mes_actual -= 1
                            if mes_actual == 0:
                                mes_actual = 12
                                anio_actual -= 1
                break

        file_path = str(file_path)
        # 2. Carga y Normalización de Horas
        df = pd.read_excel(file_path, skiprows=7) if not file_path.endswith('.csv') else pd.read_csv(file_path, skiprows=7)
        df.rename(columns={df.columns[0]: 'Hora'}, inplace=True)
        
        current_hour = "00"
        indices_validos = []
        horas_normalizadas = []
        for idx, row in df.iterrows():
            val = str(row['Hora']).strip()
            if ":" in val:
                if len(val) > 3:
                    current_hour = val.split(':')[0]
                    horas_normalizadas.append(val)
                    indices_validos.append(idx)
                elif val.startswith(':'):
                    horas_normalizadas.append(f"{current_hour}{val}")
                    indices_validos.append(idx)

        df_limpio = df.loc[indices_validos].copy()
        df_limpio['Hora'] = horas_normalizadas
        df_limpio = df_limpio.reset_index(drop=True)

        # 3. Procesamiento de Días con tu lógica de bloques (while j)
        resultados = []
        dias_cols = [c for c in df_limpio.columns if any(d in str(c) for d in ['Lunes', 'Martes', 'Miércoles', 'Miercoles', 'Jueves', 'Viernes', 'Sábado', 'Sabado', 'Domingo'])]
        
        ultimo_dia_visto = -1

        for col in dias_cols:
            # Extraer fecha y validar cambio de mes
            num_dia_match = re.search(r'(\d+)', str(col))
            nombre_dia_limpio = re.sub(r'\d+', '', str(col)).strip().capitalize()
            if not num_dia_match: continue
            
            dia_num = int(num_dia_match.group(1))
            if ultimo_dia_visto != -1 and dia_num < ultimo_dia_visto:
                mes_actual += 1
                if mes_actual > 12:
                    mes_actual = 1
                    anio_actual += 1
            ultimo_dia_visto = dia_num
            # print(f"Procesando columna '{col}' -> Día: {nombre_dia_limpio}, Fecha base: {anio_actual}-{mes_actual:02d}-{dia_num:02d}")
            fecha_base_obj = datetime(anio_actual, mes_actual, dia_num)
            
            # --- TU LÓGICA DE BLOQUES REINSTAURADA ---
            i = 0
            while i < len(df_limpio):
                programa_raw = str(df_limpio.iloc[i][col]).replace('\n', ' ').strip()
                
                # Si encontramos contenido y coincide con keywords
                if programa_raw not in ['nan', '', 'None', '0'] and any(k.upper() in programa_raw.upper() for k in keywords):
                    
                    hora_inicio_str = df_limpio.iloc[i]['Hora']
                    t_inicio = datetime.strptime(hora_inicio_str, "%H:%M")
                    
                    # Buscamos el final del bloque (mientras las celdas de abajo estén vacías)
                    j = i + 1
                    while j < len(df_limpio) and str(df_limpio.iloc[j][col]).strip() in ['nan', '', 'None', '0']:
                        j += 1
                    
                    # Calculamos Hora Fin (último bloque encontrado + 15 min)
                    hora_ultimo_bloque = df_limpio.iloc[j-1]['Hora']
                    t_ultimo = datetime.strptime(hora_ultimo_bloque, "%H:%M")
                    t_fin = t_ultimo + timedelta(minutes=15)
                    
                    hora_fin_str = t_fin.strftime("%H:%M")
                    
                    # Limpieza de nombre de programa con Regex
                    nombre_limpio = re.sub(r'\s{2,}', ' ', programa_raw).strip()
                    
                    # Lógica de Día Fin y Fecha Fin
                    dia_fin = nombre_dia_limpio
                    fecha_fin_obj = fecha_base_obj
                    
                    if (t_fin.hour == 0 and t_fin.minute == 0) or (t_fin < t_inicio):
                        dia_fin = f"{nombre_dia_limpio} (Sig. Día)"
                        fecha_fin_obj = fecha_base_obj + timedelta(days=1)

                    resultados.append({
                        'Fuente': fuente,
                        'Fecha': fecha_base_obj.strftime("%Y-%m-%d"),
                        'Programa': nombre_limpio,
                        'Día Inicio': nombre_dia_limpio,
                        'Hora Inicio': hora_inicio_str,
                        # 'Fecha Fin': fecha_fin_obj.strftime("%Y-%m-%d"),
                        'Día Fin': dia_fin,
                        'Hora Fin': hora_fin_str
                    })
                    
                    i = j  # Saltamos hasta el inicio del siguiente programa
                else:
                    i += 1
        # print(resultados)
        return pd.DataFrame(resultados)

    except Exception as e:
        print(f"Error: {e}")
        return pd.DataFrame()


def procesar_parrilla_tudn(file_path):
    file_name = os.path.basename(file_path)
    # print(f"Procesando archivo: {file_name}")
    fuente = file_name.split('-')[0].strip()
    fuente = "TUDN MX"
    resultados = []

    try:
        with pd.ExcelFile(file_path) as xls:
            # Filtrar solo las hojas que son TUDN MEX
            hojas_validas = [s for s in xls.sheet_names if "TUDN MEX" in s.upper()]
            # print(f"  Hojas encontradas: {hojas_validas}")
            for nombre_hoja in hojas_validas:
                # print(f"   -> Procesando hoja: {nombre_hoja}")
                # Cargamos la hoja completa sin headers para mapearla nosotros
                df = pd.read_excel(xls, sheet_name=nombre_hoja, header=None)
                
                # 1. LOCALIZAR COORDENADAS
                col_mex = None
                mapa_dias = {}
                mapa_fechas = {} # <-- Nuevo: Para guardar la fecha de cada columna
                fila_inicio_datos = 0

                # Buscamos en las primeras 20 filas las palabras clave
                for r in range(min(20, len(df))):
                    fila_raw = df.iloc[r]
                    fila_lista = [str(val).strip().upper() for val in df.iloc[r]]
                    # print(f"     Revisando fila {r}: {fila_lista}")
                    if 'MEX' in fila_lista and col_mex is None:
                        # print(f"     -> Columna 'MEX' encontrada en índice: {fila_lista.index('MEX')}")
                        # print(f"     -> Datos: {fila_lista}")
                        col_mex = fila_lista.index('MEX')
                        fila_inicio_datos = r + 1
                        
                        # --- EXTRAER FECHAS DE ESTA FILA ---
                        # Recorremos cada celda de la fila donde encontraste 'MEX'
                        for i, valor in enumerate(fila_raw):
                            val_str = str(valor).strip()
                            
                            # Si el valor parece una fecha (contiene '-' o es objeto datetime)
                            if '-' in val_str or isinstance(valor, (datetime, pd.Timestamp)):
                                if isinstance(valor, (datetime, pd.Timestamp)):
                                    fecha_limpia = valor.strftime("%Y-%m-%d")
                                else:
                                    # Extrae solo la parte de la fecha si viene como "2026-04-20 00:00:00"
                                    fecha_limpia = val_str.split()[0] 
                                
                                mapa_fechas[i] = fecha_limpia
                    
                    dias_semana = ['LUNES', 'MARTES', 'MIÉRCOLES', 'MIERCOLES', 'JUEVES', 'VIERNES', 'SÁBADO', 'SABADO', 'DOMINGO']
                    for i, celda in enumerate(fila_lista):
                        for d in dias_semana:
                            if d in celda and i not in mapa_dias.values():
                                mapa_dias[d] = i
                                

                if col_mex is None:
                    continue

                # 2. PROCESAR BLOQUES
                for nombre_dia, col_idx in mapa_dias.items():
                    r = fila_inicio_datos
                    fecha_del_programa = mapa_fechas.get(col_idx, "Sin Fecha")

                    while r < len(df):
                        contenido = str(df.iloc[r, col_idx]).replace('\n', ' ').strip()
                        # print(f"     Revisando fila {r}, día {nombre_dia}: '{contenido}'")
                        # FILTRO: Que contenga "VIVO"
                        if "VIVO" in contenido.upper():
                            # print(f"      [VIVO] Programa encontrado: '{contenido}' en fila {r} ({nombre_dia})")
                            contenido = re.sub(r'\s{2,}', ' ', contenido.replace('\n', ' ')).strip()
                            # 1. Obtener y Limpiar Hora de Inicio
                            # print(f"         Hora cruda en columna 'MEX': {r} / {col_mex}")
                            val_ini = df.iloc[r, col_mex]
                            h_ini_str = str(val_ini).strip()
                            if isinstance(val_ini, datetime):
                                h_ini_str = val_ini.strftime("%H:%M:%S")
                            elif len(h_ini_str) > 8: # Por si viene con fecha: "2026-04-20 14:00:00"
                                h_ini_str = h_ini_str.split()[-1]
                            # print(f"         Hora de inicio: {h_ini_str}")
                            # 2. Buscar hasta dónde llega el programa
                            fin_bloque = r + 1
                            while fin_bloque < len(df):
                                sig_cont = str(df.iloc[fin_bloque, col_idx]).strip().upper()
                                # Si la celda siguiente no tiene texto nuevo, el programa sigue
                                if sig_cont in ['NAN', '', 'NONE', '0', '0.0', 'N/A']:
                                    fin_bloque += 1
                                else:
                                    break

                            # 3. Calcular Hora Fin (Última celda + 30 min)
                            try:
                                # print(f"         Última fila del bloque: {fin_bloque - 1} / {col_mex}")
                                val_ult = df.iloc[fin_bloque - 2, col_mex]
                                
                                # Convertir a objeto datetime para sumar los 30 min
                                if isinstance(val_ult, datetime):
                                    t_ult = val_ult
                                else:
                                    # Limpiar el string para que solo quede HH:MM:SS
                                    s_ult = str(val_ult).strip().split()[-1]
                                    # print(f"         Última hora en bloque (raw): '{s_ult}'")
                                    # Intentar varios formatos por si faltan los segundos
                                    for fmt in ("%H:%M:%S", "%H:%M"):
                                        try:
                                            t_ult = datetime.strptime(s_ult, fmt)
                                            break
                                        except ValueError:
                                            continue
                                
                                t_fin = t_ult + timedelta(minutes=30)
                                h_fin_str = t_fin.strftime("%H:%M:%S")
                                # print(f"         Última hora válida en bloque: {s_ult} -> Hora de fin calculada: {h_fin_str}")
                                # 4. Lógica de Día Fin
                                dia_fin = nombre_dia.capitalize()
                                # Si la hora de fin es medianoche o menor a la de inicio en el mismo bloque
                                if t_fin.hour == 0 and t_fin.minute == 0:
                                    dia_fin = f"{dia_fin} (Sig. Día)"
                                elif t_fin.time() < t_ult.time(): # Cruce de medianoche ej. 23:45 -> 00:15
                                    dia_fin = f"{dia_fin} (Sig. Día)"
                                # print(f"         Hora de fin: {h_fin_str} (Día fin: {dia_fin})")
                                resultados.append({
                                    'Fuente': fuente,
                                    # 'Hoja': nombre_hoja,
                                    'Fecha': fecha_del_programa,
                                    'Programa': contenido,
                                    'Día Inicio': nombre_dia.capitalize(),
                                    'Hora Inicio': h_ini_str,
                                    'Día Fin': dia_fin,
                                    'Hora Fin': h_fin_str
                                })
                            except Exception as e:
                                print(f"[!!!!] Error en fila {r} ({nombre_dia}): No se pudo calcular fin. {e}")
                            
                            r = fin_bloque
                        else:
                            r += 1
                            
        return pd.DataFrame(resultados)

    except Exception as e:
        print(f"Error crítico al procesar {file_name}: {e}")
        return pd.DataFrame()


def generar_excel_por_fechas(df_final, ruta_salida):
    df_final['Fecha'] = pd.to_datetime(df_final['Fecha'])
    df_final = df_final.sort_values(by=['Fecha', 'Hora Inicio'])
    
    fuentes_ordenadas = ['Las estrellas', 'N+ FORO', 'Canal 5', 'NU9VE', 'TUDN', 'ViX']
    
    horarios_maestros = []
    inicio_dia = datetime.strptime("00:00", "%H:%M")
    for i in range(96):
        horarios_maestros.append((inicio_dia + timedelta(minutes=15*i)).strftime("%H:%M"))

    with pd.ExcelWriter(ruta_salida, engine='xlsxwriter') as writer:
        workbook = writer.book
        
        # --- DEFINICIÓN DE FORMATOS ---
        fmt_header = workbook.add_format({'bold': True, 'align': 'center', 'valign': 'vcenter', 'bg_color': '#4472C4', 'font_color': 'white', 'border': 1})
        fmt_header_datos = workbook.add_format({'bold': True, 'align': 'center', 'valign': 'vcenter', 'bg_color': '#FF9900', 'font_color': 'white', 'border': 1})
        fmt_hora_evento = workbook.add_format({'bg_color': '#FFFF00', 'align': 'center', 'border': 1, 'bold': True})
        fmt_programa = workbook.add_format({'align': 'center', 'valign': 'vcenter', 'text_wrap': True, 'border': 1, 'bg_color': '#D9EAD3'})
        fmt_vacio = workbook.add_format({'left': 1, 'right': 1, 'top': 0, 'bottom': 0})
        fmt_hora_gris = workbook.add_format({'bg_color': '#EFEFEF', 'align': 'center', 'border': 1})
        fmt_hora_blanco = workbook.add_format({'bg_color': '#FFFFFF', 'align': 'center', 'border': 1})

        for fecha, grupo_fecha in df_final.groupby('Fecha'):
            # nombre_dia = translate_day(fecha.strftime('%A'))
            # nombre_hoja = f"{nombre_dia} {fecha.day}"

            # Obtenemos las traducciones y las ponemos en Mayúsculas y 3 letras
            mes_abr = fecha.strftime('%b').upper()[:3]
            # Usamos tu función translate_day para obtener el nombre en español antes de recortar
            dia_nombre_es = translate_day(fecha.strftime('%A')).upper()[:3]
            dia_num = fecha.strftime('%d')

            # Unimos todo con el formato MAY-LUN-01
            nombre_hoja = f"{mes_abr}-{dia_nombre_es}-{dia_num}"
            
            # 1. Crear el dataframe de trabajo en memoria
            hoja_df = pd.DataFrame({'Horario': horarios_maestros})
            
            columnas_por_fuente = {}
            for fuente in fuentes_ordenadas:
                columnas_por_fuente[fuente] = [fuente]
                hoja_df[fuente] = ""
                # CORRECCIÓN: Buscamos si el nombre de la fuente CONTIENE el nombre del canal deseado
                mask_fuente = grupo_fecha['Fuente'].str.contains(fuente, case=False, na=False)
                programas_canal = grupo_fecha[mask_fuente]
                
                for _, prog in programas_canal.iterrows():
                    # Aseguramos que existan datos antes de procesar
                    if pd.isna(prog['Hora Inicio']) or pd.isna(prog['Hora Fin']):
                        continue
                        
                    h_ini, h_fin = str(prog['Hora Inicio'])[:5], str(prog['Hora Fin'])[:5]
                    mask_horario = (hoja_df['Horario'] >= h_ini) & (hoja_df['Horario'] < h_fin)
                    if h_fin == "00:00": mask_horario = (hoja_df['Horario'] >= h_ini)
                    
                    # --- LÓGICA DE COLUMNAS DINÁMICAS PARA TRANSLAPES ---
                    col_asignada = None
                    for col_cand in columnas_por_fuente[fuente]:
                        if (hoja_df.loc[mask_horario, col_cand] == "").all():
                            col_asignada = col_cand
                            break
                            
                    # Si todas las columnas existentes están ocupadas en ese horario, creamos una nueva
                    if col_asignada is None:
                        nueva_col = f"{fuente} {len(columnas_por_fuente[fuente]) + 1}"
                        columnas_por_fuente[fuente].append(nueva_col)
                        hoja_df[nueva_col] = ""
                        col_asignada = nueva_col
                    
                    hoja_df.loc[mask_horario, col_asignada] = prog['Programa']

            # 2. CREAR HOJA VACÍA (Sin usar to_excel para los datos)
            worksheet = workbook.add_worksheet(nombre_hoja)
            worksheet.freeze_panes(1, 1)

            # 3. ESCRIBIR ENCABEZADOS MANUALLY
            for col_idx, col_name in enumerate(hoja_df.columns):
                # Decidir si la cabecera es naranja o azul
                if col_name != 'Horario' and (hoja_df[col_name] != "").any():
                    estilo = fmt_header_datos
                else:
                    estilo = fmt_header
                worksheet.write(0, col_idx, col_name, estilo)

            # 4. ESCRIBIR COLUMNA DE HORARIOS
            for r_idx in range(len(horarios_maestros)):
                tiene_evento = (hoja_df.iloc[r_idx, 1:] != "").any()
                if tiene_evento:
                    fmt = fmt_hora_evento
                else:
                    fmt = fmt_hora_gris if r_idx % 2 == 0 else fmt_hora_blanco
                worksheet.write(r_idx + 1, 0, horarios_maestros[r_idx], fmt)

            # 5. ESCRIBIR DATOS DE CANALES (Lógica de Merge)
            for col_idx, col_name in enumerate(hoja_df.columns[1:], start=1):
                lista_datos = hoja_df[col_name].tolist()
                fila_idx = 0
                while fila_idx < len(lista_datos):
                    valor_actual = lista_datos[fila_idx]
                    
                    if valor_actual == "" or pd.isna(valor_actual):
                        worksheet.write(fila_idx + 1, col_idx, "", fmt_vacio)
                        fila_idx += 1
                    else:
                        inicio_merge = fila_idx
                        while (fila_idx < len(lista_datos) and lista_datos[fila_idx] == valor_actual):
                            fila_idx += 1
                        fin_merge = fila_idx - 1
                        
                        if fin_merge > inicio_merge:
                            worksheet.merge_range(inicio_merge + 1, col_idx, fin_merge + 1, col_idx, 
                                                 valor_actual, fmt_programa)
                        else:
                            worksheet.write(inicio_merge + 1, col_idx, valor_actual, fmt_programa)

            # Ajustar anchos
            worksheet.set_column(0, 0, 12)
            worksheet.set_column(1, len(hoja_df.columns) - 1, 30)


def ejecutar_pipeline():
    # --- CONFIGURACIÓN ---
    folder_input = './Origen'  # Carpeta donde dejas los archivos
    folder_processed = './Procesados'    # Carpeta donde se moverán al terminar

    palabras_clave = ["LIGA MX", "LA LIGA", "BOX TELEVISA", "F1", "F1 GRAN PREMIO", "PARTIDO AMISTOSO"]

    archivo_salida = './Resultado/parrilla_cruzada.xlsx'
    
    archivos_abierta = ('Canal 5', 'Las estrellas', 'NU9VE', 'N+ FORO')  # Prefijos para identificar archivos de Parrilla Abierta

    Path(folder_processed).mkdir(parents=True, exist_ok=True)
    Path(folder_input).mkdir(parents=True, exist_ok=True)

    archivos = [f for f in os.listdir(folder_input) if f.endswith(('.csv', '.xls', '.xlsx'))]
    all_data = []

    for archivo in archivos:

        path = os.path.join(folder_input, archivo)
        df_res = pd.DataFrame()
        print(f"Procesando archivo: {archivo}")
        if archivo.startswith(archivos_abierta):
            df_res = procesar_parrilla_abierta(path, palabras_clave)
            # if 'FORO' in archivo:
            #     df_res = procesar_parrilla_abierta(path, palabras_clave)
            # else:
            #     palabras_clave.append("VIVO")
            #     df_res = procesar_parrilla_abierta(path, palabras_clave)
        elif archivo.startswith('TUDN'):
            df_res = procesar_parrilla_tudn(path)
        elif 'ViX' in archivo:
            df_res = procesar_parrilla_vix(path)
        else:
            print(f"[Aviso] Formato de archivo no reconocido, ignorando.")
            continue
            
        if not df_res.empty:
            all_data.append(df_res)
            print(f"[Éxito] {len(df_res)} programas en VIVO encontrados.")
        else:
            print("[!!!!] No se encontraron coincidencias.")
            
        # Mover archivo
        # try:
        #     shutil.move(path, os.path.join(folder_processed, archivo))
        # except:
        #     print(f"[Error] No se pudo mover {archivo}. Comprueba que no esté abierto.")

    if all_data:
        # df_final = pd.concat(all_data).to_excel(archivo_salida, index=False)
        df_final = pd.concat(all_data)
        # df_final.to_excel(archivo_salida, index=False)
        # print(df_final)
        generar_excel_por_fechas(df_final, archivo_salida)
        print(f"=== PROCESO TERMINADO: Archivo '{archivo_salida}' generado ===")
    else:
        print("No se encontraron coincidencias.")

# if __name__ == "__main__":
#     ejecutar_pipeline()

def generar_parrilla_cruzada(archivos: dict, ruta_salida: str):
    
    palabras_clave = ["LIGA MX", "LA LIGA", "BOX TELEVISA", "F1", "F1 GRAN PREMIO", "PARTIDO AMISTOSO", "COPA MUNDIAL", "FIFA", 'FUTBOL', 'LA JUGADA']    
    archivos_abierta = ('Canal 5', 'Las estrellas', 'NU9VE', 'N+ FORO')

    all_data = []

    for archivos in archivos.values():
        for archivo in archivos:
            print(f"Archivo: {archivo}")

            df_res = pd.DataFrame()
            print(f"Procesando archivo: {archivo}")
            
            if archivo.name.startswith(archivos_abierta):
                df_res = procesar_parrilla_abierta(archivo, palabras_clave)
            # if 'FORO' in archivo:
            #     df_res = procesar_parrilla_abierta(path, palabras_clave)
            # else:
            #     palabras_clave.append("VIVO")
            #     df_res = procesar_parrilla_abierta(path, palabras_clave)
            elif archivo.name.startswith('TUDN'):
                df_res = procesar_parrilla_tudn(archivo)
            elif 'ViX' in archivo.name:
                df_res = procesar_parrilla_vix(archivo)
            else:
                print(f"[Aviso] Formato de archivo no reconocido, ignorando.")
                continue
            
            if not df_res.empty:
                all_data.append(df_res)
                print(f"[Éxito] {len(df_res)} programas en VIVO encontrados.")
            else:
                print("[!!!!] No se encontraron coincidencias.")
            
            # Mover archivo
            # try:
            #     shutil.move(path, os.path.join(folder_processed, archivo))
            # except:
            #     print(f"[Error] No se pudo mover {archivo}. Comprueba que no esté abierto.")

    if all_data:
        # df_final = pd.concat(all_data).to_excel(archivo_salida, index=False)
        df_final = pd.concat(all_data)
        # df_final.to_excel(archivo_salida, index=False)
        # print(df_final)
        nombre_archivo = f"parrilla_cruzada_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"
        ruta_reporte = os.path.join(ruta_salida, nombre_archivo)
        generar_excel_por_fechas(df_final, ruta_reporte)
        print(f"=== PROCESO TERMINADO: Archivo '{nombre_archivo}' generado ===")
    else:
        print("No se encontraron coincidencias.")

    