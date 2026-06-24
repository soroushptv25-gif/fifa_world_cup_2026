import logging
from datetime import timedelta

import requests

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

_logger = logging.getLogger(__name__)

# A prediction freezes this many hours before kick-off.
LOCK_HOURS = 12
# Players only see matches starting within this many hours.
WINDOW_HOURS = 72


def _domain_wants_true(operator, value):
    """Interpret a boolean-field search leaf into "caller wants True records".

    Odoo 19 normalizes ``('field', '=', True)`` and may hand the search method
    operator ``'in'`` with ``value=[True]``, so we must handle in/not in too.
    """
    if isinstance(value, (list, tuple)):
        truthy = True in value
    else:
        truthy = bool(value)
    if operator in ('!=', '<>', 'not in'):
        return not truthy
    return truthy


class WorldcupMatch(models.Model):
    _name = 'worldcup.match'
    _description = 'World Cup Match'
    _order = 'kickoff asc'

    name = fields.Char(string='Match', compute='_compute_name', store=True)
    # Teams are stored as text so any side works (incl. England, Scotland,
    # Curaçao, Cabo Verde...) and the external importer can drop data in directly.
    home_team = fields.Char(string='Home Team', required=True)
    away_team = fields.Char(string='Away Team', required=True)
    home_badge = fields.Char(string='Home Crest URL')
    away_badge = fields.Char(string='Away Crest URL')
    group_name = fields.Char(string='Group')          # e.g. "Group B"
    event_ref = fields.Char(string='Source Event ID', index=True, copy=False)

    stage = fields.Selection(
        selection=[
            ('group', 'Group Stage'),
            ('r32', 'Round of 32'),
            ('r16', 'Round of 16'),
            ('qf', 'Quarter-final'),
            ('sf', 'Semi-final'),
            ('final', 'Final'),
        ],
        string='Stage', default='group', required=True,
    )
    kickoff = fields.Datetime(string='Kick-off', required=True)

    home_score = fields.Integer(string='Home Score')
    away_score = fields.Integer(string='Away Score')
    state = fields.Selection(
        selection=[
            ('scheduled', 'Scheduled'),
            ('finished', 'Finished'),
            ('cancelled', 'Cancelled'),
        ],
        string='Status', default='scheduled', required=True,
    )
    result_str = fields.Char(string='Result', compute='_compute_result_str')

    prediction_ids = fields.One2many('worldcup.prediction', 'match_id', string='Predictions')
    prediction_count = fields.Integer(string='# Predictions', compute='_compute_prediction_count')

    # Time-based, non-stored (recomputed on every read).
    hours_to_kickoff = fields.Float(string='Hours to Kick-off', compute='_compute_timing')
    predictions_open = fields.Boolean(
        string='Open for Predictions',
        compute='_compute_timing', search='_search_predictions_open',
    )
    is_upcoming_72h = fields.Boolean(
        string='Within Next 72h',
        compute='_compute_timing', search='_search_is_upcoming_72h',
    )

    @api.depends('home_team', 'away_team')
    def _compute_name(self):
        for match in self:
            if match.home_team and match.away_team:
                match.name = '%s vs %s' % (match.home_team, match.away_team)
            else:
                match.name = _('New Match')

    @api.depends('state', 'home_score', 'away_score')
    def _compute_result_str(self):
        for match in self:
            if match.state == 'finished':
                match.result_str = '%d - %d' % (match.home_score, match.away_score)
            else:
                match.result_str = '—'

    @api.depends('prediction_ids')
    def _compute_prediction_count(self):
        for match in self:
            match.prediction_count = len(match.prediction_ids)

    def _compute_timing(self):
        now = fields.Datetime.now()
        for match in self:
            if match.kickoff:
                delta = match.kickoff - now
                match.hours_to_kickoff = delta.total_seconds() / 3600.0
                match.is_upcoming_72h = timedelta(0) <= delta <= timedelta(hours=WINDOW_HOURS)
                match.predictions_open = (
                    match.state == 'scheduled'
                    and now < match.kickoff - timedelta(hours=LOCK_HOURS)
                )
            else:
                match.hours_to_kickoff = 0.0
                match.is_upcoming_72h = False
                match.predictions_open = False

    def _search_predictions_open(self, operator, value):
        now = fields.Datetime.now()
        open_domain = [
            '&',
            ('state', '=', 'scheduled'),
            ('kickoff', '>', now + timedelta(hours=LOCK_HOURS)),
        ]
        return open_domain if _domain_wants_true(operator, value) else ['!', *open_domain]

    def _search_is_upcoming_72h(self, operator, value):
        now = fields.Datetime.now()
        window = [
            '&',
            ('kickoff', '>=', now),
            ('kickoff', '<=', now + timedelta(hours=WINDOW_HOURS)),
        ]
        return window if _domain_wants_true(operator, value) else ['!', *window]

    @api.constrains('home_team', 'away_team')
    def _check_distinct_teams(self):
        for match in self:
            if match.home_team and match.away_team and \
                    match.home_team.strip().lower() == match.away_team.strip().lower():
                raise ValidationError(_("A match must be played between two different teams."))

    def action_finish(self):
        """Mark the match as finished — this triggers prediction scoring."""
        self.write({'state': 'finished'})

    def action_reset(self):
        """Put the match back to scheduled (e.g. to correct a wrong score)."""
        self.write({'state': 'scheduled'})

    # ------------------------------------------------------------------
    # External import: pull real fixtures + results from the provider.
    # ------------------------------------------------------------------
    @staticmethod
    def _parse_event_dt(event):
        """Return a 'YYYY-MM-DD HH:MM:SS' UTC string for a provider event."""
        timestamp = event.get('strTimestamp')   # e.g. '2026-06-24T19:00:00'
        if timestamp:
            return timestamp.replace('T', ' ')[:19]
        date = event.get('dateEvent')
        if not date:
            return False
        return '%s %s' % (date, (event.get('strTime') or '00:00:00')[:8])

    @api.model
    def _import_from_source(self):
        """Pull World Cup fixtures + results (TheSportsDB season feed) and
        upsert matches. Idempotent via event_ref; safe no-op on failure."""
        params = self.env['ir.config_parameter'].sudo()
        if params.get_param('worldcup.standings_provider', 'thesportsdb') != 'thesportsdb':
            return False
        key = params.get_param('worldcup.thesportsdb_key', '3')
        league = params.get_param('worldcup.thesportsdb_league', '4429')
        season = params.get_param('worldcup.thesportsdb_season', '2026')
        url = 'https://www.thesportsdb.com/api/v1/json/%s/eventsseason.php' % key
        try:
            response = requests.get(url, params={'id': league, 's': season}, timeout=30)
            response.raise_for_status()
            events = response.json().get('events') or []
        except Exception as err:  # noqa: BLE001
            _logger.warning("World Cup fixtures fetch failed: %s", err)
            return False
        imported = 0
        for event in events:
            ref = event.get('idEvent')
            home = event.get('strHomeTeam')
            away = event.get('strAwayTeam')
            if not ref or not home or not away:
                continue
            vals = {
                'home_team': home,
                'away_team': away,
                'home_badge': event.get('strHomeTeamBadge') or False,
                'away_badge': event.get('strAwayTeamBadge') or False,
                'group_name': event.get('strGroup') or False,
                'event_ref': ref,
            }
            kickoff = self._parse_event_dt(event)
            if kickoff:
                vals['kickoff'] = kickoff
            home_score = event.get('intHomeScore')
            away_score = event.get('intAwayScore')
            if home_score not in (None, '') and away_score not in (None, ''):
                vals.update({
                    'home_score': int(home_score),
                    'away_score': int(away_score),
                    'state': 'finished',
                })
            match = self.search([('event_ref', '=', ref)], limit=1)
            if match:
                match.write(vals)
            elif vals.get('kickoff'):
                self.create(vals)
            imported += 1
        if imported:
            _logger.info("World Cup: imported/updated %d event(s) from source.", imported)
        return bool(imported)
