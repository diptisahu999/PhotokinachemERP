# Photokina - Product Master Import & Management (`custom_product_master`)

## Overview
This Odoo 19 module imports and manages all **1,685+ products** from `Item master.xlsx` into the Odoo Product Master (`product.template` / `product.product`).

## Features
1. **Automated & Manual Import**:
   - **Post-Install Hook**: Automatically imports all 1,685 items when the module is activated.
   - **Interactive UI Wizard**: Located at `Inventory > Products > Import Product Master` (or via button), allowing users to re-import, update existing items, or upload updated spreadsheets at any time.

2. **Full Multi-Level Category Hierarchy**:
   - Automatically generates a 3-level parent-child category tree in Odoo (`product.category`):
     - **Level 1 (Group)**: e.g., `Finished Goods`, `Raw Material`, `Packing Material`, `Fixed Assets`, `Semi Finished Goods`
     - **Level 2 (Sub-Group)**: e.g., `FG-Manufactured`, `RM-Film`, `Bulk- Chemicals`, `FG-Repacking/Tradinggg`, etc.
     - **Level 3 (Sub-Group 2)**: e.g., `FG-Chemicals`, `TRD-Film`, `FG-Frame/Assessories`, etc.
   - Assigns each product to its leaf category for clean grouped views.

3. **Brand / Category Classification**:
   - Maps `$Category` to `brand_name` (e.g. `PCPL`, `Sefar`, `ALPPPP`, `Gopal`, `Ikonics`, `Rhino`, `Shebro`, `Showa Kako`, `Saati`, `Watts`, `Bulk`, etc.) with filters and Group By in product views.

4. **Base Units of Measure (UoM)**:
   - Maps standard units:
     - `Nos` -> `Units`
     - `Kgs` -> `kg`
     - `Ltr` -> `L`
     - `Mtr` -> `m`
     - `Sqm` -> `m²`
   - Automatically provisions custom industry UoMs if missing:
     - `RFt` (Running Feet)
     - `SQI` (Square Inches)
     - `RIN` (Roll / Ring / Rim)
     - `Pkt` (Packet)
     - `Set` (Set)

5. **Indian GST Tax Configuration**:
   - Maps GST Rates from master (e.g., `0.18` -> 18%, `0.05` -> 5%):
     - **Customer Taxes (`taxes_id`)**: `18% GST S`, `5% GST S`
     - **Supplier Taxes (`supplier_taxes_id`)**: `18% GST P`, `5% GST P`

6. **HSN & Supply Type**:
   - Maps `l10n_in_hsn_code` (HSN/SAC Code) and `l10n_in_hsn_description` (HSN Description).
   - Maps `$GSTTypeofSupply`:
     - `Goods` / `Capital Goods` -> Storable Consumable (`type = 'consu'`, `is_storable = True`)
     - `Services` -> Service (`type = 'service'`, `is_storable = False`)

7. **Tally Synchronization / Cross-Reference**:
   - Captures Tally Master GUID (`tally_guid`) and ERP classification hierarchy (`item_group`, `item_sub_group`, `item_sub_group2`).

## Module Structure
```
custom_product_master/
├── __init__.py
├── __manifest__.py
├── hooks.py                           # Post-init hook for automatic load on install
├── README.md
├── data/
│   └── Item_master.xlsx               # Bundled copy of Item master
├── models/
│   ├── __init__.py
│   ├── product_template.py            # Custom fields & search filters
│   └── product_product.py             # Variant-level related fields
├── security/
│   └── ir.model.access.csv            # Security access rules
├── views/
│   ├── product_template_views.xml     # Form, Tree, and Search view enhancements
│   └── product_import_wizard_views.xml# Wizard UI and menu entry
└── wizard/
    ├── __init__.py
    └── product_import_wizard.py       # Excel parser & ORM synchronization engine
```

## How to Install & Use in Odoo

### Step 1: Update App List
1. In Odoo, turn on **Developer Mode** (or navigate to **Apps**).
2. Click **Update Apps List** in the top navigation bar.

### Step 2: Install Module
1. Search for `custom_product_master` or `Photokina - Product Master Import & Management`.
2. Click **Activate** (Install).
3. The `post_init_hook` will run and load all **1,685 items** directly into `product.template` with their categories, UoMs, HSN codes, and taxes.

### Step 3: Re-run or Update Anytime (UI Wizard)
1. Go to **Inventory > Products > Import Product Master**.
2. Select your options:
   - Source Sheet: **Item Master (Curated Sheet - 1,685 items)** or **Sheet 1 (Raw Tally Export)**
   - Upload a new `.xlsx` file (optional, otherwise uses the bundled master)
   - Update Existing Products: checked
   - Auto-create Categories Hierarchy: checked
   - Apply GST Taxes: checked
3. Click **Start Import**.
4. Review the detailed summary log upon completion.
