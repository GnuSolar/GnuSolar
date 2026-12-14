"""Eniwa EEA applications are entered in the portal after sign-in."""

from PyQt5 import QtCore, QtGui

url = "https://meldewesen.eniwa.ch/p"


def openTag(model):
    if not QtGui.QDesktopServices.openUrl(QtCore.QUrl(url)):
        return "Bitte das Portal im Browser öffnen:\n" + url


# Already running versions of GnuSolar still call fields when loading this script.
def fields(model):
    return []
