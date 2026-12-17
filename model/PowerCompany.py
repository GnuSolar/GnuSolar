#!/usr/bin/python
# -*- coding: iso-8859-15 -*-

# Power Company, Power Supplier, EVU, EW, Elektrizitätsversorgunsunternehmen, Elektrizitätswerk, 

from model.ModelNode import ModelNode
import json
import sqlite3
import runpy
import os

import fillpdf
import fillxlsx
import datetime

from datetime import date

from model.Contact import Contact

from Config import *

class PowerCompany(ModelNode):
    
    def __init__(self, top):
        self._top = top
        self.id = None
        self.vseId = None
        self.name = None
        self.address1 = None
        self.address2 = None
        self.zipCode = None
        self.city = None

        self.mainContact = Contact(top)        # Address of the Headquarters
        self.mainContact.role = "pow_main"

        self.tagContact = Contact(top)
        self.tagContact.role = "pow_tag"

        self.fkContactTag = None
        self.fkFormTag = None
        self.fkFormIa = None
        
    def reloadFromDb(self):
        self.fromId(self.id)

    def fromId(self, id):
        self.id = id

        con = sqlite3.connect(Config.getMasterDbPath())
        con.row_factory = sqlite3.Row
        cur = con.cursor()
        sql = "SELECT * FROM power_company WHERE id=?"
        res = cur.execute(sql, [id])
        db_row = res.fetchone()

        if db_row:
            self.id = db_row["id"]
            self.vseId = db_row["vse_id"]
            self.name = db_row["name"]
            self.address1 = db_row["address1"]
            self.address2 = db_row["address2"]
            self.zipCode = db_row["zip_code"]
            self.city = db_row["city"]
            self.fkContactTag = db_row["fk_contact_tag"]
            self.fkFormTag = db_row["fk_form_tag"]
            self.fkFormIa = db_row["fk_form_ia"]
            self.tagContact.fromId(self.fkContactTag)

    def getTagContact(self):
        if not self.fkContactTag:
            return "No Tag Contact in Masterdata"
        
        contact = Contact()
        contact.fromId(self.fkContactTag)
        return contact

    def getTagForm(self):
        # A saved project can still refer to a paper form after the
        # operator has switched to an online portal.
        con = sqlite3.connect(Config.getMasterDbPath())
        con.row_factory = sqlite3.Row
        try:
            portal = con.execute("""
                SELECT form.* FROM form
                JOIN power_company ON power_company.fk_form_tag = form.id
                WHERE power_company.id = ? AND form.type = 'ch_tag' AND form.handler = 'browser_form'
            """, (self.id,)).fetchone()
            return portal or con.execute(
                "SELECT * FROM form WHERE id = ? AND type = 'ch_tag'", (self.fkFormTag,)).fetchone()
        finally:
            con.close()

    # Browser forms open the portal in their own script.
    # File forms write to tagPath. Both return a string on error.
    def createTag(self, model, tagPath=None, form=None):
        global config

        db_row = form if form is not None else self.getTagForm()
        if not db_row:
            if not self.fkFormTag:
                return "No fkFormTag powerCompany.id=" + str(self.id)
            return "Form not found id=" + str(self.fkFormTag)

        form_handler = db_row["handler"]
        form_file = Config.getDataPath() + os.sep + db_row["file"]
        if not os.path.exists(form_file):
            return "File not found: '" + form_file + "'"
        
        if form_handler not in ("browser_form", "xlsx_replace", "pdf_replace"):
            return "Unknown TAG handler: " + str(form_handler)

        if form_handler == "browser_form":
            script = runpy.run_path(form_file)
            return script["openTag"](model)

        if not tagPath:
            return "Missing TAG output path"

        var_file = os.path.splitext(form_file)[0]+'.py'
        if not os.path.exists(var_file):
            return "File not found: '" + var_file + "'"

        today = date.today()
        self.todayIso = today.isoformat()
        three_months = datetime.timedelta(3*365/12)
        self.turnOnIso = (today + three_months).isoformat()

        f = open(var_file)
        s = f.read()
        f.close()

        if form_handler == "xlsx_replace":
            self.fillxlsx_sheet = None
            self.fillxlsx_signature = {}
            exec(s)

            # sign the form with the image of the signature
            images = {}
            signature = config.installer_signature
            if signature:
                if not os.path.exists(signature):
                    return "Signature not found: '" + signature + "'"
                for cells, scale in self.fillxlsx_signature.items():
                    images[cells] = (signature, scale)

            fillxlsx.single_form_fill(form_file, self.fillxlsx_data, tagPath, self.fillxlsx_sheet, images)
            del self.fillxlsx_sheet
            del self.fillxlsx_data
            del self.fillxlsx_signature
        else:
            exec(s)
            if not hasattr(self, "fillpdf_data"):
                del self.turnOnIso
                del self.todayIso
                return ("Das TAG-Skript passt nicht zum PDF-Formular. "
                        "Bitte GnuSolar und die Stammdaten aktualisieren: " + var_file)
            fillpdf.single_form_fill(form_file, self.fillpdf_data, tagPath)
            del self.fillpdf_data

        # remove temporary attributes, so they dont get serialized
        del self.turnOnIso
        del self.todayIso
