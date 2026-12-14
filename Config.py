#!/usr/bin/env python3
#-*- coding: utf-8 -*-

import os
import subprocess
import json 
import re
import pathlib

from datetime import date

from PyQt5.QtWidgets import *
from PyQt5.QtCore import *
from PyQt5.QtGui import *

from Ui.Preferences import *
from gui.logins import LoginTab

# The folders of a project folder where GnuSolar puts the documents it creates.
# Every installer names them their own way (Preferences, tab "Ordner"):
#   kind => (written out name, short name)
# A name may be a path ("Finanzen/Rechnungen"), an empty name is the project
# folder itself. Only new documents follow the names, the project file keeps
# the path of every document it knows.
FOLDERS = {
    "quotes":        ("Offerten", "off"),
    "invoices":      ("Rechnungen", "fin"),
    "documentation": ("Dokumentation", "doc"),
    "gridOperator":  ("Netzbetreiber", "evu"),      # connection request, measurement protocol
    "authorities":   ("Behörden", "gov"),           # building insurance, permits
    "plans":         ("Pläne", "cad"),              # 3D model
    "maps":          ("Karten", "gis"),             # aerial image, survey
    # not used by GnuSolar yet, part of the folder structure of the installer
    "simulation":    ("Simulation", "sim"),
    "pictures":      ("Bilder", "pic"),
    "misc":          ("Diverses", "etc"),
}

# the folder names of a preset: "long" (written out) or "short"
def folderPreset(preset):
    column = {"long": 0, "short": 1}[preset]
    return {kind: names[column] for kind, names in FOLDERS.items()}

# What is wrong with a folder name, None if it can be used
def folderNameError(name):
    if name == "":
        return None
    if re.search(r'[\\:*?"<>|]', name):
        return 'Die Zeichen \\ : * ? " < > | sind nicht erlaubt'
    for part in name.split("/"):
        if part in ("", ".", ".."):
            return "Kein Pfad ausserhalb des Projektordners"
        if part != part.strip() or part.endswith("."):
            return "Kein Leerzeichen am Anfang oder Ende, kein Punkt am Ende"
    return None

