"""Open Eniwa's portal and submit only its sign-in form."""

import shutil
from urllib.parse import urlsplit

from PyQt5 import QtCore, QtGui, QtWidgets

url = "https://meldewesen.eniwa.ch/p"


def openTag(model):
    # The project button uses saved credentials. Preferences passes its edits
    # directly to login(), so they can also be tried before saving.
    from gui.logins import LoginStore
    try:
        username, password = LoginStore().read("eniwa")
    except Exception:
        username, password = "", ""
    return login(username, password)


def login(username, password):
    if not username or not password:
        if not QtGui.QDesktopServices.openUrl(QtCore.QUrl(url)):
            return "Bitte das Portal im Browser öffnen:\n" + url
        return

    app = QtWidgets.QApplication.instance()
    if app.findChild(QtCore.QObject, "eniwaLogin"):
        return "Die Anmeldung bei Eniwa läuft bereits."
    job = _Login(app)
    job.setObjectName("eniwaLogin")
    QtCore.QThreadPool.globalInstance().start(lambda: job.run(username, password))


def _browser():
    from selenium import webdriver
    from selenium.webdriver.chrome.service import Service

    options = webdriver.ChromeOptions()
    # Leave the window with the installer for any second factor and the EEA.
    options.add_experimental_option("detach", True)
    options.add_argument("--incognito")
    return webdriver.Chrome(service=Service(shutil.which("chromedriver")), options=options)


def _signIn(browser, username, password):
    from selenium.webdriver.common.by import By
    from selenium.webdriver.support import expected_conditions as conditions
    from selenium.webdriver.support.ui import WebDriverWait

    browser.set_page_load_timeout(30)
    browser.get(url)
    wait = WebDriverWait(browser, 15)
    user = wait.until(conditions.visibility_of_element_located((By.ID, "username")))
    form = user.find_element(By.XPATH, "./ancestor::form[1]")
    secret = form.find_element(By.CSS_SELECTOR, "input#password[type=password]")
    submit = form.find_element(By.CSS_SELECTOR, "button[name=login][type=submit]")

    # Never type credentials on a redirected site or into a different form.
    for target in (browser.current_url, form.get_attribute("action")):
        if urlsplit(target)[:3] != urlsplit(url)[:3]:
            raise ValueError("Unexpected Eniwa login destination")
    if form.get_attribute("method").lower() != "post":
        raise ValueError("Unexpected Eniwa login method")
    user.clear()
    user.send_keys(username)
    secret.clear()
    secret.send_keys(password)
    wait.until(conditions.element_to_be_clickable(submit)).click()


class _Login(QtCore.QObject):
    finished = QtCore.pyqtSignal(str)

    def __init__(self, parent):
        super().__init__(parent)
        self.finished.connect(self.done)

    def run(self, username, password):
        # Browser startup and page loading must not block the Qt event loop.
        try:
            browser = _browser()
        except Exception:
            self.finished.emit("Chrome/Chromium konnte nicht gestartet werden. "
                               "Bitte Selenium und ChromeDriver prüfen.\n" + url)
            return
        try:
            _signIn(browser, username, password)
        except Exception:
            # Never retry a submission or include driver errors in user logs.
            self.finished.emit("Bitte die Anmeldung im Browser abschliessen.\n" + url)
        else:
            self.finished.emit("")

    @QtCore.pyqtSlot(str)
    def done(self, message):
        self.deleteLater()
        if message:
            QtWidgets.QMessageBox.warning(QtWidgets.QApplication.activeWindow(),
                                          "Eniwa Meldewesen", message)
