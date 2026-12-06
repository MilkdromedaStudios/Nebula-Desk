import sys
def main():
    if sys.platform!="win32": return 1
    import ctypes
    try: ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("MilkdromedaStudios.NebulaDesk")
    except Exception: pass
    from PySide6.QtWidgets import QApplication
    from PySide6.QtCore import QLockFile,QDir
    from nebula.ui import Controller
    app=QApplication(sys.argv); app.setApplicationName("Nebula Desk"); app.setQuitOnLastWindowClosed(False)
    from nebula.glass import install_theme
    install_theme(app)
    lock=QLockFile(QDir.tempPath()+"/NebulaDesk-single-instance.lock")
    if not lock.tryLock(100): return 0
    controller=Controller(app)
    return app.exec()
if __name__=="__main__": sys.exit(main())
