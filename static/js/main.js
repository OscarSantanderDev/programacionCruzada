// Frontend Controller - Parrilla Cruzada Dashboard

document.addEventListener('DOMContentLoaded', () => {
    // State management
    let filesList = []; // Array of files currently listed: { name, path, folder, size, mtime, type }

    // DOM Elements
    const statusIndicator = document.getElementById('status-indicator');
    const statusLbl = document.getElementById('status-lbl');
    const monitoredDirs = document.getElementById('monitored-dirs');
    const destinationDir = document.getElementById('destination-dir');
    const btnList = document.getElementById('btn-list');
    const btnUploadTrigger = document.getElementById('btn-upload-trigger');
    const fileUploader = document.getElementById('file-uploader');
    const btnGenerate = document.getElementById('btn-generate');
    const filesListBody = document.getElementById('files-list-body');
    const fileCount = document.getElementById('file-count');
    const consoleLogs = document.getElementById('console-logs');
    const btnClearConsole = document.getElementById('btn-clear-console');
    const btnClearList = document.getElementById('btn-clear-list');
    const btnThemeToggle = document.getElementById('btn-theme-toggle');
    const themeTogglePath = document.getElementById('theme-toggle-path');

    // Init App
    initTheme();
    loadConfiguration();

    // Event Listeners
    btnList.addEventListener('click', listMonitoredFiles);
    btnUploadTrigger.addEventListener('click', () => fileUploader.click());
    fileUploader.addEventListener('change', uploadFilesManually);
    btnGenerate.addEventListener('click', generateCrossGrid);
    btnClearConsole.addEventListener('click', clearConsole);
    btnClearList.addEventListener('click', clearFilesList);
    if (btnThemeToggle) {
        btnThemeToggle.addEventListener('click', toggleTheme);
    }

    // Load folders configuration from backend
    async function loadConfiguration() {
        try {
            const response = await fetch('/api/config');
            const data = await response.json();
            
            // Render monitored directories
            monitoredDirs.innerHTML = '';
            if (data.DIRECTORIES_TO_MONITOR && data.DIRECTORIES_TO_MONITOR.length > 0) {
                data.DIRECTORIES_TO_MONITOR.forEach(dir => {
                    const li = document.createElement('li');
                    li.textContent = dir;
                    monitoredDirs.appendChild(li);
                });
            } else {
                monitoredDirs.innerHTML = '<li class="info">Ningún directorio configurado</li>';
            }

            // Render destination directory
            if (data.DIRECTORIO_DESTINO && data.DIRECTORIO_DESTINO.length > 0) {
                destinationDir.textContent = data.DIRECTORIO_DESTINO[0];
            } else {
                destinationDir.textContent = 'Predeterminado (./Resultado)';
            }
            log('Configuración cargada exitosamente.', 'info');
        } catch (error) {
            console.error('Error cargando config:', error);
            log('Error al conectar con la API de configuración.', 'error');
            showToast('Error cargando configuración inicial', 'error');
        }
    }

    // List monitored files (Button 1)
    async function listMonitoredFiles() {
        setWorkingState(true, 'Buscando archivos...');
        log('Iniciando escaneo de directorios monitoreados...', 'system');
        
        try {
            const response = await fetch('/api/listar');
            const data = await response.json();
            
            if (data.success) {
                // Filtrar archivos monitoreados antiguos y conservar los manuales
                filesList = filesList.filter(f => f.type !== 'monitored');
                
                // Agregar los nuevos archivos monitoreados
                if (data.files && data.files.length > 0) {
                    data.files.forEach(newFile => {
                        // Evitar duplicados por ruta
                        if (!filesList.some(f => f.path === newFile.path)) {
                            filesList.push(newFile);
                        }
                    });
                    log(`Escaneo completado. Se encontraron ${data.files.length} archivos recientes.`, 'success');
                    showToast(`Se listaron ${data.files.length} archivos de carpetas`, 'success');
                } else {
                    log('No se encontraron archivos válidos (.xlsx, .xls, .csv) en los directorios monitoreados.', 'info');
                    showToast('No se encontraron archivos en carpetas', 'info');
                }
                
                renderTable();
            } else {
                log(`Error al listar archivos: ${data.error}`, 'error');
                showToast('Error al listar archivos', 'error');
            }
        } catch (error) {
            console.error('Error listing files:', error);
            log('Error de red al listar archivos.', 'error');
            showToast('Error de comunicación con el servidor', 'error');
        } finally {
            setWorkingState(false);
        }
    }

    // Upload files manually (Button 3)
    async function uploadFilesManually(event) {
        const files = event.target.files;
        if (files.length === 0) return;

        setWorkingState(true, 'Subiendo archivos...');
        log(`Iniciando subida manual de ${files.length} archivos...`, 'system');

        const formData = new FormData();
        for (let i = 0; i < files.length; i++) {
            formData.append('files[]', files[i]);
        }

        try {
            const response = await fetch('/api/cargar', {
                method: 'POST',
                body: formData
            });
            const data = await response.json();

            if (data.success) {
                // Agregar archivos subidos al listado en memoria
                data.files.forEach(uploadedFile => {
                    if (!filesList.some(f => f.path === uploadedFile.path)) {
                        filesList.push(uploadedFile);
                    }
                });
                log(`Subida manual exitosa. Se agregaron ${data.files.length} archivos.`, 'success');
                showToast(`Se cargaron ${data.files.length} archivos manualmente`, 'success');
                renderTable();
            } else {
                log(`Error al cargar archivos: ${data.error}`, 'error');
                showToast(data.error || 'Error al subir archivos', 'error');
            }
        } catch (error) {
            console.error('Error uploading files:', error);
            log('Error de red al subir archivos manualmente.', 'error');
            showToast('Error al conectar con el servidor', 'error');
        } finally {
            fileUploader.value = ''; // Reset input
            setWorkingState(false);
        }
    }

    // Generate Cross Grid (Button 2)
    async function generateCrossGrid() {
        if (filesList.length === 0) {
            showToast('Debe haber al menos un archivo listado', 'error');
            return;
        }

        setWorkingState(true, 'Procesando...');
        log('Generando reporte de parrilla cruzada...', 'system');

        try {
            const response = await fetch('/api/generar', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json'
                },
                body: JSON.stringify({ files: filesList })
            });
            const data = await response.json();

            // Append backend printed output to local console
            if (data.logs) {
                appendRawLogs(data.logs);
            }

            if (data.success) {
                log('=== PROCESAMIENTO COMPLETADO EXITOSAMENTE ===', 'success');
                log(`Ubicación de destino: ${data.destination}`, 'info');
                
                // Si el backend nos retornó un nombre de archivo, mostramos el link de descarga y disparamos la descarga
                if (data.filename) {
                    log(`<a href="/api/download/${data.filename}" class="download-log-link" download style="color: var(--success); font-weight: bold; text-decoration: underline; display: inline-flex; align-items: center; gap: 4px;">📥 Haz clic aquí para descargar el reporte: ${data.filename}</a>`, 'success', true);
                    
                    // Descargar automáticamente
                    const downloadLink = document.createElement('a');
                    downloadLink.href = `/api/download/${data.filename}`;
                    downloadLink.download = data.filename;
                    document.body.appendChild(downloadLink);
                    downloadLink.click();
                    document.body.removeChild(downloadLink);
                    
                    showToast('Reporte generado y descargado automáticamente', 'success');
                } else {
                    showToast('Reporte generado exitosamente', 'success');
                }
                
                // Vaciar la lista localmente ya que los archivos han sido movidos a Histórico en el servidor
                filesList = [];
                renderTable();
            } else {
                log(`Error crítico durante el procesamiento: ${data.error}`, 'error');
                showToast('Error al generar la parrilla cruzada', 'error');
            }
        } catch (error) {
            console.error('Error generating report:', error);
            log('Error de red al generar el reporte.', 'error');
            showToast('Error de comunicación con el servidor', 'error');
        } finally {
            setWorkingState(false);
        }
    }

    // Render files array to table view
    function renderTable() {
        filesListBody.innerHTML = '';
        
        if (filesList.length === 0) {
            filesListBody.innerHTML = `
                <tr class="empty-state">
                    <td colspan="5">
                        <div class="empty-state-content">
                            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5">
                                <path d="M9 13h6m-3-3v6m-9 1V4a2 2 0 012-2h6l2 2h7a2 2 0 012 2v10a2 2 0 01-2 2H5a2 2 0 01-2-2z"/>
                            </svg>
                            <p>No hay archivos listados. Haz clic en <strong>Listar Archivos</strong> o <strong>Cargar Manualmente</strong> para comenzar.</p>
                        </div>
                    </td>
                </tr>
            `;
            fileCount.textContent = '0 archivos';
            btnGenerate.disabled = true;
            btnClearList.disabled = true;
            return;
        }

        filesList.forEach((file, index) => {
            const tr = document.createElement('tr');
            
            // Badge type
            const badgeClass = file.type === 'monitored' ? 'badge-monitored' : 'badge-manual';
            const badgeText = file.type === 'monitored' ? `📁 Monitoreado (${file.folder})` : '☁ Carga Manual';
            
            tr.innerHTML = `
                <td style="font-weight: 500;">${file.name}</td>
                <td><span class="badge ${badgeClass}" title="${file.path}">${badgeText}</span></td>
                <td style="color: var(--text-secondary);">${file.size}</td>
                <td style="color: var(--text-secondary); font-family: var(--font-mono); font-size: 0.8rem;">${file.mtime}</td>
                <td>
                    <button class="btn-delete" data-index="${index}" title="Remover de la lista">
                        <svg class="delete-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                            <path d="M19 7l-.867 12.142A2 2 0 0116.138 21H7.862a2 2 0 01-1.995-1.858L5 7m5 4v6m4-6v6m1-10V4a1 1 0 00-1-1h-4a1 1 0 00-1 1v3M4 7h16"/>
                        </svg>
                    </button>
                </td>
            `;
            
            // Delete button functionality
            tr.querySelector('.btn-delete').addEventListener('click', (e) => {
                const idx = parseInt(e.currentTarget.getAttribute('data-index'));
                removeFile(idx);
            });

            filesListBody.appendChild(tr);
        });

        fileCount.textContent = `${filesList.length} archivo${filesList.length > 1 ? 's' : ''}`;
        btnGenerate.disabled = false;
        btnClearList.disabled = false;
    }

    // Remove file from in-memory list
    function removeFile(index) {
        const file = filesList[index];
        filesList.splice(index, 1);
        log(`Removido de la lista: ${file.name}`, 'info');
        renderTable();
    }

    // Clear all files from in-memory list
    function clearFilesList() {
        if (filesList.length === 0) return;
        const count = filesList.length;
        filesList = [];
        renderTable();
        log(`Se limpiaron ${count} archivos de la lista de procesamiento.`, 'info');
        showToast('Lista de archivos limpiada', 'info');
    }

    // Toggle working UI state
    function setWorkingState(isWorking, message = '') {
        if (isWorking) {
            statusIndicator.className = 'status-dot working';
            statusLbl.textContent = message;
            btnList.disabled = true;
            btnUploadTrigger.disabled = true;
            btnGenerate.disabled = true;
            btnClearList.disabled = true;
        } else {
            statusIndicator.className = 'status-dot online';
            statusLbl.textContent = 'Listo';
            btnList.disabled = false;
            btnUploadTrigger.disabled = false;
            btnGenerate.disabled = (filesList.length === 0);
            btnClearList.disabled = (filesList.length === 0);
        }
    }

    // Console Logging Utilities
    function log(text, type = 'info', isHTML = false) {
        const time = new Date().toLocaleTimeString();
        const line = document.createElement('div');
        line.className = `log-line ${type}`;
        if (isHTML) {
            line.innerHTML = `[${time}] ${text}`;
        } else {
            line.textContent = `[${time}] ${text}`;
        }
        consoleLogs.appendChild(line);
        consoleLogs.scrollTop = consoleLogs.scrollHeight;
    }

    function appendRawLogs(rawLogs) {
        const lines = rawLogs.split('\n');
        lines.forEach(line => {
            if (line.trim() === '') return;
            const logElement = document.createElement('div');
            
            // Decidir estilo basado en palabras clave del pipeline
            if (line.includes('[Éxito]') || line.includes('TERMINADO')) {
                logElement.className = 'log-line success';
            } else if (line.includes('[!!!!]') || line.includes('[Error]') || line.includes('Error')) {
                logElement.className = 'log-line error';
            } else if (line.includes('[Aviso]') || line.includes('Advertencia')) {
                logElement.className = 'log-line warning';
            } else {
                logElement.className = 'log-line info';
            }
            
            logElement.textContent = line;
            consoleLogs.appendChild(logElement);
        });
        consoleLogs.scrollTop = consoleLogs.scrollHeight;
    }

    function clearConsole() {
        consoleLogs.innerHTML = '<div class="log-line system">=== Consola de diagnóstico limpia ===</div>';
    }

    // Toast Notification System
    function showToast(message, type = 'success') {
        const container = document.getElementById('toast-container');
        const toast = document.createElement('div');
        toast.className = `toast ${type}`;
        toast.textContent = message;

        container.appendChild(toast);

        // Remove toast after 3.5s
        setTimeout(() => {
            toast.style.animation = 'slideIn 0.3s cubic-bezier(0.16, 1, 0.3, 1) reverse forwards';
            setTimeout(() => {
                toast.remove();
            }, 300);
        }, 3500);
    }

    function initTheme() {
        try {
            const storedTheme = localStorage.getItem('dashboard-theme');
            const theme = storedTheme === 'light' ? 'light' : 'dark';
            applyTheme(theme);
        } catch (e) {
            console.error('Error initializing theme:', e);
        }
    }

    function toggleTheme() {
        try {
            const currentTheme = document.body.classList.contains('light-theme') ? 'light' : 'dark';
            const nextTheme = currentTheme === 'light' ? 'dark' : 'light';
            applyTheme(nextTheme);
            showToast(`Modo ${nextTheme === 'light' ? 'Claro' : 'Obscuro'} activado`, 'info');
        } catch (e) {
            console.error('Error toggling theme:', e);
        }
    }

    function applyTheme(theme) {
        if (theme === 'light') {
            document.body.classList.add('light-theme');
            if (themeTogglePath) {
                themeTogglePath.setAttribute('d', 'M12 4.5V2m0 20v-2.5M4.5 12H2m20 0h-2.5M7.07 7.07L5.65 5.65m12.72 12.72l-1.42-1.42M16.5 12a4.5 4.5 0 11-9 0 4.5 4.5 0 019 0z');
            }
        } else {
            document.body.classList.remove('light-theme');
            if (themeTogglePath) {
                themeTogglePath.setAttribute('d', 'M21 12.79A9 9 0 1111.21 3 7 7 0 0021 12.79z');
            }
        }
        localStorage.setItem('dashboard-theme', theme);
    }
});
