# -*- coding: utf-8 -*-
import io
import os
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


class ProductImportWizard(models.TransientModel):
    _name = 'product.import.wizard'
    _description = 'Import Product Master from Excel'

    excel_file = fields.Binary(
        string='Excel File (.xlsx)',
        help='Upload Item master.xlsx file. If left empty, default file in the module will be used.',
    )
    excel_filename = fields.Char(string='Filename')
    sheet_selection = fields.Selection(
        [
            ('item_master', 'Item Master (Curated Sheet - 1,685 items with 3-level categories & GST rates)'),
            ('sheet1', 'Sheet 1 (Raw Tally Export - 1,933 items)'),
        ],
        default='item_master',
        string='Source Sheet',
        required=True,
        help='Select which sheet to import from Item master.xlsx.',
    )
    update_existing = fields.Boolean(
        string='Update Existing Products',
        default=True,
        help='If checked, existing products with matching name or internal reference will be updated.',
    )
    create_categories = fields.Boolean(
        string='Auto-create Categories Hierarchy',
        default=True,
        help='Automatically build multi-level category hierarchy (Group -> Sub-Group -> Sub-Group 2).',
    )
    apply_taxes = fields.Boolean(
        string='Apply GST Taxes',
        default=True,
        help='Automatically set Customer and Vendor GST Taxes based on GST Rate (e.g. 5%, 18%).',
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

        # Check default paths
        module_path = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        default_file = os.path.join(module_path, 'data', 'Item_master.xlsx')
        if not os.path.exists(default_file):
            erp_root = os.path.dirname(module_path)
            default_file = os.path.join(erp_root, 'Item master.xlsx')

        if not os.path.exists(default_file):
            raise UserError(_("Default 'Item master.xlsx' file could not be found. Please upload the file."))

        if openpyxl:
            try:
                return openpyxl.load_workbook(default_file, data_only=True)
            except Exception:
                pass
        return XmlWorkbook(default_file)

    def _build_tally_guid_map(self, wb):
        """Extracts GUID mappings from Sheet1 if present."""
        guid_map = {}
        if 'Sheet1' in wb.sheetnames:
            sheet1 = wb['Sheet1']
            for r in range(2, sheet1.max_row + 1):
                name_val = sheet1.cell(r, 4).value
                guid_val = sheet1.cell(r, 5).value
                alias_val = sheet1.cell(r, 137).value
                if guid_val:
                    guid_str = str(guid_val).strip()
                    if name_val:
                        guid_map[str(name_val).strip().lower()] = guid_str
                    if alias_val:
                        guid_map[str(alias_val).strip().lower()] = guid_str
        return guid_map

    def _resolve_uom(self, base_uom_str, uom_cache):
        """Maps or creates UOM in Odoo."""
        if not base_uom_str or '_x0004_' in str(base_uom_str):
            base_uom_str = 'Units'
        clean_uom = str(base_uom_str).strip()

        if clean_uom in uom_cache:
            return uom_cache[clean_uom]

        Uom = self.env['uom.uom']
        standard_unit = self.env.ref('uom.product_uom_unit', raise_if_not_found=False) or Uom.search([('name', '=', 'Units')], limit=1)

        mapping = {
            'nos': 'Units',
            'kgs': 'kg',
            'ltr': 'L',
            'mtr': 'm',
            'sqm': 'm²',
            'rft': 'RFt',
            'sqi': 'SQI',
            'rin': 'RIN',
            'pkt': 'Pkt',
            'set': 'Set',
        }
        target_name = mapping.get(clean_uom.lower(), clean_uom)

        uom_rec = Uom.search([('name', '=ilike', target_name)], limit=1)
        if not uom_rec and target_name in ('RFt', 'SQI', 'RIN', 'Pkt', 'Set'):
            uom_rec = Uom.create({
                'name': target_name,
                'relative_uom_id': standard_unit.id if standard_unit else False,
                'factor': 1.0,
                'rounding': 0.01,
            })
        elif not uom_rec:
            uom_rec = standard_unit

        uom_cache[clean_uom] = uom_rec
        return uom_rec

    def _resolve_taxes(self, gst_rate, tax_cache):
        """Finds or resolves sale and purchase taxes for a given GST rate."""
        if gst_rate is None or gst_rate == 0.0:
            return False, False

        rate_key = round(float(gst_rate), 4)
        if rate_key in tax_cache:
            return tax_cache[rate_key]

        Tax = self.env['account.tax']
        pct = round(rate_key * 100, 2)
        int_pct = int(pct)

        sale_tax = Tax.search([
            ('type_tax_use', '=', 'sale'),
            ('amount', '=', pct),
            ('name', '=ilike', f'{int_pct}% GST S%'),
        ], limit=1)
        if not sale_tax:
            sale_tax = Tax.search([
                ('type_tax_use', '=', 'sale'),
                ('amount', '=', pct),
            ], limit=1)

        purchase_tax = Tax.search([
            ('type_tax_use', '=', 'purchase'),
            ('amount', '=', pct),
            ('name', '=ilike', f'{int_pct}% GST P%'),
        ], limit=1)
        if not purchase_tax:
            purchase_tax = Tax.search([
                ('type_tax_use', '=', 'purchase'),
                ('amount', '=', pct),
            ], limit=1)

        tax_cache[rate_key] = (sale_tax, purchase_tax)
        return sale_tax, purchase_tax

    def _resolve_category(self, group, sub1, sub2, cat_cache):
        """Builds or finds multi-level category hierarchy: Group -> Sub-Group -> Sub-Group 2."""
        clean_group = str(group).strip() if group and '_x0004_' not in str(group) else 'All'
        clean_sub1 = str(sub1).strip() if sub1 and '_x0004_' not in str(sub1) else None
        clean_sub2 = str(sub2).strip() if sub2 and '_x0004_' not in str(sub2) else None

        cache_key = (clean_group, clean_sub1, clean_sub2)
        if cache_key in cat_cache:
            return cat_cache[cache_key]

        Category = self.env['product.category']

        group_rec = Category.search([('name', '=', clean_group), ('parent_id', '=', False)], limit=1)
        if not group_rec and self.create_categories:
            group_rec = Category.create({'name': clean_group, 'parent_id': False})
        elif not group_rec:
            group_rec = self.env.ref('product.product_category_all', raise_if_not_found=False) or Category.search([], limit=1)

        current_cat = group_rec

        if clean_sub1:
            sub1_rec = Category.search([('name', '=', clean_sub1), ('parent_id', '=', current_cat.id)], limit=1)
            if not sub1_rec and self.create_categories:
                sub1_rec = Category.create({'name': clean_sub1, 'parent_id': current_cat.id})
            if sub1_rec:
                current_cat = sub1_rec

        if clean_sub2 and current_cat:
            sub2_rec = Category.search([('name', '=', clean_sub2), ('parent_id', '=', current_cat.id)], limit=1)
            if not sub2_rec and self.create_categories:
                sub2_rec = Category.create({'name': clean_sub2, 'parent_id': current_cat.id})
            if sub2_rec:
                current_cat = sub2_rec

        cat_cache[cache_key] = current_cat
        return current_cat

    def action_import_products(self):
        """Main method to parse Excel and import all products into product.template."""
        wb = self._get_excel_workbook()
        guid_map = self._build_tally_guid_map(wb)

        # Determine target sheet
        if self.sheet_selection == 'sheet1':
            sheet_name = 'Sheet1'
        else:
            sheet_name = None
            for candidate in ['Item Mater', 'Item Master', 'Item master']:
                if candidate in wb.sheetnames:
                    sheet_name = candidate
                    break
            if not sheet_name:
                sheet_name = wb.sheetnames[0]

        sheet = wb[sheet_name]
        _logger.info("Importing product master from sheet: %s (Total rows: %s)", sheet_name, sheet.max_row)

        uom_cache = {}
        tax_cache = {}
        cat_cache = {}

        ProductTemplate = self.env['product.template']

        created_count = 0
        updated_count = 0
        skipped_count = 0
        errors = []

        is_sheet1 = (sheet_name == 'Sheet1')

        # Map headers
        headers = {}
        for c in range(1, sheet.max_column + 1):
            val = sheet.cell(1, c).value
            if val:
                headers[str(val).strip()] = c

        if is_sheet1:
            col_name = headers.get('$Name', 4)
            col_code = headers.get('$MailingName', 9)
            col_group = headers.get('$Parent', 7)
            col_sub1 = None
            col_sub2 = None
            col_brand = headers.get('$Category', 8)
            col_supply = headers.get('$GSTTypeofSupply', 24)
            col_uom = headers.get('$BaseUnits', 32)
            col_alias = headers.get('$_FirstAlias', 137)
            col_hsn_desc = headers.get('$_HSNDescription', 138)
            col_hsn_code = headers.get('$_HSNCode', 139)
            col_gst_rate = None
        else:
            col_name = headers.get('$Name', 1)
            col_code = headers.get('Code', 2)
            col_group = headers.get('Group', 3)
            col_sub1 = headers.get('Sub-Group', 4)
            col_sub2 = headers.get('Sub-Group2', 5)
            col_brand = headers.get('$Category', 6)
            col_supply = headers.get('$GSTTypeofSupply', 7)
            col_uom = headers.get('$BaseUnits', 8)
            col_alias = None
            col_hsn_desc = headers.get('$_HSNDescription', 11)
            col_hsn_code = headers.get('$_HSNCode', 12)
            col_gst_rate = headers.get('GST Rate', 13)

        for r in range(2, sheet.max_row + 1):
            name_val = sheet.cell(r, col_name).value
            alias_val = sheet.cell(r, col_alias).value if col_alias else None
            group_val = sheet.cell(r, col_group).value if col_group else None

            # Skip dummy HSN groups or blank names in Sheet1
            if is_sheet1 and group_val and str(group_val).strip() == 'HSN':
                skipped_count += 1
                continue

            if not name_val or str(name_val).strip() == '':
                skipped_count += 1
                continue

            name = str(name_val).strip()
            # If name is a short code (e.g., RM0708) and alias exists, alias is the real product name
            if is_sheet1 and alias_val and str(alias_val).strip() != '':
                name = str(alias_val).strip()
                code = str(name_val).strip()
            else:
                code_val = sheet.cell(r, col_code).value if col_code else None
                code = str(code_val).strip() if code_val and str(code_val).strip() != '' else False

            sub1_val = sheet.cell(r, col_sub1).value if col_sub1 else None
            sub2_val = sheet.cell(r, col_sub2).value if col_sub2 else None

            brand_val = sheet.cell(r, col_brand).value if col_brand else None
            brand = str(brand_val).strip() if brand_val and '_x0004_' not in str(brand_val) else False

            supply_val = sheet.cell(r, col_supply).value if col_supply else None
            supply_type = 'goods'
            if supply_val:
                s_str = str(supply_val).strip().lower()
                if 'service' in s_str:
                    supply_type = 'services'
                elif 'capital' in s_str:
                    supply_type = 'capital_goods'

            uom_val = sheet.cell(r, col_uom).value if col_uom else None
            hsn_desc_val = sheet.cell(r, col_hsn_desc).value if col_hsn_desc else None
            hsn_desc = str(hsn_desc_val).replace('_x000D_', '').strip() if hsn_desc_val else False

            hsn_code_val = sheet.cell(r, col_hsn_code).value if col_hsn_code else None
            hsn_code = str(hsn_code_val).strip() if hsn_code_val else False

            gst_rate_val = sheet.cell(r, col_gst_rate).value if col_gst_rate else None
            try:
                gst_rate = float(gst_rate_val) if gst_rate_val is not None else 0.0
            except (ValueError, TypeError):
                gst_rate = 0.0

            # Resolve Category
            category_rec = self._resolve_category(group_val, sub1_val, sub2_val, cat_cache)

            # Resolve UOM
            uom_rec = self._resolve_uom(uom_val, uom_cache)

            # Resolve Taxes
            sale_tax, purchase_tax = self._resolve_taxes(gst_rate, tax_cache) if self.apply_taxes else (False, False)

            # Resolve Tally GUID
            guid = guid_map.get(name.lower(), False)
            if not guid and code:
                guid = guid_map.get(code.lower(), False)

            group_str = str(group_val).strip() if group_val and '_x0004_' not in str(group_val) else ''

            vals = {
                'name': name,
                'categ_id': category_rec.id if category_rec else False,
                'uom_id': uom_rec.id if uom_rec else False,
                'type': 'service' if supply_type == 'services' else 'consu',
                'is_storable': False if supply_type == 'services' else True,
                'l10n_in_hsn_code': hsn_code,
                'l10n_in_hsn_description': hsn_desc,
                'brand_name': brand,
                'gst_type_of_supply': supply_type,
                'item_group': group_str or False,
                'item_sub_group': str(sub1_val).strip() if sub1_val and '_x0004_' not in str(sub1_val) else False,
                'item_sub_group2': str(sub2_val).strip() if sub2_val and '_x0004_' not in str(sub2_val) else False,
                'tally_guid': guid,
                'sale_ok': True,
                'purchase_ok': True,
            }

            # Enable lot/batch tracking for all physical inventory items
            if supply_type != 'services':
                vals['tracking'] = 'lot'

            # Clean sale/purchase checkboxes based on primary group
            if group_str in ('Raw Material', 'Packing Material'):
                vals['purchase_ok'] = True
                vals['sale_ok'] = False
            elif group_str == 'Finished Goods':
                vals['sale_ok'] = True
                vals['purchase_ok'] = False
            elif group_str == 'Semi Finished Goods':
                vals['sale_ok'] = True
                vals['purchase_ok'] = True

            if code:
                vals['default_code'] = code

            if sale_tax:
                vals['taxes_id'] = [(6, 0, [sale_tax.id])]
            if purchase_tax:
                vals['supplier_taxes_id'] = [(6, 0, [purchase_tax.id])]

            try:
                existing = False
                if code:
                    existing = ProductTemplate.search([('default_code', '=', code)], limit=1)
                if not existing:
                    existing = ProductTemplate.search([('name', '=ilike', name)], limit=1)

                if existing:
                    if self.update_existing:
                        existing.write(vals)
                        updated_count += 1
                    else:
                        skipped_count += 1
                else:
                    ProductTemplate.create(vals)
                    created_count += 1

                # Commit in batches of 100 to avoid excessive memory consumption
                if (created_count + updated_count) % 100 == 0:
                    self.env.cr.commit()

            except Exception as e:
                _logger.warning("Error importing row %s (%s): %s", r, name, str(e))
                errors.append(f"Row {r} [{name}]: {str(e)}")

        summary = (
            f"=== Product Master Import Completed ===\n"
            f"Source Sheet: {sheet_name}\n"
            f"Total Processed: {created_count + updated_count + len(errors)}\n"
            f"Newly Created: {created_count}\n"
            f"Updated: {updated_count}\n"
            f"Skipped: {skipped_count}\n"
            f"Errors: {len(errors)}\n"
        )
        if errors:
            summary += "\nErrors Sample (up to 10):\n" + "\n".join(errors[:10])

        _logger.info(summary)
        self.write({
            'summary_text': summary,
            'state': 'done',
        })

        return {
            'type': 'ir.actions.act_window',
            'res_model': 'product.import.wizard',
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'new',
        }