class Config():
    def __init__(self):
        self.configPath = ""            # the Path of this file
        self.projectRoot = ""
        self.templatePath = ""          # Vorlage Verzeichnis
        
        self.nextQuoteNumber = 0
        self.nextInvoiceNumber = 0

        self.sipServer = ""             # SIP Server for voip

        # names of the folders in a project folder, see FOLDERS
        self.folders = folderPreset("long")
        
        # Installer info
        self.installer_company = ""
        self.installer_firstName = ""
        self.installer_lastName = ""
        self.installer_street = ""
        self.installer_streetNumber = ""
        self.installer_zip = ""
        self.installer_city = ""
        self.installer_phone = ""
        self.installer_email = ""
        self.installer_vat = ""
        self.installer_bankName = ""
        self.installer_bankIban = ""
        self.installer_bankIid = ""
        self.installer_bankBic = ""
        self.installer_signature = ""   # image of the signature, for forms

    def write(self):
        # skip the preferences dialog, it is only there while the dialog is
        # open, and the path of the file, which is where it is, not a setting
        data = {k: v for k, v in self.__dict__.items() if k not in ("ui", "window", "configPath")}
        s = json.dumps(data, indent=4, sort_keys=True)

        # write to a temporary file and rename it, so other GnuSolar windows
        # never read a half written file
        tmpPath = self.configPath + ".tmp"
        f = open(tmpPath, "w")
        f.write(s)
        f.close()
        os.replace(tmpPath, self.configPath)

    # Reread the quote and invoice counters from disk. Every GnuSolar window is
    # its own process, another window may have used a number in the meantime.
    def reloadNumbers(self):
        if not self.configPath or not os.path.exists(self.configPath):
            return
        f = open(self.configPath, "r")
        ret = json.load(f)
        f.close()
        for key in ("nextQuoteNumber", "nextInvoiceNumber"):
            if key in ret:
                setattr(self, key, int(ret[key]))

    # Use up the current quote / invoice number, call after the file is written
    def useQuoteNumber(self):
        self.nextQuoteNumber = self.nextQuoteNumber + 1
        self.write()

    def useInvoiceNumber(self):
        self.nextInvoiceNumber = self.nextInvoiceNumber + 1
        self.write()

    def load(self):
        configDir = Config.getConfigDir()
        self.configPath = configDir + os.sep + "config.json"
        print("Config File: " + self.configPath)

        if not os.path.exists(configDir):
            os.makedirs(configDir)
        
        # create default config file
        if not os.path.exists(self.configPath):
            self.write()

        f = open(self.configPath, "r")
        ret = json.load(f)
        f.close()

        # Files written before held their own path. A copied file would write
        # back to the original, so the path is never taken from the file.
        ret.pop("configPath", None)
        self._copyOver(self, ret)

        # a config file from before the folder names could be set: GnuSolar
        # used the short names then, the projects of this installer have them
        if not isinstance(ret.get("folders"), dict):
            self.folders = folderPreset("short")

    # name of the folder of a kind (see FOLDERS), relative to the project folder
    def getFolder(self, kind):
        name = self.folders.get(kind)
        if not isinstance(name, str) or folderNameError(name):
            # no name, as for a kind added to GnuSolar later: the short one
            # if the installer uses the short names, else the written out
            short = sum(self.folders.get(k) == names[1] for k, names in FOLDERS.items())
            long = sum(self.folders.get(k) == names[0] for k, names in FOLDERS.items())
            name = FOLDERS[kind][1 if short > long else 0]
        return name

    # the folder of a kind in a project or order folder
    def getFolderPath(self, projectDir, kind):
        name = self.getFolder(kind)
        return os.path.join(projectDir, *name.split("/")) if name else projectDir

    def show(self):
        self.window = QDialog()
        self.ui = Ui_Preferences()
        self.ui.setupUi(self.window)
        
        self.ui.logins = LoginTab()
        self.ui.tabWidget.addTab(self.ui.logins, "Logins")
        # Keep the dialog open if the keyring cannot save an edit.
        self.ui.buttonBox.accepted.disconnect(self.window.accept)
        self.ui.buttonBox.accepted.connect(self.configAccepted)
        self.window.finished.connect(self.closePreferences)
        self.ui.projectRoot.setText(self.projectRoot)
        self.ui.templatePath.setText(self.templatePath)
        self.ui.nextQuoteNumber.setText(str(self.nextQuoteNumber))
        self.ui.nextInvoiceNumber.setText(str(self.nextInvoiceNumber))
        self.ui.sipServer.setText(self.sipServer)

        self.ui.installer_company.setText(self.installer_company)
        self.ui.installer_firstName.setText(self.installer_firstName)
        self.ui.installer_lastName.setText(self.installer_lastName)
        self.ui.installer_street.setText(self.installer_street)
        self.ui.installer_streetNumber.setText(self.installer_streetNumber)
        self.ui.installer_zip.setText(self.installer_zip)
        self.ui.installer_city.setText(self.installer_city)
        self.ui.installer_phone.setText(self.installer_phone)
        self.ui.installer_email.setText(self.installer_email)

        self.ui.installer_vat.setText(self.installer_vat)
        self.ui.installer_bankName.setText(self.installer_bankName)
        self.ui.installer_bankIban.setText(self.installer_bankIban)
        self.ui.installer_bankIid.setText(self.installer_bankIid)
        self.ui.installer_bankBic.setText(self.installer_bankBic)
        self.ui.installer_signature.setText(self.installer_signature)
        self.ui.installer_signatureBrowse.clicked.connect(self.browseSignature)

        self.showFolders({kind: self.getFolder(kind) for kind in FOLDERS})
        self.ui.folderPresetLong.clicked.connect(lambda: self.showFolders(folderPreset("long")))
        self.ui.folderPresetShort.clicked.connect(lambda: self.showFolders(folderPreset("short")))

        self.window.show()

    # put folder names (kind => name) into the tab "Ordner"
    def showFolders(self, folders):
        for kind, name in folders.items():
            getattr(self.ui, "folder_" + kind).setText(name)
        
    def browseSignature(self):
        options = QFileDialog.Options()
        options |= QFileDialog.DontUseNativeDialog
        fileName, _ = QFileDialog.getOpenFileName(self.window, "Unterschrift", self.ui.installer_signature.text(), "Bild (*.png *.jpg *.jpeg)", options=options)
        if fileName:
            self.ui.installer_signature.setText(fileName)

    def configAccepted(self):
        if not self.ui.logins.save():
            self.ui.tabWidget.setCurrentWidget(self.ui.logins)
            return
        self.projectRoot = self.ui.projectRoot.text()
        self.templatePath = self.ui.templatePath.text()
        self.nextQuoteNumber = int(self.ui.nextQuoteNumber.text())
        self.nextInvoiceNumber = int(self.ui.nextInvoiceNumber.text())
        self.sipServer = self.ui.sipServer.text()

        self.installer_company = self.ui.installer_company.text()
        self.installer_firstName = self.ui.installer_firstName.text()
        self.installer_lastName = self.ui.installer_lastName.text()
        self.installer_street = self.ui.installer_street.text()
        self.installer_streetNumber = self.ui.installer_streetNumber.text()
        self.installer_zip = self.ui.installer_zip.text()
        self.installer_city = self.ui.installer_city.text()
        self.installer_phone = self.ui.installer_phone.text()
        self.installer_email = self.ui.installer_email.text()

        self.installer_vat = self.ui.installer_vat.text()
        self.installer_bankName = self.ui.installer_bankName.text()
        self.installer_bankIban = self.ui.installer_bankIban.text()
        self.installer_bankIid = self.ui.installer_bankIid.text()
        self.installer_bankBic = self.ui.installer_bankBic.text()
        self.installer_signature = self.ui.installer_signature.text()

        # folder names with "/" on every system; a name that can't be used is not taken
        refused = []
        folders = {}
        for kind in FOLDERS:
            name = getattr(self.ui, "folder_" + kind).text().strip().replace(os.sep, "/").strip("/")
            error = folderNameError(name)
            if error:
                refused.append("%s: \"%s\"\n%s" % (getattr(self.ui, "folderLabel_" + kind).text(), name, error))
                name = self.getFolder(kind)
            folders[kind] = name
        self.folders = folders
        if refused:
            QMessageBox.warning(None, "Ordnername nicht übernommen", "\n\n".join(refused))
        
        self.write()
        self.window.accept()

    def closePreferences(self):
        self.window.deleteLater()
        del self.ui
        del self.window

    def getNextInvoiceName(self):
        today = date.today()
        nextName = "R%04d-%02d-%04d" % (today.year, today.month, self.nextInvoiceNumber)
        return nextName

    def getNextQuoteName(self):
        today = date.today()
        nextName = "O%04d-%02d-%04d" % (today.year, today.month, self.nextQuoteNumber)
        return nextName

    def _copyOver(self, src, dest):
        for key, value in src.__dict__.items():

            if not key in dest:
                continue
                
            if hasattr(value, "__dict__") and isinstance(value.__dict__, dict):
                self._copyOver(getattr(src, key), dest[key])
            else:
                setattr(src, key, dest[key])

    def looseDateToIso(date_in):
        month_names = {
            "Januar"  : "01",
            "Februar" : "02",
            "März"    : "03",
            "April"   : "04",
            "Mai"     : "05" ,
            "Juni"    : "06" ,
            "Juli"    : "07" ,
            "August"  : "08" ,
            "September" : "09" ,
            "Setpember" : "09" ,
            "Oktober" : "10" ,
            "November" : "11" ,
            "Dezember" : "12",
            "Jan" : "01",
            "Feb" : "02",
            "Mar" : "03",
            "Mrz" : "03",
            "Apr" : "04",
            "Mai" : "05",
            "Jun" : "06",
            "Jul" : "07",
            "Aug" : "08",
            "Sep" : "09",
            "Okt" : "10",
            "Nov" : "11",
            "Dez" : "12"
        }
        date_in = date_in.strip()

        # check already iso
        pat = re.compile('\d\d\d\d-\d\d-\d\d', re.DOTALL)
        m = pat.match(date_in)
        if m:
            return date_in

        # dd.mm.yyyy
        pat = re.compile('(\d\d)\.\W?(\d\d)\.\W?(\d\d\d\d)', re.DOTALL)
        m = pat.match(date_in)
        if m:
            date_out = m.group(3) + "-" + m.group(2) + "-" + m.group(1)
            return date_out


        # dd.mm.yy
        pat = re.compile('(\d\d)\.\W?(\d\d)\.\W?(\d\d)', re.DOTALL)
        m = pat.match(date_in)
        if m:
            date_out = "20" + m.group(3) + "-" + m.group(2) + "-" + m.group(1)
            return date_out

        pat = re.compile('(\d{1,2})\.?\W?(\w*)\.?\W?(\d\d\d\d)', re.DOTALL)
        m = pat.match(date_in)
        if m:
            monthname = m.group(2)
            month = month_names[monthname]
            day = m.group(1)
            if len(day) == 1:
                day = "0" + day
            date_out = m.group(3) + "-" + month + "-" + day
            
            return date_out

        pat = re.compile('\W?(\w*)\.?\W?(\d\d\d\d)', re.DOTALL)
        m = pat.match(date_in)
        if m:
            monthname = m.group(1)
            month = month_names[monthname]
            date_out = m.group(2) + "-" + month + "-01"
            return date_out

        # unkown date format
        return ""

    # convert the pdf to plain text
    def pdfToText(file_name):
        # check for pdftotext command
        pdftotext = False
        charset = "utf-8"
        if os.name == "posix":
            # search for pdftotext under linux
            pdftotext = subprocess.check_output(["which", "pdftotext"], stderr=subprocess.STDOUT).decode("utf-8")
            pdftotext = pdftotext.strip()

        if os.name == "nt":
            charset = "cp1252"
            # search for pdftotext under windows
            paths = (
                "C:\\Program Files\\Xpdf\\bin32\\pdftotext.exe",
                "C:\\Program Files\\Xpdf\\bin64\\pdftotext.exe",
            )
            for pdftotext in paths:
                if os.path.isfile(pdftotext):
                    break
                    
        if pdftotext == False:
            raise Exception("Platform '" + os.name + "' not supported")
        
        if not os.path.isfile(pdftotext):
            raise Exception("This programm requires the 'pdftotext' command\nOn Windows install the Xpdf program")

        if not os.path.isfile(file_name):
            raise Exception("File not found: '" + file_name + "'")

        # convert the pdf to plain text
        cmd = "\"" + pdftotext + "\" \"" + file_name + "\" - -layout -nopgbrk"
        return subprocess.check_output(cmd, shell=True, stderr=subprocess.STDOUT).decode(charset)

    def getConfigDir():
        from os.path import expanduser
        home = expanduser("~")
        configDir = home + os.sep + ".gnusolar"
        return configDir

    def getDataPath():
        path = str(pathlib.Path(__file__).parent.absolute()) + os.sep + "data"
        return path

    def getMasterDbPath():
        path = Config.getDataPath() + os.sep + "master.db"
        return path

    def getUserDbPath():
        path = Config.getConfigDir() + os.sep + "user.db"
        return path

    def getAppVersion():
        # if there is a .git directory get refs/heads/main as current git commit
        path = str(pathlib.Path(__file__).parent.absolute()) + os.sep + ".git" + os.sep + "refs" + os.sep + "heads" + os.sep + "main"
        if os.path.isfile(path):
            f = open(path, "r")
            cont = f.read()
            f.close()
            return "git..." + cont[-10:]
        else:
            return "0.0.1"
        
    # returns the directory where all templates are stored
    def getTemplateDir(self):
        if os.path.isdir(self.templatePath):
            return self.templatePath
        ret = Config.getDataPath() + os.sep + "ch" + os.sep + "templates"
        return ret

# the global config instance
config = Config()
