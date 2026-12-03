# -*- coding: utf-8 -*-
import io
import os
import re
import logging
import base64
import zipfile
import xml.etree.ElementTree as ET
from odoo import models, fields, api, _
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)

try:
    import openpyxl
except ImportError:
    openpyxl = None


class XmlCell:
    def __init__(self, value):
        self.value = value


class XmlWorksheet:
    def __init__(self, xml_bytes, shared_strings):
        tree = ET.fromstring(xml_bytes)
        self.grid = {}
        self.max_row = 0
        self.max_column = 0

        def col2num(col_str):
            num = 0
            for char in col_str:
                num = num * 26 + (ord(char.upper()) - ord('A')) + 1
            return num

        for row in tree.iter('{http://schemas.openxmlformats.org/spreadsheetml/2006/main}row'):
            r_num = int(row.attrib.get('r', 0))
            if r_num > self.max_row:
                self.max_row = r_num
            for c in row.iter('{http://schemas.openxmlformats.org/spreadsheetml/2006/main}c'):
                r_coord = c.attrib.get('r', '')
                col_letters = ''.join(filter(str.isalpha, r_coord))
                c_num = col2num(col_letters) if col_letters else 0
                if c_num > self.max_column:
                    self.max_column = c_num
                t = c.attrib.get('t')
                v = c.find('{http://schemas.openxmlformats.org/spreadsheetml/2006/main}v')
                val = v.text if v is not None else ''
                if t == 's' and val != '':
                    try:
                        val = shared_strings[int(val)]
                    except Exception:
                        pass
                self.grid[(r_num, c_num)] = val

    def cell(self, row, column):
        val = self.grid.get((row, column), None)
        return XmlCell(val)


class XmlWorkbook:
    def __init__(self, file_path_or_bytes):
        if isinstance(file_path_or_bytes, bytes):
            self.z = zipfile.ZipFile(io.BytesIO(file_path_or_bytes))
        else:
            self.z = zipfile.ZipFile(file_path_or_bytes)

        self.shared_strings = []
        if 'xl/sharedStrings.xml' in self.z.namelist():
            tree = ET.fromstring(self.z.read('xl/sharedStrings.xml'))
            for elem in tree.iter('{http://schemas.openxmlformats.org/spreadsheetml/2006/main}t'):
                self.shared_strings.append(elem.text or '')

        wb_tree = ET.fromstring(self.z.read('xl/workbook.xml'))
        self.sheet_map = {}
        self.sheetnames = []
        for idx, sheet in enumerate(wb_tree.iter('{http://schemas.openxmlformats.org/spreadsheetml/2006/main}sheet')):
            s_name = sheet.attrib.get('name')
            self.sheetnames.append(s_name)
            s_id = sheet.attrib.get('sheetId') or str(idx + 1)
            s_path = f'xl/worksheets/sheet{s_id}.xml'
            if s_path not in self.z.namelist():
                s_path = f'xl/worksheets/sheet{idx + 1}.xml'
            self.sheet_map[s_name] = s_path

    def __getitem__(self, name):
        sheet_path = self.sheet_map.get(name)
        if not sheet_path:
            for k, v in self.sheet_map.items():
                if k.lower() == name.lower() or name.lower() in k.lower():
                    sheet_path = v
                    break
        if not sheet_path and self.sheetnames:
            sheet_path = self.sheet_map[self.sheetnames[0]]
        return XmlWorksheet(self.z.read(sheet_path), self.shared_strings)


