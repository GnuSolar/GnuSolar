"""Preferences for portal accounts. Only the system keyring stores login data."""

import json
import sys

from PyQt5 import QtCore, QtGui, QtWidgets

from data.ch.tag import tag_eea_eniwa

# Stable key in the keyring, label in Preferences, sign-in page.
PROVIDERS = (
    ("eniwa", "Eniwa Meldewesen (meldewesen.eniwa.ch)", tag_eea_eniwa.url),
    ("pronovo", "Pronovo (pronovo.ch)", "https://kundenportal.pronovo.ch/web/login"),
)


class LoginStore:
    def __init__(self):
        if sys.platform.startswith("linux"):
            import gi
            gi.require_version("Secret", "1")
            from gi.repository import Secret
            self.secret = Secret
            self.schema = Secret.Schema.new("org.gnusolar.Login", Secret.SchemaFlags.NONE,
                                            {"portal": Secret.SchemaAttributeType.STRING})
        else:
            # Use the native backend of python-keyring, never a file fallback.
            if sys.platform == "win32":
                from keyring.backends.Windows import WinVaultKeyring as Backend
            elif sys.platform == "darwin":
                from keyring.backends.macOS import Keyring as Backend
            else:
                raise RuntimeError("Unsupported keyring")
            self.secret = None
            self.backend = Backend()

    def read(self, key):
        if self.secret:
            value = self.secret.password_lookup_sync(self.schema, {"portal": key}, None)
        else:
            value = self.backend.get_password("GnuSolar", key)
        if value is None:
            return "", ""
        login = json.loads(value)
        return login["username"], login["password"]

    def write(self, key, username, password):
        if not username and not password:
            if self.secret:
                if not self.secret.password_clear_sync(self.schema, {"portal": key}, None):
                    raise RuntimeError("Login not removed")
            else:
                self.backend.delete_password("GnuSolar", key)
            return

        value = json.dumps({"username": username, "password": password})
        if self.secret:
            if not self.secret.password_store_sync(self.schema, {"portal": key},
                    self.secret.COLLECTION_DEFAULT, "GnuSolar – " + key, value, None):
                raise RuntimeError("Login not saved")
        else:
            self.backend.set_password("GnuSolar", key, value)


class LoginTab(QtWidgets.QWidget):
    instructions = ("Die Logins werden im Schlüsselbund des Systems gespeichert. "
                    "Zum Löschen eines Logins beide Felder leeren und mit OK bestätigen.")

    def __init__(self):
        super().__init__()
        self.store = None
        self.fields = {}
        self.revealButtons = {}
        layout = QtWidgets.QVBoxLayout(self)
        self.note = QtWidgets.QLabel(self.instructions)
        self.note.setWordWrap(True)
        layout.addWidget(self.note)
        for key, label, url in PROVIDERS:
            group = QtWidgets.QGroupBox(label)
            form = QtWidgets.QGridLayout(group)
            username = QtWidgets.QLineEdit()
            login = QtWidgets.QPushButton("Login")
            login.setAutoDefault(False)
            login.setToolTip("Anmeldeseite im Browser öffnen: " + url)
            if key == "eniwa":
                login.setToolTip("Mit den eingegebenen Zugangsdaten bei Eniwa anmelden")
            login.clicked.connect(lambda checked, k=key, page=url: self.openLogin(k, page))
            password = QtWidgets.QLineEdit()
            password.setEchoMode(QtWidgets.QLineEdit.Password)
            reveal = QtWidgets.QPushButton("Zeigen")
            reveal.setAutoDefault(False)
            reveal.setCheckable(True)
            reveal.toggled.connect(lambda visible, k=key: self.showPassword(k, visible))
            self.revealButtons[key] = reveal
            for row, (title, field, button) in enumerate((
                    ("Benutzername", username, login), ("Passwort", password, reveal))):
                caption = QtWidgets.QLabel(title)
                caption.setBuddy(field)
                form.addWidget(caption, row, 0)
                form.addWidget(field, row, 1)
                form.addWidget(button, row, 2)
            form.setColumnStretch(1, 1)
            group.setTabOrder(username, password)
            self.fields[key] = username, password
            layout.addWidget(group)
        layout.addStretch()

    def openLogin(self, key, url):
        for button in self.revealButtons.values():
            button.setChecked(False)
        if key == "eniwa":
            username, password = self.fields[key]
            error = tag_eea_eniwa.login(username.text(), password.text())
            if error:
                QtWidgets.QMessageBox.warning(self, "Login", error)
        elif not QtGui.QDesktopServices.openUrl(QtCore.QUrl(url)):
            QtWidgets.QMessageBox.warning(self, "Login",
                "Bitte die Anmeldeseite im Browser öffnen:\n" + url)

    def showPassword(self, key, visible):
        password = self.fields[key][1]
        password.setEchoMode(QtWidgets.QLineEdit.Normal if visible else QtWidgets.QLineEdit.Password)
        self.revealButtons[key].setText("Verbergen" if visible else "Zeigen")

    def hideEvent(self, event):
        for button in self.revealButtons.values():
            button.setChecked(False)
        super().hideEvent(event)

    def showEvent(self, event):
        super().showEvent(event)
        # Opening unrelated preferences should never unlock the keyring.
        if self.store is not None:
            return
        try:
            store = LoginStore()
            self.saved = {key: store.read(key) for key in self.fields}
            self.store = store
            self.note.setText(self.instructions)
        except ImportError:
            package = "python3-gi und gir1.2-secret-1" if sys.platform.startswith("linux") else "keyring"
            self.note.setText("Für den Schlüsselbund bitte %s installieren." % package)
        except Exception:
            self.note.setText("Schlüsselbund nicht verfügbar. Bitte den Schlüsselbund entsperren "
                              "und den Tab erneut öffnen.")
        for key, (username, password) in self.fields.items():
            username.setEnabled(self.store is not None)
            password.setEnabled(self.store is not None)
            self.revealButtons[key].setEnabled(self.store is not None)
            if self.store is not None:
                name, secret = self.saved[key]
                username.setText(name)
                password.setText(secret)

    def save(self):
        if self.store is None:
            return True
        for key, label, _ in PROVIDERS:
            username, password = self.fields[key]
            login = username.text(), password.text()
            if login == self.saved[key]:
                continue
            try:
                self.store.write(key, *login)
            except Exception:
                QtWidgets.QMessageBox.warning(self, "Logins",
                    "Der Login für %s konnte nicht gespeichert werden. "
                    "Bitte den Schlüsselbund prüfen." % label)
                return False
            self.saved[key] = login
        return True
