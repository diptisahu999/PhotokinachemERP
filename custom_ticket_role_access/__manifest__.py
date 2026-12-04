# -*- coding: utf-8 -*-
{
    'name': 'PCPL Task Delegation Role & Department Access',
    'version': '19.0.1.0.0',
    'category': 'Operations/Helpdesk',
    'summary': 'Role- and department-based visibility, login designation sync, and department-filtered task owner assignment for Task Delegation',
    'description': """
PCPL Task Delegation Role & Department Access
=============================================
Extends PCPL Task Delegation System (custom_ticket_monitoring) with:
- Automatic role & department sync from user login Designation and Sub-Department.
- Strict 4-tier role- and department-based task visibility record rules.
- Full Task Delegation visibility for Odoo Administrators (base.group_system).
- Role-restricted menus and auto-filled Originating Department.
- Assigned Owner dropdown filtered strictly to members of the selected Assigned Department.
    """,
    'author': 'Photokina Chemicals Pvt. Ltd.',
    'license': 'LGPL-3',
    'depends': [
        'custom_ticket_monitoring',
        'custom_user_designation',
    ],
    'data': [
        'security/ticket_role_security.xml',
        'views/user_designation_views.xml',
        'views/ticket_department_views.xml',
        'views/ticket_monitoring_views.xml',
        'views/ticket_menus.xml',
    ],
    'installable': True,
    'application': False,
    'auto_install': False,
}
