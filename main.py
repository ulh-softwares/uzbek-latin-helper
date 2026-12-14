import sys
from PySide6.QtWidgets import QApplication
from ulh.settings import load_settings
from ulh.main_window import MainWindow


def main() -> None:
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    settings = load_settings()
    win = MainWindow(settings)
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
