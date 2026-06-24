# Part of the FIFA World Cup 2026 prediction module.
from odoo import fields, models


class WorldcupBugReport(models.Model):
    _name = 'worldcup.bug.report'
    _description = 'World Cup Bug Report'
    _order = 'create_date desc'

    name = fields.Char(string='Summary', required=True)
    description = fields.Text(string='Description')
    user_id = fields.Many2one(
        'res.users', string='Reported by',
        default=lambda self: self.env.user, readonly=True)
    page_url = fields.Char(string='Page URL', readonly=True)
    severity = fields.Selection(
        selection=[('low', 'Low'), ('medium', 'Medium'), ('high', 'High')],
        string='Severity', default='medium', required=True)
    state = fields.Selection(
        selection=[('new', 'New'), ('in_progress', 'In Progress'), ('done', 'Resolved')],
        string='Status', default='new', required=True)
