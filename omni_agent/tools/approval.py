from PySide6.QtWidgets import QMessageBox

def request_approval(parent, title: str, description: str) -> bool:
    box = QMessageBox(parent)
    box.setWindowTitle(title)
    box.setText(description)
    box.setInformativeText("This action can affect files, accounts or external services. Continue?")
    box.setStandardButtons(QMessageBox.Yes | QMessageBox.No)
    box.setDefaultButton(QMessageBox.No)
    return box.exec() == QMessageBox.Yes
