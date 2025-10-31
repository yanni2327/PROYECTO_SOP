# -*- coding: utf-8 -*-
"""
Launcher automático para Sistema de Archivos con ACL
Versión corregida para PyInstaller
"""

import webbrowser
import time
import threading
import sys
import os

def get_executable_dir():
    """Obtiene el directorio donde está el ejecutable"""
    if getattr(sys, 'frozen', False):
        # Cuando está compilado, usar la carpeta del ejecutable
        return os.path.dirname(sys.executable)
    else:
        # Cuando es script, usar la carpeta del script
        return os.path.dirname(os.path.abspath(__file__))

def abrir_navegador():
    """Abre el navegador después de 3 segundos"""
    time.sleep(3)
    try:
        webbrowser.open('http://127.0.0.1:5000')
        print("✅ Navegador abierto")
    except Exception as e:
        print(f"⚠️  Error al abrir navegador: {e}")

def main():
    print("="*70)
    print("  🗂️  SISTEMA DE ARCHIVOS CON ACL")
    print("="*70)
    print("\n  ✨ Iniciando servidor...")
    print("  📱 El navegador se abrirá automáticamente")
    print("\n  ⚠️  NO CIERRES ESTA VENTANA\n")
    print("="*70)
    print()
    
    # Obtener directorio del ejecutable
    exe_dir = get_executable_dir()
    print(f"📂 Directorio: {exe_dir}\n")
    
    # Cambiar al directorio del ejecutable
    os.chdir(exe_dir)
    
    # Verificar app.py
    app_path = os.path.join(exe_dir, 'app.py')
    print(f"🔍 Buscando app.py...")
    
    if not os.path.exists(app_path):
        print(f"❌ ERROR: No se encontró 'app.py' en {exe_dir}")
        print("\n   SOLUCIÓN:")
        print(f"   Copia 'app.py' a la carpeta: {exe_dir}")
        input("\nPresiona Enter para cerrar...")
        sys.exit(1)
    
    print("✅ app.py encontrado")
    
    # Verificar index.html
    html_path = os.path.join(exe_dir, 'index.html')
    print(f"🔍 Buscando index.html...")
    
    if not os.path.exists(html_path):
        print(f"❌ ERROR: No se encontró 'index.html' en {exe_dir}")
        print("\n   SOLUCIÓN:")
        print(f"   Copia 'index.html' a la carpeta: {exe_dir}")
        input("\nPresiona Enter para cerrar...")
        sys.exit(1)
    
    print("✅ index.html encontrado\n")
    
    # Agregar directorio al path de Python
    if exe_dir not in sys.path:
        sys.path.insert(0, exe_dir)
    
    # Abrir navegador en segundo plano
    threading.Thread(target=abrir_navegador, daemon=True).start()
    
    try:
        print("🔄 Cargando aplicación Flask...\n")
        import app
        
        print("✅ Servidor iniciado correctamente")
        print("🌐 URL: http://127.0.0.1:5000")
        print("\n" + "="*70)
        print()
        
        # Ejecutar aplicación
        app.app.run(host='0.0.0.0', port=5000, debug=False, use_reloader=False)
        
    except KeyboardInterrupt:
        print("\n\n👋 Aplicación cerrada correctamente")
        sys.exit(0)
    except ImportError as e:
        print(f"\n❌ ERROR al importar: {e}")
        print("\n   Verifica que tengas instalado:")
        print("   pip install flask mysql-connector-python")
        input("\nPresiona Enter para cerrar...")
        sys.exit(1)
    except Exception as e:
        print(f"\n❌ ERROR: {e}")
        import traceback
        traceback.print_exc()
        input("\nPresiona Enter para cerrar...")
        sys.exit(1)

if __name__ == '__main__':
    main()