class BomImportWizard(models.TransientModel):
    _name = 'bom.import.wizard'
    _description = 'Import Bills of Materials from Excel'

    excel_file = fields.Binary(
        string='Excel File (.xlsx)',
        help='Upload BOM REPORT.xlsx file. If left empty, default file in the module will be used.',
    )
    excel_filename = fields.Char(string='Filename')
    update_existing = fields.Boolean(
        string='Update Existing BoMs',
        default=True,
        help='If checked, existing BoMs for matching parent products will be updated with new lines.',
    )
    create_missing_components = fields.Boolean(
        string='Auto-create Missing Component Products',
        default=True,
        help='Automatically create product templates for missing packaging codes/raw materials.',
    )
    summary_text = fields.Text(string='Import Summary', readonly=True)
    state = fields.Selection(
        [('draft', 'Draft'), ('done', 'Done')],
        default='draft',
        string='Status',
    )

    def _get_excel_workbook(self):
        """Loads and returns workbook using openpyxl or fallback XmlWorkbook."""
        if self.excel_file:
            file_bytes = base64.b64decode(self.excel_file)
            if openpyxl:
                try:
                    return openpyxl.load_workbook(io.BytesIO(file_bytes), data_only=True)
                except Exception:
                    pass
            return XmlWorkbook(file_bytes)

        # Default module data file
        module_path = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        default_file = os.path.join(module_path, 'data', 'BOM_REPORT251126.xlsx')
        if not os.path.exists(default_file):
            erp_root = os.path.dirname(module_path)
            default_file = os.path.join(erp_root, 'BOM REPORT251126.xlsx')

        if not os.path.exists(default_file):
            raise UserError(_("Default 'BOM REPORT251126.xlsx' file could not be found. Please upload the file."))

        if openpyxl:
            try:
                return openpyxl.load_workbook(default_file, data_only=True)
            except Exception:
                pass
        return XmlWorkbook(default_file)

    def _parse_qty_uom(self, val_str):
        """Splits string like '19.600 Kgs' or '98 Nos' or '2,000.000 Kgs' into (float, uom_str)."""
        if not val_str:
            return 1.0, 'Units'
        cleaned = str(val_str).replace(',', '').strip()
        match = re.search(r'([0-9.]+)\s*(.*)', cleaned)
        if match:
            try:
                qty = float(match.group(1))
            except (ValueError, TypeError):
                qty = 1.0
            uom_str = match.group(2).strip()
            return qty, uom_str or 'Units'
        return 1.0, 'Units'

    def _resolve_uom(self, uom_str, uom_cache):
        """Maps unit strings to Odoo UOM records."""
        clean = (uom_str or '').strip().lower()
        if clean in uom_cache:
            return uom_cache[clean]

        Uom = self.env['uom.uom']
        standard_unit = self.env.ref('uom.product_uom_unit', raise_if_not_found=False) or Uom.search([('name', '=', 'Units')], limit=1)

        mapping = {
            'nos': 'Units',
            'kgs': 'kg',
            'kg': 'kg',
            'ltr': 'L',
            'l': 'L',
            'mtr': 'm',
            'm': 'm',
            'sqm': 'm²',
            'set': 'Set',
        }
        target = mapping.get(clean, 'Units')
        uom_rec = Uom.search([('name', '=ilike', target)], limit=1)
        if not uom_rec:
            uom_rec = standard_unit

        uom_cache[clean] = uom_rec
        return uom_rec

    def _find_product(self, name_or_code, prod_cache):
        """Finds product.product by name or code."""
        if not name_or_code:
            return False
        clean = str(name_or_code).strip()
        if clean in prod_cache:
            return prod_cache[clean]

        Product = self.env['product.product']

        # 1. Search by default_code
        prod = Product.search([('default_code', '=ilike', clean)], limit=1)

        # 2. Search by exact name
        if not prod:
            prod = Product.search([('name', '=ilike', clean)], limit=1)

        # 3. Handle spelling variations e.g. Emlusion -> Emulsion
        if not prod and 'emlusion' in clean.lower():
            alt = clean.replace('Emlusion', 'Emulsion').replace('emlusion', 'emulsion')
            prod = Product.search([('name', '=ilike', alt)], limit=1)
        elif not prod and 'emulsion' in clean.lower():
            alt = clean.replace('Emulsion', 'Emlusion').replace('emulsion', 'emlusion')
            prod = Product.search([('name', '=ilike', alt)], limit=1)

        if prod:
            prod_cache[clean] = prod
            return prod

        # 4. Auto-create missing components if enabled
        if self.create_missing_components:
            uom_unit = self.env.ref('uom.product_uom_unit', raise_if_not_found=False)
            new_prod = Product.create({
                'name': clean,
                'default_code': clean if clean.startswith('PK') or clean.startswith('RM') else False,
                'type': 'consu',
                'is_storable': True,
                'tracking': 'lot',
                'uom_id': uom_unit.id if uom_unit else False,
            })
            prod_cache[clean] = new_prod
            return new_prod

        return False

    def action_import_boms(self):
        """Main method to parse BOM REPORT and create all mrp.bom records."""
        wb = self._get_excel_workbook()
        sheet = wb[wb.sheetnames[0]]

        _logger.info("Importing Bills of Materials from sheet: %s (Total rows: %s)", wb.sheetnames[0], sheet.max_row)

        uom_cache = {}
        prod_cache = {}

        # 1. Parse Excel into structured BOM dictionaries
        boms_data = []
        current_parent = None
        current_bom = None

        for r in range(10, sheet.max_row + 1):
            sr_val = sheet.cell(r, 1).value
            parent_val = sheet.cell(r, 2).value
            bom_code_val = sheet.cell(r, 3).value
            uom_mfg_val = sheet.cell(r, 4).value
            comp_name_val = sheet.cell(r, 5).value
            bom_qty_val = sheet.cell(r, 6).value

            sr = str(sr_val).strip() if sr_val else ''
            parent = str(parent_val).strip() if parent_val else ''

            if sr and parent:
                current_parent = parent
                current_bom = None

            bom_code = str(bom_code_val).strip() if bom_code_val else ''
            uom_mfg = str(uom_mfg_val).strip() if uom_mfg_val else ''
            comp_name = str(comp_name_val).strip() if comp_name_val else ''
            bom_qty = str(bom_qty_val).strip() if bom_qty_val else ''

            if bom_code and uom_mfg and current_parent:
                current_bom = {
                    'parent': current_parent,
                    'code': bom_code,
                    'unit_of_mfg': uom_mfg,
                    'components': []
                }
                boms_data.append(current_bom)

            if comp_name and bom_qty and current_bom:
                current_bom['components'].append({
                    'name': comp_name,
                    'qty_str': bom_qty,
                })

        _logger.info("Parsed %s BoMs from Excel. Synchronizing into Odoo...", len(boms_data))

        MrpBom = self.env['mrp.bom']
        created_count = 0
        updated_count = 0
        skipped_count = 0
        errors = []

        for b_idx, b in enumerate(boms_data):
            parent_name = b['parent']
            parent_product = self._find_product(parent_name, prod_cache)

            if not parent_product:
                errors.append(f"Parent product not found in Odoo: [{parent_name}]")
                skipped_count += 1
                continue

            qty, uom_str = self._parse_qty_uom(b['unit_of_mfg'])
            uom_rec = self._resolve_uom(uom_str, uom_cache)

            # Build component lines
            bom_lines = []
            for comp in b['components']:
                comp_product = self._find_product(comp['name'], prod_cache)
                if not comp_product:
                    errors.append(f"Component not found: [{comp['name']}] in BoM [{parent_name}]")
                    continue

                c_qty, c_uom_str = self._parse_qty_uom(comp['qty_str'])
                c_uom_rec = self._resolve_uom(c_uom_str, uom_cache)

                bom_lines.append((0, 0, {
                    'product_id': comp_product.id,
                    'product_qty': c_qty,
                    'product_uom_id': c_uom_rec.id if c_uom_rec else comp_product.uom_id.id,
                }))

            if not bom_lines:
                skipped_count += 1
                continue

            try:
                # Find existing BoM
                existing_bom = MrpBom.search([
                    ('product_tmpl_id', '=', parent_product.product_tmpl_id.id),
                    '|',
                    ('code', '=', b['code']),
                    ('code', '=', False),
                ], limit=1)

                if existing_bom:
                    if self.update_existing:
                        existing_bom.write({
                            'code': b['code'],
                            'product_qty': qty,
                            'product_uom_id': uom_rec.id if uom_rec else parent_product.uom_id.id,
                            'type': 'normal',
                            'bom_line_ids': [(5, 0, 0)] + bom_lines,
                        })
                        updated_count += 1
                    else:
                        skipped_count += 1
                else:
                    MrpBom.create({
                        'product_tmpl_id': parent_product.product_tmpl_id.id,
                        'code': b['code'],
                        'product_qty': qty,
                        'product_uom_id': uom_rec.id if uom_rec else parent_product.uom_id.id,
                        'type': 'normal',
                        'bom_line_ids': bom_lines,
                    })
                    created_count += 1

                # Commit every 25 BoMs
                if (created_count + updated_count) % 25 == 0:
                    self.env.cr.commit()

            except Exception as e:
                _logger.warning("Error creating BoM for %s: %s", parent_name, str(e))
                errors.append(f"BoM [{parent_name}]: {str(e)}")

        summary = (
            f"=== Bills of Materials (BoM) Import Completed ===\n"
            f"Total BoMs in Excel: {len(boms_data)}\n"
            f"Newly Created: {created_count}\n"
            f"Updated Existing: {updated_count}\n"
            f"Skipped / Failed: {skipped_count}\n"
            f"Total Processed: {created_count + updated_count}\n"
        )
        if errors:
            summary += "\nWarnings / Errors (Sample up to 10):\n" + "\n".join(errors[:10])

        _logger.info(summary)
        self.write({
            'summary_text': summary,
            'state': 'done',
        })

        return {
            'type': 'ir.actions.act_window',
            'res_model': 'bom.import.wizard',
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'new',
        }
